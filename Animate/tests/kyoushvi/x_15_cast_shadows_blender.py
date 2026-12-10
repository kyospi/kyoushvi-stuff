# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-15: NoTables' cast shadows as in Goo Engine, in EEVEE (Kyoushvi 5 Dec 2026, "Merge, lalu bayangan").
Spec: docs/kyoushvi/specs/X-15.md.

Goo's 'Shader Info' Cast Shadows is 0 where another thing shadows the surface. X-13 gave a constant 1. Now the
stand-in reads a Sun that follows the Light empty (LC towards LF) and lights only the character, through Shader to
RGB, on meshes that carry `ky_cast_shadows`; elsewhere, and in Cycles, it stays 1.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_15_cast_shadows_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from setup_wizard.kyoushvi import cast_shadow, goo_standins  # noqa: E402

AKE = REPO / "setup_wizard" / "shaders" / "ake" / "AKE.blend"
GROUPS = ("Arknights: Endfield_PBRToonBase", "Arknights: Endfield_PBRToonBaseFace",
          "Arknights: Endfield_PBRToonBaseHair", "Arknights: Endfield_PBRToon_irisBase")
FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def kinds(group):
    return {n.type for n in group.nodes}


def attributes(group):
    return {(n.attribute_type, n.attribute_name) for n in group.nodes if n.type == "ATTRIBUTE"}


def old_group():
    """A version 1 'AKE Shader Info (Blender)' as X-13 built it: Cast Shadows a constant 1."""
    group = bpy.data.node_groups.new(goo_standins.SHADER_INFO, "ShaderNodeTree")
    group[goo_standins.FLAG] = goo_standins.SHADER_INFO
    face = group.interface
    face.new_socket("Cast Shadows", in_out="OUTPUT", socket_type="NodeSocketFloat")
    face.new_socket("Ambient Lighting", in_out="OUTPUT", socket_type="NodeSocketColor")
    out = group.nodes.new("NodeGroupOutput")
    cast = group.nodes.new("ShaderNodeValue")
    cast.outputs[0].default_value = 1.0
    group.links.new(cast.outputs[0], out.inputs["Cast Shadows"])
    return group


def build_scene():
    """A sphere lit from straight above, a plate over its left half, a camera in front. Returns (scene, sphere,
    plate, lc, lf)."""
    scene = bpy.data.scenes.new("x15")
    import bmesh
    mesh = bpy.data.meshes.new("x15 sphere")
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=64, v_segments=32, radius=1.0)
    shape.to_mesh(mesh)
    shape.free()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    toward = mesh.attributes.new("LightDirection", "FLOAT_VECTOR", "POINT")   # as AKE's Light modifier writes it
    for item in toward.data:
        item.vector = (0.0, 0.0, 1.0)
    material = bpy.data.materials.new("x15 cast shadows only")
    tree = material.node_tree
    for node in list(tree.nodes):
        tree.nodes.remove(node)
    info = tree.nodes.new("ShaderNodeGroup")
    info.node_tree = goo_standins.shader_info_group()
    glow = tree.nodes.new("ShaderNodeEmission")
    glow.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(info.outputs["Cast Shadows"], glow.inputs["Strength"])
    tree.links.new(glow.outputs[0], out.inputs["Surface"])
    mesh.materials.append(material)
    sphere = bpy.data.objects.new("x15 sphere", mesh)
    scene.collection.objects.link(sphere)

    plate = bpy.data.objects.new("x15 plate", bpy.data.meshes.new("x15 plate"))
    plate.data.from_pydata([(-2.0, -2.0, 0.0), (0.0, -2.0, 0.0), (0.0, 2.0, 0.0), (-2.0, 2.0, 0.0)], [],
                           [(0, 1, 2, 3)])
    plate.location = (0.0, 0.0, 1.1)        # close above: the half shadow stays narrow
    scene.collection.objects.link(plate)

    lc = bpy.data.objects.new("LC", None)
    lf = bpy.data.objects.new("LF", None)
    lc.location, lf.location = (0.0, 0.0, 6.0), (0.0, 0.0, 0.0)
    scene.collection.objects.link(lc)
    scene.collection.objects.link(lf)

    camera = bpy.data.objects.new("x15 camera", bpy.data.cameras.new("x15 camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 2.4
    camera.location, camera.rotation_euler = (0.0, -6.0, 0.0), (math.pi / 2, 0.0, 0.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("x15 world")
    scene.render.resolution_x = scene.render.resolution_y = 64
    scene.view_settings.view_transform = "Standard"
    return scene, sphere, plate, lc, lf


def render(scene, engine, world=0.0, tag=""):
    """(shadowed, lit): the mean of a 3 x 3 patch at the top left (under the plate) and the top right."""
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = world
    scene.render.engine = engine
    if engine == "CYCLES":
        scene.cycles.samples = 8
    scene.render.filepath = os.path.join(tempfile.gettempdir(), "x15_%s%s.png" % (engine.lower(), tag))
    bpy.ops.render.render(write_still=True, scene=scene.name)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = list(image.pixels)
    size = image.size[0]
    bpy.data.images.remove(image)

    def patch(cx, cy):
        values = [sum(pixels[(y * size + x) * 4:(y * size + x) * 4 + 3]) / 3.0
                  for y in range(cy - 1, cy + 2) for x in range(cx - 1, cx + 2)]
        return sum(values) / len(values)
    # x = -/+0.5, z = 0.7 on the sphere's front: pixel 32 -/+ 13, row 32 + 19 (rows count up from the bottom)
    return patch(19, 51), patch(45, 51)


def main():
    old = old_group()
    goo_standins.shader_info_group()
    check("X-15 an X-13 stand-in (version 1) is rebuilt in place",
          bpy.data.node_groups.get(goo_standins.SHADER_INFO) is old and "SHADERTORGB" in kinds(old)
          and old.get(goo_standins.VERSION_KEY) == goo_standins.VERSION, sorted(kinds(old)))

    with bpy.data.libraries.load(str(AKE), link=False) as (src, dst):
        dst.node_groups = [n for n in src.node_groups if n in GROUPS]
    goo_standins.sync()
    group = goo_standins.shader_info_group()
    for name in GROUPS:
        tree = bpy.data.node_groups[name]
        sources = {l.from_node.node_tree.name for l in tree.links
                   if l.from_socket.name == "Cast Shadows" and l.from_node.type == "GROUP"}
        check("X-15 %s: Cast Shadows comes from the stand-in" % name, sources == {goo_standins.SHADER_INFO}, sources)
    check("X-15 the stand-in reads the Sun through Shader to RGB", "SHADERTORGB" in kinds(group), kinds(group))
    check("X-15 the stand-in reads LightDirection and the mesh's ky_cast_shadows",
          {("GEOMETRY", "LightDirection"), ("OBJECT", cast_shadow.MESH_FLAG)} <= attributes(group), attributes(group))
    counts = {name: len(bpy.data.node_groups[name].nodes) for name in GROUPS}
    size = len(group.nodes)
    goo_standins.sync()
    check("X-15 a second sync changes nothing",
          counts == {name: len(bpy.data.node_groups[name].nodes) for name in GROUPS} and size == len(group.nodes))

    scene, sphere, plate, lc, lf = build_scene()
    sun = cast_shadow.attach_to(scene, "x15 rig", lc, lf, [sphere])
    check("X-15 attach adds one Sun", sun is not None and sun.type == "LIGHT" and sun.data.type == "SUN", sun)
    check("X-15 the Sun has NoTables' own width (sharp since B-45)",
          sun is not None and abs(sun.data.angle - cast_shadow.SUN_ANGLE) < 1e-4, sun and sun.data.angle)
    if sun is None:
        print("RESULT %d failed" % len(FAILED))
        sys.exit(1)
    targets = {c.type: c.target for c in sun.constraints}
    check("X-15 the Sun sits on LC and looks at LF", targets == {"COPY_LOCATION": lc, "DAMPED_TRACK": lf}, targets)
    receivers = sun.light_linking.receiver_collection
    check("X-15 the Sun lights only the character's meshes",
          receivers is not None and set(receivers.objects) == {sphere}, receivers and list(receivers.objects))
    blockers = sun.light_linking.blocker_collection        # X-19: all but the shadow proxies, which are left out
    check("X-15 everything but the shadow proxies may cast a shadow",
          blockers is not None and blockers.get(cast_shadow.SHARED)
          and all(o.get(cast_shadow.ROLE) == cast_shadow.PROXY for o in blockers.objects))
    check("X-15 the character's meshes carry ky_cast_shadows", sphere.get(cast_shadow.MESH_FLAG) == 1)
    again = cast_shadow.attach_to(scene, "x15 rig", lc, lf, [sphere])
    check("X-15 a second attach keeps one Sun",
          again == sun and len(cast_shadow.members(scene.objects, "x15 rig")) == 1)

    shadowed, lit = render(scene, "BLENDER_EEVEE")
    check("X-15 EEVEE: the plate's shadow is dark, the open side light", shadowed < 0.25 and lit > 0.75,
          (round(shadowed, 3), round(lit, 3)))
    shadowed, lit = render(scene, "BLENDER_EEVEE", world=1.0, tag="_world")
    check("X-15 EEVEE with a bright world: still a shadow (the world barely counts)", shadowed < 0.25 and lit > 0.75,
          (round(shadowed, 3), round(lit, 3)))
    shadowed, lit = render(scene, "CYCLES")
    check("X-15 Cycles: no cast shadows (no Shader to RGB there), as X-13", shadowed > 0.75 and lit > 0.75,
          (round(shadowed, 3), round(lit, 3)))
    del sphere[cast_shadow.MESH_FLAG]
    shadowed, lit = render(scene, "BLENDER_EEVEE", tag="_off")
    check("X-15 a mesh without ky_cast_shadows stays as X-13 (Cast Shadows 1)", shadowed > 0.75 and lit > 0.75,
          (round(shadowed, 3), round(lit, 3)))
    sphere[cast_shadow.MESH_FLAG] = 1

    cast_shadow.detach_from(scene, "x15 rig", [sphere])
    check("X-15 detach removes the Sun, its receivers and the mesh flag",
          not [o for o in bpy.data.objects if o.get(cast_shadow.FLAG)]
          and not [c for c in bpy.data.collections if c.get(cast_shadow.FLAG)]
          and cast_shadow.MESH_FLAG not in sphere)

    rig = bpy.data.objects.new("x15 lonely rig", bpy.data.armatures.new("x15 lonely rig"))
    scene.collection.objects.link(rig)
    check("X-15 a character without a Light empty gets no Sun", cast_shadow.attach(scene, rig) is None)

    # a character as the setup leaves it: rig, mesh on the rig, the Light empty with LC and LF, in one collection of
    # the context's scene (the switch's update reads context.scene)
    from setup_wizard.kyoushvi import shader_choice
    scene = bpy.context.scene
    cast_shadow.register_props()
    home = bpy.data.collections.new("x15 character")
    scene.collection.children.link(home)
    rig = bpy.data.objects.new("x15 rig", bpy.data.armatures.new("x15 rig"))
    home.objects.link(rig)
    sphere.modifiers.new("Armature", "ARMATURE").object = rig
    home.objects.link(sphere)
    light = bpy.data.objects.new("Light", None)
    home.objects.link(light)
    lc.parent = lf.parent = light
    rig[shader_choice.APPLIED] = cast_shadow.NOTABLES
    sun = cast_shadow.sync(scene, rig)
    check("X-15 NoTables with Cast shadows on: the character gets its Sun", sun is not None and cast_shadow.has_sun(rig)
          and sphere.get(cast_shadow.MESH_FLAG) == 1, sun)
    rig.ky_cast_shadows = False             # the switch's update runs sync
    check("X-15 Cast shadows off removes the Sun", not cast_shadow.has_sun(rig) and cast_shadow.MESH_FLAG not in sphere)
    rig.ky_cast_shadows = True
    check("X-15 Cast shadows on again brings it back", cast_shadow.has_sun(rig))
    rig[shader_choice.APPLIED] = "BUILT_IN"
    cast_shadow.sync(scene, rig)
    check("X-15 another shader (AKE) removes the Sun", not cast_shadow.has_sun(rig)
          and cast_shadow.MESH_FLAG not in sphere)
    calls = []
    real = cast_shadow.sync
    cast_shadow.sync = lambda scene_, rig_: calls.append(rig_)
    try:
        shader_choice.switch(bpy.context, rig)
    finally:
        cast_shadow.sync = real
    check("X-15 a shader switch runs cast_shadow.sync", calls == [rig], calls)
    cast_shadow.unregister_props()
    check("X-15 unregister removes the switch", not hasattr(bpy.types.Object, cast_shadow.PROP))

    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
