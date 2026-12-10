# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""After Effects style easing for selected keyframes: presets and influence percentages.

The math lives in ease_math.py. This module applies it to F-curves and draws the Easing
panel (Animate tab in the 3D View, Graph Editor and Dope Sheet). Spec: docs/kyoushvi/specs/F2.1.md.
"""
import json
import os
import time

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.types import Panel
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import branding, ease_math, keyops, paths
from setup_wizard.kyoushvi.anim_utils import action_fcurves

_user_presets = {}


def presets_file():
    """Where imported presets are kept, so they follow the user between projects."""
    folder = os.environ.get("ANIMATE_CONFIG_DIR") or os.path.join(bpy.utils.user_resource("CONFIG"), "animate")
    return os.path.join(folder, "ease_presets.json")


def all_presets():
    return {**ease_math.PRESETS, **_user_presets}


def _load_user_presets():
    _user_presets.clear()
    if os.path.isfile(presets_file()):
        presets, problems = ease_math.load_presets(presets_file())
        _user_presets.update(presets)
        for problem in problems:
            print("[ANIMATE] Easing presets: " + problem)


NOTHING_SELECTED = ("Select two or more neighbouring keyframes first. Only channels you can see count "
                    "(in Pose Mode: the selected bones)")
_ANIMATION_EDITORS = {"GRAPH_EDITOR", "DOPESHEET_EDITOR"}
_BONE_PATH = 'pose.bones["'


def _bone_prefix(path):
    """'pose.bones["name"]' at the start of a pose bone's data path, or None for other paths."""
    if not path.startswith(_BONE_PATH):
        return None
    at = len(_BONE_PATH)
    while True:
        end = path.find('"]', at)
        if end < 0:
            return None
        slashes = len(path[:end]) - len(path[:end].rstrip("\\"))
        if slashes % 2 == 0:  # an escaped quote inside the bone name is not the end
            return path[:end + 2]
        at = end + 1


def editable_fcurves(context):
    """The F-curves the easing tools may change: the ones the user can see and edit.

    In the Graph Editor and Dope Sheet this is the editor's own list, after its filters (Only
    Show Selected, hidden and locked channels). Elsewhere (3D View, scripts) it is the animation
    of the selected objects without hidden or locked channels; in Pose Mode a bone's channels
    count only while that bone is selected, as in the Graph Editor.
    """
    area = context.area
    if area is not None and area.type in _ANIMATION_EDITORS:
        return list(getattr(context, "editable_fcurves", None) or [])
    owners = list(dict.fromkeys(list(context.selected_objects) + [context.view_layer.objects.active]))
    curves = []
    for owner in owners:
        if owner is None:
            continue
        bones = None
        if owner.mode == "POSE" and owner.pose is not None:
            bones = {'%s%s"]' % (_BONE_PATH, bpy.utils.escape_identifier(bone.name))
                     for bone in owner.pose.bones if bone.select}
        for curve in action_fcurves(owner):
            if curve.hide or curve.lock:
                continue
            if bones is not None:
                prefix = _bone_prefix(curve.data_path)
                if prefix is not None and prefix not in bones:
                    continue
            curves.append(curve)
    return curves


_sel_buf = np.empty(0, dtype=bool)


def _selection_array(keys):
    """Boolean numpy view of `keys`'s select_control_point flags (reuses one scratch buffer, PERF-07)."""
    global _sel_buf
    count = len(keys)
    if count > len(_sel_buf):
        _sel_buf = np.empty(count, dtype=bool)
    view = _sel_buf[:count]
    keys.foreach_get("select_control_point", view)
    return view


def _selection(curve):
    keys = curve.keyframe_points
    return _selection_array(keys).copy() if len(keys) else np.empty(0, dtype=bool)


def selected_segments(context):
    """(F-curve, index of the first key) for every pair of selected, neighbouring keyframes.

    Only on the F-curves the user can see and edit (editable_fcurves), so the easing never
    changes keys hidden by the editor's filters or on bones that are not selected.
    """
    segments = []
    for curve in editable_fcurves(context):
        keys = curve.keyframe_points
        if len(keys) < 2:
            continue
        chosen = _selection_array(keys)
        starts = np.flatnonzero(chosen[:-1] & chosen[1:])
        if starts.size:
            segments.extend((curve, int(index)) for index in starts)
    return segments


_summary_cache = {}  # area address: (done_time, signature, (segments, first frame, last frame))
_SUMMARY_SECONDS = 0.15


def _summary_signature(context):
    """Lightweight signature of what editable_fcurves(context) would inspect, so selection/action changes miss."""
    area = context.area
    if area is not None and area.type in _ANIMATION_EDITORS:
        curves = getattr(context, "editable_fcurves", None) or ()
        return (area.type, len(curves))
    view_layer = getattr(context, "view_layer", None)
    active = view_layer.objects.active if view_layer is not None else None
    owners = list(dict.fromkeys(list(getattr(context, "selected_objects", ()) or ()) + [active]))
    parts = []
    for owner in owners:
        if owner is None:
            continue
        anim = owner.animation_data
        action = anim.action if anim is not None else None
        bag = keyops.channelbag(owner)
        fc_count = len(bag.fcurves) if bag is not None else 0
        sel_bones = ()
        if owner.mode == "POSE" and owner.pose is not None:
            chosen = getattr(context, "selected_pose_bones", None)
            if chosen is not None:
                sel_bones = tuple(bone.as_pointer() for bone in chosen)
            else:
                sel_bones = tuple(bone.as_pointer() for bone in owner.pose.bones if bone.select)
        parts.append((owner.as_pointer(), owner.mode, action.as_pointer() if action is not None else 0,
                      fc_count, sel_bones))
    return ("VIEW", tuple(parts))


def selection_summary(context):
    """(segment count, first frame, last frame) of what the easing tools would change now.

    Uses a numpy bool array (PERF-07) and caches the answer per area (for _SUMMARY_SECONDS and
    while animation is playing), recording the timestamp after the scan so header and body share it.
    """
    area = context.area
    key = area.as_pointer() if area is not None else 0
    now = time.monotonic()
    sig = _summary_signature(context)
    cached = _summary_cache.get(key)
    playing = context.screen is not None and context.screen.is_animation_playing
    if cached is not None and cached[1] == sig and (playing or now - cached[0] < _SUMMARY_SECONDS):
        return cached[2]
    count, first, last = 0, None, None
    for curve in editable_fcurves(context):
        keys = curve.keyframe_points
        n = len(keys)
        if n < 2:
            continue
        chosen = _selection_array(keys)
        pair = chosen[:-1] & chosen[1:]
        segs = int(np.count_nonzero(pair))
        if not segs:
            continue
        count += segs
        first_idx = int(np.argmax(pair))
        last_idx = len(pair) - 1 - int(np.argmax(pair[::-1]))
        low = keys[first_idx].co.x
        high = keys[last_idx + 1].co.x
        first = low if first is None else min(first, low)
        last = high if last is None else max(last, high)
    result = (count, first, last)
    _summary_cache[key] = (time.monotonic(), sig, result)
    return result


def _frame_text(frame):
    return "%d" % round(frame) if abs(frame - round(frame)) < 1e-3 else "%.1f" % frame


def status_text(context):
    """(text, icon, ready) for the line under Edit Curve: what will change, or what to select first."""
    count, first, last = selection_summary(context)
    if not count:
        return "Select keyframes first", "INFO", False
    return "%d segment%s · frames %s–%s" % (count, "" if count == 1 else "s", _frame_text(first),
                                            _frame_text(last)), "KEYFRAME_HLT", True


def write_segments(segments, make_handles):
    """Give each segment the handles make_handles(key0, key1) returns. Returns the segment count."""
    curves = {}
    for curve, index in segments:
        first, second = curve.keyframe_points[index], curve.keyframe_points[index + 1]
        right, left = make_handles(tuple(first.co), tuple(second.co))
        first.interpolation = "BEZIER"
        first.handle_right_type = "FREE"
        second.handle_left_type = "FREE"
        first.handle_right = right
        second.handle_left = left
        curves[curve.as_pointer()] = curve
    for curve in curves.values():
        curve.update()
    return len(segments)


def apply_to_selected(context, make_handles):
    """Ease every segment between two selected, neighbouring keyframes. Returns the segment count."""
    return write_segments(selected_segments(context), make_handles)


class _EaseOperator:
    bl_options = {"REGISTER", "UNDO"}

    def finish(self, context, make_handles, what):
        segments = apply_to_selected(context, make_handles)
        if not segments:
            self.report({"WARNING"}, NOTHING_SELECTED)
            return {"CANCELLED"}
        for area in context.screen.areas if context.screen else []:
            area.tag_redraw()
        self.report({"INFO"}, "%s applied to %d segment(s)" % (what, segments))
        return {"FINISHED"}


class KYOUSHVI_OT_ApplyEase(_EaseOperator, Operator):
    bl_idname = "kyoushvi.apply_ease"
    bl_label = "Apply Ease"
    bl_description = (
        "Shape the motion between the selected keyframes with this easing, the way an After "
        "Effects ease does. Select two or more neighbouring keyframes first"
    )

    preset: bpy.props.StringProperty(name="Preset", default="Easy Ease")

    def execute(self, context):
        bezier = all_presets().get(self.preset)
        if bezier is None:
            self.report({"ERROR"}, "Unknown easing preset: " + self.preset)
            return {"CANCELLED"}
        return self.finish(context, lambda k0, k1: ease_math.handles_from_bezier(k0, k1, bezier), self.preset)


class KYOUSHVI_OT_ApplyEaseInfluence(_EaseOperator, Operator):
    bl_idname = "kyoushvi.apply_ease_influence"
    bl_label = "Apply Influence"
    bl_description = (
        "Ease the selected keyframes using the two influence percentages, like Keyframe Velocity "
        "in After Effects: a higher number makes the motion start or end more gently"
    )

    def execute(self, context):
        scene = context.scene
        out_influence, in_influence = scene.ky_ease_out_influence, scene.ky_ease_in_influence
        return self.finish(
            context,
            lambda k0, k1: ease_math.handles_from_influence(k0, k1, out_influence, 0.0, in_influence, 0.0),
            "Influence %.0f%% / %.0f%%" % (out_influence, in_influence))


class KYOUSHVI_OT_ImportEasePresets(Operator):
    bl_idname = "kyoushvi.import_ease_presets"
    bl_label = "Import Presets"
    bl_description = (
        "Add easing presets from a JSON file of named cubic-bezier values, e.g. "
        '{"My ease": [0.3, 0, 0.2, 1]}. They are kept for all your projects'
    )

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, _context):
        presets, problems = ease_math.load_presets(self.filepath)
        for problem in problems:
            self.report({"WARNING"}, problem)
        if not presets:
            self.report({"ERROR"}, "No usable preset found in that file")
            return {"CANCELLED"}
        _user_presets.update(presets)
        target = presets_file()
        paths.ensure_dir(os.path.dirname(target))
        with open(target, "w", encoding="utf-8") as handle:
            json.dump({name: list(values) for name, values in _user_presets.items()}, handle, indent=1)
        self.report({"INFO"}, "%d preset(s) imported" % len(presets))
        return {"FINISHED"}


QUICK_PRESETS = tuple(name for name in ease_math.PRESETS if name != "Linear")  # Linear is under More


def _preset_grid(layout, names):
    grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    for name in names:
        grid.operator(KYOUSHVI_OT_ApplyEase.bl_idname, text=name).preset = name


def draw(layout, context):
    """Easing section: Edit Curve, what it will change, the quick presets, then More (closed).

    Without selected keyframes the top part is greyed out (still clickable: a click says what
    to select).
    """
    from setup_wizard.kyoushvi import animate_sections  # the Animate tab's shared section pieces
    scene = context.scene
    text, icon, ready = status_text(context)
    column = layout.column()
    column.active = ready
    row = column.row()
    row.scale_y = animate_sections.MAIN_SCALE_Y
    row.operator("kyoushvi.edit_curve", text="Edit Curve", icon="IPO_BEZIER")  # curve_editor.py
    status = column.row()
    status.alignment = "CENTER"
    status.label(text=text, icon=icon)
    _preset_grid(column, QUICK_PRESETS)
    body = animate_sections.more(layout, "ky_easing_more")
    if body is None:
        return
    body.operator(KYOUSHVI_OT_ApplyEase.bl_idname, text="Linear").preset = "Linear"
    column = body.column(align=True)
    column.prop(scene, "ky_ease_out_influence")
    column.prop(scene, "ky_ease_in_influence")
    column.operator(KYOUSHVI_OT_ApplyEaseInfluence.bl_idname)
    if _user_presets:
        body.label(text="My presets")
        _preset_grid(body, _user_presets)
    body.operator(KYOUSHVI_OT_ImportEasePresets.bl_idname, icon="IMPORT")


class _EasingPanel:
    bl_label = "Easing"
    bl_region_type = "UI"
    bl_category = branding.TAB
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        draw(self.layout, context)


_easing_header_gen = {}  # area pointer -> header redraw count
_easing_body_gen = {}    # area pointer -> header count at last KYOUSHVI_PT_Easing.draw()


def _area_key(context):
    area = getattr(context, "area", None)
    return area.as_pointer() if area is not None else 0


def is_easing_open(context):
    """True while KYOUSHVI_PT_Easing drew its body on the previous redraw for this area (PERF-07)."""
    key = _area_key(context)
    header_gen = _easing_header_gen.get(key, 0)
    return header_gen > 0 and _easing_body_gen.get(key, 0) == header_gen


def _mark_easing_open(context):
    key = _area_key(context)
    header_gen = _easing_header_gen.get(key, 0)
    if header_gen == 0:
        header_gen = 1
        _easing_header_gen[key] = header_gen
    was_open = _easing_body_gen.get(key, 0) == header_gen
    _easing_body_gen[key] = header_gen
    return was_open


def invalidate_cache(*_args):
    """Clear the easing selection summary cache and open-panel tracker."""
    _summary_cache.clear()
    _easing_header_gen.clear()
    _easing_body_gen.clear()


@persistent
def _on_load_post(*_args):
    invalidate_cache()


class KYOUSHVI_PT_Easing(_EasingPanel, Panel):
    bl_idname = "KYOUSHVI_PT_Easing"
    bl_space_type = "VIEW_3D"
    bl_order = 42  # the Polish tab's last section: animate_sections.EASING_ORDER

    @classmethod
    def poll(cls, context):  # a top-level panel of the Polish tab, like the other sections
        from setup_wizard.kyoushvi import animate_ui
        return animate_ui.tab_shows(context, "POLISH")

    def draw_header(self, _context):  # an icon like the other sections (the editors' panels keep none)
        self.layout.label(icon="IPO_EASE_IN_OUT")

    def draw_header_preset(self, context):  # like the other sections: what Edit Curve would change now
        from setup_wizard.kyoushvi import animate_sections
        key = _area_key(context)
        was_open = is_easing_open(context)
        _easing_header_gen[key] = _easing_header_gen.get(key, 0) + 1
        # PERF-07: skip scanning keyframes while the Easing panel is folded.
        text = header_text(context) if was_open else ""
        animate_sections.draw_status(self.layout, context, "Easing", text)

    def draw(self, context):
        was_open = _mark_easing_open(context)
        draw(self.layout, context)
        if not was_open and getattr(context, "area", None) is not None and selection_summary(context)[0]:
            context.area.tag_redraw()


def header_text(context):
    """The Easing section's header: "3 segments" while keyframes are selected, else nothing."""
    count = selection_summary(context)[0]
    return "%d segment%s" % (count, "" if count == 1 else "s") if count else ""


class KYOUSHVI_PT_EasingGraph(_EasingPanel, Panel):
    bl_idname = "KYOUSHVI_PT_EasingGraph"
    bl_space_type = "GRAPH_EDITOR"
    bl_options = set()


class KYOUSHVI_PT_EasingDopeSheet(_EasingPanel, Panel):
    bl_idname = "KYOUSHVI_PT_EasingDopeSheet"
    bl_space_type = "DOPESHEET_EDITOR"
    bl_options = set()


PANELS = (KYOUSHVI_PT_Easing, KYOUSHVI_PT_EasingGraph, KYOUSHVI_PT_EasingDopeSheet)
_OPERATORS = (KYOUSHVI_OT_ApplyEase, KYOUSHVI_OT_ApplyEaseInfluence, KYOUSHVI_OT_ImportEasePresets)
_SCENE_PROPERTIES = {
    "ky_ease_out_influence": bpy.props.FloatProperty(
        name="Out Influence", default=100 / 3, min=0.1, max=100.0, subtype="PERCENTAGE",
        description="How gently the motion leaves the first keyframe. 33% is After Effects' Easy Ease"),
    "ky_ease_in_influence": bpy.props.FloatProperty(
        name="In Influence", default=100 / 3, min=0.1, max=100.0, subtype="PERCENTAGE",
        description="How gently the motion arrives at the second keyframe. 33% is After Effects' Easy Ease"),
}


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _OPERATORS + PANELS:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)
    _load_user_presets()
    from setup_wizard.kyoushvi import curve_editor  # imports this module, so it is loaded here
    curve_editor.register()


def unregister():
    from setup_wizard.kyoushvi import curve_editor
    curve_editor.unregister()
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    invalidate_cache()
    for cls in reversed(_OPERATORS + PANELS):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
