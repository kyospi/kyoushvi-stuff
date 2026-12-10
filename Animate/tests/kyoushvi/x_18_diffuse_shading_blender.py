# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-18: Goo's Shader Info 'Diffuse Shading' in Animate's NoTables rim, as Goo Engine 5.2.1 computes it.
Spec: docs/kyoushvi/specs/X-18.md.

Goo's 'Lit rimlight TANGTANG' feeds 'Diffuse Shading' into the rim's emission colour (strength 20) and into the
factor that mixes the rim in. On a bare sphere Goo gives a Sun's E/pi . N.L, but in NoTables' materials the Sun adds
nothing (measured 5 Dec 2026: the Tangtang file with its own Sun and the 6 Animate test characters with Animate's;
rim off took the character difference from 5.10 to 0.98). X-12 lit the rim with the Sun's N.L, a rim Goo never shows.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_18_diffuse_shading_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from setup_wizard.kyoushvi import notables_shader  # noqa: E402

FAILED = []
SIZE = 512                     # the full-rim band at the silhouette is thin: about 40 pixels at this size
HALF = 1.2                     # the orthographic camera's half width


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def render(group, light):
    """A black sphere with only the rim on it, seen from the front (-Y), raw EXR values. Returns rows of
    (u, v, value) for every pixel fully on the sphere; u right, v up, both -1..1 on the sphere."""
    import bmesh
    scene = bpy.data.scenes.new("x18")
    mesh = bpy.data.meshes.new("x18 sphere")
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=128, v_segments=64, radius=1.0)
    shape.to_mesh(mesh)
    shape.free()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    toward = mesh.attributes.new("LightDirection", "FLOAT_VECTOR", "POINT")
    for item in toward.data:
        item.vector = light
    material = bpy.data.materials.new("x18 rim only")
    tree = material.node_tree
    for node in list(tree.nodes):
        tree.nodes.remove(node)
    black = tree.nodes.new("ShaderNodeEmission")
    black.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    rim = tree.nodes.new("ShaderNodeGroup")
    rim.node_tree = group
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(black.outputs[0], rim.inputs["Shader"])
    tree.links.new(rim.outputs[0], out.inputs["Surface"])
    mesh.materials.append(material)
    scene.collection.objects.link(bpy.data.objects.new("x18 sphere", mesh))
    camera = bpy.data.objects.new("x18 camera", bpy.data.cameras.new("x18 camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 2 * HALF
    camera.location, camera.rotation_euler = (0.0, -6.0, 0.0), (math.pi / 2, 0.0, 0.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("x18 black")
    for node in scene.world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = 0.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.film_transparent = True
    scene.render.filter_size = 0.0          # no pixel filter: the thin full-rim band keeps whole pixels
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = os.path.join(tempfile.gettempdir(), "x18_rim.exr")
    bpy.ops.render.render(write_still=True, scene=scene.name)
    image = bpy.data.images.load(scene.render.filepath, check_existing=False)
    pixels = list(image.pixels)
    bpy.data.images.remove(image)
    found = []
    for y in range(SIZE):
        for x in range(SIZE):
            u = ((x + 0.5) / SIZE * 2 - 1) * HALF
            v = ((y + 0.5) / SIZE * 2 - 1) * HALF
            at = (y * SIZE + x) * 4
            if u * u + v * v < 0.998 and pixels[at + 3] > 0.999:
                found.append((u, v, sum(pixels[at:at + 3]) / 3.0))
    return found


def main():
    old = bpy.data.node_groups.new(notables_shader.NATIVE_RIM, "ShaderNodeTree")   # an X-12 file's rim
    old["ky_notables"] = True
    rim = notables_shader.native_rim()
    check("X-18 an older 'NT Rim (Blender)' is rebuilt in place, same group, now this version",
          rim == old and rim.get("ky_rim_version") == notables_shader.RIM_VERSION and len(rim.nodes) > 5,
          (rim.name, rim.get("ky_rim_version"), len(rim.nodes)))
    check("X-18 Rim Light Colour and Strength still on the group (white and 20, Goo's own)",
          tuple(rim.interface.items_tree["Rim Light Colour"].default_value)[:3] == (1.0, 1.0, 1.0)
          and rim.interface.items_tree["Strength"].default_value == 20.0)

    check("X-18 the Sun's share of Goo's Diffuse Shading in the rim is Goo's own: none",
          notables_shader.RIM_SUN_DIFFUSE == 0.0, notables_shader.RIM_SUN_DIFFUSE)
    pixels = render(rim, (1.0, 0.0, 0.0))     # light from the right
    lit_edge = [value for u, v, value in pixels if math.hypot(u, 0.2 * v) > 0.991 and u > 0]
    check("X-18 render: no rim on the silhouette the Sun lights (as Goo; X-12 put 20 x N.L there)",
          len(lit_edge) > 20 and max(lit_edge) < 0.05, (len(lit_edge), max(lit_edge) if lit_edge else None))
    middle = [value for u, v, value in pixels if math.hypot(u, 0.2 * v) < 0.8]
    check("X-18 render: inside the silhouette there is no rim", middle and max(middle) < 0.05,
          max(middle) if middle else None)

    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
