# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-25: "XIYAG Preset" on a game (FBX) Endfield character uses XIYAG's own Goo render file (by 新杨XIYAG).

Measured on Fluorite (8 Dec 2026, character difference against Goo): CMB 34.4, AKE 30.8, NoTables-style mirror of
the values 12.9, the file's own materials 5.4, with the file's 'Shadow Proxy' distance 4.5. The file carries no
licence for redistribution, so this test builds a stand-in of its shape: AKE materials per character material with
a hue node and small Mip copies of the textures, a 'Shadow Proxy' geometry nodes modifier, its own world and colour
management. Spec: docs/kyoushvi/specs/X-25.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_25_xiyag_file_blender.py
"""
import importlib.util
import os
import shutil
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR, USERPROFILE (an empty Downloads) and the work folder
check, finish = x11.check, x11.finish

try:
    from setup_wizard.kyoushvi import xiyag_file
except ImportError as error:
    check("X-25 xiyag_file module exists", False, error)
    finish()
from setup_wizard.kyoushvi import cast_shadow, shader_choice  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property  # noqa: E402

FILE_WORLD = "XY stand world"
LOOK = "AgX - Medium High Contrast"
EXPOSURE = 0.1
HUE = "XIYAG hue"
OFFSET = -0.17                        # XIYAG's Pos Offset on Fluorite's coat
CLOSE = 1e-4


def _image(name, size=4):
    """A texture packed in the file, as all of XIYAG's are (a generated image would stay generated)."""
    made = bpy.data.images.new("x25 texture", size, size)
    disk = x11.WORK / "textures" / ("%d_%s.png" % (len(bpy.data.images), size))
    disk.parent.mkdir(parents=True, exist_ok=True)
    made.filepath_raw, made.file_format = str(disk), "PNG"
    made.save()
    bpy.data.images.remove(made)
    image = bpy.data.images.load(str(disk))
    image.name = name
    image.pack()
    return image


def _image_node(material):
    link = x11.d_link(material)
    if link is not None and link.from_node.type == "TEX_IMAGE":
        return link.from_node
    return next(n for n in material.node_tree.nodes if n.type == "TEX_IMAGE")


def file_material(ake_name, name, texture, mip=None, alpha=None, hue=False):
    """A material as XIYAG's file has it: AKE's, renamed, with the character's textures packed, maybe a Mip copy."""
    material = x11.append_ake([ake_name])[0]
    material.name = name
    node = _image_node(material)
    node.image = _image(texture)
    if alpha:
        node.image.alpha_mode = alpha
    if mip:
        small = material.node_tree.nodes.new("ShaderNodeTexImage")
        small.image = _image(mip, 2)
        if alpha:
            small.image.alpha_mode = alpha
    if hue:
        material.node_tree.nodes.new("ShaderNodeHueSaturation").name = HUE
    return material


def mesh_object(name, materials, collection):
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    obj.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    for material in materials:
        obj.data.materials.append(material)
    collection.objects.link(obj)
    return obj


def shadow_proxy_group():
    """The shape of XIYAG's 'Shadow Proxy' group: geometry, a material for the copy, its offset along the light."""
    group = bpy.data.node_groups.new("Shadow Proxy", "GeometryNodeTree")
    face = group.interface
    face.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    face.new_socket("Shadow Proxy", in_out="INPUT", socket_type="NodeSocketMaterial")
    face.new_socket("Pos Offset", in_out="INPUT", socket_type="NodeSocketFloat")
    face.new_socket("Pos Debug", in_out="INPUT", socket_type="NodeSocketBool")
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    given, out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    group.links.new(given.outputs[0], out.inputs[0])
    return group


def _identifier(group, name):
    return group.interface.items_tree[name].identifier


def build_file(path):
    """The stand-in file, saved from this session (bpy.data.libraries.write crashes on a scene, X-20)."""
    scene = bpy.context.scene
    cloth = file_material("cloth_01", "M_actor_flu_cloth_01", "T_actor_flu_cloth_01_D.png",
                          "T_actor_flu_cloth_01_D.png_scaled_0.25", hue=True)
    hair = file_material("hair_01", "M_actor_flu_hair_01", "T_actor_flu_hair_01_D.png",
                         "T_actor_flu_hair_01_D.png_scaled_0.25", alpha="CHANNEL_PACKED")
    face = file_material("face_01", "M_actor_flu_face_01", "T_actor_flu_face_01_SDF.png")
    coat = mesh_object("S_actor_flu_cloth_01_lod0", [cloth], scene.collection)
    mesh_object("S_actor_flu_hair_01_lod0", [hair], scene.collection)
    mesh_object("S_actor_flu_face_01_lod0", [face], scene.collection)
    # the hair shadow mesh, which XIYAG does not render (a plain material, no AKE group)
    mesh_object("S_actor_flu_hairshadow_01_lod0", [bpy.data.materials.new("M_hairshadow_common_02")],
                scene.collection).hide_render = True
    group = shadow_proxy_group()
    modifier = coat.modifiers.new("Shadow Proxy", "NODES")
    modifier.node_group = group
    set_modifier_property(modifier, _identifier(group, "Shadow Proxy"), bpy.data.materials.new("Only Shadow Proxy"))
    set_modifier_property(modifier, _identifier(group, "Pos Offset"), OFFSET)
    scene.world = bpy.data.worlds.new(FILE_WORLD)
    view = scene.view_settings
    view.view_transform = "AgX"
    view.look = LOOK
    view.exposure = EXPOSURE
    view.use_curve_mapping = True
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)


def light_modifier(obj, light):
    """AKE's light geometry nodes read the character's Light empty (shot_extras.light_objects finds it there)."""
    group = bpy.data.node_groups.get("x25 light")
    if group is None:
        group = bpy.data.node_groups.new("x25 light", "GeometryNodeTree")
        group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        group.interface.new_socket("Light Direction", in_out="INPUT", socket_type="NodeSocketObject")
        group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        given, out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
        group.links.new(given.outputs[0], out.inputs[0])
    modifier = obj.modifiers.new("Light", "NODES")
    modifier.node_group = group
    set_modifier_property(modifier, _identifier(group, "Light Direction"), light)


def own_material(ake_name, name, texture):
    material = x11.append_ake([ake_name])[0]
    material.name = name
    _image_node(material).image = bpy.data.images.new(texture, 4, 4)
    return material


def character(name, parts, light=False):
    """A game (FBX) Endfield character as the setup leaves it: {mesh name: [materials]} on an armature."""
    scene = bpy.context.scene
    home = bpy.data.collections.new(name)
    scene.collection.children.link(home)
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    home.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    meshes = {}
    for mesh_name, materials in parts.items():
        obj = mesh_object(mesh_name, materials, home)
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        meshes[mesh_name] = obj
    if light:
        empty = bpy.data.objects.new("Light", None)
        home.objects.link(empty)
        for child_name, y in (("LC", -0.5), ("LF", 0.5)):
            child = bpy.data.objects.new(child_name, None)
            child.parent = empty
            child.location = (0.0, y, 0.0)
            home.objects.link(child)
        light_modifier(next(iter(meshes.values())), empty)
    return rig, meshes


def switch(scene, rig, choice):
    scene.ky_shader_endfield = choice
    bpy.context.view_layer.objects.active = rig
    message = shader_choice.switch(bpy.context, rig)
    bpy.context.view_layer.update()
    return message


def tagged(kind):
    return sorted(b.name for b in getattr(bpy.data, kind) if b.get(xiyag_file.TAG))


def proxy_distance(mesh, key):
    for proxy in cast_shadow.members(bpy.data.objects, key, cast_shadow.PROXY):
        if cast_shadow.proxy_source(proxy) == mesh:
            modifier = cast_shadow._proxy_modifier(proxy)
            return get_modifier_property(modifier, cast_shadow._socket(modifier.node_group, cast_shadow.DISTANCE))
    return None


def node_images(material):
    return [n.image for n in material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image is not None]


def main():
    staged = x11.WORK / "staged" / "萤石_stand.blend"
    build_file(staged)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shader_choice.register()
    ake.register_ake_properties()
    bpy.types.Scene.ky_shot_format = bpy.props.StringProperty(default="9:16")   # shorts_ready's, for the world
    scene = bpy.context.scene
    scene.world = own_world = bpy.data.worlds.new("World")
    before_look, before_exposure = scene.view_settings.look, round(scene.view_settings.exposure, 4)

    cloth = own_material("cloth_01", "M_actor_flu_cloth_01", "T_actor_flu_cloth_01_D.png")
    cloth_image = _image_node(cloth).image
    hair = own_material("hair_01", "M_actor_flu_hair_01", "T_actor_flu_hair_02_D.png")
    face = own_material("face_01", "M_actor_flu_face_01", "T_actor_flu_face_01_D.png")
    rig, meshes = character("Flu", {"S_actor_flu_cloth_01_lod0_20": [cloth],
                                    "S_actor_flu_clothshadowless_01_lod0": [cloth],
                                    "S_actor_flu_hair_01_lod0": [hair], "S_actor_flu_face_01_lod0": [face],
                                    "S_actor_flu_hairshadow_01_lod0": [bpy.data.materials.new("M_hairshadow_common_02")]},
                            light=True)
    coat, hood = meshes["S_actor_flu_cloth_01_lod0_20"], meshes["S_actor_flu_clothshadowless_01_lod0"]
    hair_mesh, face_mesh = meshes["S_actor_flu_hair_01_lod0"], meshes["S_actor_flu_face_01_lod0"]
    shade = meshes["S_actor_flu_hairshadow_01_lod0"]
    pmx, _pmx_meshes = character("Pmx", {"Pmx hair": [own_material("hair_01", "Avatar_PMX_Hair.001", "pmx_D.png")]})

    scene.ky_shader_endfield = "XIYAG"
    found = shader_choice.wanted(scene, rig)
    check("X-25 without the file: AKE, and the card says the file was not found",
          found[0] == "BUILT_IN" and found[2] == xiyag_file.NOT_FOUND, found)

    downloads = Path(os.path.expanduser("~")) / "Downloads" / "萤石_stand"
    downloads.mkdir(parents=True, exist_ok=True)
    path = downloads / "萤石_stand.blend"
    shutil.copy(staged, path)
    check("X-25 a cached 'not found' stays until the caches clear", shader_choice.wanted(scene, rig)[0] == "BUILT_IN")
    xiyag_file.clear_caches()
    found = shader_choice.wanted(scene, rig)
    check("X-25 the file in a folder of its own in Downloads is found for a game character",
          found[0] == xiyag_file.KEY and os.path.normcase(found[1]) == os.path.normcase(str(path)), found)
    found = shader_choice.wanted(scene, pmx)
    check("X-25 a PMX character keeps the bridge's XIYAG preset, not the file", found[0] != xiyag_file.KEY, found)

    message = switch(scene, rig, "XIYAG")
    check("X-25 Apply reports XIYAG's file", xiyag_file.LABEL in message, message)
    check("X-25 the rig records the file look", rig.get(shader_choice.APPLIED) == xiyag_file.KEY,
          rig.get(shader_choice.APPLIED))
    copy = coat.material_slots[0].material
    check("X-25 the coat wears a copy of the file's material", copy.name == "XY M_actor_flu_cloth_01"
          and xiyag_file.owns(copy) and copy.get(xiyag_file.TAG), copy.name)
    check("X-25 the copy keeps the file's work (its hue node)", HUE in copy.node_tree.nodes)
    groups = sorted({n.node_tree.name for n in copy.node_tree.nodes if n.type == "GROUP" and n.node_tree})
    check("X-25 the copy reads the file's AKE group, tagged",
          any(g.startswith(xiyag_file.MAIN_GROUP) and bpy.data.node_groups[g].get(xiyag_file.TAG) for g in groups),
          groups)
    images = node_images(copy)
    check("X-25 the coat's texture is the character's own", cloth_image in images, [i.name for i in images])
    small = [i for i in images if "_scaled_" in i.name]
    check("X-25 the same texture keeps the file's packed small Mip copy",
          len(small) == 1 and small[0].packed_file is not None and small[0].get(xiyag_file.TAG),
          [i.name for i in small])
    hair_copy = hair_mesh.material_slots[0].material
    images = {i.name: i for i in node_images(hair_copy)}
    read = images.get("T_actor_flu_hair_02_D.png XY sRGB Channel_Packed")
    check("X-25 another texture of the same role is read as the file reads its own (alpha)",
          read is not None and read.alpha_mode == "CHANNEL_PACKED" and read.get(xiyag_file.TAG), sorted(images))
    scaled = images.get("T_actor_flu_hair_02_D.png XY 2x2")
    check("X-25 its Mip copy is the character's texture at the file's size, packed",
          scaled is not None and tuple(scaled.size) == (2, 2) and scaled.packed_file is not None, sorted(images))
    check("X-25 a material the character has no texture for keeps AKE",
          face_mesh.material_slots[0].material == face, face_mesh.material_slots[0].material.name)
    check("X-25 a 'shadowless' mesh casts no shadow", not hood.visible_shadow and hood.get(xiyag_file.NO_SHADOW))
    check("X-25 a mesh the file does not render is hidden (render and viewport)",
          shade.hide_render and shade.hide_viewport and xiyag_file.HIDDEN in shade,
          (shade.hide_render, shade.hide_viewport))
    check("X-25 its material stays the setup's (the file's has no AKE group)",
          not shade.material_slots[0].material.name.startswith(xiyag_file.PREFIX), shade.material_slots[0].material.name)
    view = scene.view_settings
    check("X-25 the scene gets the file's colour management",
          view.look == LOOK and abs(view.exposure - EXPOSURE) < CLOSE, (view.look, view.exposure))
    check("X-25 the scene is lit by the file's world", scene.world is not None
          and scene.world.name.startswith(FILE_WORLD), scene.world.name if scene.world else None)
    key = rig.get(cast_shadow.RIG_KEY, rig.name)
    coat_distance, face_distance = proxy_distance(coat, key), proxy_distance(face_mesh, key)
    check("X-25 the file's Shadow Proxy puts the coat's shadow proxy farther (BIAS - Pos Offset)",
          coat_distance is not None and abs(coat_distance - (cast_shadow.BIAS - OFFSET)) < CLOSE, coat_distance)
    check("X-25 a mesh without one keeps Goo's 5 cm", face_distance is not None      # X-26: the hair has none
          and abs(face_distance - cast_shadow.BIAS) < CLOSE, face_distance)

    groups_before = tagged("node_groups")
    lumi_cloth = own_material("cloth_01", "M_actor_flu_cloth_01.001", "T_actor_flu_cloth_01_D.png")
    lumi, lumi_meshes = character("Lumi", {"S_actor_lumi_cloth_01_lod0": [lumi_cloth]})
    switch(scene, lumi, "XIYAG")
    check("X-25 a second character reuses the groups appended before (none appended twice)",
          tagged("node_groups") == groups_before, sorted(set(tagged("node_groups")) ^ set(groups_before)))
    check("X-25 the second character wears its own copy",
          lumi_meshes["S_actor_lumi_cloth_01_lod0"].material_slots[0].material.name.startswith("XY "))

    switch(scene, rig, "BUILT_IN")
    check("X-25 back to AKE gives the slots their materials back",
          coat.material_slots[0].material == cloth and hair_mesh.material_slots[0].material == hair,
          [coat.material_slots[0].material.name, hair_mesh.material_slots[0].material.name])
    check("X-25 back to AKE: the 'shadowless' mesh casts again", hood.visible_shadow
          and xiyag_file.NO_SHADOW not in hood)
    check("X-25 back to AKE: the hidden mesh shows again", not shade.hide_render and not shade.hide_viewport
          and xiyag_file.HIDDEN not in shade, (shade.hide_render, shade.hide_viewport))
    check("X-25 back to AKE: no proxy distance and no shadow proxies left",
          cast_shadow.DISTANCE_KEY not in coat and not cast_shadow.members(bpy.data.objects, key, cast_shadow.PROXY))
    check("X-25 the file's world stays while another character uses the file",
          scene.world is not None and scene.world.name.startswith(FILE_WORLD))
    switch(scene, lumi, "BUILT_IN")
    left = {kind: tagged(kind) for kind in ("materials", "node_groups", "images")}
    left["copies"] = sorted(m.name for m in bpy.data.materials if m.name.startswith(xiyag_file.PREFIX))
    check("X-25 with no character on the file nothing of it is left", not any(left.values()), left)
    ours = [lib.name for lib in bpy.data.libraries if "萤石" in lib.filepath]
    check("X-25 no library of the file is left (world and materials appended)", not ours, ours)
    check("X-25 the scene's own colour management comes back",
          view.look == before_look and round(view.exposure, 4) == before_exposure, (view.look, view.exposure))
    check("X-25 the scene's own world comes back", scene.world == own_world,
          scene.world.name if scene.world else None)

    group = cast_shadow.proxy_group()
    group.interface.remove(group.interface.items_tree[cast_shadow.DISTANCE])
    for node in [n for n in group.nodes if n.bl_idname == "ShaderNodeMath"]:
        group.nodes.remove(node)
    group = cast_shadow.proxy_group()
    away = next(n for n in group.nodes if n.bl_idname == "ShaderNodeVectorMath" and n.operation == "SCALE")
    check("X-25 a proxy group saved before X-25 gets its Distance input",
          cast_shadow.DISTANCE in group.interface.items_tree and away.inputs["Scale"].is_linked)
    finish()


if __name__ == "__main__":     # X-26 imports this file for its helpers
    main()
