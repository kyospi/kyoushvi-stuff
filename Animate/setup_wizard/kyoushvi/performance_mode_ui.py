# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Performance Mode (shown as "Full look | Fast preview"), its options and the playback fps measurement.

Drawn at the top of the Animate panel; the status line lives in Activity (activity.py).
"""
import time

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, preview_video, vram
from setup_wizard.kyoushvi import performance_mode as pm

_WARM_UP_SECONDS = 1.0
_MEASURE_SECONDS = 4.0
_frames_seen = {"count": 0}
_rendering = False
_auto_switched = set()  # scene pointers switched to Fast preview by Auto mode on playback start


def _count_frame(_scene, *_args):
    _frames_seen["count"] += 1


def is_rendering():
    """True while a final render or Preview Video render is running."""
    return _rendering or bpy.app.is_job_running("RENDER") or preview_video.is_running()


NO_CHARACTER = "No character set up by Animate was found in this scene"


def switch(scene, fast, *, _from_auto=False):
    """Show the full look (fast=False) or the Fast preview (Performance Mode) in the viewport.

    The one code path behind the toggle operator and the Full look | Fast preview switch.
    Returns (changed, [(report type set, message)]) for the caller to show.
    """
    if not _from_auto:
        _auto_switched.discard(scene.as_pointer())
    if fast == pm.is_enabled(scene):
        return False, []
    if not fast:
        problems = pm.disable(scene)
        # Look's outline switch was kept away from the viewport while the mode was on.
        from setup_wizard.kyoushvi import look
        if hasattr(scene, "ky_look_outline"):
            look.set_outline(scene, scene.ky_look_outline)
            if not getattr(scene, "ky_full_vp_outlines", True):
                pm.sync_full_viewport_overrides(scene)
        if problems:
            return True, [({"WARNING"}, problem) for problem in problems]
        return True, [({"INFO"}, "Full look: materials, outlines and effects are back in the viewport")]
    if not pm.find_characters(scene):
        return False, [({"WARNING"}, NO_CHARACTER)]
    limit_tex = False if _from_auto else scene.ky_perf_limit_textures
    counts = pm.enable(scene, limit_textures=limit_tex)
    messages = [({"INFO"}, "Fast preview on: %s, %s made light, %d kept. Renders still use the full look"
                 % (activity.count_text(counts["characters"], "character"),
                    activity.count_text(counts["lightened"], "material"), counts["kept"]))]
    if counts.get("linked"):
        messages.append(({"WARNING"}, "%s linked from another file kept the full look: Animate cannot change "
                         "linked objects" % activity.count_text(counts["linked"], "mesh")))
    return True, messages


class KYOUSHVI_OT_TogglePerformanceMode(Operator):
    bl_idname = "kyoushvi.toggle_performance_mode"
    bl_label = "Fast Preview"
    bl_description = (
        "Make every character set up by Animate in this scene light for smooth playback: plain "
        "base-color materials, no outlines or heavy modifiers in the viewport. Click again to "
        "put everything back. Renders always use the full look; while a render runs, the rest of "
        "Blender waits, which leaves the video memory to the render"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        changed, messages = switch(scene, not pm.is_enabled(scene))
        for kind, message in messages:
            self.report(kind, message)
        return {"FINISHED"} if changed else {"CANCELLED"}


VIEW_MODES = (
    ("FULL", "Full look", "Show the characters with their full materials, outlines and effects", 0),
    ("FAST", "Fast preview",
     "Light materials and no heavy effects in the viewport, for smooth playback. "
     "Renders always use the full look; while a render runs, the rest of Blender waits", 1),
)


def _get_view_mode(scene):
    return 1 if pm.is_enabled(scene) else 0


def _set_view_mode(scene, value):
    _changed, messages = switch(scene, value == 1)
    activity.log_reports(bpy.context, messages)  # no operator here, so Activity is where they show


class KYOUSHVI_OT_MeasurePlaybackFps(Operator):
    bl_idname = "kyoushvi.measure_playback_fps"
    bl_label = "Measure Playback FPS"
    bl_description = (
        "Play the animation for about five seconds and show the average frames per second. "
        "Run it once with Full look and once with Fast preview to compare. Press Esc to stop early"
    )

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and context.window is not None and context.screen is not None

    def invoke(self, context, _event):
        return self.execute(context)

    def execute(self, context):
        self._started = time.perf_counter()
        self._measure_from = None
        self._started_playback = not context.screen.is_animation_playing
        if self._started_playback:
            bpy.ops.screen.animation_play()
        if _count_frame not in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.append(_count_frame)
        self._timer = context.window_manager.event_timer_add(0.1, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _finish(self, context, cancelled):
        context.window_manager.event_timer_remove(self._timer)
        if _count_frame in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.remove(_count_frame)
        if self._started_playback and context.screen.is_animation_playing:
            bpy.ops.screen.animation_play()
        if cancelled or self._measure_from is None:
            self.report({"INFO"}, "FPS measurement stopped")
            return {"CANCELLED"}
        elapsed = time.perf_counter() - self._measure_from
        fps = _frames_seen["count"] / elapsed if elapsed > 0 else 0.0
        scene = context.scene
        scene.ky_perf_last_fps = fps
        scene.ky_perf_last_fps_mode_on = pm.is_enabled(scene)
        self.report({"INFO"}, "Playback: %.1f fps (%s)" % (fps, _mode_name(pm.is_enabled(scene))))
        return {"FINISHED"}

    def modal(self, context, event):
        if event.type == "ESC":
            return self._finish(context, cancelled=True)
        if event.type == "TIMER":
            now = time.perf_counter()
            if self._measure_from is None and now - self._started >= _WARM_UP_SECONDS:
                # Skip the first second: shaders and caches are still warming up.
                self._measure_from = now
                _frames_seen["count"] = 0
            elif self._measure_from is not None and now - self._measure_from >= _MEASURE_SECONDS:
                return self._finish(context, cancelled=False)
        return {"PASS_THROUGH"}


def _mode_name(fast):
    return "Fast preview" if fast else "Full look"


def _on_full_vp_toggle(scene, _context):
    pm.sync_full_viewport_overrides(scene)


def _on_auto_changed(scene, _context):
    if not getattr(scene, "ky_perf_auto", False):
        ptr = scene.as_pointer()
        if ptr in _auto_switched:
            _auto_switched.discard(ptr)
            if pm.is_enabled(scene) and not is_rendering():
                switch(scene, False, _from_auto=True)


class KYOUSHVI_OT_FullLookPreset(Operator):
    bl_idname = "kyoushvi.full_look_preset"
    bl_label = "Full Look Viewport Preset"
    bl_description = (
        "Switch Full look viewport-only toggles together: Smooth Full Look (15+ fps on 4 GB GPUs) "
        "hides outlines, shadows, ray tracing and viewport compositor while keeping toon shaders; "
        "All On restores everything. Final renders are never changed"
    )
    bl_options = {"REGISTER", "UNDO"}

    mode: bpy.props.EnumProperty(
        name="Preset",
        items=(
            ("SMOOTH", "Smooth Full Look",
             "Hide outlines, shadows, ray tracing and compositor in the viewport only (keeps toon shaders)"),
            ("ALL_ON", "All Full Look On",
             "Show outlines, light vectors, shadows, ray tracing and compositor in the viewport again"),
        ),
        default="SMOOTH",
    )

    def execute(self, context):
        scene = context.scene
        if self.mode == "SMOOTH":
            pm.apply_smooth_full_look(scene)
            self.report({"INFO"}, "Smooth Full Look on (viewport only; renders stay full quality)")
        else:
            pm.reset_full_viewport_overrides(scene)
            self.report({"INFO"}, "Full look viewport toggles reset: everything shown again")
        return {"FINISHED"}


def draw_toggle(layout, context):
    """The Full look | Fast preview switch and its options, always at the top of the Animate panel.

    How many materials Fast preview made light is shown in Activity (activity.performance_line).
    """
    scene = context.scene
    row = layout.row(align=True)
    switch_row = row.row(align=True)
    # Nothing to make light without a character; switching back is always possible.
    switch_row.enabled = pm.is_enabled(scene) or bool(pm.find_characters(scene))
    switch_row.prop(scene, "ky_view_mode", expand=True)
    row.popover(panel=KYOUSHVI_PT_FastPreviewOptions.__name__, text="", icon="PREFERENCES")


def draw_options(layout, context):
    """Fast preview extras, Auto mode, Full look viewport toggles, and Preview Video."""
    scene = context.scene
    layout.prop(scene, "ky_perf_auto")
    row = layout.row()
    row.enabled = not pm.is_enabled(scene)  # applied when the mode is switched on
    row.prop(scene, "ky_perf_limit_textures")

    box = layout.box()
    box.label(text="Full look (viewport only)")
    preset_row = box.row(align=True)
    op_smooth = preset_row.operator(KYOUSHVI_OT_FullLookPreset.bl_idname, text="Smooth (15+ fps)")
    if op_smooth is not None:
        op_smooth.mode = "SMOOTH"
    op_all = preset_row.operator(KYOUSHVI_OT_FullLookPreset.bl_idname, text="All On")
    if op_all is not None:
        op_all.mode = "ALL_ON"
    col = box.column(align=True)
    col.prop(scene, "ky_full_vp_outlines")
    col.prop(scene, "ky_full_vp_vectors")
    col.prop(scene, "ky_full_vp_shadows")
    col.prop(scene, "ky_full_vp_raytracing")
    col.prop(scene, "ky_full_vp_compositor")

    preview_video.draw(layout, context)
    layout.operator(KYOUSHVI_OT_MeasurePlaybackFps.bl_idname, icon="TIME")
    if scene.ky_perf_last_fps > 0.0:
        layout.label(text="Last: %.1f fps (%s)" % (scene.ky_perf_last_fps,
                                                   _mode_name(scene.ky_perf_last_fps_mode_on)))
    layout.label(text="Renders always use the full look", icon="INFO")
    if pm.texture_limit_original():
        layout.label(text="Textures limited to 1K until Full look", icon="TEXTURE")
    vram.draw_laptop_safe(layout, context)


class KYOUSHVI_PT_FastPreviewOptions(bpy.types.Panel):
    # Opened from the small button next to the Full look | Fast preview switch.
    bl_label = "Fast Preview"
    bl_description = "Fast preview options: show smaller textures, or measure how smoothly the animation plays"
    bl_space_type = "VIEW_3D"
    bl_region_type = "HEADER"  # a popover only: never drawn as a sidebar panel
    bl_ui_units_x = 12

    def draw(self, context):
        self.layout.label(text="Fast Preview Options")
        draw_options(self.layout, context)


_CLASSES = (
    KYOUSHVI_OT_TogglePerformanceMode,
    KYOUSHVI_OT_MeasurePlaybackFps,
    KYOUSHVI_OT_FullLookPreset,
    KYOUSHVI_PT_FastPreviewOptions,
)
_SCENE_PROPERTIES = {
    "ky_view_mode": bpy.props.EnumProperty(
        name="Viewport Look", items=VIEW_MODES, get=_get_view_mode, set=_set_view_mode,
        options=set(),  # a switch, not something to keyframe
        description="Full look, or a Fast preview for smooth playback (also called Performance Mode)"),
    "ky_perf_auto": bpy.props.BoolProperty(
        name="Auto Fast on Play", default=False, options=set(), update=_on_auto_changed,
        description=(
            "Automatically switch to Fast preview when playback starts and return to Full look when "
            "playback stops (under 0.3 s). Never triggers during a render, and leaves your manual "
            "Fast preview choice untouched")),
    "ky_perf_enabled": bpy.props.BoolProperty(
        name="Performance Mode", default=False, options={"HIDDEN"},
        description="Whether Performance Mode is on. Use the Performance Mode button to change it"),
    "ky_perf_state": bpy.props.StringProperty(
        name="Performance Mode Snapshot", default="", options={"HIDDEN"},
        description="Values Performance Mode changed, kept so they can be restored"),
    "ky_full_vp_state": bpy.props.StringProperty(
        name="Full Look Viewport Snapshot", default="", options={"HIDDEN"},
        description="Values Full look viewport-only toggles changed, kept so renders and resets restore them"),
    "ky_full_vp_outlines": bpy.props.BoolProperty(
        name="Outlines", default=True, options=set(), update=_on_full_vp_toggle,
        description=(
            "Show character outline Geometry Nodes in the viewport "
            "(off saves ~100-158 ms/frame; renders unchanged)")),
    "ky_full_vp_vectors": bpy.props.BoolProperty(
        name="Light Vectors", default=True, options=set(), update=_on_full_vp_toggle,
        description="Show character light/face vector Geometry Nodes in the viewport (renders unchanged)"),
    "ky_full_vp_shadows": bpy.props.BoolProperty(
        name="Shadows", default=True, options=set(), update=_on_full_vp_toggle,
        description="Show EEVEE shadows in the viewport during Full look (renders and saved files unchanged)"),
    "ky_full_vp_raytracing": bpy.props.BoolProperty(
        name="Ray Tracing", default=True, options=set(), update=_on_full_vp_toggle,
        description="Show EEVEE ray tracing in the viewport during Full look (renders and saved files unchanged)"),
    "ky_full_vp_compositor": bpy.props.BoolProperty(
        name="Compositor", default=True, options=set(), update=_on_full_vp_toggle,
        description="Show the viewport compositor in 3D views during Full look (renders unchanged)"),
    "ky_perf_limit_textures": bpy.props.BoolProperty(
        name="Limit Textures to 1K", default=False,
        description=(
            "While Fast preview is on, show textures at 1024 px at most to save video memory. "
            "This changes a Blender preference for the viewport only: renders, other files and the "
            "next Blender session keep your own setting")),
    "ky_perf_last_fps": bpy.props.FloatProperty(
        name="Last Measured FPS", default=0.0, options={"HIDDEN"}),
    "ky_perf_last_fps_mode_on": bpy.props.BoolProperty(
        name="Last Measurement Had Performance Mode On", default=False, options={"HIDDEN"}),
}
_OBJECT_PROPERTIES = {
    pm.ID_PROP: bpy.props.StringProperty(
        name="Fast Preview Id", default="", options={"HIDDEN"},
        description="Set while Fast preview is on: finds this mesh again even after it is renamed"),
}


@bpy.app.handlers.persistent
def _use_render_look(*_args):
    """Before a render: scenes get their own EEVEE settings back, textures their own size.

    A render runs these from its own thread; Fast preview keeps Lock Interface on, so the viewport is
    not reading the scene meanwhile. Skipped during Preview Video viewport renders (X-02).
    """
    global _rendering
    if preview_video.is_running():
        return
    _rendering = True
    for scene in bpy.data.scenes:
        pm.apply_render_look(scene)
        if vram.is_laptop_safe(scene):
            vram.enforce_render_settings(scene)
    pm.suspend_texture_limit()


@bpy.app.handlers.persistent
def _use_viewport_look(*_args):
    """After a render (finished or stopped): the light viewport settings again."""
    global _rendering
    if preview_video.is_running():
        return
    _rendering = False
    for scene in bpy.data.scenes:
        pm.apply_viewport_look(scene)
    pm.resume_texture_limit()


@bpy.app.handlers.persistent
def _on_playback_pre(*args):
    """Auto mode: switch to Fast preview when playback starts (< 0.3 s), never during render."""
    scene = args[0] if args and isinstance(args[0], bpy.types.Scene) else getattr(bpy.context, "scene", None)
    if scene is None or not getattr(scene, "ky_perf_auto", False):
        return
    if is_rendering() or pm.is_enabled(scene) or not pm.find_characters(scene):
        return
    changed, _messages = switch(scene, True, _from_auto=True)
    if changed:
        _auto_switched.add(scene.as_pointer())


@bpy.app.handlers.persistent
def _on_playback_post(*args):
    """Auto mode: return to Full look when playback stops (only if Auto switched Fast preview on)."""
    scene = args[0] if args and isinstance(args[0], bpy.types.Scene) else getattr(bpy.context, "scene", None)
    if scene is None:
        return
    ptr = scene.as_pointer()
    if ptr not in _auto_switched:
        return
    _auto_switched.discard(ptr)
    if is_rendering():
        return
    if pm.is_enabled(scene):
        switch(scene, False, _from_auto=True)


@bpy.app.handlers.persistent
def _before_save(*_args):
    """Before a save: scenes get their own EEVEE settings back, so the file holds the user's values. The texture
    limit is a preference, which no .blend file holds, so it stays: setting it frees every image's GPU textures, and
    each Ctrl+S reloaded all of them twice (review fix)."""
    for scene in bpy.data.scenes:
        pm.apply_render_look(scene)


@bpy.app.handlers.persistent
def _after_save(*_args):
    """After a save (done or failed): the light viewport settings again."""
    for scene in bpy.data.scenes:
        pm.apply_viewport_look(scene)


@bpy.app.handlers.persistent
def _after_load(*_args):
    """A file was opened: its scenes decide the viewport settings and the texture limit."""
    global _rendering
    _rendering = False
    _auto_switched.clear()
    pm.resume_texture_limit()  # a render or save that never reported back does not hold the limit
    for scene in bpy.data.scenes:
        pm.apply_viewport_look(scene)
    pm.sync_texture_limit()


@bpy.app.handlers.persistent
def _after_undo(*_args):
    """Undo and redo bring scenes back but not preferences: match the texture limit to them."""
    pm.sync_texture_limit()


@bpy.app.handlers.persistent
def _before_exit(*_args):
    """Blender is quitting and saves its preferences right after this: the user's own texture size."""
    pm.release_texture_limit(at_exit=True)


_HANDLERS = (
    ("render_init", _use_render_look), ("render_complete", _use_viewport_look),
    ("render_cancel", _use_viewport_look), ("save_pre", _before_save),
    ("save_post", _after_save), ("save_post_fail", _after_save),
    ("load_post", _after_load), ("undo_post", _after_undo), ("redo_post", _after_undo),
    ("exit_pre", _before_exit),
    ("animation_playback_pre", _on_playback_pre), ("animation_playback_post", _on_playback_post),
)


def register():
    # Safe to repeat: upstream's register() can run more than once in a session.
    vram.register()
    preview_video.register()
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for name, prop in _OBJECT_PROPERTIES.items():
        setattr(bpy.types.Object, name, prop)
    for handler_list, function in _HANDLERS:
        if function not in getattr(bpy.app.handlers, handler_list):
            getattr(bpy.app.handlers, handler_list).append(function)
    pm.recover_texture_limit()
    if isinstance(bpy.data, bpy.types.BlendData):  # not while Blender starts: load_post follows then
        pm.sync_texture_limit()


def unregister():
    global _rendering
    _rendering = False
    _auto_switched.clear()
    pm.release_texture_limit()
    for handler_list, function in _HANDLERS:
        if function in getattr(bpy.app.handlers, handler_list):
            getattr(bpy.app.handlers, handler_list).remove(function)
    for name in _OBJECT_PROPERTIES:
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    preview_video.unregister()
    vram.unregister()
