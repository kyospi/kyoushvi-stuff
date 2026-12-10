# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""XIYAG Skin tone (X-10): a paler or warmer XIYAG skin per character (Kyoushvi, 1 Dec 2026: "tone wajah yellowish").

XIYAG's skin is warmer than AKE's on every preset (they share the common skin LUT). Object.ky_xiyag_skin scales the
Ruri Uber '_BaseColor' of the character's skin materials (uber part 'Face') in the bridge's parameter table: +1 paler
and cooler, -1 warmer, 0 XIYAG's own. XIYAG's own value is kept on the rig, so moving the slider never compounds,
and the clothes are never touched. A stand-in for the bridge's core module records the parameter writes.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/xiyag_skin_blender.py
"""
import json
import sys
import types
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % (detail,) if detail else ""))
    if not ok:
        failures.append(label)


from setup_wizard.kyoushvi import shader_choice  # noqa: E402

if not hasattr(shader_choice, "apply_skin_tone"):
    check("shader_choice has apply_skin_tone", False)
    print("SUMMARY %d failed" % len(failures))
    sys.exit(1)

# ---- a stand-in for the bridge's core: one parameter image, a value per (image, column)
TABLE = {}
image = bpy.data.images.new("CMB Uber Params test", 4, 2, float_buffer=True)
core = types.ModuleType("character_material_bridge_user.core")
core.material_uber_part = lambda material: material.get("part")
core.mat_param_image = lambda material: image
core.material_param_col = lambda material: material.get("col")
core.read_param = lambda pixels, width, column, part, name: (
    list(TABLE[(column, name)]) if isinstance(TABLE[(column, name)], list) else TABLE[(column, name)])


def write_params(img, column, updates):
    for part, name, value in updates:
        assert part == "Face", part
        TABLE[(column, name)] = list(value) if isinstance(value, (list, tuple)) else value
    return {"written": len(updates)}


core.write_params = write_params
package = types.ModuleType("character_material_bridge_user")
package.core = core
sys.modules["character_material_bridge_user"] = package
sys.modules["character_material_bridge_user.core"] = core

shader_choice.register()
scene = bpy.context.scene
rig = bpy.data.objects.new("运动服Rig", bpy.data.armatures.new("运动服Rig"))
scene.collection.objects.link(rig)
made = []
for name, part, column, colour in (("Part面__面", "Face", 3, [1.0, 0.9, 0.8, 1.0]),
                                   ("Part肌__肌", "Face", 4, [0.95, 0.85, 0.75, 1.0]),
                                   ("PartCloth1__Cloth1", "Standard", 5, [0.5, 0.5, 0.5, 1.0])):
    material = bpy.data.materials.new("M_" + name)
    material["part"], material["col"] = part, column
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    obj.data.materials.append(material)
    scene.collection.objects.link(obj)
    TABLE[(column, "_BaseColor")] = colour
    TABLE[(column, "_EnableVFXColorAdjustment")] = 0.0
    TABLE[(column, "_ColorAdjustmentSaturation")] = 1.0
    TABLE[(column, "_ColorAdjustmentBrightness")] = 1.0
    made.append(name)
rig[shader_choice.APPLIED] = "XIYAG"
rig["ky_shader_parts"] = json.dumps(made)

rig.ky_xiyag_skin = 1.0
face, skin, cloth = TABLE[(3, "_BaseColor")], TABLE[(4, "_BaseColor")], TABLE[(5, "_BaseColor")]
check("Skin tone 1 makes the face paler and cooler (less red, more blue)",
      face[0] < 1.0 and face[2] > 0.8 and face[2] / face[0] > 0.8 / 1.0 * 1.05, face)
check("... the body skin too", skin[2] / skin[0] > 0.75 / 0.95 * 1.05, skin)
check("... the clothes are left as XIYAG made them", cloth == [0.5, 0.5, 0.5, 1.0], cloth)
check("... alpha is kept", face[3] == 1.0, face)
check("... and the skin is desaturated through the uber's colour adjustment",
      TABLE[(3, "_EnableVFXColorAdjustment")] == 1.0 and TABLE[(3, "_ColorAdjustmentSaturation")] < 1.0
      and TABLE[(5, "_EnableVFXColorAdjustment")] == 0.0, [TABLE[(c, "_ColorAdjustmentSaturation")] for c in (3, 5)])
rig.ky_xiyag_skin = 0.5
rig.ky_xiyag_skin = 0.5
half = TABLE[(3, "_BaseColor")]
rig.ky_xiyag_skin = 0.0
check("moving the slider never compounds: 0 gives XIYAG's own colour back",
      [round(v, 6) for v in TABLE[(3, "_BaseColor")]] == [1.0, 0.9, 0.8, 1.0], TABLE[(3, "_BaseColor")])
check("... and 0.5 lies between", 1.0 > half[0] > face[0], (half, face))
check("... with the colour adjustment back as XIYAG had it", TABLE[(3, "_EnableVFXColorAdjustment")] == 0.0
      and TABLE[(3, "_ColorAdjustmentSaturation")] == 1.0)
rig.ky_xiyag_skin = -1.0
warm = TABLE[(3, "_BaseColor")]
check("Skin tone -1 makes it warmer", warm[0] > 1.0 and warm[2] < 0.8, warm)

del rig[shader_choice.APPLIED]
rig.ky_xiyag_skin = 1.0
check("without XIYAG on the character nothing is written", TABLE[(3, "_BaseColor")] == warm, TABLE[(3, "_BaseColor")])

print("SUMMARY %d failed" % len(failures))
sys.exit(1 if failures else 0)
