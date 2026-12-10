# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Preview Video: one-click 50 % viewport MP4 with the Song slot (ROADMAP-10 X-02, PERF-03, PRODUCT-14).

Renders directly from the 3D Viewport through the active shot camera at 50 % resolution into an
H.264 + AAC MP4 (through shorts_ready.apply_video_output), carrying the Song slot's audio while
muting vocal stems and reference sound (through song._mute_for_render / song.restore_after_render).
Every render, output, ffmpeg, and viewport setting touched for the preview is snapshotted and
restored in a finally block so final renders and user settings stay untouched.

Spec: docs/kyoushvi/specs/X-02.md.
"""
import os
import tempfile
import time

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, paths, shorts_ready, song

PREVIEW_SCALE_PERCENT = 50
_running = False


def is_running():
    """True while a Preview Video viewport render is in progress."""
    return _running


def preview_filepath(scene, out_dir=None):
    """Output path prefix for the preview MP4 (never overwrites final shot_*.mp4 renders)."""
    ratio = getattr(scene, "ky_shot_format", "9:16").replace(":", "x")
    stem = "preview_%s_" % ratio
    if out_dir:
        folder = os.path.abspath(str(out_dir))
        paths.ensure_dir(folder)
        return os.path.join(folder, stem)
    if bpy.data.filepath:
        folder = bpy.path.abspath("//renders")
        paths.ensure_dir(folder)
        return "//renders/" + stem
    folder = os.path.join(tempfile.gettempdir(), "animate_previews")
    paths.ensure_dir(folder)
    return os.path.join(folder, stem)


def _snapshot_render(scene):
    render = scene.render
    img = render.image_settings
    ffmpeg = render.ffmpeg
    return {
        "resolution_percentage": render.resolution_percentage,
        "filepath": render.filepath,
        "use_sequencer": render.use_sequencer,
        "media_type": img.media_type,
        "file_format": img.file_format,
        "color_mode": img.color_mode,
        "ffmpeg": {name: getattr(ffmpeg, name) for name in shorts_ready.VIDEO_SETTINGS},
    }


def _restore_render(scene, snap):
    render = scene.render
    img = render.image_settings
    ffmpeg = render.ffmpeg
    render.resolution_percentage = snap["resolution_percentage"]
    render.filepath = snap["filepath"]
    render.use_sequencer = snap["use_sequencer"]
    img.media_type = snap["media_type"]
    img.file_format = snap["file_format"]
    img.color_mode = snap["color_mode"]
    for name, value in snap["ffmpeg"].items():
        setattr(ffmpeg, name, value)


def _largest_view3d(context=None):
    """Return (window, area, region, space) for the largest 3D Viewport, or None."""
    ctx = context if context is not None else bpy.context
    wm = getattr(ctx, "window_manager", None)
    if wm is None or not wm.windows:
        return None
    best = None
    best_px = -1
    for win in wm.windows:
        screen = getattr(win, "screen", None)
        if screen is None:
            continue
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            px = area.width * area.height
            if px > best_px:
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region is not None:
                    best = (win, area, region, area.spaces.active)
                    best_px = px
    return best


def _snapshot_viewport(view_info):
    if view_info is None:
        return None
    _win, _area, _region, space = view_info
    return {
        "show_overlays": space.overlay.show_overlays,
        "view_perspective": space.region_3d.view_perspective,
    }


def _restore_viewport(view_info, snap):
    if view_info is None or snap is None:
        return
    _win, _area, _region, space = view_info
    space.overlay.show_overlays = snap["show_overlays"]
    space.region_3d.view_perspective = snap["view_perspective"]


def render_preview(scene, context=None, *, scale_percent=PREVIEW_SCALE_PERCENT, out_dir=None, render_fn=None):
    """Render a 50 % viewport preview MP4 with the Song slot audio.

    Returns {"filepath": str, "elapsed_s": float, "frames": int, "width": int, "height": int}.
    Raises ValueError if the scene has no camera, or RuntimeError if running headless without `render_fn`.
    """
    global _running
    if scene is None:
        raise ValueError("No active scene")
    if scene.camera is None:
        raise ValueError("No camera yet: make the shot first")
    if render_fn is None and bpy.app.background:
        raise RuntimeError("Preview Video needs a Blender window (no OpenGL viewport in background mode)")
    if _running:
        raise RuntimeError("A Preview Video render is already running")

    view_info = _largest_view3d(context)
    if render_fn is None and view_info is None:
        raise RuntimeError("No 3D Viewport found for Preview Video")

    render_snap = _snapshot_render(scene)
    view_snap = _snapshot_viewport(view_info)
    _running = True
    started = time.perf_counter()
    output_path = ""
    try:
        render = scene.render
        render.resolution_percentage = int(scale_percent)
        shorts_ready.apply_video_output(render)
        render.filepath = preview_filepath(scene, out_dir=out_dir)
        output_path = bpy.path.abspath(render.frame_path(frame=scene.frame_start))
        song._mute_for_render(scene)

        if view_info is not None:
            win, area, region, space = view_info
            space.overlay.show_overlays = False
            space.region_3d.view_perspective = "CAMERA"
        else:
            win = area = region = None

        if render_fn is not None:
            result = render_fn()
        else:
            with bpy.context.temp_override(window=win, area=area, region=region, screen=win.screen):
                result = bpy.ops.render.opengl(animation=True, view_context=True)

        if isinstance(result, set) and "CANCELLED" in result:
            raise RuntimeError("Preview Video render was cancelled")

        elapsed = time.perf_counter() - started
        frames = max(0, int(scene.frame_end) - int(scene.frame_start) + 1)
        width = int(render.resolution_x) * int(scale_percent) // 100
        height = int(render.resolution_y) * int(scale_percent) // 100
        return {
            "filepath": output_path,
            "elapsed_s": round(elapsed, 2),
            "frames": frames,
            "width": width,
            "height": height,
        }
    finally:
        song.restore_after_render(scene)
        _restore_viewport(view_info, view_snap)
        _restore_render(scene, render_snap)
        _running = False


class KYOUSHVI_OT_RenderPreviewVideo(Operator):
    bl_idname = "kyoushvi.render_preview_video"
    bl_label = "Preview Video (50% MP4)"
    bl_description = (
        "Render a fast 50% viewport MP4 through the shot camera with the Song slot audio (H.264 + AAC). "
        "Overlays are hidden during the preview and all scene render settings are restored afterwards. "
        "Saved next to the .blend file in renders/preview_* without overwriting final renders"
    )

    @classmethod
    def poll(cls, context):
        if bpy.app.background or is_running():
            return False
        scene = getattr(context, "scene", None)
        if scene is None or scene.camera is None:
            cls.poll_message_set("No camera yet: make the shot first")
            return False
        return True

    def execute(self, context):
        scene = context.scene
        try:
            info = render_preview(scene, context=context)
        except (ValueError, RuntimeError) as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        msg = "Preview video done (%dx%d, %d frames in %.1f s): %s" % (
            info["width"], info["height"], info["frames"], info["elapsed_s"], info["filepath"],
        )
        activity.log(context, activity.SUCCESS, msg)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


def draw(layout, context):
    """Draw the one-click Preview Video button (for the Render tab and Fast Preview options)."""
    scene = context.scene
    row = layout.row(align=True)
    row.enabled = scene.camera is not None and not is_running()
    row.operator(KYOUSHVI_OT_RenderPreviewVideo.bl_idname, icon="RENDER_ANIMATION")


_CLASSES = (KYOUSHVI_OT_RenderPreviewVideo,)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
