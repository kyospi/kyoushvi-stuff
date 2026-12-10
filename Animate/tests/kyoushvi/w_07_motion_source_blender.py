# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-07 Use as Motion Source: Copy Motion / Save Motion from a Rigify rig not set up by Animate.

Tests:
- A: Detection and refusal before marking (synthetic Rigify rig without gacha_game + plain non-Rigify armature).
- B: Marking via kyoushvi.use_as_motion_source sets ky_motion_source (never gacha_game) and keeps strict isolation
     from is_character, all_rigs, current, Apply, Back to IK, and Walk.
- C: Save Motion / Save Pose from a marked motion source (no Animate character in scene) -> Apply onto an Animate
     character at a different fps (30 -> 60 fps): world bone directions < 2.0 deg, Activity says "body only" when
     there is no face animation, and copies face shape keys (both direct and MMR-style linked armature) when animated.
- D: Direct Copy Motion in the same scene (Animate target + marked motion source): From dropdown lists it, body
     accuracy < 2.0 deg, Activity says "body only" without face animation, source rig stays untouched.
- E: Clear Motion Source (kyoushvi.clear_motion_source) and Undo revert cleanly.
- F: UI draw_motion_source_card and draw_copy behave cleanly in empty, candidate, marked, and Animate-character scenes.
- G: Optional local read-only check on Kyoushvi's friend's blend (kakay 5.2 babam.blend -> Kay_result.blend); skipped
     when either file is absent or W07_SKIP_LOCAL=1. Never saves those files.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w_07_motion_source_blender.py
"""
import math
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
from mathutils import Quaternion, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

WORK = Path(tempfile.mkdtemp(prefix="w07_motion_source_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:350]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)

import setup_wizard  # noqa: E402
from qa import invariants  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    activity,
    character,
    copy_motion,
    face_sliders,
    pose_library,
)
from setup_wizard.kyoushvi import library_store as store  # noqa: E402

check(
    "W07-0 add-on loaded from this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)

# ---------------------------------------------------------------- helpers
LIMBS = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
WATCH = ["chest", "head"] + ["ORG-%s%s" % (base, side) for base in LIMBS for side in (".L", ".R")]


def rig_directions(rig, names=WATCH):
    """Bone Y directions in rig space (matches R5 Copy Motion acceptance metric)."""
    inv = rig.matrix_world.inverted().to_3x3()
    out = {}
    for name in names:
        bone = rig.pose.bones.get(name)
        if bone is not None:
            out[name] = (inv @ (rig.matrix_world @ bone.matrix).to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    return out


def worst_angle_deg(a, b):
    worst = 0.0
    for name in set(a) & set(b):
        deg = math.degrees(a[name].angle(b[name]))
        if deg > worst:
            worst = deg
    return worst


def strip_animate_tags(rig):
    """Turn a Hero Rigify rig into an external Rigify rig not set up by Animate."""
    for key in list(rig.keys()):
        if key in (character.GAME_KEY, "gacha_character", "ky_made", "ky_face_keys", "ky_hand_keys", "ky_name"):
            del rig[key]
    for bone in rig.pose.bones:
        for key in list(bone.keys()):
            if key.startswith(("kyf_", "kyh_")):
                del bone[key]
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers):
            sk = getattr(obj.data, "shape_keys", None)
            if sk is not None and sk.animation_data is not None:
                for drv in list(sk.animation_data.drivers):
                    sk.animation_data.drivers.remove(drv)
                sk.animation_data.action = None
            if sk is not None and "ky_face_drivers" in sk:
                del sk["ky_face_drivers"]


def add_plain_armature(scene, name="PlainArmature"):
    arm_data = bpy.data.armatures.new(name)
    arm_obj = bpy.data.objects.new(name, arm_data)
    scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bone = arm_data.edit_bones.new("Bone")
    bone.head = (0.0, 0.0, 0.0)
    bone.tail = (0.0, 0.0, 0.5)
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def animate_rigify_body(scene, rig, first=1, last=20):
    """Key a clear body motion across [first, last] on a Rigify rig (FK limbs + torso + chest + head + root)."""
    scene.frame_start, scene.frame_end = first, last
    bones = rig.pose.bones
    for side in (".L", ".R"):
        for switch in ("upper_arm_parent", "thigh_parent"):
            if switch + side in bones:
                bones[switch + side]["IK_FK"] = 1.0
    mid = (first + last) // 2
    for frame, amount in ((first, 0.0), (mid, 1.0), (last, 0.25)):
        bones["torso"].location = (0.0, 0.0, 0.08 * amount)
        bones["torso"].keyframe_insert("location", frame=frame)
        bones["chest"].rotation_mode = "QUATERNION"
        bones["chest"].rotation_quaternion = Quaternion((0.0, 0.0, 1.0), math.radians(18.0 * amount))
        bones["chest"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["head"].rotation_mode = "QUATERNION"
        bones["head"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(-15.0 * amount))
        bones["head"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["upper_arm_fk.L"].rotation_mode = "QUATERNION"
        bones["upper_arm_fk.L"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(45.0 * amount))
        bones["upper_arm_fk.L"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["forearm_fk.L"].rotation_mode = "QUATERNION"
        bones["forearm_fk.L"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(35.0 * amount))
        bones["forearm_fk.L"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["upper_arm_fk.R"].rotation_mode = "QUATERNION"
        bones["upper_arm_fk.R"].rotation_quaternion = Quaternion((0.0, 1.0, 0.0), math.radians(-30.0 * amount))
        bones["upper_arm_fk.R"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["thigh_fk.L"].rotation_mode = "QUATERNION"
        bones["thigh_fk.L"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(-25.0 * amount))
        bones["thigh_fk.L"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["shin_fk.L"].rotation_mode = "QUATERNION"
        bones["shin_fk.L"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(30.0 * amount))
        bones["shin_fk.L"].keyframe_insert("rotation_quaternion", frame=frame)
        bones["root"].location = (0.0, -0.35 * amount, 0.0)
        bones["root"].keyframe_insert("location", frame=frame)
    rig.update_tag()
    bpy.context.view_layer.update()


class FakeLayout:
    """Minimal UILayout recorder for testing draw_motion_source_card and draw_copy."""

    def __init__(self, log=None):
        self.log = log if log is not None else {"ops": [], "props": [], "labels": []}
        self.scale_y = 1.0
        self.alert = False
        self.enabled = True

    def row(self, **_kw):
        return FakeLayout(self.log)

    def column(self, **_kw):
        return FakeLayout(self.log)

    def box(self, **_kw):
        return FakeLayout(self.log)

    def operator(self, bl_idname, text=None, icon="NONE", **_kw):
        self.log["ops"].append((bl_idname, text, icon))
        return SimpleNamespace(rig_name="")

    def prop(self, _data, name, text=None, **_kw):
        self.log["props"].append((name, text))

    def label(self, text="", icon="NONE", **_kw):
        self.log["labels"].append((text, icon))


# ---------------------------------------------------------------- build base Hero + Twin
char_blend = invariants.build_characters(WORK)

# ================================================================ A: Detection & refusal before marking
invariants.open_file(char_blend)
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
# Keep only Hero (stripped of Animate tags) + a plain non-Rigify armature
hero = bpy.data.objects[invariants.HERO]
twin = bpy.data.objects[invariants.TWIN]
for obj in list(scene.objects):
    if obj == twin or obj.parent == twin:
        bpy.data.objects.remove(obj, do_unlink=True)
strip_animate_tags(hero)
plain = add_plain_armature(scene, "NonRigifyRig")
animate_rigify_body(scene, hero, 1, 20)
bpy.context.view_layer.objects.active = hero
character.invalidate()

has_api = all(
    hasattr(character, name)
    for name in (
        "MOTION_SOURCE_KEY",
        "is_motion_source",
        "can_be_motion_source",
        "all_motion_sources",
        "candidate_motion_source",
        "current_motion_source",
        "mark_motion_source",
    )
)
check("W07-A1 character.py exposes motion-source helpers without altering is_character", has_api)

if has_api:
    check(
        "W07-A2 non-Animate Rigify rig is a candidate, plain armature is rejected, neither is a character",
        not character.is_character(hero)
        and not character.is_motion_source(hero)
        and character.can_be_motion_source(hero)
        and not character.can_be_motion_source(plain)
        and character.candidate_motion_source(bpy.context) == hero
        and character.all_rigs(scene) == [],
        (
            character.is_character(hero),
            character.can_be_motion_source(hero),
            character.can_be_motion_source(plain),
            character.candidate_motion_source(bpy.context),
        ),
    )
else:
    check("W07-A2 non-Animate Rigify rig is a candidate, plain armature is rejected, neither is a character", False)

scene.ky_library_name = "ExternalBeforeMark"
res_save_before = bpy.ops.kyoushvi.save_motion()
res_pose_before = bpy.ops.kyoushvi.save_pose()
check(
    "W07-A3 before marking, Save Motion and Save Pose refuse the non-Animate rig",
    res_save_before == {"CANCELLED"} and res_pose_before == {"CANCELLED"},
    (res_save_before, res_pose_before),
)

# ================================================================ B: Marking & strict character isolation
has_ops = (
    hasattr(bpy.types, "KYOUSHVI_OT_use_as_motion_source")
    and hasattr(bpy.types, "KYOUSHVI_OT_clear_motion_source")
)
check("W07-B1 use_as_motion_source and clear_motion_source operators are registered", has_ops)

if has_ops:
    activity.clear()
    res_mark = bpy.ops.kyoushvi.use_as_motion_source()
    check(
        "W07-B2 Use as Motion Source marks rig with ky_motion_source, never gacha_game",
        res_mark == {"FINISHED"}
        and character.is_motion_source(hero)
        and character.GAME_KEY not in hero
        and not character.is_character(hero)
        and hero not in character.all_rigs(scene)
        and character.current(bpy.context) is None
        and character.rigs(bpy.context) == [],
        (res_mark, list(hero.keys()), character.all_rigs(scene)),
    )
    apply_refused = bpy.ops.kyoushvi.apply_library_item()
    walk_poll = bpy.ops.kyoushvi.make_walk_cycle.poll()
    back_ik_poll = bpy.ops.kyoushvi.back_to_ik.poll()
    check(
        "W07-B3 other character features still refuse a motion-source-only rig",
        apply_refused == {"CANCELLED"} and not walk_poll and not back_ik_poll,
        (apply_refused, walk_poll, back_ik_poll),
    )
else:
    check("W07-B2 Use as Motion Source marks rig with ky_motion_source, never gacha_game", False)
    check("W07-B3 other character features still refuse a motion-source-only rig", False)

# ================================================================ C: Save Motion (30 fps) -> Apply (60 fps)
if has_ops and has_api and character.is_motion_source(hero):
    # Record source directions at 30 fps (0.0s, 0.3s, 0.63s -> frames 1, 10, 20)
    src_dirs = {}
    for frame in (1, 10, 20):
        scene.frame_set(frame)
        src_dirs[frame] = rig_directions(hero)

    # C1: Body-only Save Motion & Save Pose
    activity.clear()
    scene.ky_library_name = "ExternalWalkBodyOnly"
    scene.ky_library_category = "TestW07"
    res_save = bpy.ops.kyoushvi.save_motion()
    save_lines = [entry["text"] for entry in activity.entries()]
    entries, _probs = pose_library.listing()
    saved_motion = next((e for e in entries if e["name"] == "ExternalWalkBodyOnly" and e["kind"] == "motion"), None)
    check(
        "W07-C1a Save Motion succeeds on marked motion source and reports 'body only' in Activity",
        res_save == {"FINISHED"}
        and saved_motion is not None
        and any("body only" in line.lower() for line in save_lines),
        (res_save, bool(saved_motion), save_lines),
    )

    scene.ky_library_name = "ExternalPoseBodyOnly"
    scene.frame_set(10)
    res_pose = bpy.ops.kyoushvi.save_pose()
    entries, _probs = pose_library.listing()
    saved_pose = next((e for e in entries if e["name"] == "ExternalPoseBodyOnly" and e["kind"] == "pose"), None)
    check(
        "W07-C1b Save Pose succeeds on marked motion source",
        res_pose == {"FINISHED"} and saved_pose is not None,
        (res_pose, bool(saved_pose)),
    )

    # C2: Direct animated face shape keys on Hero (non-Animate Rigify rig)
    face_mesh = next(
        obj for obj in scene.objects
        if obj.type == "MESH" and obj.data.shape_keys and "A" in obj.data.shape_keys.key_blocks
    )
    sk = face_mesh.data.shape_keys
    for frame, val in ((1, 0.0), (10, 0.85), (20, 0.0)):
        sk.key_blocks["A"].value = val
        sk.key_blocks["A"].keyframe_insert("value", frame=frame)
    for frame, val in ((1, 0.0), (10, 0.6), (20, 0.0)):
        sk.key_blocks["Blink"].value = val
        sk.key_blocks["Blink"].keyframe_insert("value", frame=frame)
    scene.ky_library_name = "ExternalWithFace"
    res_save_face = bpy.ops.kyoushvi.save_motion()
    entries, _probs = pose_library.listing()
    saved_face = next((e for e in entries if e["name"] == "ExternalWithFace" and e["kind"] == "motion"), None)
    item_face = store.load_item(saved_face["path"]) if saved_face else {}
    check(
        "W07-C2a Save Motion captures animated face shape keys on a direct Rigify motion source",
        res_save_face == {"FINISHED"}
        and saved_face is not None
        and "A" in (item_face.get("face") or {}).get("values", {})
        and max(item_face["face"]["values"]["A"]) > 0.8,
        (res_save_face, list((item_face.get("face") or {}).get("values", {}).keys())),
    )

    # C2b: MMR-style slave armature holding face mesh with animated shape keys (like kakay's 小刻_arm -> RIG-小刻_arm)
    slave = add_plain_armature(scene, "MMRSlaveArm")
    con = slave.pose.bones["Bone"].constraints.new("COPY_TRANSFORMS")
    con.target = hero
    con.subtarget = "head"
    for mod in face_mesh.modifiers:
        if mod.type == "ARMATURE":
            mod.object = slave
    face_mesh.parent = slave
    scene.ky_library_name = "ExternalMMRLinkedFace"
    res_save_mmr = bpy.ops.kyoushvi.save_motion()
    entries, _probs = pose_library.listing()
    saved_mmr = next((e for e in entries if e["name"] == "ExternalMMRLinkedFace" and e["kind"] == "motion"), None)
    item_mmr = store.load_item(saved_mmr["path"]) if saved_mmr else {}
    check(
        "W07-C2b Save Motion captures animated face shape keys through an MMR-style linked armature",
        res_save_mmr == {"FINISHED"}
        and saved_mmr is not None
        and "A" in (item_mmr.get("face") or {}).get("values", {})
        and max(item_mmr["face"]["values"]["A"]) > 0.8,
        (res_save_mmr, list((item_mmr.get("face") or {}).get("values", {}).keys())),
    )

    # Now open a fresh Animate character scene at 60 fps and Apply both motions!
    invariants.open_file(char_blend)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 60, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 80, 1
    target = bpy.data.objects[invariants.TWIN]
    hero_drop = bpy.data.objects[invariants.HERO]
    for obj in list(scene.objects):
        if obj == hero_drop or obj.parent == hero_drop:
            bpy.data.objects.remove(obj, do_unlink=True)
    target.scale = (1.15, 1.15, 1.15)
    scene.ky_character = target
    scene.ky_library_ease = 0
    scene.ky_copy_limbs = "FK"
    scene.ky_copy_hair = False
    bpy.context.view_layer.update()
    character.invalidate()
    pose_library.refresh()

    activity.clear()
    scene.ky_library_item = "motion/ExternalWalkBodyOnly"
    res_apply = bpy.ops.kyoushvi.apply_library_item()
    apply_lines = [entry["text"] for entry in activity.entries()]
    # 20 frames @ 30 fps (0..19/30 s) -> 39 frames @ 60 fps: 30fps frames (1, 10, 20) correspond to 60fps (1, 19, 39)
    worst_apply = 0.0
    for f30, f60 in ((1, 1), (10, 19), (20, 39)):
        scene.frame_set(f60)
        worst_apply = max(worst_apply, worst_angle_deg(src_dirs[f30], rig_directions(target)))
    check(
        "W07-C3 Apply saved motion onto Animate character at 60 fps matches world bone directions (< 2.0 deg) & reports 'body only'",
        res_apply == {"FINISHED"}
        and worst_apply < 2.0
        and any("body only" in line.lower() for line in apply_lines),
        ("worst=%.3f deg" % worst_apply, apply_lines),
    )

    # Apply motion with animated face
    scene.frame_set(1)
    scene.ky_library_item = "motion/ExternalWithFace"
    res_apply_face = bpy.ops.kyoushvi.apply_library_item()
    scene.frame_set(19)
    holder = face_sliders.owner(target)
    a_val = float(holder.get(face_sliders.prop_name("A"), 0.0))
    blink_val = float(holder.get(face_sliders.prop_name("Blink"), 0.0))
    check(
        "W07-C4 Apply saved motion with face transfers shape keys accurately (< 0.02)",
        res_apply_face == {"FINISHED"} and abs(a_val - 0.85) < 0.02 and abs(blink_val - 0.6) < 0.02,
        (res_apply_face, round(a_val, 3), round(blink_val, 3)),
    )
else:
    for cid in ("W07-C1a", "W07-C1b", "W07-C2a", "W07-C2b", "W07-C3", "W07-C4"):
        check(cid + " skipped (prereq failed)", False)

# ================================================================ D & E: Same-scene Copy Motion + Clear + Undo
invariants.open_file(char_blend)
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
src = bpy.data.objects[invariants.HERO]
tgt = bpy.data.objects[invariants.TWIN]
strip_animate_tags(src)
animate_rigify_body(scene, src, 1, 20)
scene.ky_character = tgt
scene.ky_copy_source = None
scene.ky_copy_limbs = "FK"
scene.ky_copy_hair = False
character.invalidate()

check(
    "W07-D1 before marking, Copy Motion rejects unmarked Rigify rig in same scene",
    copy_motion.source_of(bpy.context) is None and not bpy.ops.kyoushvi.copy_motion.poll(),
    (copy_motion.source_of(bpy.context), bpy.ops.kyoushvi.copy_motion.poll()),
)

if has_ops and has_api:
    bpy.context.view_layer.objects.active = src
    res_m = bpy.ops.kyoushvi.use_as_motion_source()
    check(
        "W07-D2 after marking, From dropdown picks motion source and Copy Motion poll is True",
        res_m == {"FINISHED"}
        and copy_motion.source_of(bpy.context) == src
        and scene.ky_copy_from == src.name
        and bpy.ops.kyoushvi.copy_motion.poll()
        and src not in character.all_rigs(scene),
        (copy_motion.source_of(bpy.context), scene.ky_copy_from),
    )

    src_keys_before = sum(len(c.keyframe_points) for c in (src.animation_data.action.layers[0].strips[0].channelbag(src.animation_data.action_slot).fcurves if src.animation_data and src.animation_data.action else ()))
    activity.clear()
    res_copy = bpy.ops.kyoushvi.copy_motion()
    copy_lines = [entry["text"] for entry in activity.entries()]
    worst_copy = 0.0
    for frame in (1, 5, 10, 15, 20):
        scene.frame_set(frame)
        worst_copy = max(worst_copy, worst_angle_deg(rig_directions(src), rig_directions(tgt)))
    src_keys_after = sum(len(c.keyframe_points) for c in (src.animation_data.action.layers[0].strips[0].channelbag(src.animation_data.action_slot).fcurves if src.animation_data and src.animation_data.action else ()))
    check(
        "W07-D3 direct Copy Motion from motion source matches body (< 2.0 deg), reports 'body only', leaves source untouched",
        res_copy == {"FINISHED"}
        and worst_copy < 2.0
        and any("body only" in line.lower() for line in copy_lines)
        and src_keys_before == src_keys_after
        and character.GAME_KEY not in src,
        ("worst=%.3f deg" % worst_copy, copy_lines),
    )

    # E1: Clear Motion Source removes the mark
    res_clear = bpy.ops.kyoushvi.clear_motion_source()
    check(
        "W07-E1 Clear Motion Source removes ky_motion_source and Copy Motion refuses again",
        res_clear == {"FINISHED"}
        and not character.is_motion_source(src)
        and character.MOTION_SOURCE_KEY not in src
        and copy_motion.source_of(bpy.context) is None
        and not bpy.ops.kyoushvi.copy_motion.poll(),
        (res_clear, character.is_motion_source(src), copy_motion.source_of(bpy.context)),
    )

    # E2: Undo after Use as Motion Source restores unmarked state
    bpy.ops.ed.undo_push(message="Before mark")
    bpy.ops.kyoushvi.use_as_motion_source("EXEC_DEFAULT", True)
    marked_now = character.is_motion_source(bpy.data.objects[invariants.HERO])
    bpy.ops.ed.undo()
    character.invalidate()
    src_after_undo = bpy.data.objects[invariants.HERO]
    check(
        "W07-E2 Undo after Use as Motion Source removes the mark cleanly",
        marked_now and not character.is_motion_source(src_after_undo)
        and character.MOTION_SOURCE_KEY not in src_after_undo,
        (marked_now, character.is_motion_source(src_after_undo)),
    )
else:
    for cid in ("W07-D2", "W07-D3", "W07-E1", "W07-E2"):
        check(cid + " skipped (prereq failed)", False)

# ================================================================ F: UI draw checks
if hasattr(copy_motion, "draw_motion_source_card") and has_ops and has_api:
    # F1: Animate character present -> draw_motion_source_card draws nothing; draw_copy shows Use as Motion Source for candidate
    scene = bpy.context.scene
    src = bpy.data.objects[invariants.HERO]
    tgt = bpy.data.objects[invariants.TWIN]
    scene.ky_character = tgt
    character.invalidate()
    copy_motion.invalidate_draw_cache()
    card_with_char = FakeLayout()
    copy_motion.draw_motion_source_card(card_with_char, bpy.context)
    copy_with_cand = FakeLayout()
    copy_motion.draw_copy(copy_with_cand, bpy.context)
    check(
        "W07-F1 with Animate character: empty card draws nothing; draw_copy shows Use as Motion Source for candidate",
        not card_with_char.log["ops"]
        and not card_with_char.log["props"]
        and any(op[0] == "kyoushvi.use_as_motion_source" for op in copy_with_cand.log["ops"]),
        (card_with_char.log, copy_with_cand.log["ops"]),
    )

    # F2: Mark source alongside Animate character -> draw_copy shows From + Clear X + Copy Motion
    bpy.ops.kyoushvi.use_as_motion_source()
    copy_marked = FakeLayout()
    copy_motion.draw_copy(copy_marked, bpy.context)
    check(
        "W07-F2 with Animate character + marked source: draw_copy shows From, Copy Motion, and Clear X",
        any(p[0] == "ky_copy_from" for p in copy_marked.log["props"])
        and any(op[0] == "kyoushvi.copy_motion" for op in copy_marked.log["ops"])
        and any(op[0] == "kyoushvi.clear_motion_source" for op in copy_marked.log["ops"]),
        (copy_marked.log["props"], copy_marked.log["ops"]),
    )

    # F3: No Animate character -> draw_motion_source_card shows Use as Motion Source (unmarked) and Save Pose/Motion + Clear (marked)
    for obj in list(scene.objects):
        if obj == tgt or obj.parent == tgt:
            bpy.data.objects.remove(obj, do_unlink=True)
    character.invalidate()
    card_marked = FakeLayout()
    copy_motion.draw_motion_source_card(card_marked, bpy.context)
    bpy.ops.kyoushvi.clear_motion_source()
    card_cand = FakeLayout()
    copy_motion.draw_motion_source_card(card_cand, bpy.context)
    # Remove src too -> empty scene draws nothing
    for obj in list(scene.objects):
        if obj == src or obj.parent == src:
            bpy.data.objects.remove(obj, do_unlink=True)
    character.invalidate()
    card_empty = FakeLayout()
    copy_motion.draw_motion_source_card(card_empty, bpy.context)
    check(
        "W07-F3 without Animate character: card shows Save Pose/Motion when marked, Use button for candidate, nothing when empty",
        any(op[0] == "kyoushvi.save_motion" for op in card_marked.log["ops"])
        and any(op[0] == "kyoushvi.save_pose" for op in card_marked.log["ops"])
        and any(op[0] == "kyoushvi.clear_motion_source" for op in card_marked.log["ops"])
        and any(op[0] == "kyoushvi.use_as_motion_source" for op in card_cand.log["ops"])
        and not card_empty.log["ops"] and not card_empty.log["props"],
        (card_marked.log["ops"], card_cand.log["ops"], card_empty.log),
    )
else:
    for cid in ("W07-F1", "W07-F2", "W07-F3"):
        check(cid + " skipped (draw_motion_source_card missing)", False)

# ================================================================ G: Local real-file check (read-only!)
FRIEND_BLEND = Path(r"C:\Users\Raid\Downloads\kakay 5.2 babam.blend")
KAY_BLEND = Path(r"E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Kay_result.blend")
SKIP_LOCAL = bool(os.environ.get("W07_SKIP_LOCAL") or os.environ.get("R5_SKIP_HARNESS"))
if (not SKIP_LOCAL) and FRIEND_BLEND.is_file() and KAY_BLEND.is_file() and has_ops and has_api:
    bpy.ops.wm.open_mainfile(filepath=str(FRIEND_BLEND))
    scene = bpy.context.scene
    character.invalidate()
    friend_rig = scene.objects.get("RIG-小刻_arm")
    mmr_rig = scene.objects.get("小刻_arm")
    check(
        "W07-G1 friend's blend: RIG-小刻_arm is candidate, 小刻_arm is rejected, all_rigs empty",
        friend_rig is not None
        and mmr_rig is not None
        and character.can_be_motion_source(friend_rig)
        and not character.can_be_motion_source(mmr_rig)
        and character.candidate_motion_source(bpy.context) == friend_rig
        and character.all_rigs(scene) == [],
        (
            friend_rig is not None,
            character.can_be_motion_source(friend_rig) if friend_rig else False,
            character.can_be_motion_source(mmr_rig) if mmr_rig else False,
            character.candidate_motion_source(bpy.context),
        ),
    )
    res_mark_f = bpy.ops.kyoushvi.use_as_motion_source()
    # Save a 10-frame slice in fast test (1..10 @ 30 fps) to keep test fast while proving full round-trip
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = 1, 10
    friend_dirs = {}
    for frame in (1, 5, 10):
        scene.frame_set(frame)
        friend_dirs[frame] = rig_directions(friend_rig)
    activity.clear()
    scene.ky_library_name = "FriendBabamSlice"
    scene.ky_library_category = "TestW07"
    t0 = time.perf_counter()
    res_save_f = bpy.ops.kyoushvi.save_motion()
    t_save = time.perf_counter() - t0
    save_f_lines = [entry["text"] for entry in activity.entries()]
    check(
        "W07-G2 friend's blend: Use as Motion Source + Save Motion succeeds (body only, gacha_game untouched)",
        res_mark_f == {"FINISHED"}
        and res_save_f == {"FINISHED"}
        and character.GAME_KEY not in friend_rig
        and character.all_rigs(scene) == []
        and any("body only" in line.lower() for line in save_f_lines),
        ("save_10f=%.2fs" % t_save, save_f_lines),
    )

    # Open Kay_result.blend read-only and Apply the saved motion!
    bpy.ops.wm.open_mainfile(filepath=str(KAY_BLEND))
    scene = bpy.context.scene
    character.invalidate()
    pose_library.refresh()
    kay = character.current(bpy.context)
    scene.frame_set(1)
    scene.ky_library_ease = 0
    scene.ky_copy_limbs = "FK"
    scene.ky_copy_hair = False
    scene.ky_library_item = "motion/FriendBabamSlice"
    activity.clear()
    t1 = time.perf_counter()
    res_apply_k = bpy.ops.kyoushvi.apply_library_item()
    t_apply = time.perf_counter() - t1
    apply_k_lines = [entry["text"] for entry in activity.entries()]
    # 30 fps frames (1, 5, 10) -> Kay's fps (60 fps: frames 1, 9, 19; or proportional if different)
    kay_fps = scene.render.fps / scene.render.fps_base
    scale = kay_fps / 30.0
    worst_kay = 0.0
    for f30 in (1, 5, 10):
        fk = 1 + int(round((f30 - 1) * scale))
        scene.frame_set(fk)
        worst_kay = max(worst_kay, worst_angle_deg(friend_dirs[f30], rig_directions(kay)))
    check(
        "W07-G3 Kay_result.blend: Apply friend's motion matches world bone directions (< 2.0 deg) & reports 'body only'",
        res_apply_k == {"FINISHED"}
        and kay is not None
        and worst_kay < 2.0
        and any("body only" in line.lower() for line in apply_k_lines),
        ("kay_fps=%.1f apply_10f=%.2fs worst=%.3f deg" % (kay_fps, t_apply, worst_kay), apply_k_lines),
    )
else:
    print("SKIP W07-G local friend/Kay blend check (missing files or W07_SKIP_LOCAL=1)", flush=True)

# ---------------------------------------------------------------- summary
passed = sum(1 for _name, ok in RESULTS if ok)
failed = sum(1 for _name, ok in RESULTS if not ok)
print("\nW-07 summary: %d passed, %d failed" % (passed, failed), flush=True)
if failed:
    sys.exit(1)
