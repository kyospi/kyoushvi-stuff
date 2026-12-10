# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-08: render output handling. Spec: docs/kyoushvi/specs/U-08.md. Finding: UX-18.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_08_render_output_blender.py

Renders with Cycles on the CPU at 32 x 32, 1 sample (no GPU, no GPU lock). Render Image must leave a still on disk
next to the video without touching the render settings; Open Folder and Play must hand the OS the last output (the
calls are recorded through render_output._startfile / _popen, so no window opens); the Render section shows
"Save .blend now" while the file is unsaved or changed, and Open Folder / Play once there is an output.
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="u_08_render_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8"
MAIN_SCALE = 1.2   # U-02 / D-4: a main button is drawn at scale_y >= 1.2; one per section

failures = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  [%s]" % (detail,)), flush=True)
    if not ok:
        failures.append(name)


def settings(scene):
    """Every render setting a still save could change (U-08: no change to the final render settings)."""
    render, image = scene.render, scene.render.image_settings
    view, display = scene.view_settings, scene.display_settings
    return (render.filepath, image.media_type, image.file_format, image.color_mode, image.color_depth,
            image.quality, image.compression, render.resolution_x, render.resolution_y,
            render.resolution_percentage, render.engine, render.fps, render.fps_base, scene.frame_start,
            scene.frame_end, scene.frame_current, render.use_file_extension, render.ffmpeg.format,
            render.ffmpeg.codec, view.view_transform, view.look, view.exposure, view.gamma,
            display.display_device, scene.cycles.samples, scene.camera.name if scene.camera else "")


def magic(path, size=8):
    with open(path, "rb") as handle:
        return handle.read(size)


def tiny_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.render.resolution_x = scene.render.resolution_y = 32
    scene.render.resolution_percentage = 100
    scene.render.filepath = "//renders/short_"
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.ffmpeg.format = "MPEG4"
    scene.frame_start, scene.frame_end = 1, 24
    return scene


class Layout:
    """A fake layout: operators with their text, icon, scale_y (own or a parent's) and whether they are in More."""

    open_more = False

    def __init__(self, log, parent=None, in_more=False):
        self.__dict__.update(_log=log, _parent=parent, _in_more=in_more)

    def _scale(self):
        node = self
        while node is not None:
            if "scale_y" in node.__dict__:
                return node.__dict__["scale_y"]
            node = node.__dict__["_parent"]
        return 1.0

    def operator(self, idname, text="", icon="NONE", **_kwargs):
        self._log["operators"].append({"idname": idname, "text": text, "icon": icon, "scale_y": self._scale(),
                                       "in_more": self._in_more})
        return SimpleNamespace()

    def label(self, text="", icon="NONE", **_kwargs):
        self._log["labels"].append(text)

    def panel(self, _idname, default_closed=False):
        body = Layout(self._log, self, True) if (Layout.open_more or not default_closed) else None
        return Layout(self._log, self, self._in_more), body

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Layout(self._log, self, self._in_more)


def draw_render(open_more=False):
    from setup_wizard.kyoushvi import animate_ui
    animate_ui.invalidate_draw_cache()
    log = {"operators": [], "labels": []}
    Layout.open_more = open_more
    animate_ui.KYOUSHVI_PT_AnimateRender.draw(SimpleNamespace(layout=Layout(log)), bpy.context)
    Layout.open_more = False
    return log


def ops(log, idname, in_more=None):
    return [op for op in log["operators"] if op["idname"] == idname and (in_more is None or op["in_more"] == in_more)]


def recorder(module, calls):
    module._startfile = lambda path, *_a: calls.append(("startfile", path))
    module._popen = lambda argv, **_k: calls.append(("popen", list(argv)))


def saved_file_checks(render_output, activity):
    """1. Render Image in a saved file: the still is on disk next to the video, the settings are untouched."""
    tiny_scene()
    bpy.ops.wm.save_as_mainfile(filepath=str(WORK / "short.blend"))
    scene = bpy.context.scene
    scene.frame_current = 7
    before = settings(scene)
    done = bpy.ops.kyoushvi.render_image()
    still = WORK / "renders" / "still_0007.png"
    print("METRIC u08 still=%s exists=%s" % (still, still.is_file()), flush=True)
    check("U08-1 Render Image leaves renders/still_0007.png next to the video, a real PNG (UX-18 fix)",
          done == {"FINISHED"} and still.is_file() and magic(still) == PNG_MAGIC, (done, sorted(WORK.rglob("*"))))
    check("U08-3 ... and no render setting changed", settings(scene) == before, (before, settings(scene)))
    lines = [entry["text"] for entry in activity.entries()]
    check("U08-1 Activity says where the image went", any(str(still) in text for text in lines), lines[-3:])
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "JPEG"
    before_jpeg = settings(scene)
    bpy.ops.kyoushvi.render_image()
    jpeg = WORK / "renders" / "still_0007.jpg"
    check("U08-2 with an image-sequence output the still takes the frames' format (still_0007.jpg)",
          jpeg.is_file() and magic(jpeg, 2) == JPEG_MAGIC, sorted(p.name for p in still.parent.iterdir()))
    check("U08-3 ... and again no render setting changed", settings(scene) == before_jpeg)
    jpeg.unlink()
    scene.render.image_settings.media_type = "VIDEO"
    scene.render.ffmpeg.format = "MPEG4"
    first = still.stat().st_mtime_ns
    check("U08-1 rendering the same frame again writes the still again (like Render Video, it replaces it)",
          bpy.ops.kyoushvi.render_image() == {"FINISHED"} and still.stat().st_mtime_ns >= first
          and magic(still) == PNG_MAGIC)
    return scene, still


def open_checks(render_output, scene, still):
    """2. Open Folder and Play hand the OS the last output (through the seam: nothing opens)."""
    calls = []
    recorder(render_output, calls)
    check("U08-6 the last output is the still while there is no video",
          render_output.last_output(scene) == str(still), render_output.last_output(scene))
    folder_done = bpy.ops.kyoushvi.open_render_folder()
    play_done = bpy.ops.kyoushvi.play_render()
    norm = os.path.normpath
    if sys.platform == "win32":
        want = [("popen", ["explorer", "/select,", norm(str(still))]), ("startfile", norm(str(still)))]
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        want = [("popen", [opener, norm(str(still.parent))]), ("popen", [opener, norm(str(still))])]
    check("U08-4 Open Folder opens the still's folder with the still selected (ROADMAP U-08)",
          folder_done == {"FINISHED"} and calls[:1] == want[:1] and still.parent.is_dir(), calls)
    check("U08-5 Play opens the still itself in the system viewer (ROADMAP U-08)",
          play_done == {"FINISHED"} and calls[1:2] == want[1:2] and still.is_file(), calls)
    video = Path(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start)))
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")   # a stand-in MP4: only its name and time matter here
    later = time.time() + 5.0
    os.utime(video, (later, later))
    calls.clear()
    bpy.ops.kyoushvi.play_render()
    bpy.ops.kyoushvi.open_render_folder()
    targets = [call[1] if call[0] == "startfile" else call[1][-1] for call in calls]
    want_targets = ([norm(str(video))] * 2 if sys.platform == "win32"
                    else [norm(str(video)), norm(str(video.parent))])
    check("U08-6 once the video is newer, Play and Open Folder use the video", targets == want_targets,
          (calls, str(video)))
    video.unlink()


def panel_checks(render_output):
    """3. The Render section: Save .blend now, Open Folder | Play, Render Image in More."""
    panel = draw_render()
    check("U08-7 a saved, unchanged file shows no Save .blend now", not ops(panel, "wm.save_mainfile"))
    render_output._is_dirty = lambda: True   # background Blender never marks a file dirty: the seam does
    panel = draw_render()
    render_output._is_dirty = lambda: bpy.data.is_dirty
    saves = ops(panel, "wm.save_mainfile", in_more=False)
    videos = ops(panel, "render.render")
    check("U08-7 a file with unsaved changes shows Save .blend now before Render Video",
          [op["text"] for op in saves] == ["Save .blend now"] and videos
          and panel["operators"].index(saves[0]) < panel["operators"].index(videos[0]),
          [op["text"] for op in panel["operators"]])
    opened = draw_render(open_more=True)
    mains = [op["text"] for op in opened["operators"] if op["scale_y"] >= MAIN_SCALE]
    out_ops = ops(opened, "kyoushvi.open_render_folder", False) + ops(opened, "kyoushvi.play_render", False)
    check("U08-10 after a render: Open Folder and Play before More, not main buttons; Render Video stays the one main",
          [op["text"] for op in out_ops] == ["Open Folder", "Play"] and mains == ["Render Video"],
          [(o["text"], o["scale_y"]) for o in opened["operators"]])
    check("U08-10 Render Image under More is the saving kyoushvi.render_image, not render.render",
          len(ops(opened, "kyoushvi.render_image", True)) == 1
          and not [op for op in ops(opened, "render.render") if op["text"] == "Render Image"],
          [(o["idname"], o["text"], o["in_more"]) for o in opened["operators"]])
    check("U08-10 More says the image is saved in the same folder, not 'save it from there'",
          any("still_####.png" in text for text in opened["labels"])
          and not any("Save As" in text for text in opened["labels"]), opened["labels"])


def click_path_checks(render_output, scene, still):
    """4. The click path: the render_complete handler only queues, the timer saves on the main thread."""
    still.unlink()
    render_output.arm(scene)
    armed = render_output._on_render_complete in bpy.app.handlers.render_complete
    render_output._on_render_complete(scene, None)
    again = render_output._poll()
    check("U08-8 a Render Image click saves the still when the render completes (handler -> timer), once",
          armed and again is None and still.is_file()
          and render_output._on_render_complete not in bpy.app.handlers.render_complete, (armed, again))
    render_output.arm(scene)
    render_output._on_render_cancel(scene, None)
    check("U08-8 a cancelled render saves nothing and leaves no handler",
          render_output._poll() is None and render_output._on_render_complete not in bpy.app.handlers.render_complete)


def fresh_addon():
    """Factory settings with the add-on enabled again; returns its render_output module (a new one each time)."""
    bpy.ops.wm.read_factory_settings(use_empty=False)
    invariants.enable_addon()
    from setup_wizard.kyoushvi import activity, render_output
    return render_output, activity


def unsaved_checks():
    """5. An unsaved file has no folder next to it yet: the temp folder."""
    render_output, _activity = fresh_addon()
    recorder(render_output, [])
    tiny_scene()
    temp_still = Path(tempfile.gettempdir()) / "Animate renders" / "still_0001.png"
    if temp_still.is_file():
        temp_still.unlink()
    panel = draw_render(open_more=True)
    check("U08-7 an unsaved file shows Save .blend now and no Open Folder / Play yet",
          [op["text"] for op in ops(panel, "wm.save_mainfile", False)] == ["Save .blend now"]
          and not ops(panel, "kyoushvi.play_render"), [op["text"] for op in panel["operators"]])
    done = bpy.ops.kyoushvi.render_image()
    check("U08-9 in an unsaved file Render Image saves to the temp folder 'Animate renders'",
          done == {"FINISHED"} and temp_still.is_file() and magic(temp_still) == PNG_MAGIC, temp_still)
    panel = draw_render(open_more=True)
    check("U08-9 ... and More says so", any("temp folder" in text for text in panel["labels"]), panel["labels"])
    if temp_still.is_file():
        temp_still.unlink()


def main():
    try:
        render_output, activity = fresh_addon()
    except ImportError as error:
        check("U08-0 setup_wizard.kyoushvi.render_output exists (Render Image saves, Open Folder, Play)", False, error)
        return
    scene, still = saved_file_checks(render_output, activity)
    open_checks(render_output, scene, still)
    panel_checks(render_output)
    click_path_checks(render_output, scene, still)
    classes = render_output._CLASSES
    unsaved_checks()
    for cls in classes:
        text = getattr(cls, "bl_description", "")
        check("U08-11 %s says what happens (bl_description) and is an Animate operator (Activity, E-03)"
              % cls.bl_idname, len(text) > 30 and issubclass(cls, activity.Operator), text)


main()
shutil.rmtree(WORK, ignore_errors=True)
print("u_08_render_output: %d failed" % len(failures), flush=True)
sys.exit(1 if failures else 0)
