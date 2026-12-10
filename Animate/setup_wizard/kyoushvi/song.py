# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The Song slot (S1-80): one song for the short, its length, its beat, and what the video plays.

- Add Song puts the song on the timeline (at the scene's first frame, or where the old song started) on the lowest
  free channel, marks the strip as the Song slot's (strip["ky_song"]) and makes the scene exactly as long as the
  song, so Dance, Hair & cloth, Chest, Magic and the render cover all of it. The song is seconds, not frames: when
  Shot options changes the frame rate, a scene that was as long as the song stays so (shorts_ready.set_frame_rate).
- Dance takes its beat from the song (beat_source says from which file it really comes, with a warning when that is
  a vocal stem or the reference video).
- While a render runs, the vocal stem lipsync put on the timeline and the reference video's sound are muted when a
  song plays, so the MP4 has the song once and no doubled vocal (render_init; render_complete, render_cancel and,
  after a crash, load_post put them back). Without a song nothing is muted: what plays in the timeline is heard.
- render_sound(scene) says in one line what the video will sound like (Render tab).

Nothing here reads or writes keys: the song is scene data (a sound strip and the frame range).
Spec: docs/kyoushvi/specs/S1-80.md. Findings: SETUP-04, PRODUCT-01, PRODUCT-04.
"""
import json
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import StringProperty
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, character, jobs, timebase

SONG_STRIP = "Animate Song"
MARK = "ky_song"                      # on the strip: True for the Song slot's strip (it survives a rename)
MUTED_KEY = "_ky_song_render_muted"   # on the scene: names of the strips muted for the render that is running
AUDIO_EXTENSIONS = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".opus", ".wma")
MAX_CHANNEL = 128                     # Blender's sequencer has 128 channels

SONG, VOCAL, REFERENCE, MIX, NONE, SILENT, FRAMES = "SONG", "VOCAL", "REFERENCE", "MIX", "NONE", "SILENT", "FRAMES"


# ---------------------------------------------------------------- the slot
def songs(scene):
    """Every strip marked as the Song slot's, first one first (a duplicated strip keeps the mark)."""
    editor = scene.sequence_editor
    if editor is None:
        return []
    marked = [s for s in editor.strips_all if s.type == "SOUND" and s.get(MARK)]
    return sorted(marked, key=lambda s: (s.name != SONG_STRIP, s.frame_start, s.channel))


def strip(scene):
    """The song's strip, or None."""
    found = songs(scene)
    return found[0] if found else None


def is_song(item):
    return item is not None and bool(item.get(MARK))


def song_path(item):
    sound = item.sound if item is not None else None
    return bpy.path.abspath(sound.filepath) if sound is not None and sound.filepath else ""


def file_name(item):
    path = song_path(item)
    return os.path.basename(path) if path else (item.name if item is not None else "")


def frame_range(scene):
    """(first, last) frame the song plays on, or None without a song."""
    item = strip(scene)
    if item is None:
        return None
    return int(item.left_handle), int(item.right_handle) - 1


def seconds(scene):
    """How long the song plays, in seconds at the scene's frame rate (0.0 without a song)."""
    item = strip(scene)
    return timebase.seconds(item.duration, scene) if item is not None else 0.0


def is_fitted(scene):
    """True when the scene starts and ends with the song."""
    span = frame_range(scene)
    return span is not None and (scene.frame_start, scene.frame_end) == span


def fit_range(scene):
    """Make the scene start and end with the song. Returns (first, last), or None without a song."""
    span = frame_range(scene)
    if span is None:
        return None
    first, last = span
    scene.frame_start = first
    scene.frame_end = max(last, first)
    return first, scene.frame_end


def _overlaps(item, channel, first, end):
    return item.channel == channel and item.left_handle < end and item.right_handle > first


def _lowest_free_channel(editor, new):
    """The lowest channel with nothing on it while the new strip plays (top-level strips only, as Blender checks)."""
    others = [s for s in editor.strips if s != new]
    for channel in range(1, new.channel):
        if not any(_overlaps(s, channel, new.left_handle, new.right_handle) for s in others):
            return channel
    return new.channel


def _drop(editor, item):
    sound = item.sound
    editor.strips.remove(item)
    if sound is not None and sound.users == 0:
        bpy.data.sounds.remove(sound)


def add(scene, path):
    """Put the song on the timeline (replacing the slot's old one) and fit the scene to it. Returns the strip.

    Raises ValueError, before anything changes, for a missing file or one Blender hears no sound in."""
    path = os.path.abspath(bpy.path.abspath(path))
    name = os.path.basename(path)
    if not os.path.isfile(path):
        raise ValueError("The song file was not found: %s" % name)
    editor = scene.sequence_editor_create()
    old = songs(scene)
    start = int(old[0].frame_start) if old else scene.frame_start
    channel = min(max((s.channel for s in editor.strips_all), default=0) + 1, MAX_CHANNEL)
    try:
        new = editor.strips.new_sound(SONG_STRIP, path, channel, start)
    except RuntimeError as error:
        raise ValueError("Blender cannot read sound from %s (%s)" % (name, str(error).strip())) from error
    if new.sound is None or new.sound.samplerate <= 0:
        _drop(editor, new)
        raise ValueError("%s has no sound to play" % name)
    new[MARK] = True
    new.show_waveform = True
    for item in old:
        _drop(editor, item)
    new.name = SONG_STRIP
    lowest = _lowest_free_channel(editor, new)
    if lowest < new.channel:
        new.channel = lowest
    fit_range(scene)
    return new


def remove(scene):
    """Take the song off the timeline. The frame range stays. Returns how many strips were removed."""
    editor = scene.sequence_editor
    found = songs(scene)
    for item in found:
        _drop(editor, item)
    return len(found)


# ---------------------------------------------------------------- what plays
def _plays(item):
    return item is not None and item.type == "SOUND" and not item.mute and item.sound is not None


def vocal_strips(scene):
    """The vocal stems lipsync put on the timeline (never the song itself)."""
    from setup_wizard.kyoushvi import lipsync
    return [item for item in lipsync.sound_strips(scene) if not is_song(item)]


def reference_strip(scene):
    from setup_wizard.kyoushvi import reference
    item = reference.sound_strip(scene)
    return None if is_song(item) else item


def render_mutes(scene):
    """The strips a render mutes: the vocal stems and the reference video's sound, while a song plays."""
    if not _plays(strip(scene)):
        return []
    found = []
    for item in vocal_strips(scene) + [reference_strip(scene)]:
        if _plays(item) and item not in found:
            found.append(item)
    return found


def render_sound(scene):
    """(kind, text) of what the rendered video will sound like."""
    render = scene.render
    if render.image_settings.media_type != "VIDEO" or render.image_settings.file_format != "FFMPEG":
        return FRAMES, "No sound: image frames carry none"
    if render.ffmpeg.audio_codec == "NONE":
        return SILENT, "No sound: the video has no audio track (Make Shot Ready adds one)"
    song = strip(scene)
    if _plays(song):
        muted = render_mutes(scene)
        return SONG, "Sound: %s%s" % (file_name(song), " · vocal and reference muted while rendering" if muted else "")
    editor = scene.sequence_editor
    playing = [item for item in (editor.strips_all if editor else []) if _plays(item)]
    if not playing:
        return NONE, "No sound on the timeline: the video will be silent"
    vocals = set(vocal_strips(scene))
    reference = reference_strip(scene)
    if all(item in vocals for item in playing):
        return VOCAL, "Sound: only the vocal stem (%s)" % ", ".join(file_name(item) for item in playing)
    if all(item == reference for item in playing):
        return REFERENCE, "Sound: the reference video's sound"
    return MIX, "Sound: " + ", ".join(file_name(item) for item in playing)


def beat_source(scene):
    """(strip or None, warning) for where Dance reads the beat. The warning is "" when that is fine."""
    from setup_wizard.kyoushvi import bounce
    if not getattr(scene, "ky_bounce_follow", True):
        return None, ""
    found = bounce.sound_strip(scene)
    song = strip(scene)
    if found is None or song is None or found == song:
        return found, ""
    if found in set(vocal_strips(scene)):
        return found, "Dance follows %s (the vocal stem), not the song" % file_name(found)
    if found == reference_strip(scene):
        return found, "Dance follows the reference video's sound, not the song"
    return found, "Dance follows %s, not the song" % file_name(found)


# ---------------------------------------------------------------- the render
def _mute_for_render(scene):
    muted = render_mutes(scene)
    for item in muted:
        item.mute = True
    if muted:
        scene[MUTED_KEY] = json.dumps(sorted({item.name for item in muted} | set(_muted_names(scene))))
    return muted


def _muted_names(scene):
    try:
        names = json.loads(scene.get(MUTED_KEY, "[]"))
    except (TypeError, ValueError):
        # Damaged by hand: the strips it named cannot be found again, so the user has to unmute them.
        activity.log(bpy.context, activity.WARNING, "Animate could not read which strips the last render muted in "
                     "%s: check the vocal and reference sound in the timeline" % scene.name)
        return []
    return [name for name in names if isinstance(name, str)]


def restore_after_render(scene):
    """Unmute what the render muted. Returns how many strips were given their sound back."""
    if MUTED_KEY not in scene:
        return 0
    editor = scene.sequence_editor
    back = 0
    for name in _muted_names(scene):
        item = editor.strips_all.get(name) if editor is not None else None
        if item is not None and item.mute:
            item.mute = False
            back += 1
    del scene[MUTED_KEY]
    return back


def _scene_of(args):
    first = args[0] if args else None
    return first if isinstance(first, bpy.types.Scene) else bpy.context.scene


@persistent
def _on_render_init(*args):
    scene = _scene_of(args)
    if scene is not None:
        _mute_for_render(scene)


@persistent
def _on_render_done(*_args):
    for scene in bpy.data.scenes:
        restore_after_render(scene)


@persistent
def _on_load_post(*_args):
    # A render that crashed or was killed left the vocal muted in the saved file: give it its sound back.
    back = sum(restore_after_render(scene) for scene in bpy.data.scenes)
    if back:
        activity.log(bpy.context, activity.INFO, "The vocal and reference sound muted by a render that did not "
                                                 "finish play again (%d strip%s)" % (back, "" if back == 1 else "s"))


_HANDLERS = (("render_init", _on_render_init), ("render_complete", _on_render_done),
             ("render_cancel", _on_render_done), ("load_post", _on_load_post))


# ---------------------------------------------------------------- Blender glue
def _no_rigs(_operator, _context):
    return []   # the song is scene data: the transaction holds the strips and the frame range


class _SongOperator:
    @classmethod
    def poll(cls, context):
        if jobs.busy():
            cls.poll_message_set(jobs.busy_text())
            return False
        return context.scene is not None


class KYOUSHVI_OT_AddSong(_SongOperator, Operator):
    bl_idname = "kyoushvi.add_song"
    bl_label = "Add Song"
    bl_description = (
        "Pick the song for this short. It goes on the timeline from the first frame and the scene becomes as long "
        "as the song, so Dance follows its beat and the video plays it. While rendering, the vocal stem and the "
        "reference video's sound are muted so the song is heard once"
    )
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default=";".join("*" + ext for ext in AUDIO_EXTENSIONS), options={"HIDDEN"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    @character.transaction(owners=_no_rigs)
    def execute(self, context):
        scene = context.scene
        if not self.filepath:
            self.report({"WARNING"}, "Pick a song file first")
            return {"CANCELLED"}
        try:
            item = add(scene, self.filepath)
        except ValueError as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, "Song: %s, %s. The scene is frames %d-%d now" % (
            file_name(item), timebase.describe(seconds(scene), scene), scene.frame_start, scene.frame_end))
        return {"FINISHED"}


class KYOUSHVI_OT_RemoveSong(_SongOperator, Operator):
    bl_idname = "kyoushvi.remove_song"
    bl_label = "Remove Song"
    bl_description = ("Take the song off the timeline. The scene keeps its length, and the song file on your disk "
                      "is not touched")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if strip(context.scene) is None:
            cls.poll_message_set("There is no song to remove")
            return False
        return True

    @character.transaction(owners=_no_rigs)
    def execute(self, context):
        name = file_name(strip(context.scene))
        remove(context.scene)
        self.report({"INFO"}, "Song removed: %s" % name)
        return {"FINISHED"}


class KYOUSHVI_OT_FitSong(_SongOperator, Operator):
    bl_idname = "kyoushvi.fit_song"
    bl_label = "Fit to Song"
    bl_description = ("Make the scene start and end with the song, so Dance, Hair & cloth, Magic and the video "
                      "cover all of it")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if not super().poll(context):
            return False
        if strip(context.scene) is None:
            cls.poll_message_set("Add a song first")
            return False
        return True

    @character.transaction(owners=_no_rigs)
    def execute(self, context):
        scene = context.scene
        first, last = fit_range(scene)
        self.report({"INFO"}, "The scene is frames %d-%d, as long as the song" % (first, last))
        return {"FINISHED"}


def draw_song(layout, context):
    """The Song slot: add or replace the song, its length, the beat Dance reads, and a Fit button when needed."""
    scene = context.scene
    column = layout.column(align=True)
    item = strip(scene)
    if item is None:
        column.operator(KYOUSHVI_OT_AddSong.bl_idname, text="Add Song...", icon="SOUND")
        activity.draw_wrapped(column, context, "BLANK1", "The scene gets as long as the song; Dance follows its beat")
        return
    row = column.row(align=True)
    row.label(text="%s · %s" % (file_name(item), timebase.describe(seconds(scene), scene)), icon="SOUND")
    row.operator(KYOUSHVI_OT_AddSong.bl_idname, text="", icon="FILEBROWSER")
    row.operator(KYOUSHVI_OT_RemoveSong.bl_idname, text="", icon="X")
    if item.mute:
        activity.draw_wrapped(column, context, "ERROR", "The song is muted in the timeline: it is not heard",
                              alert=True)
    if not is_fitted(scene):
        scene_seconds = timebase.duration(scene)
        row = column.row(align=True)
        row.alert = True
        row.label(text="Scene %.1f s, song %.1f s" % (scene_seconds, seconds(scene)), icon="TIME")
        row.operator(KYOUSHVI_OT_FitSong.bl_idname, icon="ARROW_LEFTRIGHT")
    found, warning = beat_source(scene)
    if warning:
        activity.draw_wrapped(column, context, "ERROR", warning, alert=True)
    elif found is not None:
        activity.draw_wrapped(column, context, "PLAY_SOUND", "Beat from: %s" % file_name(found))


def draw_sound(layout, context):
    """One line for the Render tab: what the video will sound like."""
    kind, text = render_sound(context.scene)
    icon = {SONG: "SOUND", VOCAL: "OUTLINER_DATA_SPEAKER", REFERENCE: "FILE_MOVIE", MIX: "SPEAKER"}.get(kind,
                                                                                                  "MUTE_IPO_ON")
    activity.draw_wrapped(layout, context, icon, text, alert=kind == SILENT)


_CLASSES = (KYOUSHVI_OT_AddSong, KYOUSHVI_OT_RemoveSong, KYOUSHVI_OT_FitSong)


def register():
    """Its own part in kyoushvi/__init__ (after shorts_ready). Safe to call twice."""
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if function not in handlers:
            handlers.append(function)


def unregister():
    for name, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if function in handlers:
            handlers.remove(function)
    if isinstance(bpy.data, bpy.types.BlendData):   # not while Blender is still starting up
        for scene in bpy.data.scenes:
            restore_after_render(scene)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
