# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-81: the camera the user moved is kept through format changes, framing changes and Render All Formats.

Spec: docs/kyoushvi/specs/S1-81.md. Findings: SETUP-V1, RELIABILITY-V4, PRODUCT-V3.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_81_keep_camera_blender.py

A synthetic character (a 0.6 x 0.3 x 1.6 m box with an armature, no game assets). Every check measures the result:
where the camera is (world matrix, within 1 mm), and where the character's corners land in Blender's own camera
view (bpy_extras world_to_camera_view, cross-checked with qa.metrics.camera_view), not the add-on's numbers.
"""
import math
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="s1_81_camera_"))

from qa import expected_red, metrics  # noqa: E402

SCOPE = Path(__file__).name
MM = 1e-3
gate = expected_red.Gate(SCOPE)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity  # noqa: E402
from setup_wizard.kyoushvi import shorts_ready as shot  # noqa: E402
from setup_wizard.kyoushvi import shot_extras as extras  # noqa: E402

gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
           setup_wizard.__file__)


def build_scene():
    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    mesh = bpy.data.meshes.new("Hero")
    corners = [(x, y, z) for x in (0.2, 0.8) for y in (-0.15, 0.15) for z in (0.0, 1.6)]
    mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4),
                                   (1, 3, 7, 5)])
    body = bpy.data.objects.new("Hero", mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    bpy.context.view_layer.update()
    return scene


scene = build_scene()
LOW, HIGH = Vector((0.2, -0.15, 0.0)), Vector((0.8, 0.15, 1.6))
BOX = [Vector((x, y, z)) for x in (LOW.x, HIGH.x) for y in (LOW.y, HIGH.y) for z in (LOW.z, HIGH.z)]
FACE_HEIGHT = 0.16 * (HIGH.z - LOW.z)   # the face framing shows the top of a rig without eye bones


def views(points):
    bpy.context.view_layer.update()
    return [world_to_camera_view(scene, scene.camera, point) for point in points]


def inside(points):
    return all(0.0 <= v.x <= 1.0 and 0.0 <= v.y <= 1.0 and v.z > 0.0 for v in views(points))


def worst_edge(points):
    """How far inside the frame the nearest corner is (negative: outside), in frame widths/heights."""
    return min(min(v.x, 1.0 - v.x, v.y, 1.0 - v.y) for v in views(points))


def metrics_inside(points):
    """The same question asked through qa.metrics (its own camera maths, shift and sensor fit included)."""
    bpy.context.view_layer.update()
    return metrics.inside_share(metrics.camera_of(scene), [tuple(p) for p in points])


def world():
    bpy.context.view_layer.update()
    return scene.camera.matrix_world.copy()


def moved_by(before, after):
    """(metres the camera moved, largest change of a rotation entry)."""
    turn = max(abs(a - b) for row_a, row_b in zip(before.to_3x3(), after.to_3x3()) for a, b in zip(row_a, row_b))
    return (before.translation - after.translation).length, turn


def stays(before, label):
    distance, turn = moved_by(before, world())
    gate.check("%s: the camera stays where the user put it (within 1 mm)" % label, distance <= MM and turn <= 1e-4,
               "moved %.3f mm, rotation entries changed by %.2g" % (distance / MM, turn))


def lens_shift():
    data = scene.camera.data
    return data.lens, data.shift_x, data.shift_y


def logged(text):
    return any(text in record.get("text", "") for record in activity.history())


# ---- 1. Animate's own camera still follows every format (unchanged behaviour)
scene.ky_shot_format, scene.ky_shot_framing = "9:16", "FULL"
gate.check("A1 Make Shot Ready runs", bpy.ops.kyoushvi.make_shot_ready() == {"FINISHED"})
camera = scene.camera
gate.check("A1 the shot camera is Animate's", shot.camera_state(scene) == shot.AUTO, shot.camera_state(scene))
placed = world()
scene.ky_shot_format = "1:1"
distance, _turn = moved_by(placed, world())
gate.check("A2 an untouched camera is placed again for a new format", distance > 0.01 and inside(BOX),
           "moved %.3f m" % distance)
gate.check("A2 and it is still Animate's camera", shot.camera_state(scene) == shot.AUTO)
scene.ky_shot_format = "9:16"

# ---- 2. the user orbits the camera 25 degrees for a 3/4 view, steps back 0.3 m and raises it 0.1 m
pivot = (LOW + HIGH) / 2.0
orbit = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(25.0), 4, "Z") @ Matrix.Translation(-pivot)
camera.matrix_world = orbit @ world()
back = camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, 0.3))   # the camera looks down its -Z
camera.location = camera.location + back + Vector((0.0, 0.0, 0.1))
users = world()
user_lens = lens_shift()
gate.check("B0 the user's 3/4 view shows the whole character (precondition)", inside(BOX), worst_edge(BOX))
activity.clear()
for ratio in ("4:5", "1:1", "16:9", "3:4"):
    scene.ky_shot_format = ratio
    stays(users, "B1 9:16 -> %s" % ratio)
    gate.check("B1 %s: the whole character is in the frame" % ratio, inside(BOX) and metrics_inside(BOX) == 1.0,
               "nearest edge %.3f, metrics share %.2f" % (worst_edge(BOX), metrics_inside(BOX)))
    gate.check("B1 %s: Animate never zooms in on the user's camera" % ratio, scene.camera.data.lens <= user_lens[0] + 1e-6,
               "%.2f mm vs %.2f mm" % (scene.camera.data.lens, user_lens[0]))
    gate.check("B1 %s: the panel says the camera is kept" % ratio, shot.camera_state(scene) == shot.KEPT)
    if ratio == "16:9":
        # Landscape is shorter than portrait: the character only fits with a wider lens.
        gate.check("B1 16:9: the lens widens so the tall character fits", scene.camera.data.lens < user_lens[0] - 1e-3,
                   "%.2f mm" % scene.camera.data.lens)
gate.check("B2 Activity says the camera was kept, with the way back", logged("Camera kept") and logged("Reframe"),
           [record.get("text") for record in activity.history()][-2:])
scene.ky_shot_format = "9:16"
stays(users, "B3 back to 9:16")
gate.check("B3 back in 9:16 the user's lens and shift are exactly theirs again",
           all(abs(a - b) <= 1e-6 for a, b in zip(lens_shift(), user_lens)), (lens_shift(), user_lens))

# ---- 3. Render All Formats with a stub render: every format renders from the user's camera
calls = []


def stub_render():
    bpy.context.view_layer.update()
    calls.append((scene.render.resolution_x, scene.render.resolution_y, world(), inside(BOX), worst_edge(BOX)))


outputs = extras.batch_render(scene, {"9:16", "4:5", "1:1", "16:9"}, render_call=stub_render)
gate.check("C1 the stub batch rendered four formats", len(calls) == 4 and len(outputs) == 4, len(calls))
for width, height, matrix, whole, edge in calls:
    distance, turn = moved_by(users, matrix)
    gate.check("C1 %dx%d: rendered from the user's camera (within 1 mm)" % (width, height),
               distance <= MM and turn <= 1e-4, "moved %.3f mm" % (distance / MM))
    gate.check("C1 %dx%d: the whole character is in the frame" % (width, height), whole, "nearest edge %.3f" % edge)
stays(users, "C2 after the batch")
gate.check("C2 after the batch the lens and shift are the user's again",
           all(abs(a - b) <= 1e-6 for a, b in zip(lens_shift(), user_lens)), (lens_shift(), user_lens))
gate.check("C3 Make Shot Ready pressed again keeps the camera too",
           bpy.ops.kyoushvi.make_shot_ready() == {"FINISHED"} and moved_by(users, world())[0] <= MM)

# ---- 4. a new framing is made with the lens and shift, from where the user put the camera
face_box = [Vector((x, y, z)) for x in (LOW.x + 0.15, HIGH.x - 0.15) for y in (LOW.y, HIGH.y)
            for z in (HIGH.z - FACE_HEIGHT, HIGH.z)]
scene.ky_shot_framing = "FACE"
stays(users, "D1 Full Body -> Face")
gate.check("D1 Face: the face is in the frame", inside(face_box), worst_edge(face_box))
gate.check("D1 Face: the shot is tighter (the feet are out of the frame)",
           not inside([Vector((0.5, 0.0, 0.0))]), scene.camera.data.lens)
gate.check("D1 Face: the lens got longer to frame it", scene.camera.data.lens > user_lens[0] + 1.0,
           "%.1f mm" % scene.camera.data.lens)
scene.ky_shot_framing = "FULL"
stays(users, "D2 Face -> Full Body")
gate.check("D2 Full Body: the whole character is back in the frame", inside(BOX), worst_edge(BOX))

# ---- 5. Reframe gives the camera back to Animate
# Q-22: the level front view is the Flat angle now (Auto films Full Body from the Hero angle), and 9:16 centres the
# character in the platforms' safe zone, which leaves the right-hand button column free.
scene.ky_shot_angle = "FLAT"
gate.check("E1 Reframe runs", bpy.ops.kyoushvi.reframe_shot() == {"FINISHED"})
forward = world().to_3x3() @ Vector((0.0, 0.0, -1.0))
gate.check("E1 Reframe puts the level front view back (Angle Flat)", (forward - Vector((0.0, 1.0, 0.0))).length < 1e-5,
           tuple(round(v, 4) for v in forward))
centre = sum((v.x for v in views(BOX)), 0.0) / len(BOX)
zone_centre = (metrics.SHORT_SAFE_ZONE[0] + metrics.SHORT_SAFE_ZONE[2]) / 2.0
gate.check("E1 and centres the character in the 9:16 safe zone again", inside(BOX) and abs(centre - zone_centre) < 0.02,
           "centre %.3f, safe zone centre %.3f" % (centre, zone_centre))
gate.check("E1 the camera is Animate's again", shot.camera_state(scene) == shot.AUTO)
gate.check("E1 Reframe is offered only for a kept camera", not bpy.ops.kyoushvi.reframe_shot.poll())
placed = world()
scene.ky_shot_format = "1:1"
gate.check("E2 after Reframe a new format places the camera again", moved_by(placed, world())[0] > 0.01)
scene.ky_shot_format = "9:16"

# ---- 6. only the lens or only the shift changed: still the user's camera
placed = world()
scene.camera.data.lens = 35.0
scene.ky_shot_format = "1:1"
stays(placed, "F1 lens 35 mm by hand, then 1:1")
gate.check("F1 the user's 35 mm lens is kept (the character fits without a change)",
           abs(scene.camera.data.lens - 35.0) < 1e-6 and inside(BOX), scene.camera.data.lens)
bpy.ops.kyoushvi.reframe_shot()
scene.ky_shot_format = "9:16"
placed = world()
scene.camera.data.shift_x = 0.04
scene.ky_shot_format = "4:5"
stays(placed, "F2 shift by hand, then 4:5")
gate.check("F2 the user's shift is kept", abs(scene.camera.data.shift_x - 0.04) < 1e-6 and inside(BOX),
           scene.camera.data.shift_x)
bpy.ops.kyoushvi.reframe_shot()
scene.ky_shot_format = "9:16"

# ---- 7. a camera made before S1-81 (no stored placement)
for key in (shot.AUTO_MATRIX_KEY, shot.AUTO_LENS_KEY, shot.APPLIED_KEY, shot.USER_KEY):
    if key in scene.camera:
        del scene.camera[key]
placed = world()
scene.ky_shot_format = "1:1"
gate.check("G1 an old file's untouched camera is still placed for the new format",
           moved_by(placed, world())[0] > 0.01 and inside(BOX) and shot.camera_state(scene) == shot.AUTO)
for key in (shot.AUTO_MATRIX_KEY, shot.AUTO_LENS_KEY, shot.APPLIED_KEY, shot.USER_KEY):
    if key in scene.camera:
        del scene.camera[key]
scene.camera.location.x += 0.2
moved = world()
scene.ky_shot_format = "4:5"
stays(moved, "G2 an old file's moved camera, then 4:5")
gate.check("G2 and it is the user's from now on", shot.camera_state(scene) == shot.KEPT and inside(BOX))
bpy.ops.kyoushvi.reframe_shot()
scene.ky_shot_format = "9:16"

# ---- 8. a keyframed camera, a parented camera, an orthographic camera
camera = scene.camera
scene.frame_set(1)
camera.keyframe_insert("location", frame=1)
camera.location.x += 0.05
camera.keyframe_insert("location", frame=20)
scene.frame_set(1)


def keyframes():
    return [tuple(round(v, 6) for v in point.co) for curve in shot.camera_fcurves(camera)
            for point in curve.keyframe_points]


before = keyframes()
keyed = world()
scene.ky_shot_format = "1:1"
gate.check("H1 a keyframed camera keeps its keyframes", keyframes() == before and len(before) >= 6, len(before))
stays(keyed, "H1 keyframed camera, then 1:1")
gate.check("H1 and the character fits", inside(BOX), worst_edge(BOX))
camera.animation_data_clear()
scene.frame_set(1)
camera.matrix_world = keyed
gate.check("H1 a camera that had keyframes stays the user's", shot.camera_state(scene) == shot.KEPT)
bpy.ops.kyoushvi.reframe_shot()
scene.ky_shot_format = "9:16"

holder = bpy.data.objects.new("Camera Holder", None)
scene.collection.objects.link(holder)
holder.location = (0.0, -0.5, 0.0)
bpy.context.view_layer.update()
held = world()
camera.parent = holder
camera.matrix_parent_inverse = holder.matrix_world.inverted()
bpy.context.view_layer.update()
scene.ky_shot_format = "4:5"
stays(held, "H2 parented camera, then 4:5")
gate.check("H2 Reframe is not offered while a parent moves the camera", not bpy.ops.kyoushvi.reframe_shot.poll())
camera.parent = None
camera.matrix_world = held
bpy.data.objects.remove(holder)
bpy.ops.kyoushvi.reframe_shot()
scene.ky_shot_format = "9:16"

placed = world()
camera.data.type = "ORTHO"
camera.data.ortho_scale = 2.4
gate.check("H3 orthographic precondition: the character is in the frame", inside(BOX), worst_edge(BOX))
for ratio in ("16:9", "1:1"):
    scene.ky_shot_format = ratio
    stays(placed, "H3 orthographic camera, then %s" % ratio)
    gate.check("H3 %s: still orthographic and the character fits" % ratio,
               camera.data.type == "ORTHO" and inside(BOX), (camera.data.ortho_scale, worst_edge(BOX)))
scene.ky_shot_format = "9:16"
gate.check("H3 back in 9:16 the user's ortho scale is exact", abs(camera.data.ortho_scale - 2.4) < 1e-6,
           camera.data.ortho_scale)
bpy.ops.kyoushvi.reframe_shot()
gate.check("H3 Reframe makes it a perspective camera again", camera.data.type == "PERSP")

# ---- 8b. a damaged note on the camera is said in Activity, and the camera is judged afresh (no silent fallback)
camera[shot.APPLIED_KEY] = "{not json"
activity.clear()
scene.ky_shot_format = "1:1"
gate.check("H4 a damaged camera note is reported in Activity", logged("could not be read"),
           [record.get("text") for record in activity.history()][-2:])
gate.check("H4 and the untouched camera is still Animate's, framing the character",
           shot.camera_state(scene) == shot.AUTO and inside(BOX), shot.camera_state(scene))
scene.ky_shot_format = "9:16"

# ---- 9. the kept camera survives saving and opening the file
camera.location.z += 0.15
camera.rotation_euler.x -= math.radians(8.0)
users = world()
user_lens = lens_shift()
scene.ky_shot_format = "4:5"
path = WORK / "kept_camera.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(path))
bpy.ops.wm.open_mainfile(filepath=str(path))
scene = bpy.context.scene
stays(users, "I1 after saving and opening")
scene.ky_shot_format = "1:1"
stays(users, "I1 opened file, then 1:1")
scene.ky_shot_format = "9:16"
gate.check("I1 back in 9:16 after reopening the lens and shift are the user's",
           all(abs(a - b) <= 1e-6 for a, b in zip(lens_shift(), user_lens)), (lens_shift(), user_lens))
gate.check("I1 the panel still says the camera is kept", shot.camera_state(scene) == shot.KEPT)

gate.finish()
