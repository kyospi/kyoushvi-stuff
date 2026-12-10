# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-45: the outline's inverted hull shadowed the body under it in the X-15 shadow Sun (a striped band on Kay's belly,
patterns on the hair), which Goo's Cast Shadows does not have; the Sun was made soft to hide it. Now the hull's
material culls its back faces for shadows while a shadow Sun needs it, and the Sun is NoTables' own (sharp).
Spec: docs/kyoushvi/BUGS.md (B-45).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b_45_hull_shadow_blender.py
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
from setup_wizard.utils.modifier_utils import set_modifier_property  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def cast_shadows_material():
    """Emission of the stand-in's Cast Shadows: white where the Sun gets through, black in a shadow."""
    material = bpy.data.materials.new("b45 cast shadows only")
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
    return material


def hull_material(name):
    material = bpy.data.materials.new(name)
    material.use_backface_culling = True
    return material


def sphere(scene, name, body):
    import bmesh
    mesh = bpy.data.meshes.new(name)
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=64, v_segments=32, radius=1.0)
    shape.to_mesh(mesh)
    shape.free()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    toward = mesh.attributes.new("LightDirection", "FLOAT_VECTOR", "POINT")    # as AKE's Light modifier writes it
    for item in toward.data:
        item.vector = (0.0, 0.0, 1.0)
    mesh.materials.append(body)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


def solidify_hull(obj, material):
    """An inverted hull as a Solidify modifier: a shell outside, normals flipped, its own material. 12 cm, far wider
    than a real outline: EEVEE's shadow bias grows with the shadow map's texels, and in a 64 pixel render it hides a
    thinner hull's shadow (measured 5 Dec 2026: 3 cm none, 6 cm 0.87, 12 cm 0.14 under the hull); in Kay's 600 x 800
    render a hull of a millimetre or less already striped the belly."""
    obj.data.materials.append(material)
    hull = obj.modifiers.new("Outline", "SOLIDIFY")
    hull.thickness = 0.12
    hull.offset = 1.0                        # grown outward, along the normals
    hull.use_flip_normals = True
    hull.use_rim = False
    hull.material_offset = 1
    return hull


def nodes_hull(obj, material, body):
    """An inverted hull as a geometry nodes modifier with Material inputs (NoTables' 'Outlines' has two: the outline
    material and the body's). Its width follows the mesh's vertex colour, 0 on Kay's belly: there the flipped copy
    lies on the body itself, as built here."""
    group = bpy.data.node_groups.new("b45 outlines", "GeometryNodeTree")
    face = group.interface
    face.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    outline = face.new_socket("Outline material", in_out="INPUT", socket_type="NodeSocketMaterial")
    own = face.new_socket("Body material", in_out="INPUT", socket_type="NodeSocketMaterial")
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    into = group.nodes.new("NodeGroupInput")
    out = group.nodes.new("NodeGroupOutput")
    paint = group.nodes.new("GeometryNodeSetMaterial")
    flip = group.nodes.new("GeometryNodeFlipFaces")
    join = group.nodes.new("GeometryNodeJoinGeometry")
    group.links.new(into.outputs[0], paint.inputs["Geometry"])
    group.links.new(into.outputs[1], paint.inputs["Material"])
    group.links.new(paint.outputs[0], flip.inputs[0])
    group.links.new(into.outputs[0], join.inputs[0])
    group.links.new(flip.outputs[0], join.inputs[0])
    group.links.new(join.outputs[0], out.inputs[0])
    modifier = obj.modifiers.new("Outlines", "NODES")
    modifier.node_group = group
    set_modifier_property(modifier, outline.identifier, material)
    set_modifier_property(modifier, own.identifier, body)
    return modifier


def build():
    scene = bpy.data.scenes.new("b45")
    lc = bpy.data.objects.new("LC", None)
    lf = bpy.data.objects.new("LF", None)
    lc.location, lf.location = (0.0, 0.0, 6.0), (0.0, 0.0, 0.0)          # the Sun shines straight down
    scene.collection.objects.link(lc)
    scene.collection.objects.link(lf)
    camera = bpy.data.objects.new("b45 camera", bpy.data.cameras.new("b45 camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 2.4
    camera.location, camera.rotation_euler = (0.0, -6.0, 0.0), (math.pi / 2, 0.0, 0.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("b45 world")
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = 0.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = 64
    scene.view_settings.view_transform = "Standard"
    return scene, lc, lf


def lit_top(scene):
    """The mean of Cast Shadows over the sphere's lit top (front view, 0.4..0.8 up, -0.3..0.3 across)."""
    scene.render.filepath = os.path.join(tempfile.gettempdir(), "b45_cast.png")
    bpy.ops.render.render(write_still=True, scene=scene.name)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = list(image.pixels)
    size = image.size[0]
    bpy.data.images.remove(image)
    values = []
    for y in range(size):
        for x in range(size):
            u = (x + 0.5) / size * 2.4 - 1.2
            v = (y + 0.5) / size * 2.4 - 1.2
            if 0.4 < v < 0.8 and abs(u) < 0.3:
                values.append(sum(pixels[(y * size + x) * 4:(y * size + x) * 4 + 3]) / 3.0)
    return sum(values) / len(values)


def main():
    goo_standins.shader_info_group()
    body = cast_shadows_material()
    scene, lc, lf = build()

    ball = sphere(scene, "b45 ball", body)
    hull = hull_material("b45 hull")
    solidify_hull(ball, hull)
    check("B-45 hull_materials finds a Solidify hull's material, not the body's",
          cast_shadow.hull_materials([ball]) == [hull], cast_shadow.hull_materials([ball]))

    sun = cast_shadow.attach_to(scene, "b45 rig", lc, lf, [ball])
    check("B-45 the Sun is NoTables' own: sharp (0.526 degrees) and filter 1",
          abs(sun.data.angle - math.radians(0.526)) < 1e-4 and abs(sun.data.shadow_filter_radius - 1.0) < 1e-6,
          (sun.data.angle, sun.data.shadow_filter_radius))
    check("B-45 attach leaves the hull out of the shadow (back faces culled), the body as it was",
          hull.use_backface_culling_shadow and not body.use_backface_culling_shadow,
          (hull.use_backface_culling_shadow, body.use_backface_culling_shadow))
    top = lit_top(scene)
    check("B-45 EEVEE: the sphere's top, facing the Sun, is lit under its own hull", top > 0.75, round(top, 3))

    other = sphere(scene, "b45 other", body)
    second = hull_material("b45 nodes hull")
    nodes_hull(other, second, body)
    check("B-45 hull_materials finds a geometry nodes hull's Material input, not the body material it also gets",
          cast_shadow.hull_materials([other]) == [second], cast_shadow.hull_materials([other]))
    cast_shadow.attach_to(scene, "b45 second", lc, lf, [other])
    cast_shadow.leave_out_hulls("b45 second", [ball])          # the first hull is now needed by two Suns
    cast_shadow.detach_from(scene, "b45 rig", [ball])
    check("B-45 detach of one Sun keeps a hull another Sun still needs",
          hull.use_backface_culling_shadow and second.use_backface_culling_shadow)
    cast_shadow.detach_from(scene, "b45 second", [other, ball])
    check("B-45 detach of the last Sun gives the hulls their shadow back and drops the mark",
          not hull.use_backface_culling_shadow and not second.use_backface_culling_shadow
          and cast_shadow.HULL_KEY not in hull and cast_shadow.HULL_KEY not in second)

    hull.use_backface_culling_shadow = True                    # set so by the user: not Animate's to undo
    cast_shadow.attach_to(scene, "b45 rig", lc, lf, [ball])
    cast_shadow.detach_from(scene, "b45 rig", [ball])
    check("B-45 a hull the user had already left out stays so after detach",
          hull.use_backface_culling_shadow and cast_shadow.HULL_KEY not in hull)

    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
