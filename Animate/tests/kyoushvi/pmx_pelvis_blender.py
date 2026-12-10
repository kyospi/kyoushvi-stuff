# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""PMX pelvis: an MMD-standard PMX gets a pelvis that Rigify can use (Kyoushvi's report, 1 Dec 2026).

小刻_运动服.pmx (Endfield, MMD-standard bone names) failed the setup with
"RIGIFY ERROR: Bone 'spine': Input to rig type must be a chain of 3 or more bones". In MMD rigs the lower-body bone
下半身 starts where 上半身 starts (the waist) and points DOWN to the hips. setup_wizard/utils/mmd_model_adapter.py
renamed it to 'Bip001 Pelvis' as it was; the Endfield rig script (ake_rig_script) then sets the pelvis tail to the
spine head, which is the pelvis head itself: a zero-length bone, which Blender deletes, so the spine chain was cut.
The normaliser now turns a downward pelvis around: from the hips (its old tail) up to the spine head.

Synthetic: an MMD-named armature (腰, 下半身 pointing down from the waist, 上半身..頭, arms, legs), then
mmd_model_adapter._normalize_armature. Checks: the pelvis runs up from the hips to the spine head, keeps a usable
length after the rig script's tail-to-spine attach, and an already upright pelvis is left exactly as it was.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/pmx_pelvis_blender.py
"""
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from setup_wizard.utils.mmd_model_adapter import _normalize_armature  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % detail if detail else ""))
    if not ok:
        failures.append(label)


def build(pelvis_down):
    """An armature with MMD Japanese names; the waist is at z 1.03, the hips at 0.95."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    data = bpy.data.armatures.new("MMD")
    arm = bpy.data.objects.new("MMD", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    bones = data.edit_bones

    def bone(name, head, tail, parent=None):
        b = bones.new(name)
        b.head, b.tail = Vector(head), Vector(tail)
        if parent:
            b.parent = bones[parent]
        return b

    bone("腰", (0, 0, 0.95), (0, 0, 1.03))
    if pelvis_down:
        bone("下半身", (0, 0, 1.03), (0, 0, 0.95), "腰")   # MMD: from the waist down to the hips
    else:
        bone("下半身", (0, 0, 0.95), (0, 0, 1.03), "腰")   # already upright (game-style pelvis)
    bone("上半身", (0, 0, 1.03), (0, 0, 1.11), "腰")
    bone("上半身1", (0, 0, 1.11), (0, 0, 1.19), "上半身")
    bone("上半身2", (0, 0, 1.19), (0, 0, 1.38), "上半身1")
    bone("首", (0, 0, 1.38), (0, 0, 1.47), "上半身2")
    bone("頭", (0, 0, 1.47), (0, 0, 1.61), "首")
    for side, x in (("左", 1), ("右", -1)):
        bone(side + "肩", (0.02 * x, 0, 1.36), (0.08 * x, 0, 1.36), "上半身2")
        bone(side + "腕", (0.08 * x, 0, 1.36), (0.33 * x, 0, 1.36), side + "肩")
        bone(side + "ひじ", (0.33 * x, 0, 1.36), (0.56 * x, 0, 1.36), side + "腕")
        bone(side + "手首", (0.56 * x, 0, 1.36), (0.62 * x, 0, 1.36), side + "ひじ")
        bone(side + "足", (0.09 * x, 0, 0.95), (0.09 * x, 0, 0.52), "下半身")
        bone(side + "ひざ", (0.09 * x, 0, 0.52), (0.09 * x, 0.01, 0.09), side + "足")
        bone(side + "足首", (0.09 * x, 0.01, 0.09), (0.09 * x, -0.1, 0.02), side + "ひざ")
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def pelvis_after(arm):
    """Pelvis head/tail after normalising, then after the rig script's 'tail to the spine head' attach."""
    bones = arm.data.bones
    pelvis, spine = bones["Bip001 Pelvis"], bones["Bip001 Spine"]
    head, tail, spine_head = pelvis.head_local.copy(), pelvis.tail_local.copy(), spine.head_local.copy()
    return head, tail, spine_head, (spine_head - head).length   # length once the tail sits on the spine head


arm = build(pelvis_down=True)
_normalize_armature(bpy.context, arm, [])
head, tail, spine_head, attached = pelvis_after(arm)
check("an MMD pelvis (下半身 pointing down from the waist) now starts at the hips, below the spine",
      head.z < spine_head.z - 0.05, "pelvis head z %.3f, spine head z %.3f" % (head.z, spine_head.z))
check("... and points up to the spine head", (tail - spine_head).length < 1e-4 and tail.z > head.z,
      "pelvis tail %s, spine head %s" % (tuple(round(v, 4) for v in tail), tuple(round(v, 4) for v in spine_head)))
check("... so the rig script's tail-to-spine attach keeps a real bone (Rigify needs the chain)", attached > 0.05,
      "length after attach %.4f m" % attached)
check("the pelvis keeps its name and its children (legs) for the skin weights",
      arm.data.bones.get("Bip001 Pelvis") is not None
      and arm.data.bones["Bip001 L Thigh"].parent.name == "Bip001 Pelvis")

arm = build(pelvis_down=False)
_normalize_armature(bpy.context, arm, [])
head, tail, spine_head, attached = pelvis_after(arm)
check("an upright pelvis is left exactly as it was",
      abs(head.z - 0.95) < 1e-4 and abs(tail.z - 1.03) < 1e-4, "head z %.4f tail z %.4f" % (head.z, tail.z))

print("SUMMARY %d failed" % len(failures))
sys.exit(1 if failures else 0)
