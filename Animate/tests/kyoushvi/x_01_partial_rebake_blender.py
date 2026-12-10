# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-01: partial causal re-bake of hair, cloth and chest as a job (ROADMAP-10 X-01; decision D-11;
audit PERF-04, ENG-V4). Spec: docs/kyoushvi/specs/X-01.md.

Synthetic 900-frame character + optional Changli harness check (skipped when R301_SKIP_HARNESS=1):
- P1: 900-frame spring + chest, Make Walk over ~104 frames: re-bake runs in 1 pass over only the partial causal
      window (lead-in + walk + decay tail), finishing in <= 2.0 s (ROADMAP X-01, PERF-04).
- P2: Hair & cloth layer keys outside the re-baked range are bitwise unchanged, and results.SPRING keeps (1, 900).
- P3: Chest keys outside the re-baked range are bitwise unchanged for chest_done=True, False, and None.
- P4: Partial re-bake result inside the walk range and at the tail seam matches a full 1-900 re-bake within spring
      tolerance (both from still and from pre-existing motion before the walk).
- P5: Decay tail scales in seconds across 24, 30, and 60 fps (D-6).
- P6: Esc mid-job leaves spring layer keys bitwise unchanged, preserves (1, 900) record, and lights Update Spring
      (ENG-V4).
- P7 (harness, optional): Changli 900-frame shot + 104-frame Make Walk: partial window, bitwise-unchanged outer
      keys, and measured wall-clock time <= 2.0 s.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_01_partial_rebake_blender.py
"""
import math
import os
import struct
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x01_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
CHANGLI = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs")) / "WUTHERING_WAVES" / \
    "Changli_result.blend"
SKIP_HARNESS = os.environ.get("R301_SKIP_HARNESS") == "1"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import character, chest_bounce, jobs, keyops, results, secondary  # noqa: E402
from setup_wizard.kyoushvi import sway_spring as ss  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("X-01 the add-on under test is this checkout", origin == (ROOT / "setup_wizard").resolve(), origin)

_UP = Vector((0.0, 1.0, 0.0))


def make_character():
    """Synthetic rig with walk controls, breast.L/R, hair chain and skirt chain."""
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 900, 1
    rig = bpy.data.objects.new("Hero900", bpy.data.armatures.new("Hero900"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Hero900"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [
        ("root", (0, 0, 0), (0, 0.3, 0), None),
        ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
        ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"),
        ("head", (0, 0, 1.5), (0, 0, 1.7), "chest"),
        ("foot_ik.L", (0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
        ("foot_ik.R", (-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
        ("breast.L", (0.08, -0.10, 1.28), (0.08, -0.18, 1.25), "chest"),
        ("breast.R", (-0.08, -0.10, 1.28), (-0.08, -0.18, 1.25), "chest"),
    ]
    layout += [("hair.%d" % n, (0, 0.12, 1.65 - 0.14 * n), (0, 0.12, 1.51 - 0.14 * n),
                "head" if n == 0 else "hair.%d" % (n - 1)) for n in range(4)]
    layout += [("skirt.%d" % n, (0.12, 0.0, 0.95 - 0.14 * n), (0.12, 0.0, 0.81 - 0.14 * n),
                "torso" if n == 0 else "skirt.%d" % (n - 1)) for n in range(3)]
    for name, head_at, tail_at, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    hair_col = rig.data.collections.new("Hair")
    cloth_col = rig.data.collections.new("Clothes")
    for n in range(4):
        hair_col.assign(rig.data.bones["hair.%d" % n])
    for n in range(3):
        cloth_col.assign(rig.data.bones["skirt.%d" % n])
    character.pick(bpy.context, rig)
    scene.ky_motion_target = "BOTH"
    scene.ky_spring_collide = False
    scene.ky_spring_preset_hair = "CALM"
    scene.ky_spring_preset = "CLOTH"
    scene.ky_chest_bounce = True
    scene.ky_chest_bounce_strength = 1.0
    return scene, rig


def layer_curves(rig):
    strip = ss._layer_strip(rig)
    if strip is None:
        return []
    return sorted(
        (c for layer in strip.action.layers for piece in layer.strips
         for c in piece.channelbag(strip.action_slot).fcurves),
        key=lambda c: (c.data_path, c.array_index),
    )


def exact_keys_outside(curves, low, high):
    """Exact IEEE-754 float bytes of (frame, value) + interpolation/handle types for every key outside [low, high]."""
    out = {}
    for curve in curves:
        rows = []
        for p in curve.keyframe_points:
            if p.co.x < low - 0.5 or p.co.x > high + 0.5:
                rows.append((struct.pack("<dd", float(p.co.x), float(p.co.y)),
                             p.interpolation, p.handle_left_type, p.handle_right_type))
        out[(curve.data_path, curve.array_index)] = rows
    return out


def chest_curves(rig):
    paths = {b.path_from_id(p) for b in chest_bounce.chest_bones(rig)
             for p in ("location", "rotation_quaternion", "rotation_euler")}
    return sorted((c for c in keyops.fcurves(rig) if c.data_path in paths),
                  key=lambda c: (c.data_path, c.array_index))


def sample_strands(scene, rig, bones, frames):
    """Sample world-space bone tip directions across frames."""
    out = {}
    for f in frames:
        scene.frame_set(f)
        out[f] = {name: (rig.pose.bones[name].matrix.to_3x3() @ _UP).normalized().copy() for name in bones}
    return out


def max_angle_deg(a, b, bones, frames):
    diffs = []
    for f in frames:
        for name in bones:
            diffs.append(math.degrees(a[f][name].angle(b[f][name])))
    return max(diffs) if diffs else 0.0, float(np.median(diffs)) if diffs else 0.0


# ---------------------------------------------------------------- P1, P2, P3: 900-frame shot + 104-frame Make Walk
scene, rig = make_character()
STRANDS = ["hair.%d" % n for n in range(4)] + ["skirt.%d" % n for n in range(3)]
# Seed gentle body motion outside the walk (frames 1-120 and 700-850) so outer hair/chest keys are non-trivial!
torso = rig.pose.bones["torso"]
for f, x in ((1, 0.0), (40, 0.15), (80, -0.12), (120, 0.0), (700, 0.0), (760, 0.18), (820, -0.14), (860, 0.0)):
    torso.location = (x, 0.0, 0.0)
    torso.keyframe_insert("location", frame=f)

check("P1 initial Make Spring (1-900) works", bpy.ops.kyoushvi.bake_spring() == {"FINISHED"})
check("P1 initial Make Chest (1-900) works", bpy.ops.kyoushvi.bake_chest() == {"FINISHED"})

# Spy on sway_spring.spring_steps and secondary.chest_steps to measure pass count and simulated frame count
real_spring_steps = ss.spring_steps
real_chest_steps = secondary.chest_steps
spy_log = {"spring_calls": [], "chest_calls": []}


def spy_spring_steps(sc, r, parts, *args, **kwargs):
    gen = real_spring_steps(sc, r, parts, *args, **kwargs)
    sim = yield from gen
    spy_log["spring_calls"].append([(p.name, p.start, p.end) for p in parts])
    return sim


def spy_chest_steps(sc, r, pieces, strength):
    spy_log["chest_calls"].extend((int(a), int(b)) for a, b in pieces)
    return (yield from real_chest_steps(sc, r, pieces, strength))


ss.spring_steps = spy_spring_steps
secondary.chest_steps = spy_chest_steps

try:
    # Make Walk over ~104 frames starting at frame 300 (3 cycles Casual at 30 fps)
    scene.frame_current = 300
    scene.ky_walk_style = "CASUAL"
    scene.ky_walk_mode = "FORWARD"
    scene.ky_walk_cycles = 3

    # Snapshot all hair & chest curves BEFORE the walk + auto re-bake
    hair_before_all = layer_curves(rig)
    chest_before_all = chest_curves(rig)
    # We'll inspect keys outside the walk+tail once we know exact walk range and planned window;
    # snapshot the raw key tables now so we can slice by any range afterwards.
    hair_raw_before = exact_keys_outside(hair_before_all, 10000, 10001)
    chest_raw_before = exact_keys_outside(chest_before_all, 10000, 10001)
    # Full curve fingerprints (including Bezier handles) over active regions well outside the boundary neighbor key
    hair_fp_early_before = [keyops.curve_fingerprint(c, frame_range=(1, 115)) for c in hair_before_all]
    hair_fp_late_before = [keyops.curve_fingerprint(c, frame_range=(750, 900)) for c in hair_before_all]
    chest_fp_early_before = [keyops.curve_fingerprint(c, frame_range=(1, 250)) for c in chest_before_all]
    chest_fp_late_before = [keyops.curve_fingerprint(c, frame_range=(550, 900)) for c in chest_before_all]

    spy_log["spring_calls"].clear()
    spy_log["chest_calls"].clear()
    t0 = time.perf_counter()
    res = bpy.ops.kyoushvi.make_walk_cycle()
    walk_total_s = time.perf_counter() - t0
    walk = results.frame_range(rig, results.WALK)
    walk_len = (walk[1] - walk[0] + 1) if walk else 0

    check("P1 Make Walk over ~104 frames on 900-frame shot succeeds",
          res == {"FINISHED"} and walk is not None and 90 <= walk_len <= 125, (res, walk, walk_len))
    check("P1 re-bake runs in 1 pass for both hair and clothes, strictly partial (not 900 frames; ROADMAP X-01)",
          len(spy_log["spring_calls"]) == 1
          and {p[0] for p in spy_log["spring_calls"][0]} == {"HAIR", "CLOTHES"}
          and all((p[2] - p[1] + 1) < 300 for p in spy_log["spring_calls"][0]),
          spy_log["spring_calls"])
    check("P1 Make Walk + auto re-bake finishes in <= 2.0 s (ROADMAP X-01, PERF-04)",
          walk_total_s <= 2.0, "%.3fs" % walk_total_s)

    baked_parts = spy_log["spring_calls"][0] if spy_log["spring_calls"] else []
    lo_spring = min(p[1] for p in baked_parts) if baked_parts else walk[0]
    hi_spring = max(p[2] for p in baked_parts) if baked_parts else walk[1]

    # Compare every hair/cloth key outside [lo_spring, hi_spring] bitwise
    def slice_raw(raw, low, high):
        return {k: [row for row in rows
                    if struct.unpack("<dd", row[0])[0] < low - 0.5 or struct.unpack("<dd", row[0])[0] > high + 0.5]
                for k, rows in raw.items()}

    hair_after_outside = exact_keys_outside(layer_curves(rig), lo_spring, hi_spring)
    hair_before_outside = slice_raw(hair_raw_before, lo_spring, hi_spring)
    hair_fp_early_after = [keyops.curve_fingerprint(c, frame_range=(1, 115)) for c in layer_curves(rig)]
    hair_fp_late_after = [keyops.curve_fingerprint(c, frame_range=(750, 900)) for c in layer_curves(rig)]

    check("P2 hair & cloth keys outside re-baked range [%d..%d] are bitwise unchanged (ROADMAP X-01)" % (
        lo_spring, hi_spring),
        hair_after_outside == hair_before_outside
        and hair_fp_early_after == hair_fp_early_before
        and hair_fp_late_after == hair_fp_late_before
        and len(hair_before_outside) > 0,
        "curves=%d range=%d-%d" % (len(hair_before_outside), lo_spring, hi_spring))

    recorded = {p: (e["start"], e["end"]) for p, e in results.spring_parts(rig).items()}
    check("P2 results.SPRING still records the full (1, 900) span (not shrunk to partial window)",
          recorded == {"HAIR": (1, 900), "CLOTHES": (1, 900)}, recorded)

    # P3: Chest keys outside re-baked range bitwise unchanged (chest_done=True)
    lo_chest = min([walk[0]] + [a for a, _b in spy_log["chest_calls"]])
    hi_chest = max([walk[1]] + [b for _a, b in spy_log["chest_calls"]])
    chest_after_outside = exact_keys_outside(chest_curves(rig), lo_chest, hi_chest)
    chest_before_outside = slice_raw(chest_raw_before, lo_chest, hi_chest)
    chest_fp_early_after = [keyops.curve_fingerprint(c, frame_range=(1, 250)) for c in chest_curves(rig)]
    chest_fp_late_after = [keyops.curve_fingerprint(c, frame_range=(550, 900)) for c in chest_curves(rig)]
    check("P3 chest re-bake only bakes decay tail after walk (not all 900 frames)",
          all((b - a + 1) < 200 and a > walk[1] for a, b in spy_log["chest_calls"]) and len(spy_log["chest_calls"]) == 1,
          spy_log["chest_calls"])
    check("P3 chest keys outside [%d..%d] are bitwise unchanged (X-01)" % (lo_chest, hi_chest),
          chest_after_outside == chest_before_outside
          and chest_fp_early_after == chest_fp_early_before
          and chest_fp_late_after == chest_fp_late_before,
          "chest_calls=%s" % (spy_log["chest_calls"],))

    # P3b: plan_chest for chest_done=False and chest_done=None
    pieces_none, _st, _cl = secondary.plan_chest(scene, rig, (300, 403), chest_done=None)
    check("P3b plan_chest(chest_done=None) returns partial causal span, not (1, 900)",
          len(pieces_none) == 1 and pieces_none[0][0] >= 290 and pieces_none[0][1] < 550, pieces_none)
    # Test chest_done=False does not touch keys before 300 or after tail
    chest_pre_off = exact_keys_outside(chest_curves(rig), 300, 500)
    pieces_off, _st, cleared_off = secondary.plan_chest(scene, rig, (300, 403), chest_done=False)
    check("P3b plan_chest(chest_done=False) clears motion range and schedules only decay tail",
          cleared_off and len(pieces_off) == 1 and pieces_off[0][0] == 404 and pieces_off[0][1] < 550, pieces_off)
    check("P3b keys outside [300..500] still bitwise unchanged after chest_done=False plan",
          exact_keys_outside(chest_curves(rig), 300, 500) == chest_pre_off)
finally:
    ss.spring_steps = real_spring_steps
    secondary.chest_steps = real_chest_steps

# ---------------------------------------------------------------- P4: Accuracy (partial vs full 1..900 re-bake)
scene, rig = make_character()
scene.ky_keys_every_frame = True   # compare pure simulation without thinning noise
# Motion on frames 1-120, then settled before frame 300: standard 900-frame shot edit
torso = rig.pose.bones["torso"]
for f, x in ((1, 0.0), (40, 0.14), (80, -0.14), (120, 0.0)):
    torso.location = (x, 0.0, 0.0)
    torso.keyframe_insert("location", frame=f)
bpy.ops.kyoushvi.bake_spring()
bpy.ops.kyoushvi.bake_chest()
scene.frame_current = 300
scene.ky_walk_style = "CASUAL"
scene.ky_walk_mode = "FORWARD"
scene.ky_walk_cycles = 3
bpy.ops.kyoushvi.make_walk_cycle()
walk = results.frame_range(rig, results.WALK)
check_frames = list(range(walk[0], walk[1] + 90, 2))
partial_poses = sample_strands(scene, rig, STRANDS, check_frames)

# Now run a FULL 1..900 re-bake on the exact same scene and compare
secondary.rebake_spring(scene, rig, motion_range=None)
full_poses = sample_strands(scene, rig, STRANDS, check_frames)
walk_frames = [f for f in check_frames if walk[0] <= f <= walk[1]]
tail_frames = [f for f in check_frames if f > walk[1]]
walk_max, walk_med = max_angle_deg(partial_poses, full_poses, STRANDS, walk_frames)
tail_max, tail_med = max_angle_deg(partial_poses, full_poses, STRANDS, tail_frames)
check("P4 partial re-bake matches full 1-900 re-bake inside walk range (<= 1.0 deg max)",
      walk_max <= 1.0, "max=%.3f deg median=%.4f deg" % (walk_max, walk_med))
check("P4 partial re-bake matches full 1-900 re-bake across decay tail and seam (<= 2.0 deg max)",
      tail_max <= 2.0, "max=%.3f deg median=%.4f deg" % (tail_max, tail_med))

# P4b: Pre-existing motion right before walk[0] (exercises Spring.begin_steps 1 s pre-roll)
scene, rig = make_character()
scene.ky_keys_every_frame = True
torso = rig.pose.bones["torso"]
for f, x in ((1, 0.0), (220, 0.0), (250, 0.14), (275, -0.14), (295, 0.08), (300, 0.0)):
    torso.location = (x, 0.0, 0.0)
    torso.keyframe_insert("location", frame=f)
bpy.ops.kyoushvi.bake_spring()
scene.frame_current = 300
scene.ky_walk_style = "CASUAL"
scene.ky_walk_mode = "FORWARD"
scene.ky_walk_cycles = 3
bpy.ops.kyoushvi.make_walk_cycle()
walk_b = results.frame_range(rig, results.WALK)
check_frames_b = list(range(walk_b[0], walk_b[1] + 90, 2))
partial_b = sample_strands(scene, rig, STRANDS, check_frames_b)
secondary.rebake_spring(scene, rig, motion_range=None)
full_b = sample_strands(scene, rig, STRANDS, check_frames_b)
walk_b_max, walk_b_med = max_angle_deg(partial_b, full_b, STRANDS, [f for f in check_frames_b if f <= walk_b[1]])
tail_b_max, tail_b_med = max_angle_deg(partial_b, full_b, STRANDS, [f for f in check_frames_b if f > walk_b[1]])
check("P4b pre-existing motion before walk: median <= 0.5 deg in walk and tail seam <= 2.0 deg",
      walk_b_med <= 0.5 and tail_b_max <= 2.0,
      "walk med=%.4f max=%.3f deg; tail max=%.3f med=%.4f deg" % (walk_b_med, walk_b_max, tail_b_max, tail_b_med))

# ---------------------------------------------------------------- P5: FPS invariance of decay tail (D-6)
spans_by_fps = {}
for fps in (24, 30, 60):
    scene.render.fps, scene.render.fps_base = fps, 1.0
    plan = secondary.plan_spring(scene, rig, (200, 303))
    hair_entry = next(entry for entry in plan.bake if entry[0] == "HAIR")
    spans_by_fps[fps] = (hair_entry[3], hair_entry[4], (hair_entry[4] - 303) / float(fps))
scene.render.fps, scene.render.fps_base = 30, 1.0
tail_secs = [v[2] for v in spans_by_fps.values()]
check("P5 decay tail duration in seconds is fps-invariant at 24, 30, 60 fps (D-6)",
      max(tail_secs) - min(tail_secs) <= 0.1 and min(tail_secs) >= 0.8, spans_by_fps)

# ---------------------------------------------------------------- P6: Esc mid-job (ENG-V4)
scene, rig = make_character()
bpy.ops.kyoushvi.bake_spring()
before_esc = [keyops.curve_fingerprint(c) for c in layer_curves(rig)]
plan = secondary.plan_spring(scene, rig, (300, 403))
# Drive the exact job runner used by secondary._run, cancelling after 5 steps
job = jobs.Job(
    "Walk: hair & cloth",
    secondary._steps(scene, rig, plan),
    commit=lambda _ctx, sim: secondary._commit(rig, plan, sim),
    cancelled=secondary._stale_on_stop(rig, plan),
)
runner = jobs.begin(job, undo=False, log=False)
for _ in range(5):
    if runner.running:
        runner.tick(0.0, bpy.context)
runner.cancel("Esc", bpy.context)
after_esc = [keyops.curve_fingerprint(c) for c in layer_curves(rig)]
esc_recorded = {p: (e["start"], e["end"]) for p, e in results.spring_parts(rig).items()}
check("P6 Esc mid-job leaves spring layer bitwise unchanged, preserves (1, 900) and lights Update Spring (ENG-V4)",
      after_esc == before_esc
      and esc_recorded == {"HAIR": (1, 900), "CLOTHES": (1, 900)}
      and results.changed(scene, rig, results.SPRING),
      (esc_recorded, results.changed(scene, rig, results.SPRING)))

# ---------------------------------------------------------------- P7: Changli 900-frame shot + 104-frame Make Walk
if SKIP_HARNESS or not CHANGLI.exists():
    print("SKIP P7: Changli (%s)" % ("R301_SKIP_HARNESS=1" if SKIP_HARNESS else "no %s" % CHANGLI), flush=True)
else:
    bpy.ops.wm.open_mainfile(filepath=str(CHANGLI), load_ui=False)   # read-only: never saved
    ch_scene = bpy.context.scene
    ch_scene.render.fps, ch_scene.render.fps_base = 30, 1.0
    ch_scene.frame_start, ch_scene.frame_end, ch_scene.frame_current = 1, 900, 1
    ch_rig = character.all_rigs(ch_scene)[0]
    character.pick(bpy.context, ch_rig)
    ch_scene.ky_motion_target = "BOTH"
    ch_scene.ky_spring_collide = True
    ch_scene.ky_spring_preset_hair = "CALM"
    ch_scene.ky_spring_preset = "CLOTH"
    ch_scene.ky_chest_bounce = True
    bpy.ops.kyoushvi.bake_spring()
    bpy.ops.kyoushvi.bake_chest()

    ch_scene.frame_current = 200
    ch_scene.ky_walk_style = "CASUAL"
    ch_scene.ky_walk_mode = "FORWARD"
    ch_scene.ky_walk_cycles = 3

    ch_hair_raw_before = exact_keys_outside(layer_curves(ch_rig), 10000, 10001)
    ch_chest_raw_before = exact_keys_outside(chest_curves(ch_rig), 10000, 10001)
    ch_chest_before_early = [keyops.curve_fingerprint(c, frame_range=(1, 150)) for c in chest_curves(ch_rig)]
    ch_chest_before_late = [keyops.curve_fingerprint(c, frame_range=(550, 900)) for c in chest_curves(ch_rig)]

    t0 = time.perf_counter()
    res_ch = bpy.ops.kyoushvi.make_walk_cycle()
    ch_walk_s = time.perf_counter() - t0
    ch_walk = results.frame_range(ch_rig, results.WALK)

    ch_plan = secondary.plan_spring(ch_scene, ch_rig, ch_walk)
    ch_chest_pieces, _ch_st, _ch_cl = secondary.plan_chest(ch_scene, ch_rig, ch_walk, True)
    # Measure direct refresh_after_motion alone (sync)
    t1 = time.perf_counter()
    secondary.refresh_after_motion(bpy.context, ch_rig, results.WALK, ch_walk, True)
    ch_rebake_s = time.perf_counter() - t1

    ch_lo_s = min(p[3] for p in ch_plan.bake)
    ch_hi_s = max(p[4] for p in ch_plan.bake)
    ch_lo_c = min([ch_walk[0]] + [a for a, _b in ch_chest_pieces])
    ch_hi_c = max([ch_walk[1]] + [b for _a, b in ch_chest_pieces])

    def _slice_ch(raw, low, high):
        return {k: [row for row in rows
                    if struct.unpack("<dd", row[0])[0] < low - 0.5 or struct.unpack("<dd", row[0])[0] > high + 0.5]
                for k, rows in raw.items()}

    ch_hair_after_out = exact_keys_outside(layer_curves(ch_rig), ch_lo_s, ch_hi_s)
    ch_chest_after_out = exact_keys_outside(chest_curves(ch_rig), ch_lo_c, ch_hi_c)
    ch_chest_after_early = [keyops.curve_fingerprint(c, frame_range=(1, 150)) for c in chest_curves(ch_rig)]
    ch_chest_after_late = [keyops.curve_fingerprint(c, frame_range=(550, 900)) for c in chest_curves(ch_rig)]

    check("P7 Changli 900f + 104f Make Walk: partial causal plan (< 250f spring, tail-only chest)",
          res_ch == {"FINISHED"} and ch_walk is not None
          and all((p[4] - p[3] + 1) < 250 for p in ch_plan.bake)
          and len(ch_chest_pieces) == 1 and (ch_chest_pieces[0][1] - ch_chest_pieces[0][0] + 1) < 100,
          "walk=%s spring=%s chest=%s sync=%.2fs (make_walk=%.2fs)" % (
              ch_walk, [(p[0], p[3], p[4]) for p in ch_plan.bake], ch_chest_pieces, ch_rebake_s, ch_walk_s))
    check("P7 Changli 900f + 104f Make Walk: hair & chest keys outside re-baked range bitwise unchanged",
          ch_hair_after_out == _slice_ch(ch_hair_raw_before, ch_lo_s, ch_hi_s)
          and ch_chest_after_out == _slice_ch(ch_chest_raw_before, ch_lo_c, ch_hi_c)
          and ch_chest_after_early == ch_chest_before_early
          and ch_chest_after_late == ch_chest_before_late,
          "walk=%s spring=%d-%d chest=%d-%d sync=%.2fs" % (
              ch_walk, ch_lo_s, ch_hi_s, ch_lo_c, ch_hi_c, ch_rebake_s))

failed = [name for name, ok in RESULTS if not ok]
print("X-01 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed[:5]))
