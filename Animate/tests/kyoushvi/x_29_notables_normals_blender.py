# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-29: NoTables shades the character's meshes with the file's normals (Tangtang file by its author; Kyoushvi
8 Dec 2026: "lanjut X-29").

The Tangtang file's meshes hold the game's vertex buffer without custom normals: Goo shades them with Blender's own
normals of the split mesh (only the face, which the file's author edited, has custom normals; the body is welded). The
FBX setup joins the vertices and keeps the FBX's custom normals. Apply puts a modifier before the outline that splits
the mesh where the file's is apart and drops the custom normals. Measured on Tangtang (8 Dec 2026, face camera): hair
3.36 to 1.62, cloth 5.06 to 4.31, character 2.15 to 1.76. Spec: docs/kyoushvi/specs/X-29.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_29_notables_normals_blender.py
"""
import importlib.util
import os
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_outline, notables_shader, shader_choice  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402
from setup_wizard.utils.modifier_utils import get_modifier_property  # noqa: E402

try:
    from setup_wizard.kyoushvi import notables_normals
except ImportError as error:
    check("X-29 notables_normals module exists", False, error)
    finish()

HAIR, BODY, FACE, SHADOW, CLOTH = ("S_actor_stand_hair_01_lod0", "S_actor_stand_body_01_lod0",
                                   "S_actor_stand_face_01_lod0", "S_actor_stand_hairshadow_01_lod0",
                                   "S_actor_stand_cloth_03_lod0")
TILT = (0.6, 0.0, 0.8)      # the FBX's custom normals, away from the flat meshes' own (0, 0, 1)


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
    mesh.uv_layers.new(name="UV0")
    mesh.materials.append(material)
    return bpy.data.objects.new(name, mesh)


def tilted(obj):
    obj.data.normals_split_custom_set([TILT] * len(obj.data.loops))
    return obj


def build(path):
    """X-11's stand-in file plus a scene: the hair as the game buffer, the body welded, the face with custom normals,
    the hair shadow."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for block in list(target.materials) + list(target.node_groups):
        block.use_fake_user = True
    material = bpy.data.materials["M_actor_stand_hair_01"]
    body = triangles(BODY, 2, material)
    body.modifiers.new("Weld", "WELD")
    for obj in (strip(HAIR, True, material), body, tilted(triangles(FACE, 1, material)), triangles(SHADOW, 1, material)):
        bpy.context.scene.collection.objects.link(obj)
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)


def character():
    """The FBX setup's character: joined vertices with the FBX's custom normals, Animate's outline on every mesh, and a
    cloth the file has under another name."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    material = x11.append_ake(["hair_01"])[0]
    material.name = "M_actor_stand_hair_01.001"
    meshes = {HAIR: strip(HAIR, False, material), BODY: triangles(BODY, 2, material),
              FACE: triangles(FACE, 2, material), SHADOW: triangles(SHADOW, 1, material),
              CLOTH: strip(CLOTH, False, material)}
    outline = bpy.data.node_groups.new("Outlines", "GeometryNodeTree")
    outline.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    outline.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    outline.links.new(outline.nodes.new("NodeGroupInput").outputs[0], outline.nodes.new("NodeGroupOutput").inputs[0])
    for obj in meshes.values():
        tilted(obj)
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        obj.modifiers.new("Outlines", "NODES").node_group = outline
        bpy.context.scene.collection.objects.link(obj)
    return rig, meshes


def ours(obj):
    return [m for m in obj.modifiers if m.type == "NODES" and m.node_group and m.node_group.get(notables_normals.TAG)]


def evaluated(obj):
    """(vertices, has custom normals, corner normals rounded) of the mesh before its outline."""
    outline = obj.modifiers["Outlines"]
    outline.show_viewport = False
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mesh = obj.evaluated_get(graph).data
    found = (len(mesh.vertices), mesh.attributes.get("custom_normal") is not None,
             {tuple(round(v, 3) for v in n.vector) for n in mesh.corner_normals})
    outline.show_viewport = True
    return found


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

    normals = notables_shader._read_scene(str(tt_file)).get("normals") or {}
    flags = {key: {k: v for k, v in found.items() if k in ("custom", "weld")} for key, found in normals.items()}
    check("X-29 reading the file: custom normals and weld per mesh",
          flags.get(HAIR) == {"custom": False, "weld": False} and flags.get(BODY) == {"custom": False, "weld": True}
          and flags.get(FACE) == {"custom": True, "weld": False}
          and flags.get(SHADOW) == {"custom": False, "weld": False}, normals)
    plan = notables_normals.wanted([HAIR, BODY, FACE, SHADOW, CLOTH, None], normals)
    check("X-29 the plan: the file's meshes without custom normals (split unless welded), a mesh the file joined into "
          "another, not the face", plan == {HAIR: True, BODY: False, SHADOW: True, CLOTH: True}, plan)
    other = notables_normals.wanted(["S_actor_other_hair_01_lod0", "S_actor_other_body_01_lod0"], normals)
    check("X-29 another character with this file keeps its normals", other == {}, other)

    rig, meshes = character()
    hair = meshes[HAIR]
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    notables_shader.remember_file(str(tt_file))
    message = switch(scene, rig, "NOTABLES")
    check("X-29 Apply switches to NoTables and says how many meshes take the file's normals",
          rig.get(shader_choice.APPLIED) == "NOTABLES" and "file normals on 4 meshes" in message, message)
    names = [m.name for m in hair.modifiers]
    check("X-29 the hair's modifier sits right before its outline",
          notables_normals.MODIFIER in names and names.index(notables_normals.MODIFIER) == names.index("Outlines") - 1,
          names)
    verts, custom, corner = evaluated(hair)
    check("X-29 the hair comes apart at the UV seam and the sharp edge (8 vertices to 12)", verts == 12, verts)
    check("X-29 ... and is shaded with Blender's own normals, not the FBX's", not custom and corner == {(0, 0, 1)},
          (custom, corner))
    check("X-29 the hair mesh itself keeps its custom normals", hair.data.has_custom_normals)
    body = meshes[BODY]
    split = [get_modifier_property(m, notables_normals.split_input(m)) for m in ours(body)]
    check("X-29 the welded body: the file's normals without a split", split == [False] and evaluated(body)[:2] == (4, False)
          and body.data.attributes.get(notables_outline.SPLIT) is None, (split, evaluated(body)[:2]))
    check("X-29 the face (custom normals in the file) is left alone", not ours(meshes[FACE])
          and evaluated(meshes[FACE])[1], [m.name for m in meshes[FACE].modifiers])
    check("X-29 the cloth the file joined into another: split, own normals", evaluated(meshes[CLOTH])[:2] == (12, False),
          evaluated(meshes[CLOTH])[:2])
    groups = [g.name for g in bpy.data.node_groups if g.get(notables_normals.TAG)]
    check("X-29 one group for all meshes", groups == [notables_normals.GROUP], groups)

    message = switch(scene, rig, "BUILT_IN")
    check("X-29 back to AKE: no modifier, no group, no split mark, the FBX's normals again",
          not [o for o in meshes.values() if ours(o) or o.data.attributes.get(notables_outline.SPLIT) is not None]
          and not [g for g in bpy.data.node_groups if g.get(notables_normals.TAG)]
          and evaluated(hair)[:2] == (8, True) and hair.data.has_custom_normals, message)

    for key in ("NOTABLES", "BUILT_IN", "NOTABLES"):
        switch(scene, rig, key)
    check("X-29 Apply again: one group, one modifier a mesh",
          len([g for g in bpy.data.node_groups if g.get(notables_normals.TAG)]) == 1
          and all(len(ours(meshes[key])) == 1 for key in (HAIR, BODY, SHADOW, CLOTH)))

    ours(hair)[0].name = "My normals"       # renamed after Apply
    switch(scene, rig, "BUILT_IN")
    check("X-29 back to AKE finds a renamed modifier by its group", not ours(hair) and evaluated(hair)[:2] == (8, True),
          [m.name for m in hair.modifiers])

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
