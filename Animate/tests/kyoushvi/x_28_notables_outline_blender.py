# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-28: NoTables' file outline on the file's own meshes (Tangtang file by its author; Kyoushvi 8 Dec 2026: "Ya,
outline NoTables").

The Tangtang file outlines its meshes with its own group and materials (colour times Goo's Shader Info Cast Shadows,
which Blender 5.2 reads as 0). Its meshes hold the game's vertex buffer, apart at UV seams and sharp edges, where the
FBX setup joins them; only hair, fur and the hair shadow have the FBX meshes' faces (the author edited the face, body
and cloth). Measured on Tangtang (8 Dec 2026, face camera): outline 24.48 to 4.26, hair 4.46 to 3.36, character 2.34
to 2.15. Spec: docs/kyoushvi/specs/X-28.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_28_notables_outline_blender.py
"""
import importlib.util
import json
import os
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_shader, shader_choice, xiyag_outline  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property  # noqa: E402

try:
    from setup_wizard.kyoushvi import notables_outline
except ImportError as error:
    check("X-28 notables_outline module exists", False, error)
    finish()

FILE_GROUP = "Tangtang Outlines"
WIDTH, AKE_WIDTH = "描边宽度", 0.0005
MATERIAL, VERTEX, ST, USE_ST = "描边材质", "使用顶点色控制", "_ST", "使用ST"
FILTER, FILTER_MATERIAL = "Use material filtering", "The material of the object using outline"
CLOSE = 1e-6
INFO = "x28 Shader Info"             # stands in for Goo's Shader Info (Blender 5.2 does not know the real one)
FOREIGN = "T_actor_pelica_hair_01_D.png"   # the file's hair outline samples another character's texture
HAIR, FACE, SHADOW, CLOTH = ("S_actor_stand_hair_01_lod0", "S_actor_stand_face_01_lod0",
                             "S_actor_stand_hairshadow_01_lod0", "S_actor_stand_cloth_03_lod0")


def shell_group(name):
    """AKE's 'Outlines' shape (and the file's 'Tangtang Outlines'): the mesh plus a copy pushed out along the normal by
    the width, faces flipped, in the outline material."""
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    face = group.interface
    face.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for socket, kind in ((WIDTH, "NodeSocketFloat"), (MATERIAL, "NodeSocketMaterial"), (VERTEX, "NodeSocketBool"),
                         (ST, "NodeSocketImage"), (USE_ST, "NodeSocketBool"), (FILTER, "NodeSocketBool"),
                         (FILTER_MATERIAL, "NodeSocketMaterial")):
        face.new_socket(socket, in_out="INPUT", socket_type=kind)
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = group.nodes, group.links
    given, out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    normal, scale = nodes.new("GeometryNodeInputNormal"), nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    move, flip = nodes.new("GeometryNodeSetPosition"), nodes.new("GeometryNodeFlipFaces")
    paint, join = nodes.new("GeometryNodeSetMaterial"), nodes.new("GeometryNodeJoinGeometry")
    links.new(normal.outputs["Normal"], scale.inputs[0])
    links.new(given.outputs[WIDTH], scale.inputs["Scale"])
    links.new(given.outputs[0], move.inputs["Geometry"])
    links.new(scale.outputs["Vector"], move.inputs["Offset"])
    links.new(move.outputs[0], flip.inputs[0])
    links.new(flip.outputs[0], paint.inputs["Geometry"])
    links.new(given.outputs[MATERIAL], paint.inputs["Material"])
    links.new(paint.outputs[0], join.inputs[0])
    links.new(given.outputs[0], join.inputs[0])
    links.new(join.outputs[0], out.inputs[0])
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


def strip(name, apart, material):
    """Three quads in a row; `apart`: each quad its own vertices (the file's game buffer), else joined (the FBX
    setup). The first inner edge is a UV seam, the second a sharp edge."""
    mesh = bpy.data.meshes.new(name)
    if apart:
        verts = [(x + dx, y, 0) for x in range(3) for dx, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        faces = [(4 * q, 4 * q + 1, 4 * q + 2, 4 * q + 3) for q in range(3)]
    else:
        verts = [(x, y, 0) for y in (0, 1) for x in range(4)]
        faces = [(q, q + 1, q + 5, q + 4) for q in range(3)]
    mesh.from_pydata(verts, [], faces)
    uv = mesh.uv_layers.new(name="UV0")
    for poly in mesh.polygons:
        for loop in poly.loop_indices:
            x, y, _z = mesh.vertices[mesh.loops[loop].vertex_index].co
            shift = 0.5 if poly.index == 0 else 0.0     # the first quad elsewhere on the texture: a seam
            uv.data[loop].uv = (x / 3 + shift, y)
    if not apart:
        sharp = mesh.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
        for edge in mesh.edges:
            sharp.data[edge.index].value = set(edge.vertices) == {2, 6}
    mesh.materials.append(material)
    return bpy.data.objects.new(name, mesh)


def triangles(name, count, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(i, i % 2, 0) for i in range(count + 2)], [], [(i, i + 1, i + 2) for i in range(count)])
    mesh.materials.append(material)
    return bpy.data.objects.new(name, mesh)


def outline_material(name, texture):
    """The file's outline material: a texture (another character's) times Goo's Cast Shadows, into an Emission."""
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.new(texture, 4, 4)
    info = bpy.data.node_groups.get(INFO)
    if info is None:
        info = bpy.data.node_groups.new(INFO, "ShaderNodeTree")
        info.interface.new_socket("Cast Shadows", in_out="OUTPUT", socket_type="NodeSocketFloat")
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = info
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    emission, out = tree.nodes.new("ShaderNodeEmission"), tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(image.outputs["Color"], mix.inputs["A"])
    tree.links.new(node.outputs["Cast Shadows"], mix.inputs["B"])
    tree.links.new(mix.outputs["Result"], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], out.inputs["Surface"])
    return material


def build(path):
    """X-11's stand-in file plus a scene: the hair (game buffer) and the face outlined, the hair shadow not."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for block in list(target.materials) + list(target.node_groups):
        block.use_fake_user = True
    hair_material = bpy.data.materials["M_actor_stand_hair_01"]
    group = shell_group(FILE_GROUP)
    hair = strip(HAIR, True, hair_material)
    face = triangles(FACE, 1, hair_material)
    face.data.normals_split_custom_set([(0, 0, 1)] * 3)     # as Tangtang's: X-29 leaves the face's normals
    shadow = triangles(SHADOW, 1, bpy.data.materials.new("M_hairshadow_common_01"))
    for obj in (hair, face, shadow):
        bpy.context.scene.collection.objects.link(obj)
    put_outline(hair, group, {WIDTH: 0.001, MATERIAL: outline_material("PLK_hair_outline", FOREIGN), VERTEX: False,
                              USE_ST: True, ST: bpy.data.images.new("T_actor_stand_hair_01_ST.png", 4, 4)})
    put_outline(face, group, {WIDTH: 0.001, MATERIAL: outline_material("Chen_Face_outline", "T_actor_chen_face.png"),
                              VERTEX: False})
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)


def character():
    """The FBX setup's character: the same hair faces with joined vertices, another face, the same hair shadow, a
    cloth the file does not have; Animate's outline on every mesh."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    hair_material = x11.append_ake(["hair_01"])[0]
    hair_material.name = "M_actor_stand_hair_01.001"
    meshes = {HAIR: strip(HAIR, False, hair_material), FACE: triangles(FACE, 2, hair_material),
              SHADOW: triangles(SHADOW, 1, bpy.data.materials.new("M_hairshadow_common_01.001")),
              CLOTH: triangles(CLOTH, 1, hair_material)}
    group, stroke = shell_group("Outlines"), bpy.data.materials.new("Dots Stroke")
    own_st = bpy.data.images.new("T_actor_stand_hair_01_ST.png", 4, 4)
    modifiers = {}
    for name, obj in meshes.items():
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
        modifiers[name] = put_outline(obj, group, {WIDTH: AKE_WIDTH, MATERIAL: stroke, VERTEX: True, USE_ST: True,
                                                   FILTER: False, ST: own_st})
    return rig, meshes, modifiers, group, stroke, own_st


def tagged(kind):
    return sorted(b.name for b in getattr(bpy.data, kind) if b.get(notables_outline.TAG))


def images(material):
    return sorted(n.image.name for n in material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)


def split_edges(obj):
    """{(vertex, vertex)} of the edges the split attribute marks."""
    attribute = obj.data.attributes.get(notables_outline.SPLIT)
    if attribute is None:
        return None
    return {tuple(sorted(edge.vertices)) for edge in obj.data.edges if attribute.data[edge.index].value}


def evaluated_vertices(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    return len(obj.evaluated_get(graph).data.vertices)


def switch(scene, rig, key):
    scene.ky_shader_endfield = key
    return shader_choice.switch(bpy.context, rig)


def main():
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    build(tt_file)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene

    faces = notables_shader._read_scene(str(tt_file)).get("faces") or {}
    check("X-28 reading the file: faces and corners per mesh", faces.get(HAIR) == [3, 12] and faces.get(FACE) == [1, 3]
          and faces.get(SHADOW) == [1, 3], faces)

    rig, meshes, modifiers, ake_group, stroke, own_st = character()
    hair, hair_mod = meshes[HAIR], modifiers[HAIR]
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    notables_shader.remember_file(str(tt_file))
    known = xiyag_outline._unknown_info
    xiyag_outline._unknown_info = lambda node: node.type == "GROUP" and node.node_tree is not None \
        and node.node_tree.name.startswith(INFO)    # the stand-in plays the part of Goo's undefined node
    try:
        message = switch(scene, rig, "NOTABLES")
    finally:
        xiyag_outline._unknown_info = known
    check("X-28 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    check("X-28 Apply reports the outline: the file's on the hair, none on the hair shadow, the face kept",
          "NoTables' outline on 1 mesh, none on 1" in message
          and "Animate's outline kept: %s (the file's mesh differs)" % FACE in message, message)
    group = hair_mod.node_group
    check("X-28 the hair's outline uses the file's group as Animate's copy (tagged, 'NT ' name)",
          group is not None and group.name == "NT " + FILE_GROUP and group.get(notables_outline.TAG), group)
    check("X-28 ... which splits the outline shell (not the mesh) where the split attribute says",
          group is not None and any(n.type == "SPLIT_EDGES" for n in group.nodes), group and [n.type for n in
                                                                                           group.nodes])
    check("X-28 the hair's outline: the file's width, no vertex colour, the character's own ST texture",
          abs(value(hair_mod, WIDTH) - 0.001) < CLOSE and value(hair_mod, VERTEX) is False
          and value(hair_mod, ST) == own_st, (value(hair_mod, WIDTH), value(hair_mod, VERTEX), value(hair_mod, ST)))
    copy = value(hair_mod, MATERIAL)
    check("X-28 the hair's outline material: the file's, with the file's texture (Goo shows that one)",
          copy is not None and copy.name == "NT PLK_hair_outline" and copy.get(notables_outline.TAG)
          and images(copy) == [FOREIGN], (copy and copy.name, copy and images(copy)))
    lit = [link.from_node for link in copy.node_tree.links if link.to_socket.name == "B"] if copy else []
    check("X-28 ... where Goo's Cast Shadows becomes 1 (Goo never shades the outline)",
          len(lit) == 1 and lit[0].type == "VALUE" and lit[0].outputs[0].default_value == 1.0
          and lit[0].name == xiyag_outline.LIT, [n.name for n in lit])
    check("X-28 the hair mesh marks its UV seam and sharp edge for the split, nothing else",
          split_edges(hair) == {(1, 5), (2, 6)}, split_edges(hair))
    check("X-28 the hair's outline shell comes apart there: 12 vertices plus 12 (X-29 splits the mesh too; not 8)",
          evaluated_vertices(hair) == 24, evaluated_vertices(hair))
    check("X-28 the hair shadow (no outline in the file): no group, the mesh passes",
          modifiers[SHADOW].node_group is None)
    face_mod, cloth_mod = modifiers[FACE], modifiers[CLOTH]
    check("X-28 the face the file's author changed keeps Animate's outline",
          face_mod.node_group == ake_group and abs(value(face_mod, WIDTH) - AKE_WIDTH) < CLOSE
          and notables_outline.STATE not in meshes[FACE] and split_edges(meshes[FACE]) is None)
    check("X-28 a mesh the file does not have keeps Animate's outline",
          cloth_mod.node_group == ake_group and notables_outline.STATE not in meshes[CLOTH])
    state = json.loads(hair.get(notables_outline.STATE, "null")) or {}
    check("X-28 the mesh keeps what its outline was", state.get("group") == "Outlines", state)
    check("X-28 nothing of the file's outline is left beside the copies (the material's groups come along)",
          tagged("materials") == ["NT PLK_hair_outline"] and tagged("node_groups") == ["NT " + FILE_GROUP, INFO]
          and not [m for m in bpy.data.materials if m.name.startswith("Chen_")], (tagged("materials"),
                                                                                  tagged("node_groups")))

    bpy.ops.wm.save_as_mainfile(filepath=str(x11.WORK / "x28_saved.blend"), copy=True)
    message = switch(scene, rig, "BUILT_IN")
    check("X-28 back to AKE: Animate's outline group and values on every mesh",
          all(m.node_group == ake_group for m in modifiers.values())
          and abs(value(hair_mod, WIDTH) - AKE_WIDTH) < CLOSE and value(hair_mod, VERTEX) is True
          and value(hair_mod, MATERIAL) == stroke and value(hair_mod, ST) == own_st, message)
    check("X-28 back to AKE: no mark, no split attribute, nothing of the file's outline left",
          not [o for o in meshes.values() if notables_outline.STATE in o or split_edges(o) is not None]
          and not tagged("node_groups") and not tagged("materials") and not tagged("images")
          and FOREIGN not in bpy.data.images and INFO not in bpy.data.node_groups,
          (tagged("node_groups"), tagged("materials"), tagged("images"), list(bpy.data.images.keys())))
    check("X-28 back to AKE: the plain shell again (8 plus 8)", evaluated_vertices(hair) == 16,
          evaluated_vertices(hair))

    bpy.context.view_layer.objects.active = hair     # Edit Mode: the mesh's edge mark could not be written
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        switch(scene, rig, "NOTABLES")
        refused = None
    except ValueError as error:
        refused = str(error)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = rig
    check("X-28 Apply refuses while a character mesh is in Edit Mode, and changes nothing",
          refused is not None and "Edit Mode" in refused and rig.get(shader_choice.APPLIED, "BUILT_IN") == "BUILT_IN"
          and notables_outline.STATE not in hair and hair_mod.node_group == ake_group, refused)

    for key in ("NOTABLES", "BUILT_IN", "NOTABLES"):
        switch(scene, rig, key)
    check("X-28 Apply again: one group, one material, the split again",
          tagged("node_groups") == ["NT " + FILE_GROUP, INFO] and tagged("materials") == ["NT PLK_hair_outline"]
          and hair_mod.node_group is not None and hair_mod.node_group.name == "NT " + FILE_GROUP
          and split_edges(hair) == {(1, 5), (2, 6)}, (tagged("node_groups"), tagged("materials")))

    hair_mod.name = "Outline hair"      # renamed after Apply, and Animate's outline material deleted
    bpy.data.materials.remove(stroke)
    message = switch(scene, rig, "BUILT_IN")
    check("X-28 back to AKE finds a renamed outline modifier and says which outlines could not all come back",
          hair_mod.node_group == ake_group and "could not all come back" in message and HAIR in message
          and notables_outline.STATE not in hair, message)

    switch(scene, rig, "NOTABLES")
    hair.modifiers.remove(hair_mod)     # the only outline from the file deleted after Apply
    message = switch(scene, rig, "BUILT_IN")
    check("X-28 back to AKE with the file's outline modifier deleted: says so, nothing of the file left",
          HAIR in message and not tagged("node_groups") and not tagged("materials") and not tagged("images"),
          (message, tagged("node_groups"), tagged("materials"), tagged("images")))

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
