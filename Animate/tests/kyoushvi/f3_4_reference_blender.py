# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F3.4 Reference media: load by drop or button, frame 1 by default, start frame, fps, camera view, remove.

The window itself needs a real Blender window; this test covers everything else.
Spec: docs/kyoushvi/specs/F3.4.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/f3_4_reference_blender.py
"""
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="f34_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import reference  # noqa: E402

# a 12-frame, 24 fps test video and a picture
maker = bpy.data.scenes.new("Maker")
maker.render.resolution_x, maker.render.resolution_y, maker.render.resolution_percentage = 64, 48, 100
maker.render.fps, maker.render.fps_base = 24, 1.0
maker.frame_start, maker.frame_end = 1, 12
maker.render.engine = "BLENDER_WORKBENCH"
maker.render.image_settings.media_type = "VIDEO"
maker.render.image_settings.file_format = "FFMPEG"
maker.render.ffmpeg.format = "MPEG4"
maker.render.ffmpeg.codec = "H264"
maker.render.filepath = str(work / "clip_")
maker.camera = bpy.data.objects.new("MakerCam", bpy.data.cameras.new("MakerCam"))
maker.collection.objects.link(maker.camera)
with bpy.context.temp_override(scene=maker):
    bpy.ops.render.render(animation=True, scene=maker.name)
video = next(work.glob("clip_*.mp4"))
picture = work / "pose.png"
image = bpy.data.images.new("pose", 8, 8)
image.filepath_raw, image.file_format = str(picture), "PNG"
image.save()
(work / "notes.txt").write_text("not media")

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.camera = bpy.data.objects.new("ShotCam", bpy.data.cameras.new("ShotCam"))
scene.collection.objects.link(scene.camera)

check("drag and drop is set up for videos and pictures in the 3D view",
      reference.KYOUSHVI_FH_Reference.is_registered and ".mp4" in reference.KYOUSHVI_FH_Reference.bl_file_extensions
      and ".png" in reference.KYOUSHVI_FH_Reference.bl_file_extensions)
result = bpy.ops.kyoushvi.add_reference("INVOKE_DEFAULT", directory=str(work), files=[{"name": video.name}])
clip = reference.reference_clip(scene)
check("a dropped video becomes the reference, starting on frame 1",
      result == {"FINISHED"} and clip is not None and clip.frame_start == 1 and clip.frame_duration == 12,
      clip and (clip.frame_start, clip.frame_duration))
check("without a window nothing breaks (the window opens in the real app)", reference.open_window(bpy.context) is None
      and reference.dock(bpy.context) is None and reference.undock(bpy.context, clip) == 0)
check("by default the reference docks on the left of the 3D view, not in a pop-up window",
      scene.ky_ref_layout == "SIDE")
scene.ky_ref_start = 25
check("Start Frame moves the reference", clip.frame_start == 25)
check("a 24 fps video in a 30 fps scene is pointed out", reference.fps_mismatch(scene) == 24.0, reference.fps_mismatch(scene))
from setup_wizard.kyoushvi import shorts_ready  # noqa: E402
setter_calls = []
real_setter = shorts_ready.set_frame_rate
shorts_ready.set_frame_rate = lambda *args: (setter_calls.append(args[1:]), real_setter(*args))
try:
    bpy.ops.kyoushvi.reference_fps()
finally:
    shorts_ready.set_frame_rate = real_setter
check("Use Video FPS gives the scene the video's frame rate",
      scene.render.fps == 24 and reference.fps_mismatch(scene) is None, scene.render.fps)
check("Use Video FPS goes through Shot options' frame rate setter (one place) and says so",
      setter_calls == [(24, 1.0)] and scene.ky_shot_fps == "24"
      and "Shot options" in reference.KYOUSHVI_OT_ReferenceFps.bl_description, setter_calls)
scene.ky_ref_in_camera = True
backgrounds = [b for b in scene.camera.data.background_images if b.clip == clip]
check("Show in Camera View puts it behind the character, half see-through",
      len(backgrounds) == 1 and abs(backgrounds[0].alpha - 0.5) < 1e-6 and scene.camera.data.show_background_images)
scene.ky_ref_in_camera = False
check("and takes it away again", not [b for b in scene.camera.data.background_images if b.clip])
result = bpy.ops.kyoushvi.add_reference(filepath=str(picture))
new = reference.reference_clip(scene)
check("a picture replaces the video (the old one is removed from the file)",
      result == {"FINISHED"} and new is not None and new.name.startswith("pose") and new.frame_start == 25
      and not any(c.name == clip_name for c in bpy.data.movieclips) if (clip_name := video.name) else False,
      [c.name for c in bpy.data.movieclips])
try:
    result = bpy.ops.kyoushvi.add_reference(filepath=str(work / "notes.txt"))
except RuntimeError:
    result = {"CANCELLED"}
check("a file that is not media is refused with a message", result == {"CANCELLED"} and reference.reference_clip(scene) == new)
bpy.ops.kyoushvi.remove_reference()
check("Remove takes the reference out of the file", reference.reference_clip(scene) is None
      and not bpy.data.movieclips and scene.ky_ref_clip == "")

# ---------------------------------------------------------------- sound
import math  # noqa: E402
import struct  # noqa: E402
import wave  # noqa: E402

tone = work / "tone.wav"
with wave.open(str(tone), "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(44100)
    handle.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 44100)))
                                for i in range(44100 // 2)))
maker.sequence_editor_create().strips.new_sound("tone", str(tone), 1, 1)
maker.render.ffmpeg.audio_codec = "AAC"
maker.render.filepath = str(work / "voiced_")
with bpy.context.temp_override(scene=maker):
    bpy.ops.render.render(animation=True, scene=maker.name)
voiced = next(work.glob("voiced_*.mp4"))
scene.ky_ref_start = 1
bpy.ops.kyoushvi.add_reference(filepath=str(video))
check("a video without sound puts nothing on the timeline", reference.sound_strip(scene) is None)
bpy.ops.kyoushvi.add_reference(filepath=str(voiced))
strip = reference.sound_strip(scene)
check("a video's sound goes on the timeline at the reference's start frame (the clip editor shows only pictures)",
      strip is not None and strip.type == "SOUND" and strip.frame_start == 1 and strip.frame_final_duration > 0,
      strip and (strip.frame_start, strip.frame_final_duration))
scene.ky_ref_start = 25
check("Start Frame moves the sound with the picture", reference.sound_strip(scene).frame_start == 25
      and reference.reference_clip(scene).frame_start == 25)
def voiced_sounds():
    return [s for s in bpy.data.sounds if Path(bpy.path.abspath(s.filepath)).name == voiced.name]


# Sound toggle (Kyoushvi: the video's sound played over the lipsync vocal): mute, the strip stays.
from setup_wizard.kyoushvi import animate_sections, bounce  # noqa: E402


def drawn_sound_toggle():
    """(text, icon) of the Sound toggle in the Reference section, or None."""
    found = []

    class Layout:
        def __getattr__(self, name):
            if name == "prop":
                return lambda _data, prop, text=None, icon="NONE", **_kw: found.append((prop, text, icon))
            if name == "panel":   # the More fold, closed
                return lambda *_a, **_kw: (Layout(), None)
            return lambda *_a, **_kw: Layout()

    animate_sections.draw_reference(Layout(), bpy.context)
    return next(((text, icon) for prop, text, icon in found if prop == "ky_ref_sound"), None)


check("the Reference section shows a Sound toggle next to the video's frames and fps",
      drawn_sound_toggle() == ("Sound", "PLAY_SOUND") and scene.ky_ref_sound, drawn_sound_toggle())
song = scene.sequence_editor.strips.new_sound("song", str(tone), 9, 1)
check("Beat Bounce listens to the song, not the reference video's sound", bounce.sound_strip(scene) == song,
      bounce.sound_strip(scene) and bounce.sound_strip(scene).name)
scene.sequence_editor.strips.remove(song)
check("with no other sound, Beat Bounce uses the reference video's sound",
      bounce.sound_strip(scene) == reference.sound_strip(scene))
scene.ky_ref_sound = False
strip = reference.sound_strip(scene)
check("Sound off mutes the video's sound and keeps it on the timeline",
      strip is not None and strip.mute and strip.frame_start == 25 and voiced_sounds()
      and not scene.ky_ref_sound and drawn_sound_toggle() == ("Muted", "MUTE_IPO_ON"), drawn_sound_toggle())
check("a muted reference sound is not heard by Beat Bounce", bounce.sound_strip(scene) is None)
bpy.ops.kyoushvi.add_reference(filepath=str(voiced))
check("a new reference keeps the sound muted", reference.sound_strip(scene).mute and not scene.ky_ref_sound)
reference.sound_strip(scene).mute = False
check("unmuting the strip in the timeline turns the toggle back on", scene.ky_ref_sound)
scene.ky_ref_sound = False
reference._drop_sound(scene)   # as in a file saved before the toggle, when Sound off took the strip away
scene.ky_ref_sound = True
check("Sound on puts a missing strip back", reference.sound_strip(scene) is not None
      and not reference.sound_strip(scene).mute and reference.sound_strip(scene).frame_start == 25)
bpy.ops.kyoushvi.remove_reference()
check("Remove takes the sound away too", reference.sound_strip(scene) is None and not voiced_sounds())

failed = [name for name, ok in RESULTS if not ok]
print("F3.4 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
