# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""XIYAG preset found by the model's name (Kyoushvi, 28 Nov 2026: "ini kenapa tidak pakai shader xiyag?").

Endmind's PMX folder is "Endmind", its model "男管理员_Unmasked.pmx", XIYAG's preset folder "Male Endministrator" with
"男管理员1.0.1.blend": the lookup only compared folder names, found nothing and the setup kept the built-in shader.
Fake folders only (empty files), no game assets.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/xiyag_match_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="ky_config_"))   # remembered XIYAG folders: never the user's own
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import shader_choice  # noqa: E402

root = Path(tempfile.mkdtemp(prefix="ky_xiyag_")) / "ENDFIELD" / "CHARACTER"
presets = root / "Endfield Preset"
for folder, package in (("Male Endministrator", "男管理员1.0.1.blend"), ("Female Endministrator", "女管理员1.0.1.blend"),
                        ("Laevatain", "莱万汀材质包1.0.2.blend")):
    (presets / folder).mkdir(parents=True)
    (presets / folder / package).write_bytes(b"")
    (presets / folder / (package + ".mapping.json")).write_text("{}", encoding="utf-8")
for folder, model in (("Endmind", "男管理员_Unmasked.pmx"), ("Laevatain", "Laevatain.pmx"), ("Someone", "无名.pmx")):
    (root / "PMX" / folder).mkdir(parents=True)
    (root / "PMX" / folder / model).write_bytes(b"")

scene = bpy.context.scene
scene.ky_character_path = ""   # the lookup must not need the scene's last character


def rig_for(name, folder):
    rig = bpy.data.objects.new(name + "Rig", bpy.data.armatures.new(name))
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    rig["gacha_character"] = name
    rig["ky_source_path"] = str(root / "PMX" / folder)
    return rig


shader_choice.invalidate_cache()
found = shader_choice.find_xiyag(scene, rig_for("Endmind", "Endmind"))
check("Endmind (model 男管理员) gets the Male Endministrator package and its mapping",
      found is not None and Path(found[0]).parent.name == "Male Endministrator" and found[1] is not None, found)
found = shader_choice.find_xiyag(scene, rig_for("Laevatain", "Laevatain"))
check("a preset folder named like the character still wins (Laevatain)",
      found is not None and Path(found[0]).parent.name == "Laevatain", found)
found = shader_choice.find_xiyag(scene, rig_for("Someone", "Someone"))
check("no package name in the model's name and no folder name: no preset", found is None, found)
check("package cores", shader_choice._package_core("男管理员1.0.1.blend") == "男管理员"
      and shader_choice._package_core("莱万汀材质包1.0.2.blend") == "莱万汀",
      (shader_choice._package_core("男管理员1.0.1.blend"), shader_choice._package_core("莱万汀材质包1.0.2.blend")))

# a second character's parts carry Blender's '.001': they still get their PMX names (hair 发, brows 睫眉)
mapping = presets / "Male Endministrator" / "男管理员1.0.1.blend.mapping.json"
mapping.write_text('{"by_material": {"发.017": "008:000", "睫眉.017": "005:000", "面.018": "001:000"}}', encoding="utf-8")
made = []
for part in ("Hair.001", "Brow.001", "Part面.001"):
    obj = bpy.data.objects.new(part, bpy.data.meshes.new(part))
    obj.data.materials.append(bpy.data.materials.new("Avatar_PMX_" + part))
    made.append(obj)
names = {obj.name: pmx for obj in made for material, pmx in shader_choice._pmx_names(made, str(mapping)).items()
         if obj.material_slots[0].material == material}
check("'.001' parts of a second character get their PMX names", names == {"Hair.001": "发", "Brow.001": "睫眉",
                                                                          "Part面.001": "面"}, names)

failed = [name for name, ok in RESULTS if not ok]
print("XIYAG match: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
sys.exit(1 if failed else 0)
