# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-41: turning the Light empty did nothing on XIYAG (Kyoushvi 4 Dec 2026, "ini bone buat control light di shader
XIYAG masih tidak berfungsi"). XIYAG's materials (the Character Material Bridge) read their main light from the
scene's Sun lamp, and AKE scenes have none, so the bridge used a fixed direction. xiyag_light.attach() adds a Sun
that follows the Light empty (from LC towards the character, as AKE's LightDirection = LC - LF) and lights nothing
itself (light linking to an empty collection); detach() takes it away again.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b41_xiyag_light_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from setup_wizard.kyoushvi import xiyag_light  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def character(scene):
    """A rig, a mesh with AKE's 'Light' modifier stand-in, and AKE's Light empty with LC / LF children."""
    collection = bpy.data.collections.new("b41 Character")
    scene.collection.children.link(collection)
    rig = bpy.data.objects.new("b41 Rig", bpy.data.armatures.new("b41 Rig"))
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    collection.objects.link(rig)
    light = bpy.data.objects.new("Light", None)
    light.location = (0.0, -2.0, 1.5)
    collection.objects.link(light)
    lc, lf = bpy.data.objects.new("LC", None), bpy.data.objects.new("LF", None)
    for empty, y in ((lc, 0.0), (lf, 1.0)):       # LF one metre behind LC: light comes from LC towards LF
        empty.parent = light
        empty.location = (0.0, y, 0.0)
        collection.objects.link(empty)
    return rig, light, lc, lf


def toward_light(lc, lf):
    bpy.context.view_layer.update()
    return (lc.matrix_world.translation - lf.matrix_world.translation).normalized()


def sun_axis(sun):
    bpy.context.view_layer.update()
    return sun.matrix_world.to_3x3().col[2].normalized()


def lit_plane(scene, sun):
    """Brightness of a white diffuse plane under the sun only (black world)."""
    mesh = bpy.data.meshes.new("b41 plane")
    mesh.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    plane = bpy.data.objects.new("b41 plane", mesh)
    scene.collection.objects.link(plane)
    camera = bpy.data.objects.new("b41 camera", bpy.data.cameras.new("b41 camera"))
    camera.location = (0.0, 0.0, 6.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("b41 black")
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = 0.0
    sun.data.energy = 3.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = 16
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = os.path.join(tempfile.gettempdir(), "b41_plane.png")
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    value = image.pixels[(8 * 16 + 8) * 4]
    bpy.data.images.remove(image)
    bpy.data.objects.remove(plane)
    return value


def main():
    scene = bpy.context.scene
    for obj in list(scene.objects):     # the factory scene's own lamp is also called "Light"
        bpy.data.objects.remove(obj)
    rig, light, lc, lf = character(scene)
    sun = xiyag_light.attach(scene, rig)
    check("B-41 a Sun lamp is added for the XIYAG bridge", sun is not None and sun.type == "LIGHT"
          and sun.data.type == "SUN" and sun.name in scene.objects, sun)
    if sun is None:
        print("RESULT %d failed" % len(FAILED))
        sys.exit(1)
    check("B-41 the Sun points as AKE's LightDirection (towards the light)",
          sun_axis(sun).dot(toward_light(lc, lf)) > 0.999, (tuple(sun_axis(sun)), tuple(toward_light(lc, lf))))
    light.rotation_euler.z = math.radians(90)
    check("B-41 turning the Light empty turns the Sun with it",
          sun_axis(sun).dot(toward_light(lc, lf)) > 0.999, (tuple(sun_axis(sun)), tuple(toward_light(lc, lf))))
    light.rotation_euler = (math.radians(-60), 0.0, math.radians(30))
    check("B-41 ... on any axis", sun_axis(sun).dot(toward_light(lc, lf)) > 0.999)
    check("B-41 the Sun stays visible (the bridge only reads visible lamps)", sun.visible_get())
    again = xiyag_light.attach(scene, rig)
    check("B-41 a second attach keeps one Sun", again == sun and sum(
        1 for o in scene.objects if o.get(xiyag_light.FLAG)) == 1)

    light.rotation_euler = (math.radians(-90), 0.0, 0.0)   # LC above LF: the sun shines straight down
    bpy.context.view_layer.update()
    check("B-41 sanity: the Sun now shines down", sun_axis(sun).dot(Vector((0, 0, 1))) > 0.99, tuple(sun_axis(sun)))
    dark = lit_plane(scene, sun)
    receivers = sun.light_linking.receiver_collection
    sun.light_linking.receiver_collection = None
    lit = lit_plane(scene, sun)
    sun.light_linking.receiver_collection = receivers
    check("B-41 the Sun lights nothing in the scene itself (AKE / NoTables look unchanged)",
          lit > 0.3 and dark < 0.02, (round(dark, 3), round(lit, 3)))

    xiyag_light.detach(scene)
    check("B-41 detach removes the Sun", not any(o.get(xiyag_light.FLAG) for o in bpy.data.objects))
    check("B-41 detach leaves no Sun lamp data or receiver collection",
          not any(d.get(xiyag_light.FLAG) for d in bpy.data.lights)
          and not any(c.get(xiyag_light.FLAG) for c in bpy.data.collections))
    check("B-41 the Light empty and LC / LF stay", all(o.name in scene.objects for o in (light, lc, lf)))

    bare = bpy.data.objects.new("b41 Rig 2", bpy.data.armatures.new("b41 Rig 2"))
    own = bpy.data.collections.new("b41 Character 2")
    scene.collection.children.link(own)
    own.objects.link(bare)
    check("B-41 no Light empty: no Sun, no error", xiyag_light.attach(scene, bare) is None)
    from setup_wizard.kyoushvi import shader_choice
    xiyag_light.attach(scene, rig)
    rig[shader_choice.APPLIED] = "XIYAG"
    shader_choice.remove_xiyag(bpy.context, rig)          # no bridge parts here: only Animate's own cleanup
    check("B-41 removing XIYAG from the last character removes the Sun",
          not any(o.get(xiyag_light.FLAG) for o in bpy.data.objects))
    # a character that had XIYAG before the Sun existed: Apply with XIYAG still chosen adds it
    shader_choice.register()
    rig[shader_choice.APPLIED] = "XIYAG"
    real = shader_choice.wanted, shader_choice.other_donor
    shader_choice.wanted = lambda scene, rig: ("XIYAG", ("package", "mapping", None), None)
    shader_choice.other_donor = lambda rig, target, files: False
    try:
        shader_choice.switch(bpy.context, rig)
    finally:
        shader_choice.wanted, shader_choice.other_donor = real
        shader_choice.unregister()
    check("B-41 Apply on a character already on XIYAG adds the Sun",
          any(o.get(xiyag_light.FLAG) for o in scene.objects))
    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
