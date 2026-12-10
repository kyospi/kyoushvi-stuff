# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-03: the Next step card, fps first. Spec: docs/kyoushvi/specs/U-03.md. Findings: UX-06, UX-V3, PRODUCT-03.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_03_next_step_blender.py

A scripted journey from an empty scene to a dancing, lip-synced MP4, driven only by the card: at every state the
test reads the one step the card shows, checks with its own predicates (not the module's) that the step is not
done and that every step before it is done, presses the card's fix (a file dialog counts one more click), and stops
when the card is empty. Pieces of the P0-14 journey (tests/kyoushvi/p0_journey_blender.py) are reused: the
synthetic Hero appended by Set Up Character's own last step, the sung vocal, the beat song, the MP4 probe.
"""
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="u_03_next_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants  # noqa: E402

MAX_CLICKS = 12          # ROADMAP U-03 / UX-06 verify: empty scene to a dancing, lip-synced MP4 in 12 clicks or fewer
MAX_JOURNEY_S = 300.0    # ROADMAP U-03: and 5 minutes or less
MAX_DRAW_MS = 3.0        # X-03 rule: <= 3 ms per sidebar redraw
FPS_CHOICES = (24, 30, 60)   # U-03 / D-6: the fps question offers 24, 30 and 60
DEFAULT_FPS = 30             # D-6: 30 for shorts
SONG_SECONDS = 5.0       # Dance finds a beat in 4 s or more
ORDER = ("CHARACTER", "FPS", "SONG", "RANGE", "MOTION", "LIPSYNC", "FRAME", "SAVE", "VIDEO")

failures = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  [%s]" % (detail,)), flush=True)
    if not ok:
        failures.append(name)


# ---------------------------------------------------------------- P0-14 pieces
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
        for holder in list(obj.users_collection):
            holder.objects.unlink(obj)
        collection.objects.link(obj)
    path = WORK / "hero_setup.blend"
    bpy.data.libraries.write(str(path), {collection}, fake_user=True)
    return path


def vocal_file():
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


def sound_rate(path):
    """Samplerate of the movie's sound track (0: none), as P0-14 probes it."""
    lab = bpy.data.scenes.new("u03 probe")
    editor = lab.sequence_editor_create()
    try:
        strip = editor.strips.new_sound("probe", str(path), 1, 1)
        rate = strip.sound.samplerate if strip.sound is not None else 0
    except RuntimeError:
        rate = 0
    bpy.data.scenes.remove(lab)
    return rate


# ---------------------------------------------------------------- a layout that records
class _Props:
    pass


class Layout:
    def __init__(self, log=None):
        self.log = log if log is not None else []
        self.enabled = True
        self.alert = False
        self.scale_y = 1.0
        self.scale_x = 1.0

    def _child(self, *_a, **_k):
        return Layout(self.log)

    column = row = box = split = _child

    def label(self, text="", icon="NONE", **_k):
        self.log.append(("label", text, icon))

    def operator(self, idname, text=None, icon="NONE", depress=False, **_k):
        props = _Props()
        self.log.append(("operator", idname, text, props, depress))
        return props

    def prop(self, data, name, **_k):
        self.log.append(("prop", name))

    def separator(self, **_k):
        pass

    def __getattr__(self, _name):
        return lambda *a, **k: None


def card(context):
    from setup_wizard.kyoushvi import next_step
    layout = Layout()
    next_step.draw_card(layout, context)
    return layout.log


# ---------------------------------------------------------------- the test's own truth (not the module's checks)
def rig_now():
    from setup_wizard.kyoushvi import character
    return character.current(bpy.context)


def song_strips(scene):
    editor = scene.sequence_editor
    return [s for s in (editor.strips_all if editor else []) if s.get("ky_song")]


def inside_camera(scene, rig):
    """Every vertex of the character's meshes, at the current frame, inside the camera's picture."""
    from bpy_extras.object_utils import world_to_camera_view
    camera = scene.camera
    if camera is None:
        return False
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in scene.objects:
        if obj.type == "MESH" and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers):
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            points += [evaluated.matrix_world @ v.co for v in mesh.vertices]
            evaluated.to_mesh_clear()
    if not points:
        return False
    for point in points:
        x, y, z = world_to_camera_view(scene, camera, point)
        if z <= 0 or not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            return False
    return True


def video_path(scene):
    return Path(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start)))


def truth(scene):
    """{step id: done?} measured directly from the scene."""
    from setup_wizard.kyoushvi import results
    rig = rig_now()
    songs = song_strips(scene)
    done = {"CHARACTER": rig is not None}
    made = rig is not None and any(results.has_result(rig, f) for f in (results.WALK, results.DANCE, results.LIPSYNC))
    done["FPS"] = "ky_fps_chosen" in scene or made
    done["SONG"] = bool(songs)
    if songs:
        first, last = int(songs[0].left_handle), int(songs[0].right_handle) - 1
        done["RANGE"] = first <= scene.frame_start and scene.frame_end <= last
    else:
        done["RANGE"] = False
    done["MOTION"] = rig is not None and (results.has_result(rig, results.WALK)
                                          or results.has_result(rig, results.DANCE))
    done["LIPSYNC"] = rig is not None and results.has_result(rig, results.LIPSYNC)
    done["FRAME"] = rig is not None and inside_camera(scene, rig)
    done["SAVE"] = bool(bpy.data.filepath) and not bpy.data.is_dirty
    movie = video_path(scene)
    done["VIDEO"] = (movie.is_file() and bool(bpy.data.filepath)
                     and movie.stat().st_mtime >= os.path.getmtime(bpy.data.filepath))
    return done


def press_fix(sid, scene, files):
    """Press what the card's fix button does; returns the clicks it takes (a file dialog is one more)."""
    from setup_wizard.services.isolation import isolation_service
    if sid == "CHARACTER":   # Set Up Character's own last step (the worker itself runs in another Blender)
        isolation_service.append_result(str(files["result"]), manifest_collections=["Hero"], target_scene=scene,
                                        game_type="WUTHERING_WAVES")
        return 2              # Set Up Character... + the folder in the file browser
    if sid == "FPS":
        bpy.ops.kyoushvi.next_step_fps(fps=DEFAULT_FPS)
        return 1
    if sid == "SONG":
        bpy.ops.kyoushvi.add_song(filepath=str(files["song"]))
        return 2              # Add Song... + the file
    if sid == "RANGE":
        bpy.ops.kyoushvi.fit_song()
        return 1
    if sid == "MOTION":
        bpy.ops.kyoushvi.make_bounce()
        return 1
    if sid == "LIPSYNC":
        bpy.ops.kyoushvi.lipsync(filepath=str(files["vocal"]))
        return 2              # Lipsync... + the file
    if sid == "FRAME":
        bpy.ops.kyoushvi.make_shot_ready()
        return 1
    if sid == "SAVE":
        bpy.ops.wm.save_as_mainfile(filepath=str(WORK / "short.blend"))
        return 2              # Save + Save As in the file browser (a new file)
    if sid == "VIDEO":
        scene.render.resolution_percentage = 10   # test speed only; Shot Ready's output settings stay
        bpy.ops.render.render(animation=True)
        return 1
    raise ValueError("unknown step %r" % sid)


def journey(files):
    from setup_wizard.kyoushvi import animate_ui, next_step
    scene = bpy.context.scene
    run = {"clicks": 0, "shown": [], "shown_done": [], "out_of_order": [], "drawn_wrong": [], "fixes": {},
           "fps_card": None}
    started = time.perf_counter()
    for _turn in range(len(ORDER) + 4):
        animate_ui.invalidate_draw_cache()
        step = next_step.next_step(bpy.context)
        log = card(bpy.context)
        if step is None:
            check("N1 the card draws nothing when the journey is done", not log, log)
            break
        sid = step.id
        run["shown"].append(sid)
        state = truth(scene)
        if state.get(sid, True):
            run["shown_done"].append((sid, state))
        first_open = next((s for s in ORDER if not state[s]), None)
        if first_open != sid:
            run["out_of_order"].append((sid, first_open))
        ops = [entry for entry in log if entry[0] == "operator"]
        if not ops or not any(entry[0] == "label" for entry in log):
            run["drawn_wrong"].append((sid, log))
        run["fixes"][sid] = [entry[1] for entry in ops if entry[1] != "kyoushvi.next_step_skip"]
        if sid == "FPS":
            run["fps_card"] = ops
        run["clicks"] += press_fix(sid, scene, files)
    run["seconds"] = time.perf_counter() - started
    return run


def check_undo(fixes):
    bad = []
    for sid, ids in fixes.items():
        if len(ids) != (3 if sid == "FPS" else 1):   # the fps step: one button per rate, each one step
            bad.append((sid, ids))
        for idname in ids:
            module, name = idname.split(".")
            cls = getattr(bpy.types, "%s_OT_%s" % (module.upper(), name), None)   # the registered Python class
            # Set Up Character pushes its own 'Set Up Character' undo step (hooks.finish_setup); saving and
            # rendering change no data, so they make no undo step.
            if "UNDO" not in getattr(cls, "bl_options", set()) and idname not in ("kyoushvi.setup_character", "wm.save_mainfile",
                                                               "render.render"):
                bad.append((sid, idname))
    check("N6 every fix is one operator with one undo step", not bad and fixes, bad or fixes)


def check_memo(scene):
    from setup_wizard.kyoushvi import animate_ui, next_step
    times = []
    for _ in range(60):
        began = time.perf_counter()
        card(bpy.context)
        times.append((time.perf_counter() - began) * 1000.0)
    warm = statistics.median(times[10:])
    print("INFO warm card draw %.3f ms (median), first %.3f ms" % (warm, times[0]), flush=True)
    check("N7 a warm card draw takes <= %.0f ms (X-03)" % MAX_DRAW_MS, warm <= MAX_DRAW_MS, "%.3f ms" % warm)
    animate_ui.reset_draw_cache_stats()
    card(bpy.context)
    card(bpy.context)
    check("N7 a second redraw is a memo hit", animate_ui.draw_cache_stats()["hits"] >= 1,
          animate_ui.draw_cache_stats())
    del scene["ky_fps_chosen"]          # no depsgraph update, no invalidate: the key must see it
    step = next_step.next_step(bpy.context)
    check("N7 the fps marker is in the memo key (a made dance counts as chosen)", step is None, step and step.id)
    scene.frame_end = scene.frame_end + 600   # past the song's end, no invalidate call
    step = next_step.next_step(bpy.context)
    check("N7 the frame range is in the memo key", step is not None and step.id == "RANGE", step and step.id)
    bpy.ops.kyoushvi.fit_song()
    bpy.ops.kyoushvi.next_step_fps(fps=60)   # set_frame_rate keeps a fitted scene on the song (S1-80)
    check("N8 picking 60 fps on the card keeps the scene as long as the song",
          scene.render.fps == 60 and scene["ky_fps_chosen"] == 60 and abs(
              (scene.frame_end - scene.frame_start + 1) / 60.0 - SONG_SECONDS) < 2.0 / 60.0,
          (scene.render.fps, scene.frame_start, scene.frame_end))


def main():
    invariants.enable_addon()
    try:
        from setup_wizard.kyoushvi import next_step  # noqa: F401
    except ImportError as error:
        check("N0 setup_wizard.kyoushvi.next_step exists", False, error)
        return
    files = {"result": result_file(), "song": invariants.beat_song(WORK / "song.wav", bpm=120.0,
                                                                   seconds=SONG_SECONDS),
             "vocal": vocal_file()}
    bpy.ops.wm.read_homefile(use_empty=True)
    invariants.enable_addon()
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 60, 1.0    # the trap UX-V3 names: a 60 fps scene
    scene.render.filepath = str(WORK / "short_")
    run = journey(files)
    from setup_wizard.kyoushvi import next_step, results
    shown, clicks = run["shown"], run["clicks"]
    print("INFO steps shown: %s; clicks %d; %.1f s" % (" > ".join(shown), clicks, run["seconds"]), flush=True)
    check("N1 the journey ends with an empty card", next_step.next_step(bpy.context) is None, shown)
    check("N2 empty scene to a dancing, lip-synced MP4 in <= %d clicks (ROADMAP U-03)" % MAX_CLICKS,
          clicks <= MAX_CLICKS and shown and shown[-1] == "VIDEO", "%d clicks: %s" % (clicks, shown))
    check("N2 the scripted journey takes <= 5 minutes (ROADMAP U-03)", run["seconds"] <= MAX_JOURNEY_S,
          "%.1f s" % run["seconds"])
    check("N3 the card never shows a done step", not run["shown_done"], run["shown_done"])
    check("N3 the card shows the first unmet step, in journey order", not run["out_of_order"], run["out_of_order"])
    check("N3 each step draws a short line and its fix", not run["drawn_wrong"], run["drawn_wrong"])
    check("N3 every step was shown once", len(shown) == len(set(shown)), shown)
    rig = rig_now()
    movie = video_path(scene)
    check("N4 the character dances", rig is not None and results.has_result(rig, results.DANCE))
    check("N4 the character is lip-synced", rig is not None and results.has_result(rig, results.LIPSYNC))
    check("N4 the MP4 exists and has a sound track", movie.is_file() and sound_rate(movie) > 0, movie)
    fps_card = run["fps_card"]
    fps = scene.render.fps / scene.render.fps_base
    check("N5 after setup the card asks for the fps with 24 / 30 / 60 (UX-V3)",
          fps_card is not None and [getattr(p[3], "fps", None) for p in fps_card] == list(FPS_CHOICES), fps_card)
    check("N5 30 fps is marked as the default (D-6)",
          fps_card is not None and [p[4] for p in fps_card] == [c == DEFAULT_FPS for c in FPS_CHOICES], fps_card)
    check("N5 the short is %d fps" % DEFAULT_FPS, abs(fps - DEFAULT_FPS) < 1e-6, fps)
    check_undo(run["fixes"])
    check_memo(scene)


try:
    main()
except Exception as error:  # noqa: BLE001 - a crash is a failed test, printed and counted
    import traceback
    traceback.print_exc()
    check("N9 the test ran to the end", False, "%s: %s" % (type(error).__name__, error))
print("u_03_next_step: %d failed" % len(failures), flush=True)
sys.exit(1 if failures else 0)
