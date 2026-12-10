# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-38: XIYAG on a character whose mesh differs from its preset's reference mesh (Kyoushvi, 4 Dec 2026:
"Shader switch failed, built-in shader kept: RuntimeError: Error: Face__面: mesh...").

The bridge's "Restore Final Package Mesh Corrections" refuses a mesh whose positions or topology order differ from
the preset's reference mesh, and asks to switch it off for a different model. Animate switched it off only for a
borrowed preset (X-08); a character's own preset on an edited or re-exported model failed outright. Now the apply is
tried again once without the corrections and source UVs, and the user's bridge settings are put back.
Synthetic: stand-in bridge operators, no game assets.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b38_xiyag_mesh_corrections_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy

os.environ["ANIMATE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="b38_config_")   # never the user's own
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from setup_wizard.kyoushvi import shader_choice  # noqa: E402

failures = []
calls = []
MESSAGE = ("Face__面: mesh positions/topology order differ from the final package's reference mesh; cannot safely "
           "restore corrections")


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % (detail,) if detail else ""))
    if not ok:
        failures.append(label)


class Settings(bpy.types.PropertyGroup):
    restore_final_mesh: bpy.props.BoolProperty(default=True)
    transfer_source_uv: bpy.props.BoolProperty(default=True)


class Step(bpy.types.Operator):
    bl_idname = "cmb.preview"
    bl_label = "stand-in"
    filepath: bpy.props.StringProperty()

    def execute(self, context):
        return {"FINISHED"}


class LoadPackage(Step):
    bl_idname = "cmb.load_package"


class LoadPreset(Step):
    bl_idname = "cmb.load_preset"


class Apply(bpy.types.Operator):
    """Fails like the bridge while the corrections are on; otherwise makes the transplanted part."""
    bl_idname = "cmb.apply"
    bl_label = "stand-in"

    def execute(self, context):
        settings = context.scene.cmb_settings
        calls.append((settings.restore_final_mesh, settings.transfer_source_uv))
        if settings.restore_final_mesh:
            self.report({"ERROR"}, MESSAGE)
            return {"CANCELLED"}
        obj = bpy.data.objects.new("Face__面", bpy.data.meshes.new("Face__面"))
        context.scene.collection.objects.link(obj)
        return {"FINISHED"}


for cls in (Settings, Step, LoadPackage, LoadPreset, Apply):
    bpy.utils.register_class(cls)
bpy.types.Scene.cmb_settings = bpy.props.PointerProperty(type=Settings)

scene = bpy.context.scene
rig = bpy.data.objects.new("小刻Rig", bpy.data.armatures.new("小刻Rig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "ENDFIELD"
face = bpy.data.objects.new("Face", bpy.data.meshes.new("Face"))
scene.collection.objects.link(face)
face.parent = rig
face.modifiers.new("Armature", "ARMATURE").object = rig
face.data.materials.append(bpy.data.materials.new("Avatar_PMX_面"))

work = tempfile.mkdtemp(prefix="b38_")
package = os.path.join(work, "小刻1.0.1.blend")
open(package, "wb").close()
mapping = package + ".mapping.json"
with open(mapping, "w", encoding="utf-8") as handle:
    json.dump({"by_material": {"面": "000:000"}}, handle, ensure_ascii=False)

try:
    facts = shader_choice.apply_xiyag(bpy.context, rig, package, mapping)
    error = None
except RuntimeError as caught:
    facts, error = None, caught
check("XIYAG with the character's own preset still applies when its mesh differs from the preset's", error is None,
      error)
check("... tried with the corrections first, then once without corrections and source UVs",
      calls == [(True, True), (False, False)], calls)
check("... the part is made", "Face__面" in bpy.data.objects and rig.get(shader_choice.APPLIED) == "XIYAG",
      rig.get(shader_choice.APPLIED))
settings = scene.cmb_settings
check("the user's bridge settings are put back", settings.restore_final_mesh and settings.transfer_source_uv,
      (settings.restore_final_mesh, settings.transfer_source_uv))
check("the material name is put back", face.data.materials[0].name == "Avatar_PMX_面", face.data.materials[0].name)

# any other bridge error is not retried
calls.clear()
Apply.execute = lambda self, context: (calls.append(1), self.report({"ERROR"}, "Package changed"), {"CANCELLED"})[2]
try:
    shader_choice.apply_xiyag(bpy.context, rig, package, mapping)
    other = None
except RuntimeError as caught:
    other = caught
check("another bridge error still fails, after one try", other is not None and calls == [1], (other, calls))

print("SUMMARY %d failed" % len(failures))
sys.exit(1 if failures else 0)
