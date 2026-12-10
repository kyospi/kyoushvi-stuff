# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""What a render leaves behind, in the Render section (ROADMAP-10 U-08, audit UX-18). Spec: docs/kyoushvi/specs/U-08.md.

- Render Image (kyoushvi.render_image) renders the current frame and saves it at once next to the video, as
  still_<frame>.png (or in the frames' own format when the output is an image sequence): no Image > Save As step.
  The render settings are not touched: the picture is written with Image.save_render. A file that was never saved
  has no folder for "//" paths yet, so its stills go to the system temp folder ("Animate renders").
- Open Folder and Play (kyoushvi.open_render_folder, kyoushvi.play_render) open the last output, the newer of the
  scene's video and the last still: Explorer with the file selected, and the file in the system's own player or
  viewer. The OS is reached through _startfile and _popen only, so a headless test can record the calls.
- "Save .blend now" (wm.save_mainfile) is drawn above Render Video while the file is unsaved or has unsaved changes.

A Render Image click renders like F12 (the picture opens in its window, with progress); the render_complete handler
only queues the save, and a timer started by the click writes it on the main thread.
"""
import os
import subprocess
import sys
import tempfile

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, next_step, paths, ui_style

STILL_STEM = "still_"
TEMP_FOLDER = "Animate renders"   # where an unsaved file's stills go (its "//" folder does not exist yet)
POLL_SECONDS = 0.25

# The OS calls, replaced by recorders in tests (tests/kyoushvi/u_08_render_output_blender.py).
_startfile = getattr(os, "startfile", None)
_popen = subprocess.Popen

_last_still = {}   # (file path, scene name) -> the last still saved for that scene in this session
_armed = {}        # scene name -> still path, for a Render Image render that is still running
_pending = []      # (scene name, still path) of finished renders, saved by _poll on the main thread
_epoch = 0         # bumped on every saved still: the drawn Open Folder / Play row looks again


def _is_dirty():
    return bpy.data.is_dirty


def needs_save():
    """True while the .blend file was never saved or has unsaved changes."""
    return not bpy.data.filepath or _is_dirty()


def unsaved_relative(scene):
    """True when the output path is "//..." (next to the .blend file) and there is no .blend file yet."""
    return scene.render.filepath.startswith("//") and not bpy.data.filepath


def _temp_folder():
    return os.path.join(tempfile.gettempdir(), TEMP_FOLDER)


def output_folder(scene):
    """The folder Render Video writes to; Render Image saves its stills there too."""
    if unsaved_relative(scene):
        return _temp_folder()
    folder = os.path.dirname(next_step.video_file(scene))
    if folder:
        return folder
    return os.path.dirname(bpy.data.filepath) if bpy.data.filepath else _temp_folder()


def still_extension(scene):
    """".png" while the output is a video; the frames' own extension when it is an image sequence."""
    settings = scene.render.image_settings
    if getattr(settings, "media_type", "IMAGE") == "VIDEO" or settings.file_format == "FFMPEG":
        return ".png"
    return scene.render.file_extension


def still_path(scene, frame=None):
    frame = scene.frame_current if frame is None else frame
    return os.path.join(output_folder(scene), "%s%04d%s" % (STILL_STEM, frame, still_extension(scene)))


def _render_result():
    return next((image for image in bpy.data.images if image.type == "RENDER_RESULT"), None)


def save_still(scene, path):
    """Write the last rendered picture to `path` with the scene's colour settings. Returns the path.
    Raises RuntimeError (nothing rendered) or OSError (folder or file not written)."""
    global _epoch
    image = _render_result()
    if image is None:
        raise RuntimeError("there is no rendered image to save")
    paths.ensure_dir(os.path.dirname(path))
    image.save_render(path, scene=scene)
    if not os.path.isfile(path):
        raise OSError("Blender did not write %s" % path)
    _last_still[(bpy.data.filepath, scene.name)] = path
    _epoch += 1
    return path


def last_output(scene):
    """The newest existing file among the scene's video and its last still, or ""."""
    found = [path for path in (_last_still.get((bpy.data.filepath, scene.name)), next_step.video_file(scene))
             if path and os.path.isfile(path)]
    return max(found, key=os.path.getmtime) if found else ""


def _shown_output(scene):
    """last_output for the panel, once per redraw state (X-03: the sidebar redraws often)."""
    from setup_wizard.kyoushvi import animate_ui
    render = scene.render
    key = ("render_output", animate_ui._draw_epoch, next_step._render_epoch, _epoch, scene.as_pointer(),
           bpy.data.filepath, render.filepath, render.image_settings.file_format, scene.frame_start, scene.frame_end)
    return animate_ui._draw_memo(key, lambda: last_output(scene))


# ---------------------------------------------------------------- opening a file outside Blender
def command(kind, path):
    """What the OS is asked to do for `kind` "folder" (show the file in its folder) or "file" (open it):
    ("startfile", path) or ("popen", argv)."""
    path = os.path.normpath(path)
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if kind == "folder":
        if sys.platform == "win32":
            return "popen", ["explorer", "/select,", path]
        return "popen", [opener, os.path.dirname(path)]
    if sys.platform == "win32":
        return "startfile", path
    return "popen", [opener, path]


def launch(kind, path):
    how, what = command(kind, path)
    if how == "startfile":
        _startfile(what)
    else:
        _popen(what)


# ---------------------------------------------------------------- Render Image: save when the render is done
def arm(scene):
    """Remember that the next finished render of `scene` is a Render Image click, and wait for it."""
    _armed[scene.name] = still_path(scene)
    if _on_render_complete not in bpy.app.handlers.render_complete:
        bpy.app.handlers.render_complete.append(_on_render_complete)
    if _on_render_cancel not in bpy.app.handlers.render_cancel:
        bpy.app.handlers.render_cancel.append(_on_render_cancel)
    if not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=POLL_SECONDS)


def _drop_handlers():
    if _armed:
        return
    for handlers, handler in ((bpy.app.handlers.render_complete, _on_render_complete),
                              (bpy.app.handlers.render_cancel, _on_render_cancel)):
        if handler in handlers:
            handlers.remove(handler)


def _on_render_complete(scene, *_args):
    """May run on the render thread: only queue the save."""
    path = _armed.pop(getattr(scene, "name", ""), None)
    if path is not None:
        _pending.append((scene.name, path))


def _on_render_cancel(scene, *_args):
    _armed.pop(getattr(scene, "name", ""), None)


def _poll():
    """Timer on the main thread: save every finished Render Image, then stop once nothing is waiting."""
    while _pending:
        name, path = _pending.pop(0)
        scene = bpy.data.scenes.get(name)
        if scene is None:
            activity.log(bpy.context, activity.WARNING, "Render Image: the scene %s is gone, nothing saved" % name)
            continue
        try:
            save_still(scene, path)
        except (RuntimeError, OSError) as error:
            activity.log_error(bpy.context, "Render Image could not save the picture", error)
        else:
            activity.log(bpy.context, activity.SUCCESS, "Image saved: %s" % path)
    _drop_handlers()
    return POLL_SECONDS if _armed else None


class KYOUSHVI_OT_RenderImage(Operator):
    bl_idname = "kyoushvi.render_image"
    bl_label = "Render Image"
    bl_description = ("Render the current frame and save it next to the video as still_<frame>.png, so there is no "
                      "Save As step. The picture also opens in its window. The render settings stay as they are")
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return getattr(context, "scene", None) is not None and context.scene.camera is not None

    def invoke(self, context, _event):
        scene = context.scene
        arm(scene)
        result = bpy.ops.render.render("INVOKE_DEFAULT", animation=False)
        if not result & {"RUNNING_MODAL", "FINISHED"}:
            _armed.pop(scene.name, None)
            _drop_handlers()
            self.report({"WARNING"}, "Render Image did not start: nothing saved")
            return {"CANCELLED"}
        return {"FINISHED"}

    def execute(self, context):
        scene = context.scene
        path = still_path(scene)
        if "FINISHED" not in bpy.ops.render.render(animation=False):
            self.report({"WARNING"}, "Render Image stopped: nothing saved")
            return {"CANCELLED"}
        try:
            save_still(scene, path)
        except (RuntimeError, OSError) as error:
            self.report({"ERROR"}, "Render Image could not save the picture: %s" % error)
            return {"CANCELLED"}
        self.report({"INFO"}, "Image saved: %s" % path)
        return {"FINISHED"}


class _OpenOutput(Operator):
    kind = ""
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        scene = getattr(context, "scene", None)
        return scene is not None and bool(last_output(scene))

    def execute(self, context):
        path = last_output(context.scene)
        if not path:
            self.report({"WARNING"}, "Nothing rendered yet")
            return {"CANCELLED"}
        try:
            launch(self.kind, path)
        except OSError as error:
            self.report({"ERROR"}, "Could not open %s: %s" % (path, error))
            return {"CANCELLED"}
        return {"FINISHED"}


class KYOUSHVI_OT_OpenRenderFolder(_OpenOutput):
    bl_idname = "kyoushvi.open_render_folder"
    bl_label = "Open Render Folder"
    bl_description = "Open the folder of the last video or image in Explorer, with that file selected"
    kind = "folder"


class KYOUSHVI_OT_PlayRender(_OpenOutput):
    bl_idname = "kyoushvi.play_render"
    bl_label = "Play Render"
    bl_description = "Open the last video or image in the system's own player or viewer"
    kind = "file"


# ---------------------------------------------------------------- the Render section's rows
def draw_save_row(layout, _context):
    """'Save .blend now' above Render Video while the file is unsaved or changed. Returns True when drawn."""
    if not needs_save():
        return False
    layout.operator("wm.save_mainfile", text="Save .blend now", icon=ui_style.ICONS["save_blend"])
    return True


def draw_output(layout, context):
    """Open Folder | Play for the last output, once there is one. Returns True when drawn."""
    if not _shown_output(context.scene):
        return False
    row = layout.row(align=True)
    row.operator(KYOUSHVI_OT_OpenRenderFolder.bl_idname, text="Open Folder", icon=ui_style.ICONS["output_folder"])
    row.operator(KYOUSHVI_OT_PlayRender.bl_idname, text="Play", icon=ui_style.ICONS["play_output"])
    return True


def still_line(scene):
    """(icon, text) for Render > More: where Render Image saves."""
    name = "%s####%s" % (STILL_STEM, still_extension(scene))
    if unsaved_relative(scene):
        return "BLANK1", "Image: saved as %s in the temp folder (%s) until the .blend is saved" % (name, TEMP_FOLDER)
    return "BLANK1", "Image: saved as %s in the same folder" % name


_CLASSES = (KYOUSHVI_OT_RenderImage, KYOUSHVI_OT_OpenRenderFolder, KYOUSHVI_OT_PlayRender)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    _armed.clear()
    _pending.clear()
    _drop_handlers()
    if bpy.app.timers.is_registered(_poll):
        bpy.app.timers.unregister(_poll)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
