# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Revision R1 (16 Nov 2026): Fix Textures, walk Clear, look controls, face sliders, hair/cloth toggle, lipsync.

Spec: docs/kyoushvi/specs/R1.md. Synthetic scenes only, no game assets.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/r1_revision_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="ky_config_"))   # remembered XIYAG folders: never the user's own
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="r1_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import setup_report, setup_report_ui, texture_fix  # noqa: E402

scene = bpy.context.scene


def png(path, size=4):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = bpy.data.images.new("tmp_" + path.stem, size, size)
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def character_with_images(names):
    """A rig, a skinned mesh, and one material using an image node per name (paths that do not exist)."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
    mesh = bpy.data.meshes.new("Hero")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    body = bpy.data.objects.new("Hero", mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    material = bpy.data.materials.new("HeroSkin")
    mesh.materials.append(material)
    group = bpy.data.node_groups.new("Skin Group", "ShaderNodeTree")
    images = {}
    for index, (image_name, path) in enumerate(names):
        image = bpy.data.images.new(image_name, 2, 2)
        image.source = "FILE"
        image.filepath = path
        images[image_name] = image
        tree = group if index % 2 else material.node_tree   # half of them inside a node group
        tree.nodes.new("ShaderNodeTexImage").image = image
    material.node_tree.nodes.new("ShaderNodeGroup").node_tree = group
    return rig, images


# ---------------------------------------------------------------- R1.3 Fix Textures
character = work / "rip" / "Character" / "Hero" / "Hero"
png(character / "Textures" / "t_body_d.png")
png(work / "rip" / "Character" / "Hero" / "Hero swimsuit" / "Extra.png")
(work / "rip" / "Character" / "Hero" / "Hero nighty").mkdir(parents=True)
png(work / "elsewhere" / "T_Nowhere.png")
scene.ky_character_path = str(character)
rig, images = character_with_images([("T_Body_D.png.001", "C:/gone/away/T_Body_D.png"),
                                     ("Extra.png", "//old/Extra.png"),
                                     ("T_Nowhere.png", "D:/never/T_Nowhere.png")])
packed = bpy.data.images.new("Packed", 2, 2)
packed.pack()
bpy.data.materials["HeroSkin"].node_tree.nodes.new("ShaderNodeTexImage").image = packed
check("R1.3 broken textures are found, packed ones are not", [i.name for i in texture_fix.broken_images(scene)]
      == ["Extra.png", "T_Body_D.png.001", "T_Nowhere.png"], [i.name for i in texture_fix.broken_images(scene)])
setup_report_ui.store_report(scene, setup_report.build_report(
    {"state": "SUCCESS", "audit": {"missing_images": [
        {"name": n, "origin": "character", "materials": ["HeroSkin"], "filepath": "x"}
        for n in ("T_Body_D.png", "Extra.png")]}}, ""))
# Q-21 (SETUP-09): the Fix button count comes from broken_images(scene) (3 here), not report findings (2).
check("R1.3 broken_images() sets the count on the Fix Textures button (Q-21, SETUP-09)",
      scene.ky_broken_textures == 3, scene.ky_broken_textures)
result = bpy.ops.kyoushvi.fix_textures()
body = images["T_Body_D.png.001"]
check("R1.3 Fix Textures links a file found under another case and without the .001",
      result == {"FINISHED"} and Path(body.filepath) == character / "Textures" / "t_body_d.png" and body.size[0] == 4,
      (body.filepath, tuple(body.size)))
check("R1.3 a file in another outfit folder of the character is found too",
      Path(images["Extra.png"].filepath).parent.name == "Hero swimsuit", images["Extra.png"].filepath)
check("R1.3 what is still missing is counted on the button", scene.ky_broken_textures == 1
      and [i.name for i in texture_fix.broken_images(scene)] == ["T_Nowhere.png"], scene.ky_broken_textures)
report = setup_report_ui.load_report(scene)
check("R1.3 fixed textures leave the setup report, which then says SUCCESS",
      report["status"] == setup_report.SUCCESS and not report["findings"], report["status"])
result = bpy.ops.kyoushvi.fix_textures_folder(directory=str(work / "elsewhere"))
check("R1.3 Search Folder links the rest from a folder the user picks",
      result == {"FINISHED"} and not texture_fix.broken_images(scene) and scene.ky_broken_textures == 0)
check("R1.3 nothing broken: the button says so", bpy.ops.kyoushvi.fix_textures() == {"FINISHED"})

# ---------------------------------------------------------------- R1.4 walk: Clear and secondary motion
from setup_wizard.kyoushvi import walk_generator as walk  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("WalkRig", bpy.data.armatures.new("WalkRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
          ("hips", (0, 0, 0.95), (0, 0.1, 0.9), "torso"), ("chest", (0, 0, 1.1), (0, 0, 1.3), "torso"),
          ("head", (0, 0, 1.42), (0, 0, 1.55), "chest")]
for side, sign in ((".L", 1.0), (".R", -1.0)):
    layout += [("foot_ik" + side, (0.08 * sign, 0.05, 0.1), (0.08 * sign, -0.08, 0.02), "root"),
               ("shoulder" + side, (0.02 * sign, 0, 1.32), (0.1 * sign, 0, 1.32), "chest"),
               ("upper_arm_fk" + side, (0.1 * sign, 0, 1.32), (0.2 * sign, 0, 1.1), "shoulder" + side),
               ("forearm_fk" + side, (0.2 * sign, 0, 1.1), (0.26 * sign, 0, 0.88), "upper_arm_fk" + side),
               ("hand_fk" + side, (0.26 * sign, 0, 0.88), (0.28 * sign, 0, 0.8), "forearm_fk" + side),
               ("upper_arm_parent" + side, (0.4 * sign, 0, 1.3), (0.4 * sign, 0, 1.4), "root")]
for name, head, tail, parent in layout:
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
bpy.ops.object.mode_set(mode="POSE")
for side in (".L", ".R"):
    rig.pose.bones["upper_arm_parent" + side]["IK_FK"] = 0.0
facts = walk.make_walk(rig, 1, dict(walk.STYLES["CASUAL"]), cycles=2)
keyed = {c.data_path.split('"')[1] for c in action_fcurves(rig) if '"' in c.data_path}
check("R1.4 the walk now also moves hips, chest, head, shoulders, elbows and wrists",
      {"hips", "chest", "head", "shoulder.L", "forearm_fk.L", "hand_fk.R"} <= keyed, sorted(keyed))
bones = rig.pose.bones
bends = []
for frame in range(1, facts["cycle"] + 1, 2):
    scene.frame_set(frame)
    up, fore = bones["upper_arm_fk.L"], bones["forearm_fk.L"]
    bends.append((up.tail - up.head).angle(fore.tail - fore.head))
check("R1.4 the elbow stays bent through the cycle and bends by different amounts",
      min(bends) > 0.08 and max(bends) - min(bends) > 0.05, [round(b, 2) for b in bends])
yaw = []
for frame in (1, 1 + facts["cycle"] // 2):
    scene.frame_set(frame)
    yaw.append((bones["hips"].matrix.to_quaternion().to_euler().z, bones["chest"].matrix.to_quaternion().to_euler().z))
check("R1.4 hips and chest turn against each other", yaw[0][0] * yaw[0][1] < 0 and yaw[1][0] * yaw[1][1] < 0, yaw)
key_count = sum(len(c.keyframe_points) for c in action_fcurves(rig))
walk.make_walk(rig, 1, dict(walk.STYLES["CASUAL"]), cycles=2)
check("R1.4 making the walk again replaces it", sum(len(c.keyframe_points) for c in action_fcurves(rig)) == key_count)
result = bpy.ops.kyoushvi.clear_walk()
left = sum(len(c.keyframe_points) for c in action_fcurves(rig))
scene.frame_set(5)
check("R1.4 Clear removes every walk keyframe and rests the body",
      result == {"FINISHED"} and left == 0 and bones["chest"].rotation_quaternion.angle < 1e-6
      and bones["foot_ik.L"].location.length < 1e-6, (result, left))
check("R1.4 Clear gives the arms back their IK/FK setting", bones["upper_arm_parent.L"]["IK_FK"] == 0.0)
try:
    again = bpy.ops.kyoushvi.clear_walk()
except RuntimeError:
    again = {"CANCELLED"}
check("R1.4 Clear with no walk says so", again == {"CANCELLED"})

# ---------------------------------------------------------------- R1.5 Look: outline, light, eye glow
from setup_wizard.kyoushvi import look  # noqa: E402


def look_character(game):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new("LookRig", bpy.data.armatures.new("LookRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = game
    mesh = bpy.data.meshes.new("LookBody")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    body = bpy.data.objects.new("LookBody", mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    return body


def part_material(name, group_name, inputs):
    """A material whose shader is one group node; inputs: (socket name, socket type, default)."""
    group = bpy.data.node_groups.get(group_name) or bpy.data.node_groups.new(group_name, "ShaderNodeTree")
    if not group.interface.items_tree:
        for socket_name, kind, _value in inputs:
            group.interface.new_socket(socket_name, in_out="INPUT", socket_type=kind)
        group.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = group
    for socket_name, _kind, value in inputs:
        if value is not None:
            node.inputs[socket_name].default_value = value
    output = tree.nodes.get("Material Output") or tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs[0], output.inputs["Surface"])
    return material, node


# WuWa: shared light group, an eye material with its own emission input, an outline switched by a driver
body = look_character("WUTHERING_WAVES")
skin, skin_node = part_material("WW - Main", "Gathering Main", [("Base Color", "NodeSocketColor", None)])
shared = bpy.data.node_groups.new("Global Material Properties Main", "ShaderNodeTree")
shared.interface.new_socket("Light Colour", in_out="OUTPUT", socket_type="NodeSocketColor")
shared.interface.new_socket("Ambient Colour", in_out="OUTPUT", socket_type="NodeSocketColor")
rgb = shared.nodes.new("ShaderNodeRGB")
out = shared.nodes.new("NodeGroupOutput")
shared.links.new(rgb.outputs[0], out.inputs["Light Colour"])
shared.links.new(rgb.outputs[0], out.inputs["Ambient Colour"])
skin.node_tree.nodes.new("ShaderNodeGroup").node_tree = shared
eye, eye_node = part_material("WW - Eye", "WW - Eye", [("Emission Strength", "NodeSocketFloat", 2.0)])
for material in (skin, eye):
    body.data.materials.append(material)
outline = body.modifiers.new("WW - Outlines LookBody", "NODES")
outline.node_group = bpy.data.node_groups.new("WW - Outlines", "GeometryNodeTree")
for flag in ("show_viewport", "show_render"):
    body.driver_add('modifiers["WW - Outlines LookBody"].%s' % flag).driver.expression = "1.0"

check("R1.5 WuWa: Look sees outline, light and eye controls", look.supported(scene) == {"outline", "light", "eyes"},
      look.supported(scene))
scene.ky_look_outline = False
drivers = {d.data_path.split(".")[-1]: d for d in body.animation_data.drivers}
check("R1.5 Outline off hides the outline and pauses the rig's outline drivers",
      not outline.show_viewport and not outline.show_render and all(d.mute for d in drivers.values()))
scene.ky_look_outline = True
check("R1.5 Outline on hands the outline back to the rig's drivers", not any(d.mute for d in drivers.values()))
scene.ky_look_preset = "WARM"
colour, brightness = look.PRESETS["WARM"]
light, ambient = shared.nodes.get("KY Look Light Colour"), shared.nodes.get("KY Look Ambient Colour")
check("R1.5 a preset multiplies WuWa's shared light colour by colour x brightness",
      light is not None and out.inputs["Light Colour"].links[0].from_node == light
      and abs(light.inputs[7].default_value[2] - colour[2] * brightness) < 1e-4,
      light and tuple(light.inputs[7].default_value))
check("R1.5 ambient light follows the brightness only",
      ambient is not None and abs(ambient.inputs[7].default_value[1] - brightness) < 1e-4)
check("R1.5 WuWa's light is changed in the shared group, not per material",
      not any(n.name.startswith("KY Look Tint") for n in skin.node_tree.nodes))
scene.ky_look_brightness = 1.2   # Q-24: the slider is Tint now and stops at 1.3 (it went to 3 before)
check("R1.5 the Tint slider scales the light", abs(ambient.inputs[7].default_value[0] - 1.2) < 1e-4)
scene.ky_look_eye_glow = 0.0
check("R1.5 Eye Glow 0 turns the eye shader's own glow off", eye_node.inputs["Emission Strength"].default_value == 0.0)
scene.ky_look_eye_glow = 3.0
glow = eye.node_tree.nodes.get("KY Look Glow Emission")
check("R1.5 Eye Glow above 1 adds an emission on the eye material only",
      glow is not None and abs(glow.inputs["Strength"].default_value - 3.0) < 1e-4
      and abs(eye_node.inputs["Emission Strength"].default_value - 6.0) < 1e-4
      and skin.node_tree.nodes.get("KY Look Glow Emission") is None)
bpy.ops.kyoushvi.reset_look()
check("R1.5 Reset Look puts every value back as set up",
      abs(eye_node.inputs["Emission Strength"].default_value - 2.0) < 1e-6
      and glow.inputs["Strength"].default_value == 0.0
      and tuple(round(v, 4) for v in light.inputs[7].default_value) == (1.0, 1.0, 1.0, 1.0)
      and tuple(round(v, 4) for v in ambient.inputs[7].default_value) == (1.0, 1.0, 1.0, 1.0))

# Endfield: the colour texture reaches the shader through a Hue/Saturation node; no shared light group
body = look_character("ARKNIGHTS_ENDFIELD")
cloth, cloth_node = part_material("M_cloth", "Endfield_PBRToonBase", [("_D(sRGB)R.G.B", "NodeSocketColor", None)])
iris, iris_node = part_material("M_iris", "Endfield_PBRToon_irisBase", [("D_RGB", "NodeSocketColor", None)])
for material, node, socket_name in ((cloth, cloth_node, "_D(sRGB)R.G.B"), (iris, iris_node, "D_RGB")):
    tree = material.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    hue = tree.nodes.new("ShaderNodeHueSaturation")
    tree.links.new(texture.outputs[0], hue.inputs["Color"])
    tree.links.new(hue.outputs[0], node.inputs[socket_name])
    body.data.materials.append(material)
check("R1.5 Endfield: light and eye glow are offered (no outline modifier here)",
      look.supported(scene) == {"light", "eyes"}, look.supported(scene))
look.set_light(scene, (1.0, 1.0, 1.0), 1.0)
check("R1.5 neutral light adds no nodes", not any(n.name.startswith("KY Look") for n in cloth.node_tree.nodes))
scene.ky_look_preset = "NIGHT"
colour, brightness = look.PRESETS["NIGHT"]
tint = cloth_node.inputs["_D(sRGB)R.G.B"].links[0].from_node
check("R1.5 Endfield: the colour going into the shader is multiplied by the light colour",
      tint.name.startswith("KY Look Tint") and tint.inputs[6].links[0].from_node.type == "HUE_SAT"
      and abs(tint.inputs[7].default_value[0] - colour[0] * brightness) < 1e-4, tint.name)
scene.ky_look_brightness = 0.8
check("R1.5 changing the light again reuses the same node",
      sum(n.name.startswith("KY Look Tint") for n in cloth.node_tree.nodes) == 1)
scene.ky_look_eye_glow = 2.0
glow = iris.node_tree.nodes.get("KY Look Glow Emission")
check("R1.5 the eye glow takes its colour from the iris colour",
      glow is not None and glow.inputs["Color"].links[0].from_node.type == "HUE_SAT"
      and cloth.node_tree.nodes.get("KY Look Glow Emission") is None)
bpy.ops.kyoushvi.reset_look()
check("R1.5 Reset Look turns the tint back to white",
      tuple(round(v, 4) for v in tint.inputs[7].default_value) == (1.0, 1.0, 1.0, 1.0)
      and glow.inputs["Strength"].default_value == 0.0)

# ---------------------------------------------------------------- R1.6 Face sliders
from setup_wizard.kyoushvi import face_sliders  # noqa: E402

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("FaceRig", bpy.data.armatures.new("FaceRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
bone = rig.data.edit_bones.new("B_Happy")
bone.head, bone.tail = (0, 0, 1.5), (0, 0, 1.6)
bpy.ops.object.mode_set(mode="OBJECT")
rig.data.collections.new("Face").assign(rig.data.bones["B_Happy"])


def face_mesh(name, keys):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    obj.shape_key_add(name="Basis")
    for index, key_name in enumerate(keys):
        block = obj.shape_key_add(name=key_name, from_mix=False)
        block.data[0].co.x += 1.0 + index   # each key moves the first vertex by a different amount
        block.value = 0.0
    return obj


face = face_mesh("Face", ["Blink", "A", "B_Happy", "Breathe_Spine1_UP_01", "TDS_lianhong"])
brow = face_mesh("Brow", ["Blink"])
happy = face.data.shape_keys.key_blocks["B_Happy"].driver_add("value")   # a face-rig driver, like WuWa's
happy.driver.type = "SCRIPTED"
variable = happy.driver.variables.new()
variable.name = "v"
variable.type = "TRANSFORMS"
variable.targets[0].id = rig
variable.targets[0].bone_target = "B_Happy"
variable.targets[0].transform_type = "LOC_Y"
variable.targets[0].transform_space = "LOCAL_SPACE"
happy.driver.expression = "max(0,min(1,v/0.025))"


def moved(obj):
    rig.update_tag()   # a property set from Python is not seen by the evaluated scene until tagged (UI sliders tag)
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return round(evaluated.data.vertices[0].co.x, 4)


check("R1.6 categories: brows, eyes, mouth, other",
      [face_sliders.category(n) for n in ("B_Happy", "Blink", "eye_happy_m_R", "A", "mouth_sad_s", "Mouth_A01",
                                          "真面目", "ｳｨﾝｸ２右", "ん", "TDS_lianhong", "C_ZR_Face")]
      == ["BROWS", "EYES", "EYES", "MOUTH", "MOUTH", "MOUTH", "BROWS", "EYES", "MOUTH", "OTHER", "OTHER"])
check("R1.6 long key names still fit a property name",
      len(face_sliders.prop_name("表情" * 30).encode("utf-8")) <= 63)
bpy.context.view_layer.objects.active = brow
check("R1.6 the character is found from its mesh", face_sliders.current_rig(bpy.context) == rig)
result = bpy.ops.kyoushvi.face_set_up()
check("R1.6 one slider per expression; Basis and breathing correctives get none",
      result == {"FINISHED"} and face_sliders.names(rig) == ["Blink", "A", "B_Happy", "TDS_lianhong"]
      and len(rig.ky_face_items) == 4, face_sliders.names(rig))
rig["kyf_Blink"] = 1.0
check("R1.6 one slider moves the same expression on every mesh that has it",
      moved(face) == 1.0 and moved(brow) == 1.0, (moved(face), moved(brow)))
rig["kyf_Blink"] = 0.0
rig.pose.bones["B_Happy"].location.y = 0.025
check("R1.6 the old face control still drives its expression", moved(face) == 3.0, moved(face))
rig["kyf_B_Happy"] = 0.5
rig.pose.bones["B_Happy"].location.y = 0.0
check("R1.6 the slider works on a key the face rig drives", moved(face) == round(0.5 * 3.0, 4), moved(face))
bpy.ops.kyoushvi.face_set_up()
check("R1.6 making the sliders again adds nothing twice",
      len(happy.driver.variables) == 2 and happy.driver.expression.count("kyf") == 1, happy.driver.expression)
scene.frame_set(1)
rig["kyf_A"] = 1.0
bpy.ops.kyoushvi.face_key()
scene.frame_set(10)
rig["kyf_A"] = 0.0
bpy.ops.kyoushvi.face_key()
scene.frame_set(1)
check("R1.6 Key Face keyframes the sliders, so the expression animates", moved(face) == round(2.0 + 1.5, 4)
      and any(c.data_path == '["kyf_A"]' for c in action_fcurves(rig)), moved(face))
bpy.ops.kyoushvi.face_zero()
check("R1.6 Neutral sets every slider to 0", all(face_sliders.owner(rig)[p] == 0.0 for p in ("kyf_A", "kyf_Blink", "kyf_B_Happy")))
bpy.ops.kyoushvi.face_remove()
check("R1.6 Remove gives the face rig driver its own expression back and deletes the rest",
      happy.driver.expression == "max(0,min(1,v/0.025))" and len(happy.driver.variables) == 1
      and len(face.data.shape_keys.animation_data.drivers) == 1 and "kyf_A" not in rig
      and not any(c.data_path.startswith('["kyf') for c in action_fcurves(rig)) and not face_sliders.is_set_up(rig))

# ---------------------------------------------------------------- R1.7 Hair / clothes toggles and body collision
import math  # noqa: E402

from setup_wizard.kyoushvi import spring_solver, sway_spring  # noqa: E402

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("MotionRig", bpy.data.armatures.new("MotionRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
for name, head, tail, parent in (("root", (0, 0, 0), (0, 0.2, 0), None),
                                 ("DEF-spine", (0, 0, 0.6), (0, 0, 1.2), "root"),
                                 ("anchor", (0.16, 0, 1.25), (0.16, 0, 1.3), "root"),
                                 ("hair1", (0.16, 0, 1.2), (0.16, 0, 0.95), "anchor"),
                                 ("hair2", (0.16, 0, 0.95), (0.16, 0, 0.7), "hair1")):
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
bpy.ops.object.mode_set(mode="OBJECT")
hair_collection = rig.data.collections.new("Hair")
for name in ("hair1", "hair2"):
    hair_collection.assign(rig.data.bones[name])
body_mesh = bpy.data.meshes.new("Body")
ring = [(0.1 * math.cos(a * math.pi / 8), 0.1 * math.sin(a * math.pi / 8), z / 10.0)
        for z in range(5, 13) for a in range(16)]
body_mesh.from_pydata(ring, [], [])
body_obj = bpy.data.objects.new("Body", body_mesh)
scene.collection.objects.link(body_obj)
body_obj.modifiers.new("Armature", "ARMATURE").object = rig
bones = rig.pose.bones
# the body slides sideways into the hanging hair; the hair's anchor stays put
scene.frame_start, scene.frame_end = 1, 40
for frame, x in ((1, 0.0), (10, 0.0), (25, 0.12), (40, 0.12)):
    bones["DEF-spine"].location = (0.0, 0.0, 0.0)
    bones["DEF-spine"].location.x = x   # the bone's local X is world X here (bone points up)
    bones["DEF-spine"].keyframe_insert("location", frame=frame)
colliders = dict(sway_spring.body_colliders(scene, rig))
check("R1.7 the body's capsule radius is measured from its mesh",
      abs(colliders.get("DEF-spine", 0.0) - 0.1) < 0.01, colliders)


def tip_gap():
    """Smallest distance between the hair's lowest tip and the spine, over the range."""
    gaps = []
    for frame in range(1, 41):
        scene.frame_set(frame)
        spine = bones["DEF-spine"]
        gaps.append(sway_spring._segment_distance(bones["hair2"].tail, spine.head, spine.tail)[0])
    return min(gaps), gaps


def rest_rotations():
    scene.frame_set(5)
    return [tuple(round(v, 5) for v in bones[n].rotation_quaternion) for n in ("hair1", "hair2")]


stiffness, damping, gravity = sway_spring.PRESETS["STIFF"]
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, gravity, collide=False)
loose, _ = tip_gap()
still_without = rest_rotations()
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, gravity, collide=True)
held, gaps = tip_gap()
check("R1.7 without collision the body passes through the hair", loose < 0.07, round(loose, 3))
check("R1.7 with collision the hair stays outside the body", held > 0.095, round(held, 3))
check("R1.7 collision changes nothing while the body is still", rest_rotations() == still_without,
      (rest_rotations(), still_without))
damped = bones["hair1"].constraints.new("DAMPED_TRACK")
spine_track = bones["DEF-spine"].constraints.new("DAMPED_TRACK")
scene.ky_motion_hair_on = False
curves = [c for c in action_fcurves(rig) if c.data_path.startswith('pose.bones["hair')]
check("R1.7 Hair off mutes the hair's spring keys and the setup's follow-through, and rests the hair",
      curves and all(c.mute for c in curves) and not damped.enabled and spine_track.enabled
      and bones["hair2"].rotation_quaternion.angle < 1e-6)
scene.ky_motion_hair_on = True
check("R1.7 Hair on brings them back", all(not c.mute for c in curves) and damped.enabled)
scene.ky_motion_hair_on = False
scene.ky_motion_target = "HAIR"
bpy.context.view_layer.objects.active = rig
bpy.ops.kyoushvi.bake_spring()
check("R1.7 baking hair motion switches Hair on again", scene.ky_motion_hair_on
      and all(not c.mute for c in action_fcurves(rig) if c.data_path.startswith('pose.bones["hair')))

# ---------------------------------------------------------------- B-18 bangs and the face, mesh behind the pivot
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("HeadRig", bpy.data.armatures.new("HeadRig"))
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
CENTRE = Vector((0.0, 0.0, 1.58))


def on_head(degrees, distance=0.112):
    """A point in front of the head sphere, `degrees` above its centre's height (front is -Y)."""
    a = math.radians(degrees)
    return CENTRE + Vector((0.0, -math.cos(a), math.sin(a))) * distance


bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
for name, head, tail, parent in (("root", (0, 0, 0), (0, 0.2, 0), None),
                                 ("DEF-spine.006", (0, 0, 1.5), (0, 0, 1.54), "root"),   # short, like Rigify's
                                 ("bang1", on_head(40), on_head(10), "DEF-spine.006"),
                                 ("bang2", on_head(10), on_head(-20), "bang1")):
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
bpy.ops.object.mode_set(mode="OBJECT")
rig.data.collections.new("Hair")
for name in ("bang1", "bang2"):
    rig.data.collections["Hair"].assign(rig.data.bones[name])
sphere = bmesh.new()
bmesh.ops.create_uvsphere(sphere, u_segments=32, v_segments=16, radius=0.1)
face_data = bpy.data.meshes.new("Face")
sphere.to_mesh(face_data)
sphere.free()
face_obj = bpy.data.objects.new("Face", face_data)
face_obj.location = CENTRE
scene.collection.objects.link(face_obj)
face_obj.vertex_groups.new(name="DEF-spine.006").add(range(len(face_data.vertices)), 1.0, "REPLACE")
face_obj.shape_key_add(name="Basis")
face_obj.modifiers.new("Armature", "ARMATURE").object = rig
bones = rig.pose.bones
head_bone = bones["DEF-spine.006"]
head_bone.rotation_mode = "XYZ"
scene.frame_start, scene.frame_end = 1, 40
for frame, nod in ((1, 0), (10, 0), (14, 28), (18, -12), (22, 28), (26, 0), (40, 0)):
    head_bone.rotation_euler = (math.radians(nod), 0.0, 0.0)   # forward: the face moves into the bangs
    head_bone.keyframe_insert("rotation_euler", frame=frame)
# a thick lock: its mesh lies 0.8 cm nearer the face than its bone
LOCK = [on_head(a, 0.104) for a in (6, 0, -6, -12, -18)]
lock_data = bpy.data.meshes.new("Lock")
lock_data.from_pydata([tuple(v) for v in LOCK], [], [])
lock_obj = bpy.data.objects.new("Lock", lock_data)
scene.collection.objects.link(lock_obj)
lock_obj.vertex_groups.new(name="bang2").add(range(len(LOCK)), 1.0, "REPLACE")
lock_obj.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()   # the face object's matrix_world
shell = sway_spring.head_shell(scene, rig, {"bang1", "bang2"})
check("B-18 the face mesh (with shape keys) becomes the head's collider, not the short head bone",
      shell is not None and shell.bone_name == "DEF-spine.006"
      and abs(shell.clearance(rig.data.bones["DEF-spine.006"].matrix_local.inverted() @ on_head(10)) - 0.012) < 0.002,
      shell and round(shell.clearance(rig.data.bones["DEF-spine.006"].matrix_local.inverted() @ on_head(10)), 4))


def into_face():
    """Deepest a bang's tip or middle goes inside the head sphere, over the range (metres)."""
    deepest = 0.0
    for frame in range(1, 41):
        scene.frame_set(frame)
        centre = head_bone.matrix @ rig.data.bones["DEF-spine.006"].matrix_local.inverted() @ CENTRE
        for name in ("bang1", "bang2"):
            bone = bones[name]
            for point in (bone.tail, (bone.head + bone.tail) / 2.0):
                deepest = max(deepest, 0.1 - (point - centre).length)
    return deepest


def lock_into_face():
    """Deepest a point of the thick lock goes inside the head sphere, over the range (metres)."""
    deepest = 0.0
    rest = rig.data.bones["bang2"].matrix_local.inverted()
    for frame in range(1, 41):
        scene.frame_set(frame)
        centre = head_bone.matrix @ rig.data.bones["DEF-spine.006"].matrix_local.inverted() @ CENTRE
        for point in LOCK:
            deepest = max(deepest, 0.1 - (bones["bang2"].matrix @ rest @ point - centre).length)
    return deepest


def bang_rotations(frame):
    scene.frame_set(frame)
    return [tuple(round(v, 5) for v in bones[n].rotation_quaternion) for n in ("bang1", "bang2")]


# Q-10 (chain classes, SECONDARY-V3) makes bangs follow the head closely, so this test's nod no longer throws them into
# the face. The collider is what is tested here: the lock is baked as loose hair (a plain strand, Soft).
rig.pose.bones["bang1"][sway_spring.CLASS_PROP] = "STRAND"
# W-04: a loose feel of its own (Floaty as it was before W-04 damped it for walking): the collider is under test here,
# and a lock damped to 0.55 no longer swings 3 mm into the face without one
stiffness, damping, gravity = 1.1, 0.40, 2.5
# W-10: the soft limit takes up a swing instead of flinging it back (spring_solver.SOFT_RETURN_ZETA), so this nod's loose
# lock no longer swings into the face without a collider (1 mm, the thick lock's mesh 7.6 mm; 8.9 and 15.3 mm when it
# is flung back). The collider is what is tested here, so the two bakes below fling it back as before W-10.
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, gravity, collide=False)
soft_loose = into_face()
soft_return = spring_solver.SOFT_RETURN_ZETA
spring_solver.SOFT_RETURN_ZETA = 0.0
try:
    sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, gravity, collide=False)
    loose, lock_loose = into_face(), lock_into_face()
    sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, gravity, collide=True)
    held, lock_held = into_face(), lock_into_face()
finally:
    spring_solver.SOFT_RETURN_ZETA = soft_return
check("W-10 the soft return keeps the loose lock out of the face better than a fling back from its limit",
      soft_loose < loose, (round(soft_loose, 4), round(loose, 4)))
# Q-10: the hair's inertia now acts against the head's pivot, so this nod throws the loose lock 3 mm or more into the
# face, not 1 cm (the old per-frame solver lagged far more); 3 mm is still deep enough for the collider to have work
check("B-18 without collision the bangs swing into the face", loose > 0.003, round(loose, 4))
check("B-18 with collision the bangs stay outside the face", held <= 0.001, round(held, 4))
check("B-18 the mesh of a thick lock (nearer the face than its bone) stays outside too",
      lock_loose > 0.01 and lock_held <= 0.001, (round(lock_loose, 4), round(lock_held, 4)))
# without gravity (which may press the bangs onto the face), a still head pushes nothing. Read on a key every frame
# (D-5 option on): thinned keys (Q-06) are placed by the whole bake, so frame 5 of the thinned curve moves within
# 0.3 degrees with what the collider does after the nod starts at frame 10 (L-spring2: 2.5e-05 apart, no push before)
every_frame = scene.ky_keys_every_frame
scene.ky_keys_every_frame = True
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, 0.0, collide=False)
still_loose = [bang_rotations(frame) for frame in (5, 9)]
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, 0.0, collide=True)
still_held = [bang_rotations(frame) for frame in (5, 9)]
scene.ky_keys_every_frame = every_frame
check("B-18 the face collider changes nothing while the head is still", still_held == still_loose,
      (still_held, still_loose))

# a strand whose mesh reaches back over the scalp behind its pivot swings less
hair_data = bpy.data.meshes.new("HairMesh")
behind = rig.data.bones["bang1"].head_local - (rig.data.bones["bang1"].tail_local
                                                - rig.data.bones["bang1"].head_local).normalized() * 0.06
hair_data.from_pydata([tuple(on_head(25, 0.113)), tuple(on_head(-5, 0.113)), tuple(behind)], [], [])
hair_obj = bpy.data.objects.new("HairMesh", hair_data)
scene.collection.objects.link(hair_obj)
hair_obj.vertex_groups.new(name="bang1").add([0, 2], 1.0, "REPLACE")
hair_obj.vertex_groups.new(name="bang2").add([1], 1.0, "REPLACE")
hair_obj.modifiers.new("Armature", "ARMATURE").object = rig
limits = sway_spring.swing_limits(scene, rig, sway_spring.chains(rig, "HAIR"))
check("B-18 mesh 6 cm behind a bone's pivot limits its swing to move it 1.2 cm (11.5 degrees)",
      abs(math.degrees(limits["bang1"]) - math.degrees(0.012 / 0.06)) < 0.2
      and limits["bang2"] == sway_spring.MAX_SPRING_ANGLE, {k: round(math.degrees(v), 1) for k, v in limits.items()})
check("B-18 the hair mesh itself is not taken for the face",
      sway_spring.head_shell(scene, rig, {"bang1", "bang2"}).reach < 0.12)
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, stiffness, damping, gravity, collide=False)
swing = 0.0
for frame in range(1, 41):
    scene.frame_set(frame)
    swing = max(swing, bones["bang1"].rotation_quaternion.angle)
check("B-18 that bone never swings further than its limit", math.degrees(swing) <= math.degrees(limits["bang1"]) + 0.1,
      round(math.degrees(swing), 2))

# ---------------------------------------------------------------- R1.8 Lipsync from Audio
import wave  # noqa: E402

import numpy as np  # noqa: E402

from setup_wizard.kyoushvi import lipsync  # noqa: E402

RATE = 44100
SEGMENTS = [("", 0.3)] + [item for vowel in lipsync.VOWELS for item in ((vowel, 0.6), ("", 0.25))]


def sung(vowel, seconds, f0=160.0):
    """A vowel-like sound: harmonics of f0 shaped by the vowel's formants (plus F3)."""
    t = np.arange(int(seconds * RATE)) / RATE
    f1, f2 = lipsync._FORMANTS[vowel]
    out = np.zeros_like(t)
    for k in range(1, int(5000 / f0)):
        f = k * f0
        envelope = sum(a / (1.0 + ((f - fc) / (bw / 2.0)) ** 2)
                       for fc, bw, a in ((f1, 90.0, 1.0), (f2, 110.0, 0.7), (2900.0, 160.0, 0.3)))
        out += envelope / math.sqrt(k) * np.sin(2 * np.pi * f * t + k)
    return out * np.hanning(len(t)) ** 0.1


audio = np.concatenate([sung(v, s) if v else np.zeros(int(s * RATE)) for v, s in SEGMENTS])
audio = 0.5 * audio / np.abs(audio).max()
song = work / "vocal.wav"
with wave.open(str(song), "wb") as handle:
    handle.setnchannels(2)
    handle.setsampwidth(2)
    handle.setframerate(RATE)
    stereo = np.repeat((audio * 32767).astype("<i2")[:, None], 2, axis=1)
    handle.writeframes(stereo.tobytes())


def mouth_rig(name, keys):
    global rig   # face_mesh() parents the mesh to the global rig
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    face_mesh(name + "Face", keys)
    bpy.context.view_layer.objects.active = rig
    return rig


rig = mouth_rig("SingRig", ["A", "I", "U", "E", "O", "Blink"])
scene.render.fps, scene.render.fps_base = 24, 1.0
scene.frame_start, scene.frame_end = 1, 20
scene.frame_set(10)
scene.sequence_editor_clear()
result = bpy.ops.kyoushvi.lipsync(filepath=str(song))
check("R1.8 each vowel finds its mouth key (sliders made on the way)",
      {v: n for v, n in lipsync.mouth_keys(rig).items()} == {"A": "A", "I": "I", "U": "U", "E": "E", "O": "O",
                                                             "OPEN": "A"}, lipsync.mouth_keys(rig))
strips = [s for s in scene.sequence_editor.strips_all if s.type == "SOUND"]
total = sum(seconds for _v, seconds in SEGMENTS)
check("R1.8 the audio goes on the timeline at the current frame and the scene gets long enough",
      result == {"FINISHED"} and len(strips) == 1 and strips[0].frame_start == 10
      and scene.frame_end >= 10 + int(total * 24) - 1, (result, len(strips), scene.frame_end))


def values_at(frame):
    scene.frame_set(frame)
    return {v: rig["kyf_" + v] for v in lipsync.VOWELS}


check("R1.8 silence keeps the mouth closed", max(values_at(13).values()) < 0.05, values_at(13))
middles, time_at = {}, 0.0
for vowel, seconds in SEGMENTS:
    if vowel:
        middles[vowel] = 10 + int((time_at + seconds / 2) * 24)
    time_at += seconds
heard = {vowel: max(values_at(frame), key=values_at(frame).get) for vowel, frame in middles.items()}
check("R1.8 the sung vowel is the strongest mouth shape (A I U E O)", heard == {v: v for v in lipsync.VOWELS}, heard)
check("R1.8 the mouth opens while singing", min(sum(values_at(f).values()) for f in middles.values()) > 0.5,
      [round(sum(values_at(f).values()), 2) for f in middles.values()])
curves = [c for c in action_fcurves(rig) if c.data_path.startswith('["kyf_') and c.data_path[6] in "AIUEO"]
keys_made = sum(len(c.keyframe_points) for c in curves)
check("R1.8 the result is thinned keyframes on the face sliders", 0 < keys_made < 5 * total * 24 * 0.6,
      keys_made)
scene.frame_set(10)   # it starts at the current frame
bpy.ops.kyoushvi.lipsync(filepath=str(song))
check("R1.8 doing it again replaces the keys and does not add the audio twice",
      sum(len(c.keyframe_points) for c in curves) == keys_made
      and len([s for s in scene.sequence_editor.strips_all if s.type == "SOUND"]) == 1)
bpy.ops.kyoushvi.clear_lipsync()
# looked up again: since S1-70 Clear also removes the curves the lipsync made, so `curves` points at freed data
check("R1.8 Clear removes the lipsync keys", sum(len(c.keyframe_points) for c in action_fcurves(rig)
                                                 if c.data_path.startswith('["kyf_') and c.data_path[6] in "AIUEO") == 0)
rig = mouth_rig("PmxRig", ["Mouth_A01", "Eye_Ha"])
scene.frame_set(1)
lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
scene.frame_set(1 + middles["I"] - 10)
check("R1.8 a model with only an open-mouth key still moves it, less for closed vowels",
      lipsync.mouth_keys(rig)["OPEN"] == "Mouth_A01" and 0.2 < rig["kyf_Mouth_A01"] < 0.8, rig["kyf_Mouth_A01"])

# ---------------------------------------------------------------- R1.9 Shader choice (Jonn / XIYAG)
from setup_wizard.kyoushvi import shader_choice  # noqa: E402

assets = work / "3D Asset" / "WUWA"
(assets / "CHARACTER" / "Hero" / "Textures").mkdir(parents=True)
(assets / "SHADER").mkdir(parents=True)
for name in ("T_HeroUp_D.png", "T_HeroUp_LD.png", "T_Hero_Skin.png", "T_HeroFace_D.png"):
    png(assets / "CHARACTER" / "Hero" / "Textures" / name)

# A stand-in for Jonn's file: his material, texture-node and object names, nothing else.
JONN_SLOTS = {"Main": ("Skin", "Normal Map", "FTM", "LD", "Base Color", "Mask ID", "Mask RGID"),
              "Hair": ("Skin", "Normal Map", "Hair HM", "FTM", "Bangs LD", "Hair Diffuse"),
              "Bangs": ("Skin", "Normal Map", "Bangs HM", "FTM", "Bangs LD", "Bangs Diffuse"),
              "Face": ("Skin", "Face Diffuse", "Face HET", "Mask ID"), "Eye": ("Eye HET", "Eye Diffuse", "Skin"),
              "ResonatorStar": ()}
made_ids = []
for leftover in [m for m in bpy.data.materials if m.name.startswith("WW - ")]:   # from the Look checks above
    bpy.data.materials.remove(leftover)
for kind, slots in JONN_SLOTS.items():
    material = bpy.data.materials.new("WW - %s" % kind)
    for slot in slots:
        material.node_tree.nodes.new("ShaderNodeTexImage").name = slot
    made_ids.append(material)
vectors = bpy.data.node_groups.new("[GW] Vectors", "GeometryNodeTree")
vectors.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
vectors.interface.new_socket("Main Light", in_out="INPUT", socket_type="NodeSocketObject")
vectors.interface.new_socket("Head Controller", in_out="INPUT", socket_type="NodeSocketObject")
vectors.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
vectors.interface.new_socket("lightDirection", in_out="OUTPUT", socket_type="NodeSocketVector")
outlines = bpy.data.node_groups.new("[GW] Outlines", "GeometryNodeTree")
outlines.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
outlines.interface.new_socket("Face Material", in_out="INPUT", socket_type="NodeSocketMaterial")
outlines.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
for group in (vectors, outlines):
    group_in, group_out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    group.links.new(group_in.outputs[0], group_out.inputs[0])
for name in ("Head Controller", "Main Light"):
    made_ids.append(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
jonn_file = assets / "SHADER" / "JONN_WW_SHADER_1.4.blend"
bpy.data.libraries.write(str(jonn_file), set(made_ids + [vectors, outlines]), fake_user=True)
for block in made_ids:
    (bpy.data.materials if isinstance(block, bpy.types.Material) else bpy.data.objects).remove(block)
bpy.data.node_groups.remove(vectors)
bpy.data.node_groups.remove(outlines)

# A WuWa character as the setup leaves it (Gustling Waters).
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"], rig["gacha_character"] = "WUTHERING_WAVES", "Hero"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
bone = rig.data.edit_bones.new("DEF-head")
bone.head, bone.tail = (0, 0, 1.45), (0, 0, 1.65)
bpy.ops.object.mode_set(mode="OBJECT")
hero = face_mesh("HeroBody", [])
textures = assets / "CHARACTER" / "Hero" / "Textures"


def gustling(name, group_name, slots):
    material = bpy.data.materials.new(name)
    material.node_tree.nodes.new("ShaderNodeGroup").node_tree = (bpy.data.node_groups.get(group_name)
                                                                 or bpy.data.node_groups.new(group_name,
                                                                                             "ShaderNodeTree"))
    for slot, file_name in slots:
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.name = slot
        node.image = bpy.data.images.load(str(textures / file_name), check_existing=True) if file_name else None
    hero.data.materials.append(material)
    return material


up = gustling("WW - Up Hero", "WW - Main", [("Base Color", "T_HeroUp_D.png"), ("Normal Map", None),
                                           ("RGID", None)])
face = gustling("WW - Face Hero", "Face Shader", [("Face Diffuse", "T_HeroFace_D.png")])
light_vectors = hero.modifiers.new("Light Vectors HeroBody", "NODES")
old_outline = hero.modifiers.new("WW - Outlines HeroBody", "NODES")
outline_driver = hero.driver_add('modifiers["WW - Outlines HeroBody"].show_viewport')
outline_driver.driver.expression = "1.0"
scene.ky_character_path = str(assets / "CHARACTER" / "Hero")
check("R1.9 Jonn's file is found in the folders above the character",
      Path(shader_choice.find_jonn(scene)) == jonn_file, shader_choice.find_jonn(scene))
check("R1.9 a WuWa setup does not switch to Jonn by itself yet (waiting for Kyoushvi's check)",
      shader_choice.after_setup(bpy.context, rig).startswith("Shader: Gustling") and up in list(hero.data.materials))
scene.ky_shader_wuwa = "JONN"
bpy.context.view_layer.objects.active = rig
result = bpy.ops.kyoushvi.switch_shader()
new_up = hero.data.materials[0]
images = {n.name: n.image and n.image.name for n in new_up.node_tree.nodes if n.type == "TEX_IMAGE"}
check("R1.9 Jonn: each Gustling material becomes a copy of Jonn's, with the same textures",
      result == {"FINISHED"} and new_up.name == "GW Up Hero" and images["Base Color"] == "T_HeroUp_D.png"
      and hero.data.materials[1].name == "GW Face Hero", images)
check("R1.9 Jonn: the LD and Skin textures are found next to the diffuse texture",
      images["LD"] == "T_HeroUp_LD.png" and images["Skin"] == "T_Hero_Skin.png", images)
gw_vectors = hero.modifiers.get("GW Vectors")
output = gw_vectors and next(getattr(gw_vectors.properties.outputs, i.identifier) for i in
                             gw_vectors.node_group.interface.items_tree
                             if getattr(i, "in_out", "") == "OUTPUT" and i.name == "lightDirection")
check("R1.9 Jonn: Vectors and Outlines modifiers are added, Vectors writes the attributes the shader reads",
      gw_vectors is not None and hero.modifiers.get("GW Outlines") is not None
      and output.attribute_name == "lightDirection")
controller = bpy.data.objects.get("GW Head Controller")
check("R1.9 Jonn: the Head Controller follows the head bone",
      controller is not None and controller.constraints[0].target == rig
      and controller.constraints[0].subtarget == "DEF-head")
check("R1.9 Jonn: Gustling's modifiers are switched off (and its outline driver paused), not deleted",
      not light_vectors.show_viewport and not old_outline.show_render and outline_driver.mute)
scene.ky_shader_wuwa = "BUILT_IN"
bpy.ops.kyoushvi.switch_shader()
check("R1.9 switching back restores the setup's materials and modifiers",
      list(hero.data.materials) == [up, face] and hero.modifiers.get("GW Vectors") is None
      and light_vectors.show_viewport and not outline_driver.mute and "ky_shader" not in rig)

# XIYAG: preset folder, PMX names, and what happens without the bridge add-on
preset = work / "3D Asset" / "ENDFIELD" / "CHARACTER" / "Endfield Preset" / "Lae Vatain"
preset.mkdir(parents=True)
(preset / "pack1.0.blend").write_bytes(b"")
(preset / "pack1.0.blend.mapping.json").write_text(json.dumps(
    {"by_material": {"发.005": "009:000", "肌.005": "011:000", "面.005": "001:000", "Cloth1.004": "012:000"}}),
    encoding="utf-8")
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("LaevatainRig", bpy.data.armatures.new("LaevatainRig"))
scene.collection.objects.link(rig)
rig["gacha_game"], rig["gacha_character"] = "ARKNIGHTS_ENDFIELD", "Laevatain"
parts = []
for part in ("Hair", "Skin", "Part面", "PartCloth1"):
    obj = face_mesh(part, [])
    obj.data.materials.append(bpy.data.materials.new("Avatar_PMX_%s" % part))
    parts.append(obj)
scene.ky_character_path = str(preset.parents[1] / "Laevatain")
found = shader_choice.find_xiyag(scene, rig)
check("R1.9 XIYAG: the character's preset folder is found by name", found and Path(found[0]).name == "pack1.0.blend",
      found)
names = shader_choice._pmx_names(parts, found[1])
check("R1.9 XIYAG: the setup's part names are turned back into the PMX material names the preset maps",
      [names[p.data.materials[0]] for p in parts] == ["发", "肌", "面", "Cloth1"], list(names.values()))
scene.ky_shader_endfield = "XIYAG"
target, _files, reason = shader_choice.wanted(scene, rig)
check("R1.9 XIYAG without the Character Material Bridge add-on keeps AKE and says why",
      target == "BUILT_IN" and "not enabled" in reason, reason)

failed = [name for name, ok in RESULTS if not ok]
print("R1 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
