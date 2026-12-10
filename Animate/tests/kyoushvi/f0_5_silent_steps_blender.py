# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.5: two setup steps that used to fail quietly (bugs B-07 and B-08).

Spec: docs/kyoushvi/specs/F0.5.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f0_5_silent_steps_blender.py
"""
import ast
import contextlib
import io
import math
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Matrix

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


def matrices_close(left, right, tolerance=1e-5):
    return all(abs(left[row][col] - right[row][col]) < tolerance for row in range(4) for col in range(4))


# ---- K1 (B-07): no class reads self.context without ever setting it. ----
source = (REPO / "setup_wizard" / "set_up_head_driver.py").read_text(encoding="utf-8")
offenders = []
for node in ast.walk(ast.parse(source)):
    if not isinstance(node, ast.ClassDef):
        continue
    uses = [sub for sub in ast.walk(node)
            if isinstance(sub, ast.Attribute) and sub.attr == "context"
            and isinstance(sub.value, ast.Name) and sub.value.id == "self"]
    reads = [sub.lineno for sub in uses if isinstance(sub.ctx, ast.Load)]
    if reads and not any(isinstance(sub.ctx, ast.Store) for sub in uses):
        offenders.append("%s line %s" % (node.name, reads))
check("K1 no head-driver operator reads an unset self.context", not offenders, "; ".join(offenders))

# ---- K2 / K3 (B-08): the HC Child Of constraint gets its inverse without selecting HC. ----
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.set_up_head_driver import setup_ake_head_driver_system  # noqa: E402


def build_scene(hc_in_view_layer):
    """An armature with a tilted, raised head bone and the HC/HF/HR light-control empties."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)
    scene = bpy.context.scene

    armature = bpy.data.armatures.new("Body")
    rig = bpy.data.objects.new("Body", armature)
    scene.collection.objects.link(rig)
    rig.location = (0.3, -0.2, 0.1)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bone = armature.edit_bones.new("Bip001_Head")
    bone.head = (0.0, 0.0, 1.5)
    bone.tail = (0.0, 0.1, 1.7)
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.rotation_euler = (0.0, 0.0, math.radians(30.0))

    hidden = bpy.data.collections.new("Stash")
    scene.collection.children.link(hidden)
    empties = {}
    for name in ("HC", "HF", "HR"):
        empty = bpy.data.objects.new(name, None)
        (scene.collection if hc_in_view_layer else hidden).objects.link(empty)
        empties[name] = empty
    empties["HF"].parent = empties["HC"]
    empties["HR"].parent = empties["HC"]
    if not hc_in_view_layer:
        bpy.context.view_layer.layer_collection.children["Stash"].exclude = True
    bpy.context.view_layer.update()
    return rig, empties["HC"]


for in_view_layer in (False, True):
    label = "in the view layer" if in_view_layer else "outside the view layer"
    rig, hc = build_scene(in_view_layer)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        setup_ake_head_driver_system(bpy.context)
    bpy.context.view_layer.update()

    constraint = next((c for c in hc.constraints if c.type == "CHILD_OF"), None)
    head = rig.pose.bones["Bip001_Head"]
    expected = (rig.matrix_world @ head.matrix).inverted()
    check("K2 HC %s: Child Of targets the head bone" % label,
          constraint is not None and constraint.target == rig and constraint.subtarget == "Bip001_Head")
    check("K2 HC %s: the inverse matrix cancels the head bone transform" % label,
          constraint is not None and matrices_close(Matrix(constraint.inverse_matrix), expected),
          "identity" if constraint is not None and matrices_close(Matrix(constraint.inverse_matrix), Matrix()) else "")
    check("K2 HC %s: the inverse is final, not left for a later evaluation" % label,
          constraint is not None and not constraint.set_inverse_pending)
    check("K2 HC %s: nothing fails quietly" % label,
          "Notice setting HC Child Of inverse" not in printed.getvalue(), printed.getvalue().strip()[:160])
    if in_view_layer:
        head_world = rig.matrix_world @ head.head
        distance = (hc.matrix_world.translation - head_world).length
        check("K3 HC stays at the head once the constraint is on", distance < 1e-4, "%.5f m away" % distance)

failed = [name for name, ok in RESULTS if not ok]
print("F0.5 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
