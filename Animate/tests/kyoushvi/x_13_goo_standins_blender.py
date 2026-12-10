# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-13: AKE's Goo Engine parts (cast shadows, ambient light, depth rim) rebuilt with Blender's own nodes
(Kyoushvi 4 Dec 2026, "Ya, buat ulang"). Spec: docs/kyoushvi/specs/X-13.md.

In Blender 5.2 a link from a Goo node (NodeUndefined) is ignored and the socket it feeds keeps its own default, so
AKE got cast shadows of 100000 / 0.5 / (0, 0, 0), a white ambient and no depth rim. goo_standins.sync() moves those
links to Animate's stand-in groups and, when Goo Engine knows the nodes again, puts them back.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_13_goo_standins_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from setup_wizard.kyoushvi import goo_standins  # noqa: E402

AKE = REPO / "setup_wizard" / "shaders" / "ake" / "AKE.blend"
GROUPS = ("Arknights: Endfield_PBRToonBase", "Arknights: Endfield_PBRToonBaseFace",
          "Arknights: Endfield_PBRToonBaseHair", "Arknights: Endfield_PBRToon_irisBase", "DepthRim", "DepthRim.001")
FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def goo_links(tree, outputs):
    return [(l.from_socket.name, l.to_node.name, l.to_socket.identifier) for l in tree.links
            if l.from_node.bl_idname == "NodeUndefined" and l.from_socket.name in outputs]


def standin_of(tree, socket_name):
    """Names of the nodes (through reroutes) whose output feeds every socket that read `socket_name` before."""
    return {l.from_node.node_tree.name if l.from_node.type == "GROUP" else l.from_node.name
            for l in tree.links if l.from_socket.name == socket_name and l.from_node.bl_idname != "NodeUndefined"}


def sphere_render(width):
    """A black sphere seen from the front showing only the depth rim stand-in. Returns (edge, centre)."""
    scene = bpy.data.scenes.new("x13 render %s" % width)
    mesh = bpy.data.meshes.new("x13 sphere")
    import bmesh
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=48, v_segments=24, radius=1.0)
    shape.to_mesh(mesh)
    shape.free()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    material = bpy.data.materials.new("x13 rim only")
    tree = material.node_tree
    for node in list(tree.nodes):
        tree.nodes.remove(node)
    rim = tree.nodes.new("ShaderNodeGroup")
    rim.node_tree = goo_standins.depth_rim_group()
    rim.inputs["Rim_width_X"].default_value = rim.inputs["Rim_width_Y"].default_value = width
    glow = tree.nodes.new("ShaderNodeEmission")
    clamp = tree.nodes.new("ShaderNodeClamp")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(rim.outputs["DepthRim"], clamp.inputs["Value"])
    tree.links.new(clamp.outputs["Result"], glow.inputs["Strength"])
    tree.links.new(glow.outputs[0], out.inputs["Surface"])
    mesh.materials.append(material)
    obj = bpy.data.objects.new("x13 sphere", mesh)
    scene.collection.objects.link(obj)
    camera = bpy.data.objects.new("x13 camera", bpy.data.cameras.new("x13 camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 2.4
    camera.location, camera.rotation_euler = (0.0, -6.0, 0.0), (math.pi / 2, 0.0, 0.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("x13 black")
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = 0.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = 64
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = os.path.join(tempfile.gettempdir(), "x13_rim_%s.png" % width)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = list(image.pixels)
    size = image.size[0]

    def brightness(x0, x1, y=32):
        return max(sum(pixels[(y * size + x) * 4:(y * size + x) * 4 + 3]) / 3.0 for x in range(x0, x1))
    return max(brightness(4, 14), brightness(50, 60)), brightness(26, 38)


def main():
    with bpy.data.libraries.load(str(AKE), link=False) as (src, dst):
        dst.node_groups = [n for n in src.node_groups if n in GROUPS]
    trees = [bpy.data.node_groups[name] for name in GROUPS]
    before = {t.name: goo_links(t, ("Cast Shadows", "Ambient Lighting", "Scene Depth")) for t in trees}
    face_depth = goo_links(bpy.data.node_groups["Arknights: Endfield_PBRToonBaseFace"], ("Scene Depth",))
    check("X-13 sanity: AKE reads Cast Shadows, Ambient Lighting and Scene Depth from Goo nodes",
          all(before.values()) and face_depth, {k: len(v) for k, v in before.items()})

    goo_standins.sync()
    for tree in trees:
        left = goo_links(tree, ("Cast Shadows", "Ambient Lighting"))
        check("X-13 %s: no Cast Shadows / Ambient Lighting link from a Goo node" % tree.name, not left, left)
    for name in GROUPS[:4]:
        tree = bpy.data.node_groups[name]
        check("X-13 %s: Cast Shadows comes from the stand-in" % name,
              standin_of(tree, "Cast Shadows") == {goo_standins.SHADER_INFO}, standin_of(tree, "Cast Shadows"))
    for name in GROUPS[:3]:
        tree = bpy.data.node_groups[name]
        check("X-13 %s: Ambient Lighting comes from the stand-in" % name,
              standin_of(tree, "Ambient Lighting") == {goo_standins.SHADER_INFO}, standin_of(tree, "Ambient Lighting"))
    for name in GROUPS[4:]:
        tree = bpy.data.node_groups[name]
        out = next(n for n in tree.nodes if n.type == "GROUP_OUTPUT")
        source = out.inputs[0].links[0].from_node if out.inputs[0].links else None
        check("X-13 %s: the group output comes from the depth rim stand-in" % name,
              source is not None and source.type == "GROUP" and source.node_tree.name == goo_standins.DEPTH_RIM,
              source)
    check("X-13 Face's Screenspace Info (hair shadow) is left as it was",
          goo_links(bpy.data.node_groups["Arknights: Endfield_PBRToonBaseFace"], ("Scene Depth",)) == face_depth)
    check("X-13 the Goo nodes stay in the groups (for Goo Engine)",
          all(any(n.bl_idname == "NodeUndefined" for n in t.nodes) for t in trees))
    stand_ins = goo_standins.shader_info_group(), goo_standins.depth_rim_group()
    check("X-13 the stand-ins use only nodes this Blender knows",
          not any(n.bl_idname == "NodeUndefined" for g in stand_ins for n in g.nodes))
    # X-15: the Shader Info stand-in reads the shadow Sun through Shader to RGB (EEVEE; 1 in Cycles)
    check("X-13 the depth rim stand-in has no Shader to RGB (EEVEE and Cycles alike)",
          not any(n.bl_idname == "ShaderNodeShaderToRGB" for n in stand_ins[1].nodes))

    counts = {t.name: len(t.nodes) for t in trees}
    goo_standins.sync()
    check("X-13 a second sync changes nothing", counts == {t.name: len(t.nodes) for t in trees})

    edge, centre = sphere_render(0.5)
    check("X-13 render: the depth rim stand-in lights the silhouette, not the middle", edge > 0.5 and centre < 0.1,
          (round(edge, 3), round(centre, 3)))
    edge, centre = sphere_render(0.0)
    check("X-13 render: rim width 0 gives no rim", edge < 0.1 and centre < 0.1, (round(edge, 3), round(centre, 3)))

    known = goo_standins.is_goo_known
    goo_standins.is_goo_known = lambda node: True       # as in Goo Engine, where the nodes exist
    goo_standins.sync()
    goo_standins.is_goo_known = known
    after = {t.name: goo_links(t, ("Cast Shadows", "Ambient Lighting", "Scene Depth")) for t in trees}
    check("X-13 in Goo Engine the original links come back",
          {k: sorted(v) for k, v in after.items()} == {k: sorted(v) for k, v in before.items()},
          {k: (len(before[k]), len(after[k])) for k in after})
    check("X-13 in Goo Engine the stand-ins are removed",
          not any(n.type == "GROUP" and n.node_tree and n.node_tree.name in (goo_standins.SHADER_INFO,
                                                                            goo_standins.DEPTH_RIM)
                  for t in trees for n in t.nodes))
    check("X-13 in Goo Engine the helper Group Input nodes go too",
          not any(n.get(goo_standins.HELPER) for t in trees for n in t.nodes))

    from setup_wizard.kyoushvi import shader_choice
    calls = []
    real = goo_standins.sync
    goo_standins.sync = lambda: calls.append(1) or 0
    rig = bpy.data.objects.new("x13 rig", bpy.data.armatures.new("x13 rig"))
    bpy.context.scene.collection.objects.link(rig)
    try:
        shader_choice.switch(bpy.context, rig)
        check("X-13 a shader switch runs sync", len(calls) == 1, calls)
        shader_choice.after_setup_rigs(bpy.context, bpy.context.scene, [])
        check("X-13 the end of a setup runs sync", len(calls) == 2, calls)
    finally:
        goo_standins.sync = real

    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
