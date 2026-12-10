# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-22: NoTables puts the file's material on a mesh whose own materials the file does not have, and reads the
textures with the file's alpha (Kyoushvi, 6 Dec 2026: "Telinga dan poni").

Measured against Tangtang's file in Goo Engine: the file puts M_actor_tangtang_hair_01 on the fur mesh, the FBX setup
gives it fur_01 / furhair_01, which the file does not have, so the ears got the Cloth template (pale). The file's
textures are Straight, the setup's Channel Packed: the lower fringe came out brighter (93.7 against 74.5 with the
file's alpha, Goo 75.0). Spec: docs/kyoushvi/specs/X-22.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_22_notables_fur_alpha_blender.py
"""
import importlib.util
import os
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish, main_group = x11.check, x11.finish, x11.main_group

from setup_wizard.kyoushvi import notables_shader, shader_choice  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402

HN = "T_actor_stand_hair_01_HN.png"


def into(material, prefix):
    """The link into the main group's first input whose name starts with `prefix`."""
    group = main_group(material)
    return next((link for link in material.node_tree.links if link.to_node == group
                 and link.to_socket.name.startswith(prefix)), None)


def texture_behind(link):
    node = link.from_node
    while node.type != "TEX_IMAGE":
        node = next(s for s in node.inputs if s.is_linked).links[0].from_node
    return node


def triangle(name, materials, faces=1):
    mesh = bpy.data.meshes.new(name)
    verts = [(i, 0, 0) for i in range(faces + 2)]
    mesh.from_pydata(verts, [], [(i, i + 1, i + 2) for i in range(faces)])
    for material in materials:
        mesh.materials.append(material)
    for index, polygon in enumerate(mesh.polygons):
        polygon.material_index = min(index, len(materials) - 1)
    return bpy.data.objects.new(name, mesh)


def stand_in_with_fur(path):
    """X-11's stand-in file plus, in its scene, a fur mesh that wears the hair material (as Tangtang's) and a tail
    mesh that wears the body material; the hair's _HN goes straight in from a Straight texture."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for datablock in list(target.materials) + list(target.node_groups):
        datablock.use_fake_user = True
    by_name = {m.name: m for m in target.materials}
    hair = by_name["M_actor_stand_hair_01"]
    link = into(hair, "_HN")
    texture = texture_behind(link)
    hair.node_tree.links.new(texture.outputs["Color"], link.to_socket)
    texture.image = bpy.data.images.new(HN, 4, 4)
    texture.image.colorspace_settings.name = "Non-Color"
    texture.image.alpha_mode = "STRAIGHT"           # a PNG as Blender opens it
    objects = [triangle("S_actor_stand_fur_01_lod0", [hair]),
               triangle("S_actor_stand_tail_01_lod0", [by_name["M_actor_stand_body_01"]])]
    for obj in objects:
        bpy.context.scene.collection.objects.link(obj)
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)
    for obj in objects:
        mesh = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(mesh)
    for material in target.materials:
        bpy.data.materials.remove(material)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)
    for image in list(bpy.data.images):
        if image.users == 0:
            bpy.data.images.remove(image)


def fbx_character():
    """A character as the FBX setup makes it: game names, the fur mesh with fur_01 / furhair_01 (not in the file)."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    hair = x11.append_ake(["hair_01"])[0]
    hair.name = "M_actor_stand_hair_01.001"
    image = bpy.data.images.new(HN, 4, 4)
    image.colorspace_settings.name = "Non-Color"
    image.alpha_mode = "CHANNEL_PACKED"             # as the FBX setup reads the game's textures
    texture_behind(into(hair, "_HN")).image = image
    furhair = x11.append_ake(["hair_01"])[0]
    furhair.name = "M_actor_stand_furhair_01.001"
    fur = x11.append_ake(["cloth_01"])[0]
    fur.name = "M_actor_stand_fur_01.001"
    tail = x11.append_ake(["cloth_01"])[0]
    tail.name = "M_actor_stand_tail_01.001"
    meshes = {"hair": triangle("S_actor_stand_hair_01_lod0", [hair]),
              "fur": triangle("S_actor_stand_fur_01_lod0_20", [furhair, fur], faces=2),
              "tail": triangle("S_actor_stand_tail_01_lod0", [tail])}
    for obj in meshes.values():
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
    return rig, meshes, image


def kind(material):
    return notables_shader.kind_of(material) if material is not None else None


def main():
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    stand_in_with_fur(tt_file)
    rig, meshes, setup_image = fbx_character()
    before = {part: [s.material.name for s in obj.material_slots] for part, obj in meshes.items()}
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)

    notables_shader.remember_file(str(tt_file))
    scene.ky_shader_endfield = "NOTABLES"
    message = shader_choice.switch(bpy.context, rig)
    check("X-22 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    fur = [s.material for s in meshes["fur"].material_slots]
    hair = meshes["hair"].material_slots[0].material
    check("X-22 the hair gets its NoTables copy", hair is not None and hair.name == "NT M_actor_stand_hair_01.001",
          hair.name if hair else None)
    check("X-22 both fur slots get the hair's NoTables copy, as the file's fur mesh wears the hair material",
          all(m is not None and m == hair for m in fur), [m.name if m else None for m in fur])
    check("X-22 so the fur is shaded as hair", all(kind(m) == "Hair" for m in fur), [kind(m) for m in fur])
    tail = meshes["tail"].material_slots[0].material
    check("X-22 a mesh whose file material the character does not have keeps its own copy (kind template)",
          tail is not None and tail.name == "NT M_actor_stand_tail_01.001", tail.name if tail else None)

    hn = texture_behind(into(hair, "_HN")).image if hair is not None and into(hair, "_HN") else None
    check("X-22 the NoTables copy reads _HN with the file's alpha (Straight)",
          hn is not None and hn.alpha_mode == "STRAIGHT", (hn.name, hn.alpha_mode) if hn else None)
    check("X-22 ... and still in the file's colour space", hn is not None and hn.colorspace_settings.name == "Non-Color",
          hn.colorspace_settings.name if hn else None)
    check("X-22 the setup's own image stays Channel Packed (AKE reads it)", setup_image.alpha_mode == "CHANNEL_PACKED",
          setup_image.alpha_mode)

    scene.ky_shader_endfield = "BUILT_IN"
    message = shader_choice.switch(bpy.context, rig)
    after = {part: [s.material.name if s.material else None for s in obj.material_slots]
             for part, obj in meshes.items()}
    check("X-22 back to AKE gives every slot its own material again", after == before, (after, before))
    copies = [i.name for i in bpy.data.images if i.get("ky_notables")]
    check("X-22 back to AKE removes the alpha copies", not copies, copies)

    scene.ky_shader_endfield = "NOTABLES"
    message = shader_choice.switch(bpy.context, rig)
    fur = [s.material for s in meshes["fur"].material_slots]
    check("X-22 Apply again does the same", all(m is not None and m.name == "NT M_actor_stand_hair_01.001" for m in fur),
          [m.name if m else None for m in fur])
    scene.ky_shader_endfield = "BUILT_IN"
    shader_choice.switch(bpy.context, rig)

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
