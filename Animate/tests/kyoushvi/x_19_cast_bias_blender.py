# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-19: Cast Shadows with Goo Engine's 5 cm bias (6 Dec 2026). Spec: docs/kyoushvi/specs/X-19.md.

Goo shifts the receiving point 5 cm towards the Sun before it reads the shadow: a fringe less than 5 cm over the face
casts nothing. X-15's Sun shadowed it. Now a second Sun (diffuse only) is blocked by shadow proxies, copies of the
character's meshes moved 5 cm away from the light, and the first Sun keeps the real meshes for the specular.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_19_cast_bias_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from setup_wizard.kyoushvi import cast_shadow, goo_standins  # noqa: E402

KEY = "x19 rig"
FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def done():
    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


def plate(scene, name, x0, x1, z):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x0, -0.9, z), (x1, -0.9, z), (x1, 0.9, z), (x0, 0.9, z)], [], [(0, 1, 2, 3)])
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


def build():
    """A floor lit from straight above, a fringe 3 cm over its left half and one 7 cm over its right half, a camera
    looking down. The fringes are the character's too (hair over the face) but hidden from the camera."""
    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    floor = plate(scene, "x19 floor", -1.0, 1.0, 0.0)
    toward = floor.data.attributes.new("LightDirection", "FLOAT_VECTOR", "POINT")   # as AKE's Light modifier
    for item in toward.data:
        item.vector = (0.0, 0.0, 1.0)
    material = bpy.data.materials.new("x19 cast shadows only")
    tree = material.node_tree
    for node in list(tree.nodes):
        tree.nodes.remove(node)
    info = tree.nodes.new("ShaderNodeGroup")
    info.node_tree = goo_standins.shader_info_group()
    glow = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(info.outputs["Cast Shadows"], glow.inputs["Strength"])
    tree.links.new(glow.outputs[0], out.inputs["Surface"])
    floor.data.materials.append(material)
    near = plate(scene, "x19 near fringe", -0.9, -0.1, 0.03)
    far = plate(scene, "x19 far fringe", 0.1, 0.9, 0.07)
    for fringe in (near, far):
        fringe.visible_camera = False

    lc = bpy.data.objects.new("LC", None)
    lf = bpy.data.objects.new("LF", None)
    lc.location = (0.0, 0.0, 6.0)
    scene.collection.objects.link(lc)
    scene.collection.objects.link(lf)
    camera = bpy.data.objects.new("x19 camera", bpy.data.cameras.new("x19 camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 2.4
    camera.location = (0.0, 0.0, 5.0)              # looking down -Z
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("x19 world")
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = 0.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = 64
    scene.view_settings.view_transform = "Standard"
    return scene, floor, near, far, lc, lf


def lamp(scene, name, blockers=None):
    data = bpy.data.lights.new(name, "POINT")
    data.energy = 0.0                              # a lamp of the user's: here only its light linking counts
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.light_linking.blocker_collection = blockers
    return obj


def states(collection):
    return {item.name: link.light_linking.link_state
            for item, link in zip(collection.objects, collection.collection_objects)}


def render(scene):
    """(left, right): the mean of a 3 x 3 patch under the near fringe and under the far one."""
    scene.render.filepath = os.path.join(tempfile.gettempdir(), "x19_eevee.png")
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = list(image.pixels)
    size = image.size[0]
    bpy.data.images.remove(image)

    def patch(cx, cy):
        values = [sum(pixels[(y * size + x) * 4:(y * size + x) * 4 + 3]) / 3.0
                  for y in range(cy - 1, cy + 2) for x in range(cx - 1, cx + 2)]
        return sum(values) / len(values)
    return patch(19, 32), patch(45, 32)            # x = -/+0.5, y = 0


def shifted(scene, proxy, source):
    """How far the proxy's first vertex sits from its mesh's, in world space."""
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mine = proxy.evaluated_get(graph)
    theirs = source.evaluated_get(graph)
    if len(mine.data.vertices) != len(theirs.data.vertices) or not mine.data.vertices:
        return None
    return mine.matrix_world @ mine.data.vertices[0].co - theirs.matrix_world @ theirs.data.vertices[0].co


def main():
    scene, floor, near, far, lc, lf = build()
    meshes = [floor, near, far]
    user = lamp(scene, "x19 user lamp")
    own_blockers = bpy.data.collections.new("x19 own blockers")
    own = lamp(scene, "x19 own lamp", own_blockers)

    sun = cast_shadow.attach_to(scene, KEY, lc, lf, meshes)
    cast = cast_shadow.members(bpy.data.objects, KEY, cast_shadow.CAST)
    proxies = cast_shadow.members(bpy.data.objects, KEY, cast_shadow.PROXY)
    check("X-19 attach adds a second Sun", len(cast) == 1 and cast[0].type == "LIGHT" and cast[0].data.type == "SUN",
          cast)
    check("X-19 attach adds one shadow proxy per mesh",
          sorted(cast_shadow.proxy_source(p).name for p in proxies if cast_shadow.proxy_source(p)) ==
          sorted(m.name for m in meshes), [p.name for p in proxies])
    if sun is None or len(cast) != 1 or len(proxies) != len(meshes):
        done()
    cast = cast[0]
    check("X-19 the first Sun lights no diffuse, the specular as before",
          sun.data.diffuse_factor == 0.0 and sun.data.specular_factor == 1.0,
          (sun.data.diffuse_factor, sun.data.specular_factor))
    check("X-19 the second Sun lights only the diffuse",
          cast.data.diffuse_factor == 1.0 and cast.data.specular_factor == 0.0
          and cast.data.transmission_factor == 0.0 and cast.data.volume_factor == 0.0)
    check("X-19 the second Sun is the first's twin (energy, width, filter, LC towards LF, receivers)",
          cast.data.energy == sun.data.energy and abs(cast.data.angle - cast_shadow.SUN_ANGLE) < 1e-6
          and cast.data.shadow_filter_radius == cast_shadow.SUN_FILTER and cast.name in scene.objects
          and {c.type: c.target for c in cast.constraints} == {"COPY_LOCATION": lc, "DAMPED_TRACK": lf}
          and cast.light_linking.receiver_collection == sun.light_linking.receiver_collection)
    check("X-19 the second Sun is left out of the XIYAG bridge like the first", cast.get(cast_shadow.FLAG) == KEY)
    blockers = cast.light_linking.blocker_collection
    check("X-19 the character's own meshes do not block the second Sun (the proxies and the rest do)",
          blockers is not None and states(blockers) == {m.name: "EXCLUDE" for m in meshes},
          blockers and states(blockers))
    shared = sun.light_linking.blocker_collection
    check("X-19 the proxies do not block the first Sun (the real meshes do)",
          shared is not None and states(shared) == {p.name: "EXCLUDE" for p in proxies}, shared and states(shared))
    flags = [(p.visible_camera, p.visible_diffuse, p.visible_glossy, p.visible_transmission,
              p.visible_volume_scatter, p.visible_shadow) for p in proxies]
    check("X-19 a proxy only casts shadows", set(flags) == {(False, False, False, False, False, True)}, flags)
    check("X-19 the proxies are in the scene and not lit by the Suns",
          all(p.name in scene.objects for p in proxies)
          and not set(proxies) & set(sun.light_linking.receiver_collection.objects))
    check("X-19 a lamp of the user's without blockers leaves the proxies out too",
          user.light_linking.blocker_collection == shared, user.light_linking.blocker_collection)
    check("X-19 a lamp with its own blocker collection is not touched",
          own.light_linking.blocker_collection == own_blockers and not own_blockers.objects)

    proxy = {cast_shadow.proxy_source(p): p for p in proxies}
    offset = shifted(scene, proxy[floor], floor)
    check("X-19 a proxy sits 5 cm under its mesh when the Sun shines straight down",
          offset is not None and (offset - Vector((0.0, 0.0, -0.05))).length < 1e-4, offset)
    lc.location = (6.0, 0.0, 6.0)
    offset = shifted(scene, proxy[floor], floor)
    away = Vector((-1.0, 0.0, -1.0)).normalized() * 0.05
    check("X-19 the proxy follows the Light (5 cm away from it)",
          offset is not None and (offset - away).length < 1e-4, offset)
    lc.location = (0.0, 0.0, 6.0)
    near.hide_render = True
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    check("X-19 a mesh hidden from the render hides its proxy too",
          proxy[near].evaluated_get(graph).hide_render, proxy[near].evaluated_get(graph).hide_render)
    near.hide_render = False

    again = cast_shadow.attach_to(scene, KEY, lc, lf, meshes)
    check("X-19 a second attach keeps two Suns and one proxy per mesh",
          again == sun and len(cast_shadow.members(bpy.data.objects, KEY, cast_shadow.CAST)) == 1
          and len(cast_shadow.members(bpy.data.objects, KEY, cast_shadow.PROXY)) == len(meshes))

    left, right = render(scene)
    check("X-19 EEVEE: a fringe 3 cm over the face casts no shadow, as in Goo", left > 0.75, round(left, 3))
    check("X-19 EEVEE: a fringe 7 cm over it does", right < 0.25, round(right, 3))

    cast_shadow.detach_from(scene, KEY, meshes)
    check("X-19 detach removes both Suns, the proxies and every collection",
          not [o for o in bpy.data.objects if o.get(cast_shadow.FLAG)]
          and not [c for c in bpy.data.collections if c.get(cast_shadow.FLAG) or c.get(cast_shadow.SHARED)])
    check("X-19 detach removes the proxies' meshes and node group",
          not [m for m in bpy.data.meshes if m.get(cast_shadow.FLAG)]
          and cast_shadow.PROXY_GROUP not in bpy.data.node_groups)
    check("X-19 detach gives the user's lamp its empty blockers back",
          user.light_linking.blocker_collection is None and cast_shadow.LAMP_KEY not in user)
    check("X-19 the lamp with its own blockers keeps them", own.light_linking.blocker_collection == own_blockers)
    done()


main()
