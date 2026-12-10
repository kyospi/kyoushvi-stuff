# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-14 journey: a short made the way Kyoushvi makes one, end to end, on a synthetic character.

Spec: docs/kyoushvi/specs/P0-14.md. Findings: PRODUCT-11 (and what it finds red today: PRODUCT-01; SETUP-07 is
green since S1-10).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_journey_blender.py

1. A finished setup is appended to a fresh scene with Set Up Character's own last step
   (isolation_service.append_result): the Rigify character of the invariants harness, as a WuWa character.
2. A song (kick drum at 120 BPM, 12 s) goes on the timeline; Make Dance follows it over 3 s of the scene, and
   Make Lipsync keys the mouth from a sung vocal (vowel_synth), which also goes on the timeline.
3. Make Shot Ready (9:16), then a 1 second MP4 render (at 25 % size, so it takes seconds; the output settings are
   Shot Ready's own).
4. The MP4 is opened again and probed: frames and fps of the video (MovieClip), its sound track (a sound strip
   made from it, as reference.py does: samplerate > 0) and the sound's length.
5. Framing: the character is inside the frame on every frame and the head inside the short-video safe zone
   (qa/metrics.camera_view, cross-checked against bpy_extras.object_utils.world_to_camera_view).

Checks known to be red today are XFAIL lines (tools/kyoushvi/qa/expected_red.json): the MP4 has no sound
(PRODUCT-01). The 30 fps checks (SETUP-07) pass since S1-10: a first character gets the Shot fps.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="p0_journey_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants, metrics  # noqa: E402

SCOPE = Path(__file__).name
SHOT_FPS = 30            # D-6: the Shot's fps, also the first character's
SONG_BPM = 120.0
SECONDS = 1.0            # length of the rendered short


def result_file():
    """characters.blend's Hero (rig, face, body) in one collection, as the isolated setup worker leaves it."""
    characters = invariants.build_characters(WORK)
    bpy.ops.wm.open_mainfile(filepath=str(characters), load_ui=False)
    for name in ("Twin", "TwinFace", "TwinBody"):
        if name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    collection = bpy.data.collections.new("Hero")
    scene = bpy.context.scene
    scene.collection.children.link(collection)
    for obj in [o for o in scene.objects if o.name.startswith("Hero")]:
        for holder in list(obj.users_collection):    # Rigify puts the rig in the metarig's collection
            holder.objects.unlink(obj)
        collection.objects.link(obj)
    path = WORK / "hero_setup.blend"
    bpy.data.libraries.write(str(path), {collection}, fake_user=True)
    return path


def vocal_file():
    """A sung phrase (tests/kyoushvi/vowel_synth.py), 2 to 3 seconds, as a WAV."""
    import wave
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vowel_synth
    from setup_wizard.kyoushvi import lyrics
    tokens, _skipped = lyrics.syllables("sakura mau")
    signal, _truth, _closures = vowel_synth.phrase("female", tokens, seed=4)
    path = WORK / "vocal.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(vowel_synth.RATE)
        handle.writeframes((signal * 32767).astype("<i2").tobytes())
    return path


def probe(path):
    """{frames, fps, seconds} of the video and {samplerate, seconds} of its sound track (samplerate 0: none)."""
    facts = {"frames": 0, "fps": 0.0, "seconds": 0.0, "samplerate": 0, "sound_seconds": 0.0, "note": ""}
    clip = bpy.data.movieclips.load(str(path))
    facts["frames"], facts["fps"] = clip.frame_duration, float(clip.fps)
    facts["seconds"] = clip.frame_duration / clip.fps if clip.fps else 0.0
    bpy.data.movieclips.remove(clip)
    lab = bpy.data.scenes.new("Animate journey probe")
    lab.render.fps, lab.render.fps_base = 1000, 1.0          # strip lengths in milliseconds
    editor = lab.sequence_editor_create()
    try:
        strip = editor.strips.new_sound("probe", str(path), 1, 1)
    except RuntimeError as error:                             # no sound stream at all
        facts["note"] = "no sound stream: %s" % str(error).strip()[:120]
    else:
        sound = strip.sound
        facts["samplerate"] = sound.samplerate if sound is not None else 0
        facts["sound_seconds"] = strip.frame_final_duration / 1000.0
    bpy.data.scenes.remove(lab)
    return facts


def frame_points(scene, rig, frames):
    """Per frame: world corners of the evaluated body mesh and the head's top, as the camera sees them."""
    body = bpy.data.objects["HeroBody"]
    rows = []
    for frame in frames:
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = body.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        corners = [tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices]
        evaluated.to_mesh_clear()
        head = tuple(rig.matrix_world @ rig.pose.bones["DEF-spine.006"].tail)
        rows.append((corners, head))
    return rows


def main():
    started = time.perf_counter()
    invariants.enable_addon()
    import setup_wizard
    gate = expected_red.Gate(SCOPE)
    gate.check("J0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    result = result_file()

    # ---- 1. Set Up Character's last step, in a fresh scene
    bpy.ops.wm.read_homefile(use_empty=True)
    invariants.enable_addon()
    from setup_wizard.kyoushvi import character
    from setup_wizard.services.isolation import isolation_service
    scene = bpy.context.scene
    try:
        isolation_service.append_result(str(result), manifest_collections=["Hero"], target_scene=scene,
                                        game_type="WUTHERING_WAVES")
        appended = ""
    except Exception as error:  # noqa: BLE001 - reported as the failed check below
        appended = "%s: %s" % (type(error).__name__, error)
    rig = bpy.data.objects.get("Hero")
    gate.check("J1 Set Up Character appends the character into the scene", not appended and rig is not None
               and rig.name in scene.objects, appended)
    if rig is None:
        gate.finish()
        return
    reason = character.pick(bpy.context, rig)
    gate.check("J1 the character can be picked", not reason, reason)
    fps = scene.render.fps / scene.render.fps_base
    gate.check("J1 after Set Up Character the scene runs at %d fps (D-6)" % SHOT_FPS, abs(fps - SHOT_FPS) < 1e-6,
               "%.3g fps" % fps)

    # ---- 2. a song and Make Dance
    song = invariants.beat_song(WORK / "song.wav", bpm=SONG_BPM, seconds=12.0)   # Dance needs a few bars
    editor = scene.sequence_editor_create()
    editor.strips.new_sound("Song", str(song), 1, scene.frame_start)
    scene.frame_end = scene.frame_start + int(round(3.0 * fps)) - 1
    scene.ky_bounce_follow = True
    ok, text = invariants.press("kyoushvi.make_bounce")
    gate.check("J2 Make Dance follows the song", ok, text)
    tempo = scene.ky_bounce_info
    found = float(tempo.split()[0]) if tempo and tempo.split()[0].replace(".", "", 1).isdigit() else 0.0
    gate.check("J2 the dance's tempo is the song's (%d BPM, within 1 BPM)" % SONG_BPM, abs(found - SONG_BPM) <= 1.0,
               tempo)
    vocal = vocal_file()
    scene.frame_current = scene.frame_start
    ok, text = invariants.press("kyoushvi.lipsync", filepath=str(vocal))
    from setup_wizard.kyoushvi import face_sliders, keyops
    holder = face_sliders.holder(rig)
    curve = keyops.find_fcurve(rig, (holder.path_from_id() if holder else "") + '["kyf_A"]', 0)
    gate.check("J2 Make Lipsync keys the mouth from the vocal", ok and curve is not None
               and len(curve.keyframe_points) > 3, text)

    # ---- 3. Shot Ready and a 1 s render
    ok, text = invariants.press("kyoushvi.make_shot_ready")
    camera = scene.camera
    gate.check("J3 Make Shot Ready makes a camera", ok and camera is not None and camera.type == "CAMERA", text)
    if camera is None:
        gate.finish()
        return
    render = scene.render
    gate.check("J3 the shot is 9:16", render.resolution_x * 16 == render.resolution_y * 9,
               (render.resolution_x, render.resolution_y))
    fps = render.fps / render.fps_base
    scene.frame_end = scene.frame_start + int(round(SECONDS * fps)) - 1
    render.resolution_percentage = 25
    render.filepath = str(WORK / "journey_")
    gate.check("J3 the output is a video file (MP4)", render.image_settings.media_type == "VIDEO"
               and render.ffmpeg.format == "MPEG4", (render.image_settings.media_type, render.ffmpeg.format))
    rendering = time.perf_counter()
    try:
        bpy.ops.render.render(animation=True)
        rendered = ""
    except RuntimeError as error:
        rendered = str(error)
    movie = Path(bpy.path.abspath(render.frame_path(frame=scene.frame_start)))
    seconds = time.perf_counter() - rendering
    gate.check("J4 the 1 s short renders to an MP4", not rendered and movie.is_file() and movie.stat().st_size > 0,
               "%s (%s, %.1f s)" % (movie.name, rendered or "%d bytes" % (movie.stat().st_size if movie.is_file()
                                                                         else 0), seconds))
    if not movie.is_file():
        gate.finish()
        return

    # ---- 4. the file itself
    facts = probe(movie)
    print("INFO probe %s" % facts, flush=True)
    frame = 1.0 / fps
    gate.check("J5 the video lasts %.0f s (within 1 frame)" % SECONDS, abs(facts["seconds"] - SECONDS) <= frame + 1e-6,
               "%d frames at %.3g fps = %.3f s" % (facts["frames"], facts["fps"], facts["seconds"]))
    gate.check("J5 the video plays at the scene's fps", abs(facts["fps"] - fps) < 1e-3, "%.3g vs %.3g" % (
        facts["fps"], fps))
    gate.check("J5 the video is %d fps (D-6)" % SHOT_FPS, abs(facts["fps"] - SHOT_FPS) < 1e-3, "%.3g fps" % facts["fps"])
    gate.check("J6 the MP4 has a sound track (samplerate above 0)", facts["samplerate"] > 0,
               facts["note"] or "%d Hz" % facts["samplerate"])
    gate.check("J6 the sound is as long as the video (within 1 frame)",
               facts["samplerate"] > 0 and abs(facts["sound_seconds"] - facts["seconds"]) <= frame + 1e-3,
               "sound %.3f s, video %.3f s" % (facts["sound_seconds"], facts["seconds"]))

    # ---- 5. framing on every rendered frame
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    rows = frame_points(scene, rig, frames)
    view = metrics.camera_of(scene)
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    worst = 0.0
    for frame, (corners, head) in zip(frames, rows):
        scene.frame_set(frame)
        view = metrics.camera_of(scene)
        for point in corners + [head]:
            ours = metrics.camera_view(view, point)
            blender = world_to_camera_view(scene, camera, Vector(point))
            worst = max(worst, max(abs(a - b) for a, b in zip(ours, blender)))
    gate.check("J7 qa.metrics.camera_view gives Blender's own camera coordinates", worst < 1e-5, "%.2g" % worst)
    inside = [metrics.inside_share(metrics.camera_of(scene), corners) for corners, _head in rows]
    gate.check("J7 the whole character is in the frame on every frame", min(inside) == 1.0,
               "lowest share %.2f" % min(inside))
    safe = [metrics.inside_share(metrics.camera_of(scene), [head], metrics.SHORT_SAFE_ZONE) for _c, head in rows]
    gate.check("J7 the head stays inside the short-video safe zone on every frame", min(safe) == 1.0,
               "frames outside: %d" % sum(1 for s in safe if s < 1.0))
    print("INFO journey took %.0f s" % (time.perf_counter() - started), flush=True)
    gate.finish()


main()
