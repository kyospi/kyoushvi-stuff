# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""XIYAG donor: a character without a XIYAG preset borrows the best-fitting one, with its own textures
(Kyoushvi's request, 1 Dec 2026: "aku ingin XIYAG, bukan AKE" for 小刻_运动服, which has no preset).

XIYAG's shader (Ruri Uber) is the same for every character; a preset differs in textures and tuning. For a character
with Endfield game textures (T_actor_<code>_*) and no preset of its own, shader_choice.find_xiyag_donor picks the
preset whose PMX material names fit best (Akekuri for 小刻: 面, 目, 目HL, 目白, 目影, 睫眉, 口内, 发, 发影, 肌, Cloth1,
Cloth2); _pmx_names(donor=True) gives the skin and outfit parts the donor's names (肌, ClothN by texture set);
after the bridge, _own_textures swaps the donor's T_actor_<donor>_* images for this character's files with the same
suffix (a missing emission mask is switched off; common textures stay). Synthetic: no game assets, no bridge.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/xiyag_donor_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy

os.environ["ANIMATE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="ky_xiyag_config_")   # never the user's own
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % (detail,) if detail else ""))
    if not ok:
        failures.append(label)


try:
    from setup_wizard.kyoushvi import shader_choice
    find_donor, own_textures = shader_choice.find_xiyag_donor, shader_choice._own_textures
except (ImportError, AttributeError) as error:
    check("shader_choice has find_xiyag_donor and _own_textures", False, str(error))
    print("SUMMARY %d failed" % len(failures))
    sys.exit(1)

base = tempfile.mkdtemp(prefix="ky_xiyag_donor_")


def preset(folder, package, names):
    path = os.path.join(base, "Endfield Preset", folder)
    os.makedirs(path)
    blend = os.path.join(path, package)
    open(blend, "wb").close()
    with open(blend + ".mapping.json", "w", encoding="utf-8") as handle:
        json.dump({"by_material": {name: "000:000" for name in names}}, handle, ensure_ascii=False)
    return blend


akekuri = preset("Akekuri", "秋栗1.0.1.blend", ["面.001", "目.001", "目HL.001", "目白.001", "目影.001", "睫眉.001",
                                               "口内.001", "发.001", "发影.001", "肌.001", "Cloth1.001", "Cloth2.002"])
preset("Other", "别人1.0.1.blend", ["颜", "发", "Cloth1"])
model = os.path.join(base, "models", "小刻")
os.makedirs(os.path.join(model, "other tex"))
open(os.path.join(model, "小刻.pmx"), "wb").close()


def image(stem, where=model):
    img = bpy.data.images.new(stem + ".png", 2, 2)
    img.filepath_raw = os.path.join(where, stem + ".png")
    img.file_format = "PNG"
    img.save()
    return img


for stem in ("face_01_D", "face_01_N", "iris_01_D", "hair_01_D", "hair_02_D", "body_01_D", "body_01_N",
             "cloth_01_D", "cloth_01_N", "cloth_01_P", "cloth_02_D", "cloth_02_N", "cloth_02_P"):
    image("T_actor_sweetpie_" + stem, os.path.join(model, "other tex") if stem.endswith(("_N", "_P")) else model)

scene = bpy.context.scene
rig = bpy.data.objects.new("运动服Rig", bpy.data.armatures.new("运动服Rig"))
scene.collection.objects.link(rig)
rig["ky_source_path"] = os.path.join(model, "小刻.pmx")


def part(name, diffuse):
    mat = bpy.data.materials.new("Avatar_PMX_%s.001" % name)
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.label = "cloth_01_D"
    node.image = bpy.data.images.get(diffuse) if diffuse else None
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


meshes = [part("Part面", "T_actor_sweetpie_face_01_D.png"), part("Pupil", "T_actor_sweetpie_iris_01_D.png"),
          part("Brow", "T_actor_sweetpie_face_01_D.png"), part("Hair", "T_actor_sweetpie_hair_01_D.png"),
          part("Part目影", None), part("Part运动服_皮肤", "T_actor_sweetpie_body_01_D.png"),
          part("Part运动服_外套短裤鞋", "T_actor_sweetpie_cloth_01_D.png"),
          part("Part运动服_内搭与饰件", "T_actor_sweetpie_cloth_02_D.png"),
          part("Part尾", "T_actor_sweetpie_hair_02_D.png")]

check("小刻 has no XIYAG preset of its own", shader_choice.find_xiyag(scene, rig) is None)
found = find_donor(scene, rig, meshes)
check("the best-fitting preset is borrowed (Akekuri: 12 names fit, the other preset 2)",
      found is not None and found[0] == akekuri and found[2] == "Akekuri", found)

# 小刻 in Downloads: no 'Endfield Preset' above it and no asset folder; the folder found for the first character
# is remembered, so the next one still finds the presets
elsewhere = tempfile.mkdtemp(prefix="ky_downloads_")
open(os.path.join(elsewhere, "小刻.pmx"), "wb").close()
rig2 = bpy.data.objects.new("Rig2", bpy.data.armatures.new("Rig2"))
rig2["ky_source_path"] = os.path.join(elsewhere, "小刻.pmx")
check("the preset folder is remembered", any(f.endswith("Endfield Preset") for f in shader_choice.remembered_folders()),
      shader_choice.remembered_folders())
shader_choice.invalidate_cache()
found2 = find_donor(scene, rig2, meshes)
check("... and a model in another folder still finds its donor there", found2 is not None and found2[2] == "Akekuri",
      found2)

names = {mat.name.split(".")[0][len("Avatar_PMX_"):]: pmx
         for mat, pmx in shader_choice._pmx_names(meshes, akekuri + ".mapping.json", donor=True).items()}
check("standard MMD parts keep their names", names.get("Part面") == "面" and names.get("Pupil") == "目"
      and names.get("Part目影") == "目影", names)
check("the skin gets the donor's skin (肌)", names.get("Part运动服_皮肤") == "肌", names)
check("the outfit parts get the donor's outfits by texture set (cloth_01 -> Cloth1, cloth_02 -> Cloth2)",
      names.get("Part运动服_外套短裤鞋") == "Cloth1" and names.get("Part运动服_内搭与饰件") == "Cloth2", names)
check("a part the donor has nothing for (the tail) gets no name: it keeps the built-in shader",
      "Part尾" not in names, names)
plain = shader_choice._pmx_names(meshes, akekuri + ".mapping.json")
check("without donor, non-standard parts still get no name (a character's own preset is unchanged)",
      not any(pmx in ("肌", "Cloth1", "Cloth2") for pmx in plain.values()), sorted(plain.values()))

# a PMX model without game textures borrows nothing
def tex(obj):
    return next(n for n in obj.material_slots[0].material.node_tree.nodes if n.type == "TEX_IMAGE")


bpy.data.images["T_actor_sweetpie_face_01_D.png"].name = "face.png"
saved = {obj.name: tex(obj).image for obj in meshes}
for obj in meshes:
    tex(obj).image = bpy.data.images["face.png"]
shader_choice._DONOR_CACHE.clear()
check("a model without Endfield game textures borrows no preset", find_donor(scene, rig, meshes) is None)
bpy.data.images["face.png"].name = "T_actor_sweetpie_face_01_D.png"
for obj in meshes:
    tex(obj).image = saved[obj.name]

# after the bridge: the donor's textures on the new parts
neutral = bpy.data.images.new("RuriNeutral_0.000_0.000_0.000_1.000_nc.003", 1, 1)
common = bpy.data.images.new("T_actor_common_cloth_04_RD.029", 1, 1)
donor_cloth = bpy.data.materials.new("M_actor_karin_cloth_01.001")
for suffix in ("D", "N", "P", "E"):
    node = donor_cloth.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.new("T_actor_karin_cloth_01_%s.001" % suffix, 1, 1)
node = donor_cloth.node_tree.nodes.new("ShaderNodeTexImage")
node.image = common
made = []
for name in ("Part运动服_外套短裤鞋__Cloth1", "Part运动服_内搭与饰件__Cloth2"):
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    obj.data.materials.append(donor_cloth)       # one donor material for both outfit parts
    made.append(obj)
stems = {obj.name: shader_choice._diffuse_stem(obj.material_slots[0].material) for obj in meshes}
swapped = own_textures(made, stems, rig["ky_source_path"])


def images(obj):
    return sorted(n.image.name for n in obj.material_slots[0].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)


coat, inner = images(made[0]), images(made[1])
check("the coat gets 小刻's cloth_01 D/N/P instead of the donor's", {"T_actor_sweetpie_cloth_01_D.png",
      "T_actor_sweetpie_cloth_01_N.png", "T_actor_sweetpie_cloth_01_P.png"} <= set(coat), coat)
check("... the donor's emission mask (小刻 has none) is switched off, the common ramp stays",
      neutral.name in coat and common.name in coat and not any("karin" in n for n in coat), coat)
check("the inner outfit gets its own copy of the shared donor material with cloth_02",
      made[0].material_slots[0].material != made[1].material_slots[0].material
      and {"T_actor_sweetpie_cloth_02_D.png", "T_actor_sweetpie_cloth_02_N.png"} <= set(inner), inner)
check("images swapped are counted", swapped == 6, swapped)

# a result file saved before ky_source_path existed (Kay_result.blend, Kyoushvi 3 Dec 2026: blue hair from the donor):
# the folder holding the character's own game images on disk is used instead
bare = bpy.data.objects.new("BareRig", bpy.data.armatures.new("BareRig"))
folder = shader_choice._texture_folder(bare, meshes) if hasattr(shader_choice, "_texture_folder") else None
check("without a source path, the textures are looked for in the folder of the character's own images",
      folder is not None and os.path.normcase(os.path.normpath(folder)) == os.path.normcase(os.path.normpath(model)),
      folder)
check("... a source path that exists is still used first",
      folder is not None and shader_choice._texture_folder(rig, meshes) == rig["ky_source_path"])
bare[shader_choice.DONOR] = "Akekuri"
bare["ky_shader_donor_swapped"] = 0
text = shader_choice.donor_text(bare)
check("the card does not claim this character's textures when none were found",
      "with this character's textures" not in text and "not found" in text, text)
bare["ky_shader_donor_swapped"] = 6
check("... and does when they were", "with this character's textures" in shader_choice.donor_text(bare))

print("SUMMARY %d failed" % len(failures))
sys.exit(1 if failures else 0)
