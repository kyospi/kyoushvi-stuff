# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Reference media: drag a video or picture in and animate against it (F3.4).

- Drop a video or image onto the 3D viewport (a FileHandler), or click Add Reference... in the Animate tab.
- By default it docks on the left of the 3D view (the 3D view is split, the left part becomes a Movie Clip
  Editor fitted to the media; Kyoushvi asked for this instead of a pop-up window). "Window" shows it in a window
  of its own instead, which can be moved to another screen. Either way it plays in step with the timeline.
- By default the first frame of the media sits on frame 1; Start Frame moves it.
- A video's sound goes on the timeline (a sound strip at the same start frame), because the Movie Clip
  Editor only shows pictures. The Sound toggle mutes that strip (it stays on the timeline), so the video's
  sound does not play over a lipsync vocal or a song; Beat Bounce also listens to another sound first.
- Optional: show it behind the character in the camera view, and give the scene the video's frame rate.
Spec: docs/kyoushvi/specs/F3.4.md.
"""
import os
import time

import bpy
from bpy.app.handlers import persistent
from bpy.props import CollectionProperty, StringProperty
from bpy.types import FileHandler, OperatorFileListElement
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity

VIDEO = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".gif")
IMAGE = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
_EXTENSIONS = ";".join(VIDEO + IMAGE)
_PROP = "ky_reference"          # on the clip: marks it as Animate's reference
SOUND_STRIP = "Animate Reference Sound"
_SOUND_WANTED = "_ky_ref_sound"  # on the scene: Sound on or muted while there is no strip (a picture, no file yet)
PROXY_RENDER_SIZE = "PROXY_50"   # 50% proxy keeps Fast preview playback near full speed (X-06, PERF-15)
PROXY_POLL_INTERVAL = 1.0        # light watch timer interval in seconds (never a busy loop; B-34)
PROXY_START_TIMEOUT = 15.0       # warn in Activity if no proxy or partial file appears after starting a build
PROXY_BUILD_TIMEOUT = 600.0      # upper bound before giving up on a stalled proxy job
_watching = {}                   # clip.name -> {"started": float, "saw_partial": bool, "filepath": str}


def reference_clip(scene):
    clip = bpy.data.movieclips.get(scene.ky_ref_clip) if scene.ky_ref_clip else None
    return clip


def _prime_movie(clip):
    """Open Blender's internal movie decoder handle (clip->anim) so clip.rebuild_proxy actually runs (B-34)."""
    if clip is None or clip.source != "MOVIE":
        return 0.0
    # Reading clip.fps calls BKE_movieclip_get_fps -> movieclip_open_anim_file. Without this,
    # bpy.ops.clip.rebuild_proxy silently writes nothing while still returning {'FINISHED'} in Blender 5.2.
    return float(clip.fps)


def configure_proxy(clip):
    """Enable only the 50% proxy on a movie clip so playback avoids full-resolution video decode (X-06)."""
    if clip is None or clip.source != "MOVIE":
        return False
    clip.use_proxy = True
    proxy = clip.proxy
    proxy.build_25 = False
    proxy.build_50 = True
    proxy.build_75 = False
    proxy.build_100 = False
    proxy.build_undistorted_25 = False
    proxy.build_undistorted_50 = False
    proxy.build_undistorted_75 = False
    proxy.build_undistorted_100 = False
    _prime_movie(clip)
    return True


def proxy_dir(clip):
    """Path where Blender stores the 50% proxy next to the video file (BL_proxy/<filename>/proxy_50), or ''."""
    if clip is None or clip.source != "MOVIE" or not clip.filepath:
        return ""
    if clip.use_proxy_custom_directory and clip.proxy.directory:
        custom = bpy.path.abspath(clip.proxy.directory)
        if custom:
            return os.path.join(custom, "proxy_50")
    filepath = bpy.path.abspath(clip.filepath)
    if not filepath:
        return ""
    base_dir = os.path.dirname(filepath)
    name = os.path.basename(filepath)
    return os.path.join(base_dir, "BL_proxy", name, "proxy_50")


def _is_finished_proxy_file(entry):
    """True for a completed 50% movie proxy (e.g. proxy_50.avi), excluding in-progress proxy_50_part.avi."""
    if not entry.is_file():
        return False
    if os.path.splitext(entry.name)[0].lower() != "proxy_50":
        return False
    return entry.stat().st_size > 0


def _proxy_partial_exists(clip):
    """True while Blender's background proxy writer has an in-progress proxy_50_part.* file on disk."""
    folder = proxy_dir(clip)
    if not folder:
        return False
    parent = os.path.dirname(folder)
    if not os.path.isdir(parent):
        return False
    try:
        return any(
            entry.is_file() and entry.name.lower().startswith("proxy_50") and "_part" in entry.name.lower()
            for entry in os.scandir(parent)
        )
    except OSError:
        return False


def proxy_ready(clip):
    """True when a completed 50% proxy exists on disk next to `clip`'s video file (ignoring partial files)."""
    folder = proxy_dir(clip)
    if not folder:
        return False
    if os.path.isdir(folder):
        try:
            if any(
                entry.is_file() and "_part" not in entry.name.lower() and entry.stat().st_size > 0
                for entry in os.scandir(folder)
            ):
                return True
        except OSError:
            return False
    # For movie files Blender writes proxy_50_part.avi while building and renames it to proxy_50.avi when done.
    parent = os.path.dirname(folder)
    if os.path.isdir(parent):
        try:
            return any(_is_finished_proxy_file(entry) for entry in os.scandir(parent))
        except OSError:
            return False
    return False


def apply_proxy_size(clip_user, clip):
    """Use the 50% proxy only when it is ready on disk; show FULL until then (and for still pictures) (B-34)."""
    if clip_user is None:
        return False
    target = PROXY_RENDER_SIZE if (clip is not None and clip.source == "MOVIE" and proxy_ready(clip)) else "FULL"
    if clip_user.proxy_render_size == target:
        return False
    clip_user.proxy_render_size = target
    return True


def sync_proxy_size(context=None, clip=None):
    """Sync proxy_render_size on Movie Clip Editors and camera backgrounds showing `clip` (or any reference clip).

    Returns the number of clip_user entries whose render size changed.
    """
    context = context or bpy.context
    ref_clips = None
    if clip is None:
        ref_clips = {reference_clip(scene) for scene in bpy.data.scenes} - {None}

    def _matches(shown):
        if shown is None:
            return False
        if clip is not None:
            return shown == clip
        return bool(shown.get(_PROP)) or shown in ref_clips

    changed = 0
    wm = getattr(context, "window_manager", None)
    if wm is not None:
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type != "CLIP_EDITOR":
                    continue
                space = area.spaces.active
                shown = getattr(space, "clip", None)
                if not _matches(shown):
                    continue
                if apply_proxy_size(getattr(space, "clip_user", None), shown):
                    changed += 1
                    area.tag_redraw()
    for camera in bpy.data.cameras:
        for bg in camera.background_images:
            shown = bg.clip
            if not _matches(shown):
                continue
            if apply_proxy_size(getattr(bg, "clip_user", None), shown):
                changed += 1
    if changed and wm is not None:
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    return changed


def _watch_proxy(clip, now=None):
    """Start a light self-stopping timer that switches `clip` to PROXY_50 once its proxy finishes on disk."""
    if clip is None:
        return
    stamp = time.monotonic() if now is None else float(now)
    _watching[clip.name] = {
        "started": stamp,
        "saw_partial": _proxy_partial_exists(clip),
        "filepath": bpy.path.abspath(clip.filepath) if clip.filepath else "",
    }
    if not bpy.app.timers.is_registered(_on_proxy_timer):
        bpy.app.timers.register(_on_proxy_timer, first_interval=PROXY_POLL_INTERVAL)


def _stop_watch(clip_name=None):
    if clip_name is None:
        _watching.clear()
    else:
        _watching.pop(clip_name, None)
    if not _watching and bpy.app.timers.is_registered(_on_proxy_timer):
        bpy.app.timers.unregister(_on_proxy_timer)


def poll_proxies(now=None):
    """Check watched clips once; switch to PROXY_50 when ready, warn in Activity on silent failure or abort.

    Returns the next timer interval (float), or None when nothing is left to watch.
    """
    if not _watching:
        return None
    current_time = time.monotonic() if now is None else float(now)
    context = bpy.context
    for clip_name in list(_watching):
        state = _watching.get(clip_name)
        if state is None:
            continue
        clip = bpy.data.movieclips.get(clip_name)
        if clip is None or clip.source != "MOVIE":
            _watching.pop(clip_name, None)
            continue
        if proxy_ready(clip):
            _watching.pop(clip_name, None)
            sync_proxy_size(context, clip)
            activity.log(context, activity.INFO, "50%% proxy ready for %s; switched preview to 50%%" % clip.name)
            continue
        partial = _proxy_partial_exists(clip)
        if partial:
            state["saw_partial"] = True
        elif state["saw_partial"]:
            # Blender created proxy_50_part.* and then removed it without writing proxy_50.* -> cancelled/failed.
            _watching.pop(clip_name, None)
            sync_proxy_size(context, clip)
            activity.log(
                context, activity.WARNING,
                "50%% proxy build for %s did not finish; keeping full resolution" % clip.name,
            )
            continue
        elapsed = current_time - state["started"]
        if not state["saw_partial"] and elapsed >= PROXY_START_TIMEOUT:
            _watching.pop(clip_name, None)
            sync_proxy_size(context, clip)
            activity.log(
                context, activity.WARNING,
                "50%% proxy for %s was not created; keeping full resolution" % clip.name,
            )
            continue
        if elapsed >= PROXY_BUILD_TIMEOUT:
            _watching.pop(clip_name, None)
            sync_proxy_size(context, clip)
            activity.log(
                context, activity.WARNING,
                "50%% proxy build for %s timed out; keeping full resolution" % clip.name,
            )
    if not _watching:
        _stop_watch()
        return None
    return PROXY_POLL_INTERVAL


def _on_proxy_timer():
    return poll_proxies()


def _after_rebuild(clip, context, result, *, background):
    if result is not None and (
        "CANCELLED" in result or not ("FINISHED" in result or "RUNNING_MODAL" in result)
    ):
        _stop_watch(clip.name)
        sync_proxy_size(context, clip)
        activity.log(
            context, activity.WARNING,
            "Could not build 50%% proxy for %s (cancelled); keeping full resolution" % clip.name,
        )
        return "FAILED"
    if proxy_ready(clip):
        _stop_watch(clip.name)
        sync_proxy_size(context, clip)
        return "STARTED" if background else "BUILT"
    if background:
        _watch_proxy(clip)
        activity.log(
            context, activity.INFO,
            "Building 50%% proxy for %s in the background; showing full video until ready" % clip.name,
        )
        return "STARTED"
    return "BUILT"


def build_proxy(clip, context=None, *, background=True, force=False, rebuild_call=None):
    """Build the 50% proxy for a movie clip in the background (X-06, PERF-15, B-34).

    Returns 'SKIPPED_NOT_MOVIE', 'READY', 'STARTED', 'BUILT', 'NO_UI' or 'FAILED'.
    """
    if clip is None or clip.source != "MOVIE":
        return "SKIPPED_NOT_MOVIE"
    configure_proxy(clip)
    context = context or bpy.context
    if not force and proxy_ready(clip):
        _stop_watch(clip.name)
        sync_proxy_size(context, clip)
        return "READY"
    filepath = bpy.path.abspath(clip.filepath) if clip.filepath else ""
    if not filepath or not os.path.isfile(filepath):
        _stop_watch(clip.name)
        sync_proxy_size(context, clip)
        activity.log(
            context, activity.WARNING,
            "Could not build 50%% proxy for %s: video file not found; keeping full resolution" % clip.name,
        )
        return "FAILED"
    if not force and clip.name in _watching:
        return "STARTED"
    _prime_movie(clip)
    invoke_mode = "INVOKE_DEFAULT" if background else "EXEC_DEFAULT"
    if rebuild_call is not None:
        try:
            result = rebuild_call(invoke_mode)
        except RuntimeError as error:
            _stop_watch(clip.name)
            sync_proxy_size(context, clip)
            activity.log_exception(
                context, "Could not build 50%% proxy for %s; keeping full resolution" % clip.name, error,
            )
            return "FAILED"
        return _after_rebuild(clip, context, result, background=background)
    if background and not has_ui(context):
        return "NO_UI"
    areas = showing_areas(context, clip)
    if not areas:
        return "NO_UI"
    window, area = areas[0]
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    try:
        with context.temp_override(window=window, area=area, region=region):
            if not bpy.ops.clip.rebuild_proxy.poll():
                activity.log(
                    context, activity.WARNING,
                    "Could not build 50%% proxy for %s: clip editor not ready; keeping full resolution" % clip.name,
                )
                return "FAILED"
            result = bpy.ops.clip.rebuild_proxy(invoke_mode)
    except RuntimeError as error:
        _stop_watch(clip.name)
        sync_proxy_size(context, clip)
        activity.log_exception(
            context, "Could not build 50%% proxy for %s; keeping full resolution" % clip.name, error,
        )
        return "FAILED"
    return _after_rebuild(clip, context, result, background=background)


def load(scene, path):
    """Load media as the scene's reference (replacing the previous one). Returns the clip."""
    if not os.path.isfile(path):
        raise ValueError("file not found: %s" % path)
    if os.path.splitext(path)[1].lower() not in VIDEO + IMAGE:
        raise ValueError("not a video or picture Animate can show: %s" % os.path.basename(path))
    old = reference_clip(scene)
    clip = bpy.data.movieclips.load(path, check_existing=True)
    clip[_PROP] = True
    clip.frame_start = scene.ky_ref_start
    configure_proxy(clip)
    if old is not None and old != clip:
        _forget(old)
    scene.ky_ref_clip = clip.name
    if scene.ky_ref_in_camera:
        set_in_camera(scene, True)
    put_sound(scene)
    return clip


def _forget(clip):
    """Take Animate's reference clip out of clip editors and camera backgrounds, then out of the file."""
    _stop_watch(clip.name)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "CLIP_EDITOR" and area.spaces.active.clip == clip:
                area.spaces.active.clip = None
    for camera in bpy.data.cameras:
        for background in [b for b in camera.background_images if b.clip == clip]:
            camera.background_images.remove(background)
    bpy.data.movieclips.remove(clip)


def remove(scene):
    clip = reference_clip(scene)
    _drop_sound(scene)
    if clip is not None:
        _forget(clip)
    scene.ky_ref_clip = ""


def sound_strip(scene):
    editor = scene.sequence_editor
    return editor.strips_all.get(SOUND_STRIP) if editor else None


def _drop_sound(scene):
    old = sound_strip(scene)
    if old is not None:
        sound = old.sound
        scene.sequence_editor.strips.remove(old)
        if sound is not None and sound.users == 0:
            bpy.data.sounds.remove(sound)


def sound_on(scene):
    """True when the reference video's sound plays (its strip is not muted)."""
    strip = sound_strip(scene)
    return not strip.mute if strip is not None else bool(scene.get(_SOUND_WANTED, True))


def set_sound_on(scene, on):
    """Mute or unmute the reference video's sound. The strip stays on the timeline either way."""
    scene[_SOUND_WANTED] = bool(on)
    strip = sound_strip(scene)
    if strip is not None:
        strip.mute = not on
    elif on:   # a file from before the Sound toggle took the strip away
        put_sound(scene)


def put_sound(scene):
    """Put the reference video's sound on the timeline at its start frame (replacing an older one), muted
    while Sound is off. Returns the strip, or None (a picture, or a video without sound)."""
    _drop_sound(scene)
    clip = reference_clip(scene)
    if clip is None or clip.source != "MOVIE":
        return None
    editor = scene.sequence_editor_create()
    channel = max((s.channel for s in editor.strips_all), default=0) + 1
    try:
        strip = editor.strips.new_sound(SOUND_STRIP, bpy.path.abspath(clip.filepath), channel, scene.ky_ref_start)
    except RuntimeError:   # the video has no sound stream: nothing to play, the panel says so
        return None
    if strip.sound is None or strip.sound.samplerate <= 0:   # a silent video still makes a 1-frame strip
        sound = strip.sound
        editor.strips.remove(strip)
        if sound is not None and sound.users == 0:
            bpy.data.sounds.remove(sound)
        return None
    strip.mute = not scene.get(_SOUND_WANTED, True)
    return strip


def set_in_camera(scene, shown):
    """Show the reference behind the character in the camera view (half transparent)."""
    camera = scene.camera.data if scene.camera and scene.camera.type == "CAMERA" else None
    clip = reference_clip(scene)
    if camera is None:
        return False
    for background in [b for b in camera.background_images if b.clip is not None and b.clip.get(_PROP)]:
        camera.background_images.remove(background)
    if shown and clip is not None:
        background = camera.background_images.new()
        background.source = "MOVIE_CLIP"
        background.clip = clip
        apply_proxy_size(background.clip_user, clip)
        background.alpha = 0.5
        background.frame_method = "FIT"
        camera.show_background_images = True
    return True


def fps_mismatch(scene):
    clip = reference_clip(scene)
    if clip is None or clip.source != "MOVIE" or not clip.fps:
        return None
    scene_fps = scene.render.fps / scene.render.fps_base
    return clip.fps if abs(clip.fps - scene_fps) > 0.01 else None


def _setup_clip_area(context, window, area, clip):
    area.type = "CLIP_EDITOR"
    space = area.spaces.active
    space.clip = clip
    apply_proxy_size(getattr(space, "clip_user", None), clip)
    space.view = "CLIP"
    space.mode = "TRACKING"
    space.show_region_toolbar = False
    space.show_region_ui = False
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    if region is not None:
        with context.temp_override(window=window, area=area, region=region):
            bpy.ops.clip.view_all(fit_view=True)
    if has_ui(context) and clip is not None and clip.source == "MOVIE":
        build_proxy(clip, context, background=True)


def has_ui(context):
    """True in the app with its windows; screen operators hang or fail in a background run."""
    return not bpy.app.background and context.window is not None


def showing_areas(context, clip):
    """(window, area) pairs where the reference is on screen."""
    return [(w, a) for w in context.window_manager.windows for a in w.screen.areas
            if a.type == "CLIP_EDITOR" and a.spaces.active.clip == clip]


_SIDE_SHARE = (0.2, 0.45)      # the docked reference takes this much of the 3D view's width at least / at most


def dock(context):
    """Split the 3D view and show the reference in its left part. Returns the area, or None without a UI."""
    clip = reference_clip(context.scene)
    window = context.window
    if clip is None or not has_ui(context):
        return None
    for shown_window, area in showing_areas(context, clip):
        if shown_window == window:
            apply_proxy_size(getattr(area.spaces.active, "clip_user", None), clip)
            return area
    views = [a for a in window.screen.areas if a.type == "VIEW_3D"]
    view = context.area if context.area is not None and context.area.type == "VIEW_3D" else (
        max(views, key=lambda a: a.width * a.height) if views else None)
    if view is None:
        return None
    width, height = clip.size if clip.size[0] and clip.size[1] else (16, 9)
    share = min(max(view.height * width / height / max(view.width, 1), _SIDE_SHARE[0]), _SIDE_SHARE[1])
    before = {a.as_pointer() for a in window.screen.areas}
    region = next((r for r in view.regions if r.type == "WINDOW"), None)
    with context.temp_override(window=window, area=view, region=region):
        bpy.ops.screen.area_split(direction="VERTICAL", factor=share)
    new = [a for a in window.screen.areas if a.as_pointer() not in before]
    if not new:
        return None
    left = min((view, new[0]), key=lambda a: a.x)   # both halves are copies of the 3D view: use the left one
    _setup_clip_area(context, window, left, clip)
    return left


def undock(context, clip):
    """Close the areas showing the reference in the windows that also hold other editors."""
    closed = 0
    for window, area in showing_areas(context, clip):
        if len(window.screen.areas) > 1:
            with context.temp_override(window=window, area=area):
                bpy.ops.screen.area_close()
            closed += 1
    return closed


def show(context):
    """Show the reference the way the panel says (docked on the left, or in a window). Returns where, or None."""
    if context.scene.ky_ref_layout == "WINDOW":
        return "in its own window" if open_window(context) is not None else None
    return "on the left of the 3D view" if dock(context) is not None else None


def open_window(context):
    """A window with only a Movie Clip Editor showing the reference. Returns the window, or None without a UI."""
    clip = reference_clip(context.scene)
    if clip is None or not has_ui(context):
        return None
    for window in context.window_manager.windows:   # already open: nothing to do
        if len(window.screen.areas) == 1 and window.screen.areas[0].type == "CLIP_EDITOR" \
                and window.screen.areas[0].spaces.active.clip == clip:
            apply_proxy_size(getattr(window.screen.areas[0].spaces.active, "clip_user", None), clip)
            return window
    source = context.area if context.area is not None else max(context.window.screen.areas,
                                                               key=lambda a: a.width * a.height)
    before = set(context.window_manager.windows)
    with context.temp_override(window=context.window, area=source,
                               region=next((r for r in source.regions if r.type == "WINDOW"), None)):
        bpy.ops.screen.area_dupli("INVOKE_DEFAULT")
    window = next((w for w in context.window_manager.windows if w not in before), None)
    if window is None:
        return None
    _setup_clip_area(context, window, window.screen.areas[0], clip)
    return window


# ---------------------------------------------------------------- Blender glue
def _update_start(scene, _context):
    clip = reference_clip(scene)
    if clip is not None:
        clip.frame_start = scene.ky_ref_start
    strip = sound_strip(scene)
    if strip is not None:
        strip.frame_start = scene.ky_ref_start


def _update_camera(scene, _context):
    set_in_camera(scene, scene.ky_ref_in_camera)


class KYOUSHVI_OT_AddReference(Operator):
    bl_idname = "kyoushvi.add_reference"
    bl_label = "Add Reference..."
    bl_description = ("Pick a video or picture to animate against. It appears on the left of the 3D view (or in a "
                      "window of its own) and plays in step with the timeline from frame 1. You can also drag the file "
                      "onto the 3D view")
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*" + ";*".join(VIDEO + IMAGE), options={"HIDDEN"})

    def invoke(self, context, _event):
        if self.filepath or (self.directory and len(self.files)):
            return self.execute(context)   # dropped onto the 3D view
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def _path(self):
        if self.directory and len(self.files) and self.files[0].name:
            return os.path.join(self.directory, self.files[0].name)
        return bpy.path.abspath(self.filepath)

    def execute(self, context):
        try:
            clip = load(context.scene, self._path())
        except (ValueError, RuntimeError) as error:   # RuntimeError: Blender cannot read the file
            self.report({"WARNING"}, "Reference not added: %s" % error)
            return {"CANCELLED"}
        if has_ui(context):   # replacing a reference: its old place shows the new media
            for _window, area in showing_areas(context, None):
                area.spaces.active.clip = clip
                apply_proxy_size(getattr(area.spaces.active, "clip_user", None), clip)
        opened = show(context)
        if has_ui(context) and clip.source == "MOVIE":
            build_proxy(clip, context, background=True)
        mismatch = fps_mismatch(context.scene)
        note = "" if mismatch is None else " - the video runs at %g fps, the scene at %g" % (
            mismatch, context.scene.render.fps / context.scene.render.fps_base)
        sound = ""
        if clip.source == "MOVIE":
            strip = sound_strip(context.scene)
            sound = (", the video has no sound" if strip is None else ", its sound muted" if strip.mute
                     else ", with its sound on the timeline")
        self.report({"INFO"}, "Reference %s from frame %d%s%s%s" % (
            clip.name, clip.frame_start, " " + opened if opened else "", sound, note))
        return {"FINISHED"}


class KYOUSHVI_OT_ShowReference(Operator):
    bl_idname = "kyoushvi.show_reference"
    bl_label = "Show Reference"
    bl_description = ("Show the reference again: on the left of the 3D view, or in a window of its own, as chosen "
                      "next to this button")

    @classmethod
    def poll(cls, context):
        return reference_clip(context.scene) is not None and has_ui(context)

    def execute(self, context):
        if show(context) is None:
            self.report({"WARNING"}, "Could not show the reference here (no 3D view in this window)")
            return {"CANCELLED"}
        return {"FINISHED"}


class KYOUSHVI_OT_HideReference(Operator):
    bl_idname = "kyoushvi.hide_reference"
    bl_label = "Hide Reference"
    bl_description = "Close the reference's place on the screen; the 3D view takes the space back. The reference stays"

    @classmethod
    def poll(cls, context):
        clip = reference_clip(context.scene)
        return clip is not None and has_ui(context) and bool(showing_areas(context, clip))

    def execute(self, context):
        undock(context, reference_clip(context.scene))
        return {"FINISHED"}


class KYOUSHVI_OT_RemoveReference(Operator):
    bl_idname = "kyoushvi.remove_reference"
    bl_label = "Remove Reference"
    bl_description = "Remove the reference from this file (the video or picture itself is not touched)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return reference_clip(context.scene) is not None

    def execute(self, context):
        clip = reference_clip(context.scene)
        if clip is not None and has_ui(context):
            undock(context, clip)
        remove(context.scene)
        return {"FINISHED"}


class KYOUSHVI_OT_ReferenceFps(Operator):
    bl_idname = "kyoushvi.reference_fps"
    bl_label = "Use Video FPS"
    bl_description = (
        "Give the scene the reference video's frame rate, so one video frame is one animation frame. "
        "It is the same frame rate as in Shot > Shot options, so the shot and the render follow it"
    )
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return fps_mismatch(context.scene) is not None

    def execute(self, context):
        from setup_wizard.kyoushvi import shorts_ready
        fps = fps_mismatch(context.scene)
        shorts_ready.set_frame_rate(context.scene, round(fps), round(fps) / fps)  # Shot options' own setter
        self.report({"INFO"}, "Frame rate set to %s fps, like the video" % shorts_ready.fps_label(context.scene.render))
        return {"FINISHED"}


class KYOUSHVI_OT_RebuildReferenceProxy(Operator):
    bl_idname = "kyoushvi.rebuild_reference_proxy"
    bl_label = "Rebuild 50% Proxy"
    bl_description = (
        "Build a half-size (50%) proxy next to the reference video in the background, so Fast preview plays "
        "smoothly without decoding full-size video frames"
    )

    @classmethod
    def poll(cls, context):
        clip = reference_clip(context.scene)
        return clip is not None and clip.source == "MOVIE" and has_ui(context)

    def execute(self, context):
        clip = reference_clip(context.scene)
        if clip is None or clip.source != "MOVIE":
            self.report({"WARNING"}, "No reference video to build a proxy for")
            return {"CANCELLED"}
        if not showing_areas(context, clip):
            show(context)
        before = activity.mark()
        status = build_proxy(clip, context, background=True, force=True)
        if status == "NO_UI":
            self.report({"WARNING"}, "Show the reference video first so Blender can build its proxy")
            return {"CANCELLED"}
        if status == "FAILED":
            if not activity.logged_since(before):
                self.report({"WARNING"}, "Could not build 50%% proxy for %s; keeping full resolution" % clip.name)
            return {"CANCELLED"}
        if status in ("READY", "BUILT"):
            self.report({"INFO"}, "50%% proxy is ready for %s" % clip.name)
            return {"FINISHED"}
        if not activity.logged_since(before):
            self.report({"INFO"}, "Building 50%% proxy for %s in the background; showing full video until ready"
                        % clip.name)
        return {"FINISHED"}


class KYOUSHVI_FH_Reference(FileHandler):
    bl_idname = "KYOUSHVI_FH_reference"
    bl_label = "Animate Reference"
    bl_import_operator = KYOUSHVI_OT_AddReference.bl_idname
    bl_file_extensions = _EXTENSIONS

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"


_CLASSES = (KYOUSHVI_OT_AddReference, KYOUSHVI_OT_ShowReference, KYOUSHVI_OT_HideReference, KYOUSHVI_OT_RemoveReference,
            KYOUSHVI_OT_ReferenceFps, KYOUSHVI_OT_RebuildReferenceProxy, KYOUSHVI_FH_Reference)
_SCENE_PROPERTIES = {
    "ky_ref_clip": StringProperty(default=""),
    "ky_ref_start": bpy.props.IntProperty(
        name="Start Frame", default=1, update=_update_start,
        description="The animation frame where the reference's first frame sits"),
    "ky_ref_layout": bpy.props.EnumProperty(
        name="Show Reference", default="SIDE",
        description="Where the reference appears",
        items=[("SIDE", "Left Side", "Split the 3D view: the reference on the left, the character on the right"),
               ("WINDOW", "Window", "A window of its own that you can move to another screen")]),
    "ky_ref_sound": bpy.props.BoolProperty(
        name="Sound", get=sound_on, set=set_sound_on, options=set(),
        description="Play the reference video's sound with the timeline. Turn it off (mute) while a lipsync vocal "
                    "or a song plays, so the sounds do not play over each other. The sound stays on the timeline "
                    "as a muted strip; the reference window itself shows only the picture"),
    "ky_ref_in_camera": bpy.props.BoolProperty(
        name="Show in Camera View", default=False, update=_update_camera,
        description="Also show the reference half see-through behind the character when looking through the camera"),
}


@persistent
def _on_load_post(*_args):
    """Reset any watch timer from the previous file and keep proxy_render_size safe on load (B-34)."""
    _stop_watch()
    context = bpy.context
    sync_proxy_size(context)
    if not has_ui(context):
        return
    scene = getattr(context, "scene", None)
    clip = reference_clip(scene) if scene is not None else None
    if clip is not None and clip.source == "MOVIE" and not proxy_ready(clip) and showing_areas(context, clip):
        build_proxy(clip, context, background=True)


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)


def unregister():
    _stop_watch()
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
