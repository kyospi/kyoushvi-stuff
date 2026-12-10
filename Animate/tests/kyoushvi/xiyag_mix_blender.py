# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""XIYAG look per character, and a second donor for the parts the first has nothing for (X-09).

Kyoushvi (1 Dec 2026) wants 小刻_运动服 (no XIYAG preset) with Akekuri's look and the tail from Mifu: Auto picks
Mifu (13 parts fit, it has 尾); Akekuri fits 12 and has no 尾. The character's 'Look from' (Object.ky_xiyag_donor)
picks the donor; after it, shader_choice.fill_donor finds another preset for the meshes left (the tail), and
donor_text tells the user both. Synthetic: no game assets, no bridge.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/xiyag_mix_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy

os.environ["ANIMATE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="ky_xiyag_mix_config_")   # never the user's own
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % (detail,) if detail else ""))
    if not ok:
        failures.append(label)


from setup_wizard.kyoushvi import shader_choice  # noqa: E402

needed = ("donor_candidates", "fill_donor", "donor_text", "_picked", "FILLED")
missing = [name for name in needed if not hasattr(shader_choice, name)]
if missing:
    check("shader_choice has the X-09 pieces", False, missing)
    print("SUMMARY %d failed" % len(failures))
    sys.exit(1)
shader_choice.register()

base = tempfile.mkdtemp(prefix="ky_xiyag_mix_")
FACE = ["面.001", "目.001", "目HL.001", "目白.001", "目影.001", "睫眉.001", "口内.001", "发.001", "发影.001", "肌.001"]


def preset(folder, package, names):
    path = os.path.join(base, "Endfield Preset", folder)
    os.makedirs(path)
    blend = os.path.join(path, package)
    open(blend, "wb").close()
    with open(blend + ".mapping.json", "w", encoding="utf-8") as handle:
        json.dump({"by_material": {name: "000:000" for name in names}}, handle, ensure_ascii=False)
    return blend


akekuri = preset("Akekuri", "秋栗1.0.1.blend", FACE + ["Cloth1.001", "Cloth2.002", "Fur"])
mifu = preset("Mifu", "弥弗1.0.1.blend", FACE + ["Cloth1.001", "Cloth1 Alpha", "Cloth2.001", "尾.001"])
preset("Other", "别人1.0.1.blend", ["颜", "Cloth1"])
model = os.path.join(base, "models", "小刻")
os.makedirs(model)
open(os.path.join(model, "小刻.pmx"), "wb").close()

scene = bpy.context.scene
rig = bpy.data.objects.new("运动服Rig", bpy.data.armatures.new("运动服Rig"))
scene.collection.objects.link(rig)
rig["ky_source_path"] = os.path.join(model, "小刻.pmx")


def part(name, diffuse):
    image = bpy.data.images.get(diffuse) or bpy.data.images.new(diffuse, 1, 1)
    mat = bpy.data.materials.new("Avatar_PMX_%s.001" % name)
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.label, node.image = "cloth_01_D", image
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    return obj


meshes = [part("Part面", "T_actor_sweetpie_face_01_D.png"), part("Pupil", "T_actor_sweetpie_iris_01_D.png"),
          part("Brow", "T_actor_sweetpie_face_01_D.png"), part("Hair", "T_actor_sweetpie_hair_01_D.png"),
          part("Part运动服_皮肤", "T_actor_sweetpie_body_01_D.png"),
          part("Part运动服_外套短裤鞋", "T_actor_sweetpie_cloth_01_D.png"),
          part("Part运动服_内搭与饰件", "T_actor_sweetpie_cloth_02_D.png"),
          part("Part尾", "T_actor_sweetpie_hair_02_D.png")]
tail = meshes[-1]

ranked = [(entry[3], entry[0]) for entry in shader_choice.donor_candidates(scene, rig, meshes)]
check("presets are ranked by the parts they fit (Mifu has the tail too)",
      [name for name, _score in ranked[:2]] == ["Mifu", "Akekuri"] and ranked[0][1] == ranked[1][1] + 1, ranked)
auto = shader_choice.find_xiyag_donor(scene, rig, meshes)
check("Auto borrows the best fit", auto is not None and auto[2] == "Mifu", auto)
picked = shader_choice.find_xiyag_donor(scene, rig, meshes, "Akekuri")
check("a picked preset is used even when another fits more", picked is not None and picked[0] == akekuri, picked)
check("a picked preset that no longer exists falls back to Auto",
      shader_choice.find_xiyag_donor(scene, rig, meshes, "Gone")[2] == "Mifu")

items = [item[0] for item in shader_choice._donor_items(rig, bpy.context)]
check("'Look from' lists Auto and the presets that fit", items[:3] == ["AUTO", "Mifu", "Akekuri"], items)
rig.ky_xiyag_donor = "Akekuri"
check("the pick is read back from the rig, also without the dynamic enum's context",
      shader_choice._picked(scene, rig, meshes) == "Akekuri" and rig.ky_xiyag_donor == "Akekuri",
      (shader_choice._picked(scene, rig, meshes), rig.ky_xiyag_donor))

fill = shader_choice.fill_donor(scene, rig, [tail], {"Akekuri"})
check("the tail Akekuri has nothing for gets Mifu's preset", fill is not None and fill[0] == mifu, fill)
check("... never the first donor again, and nothing when no preset has the part",
      shader_choice.fill_donor(scene, rig, [tail], {"Mifu", "Akekuri"}) is None)

rig[shader_choice.DONOR] = "Akekuri"
rig[shader_choice.FILLED] = json.dumps({"Mifu": ["Part尾"]}, ensure_ascii=False)
text = shader_choice.donor_text(rig)
check("the card says both", text == "Akekuri's preset with this character's textures (Part尾 from Mifu)", text)
check("Apply switches when another look is picked",
      shader_choice.other_donor(rig, "XIYAG", (mifu, mifu + ".mapping.json", "Mifu"))
      and not shader_choice.other_donor(rig, "XIYAG", (akekuri, akekuri + ".mapping.json", "Akekuri")))

# the Character card the user sees (animate_ui), not only shader_choice.draw: Kyoushvi found no 'Look from' there
from setup_wizard.kyoushvi import animate_ui  # noqa: E402


class Layout:
    """Records what a panel draws."""
    def __init__(self, log):
        self.log = log

    def row(self, **_kw):
        return self

    column = box = row

    def prop(self, owner, name, **_kw):
        self.log.append(("prop", name))

    def operator(self, idname, **_kw):
        self.log.append(("operator", idname))

    def label(self, text="", **_kw):
        self.log.append(("label", text))

    def __getattr__(self, _name):
        return lambda *args, **kw: self


shader_choice.bridge_available = lambda: True
rig["gacha_game"] = shader_choice.ENDFIELD
scene.ky_shader_endfield = "XIYAG"
for key in (shader_choice.DONOR, shader_choice.FILLED):
    del rig[key]
rig[shader_choice.APPLIED] = "XIYAG"
rig[shader_choice.DONOR] = "Mifu"
rig.ky_xiyag_donor = "Mifu"
drawn = []
animate_ui._draw_shader_card_row(Layout(drawn), bpy.context, rig)
check("the Character card shows 'Look from' for a character without a preset", ("prop", "ky_xiyag_donor") in drawn,
      drawn)
check("... and no Apply while the look is the one applied",
      ("operator", shader_choice.KYOUSHVI_OT_SwitchShader.bl_idname) not in drawn, drawn)
rig.ky_xiyag_donor = "Akekuri"
drawn = []
animate_ui._draw_shader_card_row(Layout(drawn), bpy.context, rig)
check("picking another look shows Apply", ("operator", shader_choice.KYOUSHVI_OT_SwitchShader.bl_idname) in drawn,
      drawn)

print("SUMMARY %d failed" % len(failures))
sys.exit(1 if failures else 0)
