# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-29 (Kyoushvi, 21 Nov 2026: "coba bantu atasi cloth yang tidak sesuai ini", Elyms sitting).

The legs' capsules took their radius from the nearest vertices of every mesh: around Elyms' lower thigh her long coat
outnumbers the skin, so the capsule was 29 cm wide (the skin is 5 cm). Cloth hanging there was shoved far off the
leg, or, starting inside that capsule at rest, got no leg collision at all. A leg's radius is now at most 1.4 times
its innermost surface (the skin under the cloth); a leg with nothing around it keeps the radius it had.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b29_skirt_leg_radius_blender.py
"""
import sys
from pathlib import Path

import addon_utils
import bmesh
import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import sway_spring  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

# ---------------------------------------------------------------- two legs; a long coat around the left one only
rig = bpy.data.objects.new("Coat", bpy.data.armatures.new("Coat"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
hips = edit.new("DEF-spine")
hips.head, hips.tail = (0, 0, 0.95), (0, 0, 1.10)
for side, x in (("L", 0.1), ("R", -0.6)):   # the right leg far from the coat
    thigh = edit.new("DEF-thigh." + side)
    thigh.head, thigh.tail, thigh.parent = (x, 0, 0.95), (x, 0, 0.55), hips
    shin = edit.new("DEF-shin." + side)
    shin.head, shin.tail, shin.parent = (x, 0, 0.55), (x, 0, 0.12), thigh
coat = edit.new("Bn_qunbai_a01")          # a coat tail hanging 12 cm in front of the left thigh's axis
coat.head, coat.tail, coat.parent = (0.1, -0.12, 0.93), (0.1, -0.12, 0.70), hips
bpy.ops.object.mode_set(mode="OBJECT")
rig.data.collections.new("Clothes").assign(rig.data.bones["Bn_qunbai_a01"])

mesh = bpy.data.meshes.new("Body")
shape = bmesh.new()
for x in (0.1, -0.6):                     # the legs' skin: 6 cm rings along them, few vertices
    for ring in range(17):
        bmesh.ops.create_circle(shape, cap_ends=False, segments=16, radius=0.06,
                                matrix=Matrix.Translation((x, 0, 0.15 + 0.05 * ring)))
for ring in range(24):                    # the coat: a 30 cm tube around the left thigh, far more vertices
    bmesh.ops.create_circle(shape, cap_ends=False, segments=64, radius=0.30,
                            matrix=Matrix.Translation((0.1, 0, 0.60 + 0.015 * ring)))
shape.to_mesh(mesh)
shape.free()
body = bpy.data.objects.new("Body", mesh)
scene.collection.objects.link(body)
body.parent = rig
body.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()

found = dict(sway_spring.body_colliders(scene, rig))
left, right = found.get("DEF-thigh.L"), found.get("DEF-thigh.R")
check("B29-1 the left thigh, inside a 30 cm coat, gets a leg-sized capsule (at most 1.4 x its 6 cm skin)",
      left is not None and 0.05 < left <= 0.06 * 1.4 + 1e-6, left and round(left * 100, 1))
check("B29-2 the right thigh, with nothing around it, keeps the radius it had (its skin, 6 cm)",
      right is not None and abs(right - 0.06) < 0.004, right and round(right * 100, 1))
pairs = sway_spring._pairs(rig, sway_spring.chains(rig, "CLOTHES"), sway_spring.body_colliders(scene, rig))
kept = dict(pairs.get("Bn_qunbai_a01", [])).get("DEF-thigh.L")
check("B29-3 the coat tail 12 cm in front of the thigh collides with it, kept at the leg (not 30 cm off, not skipped)",
      kept is not None and kept < 0.10, kept and round(kept * 100, 1))

failed = [name for name, ok in RESULTS if not ok]
print("B-29 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: %s" % failed[0])
