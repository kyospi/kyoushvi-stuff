# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-27: XIYAG's file outline on a game (FBX) Endfield character (file by 新杨XIYAG).

XIYAG's file outlines four of Fluorite's meshes with its own group ('平滑描边': AKE's 'Outlines' plus a UV input),
0.001 wide, no vertex colour, and a material per mesh (the mesh's texture, darker in Goo's cast shadow, which Goo
never gives an outline). Measured on Fluorite (8 Dec 2026, face camera, the file's backdrop behind both): character
3.91 to 3.15, outline 20.95 to 14.0, hair 4.21 to 2.61, eyes 6.79 to 4.01. Spec: docs/kyoushvi/specs/X-27.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_27_xiyag_outline_blender.py
"""
import importlib.util
import json
import os
import shutil
from copy import deepcopy
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_25_xiyag_file", HERE / "x_25_xiyag_file_blender.py")
x25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x25)     # its main() runs only when run itself; it sets up x11's work folder and Downloads
x11 = x25.x11
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_shader, shader_choice, xiyag_file  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property  # noqa: E402

try:
    from setup_wizard.kyoushvi import xiyag_outline
except ImportError as error:
    check("X-27 xiyag_outline module exists", False, error)
    finish()

FILE_GROUP = "平滑描边"
WIDTH, AKE_WIDTH = "描边宽度", 0.0005
MATERIAL, VERTEX, ST, USE_ST = "描边材质", "使用顶点色控制", "_ST", "使用ST"
FILTER, FILTER_MATERIAL, UV = "Use material filtering", "The material of the object using outline", "UV"
CLOSE = 1e-6
INDIRECT = "MB1"


def outline_group(name, uv):
    """The shape of AKE's 'Outlines' (uv False) and of XIYAG's '平滑描边' (uv True): inputs by name, mesh through."""
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    face = group.interface
    face.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for socket, kind in ((WIDTH, "NodeSocketFloat"), (MATERIAL, "NodeSocketMaterial"), (VERTEX, "NodeSocketBool"),
                         (ST, "NodeSocketImage"), (USE_ST, "NodeSocketBool"), (FILTER, "NodeSocketBool"),
                         (FILTER_MATERIAL, "NodeSocketMaterial")) + (((UV, "NodeSocketString"),) if uv else ()):
        face.new_socket(socket, in_out="INPUT", socket_type=kind)
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    given, out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    group.links.new(given.outputs[0], out.inputs[0])
    if uv:    # the file's Set Material nodes hold a material of their own ('MB1'), which comes along with the group
        group.nodes.new("GeometryNodeSetMaterial").inputs["Material"].default_value = bpy.data.materials.new(
            INDIRECT)
    return group


def identifier(group, name):
    return group.interface.items_tree[name].identifier


def put_outline(obj, group, values):
    modifier = obj.modifiers.new("Outlines", "NODES")
    modifier.node_group = group
    for name, value in values.items():
        set_modifier_property(modifier, identifier(group, name), value)
    return modifier


def value(modifier, name):
    return get_modifier_property(modifier, identifier(modifier.node_group, name))


def file_outline_material(name, texture, loose=None):
    """XIYAG's 'YS_*_outline': the mesh's texture into an Emission (Goo's Shader Info is left out: Blender 5.2 does
    not know it; unshadow is checked on its own), maybe an image node linked nowhere (the hair's ST map)."""
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = x25._image(texture)
    emission, out = tree.nodes.new("ShaderNodeEmission"), tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(image.outputs["Color"], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], out.inputs["Surface"])
    if loose:
        tree.nodes.new("ShaderNodeTexImage").image = x25._image(loose)
    return material


def build(staged):
    """X-25's stand-in file plus XIYAG's outline on the hair and the face; the coat has none."""
    x25.build_file(staged)
    group = outline_group(FILE_GROUP, uv=True)
    for mesh, material, texture, loose in (
            ("S_actor_flu_hair_01_lod0", "YS_Hair_outline", "T_actor_flu_hair_01_D.png", "T_actor_flu_hair_01_ST.png"),
            ("S_actor_flu_face_01_lod0", "YS_FaceCommom_outline", "T_actor_flu_face_01_D.png", None)):
        put_outline(bpy.data.objects[mesh], group, {WIDTH: 0.001, MATERIAL: file_outline_material(material, texture,
                                                                                                    loose),
                                                    VERTEX: False, USE_ST: True, UV: "UV0"})
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)


def tagged(kind):
    return sorted(b.name for b in getattr(bpy.data, kind) if b.get(xiyag_file.TAG))


def images(material):
    return sorted(n.image.name for n in material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)


def unshadow_check():
    material = bpy.data.materials.new("x27 unshadow")
    tree = material.node_tree
    info = bpy.data.node_groups.new("x27 Shader Info", "ShaderNodeTree")
    info.interface.new_socket("Cast Shadows", in_out="OUTPUT", socket_type="NodeSocketFloat")
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = info
    emission = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(node.outputs["Cast Shadows"], emission.inputs["Strength"])
    check("X-27 a known node (a group, or Goo Engine's real Shader Info) is left alone",
          xiyag_outline.unshadow(material) == 0 and emission.inputs["Strength"].links[0].from_node == node)
    moved = xiyag_outline.unshadow(material, unknown=lambda n: n == node)
    link = emission.inputs["Strength"].links[0]
    check("X-27 an unknown Shader Info's Cast Shadows becomes 1 (Goo: the outline is never in a cast shadow)",
          moved == 1 and link.from_node.type == "VALUE" and link.from_node.outputs[0].default_value == 1.0
          and link.from_node.name == xiyag_outline.LIT, (moved, link.from_node.name))


def main():
    staged = x11.WORK / "staged" / "萤石_stand.blend"
    build(staged)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shader_choice.register()
    ake.register_ake_properties()
    bpy.types.Scene.ky_shot_format = bpy.props.StringProperty(default="9:16")   # shorts_ready's, for the world
    scene = bpy.context.scene

    read = notables_shader._read_scene(str(staged)).get("outlines") or {}
    hair_spec = read.get("S_actor_flu_hair_01_lod0") or {}
    check("X-27 reading the file: the hair's outline (group, width, material, UV) and none on the coat",
          hair_spec.get("group") == FILE_GROUP and abs(hair_spec["inputs"][WIDTH] - 0.001) < CLOSE
          and hair_spec["inputs"][MATERIAL] == ["MATERIAL", "YS_Hair_outline"] and hair_spec["inputs"][UV] == "UV0"
          and "S_actor_flu_cloth_01_lod0" in read and read["S_actor_flu_cloth_01_lod0"] is None, read)

    cloth = x25.own_material("cloth_01", "M_actor_flu_cloth_01", "T_actor_flu_cloth_01_D.png")
    hair = x25.own_material("hair_01", "M_actor_flu_hair_01", "T_actor_flu_hair_01_D.png")
    braid = x25.own_material("hair_01", "M_actor_flu_hair_02", "T_actor_flu_hair_02_D.png")
    face = x25.own_material("face_01", "M_actor_flu_face_01", "T_actor_flu_face_01_D.png")
    prop = bpy.data.materials.new("M_prop_plain")
    rig, meshes = x25.character("Flu", {"S_actor_flu_cloth_01_lod0_20": [cloth],
                                        "S_actor_flu_hair_01_lod0": [hair], "S_actor_flu_hair_02_lod0": [braid],
                                        "S_actor_flu_face_01_lod0": [face], "S_actor_flu_prop_01_lod0": [prop]},
                                light=True)
    coat, hair_mesh = meshes["S_actor_flu_cloth_01_lod0_20"], meshes["S_actor_flu_hair_01_lod0"]
    braid_mesh, face_mesh, prop_mesh = (meshes["S_actor_flu_hair_02_lod0"], meshes["S_actor_flu_face_01_lod0"],
                                        meshes["S_actor_flu_prop_01_lod0"])
    ake_group = outline_group("Outlines", uv=False)
    stroke = bpy.data.materials.new("Dots Stroke")
    hair_st = bpy.data.images.new("T_actor_flu_hair_01_ST.png", 4, 4)
    animate = {WIDTH: AKE_WIDTH, MATERIAL: stroke, VERTEX: True, USE_ST: True, FILTER: False}
    modifiers = {obj: put_outline(obj, ake_group, dict(animate, **({ST: hair_st} if obj == hair_mesh else {})))
                 for obj in meshes.values()}
    hair_mod, coat_mod, braid_mod = modifiers[hair_mesh], modifiers[coat], modifiers[braid_mesh]

    downloads = Path(os.path.expanduser("~")) / "Downloads" / "萤石_stand"
    downloads.mkdir(parents=True, exist_ok=True)
    shutil.copy(staged, downloads / "萤石_stand.blend")
    xiyag_file.clear_caches()

    message = x25.switch(scene, rig, "XIYAG")
    check("X-27 Apply reports the outline: the file's on 3 meshes, none on the coat",
          "XIYAG's outline on 3 meshes, none on 1" in message, message)
    group = hair_mod.node_group
    check("X-27 the hair's outline modifier uses the file's group (appended, tagged)",
          group is not None and group.name.startswith(FILE_GROUP) and group.get(xiyag_file.TAG), group)
    copy = value(hair_mod, MATERIAL)
    check("X-27 the hair's outline: the file's width and UV, no vertex colour",
          abs(value(hair_mod, WIDTH) - 0.001) < CLOSE and value(hair_mod, VERTEX) is False
          and value(hair_mod, UV) == "UV0", (value(hair_mod, WIDTH), value(hair_mod, VERTEX), value(hair_mod, UV)))
    check("X-27 the hair's outline material: a copy of the file's for this character, its own texture (an image "
          "linked nowhere, which the character has no texture for, is dropped)",
          copy is not None and copy.name == "XY M_actor_flu_hair_01 outline" and xiyag_file.owns(copy)
          and copy.get(xiyag_file.TAG) and images(copy) == ["T_actor_flu_hair_01_D.png"],
          (copy and copy.name, copy and images(copy)))
    check("X-27 the character's ST texture stays (the file's is Fluorite's)", value(hair_mod, ST) == hair_st)
    braid_copy = value(braid_mod, MATERIAL)
    check("X-27 a mesh not in the file gets the outline of the file's mesh wearing its material (hair), own texture",
          braid_mod.node_group == group and braid_copy is not None and braid_copy != copy
          and images(braid_copy) == ["T_actor_flu_hair_02_D.png"], braid_copy and images(braid_copy))
    check("X-27 the face gets the file's face outline",
          value(modifiers[face_mesh], MATERIAL).name == "XY M_actor_flu_face_01 outline")
    check("X-27 the coat (no outline in the file): no group, so the mesh passes; on/off left to Look",
          coat_mod.node_group is None and coat_mod.show_viewport and coat_mod.show_render)
    prop_mod = modifiers[prop_mesh]
    check("X-27 a mesh the file knows nothing of keeps Animate's outline",
          prop_mod.node_group == ake_group and abs(value(prop_mod, WIDTH) - AKE_WIDTH) < CLOSE
          and xiyag_outline.STATE not in prop_mesh)
    state = json.loads(hair_mesh.get(xiyag_outline.STATE, "null")) or {}
    check("X-27 the mesh keeps what its outline was (group, inputs)",
          state.get("group") == "Outlines" and state.get("modifier") == "Outlines", state)
    check("X-27 the file's outline templates are not left over (only the copies)",
          not [m for m in bpy.data.materials if m.name.startswith("YS_")], tagged("materials"))

    # a save gives an ID only a modifier input holds an extra user, which stays after the input lets go
    bpy.ops.wm.save_as_mainfile(filepath=str(x11.WORK / "x27_saved.blend"), copy=True)
    message = x25.switch(scene, rig, "BUILT_IN")
    check("X-27 back to AKE: Animate's outline group and values on every mesh",
          all(m.node_group == ake_group for m in modifiers.values())
          and abs(value(hair_mod, WIDTH) - AKE_WIDTH) < CLOSE and value(hair_mod, VERTEX) is True
          and value(hair_mod, MATERIAL) == stroke and value(hair_mod, ST) == hair_st
          and value(coat_mod, MATERIAL) == stroke, [(o.name, m.node_group and m.node_group.name)
                                                    for o, m in modifiers.items()])
    check("X-27 back to AKE: no mark left, nothing of the file's outline left",
          not [o for o in meshes.values() if xiyag_outline.STATE in o]
          and not [g for g in tagged("node_groups") if g.startswith(FILE_GROUP)]
          and not [m for m in tagged("materials") if m.endswith("outline")]
          and not [m for m in bpy.data.materials if m.name.startswith(INDIRECT)],
          (tagged("node_groups"), tagged("materials"), [m.name for m in bpy.data.materials]))

    x25.switch(scene, rig, "XIYAG")
    x25.switch(scene, rig, "BUILT_IN")
    x25.switch(scene, rig, "XIYAG")
    outlines = sorted(m.name for m in bpy.data.materials if m.name.endswith("outline") or ".0" in m.name
                      and "outline" in m.name)
    check("X-27 Apply again: one copy per character material, one file group",
          outlines == ["XY M_actor_flu_face_01 outline", "XY M_actor_flu_hair_01 outline",
                       "XY M_actor_flu_hair_02 outline"]
          and len([g for g in bpy.data.node_groups if g.name.startswith(FILE_GROUP)]) == 1
          and len([m for m in bpy.data.materials if m.name.startswith(INDIRECT)]) == 1, outlines)
    check("X-27 Apply again: the hair has the file's outline again", hair_mod.node_group is not None
          and hair_mod.node_group.name.startswith(FILE_GROUP) and coat_mod.node_group is None)

    hair_mod.name = "Outline hair"      # renamed after Apply, and Animate's outline material deleted
    bpy.data.materials.remove(stroke)
    message = x25.switch(scene, rig, "BUILT_IN")
    check("X-27 back to AKE finds a renamed outline modifier and says which outlines could not all come back",
          hair_mod.node_group == ake_group and "could not all come back" in message and hair_mesh.name in message
          and xiyag_outline.STATE not in hair_mesh, message)

    found = dict(notables_shader._read_scene(str(staged)))
    found["outlines"] = deepcopy(found["outlines"])
    found["outlines"]["S_actor_flu_hair_01_lod0"]["inputs"][FILTER_MATERIAL] = ["MATERIAL", "YS_FaceCommom_outline"]
    key = xiyag_file._key(str(staged))
    facts = xiyag_outline.apply(scene, rig, str(staged), key, found, [])
    check("X-27 a file outline that picks faces by material: the mesh keeps Animate's outline, and says why",
          ("S_actor_flu_hair_01_lod0", "the file's outline picks faces by material") in facts["kept"]
          and hair_mod.node_group == ake_group and xiyag_outline.STATE not in hair_mesh, facts)
    keys, _lost = xiyag_outline.remove(scene, rig)
    for each in keys:
        xiyag_file._drop_unused(each)
    unshadow_check()
    finish()


main()
