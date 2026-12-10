# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NTE hair named in pinyin (Kyoushvi, 19 Nov 2026: "untuk char NTE, physics dan collision dari rambutnya tidak
bekerja"). Elyms' hair bones are Bn_liuhai_* (bangs), Bn_binfa_*, Bn_suifa_*, Bn_houfa_*, Bn_dingfa_*: the NTE
setup only knew "hair", so they landed in "Other" and the spring found no hair chain. Checks the names, that a rig
set up before the fix gets its hair filed under Hair when the spring is made, and that the hair then moves.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/nte_hair_bones_blender.py
"""
import sys
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import physics_bones, sway_spring  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

# ---------------------------------------------------------------- names (from the NTE test characters)
EXPECTED = {
    # Elyms (Kyoushvi's file 12)
    "Bn_liuhai_l_E01": "HAIR", "Bn_liuhai_m_Ad03": "HAIR", "Bn_binfa_r_A05": "HAIR", "Bn_suifa_l_B02": "HAIR",
    "Bn_houfa": "HAIR", "Bn_houfa_r_Ac02": "HAIR", "Bn_dingfa02": "HAIR",
    "Bn_hudiejie_l_low04": "CLOTHES", "Bn_huajie_r_a02": "CLOTHES", "Bn_jie_l_Ab01": "CLOTHES",
    "Bn_bijia_l_a01": None, "Bn_lalian03": None, "Bn_gongpai01": None, "Bn_tuishi_l01": None,
    # Nanally (a typo in the game's own names) and Mint
    "Bn_m_hariBa01": "HAIR", "Bn_T_hair_001": "HAIR", "Bn_l_piaodai03": "CLOTHES",
    # never: Rigify's own bones, body bones
    "DEF-spine.006": None, "ORG-hair_ctrl": None, "hand_fk.L": None, "head": None, "Bn_l_kneePush": None,
    "Bn_m_chestA01": None,
}
found = {name: physics_bones.kind_of(name) for name in EXPECTED}
check("NTE pinyin hair (liuhai, binfa, suifa, houfa, dingfa, hari) and cloth (hudiejie, huajie, jie, piaodai) names",
      found == EXPECTED, {k: v for k, v in found.items() if v != EXPECTED[k]})

# ---------------------------------------------------------------- a rig set up before the fix
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("ElymsLike", bpy.data.armatures.new("ElymsLike"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
head = edit.new("ORG-spine.006")
head.head, head.tail = (0, 0, 1.5), (0, 0, 1.7)
previous = head
for index in range(1, 5):   # bangs hanging down in front
    bone = edit.new("Bn_liuhai_m_A%02d" % index)
    bone.head = (0, -0.1, 1.6 - 0.08 * (index - 1))
    bone.tail = (0, -0.1, 1.52 - 0.08 * (index - 1))
    bone.parent = previous
    previous = bone
arm = edit.new("Bn_bijia_l01")   # arm armour: not hair, not cloth
arm.head, arm.tail = (0.3, 0, 1.3), (0.4, 0, 1.3)
arm.parent = head
bpy.ops.object.mode_set(mode="OBJECT")
other = rig.data.collections.new("Other")
rig.data.collections.new("Hair")
rig.data.collections.new("Clothes")
for bone in rig.data.bones:
    if bone.name.startswith("Bn_"):
        other.assign(bone)
check("before: the hair chain is not found (it sits in Other, as the old NTE setup left it)",
      sway_spring.chains(rig, "HAIR") == [])
moved = physics_bones.file_unfiled(rig)
hair = {b.name for b in rig.data.collections["Hair"].bones}
check("filing: the bangs move from Other to Hair, the armour stays",
      moved == {"HAIR": 4, "CLOTHES": 0} and hair == {"Bn_liuhai_m_A%02d" % i for i in range(1, 5)}
      and "Other" not in {c.name for c in rig.data.bones["Bn_liuhai_m_A01"].collections}
      and "Other" in {c.name for c in rig.data.bones["Bn_bijia_l01"].collections}, (moved, hair))
check("filing twice changes nothing", physics_bones.file_unfiled(rig) == {"HAIR": 0, "CLOTHES": 0})

# the spring on a rig still unfiled: it files the hair itself, then the strand swings
for bone in rig.data.bones:
    if bone.name.startswith("Bn_liuhai"):
        rig.data.collections["Hair"].unassign(bone)
        other.assign(bone)
head_pose = rig.pose.bones["ORG-spine.006"]
head_pose.rotation_mode = "XYZ"
for frame, angle in ((1, 0.0), (8, 0.6), (16, -0.6), (24, 0.0)):
    head_pose.rotation_euler = (0.0, angle, 0.0)
    head_pose.keyframe_insert("rotation_euler", frame=frame)
count = sway_spring.bake_spring(rig, scene, "HAIR", 1, 24, *sway_spring.PRESETS["HAIR"], collide=False)
keys = [c for c in action_fcurves(rig) if c.data_path.startswith('pose.bones["Bn_liuhai')]
swing = max((abs(p.co.y) for c in keys if c.array_index in (1, 2, 3) for p in c.keyframe_points), default=0.0)
check("Make Spring on such a rig files the hair and bakes it (the strand swings)",
      count == 4 and keys and swing > 0.01, (count, len(keys), round(swing, 4)))

failed = [name for name, ok in RESULTS if not ok]
print("NTE hair bones: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
