# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F1.3 extras: light direction presets, background, batch render of several formats (no game assets).

Spec: docs/kyoushvi/specs/F1.3.md (section "Tambahan").

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f1_3_shot_extras_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="f13_extras_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import shot_extras as extras  # noqa: E402
from setup_wizard.kyoushvi import shorts_ready as shot  # noqa: E402
from setup_wizard.utils.modifier_utils import set_modifier_property  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.view_settings.view_transform = "Standard"

# ---- a character whose shading reads its light from an empty through a geometry-nodes input ----
rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
mesh = bpy.data.meshes.new("Hero")
corners = [(x, y, z) for x in (-0.3, 0.3) for y in (-0.15, 0.15) for z in (0.0, 1.6)]
mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
body = bpy.data.objects.new("Hero", mesh)
scene.collection.objects.link(body)
body.modifiers.new("Armature", "ARMATURE").object = rig
material = bpy.data.materials.new("HeroSkin")
emission = material.node_tree.nodes.new("ShaderNodeEmission")
emission.inputs[0].default_value = (0.8, 0.2, 0.2, 1.0)
output = next(node for node in material.node_tree.nodes if node.type == "OUTPUT_MATERIAL")
material.node_tree.links.new(emission.outputs[0], output.inputs[0])
mesh.materials.append(material)

group = bpy.data.node_groups.new("Light Vectors", "GeometryNodeTree")
group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
socket = group.interface.new_socket("Light Direction", in_out="INPUT", socket_type="NodeSocketObject")
group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
group_in, group_out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
group.links.new(group_in.outputs[0], group_out.inputs[0])
sun = bpy.data.objects.new("SunHelper", None)
scene.collection.objects.link(sun)
sun.location = (1.0, -2.0, 3.0)
sun.rotation_euler = (math.radians(-90.0), 0.0, math.radians(13.0))
modifier = body.modifiers.new("Light Vectors", "NODES")
modifier.node_group = group
set_modifier_property(modifier, socket.identifier, sun)
bpy.context.view_layer.update()
rest = sun.matrix_world.copy()


def turned_by(matrix):
    """Degrees the light was turned about the world Z axis compared to its rest, and how far it moved."""
    difference = matrix.to_quaternion() @ rest.to_quaternion().inverted()
    axis, angle = difference.to_axis_angle()
    return math.degrees(angle) * (1 if axis.z >= 0 else -1), abs(axis.z), (matrix.translation - rest.translation).length


# ---- light ----
check("the light the shading reads is found through the geometry-nodes input",
      extras.light_objects(scene, rig) == [sun], extras.light_objects(scene, rig))
message = extras.set_light(scene, "LEFT")
angle, upright, moved = turned_by(sun.matrix_world)
check("Left turns the light 60 degrees about the vertical axis, in place",
      abs(angle - extras.LIGHT_TURNS["LEFT"]) < 0.01 and abs(angle) > 59.9 and upright > 0.999 and moved < 1e-6,
      (angle, upright, moved, message))
extras.set_light(scene, "BACK")
extras.set_light(scene, "RIGHT")
angle, _upright, _moved = turned_by(sun.matrix_world)
check("presets do not add up: Right after Back is still Right", abs(angle - extras.LIGHT_TURNS["RIGHT"]) < 0.01,
      angle)
extras.set_light(scene, "FRONT")
check("Front puts the light back exactly where the setup left it",
      max(abs(a - b) for row_a, row_b in zip(sun.matrix_world, rest) for a, b in zip(row_a, row_b)) < 1e-6)
scene.ky_shot_light = "LEFT"
check("choosing a preset in the panel turns the light at once",
      abs(turned_by(sun.matrix_world)[0] - extras.LIGHT_TURNS["LEFT"]) < 0.01)
highlight = bpy.data.objects.new("Highlight Top", None)
scene.collection.objects.link(highlight)
eye_socket = group.interface.new_socket("Highlight Top", in_out="INPUT", socket_type="NodeSocketObject")
set_modifier_property(modifier, eye_socket.identifier, highlight)
check("eye highlight helpers are never treated as the light", extras.light_objects(scene, rig) == [sun],
      extras.light_objects(scene, rig))
scene.ky_shot_light = "FRONT"

named = bpy.data.objects.new("Light Direction", None)
scene.collection.objects.link(named)
check("an empty named Light Direction next to the rig is found too", named in extras.light_objects(scene, rig))
bpy.data.objects.remove(named, do_unlink=True)
scene.collection.objects.unlink(sun)
try:
    extras.set_light(scene, "LEFT")
    refused = False
except ValueError as error:
    refused = "no light" in str(error)
check("a light that is not in the scene cannot be turned and the user is told why", refused)
scene.collection.objects.link(sun)

# ---- background ----
shot.make_shot_ready(scene, "9:16", "FULL")
scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 1
scene.render.resolution_percentage = 5
original_world = bpy.data.worlds.new("UserWorld")
background = next(node for node in original_world.node_tree.nodes if node.type == "BACKGROUND")
background.inputs[0].default_value = (0.05, 0.05, 0.05, 1.0)
scene.world = original_world


def still(tag):
    path = str(work / ("%s.png" % tag))
    keep = (scene.render.filepath, scene.render.image_settings.media_type, scene.render.image_settings.file_format,
            scene.render.image_settings.color_mode)
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    scene.render.filepath = keep[0]
    scene.render.image_settings.media_type, scene.render.image_settings.file_format = keep[1], keep[2]
    if keep[2] == "PNG":
        scene.render.image_settings.color_mode = keep[3]
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    pixels = np.array(image.pixels[:]).reshape(height, width, 4)
    bpy.data.images.remove(image)
    return pixels


def to_display(value):
    """Linear colour value as it is stored in a saved PNG (sRGB, Standard view transform)."""
    return value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055


def near(pixel, colour, tolerance=0.03):
    return all(abs(pixel[index] - to_display(colour[index])) < tolerance for index in range(3))


kept = still("keep")
scene.ky_shot_bg_bottom = (0.2, 0.6, 0.3, 1.0)
scene.ky_shot_background = "SOLID"
solid = still("solid")
middle = (solid.shape[0] // 2, solid.shape[1] // 2)
check("Solid shows the chosen colour behind the character", near(solid[1, 1], (0.2, 0.6, 0.3)), solid[1, 1][:3])
check("Solid leaves the light on the character unchanged",
      np.abs(solid[middle][:3] - kept[middle][:3]).max() < 0.02, (solid[middle][:3], kept[middle][:3]))
check("the user's own world is kept aside, not changed",
      scene.world.name == extras.WORLD_NAME
      and all(abs(value - 0.05) < 1e-6 for value in background.inputs[0].default_value[:3]))

scene.ky_shot_bg_top = (0.1, 0.1, 0.9, 1.0)
scene.ky_shot_background = "GRADIENT"
gradient = still("gradient")
check("Gradient runs from the bottom colour to the top colour of the frame",
      near(gradient[0, 1], (0.2, 0.6, 0.3), 0.06) and near(gradient[-1, 1], (0.1, 0.1, 0.9), 0.06),
      (gradient[0, 1][:3], gradient[-1, 1][:3]))

scene.ky_shot_background = "KEEP"
check("Keep puts the user's own world back", scene.world == original_world and not scene.render.film_transparent)

scene.ky_shot_background = "TRANSPARENT"
render = scene.render
check("Transparent writes PNG frames with alpha into their own folder",
      render.film_transparent and render.image_settings.file_format == "PNG"
      and render.image_settings.color_mode == "RGBA" and render.filepath == "//renders/shot_9x16_alpha/frame_",
      render.filepath)
clear = still("transparent")
check("the background is see-through and the character is not", clear[1, 1][3] < 0.01 and clear[middle][3] > 0.99,
      (clear[1, 1][3], clear[middle][3]))
scene.ky_shot_format = "1:1"
check("changing the format keeps the transparent PNG output",
      render.image_settings.file_format == "PNG" and render.filepath == "//renders/shot_1x1_alpha/frame_", render.filepath)
scene.ky_shot_background = "KEEP"
check("going back to Keep gives MP4 again",
      render.image_settings.file_format == "FFMPEG" and render.ffmpeg.codec == "H264"
      and render.filepath == "//renders/shot_1x1_", render.filepath)

# ---- batch render ----
scene.ky_shot_format = "4:5"
scene.ky_shot_fast = True
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_percentage = 100
scene.frame_start, scene.frame_end = 1, 3
bpy.ops.wm.save_as_mainfile(filepath=str(work / "batch.blend"))
before = (scene.render.resolution_x, scene.render.resolution_y, scene.ky_shot_format)
scene.ky_batch_formats = {"9:16", "1:1"}
result = bpy.ops.kyoushvi.batch_render()
videos = sorted(path.name for path in (work / "renders").glob("*.mp4"))
sizes = [path.stat().st_size for path in (work / "renders").glob("*.mp4")]
check("Render All Formats makes one MP4 per ticked format",
      result == {"FINISHED"} and videos == ["shot_1x1_0001-0003.mp4", "shot_9x16_0001-0003.mp4"]
      and min(sizes) > 0, videos)
check("afterwards the format chosen in the panel is set again",
      (scene.render.resolution_x, scene.render.resolution_y, scene.ky_shot_format) == before,
      ((scene.render.resolution_x, scene.render.resolution_y), before))
calls = []
outputs = extras.batch_render(scene, {"16:9", "9:16", "4:5"}, render_call=lambda: calls.append(
    (scene.render.resolution_x, scene.render.resolution_y, scene.render.filepath)))
check("formats are rendered in the panel's order, each at its own size and path",
      [call[2] for call in calls] == ["//renders/shot_9x16_", "//renders/shot_4x5_", "//renders/shot_16x9_"]
      and calls[0][:2] == (540, 960) and len(outputs) == 3, calls)
scene.ky_batch_formats = set()
try:
    refused = bpy.ops.kyoushvi.batch_render() == {"CANCELLED"}
except RuntimeError:
    refused = True
check("with no format ticked nothing is rendered", refused)
check("the new operator explains itself", len(extras.KYOUSHVI_OT_BatchRender.bl_description) > 40)

failed = [name for name, ok in RESULTS if not ok]
print("F1.3-extras %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
