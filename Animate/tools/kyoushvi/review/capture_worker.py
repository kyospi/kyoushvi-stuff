# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Windowed Blender capture worker for the P0-07 visual review pack (SETUP-06, PRODUCT-07).

Launched by tools/kyoushvi/review/pack.py via tools/kyoushvi/windowed/_boot.py under GpuLock and
an isolated temporary BLENDER_USER_CONFIG. Opens the P0-04 harness `*_result.blend` strictly
read-only (never calls save_mainfile; exits via os._exit so no quit dialog appears).

Captures per character:
- 3 transparent-film EEVEE views (front, 3/4, face) saved as clean PNGs for pixel gate & ΔE/SSIM
- 1 stitched horizontal contact sheet (`<char>_contact.png`)
- 1 short 360° Material Preview turntable MP4 at 540x960 (`<char>_turntable.mp4`)
- 1 3-second Material Preview playblast MP4 at 540x960 per affected feature (`playblasts/<char>_<feat>.mp4`)

Pure helper functions (framing, stitching) are also imported and tested headless by
tests/kyoushvi/p0_07_review_blender.py.
"""
import argparse
import json
import math
import os
import sys
import threading
import time
import traceback
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

EYE_BONE_PAIRS = (
    ("ORG-eye.L", "ORG-eye.R"),
    ("Eye.L", "Eye.R"),
    ("Bon_eyeball_L", "Bon_eyeball_R"),
    ("eye.L", "eye.R"),
)
HEAD_BONES = ("head", "DEF-head", "ORG-head", "Head", "Bip001Head")
OUTLINE_WORDS = ("outline", "描边")
DEFAULT_VIEW_SIZE = (360, 640)
DEFAULT_PLAYBLAST_SIZE = (540, 960)
DEFAULT_SECONDS = 3.0
DEFAULT_TURNTABLE_SECONDS = 3.0
WATCHDOG_SECONDS = 35 * 60


def parse_worker_args(argv):
    parser = argparse.ArgumentParser(description="P0-07 Blender capture worker")
    parser.add_argument("--case-key", required=True)
    parser.add_argument("--character", required=True)
    parser.add_argument("--blend", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--features", default="walk")
    parser.add_argument("--view-width", type=int, default=DEFAULT_VIEW_SIZE[0])
    parser.add_argument("--view-height", type=int, default=DEFAULT_VIEW_SIZE[1])
    parser.add_argument("--playblast-width", type=int, default=DEFAULT_PLAYBLAST_SIZE[0])
    parser.add_argument("--playblast-height", type=int, default=DEFAULT_PLAYBLAST_SIZE[1])
    parser.add_argument("--seconds", type=float, default=DEFAULT_SECONDS)
    parser.add_argument("--turntable-seconds", type=float, default=DEFAULT_TURNTABLE_SECONDS)
    parser.add_argument("--force-jonn", action="store_true")
    parser.add_argument("--jonn-blend", default="")
    parser.add_argument("--skip-turntable", action="store_true")
    parser.add_argument("--skip-playblasts", action="store_true")
    return parser.parse_args(argv)


def _eevee_engine():
    import bpy
    items = [item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    return next((item for item in items if "EEVEE" in item), "BLENDER_EEVEE_NEXT")


def evaluated_mesh_stats(meshes):
    """Return (total_verts, low_xyz, high_xyz) across evaluated meshes (including GN instances)."""
    import bpy
    from mathutils import Vector

    depsgraph = bpy.context.evaluated_depsgraph_get()
    total_verts = 0
    corners = []
    mesh_set = set(meshes)

    for obj in meshes:
        ev = obj.evaluated_get(depsgraph)
        try:
            mesh = ev.to_mesh()
            if mesh is not None:
                total_verts += len(mesh.vertices)
                ev.to_mesh_clear()
        except RuntimeError as exc:
            print("WARN evaluated_mesh_stats %s: %s" % (obj.name, exc), flush=True)
        for corner in ev.bound_box:
            corners.append(ev.matrix_world @ Vector(corner))

    # Count Geometry Nodes instances (WuWa characters output vertices as instances)
    for inst in depsgraph.object_instances:
        if not inst.is_instance:
            continue
        parent = getattr(inst, "parent", None)
        orig_parent = parent.original if parent is not None else None
        if orig_parent not in mesh_set:
            continue
        inst_obj = inst.object
        if inst_obj is None or inst_obj.type != "MESH":
            continue
        try:
            mesh = inst_obj.to_mesh()
            if mesh is not None:
                total_verts += len(mesh.vertices)
                inst_obj.to_mesh_clear()
        except RuntimeError as exc:
            print("WARN evaluated_mesh_stats instance %s: %s" % (inst_obj.name, exc), flush=True)
        for corner in inst_obj.bound_box:
            corners.append(inst.matrix_world @ Vector(corner))

    if not corners:
        return total_verts, Vector((-0.5, -0.5, 0.0)), Vector((0.5, 0.5, 1.7))
    low = Vector((min(p.x for p in corners), min(p.y for p in corners), min(p.z for p in corners)))
    high = Vector((max(p.x for p in corners), max(p.y for p in corners), max(p.z for p in corners)))
    return total_verts, low, high


def find_face_center(rig, low, high):
    """World-space center of the character's eyes/face, falling back to upper bounding box."""
    from mathutils import Vector

    if rig is not None and rig.type == "ARMATURE":
        world = rig.matrix_world
        for left_name, right_name in EYE_BONE_PAIRS:
            if left_name in rig.data.bones and right_name in rig.data.bones:
                mid = (rig.data.bones[left_name].head_local + rig.data.bones[right_name].head_local) / 2.0
                return world @ mid - Vector((0.0, 0.0, 0.02))
        for bone_name in HEAD_BONES:
            if bone_name in rig.pose.bones:
                pb = rig.pose.bones[bone_name]
                return world @ ((pb.head + pb.tail) * 0.5)
    height = max(0.2, high.z - low.z)
    return Vector(((low.x + high.x) * 0.5, (low.y + high.y) * 0.5, high.z - height * 0.12))


def rig_forward_dir(rig):
    """Unit horizontal forward vector (characters face -Y in rig space)."""
    from mathutils import Vector

    if rig is not None:
        vec = rig.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))
        vec.z = 0.0
        if vec.length > 1e-4:
            return vec.normalized()
    return Vector((0.0, -1.0, 0.0))


def _ensure_camera(scene, name="P007_ReviewCam"):
    import bpy

    cam_obj = bpy.data.objects.get(name)
    if cam_obj is None or cam_obj.type != "CAMERA":
        cam_data = bpy.data.cameras.new(name)
        cam_obj = bpy.data.objects.new(name, cam_data)
        scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 100.0
    return cam_obj


def place_view_camera(scene, rig, low, high, view_name, aspect_w_over_h=360.0 / 640.0):
    """Aim the review camera for 'front', 'three_quarter', or 'face'."""
    from mathutils import Matrix, Vector

    cam = _ensure_camera(scene)
    center = (low + high) * 0.5
    height = max(0.3, high.z - low.z)
    width = max(0.2, high.x - low.x)
    forward = rig_forward_dir(rig)

    if view_name == "face":
        target = find_face_center(rig, low, high)
        cam.data.type = "PERSP"
        cam.data.lens = 85.0
        dist = max(0.55, height * 0.42)
        cam.location = target + forward * dist
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        return cam

    angle_rad = math.radians(35.0) if view_name == "three_quarter" else 0.0
    rotated_fwd = (Matrix.Rotation(angle_rad, 3, "Z") @ forward).normalized()
    cam.data.type = "PERSP"
    cam.data.lens = 50.0
    cam.data.sensor_fit = "AUTO"
    # In Blender sensor_fit='AUTO', sensor_width applies to the longer frame edge.
    if aspect_w_over_h < 1.0:
        sensor_v = cam.data.sensor_width
        sensor_h = cam.data.sensor_width * aspect_w_over_h
    else:
        sensor_h = cam.data.sensor_width
        sensor_v = cam.data.sensor_width / max(0.1, aspect_w_over_h)
    half_tan_v = (sensor_v * 0.5) / cam.data.lens
    half_tan_h = (sensor_h * 0.5) / cam.data.lens
    depth = max(0.1, high.y - low.y)
    span_w = max(width, depth)
    dist_h = (height * 1.18) / (2.0 * half_tan_v)
    dist_w = (span_w * 1.12) / (2.0 * half_tan_h)
    dist = max(dist_h, dist_w, 1.8) + depth * 0.5
    cam.location = center + rotated_fwd * dist + Vector((0.0, 0.0, height * 0.02))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def stitch_contact_sheet(view_paths, out_path, bg_rgb=(20, 22, 28)):
    """Composite ordered view PNGs horizontally onto a dark neutral background (pure Python/numpy)."""
    from tools.kyoushvi.review import metrics

    panels = []
    for p in view_paths:
        w, h, ch, raw = metrics.read_png(p)
        panels.append((w, h, ch, raw))
    if not panels:
        raise ValueError("no view panels to stitch")
    h = max(p[1] for p in panels)
    gap = 6
    total_w = sum(p[0] for p in panels) + gap * (len(panels) - 1)
    canvas = bytearray(bytes(bg_rgb) * (total_w * h))

    x_cursor = 0
    for w, ph, ch, raw in panels:
        y_off = (h - ph) // 2
        for y in range(ph):
            dst_row = ((y + y_off) * total_w + x_cursor) * 3
            src_row = y * w * ch
            for x in range(w):
                si = src_row + x * ch
                di = dst_row + x * 3
                r, g, b = raw[si], raw[si + 1], raw[si + 2]
                if ch == 4:
                    a = raw[si + 3]
                    if a == 255:
                        canvas[di], canvas[di + 1], canvas[di + 2] = r, g, b
                    elif a > 0:
                        inv = 255 - a
                        canvas[di] = (r * a + bg_rgb[0] * inv) // 255
                        canvas[di + 1] = (g * a + bg_rgb[1] * inv) // 255
                        canvas[di + 2] = (b * a + bg_rgb[2] * inv) // 255
                else:
                    canvas[di], canvas[di + 1], canvas[di + 2] = r, g, b
        x_cursor += w + gap

    return metrics.write_png(out_path, total_w, h, bytes(canvas), channels=3)


def _render_view_png(scene, out_path, width, height):
    import bpy

    render = scene.render
    render.engine = _eevee_engine()
    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = 8
    render.resolution_x = int(width)
    render.resolution_y = int(height)
    render.resolution_percentage = 100
    render.film_transparent = True
    render.use_compositing = False
    render.use_stamp = False
    render.image_settings.media_type = "IMAGE"
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.image_settings.color_depth = "8"
    render.use_file_extension = False
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def _view3d_context():
    import bpy

    window = bpy.context.window_manager.windows[0]
    areas = [a for a in window.screen.areas if a.type == "VIEW_3D"]
    if not areas:
        biggest = max(window.screen.areas, key=lambda a: a.width * a.height)
        biggest.type = "VIEW_3D"
        areas = [biggest]
    area = max(areas, key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == "WINDOW")
    return window, area, region


def _record_playblast(scene, out_mp4, first, last, width, height):
    import bpy

    render = scene.render
    render.resolution_x = int(width)
    render.resolution_y = int(height)
    render.resolution_percentage = 100
    render.image_settings.media_type = "VIDEO"
    render.image_settings.file_format = "FFMPEG"
    render.ffmpeg.format = "MPEG4"
    render.ffmpeg.codec = "H264"
    render.ffmpeg.constant_rate_factor = "HIGH"
    render.ffmpeg.audio_codec = "NONE"
    render.use_file_extension = False
    Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
    if Path(out_mp4).exists():
        Path(out_mp4).unlink()
    render.filepath = str(out_mp4)
    scene.frame_start = int(first)
    scene.frame_end = int(last)
    scene.use_preview_range = False

    window, area, region = _view3d_context()
    space = area.spaces.active
    space.shading.type = "MATERIAL"
    space.overlay.show_overlays = False
    space.show_gizmo = False
    space.region_3d.view_perspective = "CAMERA"
    with bpy.context.temp_override(window=window, area=area, region=region, screen=window.screen):
        result = bpy.ops.render.opengl(animation=True, view_context=True)
    if not Path(out_mp4).is_file() or Path(out_mp4).stat().st_size == 0:
        raise RuntimeError("playblast did not write MP4 to %s (opengl=%s)" % (out_mp4, sorted(result)))


def _record_turntable(scene, rig, low, high, out_mp4, width, height, seconds):
    from mathutils import Matrix, Vector

    fps = scene.render.fps / scene.render.fps_base
    n_frames = max(12, int(round(seconds * fps)))
    first = 1
    last = first + n_frames - 1

    cam = place_view_camera(scene, rig, low, high, "front", aspect_w_over_h=width / float(height))
    center = (low + high) * 0.5
    base_offset = cam.location - center
    base_z = cam.location.z
    horiz = Vector((base_offset.x, base_offset.y, 0.0))

    cam.animation_data_clear()
    for step in range(n_frames):
        frame = first + step
        angle = 2.0 * math.pi * (step / float(n_frames))
        rot_offset = Matrix.Rotation(angle, 3, "Z") @ horiz
        cam.location = Vector((center.x + rot_offset.x, center.y + rot_offset.y, base_z))
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=frame)
        cam.keyframe_insert("rotation_euler", frame=frame)

    _record_playblast(scene, out_mp4, first, last, width, height)


def _apply_forced_jonn(scene, rig, jonn_override=""):
    from setup_wizard.kyoushvi import shader_choice

    candidates = []
    if jonn_override:
        candidates.append(jonn_override)
    found = shader_choice.find_jonn(scene)
    if found:
        candidates.append(found)
    assets_root = os.environ.get("ANIMATE_ASSETS", r"E:\Keshii\Ngedit\3D Asset")
    candidates.append(os.path.join(assets_root, "WUWA", "SHADER", "JONN_WW_SHADER_1.4.blend"))

    jonn_path = next((p for p in candidates if p and os.path.isfile(p)), None)
    if not jonn_path:
        raise FileNotFoundError("Jonn shader .blend not found (checked %s)" % candidates)
    facts = shader_choice.apply_jonn(scene, rig, jonn_path)
    return jonn_path, facts


def _run_op(name, **kwargs):
    import bpy

    res = getattr(bpy.ops.kyoushvi, name)(**kwargs)
    if "FINISHED" not in res:
        raise RuntimeError("kyoushvi.%s returned %s" % (name, sorted(res)))
    return sorted(res)


def _setup_feature_for_playblast(scene, rig, low, high, feature, fps):
    """Apply the requested Animate feature to `rig` and return (first_frame, use_shot_ready)."""
    from setup_wizard.kyoushvi import character, face_sliders, hand_sliders

    feat = feature.strip().lower()
    scene_start = scene.frame_start
    setattr(scene, character.CHARACTER_PROP, rig)
    first = scene_start + round(0.5 * fps)

    if feat == "walk":
        scene.ky_walk_mode = "FORWARD"
        _run_op("make_walk_cycle")
        return first, True
    if feat == "dance":
        _run_op("make_bounce")
        return scene_start + round(1.0 * fps), True
    if feat == "idle":
        _run_op("make_idle")
        return scene_start + round(1.0 * fps), True
    if feat == "magic":
        scene.ky_walk_mode = "FORWARD"
        _run_op("make_walk_cycle")
        _run_op("magic")
        return first, True
    if feat == "spring":
        scene.ky_walk_mode = "FORWARD"
        _run_op("make_walk_cycle")
        scene.ky_spring_collide = True
        _run_op("bake_spring")
        return first, True
    if feat == "chest":
        scene.ky_chest_bounce = True
        scene.ky_walk_style = "HAPPY"
        _run_op("make_walk_cycle")
        _run_op("bake_chest")
        return first, True
    if feat == "hands":
        _run_op("hands_set_up")
        _run_op("hands_relax")
        for side in ("L", "R"):
            prop = hand_sliders.prop_name("fist", side)
            home = hand_sliders.home_of(rig, prop)
            if home is not None:
                path = '["%s"]' % prop
                for sec, val in ((0.0, 0.2), (1.2, 1.0), (1.9, 1.0), (3.0, 0.2)):
                    home[prop] = val
                    home.keyframe_insert(path, frame=scene_start + round(sec * fps))
        place_view_camera(scene, rig, low, high, "front")
        return scene_start, False
    if feat == "face":
        face_sliders.set_up(scene, rig)
        place_view_camera(scene, rig, low, high, "face")
        return scene_start, False
    if feat == "repair_look":
        _run_op("repair_look")
        _run_op("make_idle")
        return scene_start + round(1.0 * fps), True
    # Fallback ("look", "setup", or custom change name): gentle idle with shot camera
    _run_op("make_idle")
    return scene_start + round(0.5 * fps), True


def _run_windowed_session(args):
    import addon_utils
    import bpy

    def watchdog():
        time.sleep(WATCHDOG_SECONDS)
        print("FAIL review_capture %s: watchdog timeout after %d s" % (args.character, WATCHDOG_SECONDS), flush=True)
        os._exit(3)

    threading.Thread(target=watchdog, daemon=True).start()
    addon_utils.enable("rigify", default_set=True)
    addon_utils.enable("setup_wizard", default_set=True)
    from setup_wizard.kyoushvi import character, jobs
    from setup_wizard.kyoushvi import performance_mode as pm

    out_dir = Path(args.out).resolve()
    frames_dir = out_dir / "frames" / args.character
    playblasts_dir = out_dir / "playblasts"
    features = [f.strip() for f in args.features.split(",") if f.strip()] if args.features else []

    def open_fresh():
        bpy.ops.wm.open_mainfile(filepath=str(Path(args.blend).resolve()), load_ui=False)
        scene = bpy.context.scene
        rigs = pm.find_characters(scene)
        if not rigs:
            raise RuntimeError("no character rig found in %s" % args.blend)
        rig = rigs[0]
        bpy.context.view_layer.objects.active = rig
        setattr(scene, character.CHARACTER_PROP, rig)
        meshes = pm.character_meshes(scene, [rig])
        return scene, rig, meshes

    def steps():
        started = time.perf_counter()
        scene, rig, meshes = open_fresh()
        yield 1.5

        jonn_info = None
        if args.force_jonn:
            jonn_path, jonn_facts = _apply_forced_jonn(scene, rig, args.jonn_blend)
            jonn_info = {"path": jonn_path, "facts": str(jonn_facts)}
            bpy.context.view_layer.update()
            yield 1.0

        eval_verts, low, high = evaluated_mesh_stats(meshes)
        aspect = args.view_width / float(args.view_height)

        view_files = {}
        ordered_views = ("front", "three_quarter", "face")
        for vname in ordered_views:
            place_view_camera(scene, rig, low, high, vname, aspect_w_over_h=aspect)
            bpy.context.view_layer.update()
            vpath = frames_dir / ("%s.png" % vname)
            _render_view_png(scene, vpath, args.view_width, args.view_height)
            view_files[vname] = str(vpath.relative_to(out_dir)).replace("\\", "/")
            yield 0.2

        contact_path = out_dir / ("%s_contact.png" % args.character)
        stitch_contact_sheet([out_dir / view_files[v] for v in ordered_views], contact_path)
        contact_rel = str(contact_path.relative_to(out_dir)).replace("\\", "/")

        turntable_rel = None
        if not args.skip_turntable:
            tt_path = out_dir / ("%s_turntable.mp4" % args.character)
            _record_turntable(
                scene, rig, low, high, tt_path,
                args.playblast_width, args.playblast_height, args.turntable_seconds,
            )
            turntable_rel = str(tt_path.relative_to(out_dir)).replace("\\", "/")
            yield 0.3

        playblast_rels = {}
        if not args.skip_playblasts:
            for feat in features:
                scene, rig, meshes = open_fresh()
                yield 1.0
                if args.force_jonn:
                    _apply_forced_jonn(scene, rig, args.jonn_blend)
                    bpy.context.view_layer.update()
                    yield 0.5
                _, f_low, f_high = evaluated_mesh_stats(meshes)
                fps = scene.render.fps / scene.render.fps_base
                first, use_shot = _setup_feature_for_playblast(scene, rig, f_low, f_high, feat, fps)
                while jobs.busy():
                    yield 0.3
                if use_shot:
                    _run_op("make_shot_ready")
                yield 0.5
                n_frames = max(12, int(round(args.seconds * fps)))
                first = max(scene.frame_start, min(first, scene.frame_end - n_frames + 1))
                last = first + n_frames - 1
                pb_path = playblasts_dir / ("%s_%s.mp4" % (args.character, feat))
                _record_playblast(scene, pb_path, first, last, args.playblast_width, args.playblast_height)
                playblast_rels[feat] = str(pb_path.relative_to(out_dir)).replace("\\", "/")
                yield 0.3

        result = {
            "key": args.case_key,
            "character": args.character,
            "game": args.case_key,
            "blend": str(Path(args.blend).resolve()),
            "evaluated_verts": int(eval_verts),
            "force_jonn": bool(args.force_jonn),
            "jonn_info": jonn_info,
            "views": view_files,
            "contact_sheet": contact_rel,
            "turntable": turntable_rel,
            "playblasts": playblast_rels,
            "seconds": round(time.perf_counter() - started, 2),
        }
        worker_json = out_dir / ("worker_%s.json" % args.character)
        worker_json.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
        print("PASS review_capture %s: verts=%d contact=%s turntable=%s playblasts=%d (%.1f s)" % (
            args.character, eval_verts, contact_rel, bool(turntable_rel), len(playblast_rels), result["seconds"]
        ), flush=True)

    class _Runner:
        def __init__(self):
            self._gen = steps()

        def __call__(self):
            try:
                return next(self._gen)
            except StopIteration:
                os._exit(0)
            except Exception:
                print("FAIL review_capture %s: %s" % (args.character, traceback.format_exc()), flush=True)
                os._exit(1)

    bpy.app.timers.register(_Runner(), first_interval=0.5, persistent=True)


if __name__ == "__main__":
    raw_argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    _run_windowed_session(parse_worker_args(raw_argv))
