# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-01: the walk's swinging hands stay off the hips (Kyoushvi, 2 Dec 2026: "swing tangan default masih menabrak
pinggang", Kay, Casual Female walk).

Measured on the deformed meshes (armature only; other modifiers off while measuring, the file is never saved): the
closest any hand/forearm point (vertices weighted most to DEF-forearm / DEF-hand / fingers or their child deform
bones, such as forearm twists and sleeve cuffs) comes to a hip or thigh point (DEF-spine, DEF-spine.001, DEF-pelvis,
DEF-thigh or their child deform bones) over one walk cycle, every second frame, per side.
Real characters from test-runs (KYOUSHVI_TEST_RUNS, skipped when R101_SKIP_HARNESS=1): Kay (Kyoushvi's report),
Yvonne and Xiaoke (Endfield), plus Mint and Changli (already-clear check). Also runs a synthetic Rigify Hero check
so the test still validates every criterion when harness files are skipped.

Pass marks (not from arm_clearance):
- Keep Hands off Hips keeps every hand >= 1 cm off the hips on Kay, Yvonne, Xiaoke (and a wide-hipped synthetic rig);
- with it off Kay's hands come closer than 1 cm (Kyoushvi's report reproduced);
- already-clear characters (Mint, Changli, slim synthetic Hero) add <= 6 degrees;
- Arm Spread 10 moves the hands > 5 mm further out;
- Make Walk overhead on Kay (with caching) is < 1.0 s.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w_01_arm_clearance_blender.py
    W01_NUMBERS=1 ...   print the distances only
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="w01_arm_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants  # noqa: E402

TEST_RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
SKIP_HARNESS = os.environ.get("R101_SKIP_HARNESS") == "1"
CHARACTERS = (
    ("Kay", TEST_RUNS / "ARKNIGHTS_ENDFIELD" / "Kay_result.blend"),
    ("Yvonne", TEST_RUNS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"),
    ("Xiaoke", TEST_RUNS / "ARKNIGHTS_ENDFIELD" / "Xiaoke_result.blend"),
)
CLEAR_CHARS = (
    ("Mint", TEST_RUNS / "runs2" / "NTE_MINT_SWIMSUIT" / "Mint_result.blend"),
    ("Changli", TEST_RUNS / "WUTHERING_WAVES" / "Changli_result.blend"),
)
NUMBERS = bool(os.environ.get("W01_NUMBERS"))
CLEAR = 0.01     # metres (W-01.md: >= 1 cm)
SPREAD_GAIN = 0.005  # metres (W-01.md: Arm Spread 10 raises clearance > 5 mm)
ALREADY_CLEAR_MAX_DEG = 6  # degrees (W-01.md: <= 6 degrees on already-clear characters)
KAY_OVERHEAD_MAX_S = 1.0   # seconds (W-01.md: Make Walk time rises < 1 s on Kay)
failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % (detail,) if detail else ""), flush=True)
    if not ok:
        failures.append(label)


def _bone_kind(bones, name):
    """Independent bone-hierarchy classifier (does not import arm_clearance)."""
    bone = bones.get(name)
    if bone is None or not bone.use_deform:
        return None
    cur = bone
    while cur is not None:
        n = cur.name
        if n.startswith(("DEF-forearm", "DEF-hand", "DEF-f_", "DEF-thumb", "DEF-palm")):
            return "L" if (n.endswith(".L") or ".L." in n) else "R" if (n.endswith(".R") or ".R." in n) else None
        if n.startswith(("DEF-upper_arm", "DEF-shoulder", "DEF-spine.002", "DEF-shin", "DEF-foot", "DEF-toe")):
            return None
        if n in ("DEF-spine", "DEF-spine.001") or n.startswith(("DEF-pelvis", "DEF-thigh")):
            return "hips"
        cur = cur.parent
    return None


def classify(rig):
    """{mesh: {"hips": [indices], "L": [...], "R": [...]}} by each vertex's strongest deforming bone."""
    found = {}
    bones = rig.data.bones
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not obj.visible_get():
            continue
        if not any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers):
            continue
        deform = {group.index: _bone_kind(bones, group.name) for group in obj.vertex_groups
                  if group.name in bones and bones[group.name].use_deform}
        if not any(deform.values()):
            continue
        sets = {"hips": [], "L": [], "R": []}
        for vertex in obj.data.vertices:
            best = max(((e.weight, e.group) for e in vertex.groups if e.group in deform), default=(0.0, None))[1]
            kind = deform.get(best)
            if kind:
                sets[kind].append(vertex.index)
        if any(sets.values()):
            for modifier in obj.modifiers:
                if modifier.type != "ARMATURE":
                    modifier.show_viewport = False   # measure the skin, not outlines or thickness
            found[obj] = {kind: indices[::max(1, len(indices) // 3000)] for kind, indices in sets.items()}
    return found


def closest(rig, start, end):
    """{"L": metres, "R": metres}: the closest a hand comes to the hips over frames start..end (every 2nd)."""
    scene = bpy.context.scene
    sets = classify(rig)
    best = {"L": float("inf"), "R": float("inf")}
    for frame in range(int(start), int(end) + 1, 2):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        points = {"hips": [], "L": [], "R": []}
        for obj, kinds in sets.items():
            mesh = obj.evaluated_get(graph).data
            world = obj.matrix_world
            for kind, indices in kinds.items():
                points[kind].extend(world @ mesh.vertices[i].co for i in indices if i < len(mesh.vertices))
        if not points["hips"]:
            continue
        tree = KDTree(len(points["hips"]))
        for index, point in enumerate(points["hips"]):
            tree.insert(point, index)
        tree.balance()
        for side in ("L", "R"):
            for point in points[side]:
                best[side] = min(best[side], tree.find(point)[2])
    return best


def _box_mesh(name, rig, boxes, steps=5):
    """Build a rigged mesh of subdivided boxes (dense surface points for KDTree): [(center, half, vg_name)]."""
    verts, weights = [], []
    for center, half, vg in boxes:
        grid = [(-1.0 + 2.0 * i / steps) for i in range(steps + 1)]
        for ix, sx in enumerate(grid):
            for iy, sy in enumerate(grid):
                for iz, sz in enumerate(grid):
                    if ix in (0, steps) or iy in (0, steps) or iz in (0, steps):
                        verts.append((center.x + sx * half.x, center.y + sy * half.y, center.z + sz * half.z))
                        weights.append(vg)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], [])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for vg_name in sorted(set(weights)):
        group = obj.vertex_groups.new(name=vg_name)
        idx = [i for i, w in enumerate(weights) if w == vg_name]
        group.add(idx, 1.0, "REPLACE")
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    return obj


def _make_walk(rig, clear=True, spread=0.0):
    from setup_wizard.kyoushvi import character, results, walk_generator
    scene = bpy.context.scene
    character.pick(bpy.context, rig)
    scene.ky_chest_bounce = False
    scene.ky_walk_style, scene.ky_walk_body, scene.ky_walk_mode = "CASUAL", "FEMALE", "IN_PLACE"
    scene.ky_walk_cycles = 1
    scene.ky_walk_arm_clear, scene.ky_walk_arm_spread = clear, spread
    scene.frame_set(scene.frame_start)
    t0 = time.perf_counter()
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    dt = time.perf_counter() - t0
    if not ok:
        raise RuntimeError("Make Walk: %s" % text)
    start, end = results.frame_range(rig, "walk")
    raw = rig.get("ky_walk_record", "")
    rec = json.loads(raw) if isinstance(raw, str) and raw else {}
    return start, end, dt, rec, walk_generator.params_from_scene(scene)


def walk(path, clear=True, spread=0.0):
    """Open the character (never saved), Make Walk Casual Female in place, and measure one cycle."""
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    rig = next(obj for obj in scene.objects if obj.type == "ARMATURE" and "foot_ik.L" in obj.pose.bones)
    start, end, dt, rec, _params = _make_walk(rig, clear=clear, spread=spread)
    return closest(rig, start, end), dt, rec


invariants.enable_addon()

if not hasattr(bpy.types.Scene, "ky_walk_arm_clear"):
    check("Keep Hands off Hips exists (Scene.ky_walk_arm_clear)", False)
    print("SUMMARY %d failed" % len(failures))
    sys.exit(1)

# ---- 1. Synthetic Rigify Hero checks (always run, even with --skip-harness) ----
from setup_wizard.kyoushvi import arm_clearance, walk_generator  # noqa: E402

ctx = invariants.open_file(invariants.base_file(WORK, 30, seeded=False))
hero = ctx.hero
for obj in list(bpy.context.scene.objects):
    if obj.type == "MESH":
        obj.hide_viewport = True  # isolate our controlled hip + hand test meshes

spine = hero.data.bones["DEF-spine"]
hand_l = hero.data.bones["DEF-hand.L"]
hand_r = hero.data.bones["DEF-hand.R"]
hip_c = (spine.head_local + spine.tail_local) * 0.5
hand_l_c = (hand_l.head_local + hand_l.tail_local) * 0.5
hand_r_c = (hand_r.head_local + hand_r.tail_local) * 0.5

# 1a. Slim hips (already clear): extra <= 6 deg, Arm Spread 10 widens distance > 5 mm
arm_clearance._CACHE.clear()
slim = _box_mesh("W01_Slim", hero, [
    (hip_c, Vector((0.08, 0.08, 0.14)), "DEF-spine"),
    (hand_l_c, Vector((0.03, 0.04, 0.06)), "DEF-hand.L"),
    (hand_r_c, Vector((0.03, 0.04, 0.06)), "DEF-hand.R"),
])
p = walk_generator.params_from_scene(ctx.scene)
p.update(style="CASUAL", body="FEMALE", arm_clear=True, arm_spread=0.0)
facts_slim = walk_generator.make_walk(hero, 1, p, forward=False, cycles=1)
slim_extra = max(facts_slim["arm_extra"].values(), default=0)
s1, e1, _dt1, _r1, _ = _make_walk(hero, clear=True, spread=0.0)
d_slim_0 = min(closest(hero, s1, e1).values())
s2, e2, _dt2, _r2, _ = _make_walk(hero, clear=True, spread=10.0)
d_slim_10 = min(closest(hero, s2, e2).values())
if not NUMBERS:
    check("Hero slim (already clear): extra <= 6 degrees", slim_extra <= ALREADY_CLEAR_MAX_DEG,
          "%s deg" % (facts_slim["arm_extra"],))
    check("Hero slim: Arm Spread 10 holds hands > 5 mm further out", d_slim_10 > d_slim_0 + SPREAD_GAIN,
          "%.4f -> %.4f m" % (d_slim_0, d_slim_10))
bpy.data.objects.remove(slim, do_unlink=True)

# 1b. Wide hips/skirt: off cuts in (< 1 cm), on clears (>= 1 cm)
arm_clearance._CACHE.clear()
arm_l = hero.data.bones["DEF-upper_arm.L"]
# Place the hip/skirt half-width right where the lowered hand swings at Female 8 deg so off clearly cuts in.
drop_x = arm_l.head_local.x + (arm_l.head_local.z - hand_l_c.z) * 0.14
wide = _box_mesh("W01_Wide", hero, [
    (hip_c + Vector((0.0, 0.0, -0.10)), Vector((drop_x + 0.02, 0.14, 0.24)), "DEF-spine"),
    (hand_l_c, Vector((0.04, 0.05, 0.08)), "DEF-hand.L"),
    (hand_r_c, Vector((0.04, 0.05, 0.08)), "DEF-hand.R"),
])
so, eo, _dto, _ro, _ = _make_walk(hero, clear=False, spread=0.0)
d_wide_off = min(closest(hero, so, eo).values())
sn, en, _dtn, _rn, _ = _make_walk(hero, clear=True, spread=0.0)
d_wide_on = min(closest(hero, sn, en).values())
sw, ew, _dtw, _rw, _ = _make_walk(hero, clear=True, spread=10.0)
d_wide_sp = min(closest(hero, sw, ew).values())
print("NUMBERS Hero_wide: off %.4f m, on %.4f m, spread 10 %.4f m" % (d_wide_off, d_wide_on, d_wide_sp), flush=True)
if not NUMBERS:
    check("Hero wide: without Keep Hands off Hips hands cut in (< 1 cm)", d_wide_off < CLEAR, "%.4f m" % d_wide_off)
    check("Hero wide: Keep Hands off Hips keeps both hands >= 1 cm off hips", d_wide_on >= CLEAR, "%.4f m" % d_wide_on)
    check("Hero wide: Arm Spread 10 holds hands > 5 mm further out", d_wide_sp > d_wide_on + SPREAD_GAIN,
          "%.4f -> %.4f m" % (d_wide_on, d_wide_sp))

# ---- 2. Real harness characters (Kay, Yvonne, Xiaoke + Mint, Changli) ----
if SKIP_HARNESS:
    print("SKIP real characters (R101_SKIP_HARNESS=1)", flush=True)
else:
    for name, path in CHARACTERS:
        if not path.is_file():
            print("SKIP %s: %s not found" % (name, path), flush=True)
            continue
        arm_clearance._CACHE.clear()
        off, dt_off, _ = walk(path, clear=False)
        arm_clearance._CACHE.clear()
        on, dt_cold, _ = walk(path, clear=True)
        # Warm run in the same open file (cache hit)
        scene = bpy.context.scene
        rig = next(obj for obj in scene.objects if obj.type == "ARMATURE" and "foot_ik.L" in obj.pose.bones)
        _s, _e, dt_warm, _rec, _ = _make_walk(rig, clear=True, spread=0.0)
        wide_d, _dt_w, _ = walk(path, clear=True, spread=10.0)
        near_off, near_on, near_wide = min(off.values()), min(on.values()), min(wide_d.values())
        print("NUMBERS %s: off %.4f m, on %.4f m, spread 10 %.4f m (per side off %s on %s) "
              "time off %.3fs cold %.3fs (+%.3fs) warm %.3fs (+%.3fs)" % (
                  name, near_off, near_on, near_wide, {k: round(v, 4) for k, v in off.items()},
                  {k: round(v, 4) for k, v in on.items()}, dt_off, dt_cold, dt_cold - dt_off,
                  dt_warm, dt_warm - dt_off), flush=True)
        if NUMBERS:
            continue
        check("%s: Keep Hands off Hips keeps both hands >= %.0f cm off the hips" % (name, CLEAR * 100),
              near_on >= CLEAR, "%.4f m" % near_on)
        if name == "Kay":
            check("Kay: without it the hands cut in (Kyoushvi's report)", near_off < CLEAR, "%.4f m" % near_off)
            check("Kay: Make Walk overhead < %.1f s (cold +%.3fs, warm +%.3fs)" % (
                KAY_OVERHEAD_MAX_S, dt_cold - dt_off, dt_warm - dt_off),
                (dt_cold - dt_off) < KAY_OVERHEAD_MAX_S and (dt_warm - dt_off) < KAY_OVERHEAD_MAX_S)
        check("%s: Arm Spread 10 holds the hands further out" % name, near_wide > near_on + SPREAD_GAIN,
              "%.4f -> %.4f m" % (near_on, near_wide))

    for name, path in CLEAR_CHARS:
        if not path.is_file():
            print("SKIP %s: %s not found" % (name, path), flush=True)
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        rig = next(obj for obj in scene.objects if obj.type == "ARMATURE" and "foot_ik.L" in obj.pose.bones)
        scene.ky_walk_style, scene.ky_walk_body, scene.ky_walk_mode = "CASUAL", "FEMALE", "IN_PLACE"
        params = walk_generator.params_from_scene(scene)
        params.update(arm_clear=True, arm_spread=0.0)
        arm_clearance._CACHE.clear()
        facts = walk_generator.make_walk(rig, 1, params, forward=False, cycles=1)
        pushed = facts["arm_extra"]
        print("NUMBERS %s (already clear): arm_extra=%s" % (name, pushed), flush=True)
        if not NUMBERS:
            check("%s (already clear): Keep Hands off Hips adds <= %d degrees" % (name, ALREADY_CLEAR_MAX_DEG),
                  max(pushed.values(), default=0) <= ALREADY_CLEAR_MAX_DEG, str(pushed))

print("SUMMARY %d failed" % len(failures), flush=True)
sys.exit(1 if failures else 0)
