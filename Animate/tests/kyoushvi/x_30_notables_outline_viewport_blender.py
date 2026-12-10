# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-30: NoTables shows an outline only in renders where the file does (Tangtang file by its author; Kyoushvi 8 Dec
2026: "lanjut saja sampai jam 5").

The Tangtang file switches the outline of its body, cloth and face off in the viewport (on in renders); only the hair
and fur draw theirs in the viewport. Animate's outline drew lines along every piece of cloth that Goo's viewport does
not have. Apply switches the outline of those meshes off in the viewport (a mesh the file joined into another follows
its family); back to AKE switches it on again. Measured on Tangtang (8 Dec 2026, face camera): cloth 4.31 to 3.53,
character 1.76 to 1.43. Spec: docs/kyoushvi/specs/X-30.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_30_notables_outline_viewport_blender.py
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

from setup_wizard.kyoushvi import notables_outline, notables_shader, shader_choice  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402
from setup_wizard.utils.modifier_utils import set_modifier_property  # noqa: E402

if not hasattr(notables_outline, "viewport_off"):
    check("X-30 notables_outline.viewport_off exists", False)
    finish()

FILE_GROUP = "Tangtang Outlines"
WIDTH, MATERIAL = "描边宽度", "描边材质"
STAND = "S_actor_stand_%s_lod0"
HAIR, CLOTH1, CLOTH2, CLOTH3, CLOTH4, BODY, PROP = (STAND % name for name in (
    "hair_01", "cloth_01", "cloth_02", "cloth_03", "cloth_04", "body_01", "prop_01"))


def shell_group(name):
    """An outline group of AKE's shape: the mesh plus a copy pushed out along the normal, in the outline material."""
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    face = group.interface
    face.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    face.new_socket(WIDTH, in_out="INPUT", socket_type="NodeSocketFloat")
    face.new_socket(MATERIAL, in_out="INPUT", socket_type="NodeSocketMaterial")
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = group.nodes, group.links
    given, out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    normal, scale = nodes.new("GeometryNodeInputNormal"), nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    move, paint = nodes.new("GeometryNodeSetPosition"), nodes.new("GeometryNodeSetMaterial")
    join = nodes.new("GeometryNodeJoinGeometry")
    links.new(normal.outputs["Normal"], scale.inputs[0])
    links.new(given.outputs[WIDTH], scale.inputs["Scale"])
    links.new(given.outputs[0], move.inputs["Geometry"])
    links.new(scale.outputs["Vector"], move.inputs["Offset"])
    links.new(move.outputs[0], paint.inputs["Geometry"])
    links.new(given.outputs[MATERIAL], paint.inputs["Material"])
    links.new(paint.outputs[0], join.inputs[0])
    links.new(given.outputs[0], join.inputs[0])
    links.new(join.outputs[0], out.inputs[0])
    return group


def put_outline(obj, group, material, viewport=True):
    modifier = obj.modifiers.new("Outlines", "NODES")
    modifier.node_group = group
    set_modifier_property(modifier, group.interface.items_tree[WIDTH].identifier, 0.001)
    set_modifier_property(modifier, group.interface.items_tree[MATERIAL].identifier, material)
    modifier.show_viewport = viewport
    return modifier


def triangles(name, count, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(i, i % 2, 0) for i in range(count + 2)], [], [(i, i + 1, i + 2) for i in range(count)])
    mesh.uv_layers.new(name="UV0")
    mesh.materials.append(material)
    return bpy.data.objects.new(name, mesh)


def build(path):
    """X-11's stand-in file plus a scene: the hair's outline on in the viewport, the cloth's and body's only in
    renders (as Tangtang's)."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for block in list(target.materials) + list(target.node_groups):
        block.use_fake_user = True
    material = bpy.data.materials["M_actor_stand_hair_01"]
    group, stroke = shell_group(FILE_GROUP), bpy.data.materials.new("PLK_hair_outline")
    for name, count, viewport in ((HAIR, 2, True), (CLOTH1, 3, False), (CLOTH2, 3, False), (BODY, 2, False)):
        obj = triangles(name, count, material)
        bpy.context.scene.collection.objects.link(obj)
        put_outline(obj, group, stroke, viewport)
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)


def character():
    """The FBX setup's character, Animate's outline on every mesh: the hair as the file's, the cloth and body edited
    by the file's author, cloth_03 the file joined into another cloth, a prop the file has no family for, cloth_02's
    outline switched by a driver, cloth_04's outline switched off by the user."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    material = x11.append_ake(["hair_01"])[0]
    material.name = "M_actor_stand_hair_01.001"
    group, stroke = shell_group("Outlines"), bpy.data.materials.new("Dots Stroke")
    meshes = {}
    for name, count in ((HAIR, 2), (CLOTH1, 1), (CLOTH2, 1), (CLOTH3, 1), (CLOTH4, 1), (BODY, 1), (PROP, 1)):
        obj = triangles(name, count, material)
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
        put_outline(obj, group, stroke)
        meshes[name] = obj
    meshes[CLOTH2].driver_add('modifiers["Outlines"].show_viewport').driver.expression = "1"
    meshes[CLOTH4].modifiers["Outlines"].show_viewport = meshes[CLOTH4].modifiers["Outlines"].show_render = False
    return rig, meshes


def outline(obj):
    return next(m for m in obj.modifiers if m.type == "NODES" and "utline" in m.name)


def shown(meshes):
    """{mesh: (outline in the viewport, in renders)}."""
    return {name: (outline(obj).show_viewport, outline(obj).show_render) for name, obj in meshes.items()}


def marked(meshes):
    return sorted(name for name, obj in meshes.items() if notables_outline.VIEWPORT in obj)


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

    outlines = notables_shader._read_scene(str(tt_file)).get("outlines") or {}
    seen = {key: (spec or {}).get("viewport") for key, spec in outlines.items()}
    check("X-30 reading the file: whether each mesh's outline shows in the viewport",
          seen.get(HAIR) is True and seen.get(CLOTH1) is False and seen.get(BODY) is False, seen)
    plan = notables_outline.viewport_off([HAIR, CLOTH1, CLOTH3, BODY, PROP, None], outlines)
    check("X-30 the plan: the file's meshes drawn only in renders, and cloth_03 with its family; not the hair or the "
          "prop", plan == {CLOTH1, CLOTH3, BODY}, plan)
    other = notables_outline.viewport_off(["S_actor_other_cloth_01_lod0", "S_actor_other_body_01_lod0"], outlines)
    check("X-30 another character with this file keeps its outline in the viewport", other == set(), other)

    rig, meshes = character()
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    notables_shader.remember_file(str(tt_file))
    before = shown(meshes)
    message = switch(scene, rig, "NOTABLES")
    check("X-30 Apply says how many meshes show their outline only in renders",
          rig.get(shader_choice.APPLIED) == "NOTABLES" and "outline only in renders on 3 meshes" in message, message)
    now = shown(meshes)
    check("X-30 cloth_01, cloth_03 and the body: outline off in the viewport, on in renders",
          all(now[name] == (False, True) for name in (CLOTH1, CLOTH3, BODY)), now)
    check("X-30 the hair and the prop keep theirs in the viewport", now[HAIR][0] and now[PROP] == (True, True), now)
    check("X-30 a driven outline is left alone and named", now[CLOTH2] == (True, True)
          and "%s (a driver switches its outline)" % CLOTH2 in message, (now[CLOTH2], message))
    check("X-30 the outline the user switched off stays off, unmarked", now[CLOTH4] == (False, False)
          and marked(meshes) == sorted([CLOTH1, CLOTH3, BODY]), marked(meshes))
    saved = json.loads(meshes[BODY][notables_outline.VIEWPORT])
    check("X-30 the mesh remembers its outline modifier and how it was", saved == {"modifier": "Outlines",
                                                                                   "viewport": True}, saved)

    message = switch(scene, rig, "BUILT_IN")
    check("X-30 back to AKE: every outline as before Apply, no marks", shown(meshes) == before and not marked(meshes),
          (shown(meshes), marked(meshes), message))

    for key in ("NOTABLES", "BUILT_IN", "NOTABLES"):
        message = switch(scene, rig, key)
    check("X-30 Apply again: the same three meshes", "outline only in renders on 3 meshes" in message
          and marked(meshes) == sorted([CLOTH1, CLOTH3, BODY]), (marked(meshes), message))

    outline(meshes[CLOTH1]).name = "My outline"      # renamed after Apply
    switch(scene, rig, "BUILT_IN")
    check("X-30 back to AKE finds a renamed outline", shown(meshes)[CLOTH1] == (True, True)
          and not marked(meshes), shown(meshes))

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
