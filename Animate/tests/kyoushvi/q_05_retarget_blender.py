# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-05 & MOTION-15: Retarget contacts (planted feet, toes, hands on hips), sparse keys, Back to IK, and speed.

Spec: docs/kyoushvi/specs/Q-05.md. ROADMAP-10 rows Q-05 and S1-50 / MOTION-15; findings MOTION-06, MOTION-08,
MOTION-15, PRODUCT-10 (AUDIT-10.json). Thresholds below are literals from the ROADMAP and audit verify text,
never imported from the code under test.

Part 1 (synthetic, always runs): two Rigify human rigs with different proportions (target has 14 % longer legs,
a steeper foot rest pitch, and a +5 cm wider hip/skirt mesh), sole meshes on DEF-foot/DEF-toe, and hip meshes on
DEF-spine, plus Rigify's own rig UI script running for Back to IK:
  - Walk forward (IK limbs, default): skate < 1 cm, lowest sole/toe >= -5 mm, limbs end in IK (CONSTANT holds),
    toes follow source bend and stay above floor; FK limbs option switches to FK.
  - Squat with hands on hips: hands on hips within +-1.5 cm despite +5 cm wider target hips; Flip keeps contacts.
  - Key density (D-5): <= 0.25 keys/frame (<= 1 key per 4 frames) within 0.5 deg and 0.5 mm of every-frame copy.
  - Old library item (no "contacts" or "body"): loads, detects contacts from target FK, Clear restores exactly.
  - Back to IK (PRODUCT-10): after library pose (FK), Back to IK wraps Rigify's snap, pose change < 1 deg,
    moving foot_ik.L moves DEF-foot.L, earlier frames keep FK.
  - Data safety & Esc: foreign keys bit-identical, Clear restores exact fingerprint, Esc mid-job leaves file untouched
    and removes all temporary solve/goal objects; works at 24, 30 and 60 fps.
  - Panel draw: Limbs option and Back to IK button draw without error.

Part 2 (real harness characters, skipped with R5_SKIP_HARNESS=1 or when E:/Keshii/Dev/test-runs is absent):
  - Changli (WuWa), Yvonne (Endfield), Elyms (NTE) and Nanally (NTE) via tools/kyoushvi/qa/q05_retarget.py:
    walk, squat, keys, Back to IK, and 3600-frame Changli -> Yvonne (< 30 s in every tier; expected red, MOTION-15
    in tools/kyoushvi/qa/expected_red.json: the L-retarget-speed lane was cut on 26 Nov 2026).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_05_retarget_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
from mathutils import Euler, Quaternion

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="animate_q05_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")

# Acceptance thresholds (ROADMAP-10 Q-05 / S1-50, AUDIT-10 MOTION-06 / MOTION-08 / MOTION-15 / PRODUCT-10).
SKATE_MAX_M = 0.01          # ROADMAP Q-05, MOTION-06 verify: DEF-foot skate < 1 cm during contacts
TOE_FLOOR_MIN_M = -0.005    # ROADMAP Q-05, MOTION-06 verify: lowest foot/toe vertex >= -5 mm below rest floor
HANDS_HIP_MAX_M = 0.015     # ROADMAP Q-05, MOTION-06 verify: hands on hips within +-1.5 cm
KEYS_PER_FRAME_MAX = 0.25   # ROADMAP Q-05, MOTION-08 verify: <= 1 key per 4 frames
KEY_DEV_DEG_MAX = 0.5       # ROADMAP Q-05, MOTION-08 verify: within 0.5 deg
KEY_DEV_MM_MAX = 0.5        # ROADMAP Q-06 / D-5: within 0.5 mm
BACK_TO_IK_MAX_DEG = 1.0    # PRODUCT-10 verify: Back to IK pose differs by < 1 deg
LONG_TIME_LIMIT = 30.0      # ROADMAP S1-50, MOTION-15 verify: 3600 frames Changli -> Yvonne < 30 s
LONG_GUARD_FACTOR = 4       # LOW 7 (review 26 Nov, "e.g. 3 x 30 s"): regression guard of the default path, 4 x budget

from qa import expected_red  # noqa: E402

# Checks red on today's code are listed in tools/kyoushvi/qa/expected_red.json and print XFAIL (MOTION-15: the
# 3600-frame budget; the L-retarget-speed lane was cut on 26 Nov 2026, the entry stays with its measured seconds).
GATE = expected_red.Gate(Path(__file__).name, out=lambda text: print(text, flush=True))


def check(name, ok, detail=""):
    GATE.check(name, ok, str(detail)[:360] if detail != "" else "")


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
addon_utils.enable("rigify", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

check("Q-05: add-on loaded from this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT),
      setup_wizard.__file__)

from qa import q05_retarget as q05  # noqa: E402
from setup_wizard.kyoushvi import character, copy_motion, jobs, keyops, pose_library  # noqa: E402


# ---------------------------------------------------------------- synthetic Rigify pair with sole & hip meshes
def _wipe():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.actions, bpy.data.texts):
        for item in list(coll):
            coll.remove(item)


def _add_weighted_mesh(name, vertices, faces, rig, bone_weights):
    """Create a mesh parented to `rig` with an Armature modifier and per-vertex bone weights."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = rig
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    groups = {}
    for idx, weights in enumerate(bone_weights):
        for bname, weight in weights:
            if bname not in groups:
                groups[bname] = obj.vertex_groups.new(name=bname)
            groups[bname].add([idx], weight, "REPLACE")
    return obj


def _add_body_meshes(rig, hip_radius_x, hip_radius_y=0.10):
    """Add sole meshes (weighted to DEF-foot and DEF-toe) and a hip/waist cylinder (weighted to DEF-spine)
    so q05_retarget's Skin measures work identically to real characters."""
    bones = rig.data.bones
    # 1. Sole boxes for foot and toe on both sides (resting cleanly at z = 0.0)
    verts, faces, weights = [], [], []
    for side in (".L", ".R"):
        foot = bones["DEF-foot" + side]
        toe = bones["DEF-toe" + side]
        heel = bones.get("ORG-heel.02" + side)
        cx = foot.head_local.x
        y_heel = heel.head_local.y if heel else foot.head_local.y + 0.04
        y_ball = toe.head_local.y
        y_tip = toe.tail_local.y
        for bname, y0, y1 in (("DEF-foot" + side, y_ball, y_heel), ("DEF-toe" + side, y_tip, y_ball)):
            base = len(verts)
            for z in (0.0, 0.03):
                for y in (y0, y1):
                    for x in (cx - 0.035, cx + 0.035):
                        verts.append((x, y, z))
                        weights.append([(bname, 1.0)])
            faces += [(base + 0, base + 1, base + 3, base + 2), (base + 4, base + 6, base + 7, base + 5)]
    _add_weighted_mesh(rig.name + "Soles", verts, faces, rig, weights)

    # 2. Hip / waist / skirt cylinder from hip.z - 0.04 to hip.z + 0.18 with outer X = hip_radius_x
    hip_z = bones["ORG-thigh.L"].head_local.z
    hip_y = bones["ORG-thigh.L"].head_local.y
    h_verts, h_faces, h_weights = [], [], []
    rings, segs = 12, 24
    for r in range(rings):
        z = hip_z - 0.04 + 0.22 * (r / (rings - 1))
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            x = hip_radius_x * math.cos(ang)
            y = hip_y + hip_radius_y * math.sin(ang)
            h_verts.append((x, y, z))
            h_weights.append([("DEF-spine", 1.0)])
    for r in range(rings - 1):
        for s in range(segs):
            s2 = (s + 1) % segs
            a, b = r * segs + s, r * segs + s2
            c, d = (r + 1) * segs + s2, (r + 1) * segs + s
            h_faces.append((a, b, c, d))
    _add_weighted_mesh(rig.name + "Hips", h_verts, h_faces, rig, h_weights)


def _generate_rigify(name, scale_z=1.0, leg_scale=1.0, hip_radius_x=0.14, loc_x=0.0):
    """Generate a real Rigify human rig with optional proportion differences, sole/hip meshes, and executed UI."""
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    edit = meta.data.edit_bones
    hip_z = edit["thigh.L"].head.z
    new_hip_z = hip_z * leg_scale
    leg_names = ("thigh", "shin", "foot", "toe", "heel")
    # Snapshot head/tail before mutating so connected child heads are never transformed twice.
    snap = [(bone.name, bone.head.copy(), bone.tail.copy(), bone.use_connect) for bone in edit]

    def _scale_pt(pt, is_leg):
        out = pt.copy()
        if is_leg and out.z <= hip_z + 1e-4:
            out.z *= leg_scale
        else:
            out.z = new_hip_z + (out.z - hip_z) * scale_z
        out.x *= scale_z
        out.y *= scale_z
        return out

    for bname, head, tail, connected in snap:
        bone = edit[bname]
        is_leg = any(k in bname for k in leg_names)
        if not connected:
            bone.head = _scale_pt(head, is_leg)
        bone.tail = _scale_pt(tail, is_leg)
    # Give target a slightly steeper ankle pitch when leg_scale != 1.0 (like Yvonne vs Changli)
    if abs(leg_scale - 1.0) > 1e-3:
        for side in (".L", ".R"):
            edit["foot" + side].head.z += 0.01
            edit["shin" + side].tail.z += 0.01
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.pose.rigify_generate()
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not meta and not o.get("gacha_game"))
    meta_data = meta.data
    bpy.data.objects.remove(meta, do_unlink=True)
    bpy.data.armatures.remove(meta_data)
    rig.name = rig.data.name = name
    rig["gacha_game"] = "WUTHERING_WAVES" if loc_x == 0.0 else "NEVERNESS_TO_EVERNESS"
    rig["gacha_character"] = name
    rig.location.x = loc_x
    _add_body_meshes(rig, hip_radius_x=hip_radius_x)
    # Run the rig's own UI script so Rigify's pose.rigify_limb_ik2fk_<rig_id> is registered (PRODUCT-10)
    _rid, body = pose_library.rig_script(rig)
    if body:
        exec(compile(body, "%s_ui.py" % name, "exec"), {"__name__": "__main__"})
    bpy.context.view_layer.update()
    return rig


def build_synthetic_base():
    path = WORK / "synth_base.blend"
    if path.is_file():
        return path
    _wipe()
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    _generate_rigify("Source", scale_z=1.0, leg_scale=1.0, hip_radius_x=0.14, loc_x=0.0)
    _generate_rigify("Target", scale_z=1.05, leg_scale=1.14, hip_radius_x=0.20, loc_x=1.5)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


def open_synthetic(fps=30):
    path = build_synthetic_base()
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1.0
    src, tgt = bpy.data.objects["Source"], bpy.data.objects["Target"]
    # Execute rig UI scripts after file load (headless --factory-startup does not auto-run them)
    for rig in (src, tgt):
        _rid, body = pose_library.rig_script(rig)
        if body:
            exec(compile(body, "%s_ui.py" % rig.name, "exec"), {"__name__": "__main__"})
    character.pick(bpy.context, tgt)
    scene.ky_copy_source = src
    scene.ky_copy_body = True
    scene.ky_copy_face = False
    scene.ky_copy_move = True
    scene.ky_copy_hair = False
    scene.ky_copy_limbs = "IK"
    scene.ky_keys_every_frame = False
    return scene, src, tgt


# ---------------------------------------------------------------- Part 1: Synthetic tests
print("=== PART 1: SYNTHETIC RIGIFY RIGS (DIFFERENT PROPORTIONS + +6 CM HIPS) ===", flush=True)

# 1-0. Driver expressions from a .blend are read as plain arithmetic, never run as Python (the analytical
# follower pass reads Endfield's shoulder drivers; Blender runs a file's Python only with Auto Run allowed).
arith = pose_library._arithmetic
check("Q-05 driver arithmetic: + - * / and brackets on the driver's variables are read",
      arith("-(var * 0.5 - 0.25) / 2", {"var": 1.0}) == -0.125 and arith("var_1+var_2", {"var_1": 1, "var_2": 2}) == 3.0)
check("Q-05 driver arithmetic: anything else is refused, never run",
      all(arith(text, {"var": 1.0}) is None for text in (
          "().__class__.__bases__[0].__subclasses__()", "__import__('os').getcwd()", "var ** 2", "abs(var)",
          "other + 1", "var if var else 0", "1/0", "var[0]")))

# 1A. Walk forward (planted feet, toes, IK holds, FK option, key density)
scene, src, tgt = open_synthetic(30)
first, last = q05.make_planted_walk(src, cycles=2)
# Also bend source toe_ik.L during swing (frame 25) to verify toes are copied
src.pose.bones["toe_ik.L"].rotation_mode = "XYZ"
for f, ang in ((1, 0.0), (20, 0.0), (25, math.radians(-22.0)), (30, 0.0), (last, 0.0)):
    src.pose.bones["toe_ik.L"].rotation_euler = (ang, 0.0, 0.0)
    src.pose.bones["toe_ik.L"].keyframe_insert("rotation_euler", frame=f)
scene.frame_start, scene.frame_end = first, last
# Seed user keys outside the range and on an untouched frame to check data safety
before_outside_frame = last + 15
tgt.pose.bones["head"].rotation_mode = "QUATERNION"
for f, ang in ((before_outside_frame, 0.4), (before_outside_frame + 10, -0.3)):
    tgt.pose.bones["head"].rotation_quaternion = Quaternion((0, 0, 1), ang)
    tgt.pose.bones["head"].keyframe_insert("rotation_quaternion", frame=f)
before_fp = keyops.fingerprint(tgt)

# Dense copy first for key deviation baseline, then clear, then default thinned IK copy
scene.ky_keys_every_frame = True
res_dense = bpy.ops.kyoushvi.copy_motion()
dense_vals = q05.channel_values(tgt, first, last)
keyops.clear_owned(tgt, copy_motion.FEATURE)
check("Q-05 synthetic: Clear after dense IK copy restores exact pre-copy fingerprint",
      res_dense == {"FINISHED"} and keyops.fingerprint(tgt) == before_fp)

scene.ky_keys_every_frame = False
res_ik = bpy.ops.kyoushvi.copy_motion()
walk_m = q05.feet_measures(tgt, first, last)
keys_m = q05.keys_measure(tgt, first, last, dense_vals)
check("Q-05 synthetic walk (IK): DEF-foot skate < 1 cm (ROADMAP Q-05, MOTION-06)",
      res_ik == {"FINISHED"} and walk_m["contacts"] >= 4 and walk_m["skate_m"] < SKATE_MAX_M, walk_m)
check("Q-05 synthetic walk (IK): lowest sole/toe vertex >= -5 mm below floor (ROADMAP Q-05)",
      walk_m["deepest_m"] >= TOE_FLOOR_MIN_M, walk_m)
check("Q-05 synthetic walk (IK): key density <= 0.25 keys/frame (<= 1 per 4 frames, ROADMAP Q-05)",
      keys_m["keys_per_frame"] <= KEYS_PER_FRAME_MAX, keys_m)
check("Q-05 synthetic walk (IK): thinned curves within 0.5 deg and 0.5 mm (ROADMAP Q-05 / D-5)",
      keys_m["deviation_deg"] < KEY_DEV_DEG_MAX and keys_m["deviation_mm"] < KEY_DEV_MM_MAX, keys_m)

# Check IK_FK holds are 0.0 inside [first, last] and CONSTANT
sw_ok = True
for sname in ("thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R"):
    path = tgt.pose.bones[sname].path_from_id('["IK_FK"]')
    curve = keyops.find_fcurve(tgt, path)
    if curve is None or abs(curve.evaluate(first)) > 1e-6 or abs(curve.evaluate(last)) > 1e-6:
        sw_ok = False
    if curve is not None and any(p.interpolation != "CONSTANT" for p in curve.keyframe_points):
        sw_ok = False
check("Q-05 synthetic walk (IK): all four limbs end in IK with CONSTANT holds (MOTION-V1)", sw_ok)

# Check toe_ik.L is animated during swing
scene.frame_set(1)
toe_rest_q = (tgt.matrix_world @ tgt.pose.bones["DEF-toe.L"].matrix).to_quaternion()
scene.frame_set(25)
toe_swing_q = (tgt.matrix_world @ tgt.pose.bones["DEF-toe.L"].matrix).to_quaternion()
toe_turn_deg = math.degrees(toe_rest_q.rotation_difference(toe_swing_q).angle)
check("Q-05 synthetic walk (IK): toes are copied and articulate during swing (ROADMAP Q-05)",
      toe_turn_deg > 10.0, "%.1f deg" % toe_turn_deg)

# Clear restores pre-copy fingerprint exactly
keyops.clear_owned(tgt, copy_motion.FEATURE)
check("Q-05 synthetic walk (IK): Clear after thinned IK copy restores exact pre-copy fingerprint",
      keyops.fingerprint(tgt) == before_fp)

# FK option switches limbs to FK
scene.ky_copy_limbs = "FK"
res_fk = bpy.ops.kyoushvi.copy_motion()
fk_sw = [keyops.find_fcurve(tgt, tgt.pose.bones[s].path_from_id('["IK_FK"]')).evaluate(10)
         for s in ("thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R")]
check("Q-05 synthetic walk (FK option): limbs end in FK when Limbs=FK",
      res_fk == {"FINISHED"} and all(abs(v - 1.0) < 1e-6 for v in fk_sw), fk_sw)
keyops.clear_owned(tgt, copy_motion.FEATURE)

# 1B. Squat with hands on hips (+6 cm wider target hips!) + Flip + Old library item
scene, src, tgt = open_synthetic(30)
first, last = q05.make_squat(src, squats=1)
scene.frame_start, scene.frame_end = first, last
src_gaps = q05.hand_gaps(src, first, last)
res_sq = bpy.ops.kyoushvi.copy_motion()
sq_feet = q05.feet_measures(tgt, first, last)
sq_hands = q05.hands_measure(src_gaps, q05.hand_gaps(tgt, first, last))
check("Q-05 synthetic squat (+6 cm hips): hands on hips within +-1.5 cm (ROADMAP Q-05, MOTION-06)",
      res_sq == {"FINISHED"} and sq_hands["hand_frames"] >= 40 and sq_hands["hands_m"] <= HANDS_HIP_MAX_M, sq_hands)
check("Q-05 synthetic squat (+6 cm hips): feet planted < 1 cm, toes >= -5 mm",
      sq_feet["skate_m"] < SKATE_MAX_M and sq_feet["deepest_m"] >= TOE_FLOOR_MIN_M, sq_feet)

# Save Motion -> Flip Apply keeps contacts
character.pick(bpy.context, src)
scene.ky_library_name, scene.ky_library_category = "SquatHip", "Test"
saved_ok = bpy.ops.kyoushvi.save_motion() == {"FINISHED"}
pose_library.refresh()
character.pick(bpy.context, tgt)
keyops.clear_owned(tgt, copy_motion.FEATURE)
scene.ky_library_item = "motion/SquatHip"
scene.ky_library_flip = True
scene.ky_library_ease = 0
scene.frame_set(1)
flip_ok = bpy.ops.kyoushvi.apply_library_item() == {"FINISHED"}
flip_hands = q05.hands_measure(src_gaps, q05.hand_gaps(tgt, first, last))
flip_feet = q05.feet_measures(tgt, first, last)
check("Q-05 synthetic library Flip: hands on hips <= 1.5 cm and feet planted < 1 cm",
      saved_ok and flip_ok and flip_hands["hands_m"] <= HANDS_HIP_MAX_M and flip_feet["skate_m"] < SKATE_MAX_M,
      (flip_hands, flip_feet))
scene.ky_library_flip = False

# Old library item (no "contacts", no "body", pre-Q-05 schema) still loads and keeps feet planted
scene, src, tgt = open_synthetic(30)
first, last = q05.make_planted_walk(src, cycles=2)
old_item = copy_motion.capture(bpy.context, src, first, last, face=False, move=True)
old_item.pop("contacts", None)
old_item.pop("body", None)
old_fp = keyops.fingerprint(tgt)
facts_old = copy_motion.apply(bpy.context, tgt, old_item, first, face=False, move=True, hair=False, limbs="IK")
old_feet = q05.feet_measures(tgt, first, last)
check("Q-05 old library item (no contacts/body): detects contacts and keeps skate < 1 cm, toes >= -5 mm",
      facts_old.get("contacts") == "detected" and old_feet["skate_m"] < SKATE_MAX_M
      and old_feet["deepest_m"] >= TOE_FLOOR_MIN_M, (facts_old.get("contacts"), old_feet))
keyops.clear_owned(tgt, copy_motion.FEATURE)
check("Q-05 old library item: Clear restores pre-paste fingerprint exactly", keyops.fingerprint(tgt) == old_fp)

# 1C. Back to IK (PRODUCT-10)
scene, src, tgt = open_synthetic(30)
for sname in ("thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R"):
    src.pose.bones[sname]["IK_FK"] = 1.0
src.pose.bones["thigh_fk.L"].rotation_mode = "QUATERNION"
src.pose.bones["thigh_fk.L"].rotation_quaternion = Euler((-0.55, 0.0, 0.1)).to_quaternion()
src.pose.bones["shin_fk.L"].rotation_mode = "QUATERNION"
src.pose.bones["shin_fk.L"].rotation_quaternion = Euler((0.65, 0.0, 0.0)).to_quaternion()
src.pose.bones["upper_arm_fk.L"].rotation_mode = "QUATERNION"
src.pose.bones["upper_arm_fk.L"].rotation_quaternion = Euler((0.4, 0.2, -0.7)).to_quaternion()
src.pose.bones["forearm_fk.L"].rotation_mode = "QUATERNION"
src.pose.bones["forearm_fk.L"].rotation_quaternion = Euler((0.8, 0.0, 0.0)).to_quaternion()
bpy.context.view_layer.update()
character.pick(bpy.context, src)
scene.ky_library_name = "PoseFK"
bpy.ops.kyoushvi.save_pose()
pose_library.refresh()
character.pick(bpy.context, tgt)
scene.frame_set(20)
scene.ky_library_item, scene.ky_library_key, scene.ky_library_blend = "pose/PoseFK", True, 1.0
bpy.ops.kyoushvi.apply_library_item()
# Frame 20 is now FK (1.0), frame 19 is IK (0.0)
watched_orgs = [b.name for b in tgt.pose.bones if b.name.startswith("ORG-") and any(
    k in b.name for k in ("thigh", "shin", "foot", "upper_arm", "forearm", "hand"))]
before_pose = {n: (tgt.matrix_world @ tgt.pose.bones[n].matrix).copy() for n in watched_orgs}
# Moving foot_ik.L BEFORE Back to IK should not move DEF-foot.L
foot_before_drag = (tgt.matrix_world @ tgt.pose.bones["DEF-foot.L"].head).copy()
saved_ik_loc = tgt.pose.bones["foot_ik.L"].location.copy()
tgt.pose.bones["foot_ik.L"].location.z += 0.15
bpy.context.view_layer.update()
fk_drag_delta = ((tgt.matrix_world @ tgt.pose.bones["DEF-foot.L"].head) - foot_before_drag).length
tgt.pose.bones["foot_ik.L"].location = saved_ik_loc
bpy.context.view_layer.update()
# Press Back to IK
res_b2ik = bpy.ops.kyoushvi.back_to_ik()
after_pose = {n: (tgt.matrix_world @ tgt.pose.bones[n].matrix).copy() for n in watched_orgs}
diffs = {n: math.degrees(2.0 * math.acos(min(1.0, abs(
    before_pose[n].to_quaternion().dot(after_pose[n].to_quaternion()))))) for n in watched_orgs}
worst_bone = max(diffs, key=diffs.get)
max_deg = diffs[worst_bone]
# Now move foot_ik.L up by +0.15 m -> DEF-foot.L must follow!
foot_after_b2ik = (tgt.matrix_world @ tgt.pose.bones["DEF-foot.L"].head).copy()
tgt.pose.bones["foot_ik.L"].location.z += 0.15
bpy.context.view_layer.update()
ik_drag_delta = ((tgt.matrix_world @ tgt.pose.bones["DEF-foot.L"].head) - foot_after_b2ik).length
scene.frame_set(19)
f19_sw = float(tgt.pose.bones["thigh_parent.L"]["IK_FK"])
scene.frame_set(20)
f20_sw = float(tgt.pose.bones["thigh_parent.L"]["IK_FK"])
check("Q-05 Back to IK (PRODUCT-10): keeps pose within < 1 deg and switches limbs to IK",
      res_b2ik == {"FINISHED"} and max_deg < BACK_TO_IK_MAX_DEG and f20_sw == 0.0 and fk_drag_delta < 1e-3,
      "max_deg=%.3f (%s) f19=%.1f f20=%.1f fk_drag=%.4f" % (max_deg, worst_bone, f19_sw, f20_sw, fk_drag_delta))
check("Q-05 Back to IK (PRODUCT-10): dragging foot_ik.L moves DEF-foot.L afterwards",
      ik_drag_delta > 0.10, "drag_delta=%.4f m" % ik_drag_delta)
# Pressing again when already in IK succeeds cleanly
check("Q-05 Back to IK: already-in-IK call finishes cleanly", bpy.ops.kyoushvi.back_to_ik() == {"FINISHED"})
# An FK motion that goes on after the frame (merged review 26 Nov 2026, LOW 1): the left leg is FK and moves
# between frames 40 and 50. Back to IK on frame 40 makes frame 40 IK; frames 41-50 keep their FK motion.
thigh_fk = tgt.pose.bones["thigh_fk.L"]
thigh_fk.rotation_mode = "QUATERNION"
leg_switch = tgt.pose.bones["thigh_parent.L"]
for key_frame, turn in ((40, (-0.3, 0.0, 0.0)), (50, (-0.9, 0.0, 0.2))):
    leg_switch["IK_FK"] = 1.0
    leg_switch.keyframe_insert('["IK_FK"]', frame=key_frame)
    thigh_fk.rotation_quaternion = Euler(turn).to_quaternion()
    thigh_fk.keyframe_insert("rotation_quaternion", frame=key_frame)
leg_orgs = [n for n in watched_orgs if n.endswith(".L") and any(k in n for k in ("thigh", "shin", "foot"))]
scene.frame_set(45)
mid_before = {n: (tgt.matrix_world @ tgt.pose.bones[n].matrix).copy() for n in leg_orgs}
scene.frame_set(40)
done_held = pose_library.back_to_ik(bpy.context, tgt, key=True)
scene.frame_set(45)
mid_after = {n: (tgt.matrix_world @ tgt.pose.bones[n].matrix).copy() for n in leg_orgs}
mid_turn = max(math.degrees(2.0 * math.acos(min(1.0, abs(mid_before[n].to_quaternion().dot(
    mid_after[n].to_quaternion()))))) for n in leg_orgs)
scene.frame_set(41)
sw41 = float(tgt.pose.bones["thigh_parent.L"]["IK_FK"])
scene.frame_set(40)
sw40 = float(tgt.pose.bones["thigh_parent.L"]["IK_FK"])
check("Q-05 Back to IK with an FK motion after the frame: this frame IK, the next frames keep their FK motion "
      "(frame 45 within 0.05 deg)",
      "thigh_parent.L" in done_held.switched and sw40 == 0.0 and sw41 == 1.0 and mid_turn < 0.05
      and getattr(done_held, "held", None) == ["thigh_parent.L"],
      "switched=%s held=%s f40=%.2f f41=%.2f frame45 turn=%.3f deg" % (
          done_held.switched, getattr(done_held, "held", None), sw40, sw41, mid_turn))

# 1D. Esc mid-job during contact pass & during thinning leaves file untouched and zero temp objects
scene, src, tgt = open_synthetic(30)
first, last = q05.make_planted_walk(src, cycles=2)
before_esc_fp = keyops.fingerprint(tgt)
before_objs = sorted(o.name for o in bpy.data.objects)
before_actions = sorted(a.name for a in bpy.data.actions)
for needle in ("placing feet", "fewer keys"):
    job = copy_motion.copy_job(bpy.context, src, tgt, first, last, face=False, move=True, hair=False, limbs="IK")
    runner = jobs.begin(job, undo=False, log=False)
    cancelled = False
    while runner.running:
        runner.tick(0.0)
        if needle in (runner.text or "") and runner.running:
            runner.cancel("Esc")
            cancelled = True
    check("Q-05 Esc during '%s': rig fingerprint, objects and actions restored exactly" % needle,
          cancelled and runner.state == jobs.CANCELLED and keyops.fingerprint(tgt) == before_esc_fp
          and sorted(o.name for o in bpy.data.objects) == before_objs
          and sorted(a.name for a in bpy.data.actions) == before_actions,
          (cancelled, runner.state, len(bpy.data.objects) - len(before_objs)))

# 1E. 24 fps and 60 fps invariance
for rate in (24, 60):
    scene, src, tgt = open_synthetic(rate)
    q05_fps_saved = q05.FPS
    q05.FPS = rate
    try:
        first, last = q05.make_planted_walk(src, cycles=1)
        scene.frame_start, scene.frame_end = first, last
        fp0 = keyops.fingerprint(tgt)
        ok_rate = bpy.ops.kyoushvi.copy_motion() == {"FINISHED"}
        fm = q05.feet_measures(tgt, first, last)
        keyops.clear_owned(tgt, copy_motion.FEATURE)
        check("Q-05 synthetic walk at %d fps: skate < 1 cm, toes >= -5 mm, Clear exact" % rate,
              ok_rate and fm["skate_m"] < SKATE_MAX_M and fm["deepest_m"] >= TOE_FLOOR_MIN_M
              and keyops.fingerprint(tgt) == fp0, fm)
    finally:
        q05.FPS = q05_fps_saved

# 1G. MOTION-15 long-clip shortcut: on 500 frames or more, fingers that hold still on the source are solved once
# and held (copy_motion._static_fingers_for). The keys must match a solve on every frame (S1-50: keys identical;
# the 0.001 deg tolerance is the one S1-50 allows its non-quaternion controls).
FINGER_TOL_DEG = 1e-3
LONG_SYNTH = 520
scene, src, tgt = open_synthetic(30)
for sname in ("upper_arm_parent.L", "upper_arm_parent.R"):
    src.pose.bones[sname]["IK_FK"] = 1.0
for frame in range(1, LONG_SYNTH + 1, 20):
    for name, axis, amount in (("upper_arm_fk.L", (0, 1, 0), 50), ("forearm_fk.L", (1, 0, 0), 40),
                               ("hand_fk.L", (0, 0, 1), 30), ("upper_arm_fk.R", (1, 0, 0), 35)):
        bone = src.pose.bones[name]
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = Quaternion(axis, math.radians(amount * math.sin(frame / 30.0 * 2.3 + len(name))))
        bone.keyframe_insert("rotation_quaternion", frame=frame)
scene.frame_start, scene.frame_end = 1, LONG_SYNTH
scene.ky_copy_limbs, scene.ky_keys_every_frame = "FK", True
held_fingers = copy_motion._static_fingers_for(src, tgt, 1, LONG_SYNTH)


def _finger_series(rig):
    found = q05.channel_values(rig, 1, LONG_SYNTH, step=1.0)
    return {key: values for key, values in found.items() if key[0] in held_fingers}


res_short = bpy.ops.kyoushvi.copy_motion()
shortcut_values = _finger_series(tgt)
keyops.clear_owned(tgt, copy_motion.FEATURE)
_saved_static = copy_motion._static_fingers_for
copy_motion._static_fingers_for = lambda *_args: set()
try:
    res_full = bpy.ops.kyoushvi.copy_motion()
finally:
    copy_motion._static_fingers_for = _saved_static
full_values = _finger_series(tgt)
finger_worst, finger_where = 0.0, ""
for key, values in full_values.items():
    mine = shortcut_values.get(key)
    if mine is None:
        finger_worst, finger_where = float("inf"), "%s missing" % (key,)
        break
    if key[1] == "location":
        continue
    mode = tgt.pose.bones[key[0]].rotation_mode
    a, b = q05._quats(key[1], values, mode), q05._quats(key[1], mine, mode)
    for qa_, qb_ in zip(a, b):
        angle = math.degrees(Quaternion(qa_).normalized().rotation_difference(Quaternion(qb_).normalized()).angle)
        if angle > finger_worst:
            finger_worst, finger_where = angle, key[0]
check("MOTION-15 long clip: still fingers solved once give the keys of a solve on every frame (%d frames, %d "
      "fingers, within %.3f deg)" % (LONG_SYNTH, len(held_fingers), FINGER_TOL_DEG),
      res_short == res_full == {"FINISHED"} and len(held_fingers) >= 10 and len(full_values) >= 10
      and finger_worst < FINGER_TOL_DEG, "worst %.2g deg (%s), %d channels" % (finger_worst, finger_where,
                                                                           len(full_values)))
keyops.clear_owned(tgt, copy_motion.FEATURE)

# 1F. Panel draw smoke check (Limbs enum + Back to IK button)
class FakeLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"ops": [], "props": []}

    def operator(self, idname, **_kw):
        self.log["ops"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kw):
        self.log["props"].append(name)

    def label(self, **_kw):
        pass

    def __getattr__(self, _name):
        return lambda *_a, **_kw: FakeLayout(self.log)


lay = FakeLayout()
pose_library.draw(lay, bpy.context)
check("Q-05 panel: draws ky_copy_limbs and kyoushvi.back_to_ik without error",
      "ky_copy_limbs" in lay.log["props"] and "kyoushvi.back_to_ik" in lay.log["ops"], lay.log)

# A library Pose ignores Limbs (pose_job takes no limbs), so the choice must not be drawn with a Pose selected:
# only Copy Motion's box and a library motion show it (merged review 26 Nov 2026, MEDIUM).
_saved_entry = pose_library.selected_entry
limbs_drawn = {}
try:
    for kind in ("pose", "motion"):
        pose_library.selected_entry = lambda _scene, _kind=kind: {"kind": _kind, "name": "fake"}
        lay = FakeLayout()
        pose_library.draw(lay, bpy.context)
        limbs_drawn[kind] = lay.log["props"].count("ky_copy_limbs")
finally:
    pose_library.selected_entry = _saved_entry
includes = FakeLayout()
copy_motion.draw_includes(includes, bpy.context)
copy_box = FakeLayout()
copy_motion.draw_copy(copy_box, bpy.context)
check("Q-05 panel: Limbs is drawn for a library motion and Copy Motion, not with the Body/Face/Move/Hair row "
      "of a Pose",
      "ky_copy_limbs" not in includes.log["props"] and copy_box.log["props"].count("ky_copy_limbs") == 1
      and limbs_drawn == {"pose": 1, "motion": 2},
      (limbs_drawn, includes.log["props"], copy_box.log["props"]))

# ---------------------------------------------------------------- Part 2: Real harness characters (optional)
HARNESS_RAN = not (os.environ.get("R5_SKIP_HARNESS") or not q05.available())
if not HARNESS_RAN:
    print("SKIP harness characters (R5_SKIP_HARNESS or missing test-runs)", flush=True)
else:
    print("=== PART 2: HARNESS CHARACTERS (Changli, Yvonne, Elyms, Nanally) ===", flush=True)
    walk = q05.scenario_walk()
    for name, data in walk.items():
        if name.endswith("(source)"):
            continue
        check("Q-05 harness walk Changli -> %s: skate < 1 cm and toes >= -5 mm (ROADMAP Q-05)" % name,
              data["contacts"] >= 4 and data["skate_m"] < SKATE_MAX_M and data["deepest_m"] >= TOE_FLOOR_MIN_M, data)

    squat = q05.scenario_squat()
    for name, data in squat.items():
        if name.endswith("(source)"):
            continue
        check("Q-05 harness squat Yvonne -> %s: hands on hips <= 1.5 cm (ROADMAP Q-05, MOTION-06)" % name,
              data["hand_frames"] >= 80 and data["hands_m"] <= HANDS_HIP_MAX_M, data)
        check("Q-05 harness squat Yvonne -> %s: skate < 1 cm and toes >= -5 mm" % name,
              data["skate_m"] < SKATE_MAX_M and data["deepest_m"] >= TOE_FLOOR_MIN_M, data)

    keys_all = q05.scenario_keys()
    check("Q-05 harness keys: Changli copied onto Yvonne and Elyms at least (LOW 11)",
          {"Yvonne", "Elyms"} <= set(keys_all), sorted(keys_all))
    for name, keys in keys_all.items():
        check("Q-05 harness keys Changli -> %s: <= 0.25 keys/frame within 0.5 deg / 0.5 mm (ROADMAP Q-05)" % name,
              keys["keys_per_frame"] <= KEYS_PER_FRAME_MAX and keys["deviation_deg"] < KEY_DEV_DEG_MAX
              and keys["deviation_mm"] < KEY_DEV_MM_MAX, keys)

    # Real Back to IK on Changli
    rigs_b2 = q05.open_characters(("Changli",))
    ch = rigs_b2["Changli"]
    _rid, ui_body = pose_library.rig_script(ch)
    if ui_body:
        exec(compile(ui_body, "Changli_ui.py", "exec"), {"__name__": "__main__"})
    character.pick(bpy.context, ch)
    ch.pose.bones["thigh_parent.L"]["IK_FK"] = 1.0
    ch.pose.bones["thigh_fk.L"].rotation_mode = "QUATERNION"
    ch.pose.bones["thigh_fk.L"].rotation_quaternion = Euler((-0.5, 0.0, 0.0)).to_quaternion()
    ch.pose.bones["shin_fk.L"].rotation_mode = "QUATERNION"
    ch.pose.bones["shin_fk.L"].rotation_quaternion = Euler((0.6, 0.0, 0.0)).to_quaternion()
    bpy.context.view_layer.update()
    done_ch = pose_library.back_to_ik(bpy.context, ch, key=True)
    ch_foot_0 = (ch.matrix_world @ ch.pose.bones["DEF-foot.L"].head).copy()
    ch.pose.bones["foot_ik.L"].location.z += 0.15
    bpy.context.view_layer.update()
    ch_drag = ((ch.matrix_world @ ch.pose.bones["DEF-foot.L"].head) - ch_foot_0).length
    check("Q-05 harness Back to IK on Changli: pose change < 1 deg and foot_ik.L drives DEF-foot.L",
          "thigh_parent.L" in done_ch.switched and done_ch.turn < BACK_TO_IK_MAX_DEG and ch_drag > 0.10,
          (done_ch.switched, round(done_ch.turn, 3), round(ch_drag, 4), done_ch.problems))

    # MOTION-15: 3600 frames Changli -> Yvonne with Q-05 defaults (IK limbs + thinned keys, hair off)
    long_res = q05.scenario_long(3600)["Yvonne"]
    took = long_res["seconds"]
    print("INFO Q-05 3600f Changli -> Yvonne (IK, thinned): %.2f s phases=%s" % (took, long_res["phases"]), flush=True)
    # The ROADMAP budget in every tier: this check is expected red (MOTION-15 in expected_red.json, 70.5 s on
    # 26 Nov 2026). s1_50_copy_bulk_blender.py guards only the every-frame FK copy, not this default path (IK
    # limbs, thinned keys), so the default path gets its own regression guard (LOW 7 of the 26 Nov review): four
    # times the ROADMAP budget. A real regression (an O(n^2) step doubles the 70.5 s) lands above it, while the load
    # of the shared laptop (a third more time on a busy run) stays under it.
    check("MOTION-15: 3600 frames Changli -> Yvonne (IK default, hair off) < %.0f s" % LONG_TIME_LIMIT,
          long_res["result"] == ["FINISHED"] and took < LONG_TIME_LIMIT, "%.2f s %s" % (took, long_res["phases"]))
    check("MOTION-15 regression guard: 3600 frames Changli -> Yvonne (IK default, hair off) < %.0f s, four times "
          "the budget (LOW 7)" % (LONG_GUARD_FACTOR * LONG_TIME_LIMIT),
          long_res["result"] == ["FINISHED"] and took < LONG_GUARD_FACTOR * LONG_TIME_LIMIT,
          "%.2f s %s" % (took, long_res["phases"]))
    check("MOTION-15: 3600 frames Changli -> Yvonne (IK default, hair off) finishes",
          long_res["result"] == ["FINISHED"], long_res["result"])

print("Q-05 retarget: %d red of %d checks" % (len(GATE.red()), len(GATE.results)), flush=True)
GATE.finish(complete=HARNESS_RAN)
