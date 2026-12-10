# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-21 render compare: does a texture the setup looked for and did not find change the rendered character?

Spec: docs/kyoushvi/specs/Q-21.md. Finding RELIABILITY-15 (AUDIT-10.json): "Render-compare with and without the
'missing' shared textures; if identical, downgrade them to notes". Its verify text: "no warning remains whose
removal leaves the rendered frames identical".

How (system Python; it runs one Blender at a time):
1. The character's folder (read only) is copied into a work folder. Copy A stays as it is. In copy B every
   texture the setup of copy A looked for and did not find (the Setup Report's setup / character texture warnings
   whose path lies inside the character folder) is written where the setup looked for it, as a checker of opaque
   white and transparent black squares (64 x 64, 8 px squares): every channel a shader can read (R, G, B, alpha)
   takes both extremes, so a texture that is sampled anywhere the camera sees changes the render whatever channel
   it is read for. (A flat colour is not enough: a mask read from its green channel gives the same 0 for pure red
   as for no texture at all.) With --each every texture gets a copy B of its own, to tell which one changes what.
2. The add-on's own isolated worker sets every copy up (the checkout under --root), exactly like Set Up Character.
3. One Blender opens each result, says which materials sample each stand-in file (B only) and renders the whole
   character and its head from the front with EEVEE (transparent film, compositor off, outlines on), and each B
   render is compared with the A render pixel by pixel.
A texture is harmless when setup B found it and no material of B samples it, or when the B renders equal the A
renders (no channel differs by more than DIFF_LEVEL anywhere). Nothing here reads the add-on's report rules.

    python tools/kyoushvi/qa/q21_render_compare.py --root <checkout> [--character CHANGLI|CARLOTTA|JINHSI]...
        [--work <folder>] [--reuse] [--each] [--texture <file name>]... [--no-lock] [--out result.json]

--reuse takes the setups a previous run left in --work (only the renders are made again). --texture puts only that
texture (repeatable) into copy B. The render step takes the GPU lock E:/Keshii/Dev/wt/.gpu.lock itself (the worker
setups do not render); --no-lock when the caller already holds it.
"""
import contextlib
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
HARNESS = {"CHANGLI": RUNS / "WUTHERING_WAVES", "CARLOTTA": RUNS / "runs2" / "WUWA_CARLOTTA",
           "JINHSI": RUNS / "runs2" / "WUWA_JINHSI"}
DIFF_LEVEL = 2.0 / 255.0   # an 8-bit PNG step or two: EEVEE renders the same scene to the same bytes
MIN_BODY = 0.10            # share of the full-body frame the character covers (a framed character: 15-30 %)
MIN_FACE = 0.30            # share of the head frame
SIZE = (360, 640)
FACE_SIZE = (400, 400)
SQUARE = 8
GPU_LOCK = Path(os.environ.get("KYOUSHVI_GPU_LOCK", "E:/Keshii/Dev/wt/.gpu.lock"))
GPU_LOCK_STALE = 45 * 60   # seconds: an older lock was left by a run that died
GPU_LOCK_RETRY = 20


def checker_png(path, size=64, square=SQUARE):
    """Write an RGBA PNG of opaque white and transparent black squares, without any imaging library."""
    on, off = bytes((255, 255, 255, 255)), bytes((0, 0, 0, 0))
    rows = b"".join(b"\x00" + b"".join(on if (x // square + y // square) % 2 == 0 else off for x in range(size))
                    for y in range(size))
    raw = zlib.compress(rows, 9)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def _lock_age():
    """Seconds since the GPU lock folder was made, or None when it is gone (another run released it between the
    failed mkdir and this look)."""
    try:
        return time.time() - GPU_LOCK.stat().st_mtime
    except FileNotFoundError:
        return None


@contextlib.contextmanager
def gpu_lock(enabled=True):
    """Hold the shared GPU lock (a folder made atomically) while rendering; a lock older than GPU_LOCK_STALE is
    taken over."""
    if not enabled:
        yield
        return
    while True:
        try:
            GPU_LOCK.mkdir()
            break
        except FileExistsError:
            age = _lock_age()
            if age is None:
                print("INFO the GPU lock was released while it was checked; trying again", flush=True)
                continue
            if age > GPU_LOCK_STALE:
                print("INFO taking over a GPU lock %d min old" % (age // 60), flush=True)
                os.rmdir(GPU_LOCK)
                continue
            time.sleep(GPU_LOCK_RETRY)
    try:
        yield
    finally:
        os.rmdir(GPU_LOCK)


def report_module(root):
    spec = importlib.util.spec_from_file_location("q21_setup_report", Path(root) / "setup_wizard" / "kyoushvi"
                                                  / "setup_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_worker(root, game, folder, out, reuse=False):
    """Set `folder` up with the checkout's isolated worker. Returns (result .blend, status, log text, seconds).
    With `reuse`, a result this tool made before in `out` is taken as it is."""
    if reuse and (out / "result.blend").is_file() and (out / "status.json").is_file():
        return out / "result.blend", json.loads((out / "status.json").read_text(encoding="utf-8")), \
            (out / "blender.log").read_text(encoding="utf-8", errors="replace"), 0.0
    out.mkdir(parents=True, exist_ok=True)
    job = {"game_type": game, "character_directory": str(folder), "selected_model_file": "", "is_archive": False,
           "archive_path": "", "gacha_module": "setup_wizard", "gacha_addon_parent": str(root),
           "status_path": str(out / "status.json"), "result_path": str(out / "result.blend")}
    (out / "job.json").write_text(json.dumps(job, indent=1), encoding="utf-8")
    runner = Path(root) / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"
    started = time.time()
    with open(out / "blender.log", "w", encoding="utf-8", errors="replace") as log:
        subprocess.run([BLENDER, "--background", "--factory-startup", "--python", str(runner), "--",
                        str(out / "job.json")], stdout=log, stderr=subprocess.STDOUT, cwd=str(out), timeout=1800,
                       check=False)
    status = json.loads((out / "status.json").read_text(encoding="utf-8")) if (out / "status.json").is_file() \
        else {"state": "NO_STATUS"}
    return out / "result.blend", status, (out / "blender.log").read_text(encoding="utf-8", errors="replace"), \
        time.time() - started


def missing_inside(report, folder):
    """{texture file name: path inside `folder` the setup looked for} from the report's texture findings: the
    warnings of an older report, and the same lines a Q-21 report turned into notes ('texture_unused'). Both are
    read, so the textures under test do not depend on which report rules the checkout has."""
    found = {}
    base = os.path.normcase(os.path.abspath(folder))
    for finding in report["findings"]:
        missing_warning = finding["category"] in ("setup_texture", "character_texture") \
            and finding["level"] == "warning"
        if not missing_warning and finding["category"] != "texture_unused":
            continue
        detail, name = finding.get("detail", ""), finding["name"]
        # The path ends with the file's own name: what a report rule appends after it ('; ...' or ' (the shading
        # mask may be missing)') is not part of it.
        rest = detail.split("looked for ", 1)[1] if "looked for " in detail else ""
        end = rest.casefold().find(name.casefold())
        path = rest[:end + len(name)].strip() if name and end >= 0 else ""
        if path and os.path.normcase(os.path.abspath(path)).startswith(base + os.sep):
            found[finding["name"]] = path
    return found


# ---------------------------------------------------------------- inside Blender (--render)
def _render_inside(argv):
    import bpy
    from mathutils import Vector
    jobs = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    results = {}
    for name, job in jobs.items():
        bpy.ops.wm.open_mainfile(filepath=job["blend"], load_ui=False)
        scene = bpy.context.scene
        rigs = [obj for obj in scene.objects if obj.type == "ARMATURE"]
        meshes = [obj for obj in scene.objects if obj.type == "MESH" and any(
            m.type == "ARMATURE" for m in obj.modifiers)] or [obj for obj in scene.objects if obj.type == "MESH"]
        for obj in scene.objects:
            if obj.type == "MESH" and obj not in meshes:
                obj.hide_render = True
        sampled = {}
        for material in {slot.material for obj in meshes for slot in obj.material_slots if slot.material}:
            stack, seen = [material.node_tree], set()
            while stack:
                tree = stack.pop()
                if tree is None or tree in seen:
                    continue
                seen.add(tree)
                for node in tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image is not None:
                        file_name = os.path.basename(bpy.path.abspath(node.image.filepath)).casefold()
                        for wanted in job.get("stand_ins", []):
                            if file_name == wanted.casefold() or node.image.name.casefold() == wanted.casefold():
                                sampled.setdefault(wanted, set()).add(material.name)
                    elif node.type == "GROUP":
                        stack.append(node.node_tree)
        # The mesh's own bounds, not the evaluated ones: a WuWa mesh evaluates empty in a background Blender until
        # it renders (its geometry node modifiers), which would frame nothing.
        points = [obj.matrix_world @ Vector(c) for obj in meshes for c in obj.bound_box]
        low = [min(p[i] for p in points) for i in range(3)]
        high = [max(p[i] for p in points) for i in range(3)]
        head = next((rig.pose.bones.get(b) for rig in rigs for b in ("head", "DEF-spine.006", "ORG-head")
                     if rig.pose.bones.get(b)), None)
        head_point = (head.id_data.matrix_world @ head.head) if head is not None else Vector(
            ((low[0] + high[0]) / 2, low[1], high[2] - (high[2] - low[2]) * 0.08))
        items = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
        scene.render.engine = next(i for i in items if "EEVEE" in i)
        scene.eevee.taa_render_samples = 8
        scene.render.film_transparent = True
        scene.render.use_compositing = False
        scene.render.resolution_percentage = 100
        settings = scene.render.image_settings
        settings.media_type = "IMAGE"
        settings.file_format = "PNG"
        settings.color_mode = "RGBA"
        settings.color_depth = "8"
        shots = {}
        for shot, size, centre, scale in (
                ("body", SIZE, ((low[0] + high[0]) / 2, (low[2] + high[2]) / 2),
                 max(high[2] - low[2], (high[0] - low[0]) * SIZE[1] / SIZE[0]) * 1.08),
                ("face", FACE_SIZE, (head_point.x, head_point.z + (high[2] - low[2]) * 0.05),
                 (high[2] - low[2]) * 0.16)):
            data = bpy.data.cameras.new("Q21 compare " + shot)
            data.type = "ORTHO"
            data.ortho_scale = scale
            data.clip_end = 50.0
            camera = bpy.data.objects.new("Q21 compare " + shot, data)
            scene.collection.objects.link(camera)
            camera.location = (centre[0], low[1] - 5.0, centre[1])
            camera.rotation_euler = (1.5707963, 0.0, 0.0)
            scene.camera = camera
            scene.render.resolution_x, scene.render.resolution_y = size
            path = Path(job["renders"]) / ("%s_%s.png" % (name, shot))
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True)
            shots[shot] = str(path)
        results[name] = {"sampled": {key: sorted(value) for key, value in sampled.items()}, "renders": shots}
    Path(argv[1]).write_text(json.dumps(results, indent=1), encoding="utf-8")


def _diff_inside(argv):
    import bpy
    pairs = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    out = {}
    for key, (first, second) in pairs.items():
        a = bpy.data.images.load(first)
        b = bpy.data.images.load(second)
        pa, pb = list(a.pixels[:]), list(b.pixels[:])
        worst = max((abs(x - y) for x, y in zip(pa, pb)), default=0.0)
        changed = sum(1 for i in range(0, len(pa), 4)
                      if max(abs(pa[i + c] - pb[i + c]) for c in range(4)) > DIFF_LEVEL)
        covered = sum(1 for i in range(3, len(pa), 4) if pa[i] >= 0.5)
        out[key] = {"max_channel_diff": worst, "pixels_changed": changed, "pixels": len(pa) // 4,
                    "character_share": covered / max(1, len(pa) // 4), "same_size": tuple(a.size) == tuple(b.size)}
    Path(argv[1]).write_text(json.dumps(out, indent=1), encoding="utf-8")


def blender_step(step, *args):
    code = subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                           str(Path(__file__).resolve()), "--", step] + [str(a) for a in args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    if code.returncode != 0:
        raise RuntimeError("Blender step %s failed:\n%s" % (step, (code.stdout + code.stderr)[-3000:]))


def measure(root, name, work, reuse=False, only=(), each=False, lock=True):
    """`only`: texture file names (any case) to put into copy B; empty = every texture the setup looked for.
    `each`: one copy B per texture (B1, B2, ...), so each texture's own effect is measured."""
    harness = HARNESS[name]
    job = json.loads((harness / "job.json").read_text(encoding="utf-8"))
    source, game = Path(job["character_directory"]), job["game_type"]
    report = report_module(root)
    copy_a = work / "A" / source.name
    if not copy_a.exists():
        shutil.copytree(source, copy_a)
    blend_a, status_a, log_a, seconds_a = run_worker(root, game, copy_a, work / "out_A", reuse)
    missing = missing_inside(report.build_report(status_a, log_a), copy_a)
    wanted = {texture.casefold() for texture in only}
    if wanted:
        missing = {texture: path for texture, path in missing.items() if texture.casefold() in wanted}
    groups = [[texture] for texture in sorted(missing)] if each else [sorted(missing)]
    renders = work / "renders"
    renders.mkdir(exist_ok=True)
    jobs = {"A": {"blend": str(blend_a), "renders": str(renders)}}
    sides = {}
    for number, textures in enumerate(groups, 1):
        side = "B%d" % number
        copy_b = work / side / source.name
        if not copy_b.exists():
            shutil.copytree(source, copy_b)
        for texture in textures:
            checker_png(copy_b / os.path.relpath(missing[texture], copy_a))
        blend_b, status_b, log_b, seconds_b = run_worker(root, game, copy_b, work / ("out_" + side), reuse)
        # Each stand-in must have been found by setup B, or B proves nothing about it.
        still_missing = missing_inside(report.build_report(status_b, log_b), copy_b)
        sides[side] = {"textures": textures, "state": status_b.get("state"), "setup_seconds": round(seconds_b),
                       "found_when_present": {texture: texture not in still_missing for texture in textures}}
        jobs[side] = {"blend": str(blend_b), "renders": str(renders), "stand_ins": textures}
    (work / "render_jobs.json").write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    with gpu_lock(lock):
        blender_step("--render", work / "render_jobs.json", work / "render_out.json")
    rendered = json.loads((work / "render_out.json").read_text(encoding="utf-8"))
    pairs = {"%s|%s" % (side, shot): (rendered["A"]["renders"][shot], rendered[side]["renders"][shot])
             for side in sides for shot in ("body", "face")}
    (work / "diff_jobs.json").write_text(json.dumps(pairs, indent=1), encoding="utf-8")
    blender_step("--diff", work / "diff_jobs.json", work / "diff_out.json")
    diffs = json.loads((work / "diff_out.json").read_text(encoding="utf-8"))
    harmless = {}
    for side, item in sides.items():
        shots = {shot: diffs["%s|%s" % (side, shot)] for shot in ("body", "face")}
        # A render that shows little of the character proves nothing: the body must fill MIN_BODY of its frame.
        framed = shots["body"]["character_share"] >= MIN_BODY and shots["face"]["character_share"] >= MIN_FACE
        identical = framed and all(shot["pixels_changed"] == 0 and shot["same_size"] for shot in shots.values())
        sampled = rendered[side]["sampled"]
        item.update(diff=shots, framed=framed, renders_identical=identical, sampled_when_present=sampled)
        for texture in item["textures"]:
            harmless[texture] = item["found_when_present"][texture] and framed and (
                texture not in sampled or identical)
    return {"character": name, "game": game, "state_a": status_a.get("state"), "setup_seconds_a": round(seconds_a),
            "missing": sorted(missing), "copies": sides, "harmless": harmless}


def main():
    argv = sys.argv[1:]
    root = Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path(__file__).resolve().parents[3]
    names = [argv[i + 1].upper() for i, arg in enumerate(argv[:-1]) if arg == "--character"] or ["CHANGLI"]
    work = Path(argv[argv.index("--work") + 1]) if "--work" in argv else Path(tempfile.mkdtemp(prefix="q21_cmp_"))
    target = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    only = [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == "--texture"]
    results = {}
    for name in names:
        results[name] = found = measure(root, name, work / name, reuse="--reuse" in argv, only=only,
                                        each="--each" in argv, lock="--no-lock" not in argv)
        print("METRIC q21_render %s %s" % (name, json.dumps(found, sort_keys=True)), flush=True)
    if target is not None:
        target.write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    if "--render" in sys.argv:
        _render_inside(sys.argv[sys.argv.index("--render") + 1:])
    elif "--diff" in sys.argv:
        _diff_inside(sys.argv[sys.argv.index("--diff") + 1:])
    else:
        main()
