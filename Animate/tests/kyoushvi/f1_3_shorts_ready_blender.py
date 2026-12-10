# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F1.3 Shorts Ready on a synthetic character (no game assets).

Spec: docs/kyoushvi/specs/F1.3.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f1_3_shorts_ready_blender.py
"""
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "kyoushvi"))
from qa import metrics  # noqa: E402
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="f13_shot_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import shorts_ready as shot  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

# A character 0.6 m wide, 0.3 m deep, 1.6 m tall, standing on the ground, off-centre on X.
rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
mesh = bpy.data.meshes.new("Hero")
corners = [(x, y, z) for x in (0.2, 0.8) for y in (-0.15, 0.15) for z in (0.0, 1.6)]
mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
body = bpy.data.objects.new("Hero", mesh)
scene.collection.objects.link(body)
body.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()
LOW, HIGH = Vector((0.2, -0.15, 0.0)), Vector((0.8, 0.15, 1.6))


def box_corners(low, high):
    return [Vector((x, y, z)) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]


def in_frame(points):
    """(all inside?, horizontal centre of the points in frame coordinates)."""
    bpy.context.view_layer.update()
    views = [world_to_camera_view(scene, scene.camera, point) for point in points]
    inside = all(0.0 <= v.x <= 1.0 and 0.0 <= v.y <= 1.0 and v.z > 0.0 for v in views)
    return inside, (min(v.x for v in views) + max(v.x for v in views)) / 2


# ---- R2: before the first Make Shot Ready the panel choices create nothing ----
render = scene.render
before = (render.resolution_x, render.resolution_y, render.filepath, render.image_settings.file_format)
scene.ky_shot_format, scene.ky_shot_framing, scene.ky_shot_fast = "1:1", "FACE", True
check("R2 choosing a format or framing before Make Shot Ready creates no camera",
      scene.camera is None and not any(obj.type == "CAMERA" for obj in bpy.data.objects))
check("R2 and leaves the render size and output alone",
      (render.resolution_x, render.resolution_y, render.filepath, render.image_settings.file_format) == before,
      (render.resolution_x, render.resolution_y, render.filepath))
scene.ky_shot_fps = "24"
check("R2 the frame rate changes at once (Shot options is the one place it is set)",
      render.fps == 24 and scene.camera is None, render.fps)
scene.ky_shot_format, scene.ky_shot_framing, scene.ky_shot_fast, scene.ky_shot_fps = "9:16", "FULL", False, "30"

# ---- K1 / K2: one call, every format ----
started = time.perf_counter()
shot.make_shot_ready(scene, "9:16", "FULL")
elapsed = time.perf_counter() - started
check("K1 one call sets up the shot in under 10 seconds", elapsed < 10.0, "%.2f s" % elapsed)
check("K1 a camera is created and made the scene camera",
      scene.camera is not None and scene.camera.name == shot.CAMERA_NAME)
check("K1 fps and MP4 output are set",
      scene.render.fps == 30 and scene.render.image_settings.file_format == "FFMPEG"
      and scene.render.ffmpeg.format == "MPEG4" and scene.render.ffmpeg.codec == "H264",
      (scene.render.fps, scene.render.image_settings.file_format))

for ratio, size in shot.FORMATS.items():
    shot.make_shot_ready(scene, ratio, "FULL")
    inside, centre = in_frame(box_corners(LOW, HIGH))
    check("K2 %s: resolution is %dx%d" % (ratio, *size),
          (scene.render.resolution_x, scene.render.resolution_y) == size)
    check("K2 %s: the whole character is inside the frame" % ratio, inside)
    # Q-22: 9:16 centres the character in the platforms' safe zone (buttons down the right), other formats in the frame.
    middle = (metrics.SHORT_SAFE_ZONE[0] + metrics.SHORT_SAFE_ZONE[2]) / 2.0 if ratio == "9:16" else 0.5
    check("K2 %s: the character is centred%s" % (ratio, " in the safe zone" if ratio == "9:16" else ""),
          abs(centre - middle) < 0.02, "centre %.3f (expected %.3f)" % (centre, middle))

# ---- K3: tighter framings ----
height = HIGH.z - LOW.z
for framing, fraction in (("HALF", 0.5), ("FACE", 0.16)):
    shot.make_shot_ready(scene, "9:16", framing)
    # The face framing follows the head, which is narrower than the shoulders.
    inset = 0.15 if framing == "FACE" else 0.0
    low = Vector((LOW.x + inset, LOW.y, HIGH.z - height * fraction))
    inside, _centre = in_frame(box_corners(low, Vector((HIGH.x - inset, HIGH.y, HIGH.z))))
    feet_inside, _ = in_frame([Vector((0.5, 0.0, 0.0))])
    check("K3 %s framing keeps its part of the character in the frame" % framing, inside)
    check("K3 %s framing is tighter than full body (feet are out of frame)" % framing, not feet_inside)

# ---- K4: the panel properties drive it ----
scene.ky_shot_format = "1:1"
scene.ky_shot_framing = "FULL"
check("K4 changing the format property changes the resolution",
      (scene.render.resolution_x, scene.render.resolution_y) == shot.FORMATS["1:1"])
check("K4 and the character still fits", in_frame(box_corners(LOW, HIGH))[0])
check("K4 the operator runs", bpy.ops.kyoushvi.make_shot_ready() == {"FINISHED"})

for ratio in shot.FORMATS:
    shot.make_shot_ready(scene, ratio, "FULL", fast=True)
    size = (scene.render.resolution_x, scene.render.resolution_y)
    check("fast render %s: half size with even dimensions (H.264 needs them)" % ratio,
          size[0] % 2 == 0 and size[1] % 2 == 0 and size[0] < shot.FORMATS[ratio][0], size)
shot.make_shot_ready(scene, "1:1", "FULL")

# ---- K7: no second camera ----
cameras = [obj for obj in bpy.data.objects if obj.type == "CAMERA"]
check("K7 running again reuses the same camera", len(cameras) == 1, [c.name for c in cameras])

# ---- K5: an animated camera keeps its keyframes ----
camera = scene.camera
camera.keyframe_insert("location", frame=1)
camera.location.x += 0.05
camera.keyframe_insert("location", frame=20)
scene.frame_set(1)


def keyframes():
    return [tuple(round(v, 5) for v in point.co) for curve in shot.camera_fcurves(camera)
            for point in curve.keyframe_points]


before = keyframes()
scene.ky_shot_format = "9:16"
check("K5 an animated camera has keyframes to protect", len(before) >= 6, len(before))
check("K5 changing the format leaves the camera keyframes alone", keyframes() == before)
check("K5 and the character still fits", in_frame(box_corners(LOW, HIGH))[0])
check("K5 the resolution still changes", (scene.render.resolution_x, scene.render.resolution_y) == shot.FORMATS["9:16"])

# ---- K6: a short MP4 render in the four main formats ----
scene.frame_start, scene.frame_end = 1, 2
for ratio in ("9:16", "4:5", "1:1", "3:4"):
    scene.ky_shot_format = ratio
    scene.render.resolution_percentage = 20
    scene.render.filepath = str(work / ("test_" + ratio.replace(":", "x")))
    bpy.ops.render.render(animation=True)
    produced = [p for p in work.iterdir() if p.name.startswith("test_" + ratio.replace(":", "x")) and p.stat().st_size > 0]
    check("K6 %s: a 2-frame MP4 renders" % ratio, len(produced) == 1 and produced[0].suffix == ".mp4",
          [p.name for p in produced])

failed = [name for name, ok in RESULTS if not ok]
print("F1.3 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
