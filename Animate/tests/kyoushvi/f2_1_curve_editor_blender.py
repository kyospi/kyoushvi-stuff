# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R2 step 4: the Easing curve editor overlay (setup_wizard/kyoushvi/curve_editor.py).

Headless (part of the suite): card layout and hit testing, handle dragging, presets, the
influence slider, exact restore, the execute path and registration.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_1_curve_editor_blender.py

Windowed (draws the card, simulates mouse and keys, saves screenshots to <out folder>):

    blender --factory-startup --enable-event-simulate \
        --python tests/kyoushvi/f2_1_curve_editor_blender.py -- <out folder>

Set BLENDER_USER_CONFIG to a temporary folder for the windowed run so your preferences are
never touched. The windowed run exits with code 0 when every check passed.
"""
import os
import sys
import tempfile
from pathlib import Path

work = Path(tempfile.mkdtemp(prefix="r2_curve_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(work / "config")  # keep the user's real presets untouched

import addon_utils  # noqa: E402
import bpy  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []
LOG = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    line = "%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else "")
    LOG.append(line)
    print(line, flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import ae_curve, curve_editor, ease_math  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

PRESETS = ease_math.PRESETS


def fake_measure(text, size):
    return len(text) * size * 0.55


def make_mover(name="Mover"):
    """An empty with location x keyed 0 -> 10 -> 4 and location y keyed with other handle types."""
    scene = bpy.context.scene
    mover = bpy.data.objects.new(name, None)
    scene.collection.objects.link(mover)
    for frame, x, y in ((1, 0.0, 0.0), (25, 10.0, 3.0), (49, 4.0, -2.0)):
        mover.location = (x, y, 0.0)
        mover.keyframe_insert("location", index=0, frame=frame)
        mover.keyframe_insert("location", index=1, frame=frame)
    curve_y = [c for c in action_fcurves(mover) if c.array_index == 1][0]
    curve_y.keyframe_points[0].interpolation = "LINEAR"
    curve_y.keyframe_points[1].handle_left_type = "VECTOR"
    curve_y.keyframe_points[1].handle_right_type = "ALIGNED"
    curve_y.update()
    for obj in scene.objects:
        obj.select_set(obj == mover)
    bpy.context.view_layer.objects.active = mover
    return mover


def key_state(obj):
    """Everything about every key that the editor may touch, rounded for comparison."""
    state = []
    for curve in action_fcurves(obj):
        for key in curve.keyframe_points:
            state.append((curve.array_index, key.interpolation, key.handle_left_type, key.handle_right_type,
                          tuple(round(v, 5) for v in key.handle_left), tuple(round(v, 5) for v in key.handle_right)))
    return state


def select_keys(obj, indices):
    for curve in action_fcurves(obj):
        for index, key in enumerate(curve.keyframe_points):
            key.select_control_point = index in indices


def curve_x(obj):
    return [c for c in action_fcurves(obj) if c.array_index == 0][0]


def matches(bezier, obj, segment=0):
    """True when the x curve's segment has the handles of `bezier`.

    Blender moves a handle that sits exactly on its key 0.001 frame away (Ease In/Out), hence
    the tolerance.
    """
    keys = curve_x(obj).keyframe_points
    first, second = keys[segment], keys[segment + 1]
    right, left = ease_math.handles_from_bezier(tuple(first.co), tuple(second.co), bezier)
    return (all(abs(a - b) < 2e-3 for a, b in zip(first.handle_right, right))
            and all(abs(a - b) < 2e-3 for a, b in zip(second.handle_left, left)))


# ======================================================================== headless checks
def headless_checks():
    # ---- registration and the panel hook ----
    check("the Edit Curve operator is registered as kyoushvi.edit_curve",
          curve_editor.KYOUSHVI_OT_EditCurve.is_registered and hasattr(bpy.types, "KYOUSHVI_OT_edit_curve"))
    check("the operator explains what happens in plain words",
          len(curve_editor.KYOUSHVI_OT_EditCurve.bl_description) > 80)
    check("the operator makes one undo step", "UNDO" in curve_editor.KYOUSHVI_OT_EditCurve.bl_options)
    curve_prop = bpy.ops.kyoushvi.edit_curve.get_rna_type().properties["bezier"]
    check("Adjust Last Operation does not show the four raw curve numbers", curve_prop.is_hidden)

    class Recorder:
        """Stands in for a panel layout and writes down what the Easing section draws."""

        def __init__(self, more_open):
            self.ops, self.labels, self.panels, self.more_open = [], [], [], more_open

        def __getattr__(self, _name):
            return lambda *args, **kwargs: self

        def operator(self, idname, **kwargs):
            self.ops.append((idname, kwargs.get("text")))
            return type("Props", (), {})()

        def label(self, text="", icon="NONE", **_kwargs):
            self.labels.append((text, icon))

        def panel(self, idname, default_closed=False):
            self.panels.append((idname, default_closed))
            return self, (self if self.more_open else None)

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    closed = Recorder(more_open=False)
    ae_curve.draw(closed, bpy.context)
    quick = [text for op, text in closed.ops if op == "kyoushvi.apply_ease"]
    check("the Easing section shows Edit Curve, then six quick presets (three full rows)",
          closed.ops[0] == ("kyoushvi.edit_curve", "Edit Curve") and quick == list(ae_curve.QUICK_PRESETS)
          and len(quick) == 6 and len(closed.ops) == 7, closed.ops)
    check("... with More closed by default", closed.panels == [("ky_easing_more", True)], closed.panels)
    check("a status line says what to select when no keys are selected",
          closed.labels and closed.labels[0][0] == "Select keyframes first", closed.labels)
    check("... and Edit Curve, the status and the presets are greyed out then",
          getattr(closed, "active", True) is False)
    opened = Recorder(more_open=True)
    ae_curve.draw(opened, bpy.context)
    more = [entry for entry in opened.ops if entry not in closed.ops]
    check("More holds Linear, the influence numbers and Import Presets",
          ("kyoushvi.apply_ease", "Linear") in more and any(op == "kyoushvi.apply_ease_influence" for op, _t in more)
          and any(op == "kyoushvi.import_ease_presets" for op, _t in more), more)

    # ---- layout ----
    layout = curve_editor.CardLayout((0, 0, 900, 700), 1.0, fake_measure)
    x, y, width, height = layout.card
    check("at UI scale 1 the card is 300 px wide in the bottom-right corner",
          abs(width - 300) < 1e-6 and x + width > 900 - 30 and y < 30 and layout.fits, layout.card)
    inside = all(curve_editor._inside(layout.card, (rx, ry)) and curve_editor._inside(layout.card, (rx + rw, ry + rh))
                 for _name, (rx, ry, rw, rh) in layout.chips)
    check("all seven preset chips sit on the card", len(layout.chips) == 7 and inside,
          [name for name, _rect in layout.chips])
    overlaps = [(a, b) for i, (a, ra) in enumerate(layout.chips) for b, rb in layout.chips[i + 1:]
                if ra[0] < rb[0] + rb[2] and rb[0] < ra[0] + ra[2] and ra[1] < rb[1] + rb[3] and rb[1] < ra[1] + ra[3]]
    check("no two chips overlap", not overlaps, overlaps)
    px, py, pw, ph = layout.plot
    check("the plot is on the card, the influence slider on its right",
          curve_editor._inside(layout.card, (px, py)) and curve_editor._inside(layout.card, (px + pw, py + ph))
          and layout.slider[0] > px + pw and layout.slider[1] == py and abs(layout.slider[2] - (py + ph)) < 1e-6)
    chip_tops = max(rect[1] + rect[3] for _name, rect in layout.chips)
    check("the chips are below the plot", chip_tops < py)

    big = curve_editor.CardLayout((0, 0, 1600, 1200), 2.0, fake_measure)
    check("the card scales with the UI scale", abs(big.card[2] - 600) < 1e-6 and abs(big.scale - 2.0) < 1e-6,
          big.card)
    offset = curve_editor.CardLayout((0, 24, 840, 700), 1.0, fake_measure)
    check("a sidebar or a bottom bar overlapping the view pushes the card aside",
          abs(offset.card[0] + offset.card[2] - (840 - curve_editor.MARGIN)) < 1e-6
          and abs(offset.card[1] - (24 + curve_editor.MARGIN)) < 1e-6, offset.card)
    small = curve_editor.CardLayout((0, 0, 260, 220), 1.0, fake_measure)
    check("in a small editor the card shrinks to fit",
          small.fits and small.scale < 1.0 and small.card[0] + small.card[2] <= 260 and small.card[1] + small.card[3] <= 220,
          (small.scale, small.card))
    tiny = curve_editor.CardLayout((0, 0, 90, 60), 1.0, fake_measure)
    check("in a tiny editor the card keeps a readable size and says it does not fit",
          not tiny.fits and abs(tiny.scale - curve_editor.MIN_SCALE) < 1e-6)

    # ---- the card looks the same in the 3D View (linear blending) and the 2D editors ----
    card = curve_editor.CARD
    faint = curve_editor.linear_alpha((1.0, 1.0, 1.0, 0.07))
    to_linear = curve_editor._to_linear
    mixed_linear = to_linear(card[1]) + faint[3] * (1.0 - to_linear(card[1]))
    check("a faint line is made fainter for the 3D View so it looks as faint as in the Graph Editor",
          faint[3] < 0.07 and abs(mixed_linear - to_linear(card[1] + 0.07 * (1.0 - card[1]))) < 1e-4, faint)
    check("opaque colors are left alone", curve_editor.linear_alpha(curve_editor.ACCENT) == curve_editor.ACCENT)

    yrange = curve_editor.fit_range(PRESETS["Easy Ease"])
    back = layout.from_pixels(yrange, layout.to_pixels(yrange, 0.3, 0.7))
    check("plot pixels and curve values convert both ways", abs(back[0] - 0.3) < 1e-9 and abs(back[1] - 0.7) < 1e-9)
    wide = curve_editor.fit_range(PRESETS["Overshoot"])
    check("the plot grows to show an overshoot", wide[1] > 1.35 and yrange[0] < 0 < 1 < yrange[1], (yrange, wide))

    bezier = PRESETS["Easy Ease"]
    out_spot = layout.to_pixels(yrange, bezier[0], bezier[1])
    in_spot = layout.to_pixels(yrange, bezier[2], bezier[3])
    chip_name, chip_rect = layout.chips[3]
    hits = {
        "out": layout.hit(yrange, bezier, (out_spot[0] + 4, out_spot[1] - 3)),
        "in": layout.hit(yrange, bezier, in_spot),
        "slider": layout.hit(yrange, bezier, (layout.slider[0], (layout.slider[1] + layout.slider[2]) / 2)),
        "chip": layout.hit(yrange, bezier, (chip_rect[0] + 3, chip_rect[1] + 3)),
        "card": layout.hit(yrange, bezier, (px + pw / 2, py + ph / 2)),
        "outside": layout.hit(yrange, bezier, (x + width + 40, y + height + 40)),
    }
    check("hit testing finds handles, slider, chips, the card and the outside",
          hits == {"out": "out", "in": "in", "slider": "slider", "chip": ("chip", chip_name), "card": "card",
                   "outside": None}, hits)

    # ---- editing real keyframes ----
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mover = make_mover()
    select_keys(mover, {0, 1})
    original = key_state(mover)
    segments = ae_curve.selected_segments(bpy.context)
    check("the editor edits every selected segment (two curves, first segment each)", len(segments) == 2, segments)
    ae_curve._summary_cache.clear()
    status, _icon, ready = ae_curve.status_text(bpy.context)
    check("the status line under Edit Curve counts the segments and their frames (not greyed)",
          status == "2 segments · frames 1–25" and ready, status)
    editor = curve_editor.CurveEditor(segments)
    keys = curve_x(mover).keyframe_points
    expected = ease_math.bezier_from_handles(tuple(keys[0].co), tuple(keys[0].handle_right),
                                             tuple(keys[1].handle_left), tuple(keys[1].co))
    check("the card starts from the curve the keys already have",
          all(abs(a - b) < 1e-6 for a, b in zip(editor.bezier, expected)) and key_state(mover) == original,
          (editor.bezier, expected))

    editor.apply_preset("Strong")
    check("a preset chip rewrites the selected keys at once", matches(PRESETS["Strong"], mover) and editor.changed)
    check("the unselected segment is left alone", key_state(mover)[2] == original[2])

    layout = curve_editor.CardLayout((0, 0, 900, 700), 1.0, fake_measure)
    start = layout.to_pixels(editor.yrange, editor.bezier[0], editor.bezier[1])
    editor.begin_drag("out", start, layout)
    editor.drag_to((start[0] + 0.1 * layout.plot[2], start[1] + 0.2 * layout.plot[3]), layout)
    span = editor.yrange[1] - editor.yrange[0]
    want = (PRESETS["Strong"][0] + 0.1, PRESETS["Strong"][1] + 0.2 * span)
    check("dragging the first handle moves it with the mouse",
          abs(editor.bezier[0] - want[0]) < 1e-6 and abs(editor.bezier[1] - want[1]) < 1e-6, (editor.bezier, want))
    check("... and the keys follow while dragging", matches(editor.bezier, mover))
    dragged = key_state(mover)
    shape = editor.bezier
    ae_curve.write_segments(segments, lambda k0, k1: ease_math.handles_from_bezier(k0, k1, shape))
    check("the fast write while dragging gives exactly what Apply Ease writes", key_state(mover) == dragged,
          [(a, b) for a, b in zip(dragged, key_state(mover)) if a != b][:2])
    editor.drag_to((start[0] + 3 * layout.plot[2], start[1]), layout)
    check("a handle cannot leave the segment in time", editor.bezier[0] == 1.0)
    editor.end_drag()

    start = layout.to_pixels(editor.yrange, editor.bezier[2], editor.bezier[3])
    editor.begin_drag("in", start, layout)
    editor.drag_to((start[0] - 0.123 * layout.plot[2], start[1] + 0.017 * layout.plot[3]), layout, snap=True)
    snapped = [round(v * 20) / 20 for v in editor.bezier[2:]]
    check("Ctrl snaps the handle to 5% steps", all(abs(a - b) < 1e-9 for a, b in zip(editor.bezier[2:], snapped)),
          editor.bezier)
    editor.end_drag()

    editor.apply_preset("Overshoot")
    _oi, out_speed, _ii, in_speed = editor.influence()
    editor.begin_drag("slider", (layout.slider[0], layout.slider_y(0.5)), layout)
    oi, os_, ii, is_ = editor.influence()
    check("the influence slider sets both handles' influence and keeps their speed",
          abs(oi - 50) < 1e-6 and abs(ii - 50) < 1e-6 and abs(os_ - out_speed) < 1e-6 and abs(is_ - in_speed) < 1e-6,
          (oi, os_, ii, is_))
    editor.drag_to((layout.slider[0], layout.slider_y(0.8)), layout)
    check("... and follows the mouse", abs(editor.slider_value() - 0.8) < 1e-6 and matches(editor.bezier, mover))
    editor.end_drag()

    # a handle squeezed against its key reads as a huge speed (216x here); the slider must not
    # turn that into a handle 100 times the value range
    editor.set_bezier((0.0, 0.216, 0.667, 1.0))
    editor.yrange = curve_editor.fit_range(editor.bezier)
    editor.begin_drag("slider", (layout.slider[0], layout.slider_y(0.5)), layout)
    editor.end_drag()
    peak = max(curve_x(mover).evaluate(1 + 24 * step / 96) for step in range(97))
    check("the slider keeps both handles within the heights a handle drag allows",
          max(abs(editor.bezier[1]), abs(editor.bezier[3])) <= 2.0 and peak <= 20.0 and editor.yrange[1] < 3.0,
          (editor.bezier, peak, editor.yrange))
    check("the footer explains the hovered control",
          "influence" in (setattr(editor, "hover", "out") or editor.footer_text()).lower())
    editor.hover = None

    editor.restore()
    check("Esc puts back the exact interpolation, handle types and handles", key_state(mover) == original,
          [(a, b) for a, b in zip(original, key_state(mover)) if a != b][:2])
    check("the keys are still valid after editing", editor.valid())

    # ---- segments that cannot be read as an ease ----
    still = bpy.data.objects.new("Still", None)
    bpy.context.scene.collection.objects.link(still)
    for frame in (1, 11):
        still.keyframe_insert("location", index=2, frame=frame)
    still_curve = action_fcurves(still)[0]
    check("a segment that does not move starts as Easy Ease",
          curve_editor.CurveEditor([(still_curve, 0)]).bezier == PRESETS["Easy Ease"])
    still.location.z = 2.0
    still.keyframe_insert("location", index=2, frame=11)
    still_curve.keyframe_points[0].interpolation = "LINEAR"
    check("a linear segment starts as Linear", curve_editor.CurveEditor([(still_curve, 0)]).bezier == PRESETS["Linear"])
    bpy.data.objects.remove(still, do_unlink=True)

    # ---- execute (scripts and Adjust Last Operation) ----
    result = bpy.ops.kyoushvi.edit_curve(bezier=PRESETS["Strong"])
    check("running the operator directly applies its curve", result == {"FINISHED"} and matches(PRESETS["Strong"], mover))
    select_keys(mover, set())
    try:
        result = bpy.ops.kyoushvi.edit_curve()
    except RuntimeError:
        result = {"CANCELLED"}
    check("with no keyframes selected nothing happens", result == {"CANCELLED"})
    select_keys(mover, {0, 1})
    check("no card is left open", curve_editor.active_editor() is None)

    # ---- keys removed while editing ----
    def state_by_frame(obj):
        return {(curve.array_index, round(key.co[0], 3)): (
                key.interpolation, key.handle_left_type, key.handle_right_type,
                tuple(round(v, 4) for v in key.handle_left), tuple(round(v, 4) for v in key.handle_right))
                for curve in action_fcurves(obj) for key in curve.keyframe_points}

    before = state_by_frame(mover)
    editor = curve_editor.CurveEditor(ae_curve.selected_segments(bpy.context))
    check("the edited curves are found in the file", editor.curves_exist())
    check("a card with no editor under it is not on screen", not editor.on_screen(None))
    editor.apply_preset("Overshoot")
    curve_x(mover).keyframe_points.remove(curve_x(mover).keyframe_points[1])
    check("the editor notices keyframes that were removed", not editor.valid())
    editor.restore(by_frame=True)
    after = state_by_frame(mover)
    first_x = (0, 1.0)
    check("... and puts back the keys that are still there, found by their frame",
          all(after[key] == before[key] for key in after if key[0] == 1)
          and after[first_x][:3] == before[first_x][:3] and (0, 25.0) not in after,
          [(key, before.get(key), after[key]) for key in after if after[key] != before.get(key)][:2])
    action = mover.animation_data.action
    bpy.data.objects.remove(mover, do_unlink=True)
    bpy.data.actions.remove(action)
    check("the editor notices curves that are gone (file load) without touching them", not editor.curves_exist())

    visibility_checks()
    timeline_checks()


def make_rig():
    """An armature in Pose Mode with bones a and b, both keyed (all keys selected); only a is selected."""
    rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    bpy.context.scene.collection.objects.link(rig)
    for obj in bpy.context.scene.objects:
        obj.select_set(obj == rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, y in (("a", 0.0), ("b", 1.0)):
        edit_bone = rig.data.edit_bones.new(name)
        edit_bone.head, edit_bone.tail = (0, y, 0), (0, y, 1)
    bpy.ops.object.mode_set(mode="POSE")
    for name in ("a", "b"):
        for frame, value in ((1, 0.0), (11, 1.0)):
            rig.pose.bones[name].location.x = value
            rig.pose.bones[name].keyframe_insert("location", index=0, frame=frame)
    for curve in action_fcurves(rig):
        for key in curve.keyframe_points:
            key.select_control_point = True
    for bone in rig.pose.bones:
        bone.select = bone.name == "a"
    return rig


def bones_of(segments):
    return sorted({curve.data_path.split('"')[1] for curve, _index in segments})


def visibility_checks():
    """Edit Curve and the presets change only keys the user can see and edit (review: hidden keys)."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = make_rig()
    check("3D View, Pose Mode: only the selected bone's keys are edited",
          bones_of(ae_curve.selected_segments(bpy.context)) == ["a"], bones_of(ae_curve.selected_segments(bpy.context)))
    curve_a = next(curve for curve in action_fcurves(rig) if '"a"' in curve.data_path)
    curve_a.hide = True
    hidden = ae_curve.selected_segments(bpy.context)
    curve_a.hide = False
    curve_a.lock = True
    locked = ae_curve.selected_segments(bpy.context)
    curve_a.lock = False
    check("hidden and locked channels are never edited", not hidden and not locked, (hidden, locked))
    for bone in rig.pose.bones:
        bone.select = False
    check("with no bone selected nothing is edited (the Graph Editor would show nothing)",
          not ae_curve.selected_segments(bpy.context))
    check("a bone name with a quote in it is read correctly",
          ae_curve._bone_prefix('pose.bones["a\\"]b"].location') == 'pose.bones["a\\"]b"]'
          and ae_curve._bone_prefix("location") is None)
    rig.pose.bones["a"].select = True

    window = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if window is None:
        check("a window to test the Graph Editor filters in", False)
        return
    area = max(window.screen.areas, key=lambda candidate: candidate.width * candidate.height)
    kind = area.type
    try:
        for space_type in ("GRAPH_EDITOR", "DOPESHEET_EDITOR"):
            area.type = space_type
            dopesheet = area.spaces.active.dopesheet
            region = next(r for r in area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=region):
                dopesheet.show_only_selected = True
                only = bones_of(ae_curve.selected_segments(bpy.context))
                dopesheet.show_only_selected = False
                every = bones_of(ae_curve.selected_segments(bpy.context))
            check("%s with Only Show Selected edits only what it shows" % space_type,
                  only == ["a"] and every == ["a", "b"], (only, every))
    finally:
        area.type = kind
    bpy.ops.object.mode_set(mode="OBJECT")


def timeline_checks():
    """A card that does not fit (the Timeline) opens in the biggest editor it fits in."""
    window = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if window is None:
        check("a window to test where the card opens", False)
        return
    screen = window.screen
    room = [area for area in screen.areas if area.type in curve_editor.SPACES]
    biggest = max(room, key=lambda candidate: candidate.width * candidate.height)
    found = curve_editor.roomiest_area(screen, 1.0)
    check("the card goes to the biggest 3D View, Graph Editor or Dope Sheet",
          found is not None and found[0] == biggest and found[1].type == "WINDOW",
          [(area.type, area.width, area.height) for area in screen.areas])
    found = curve_editor.roomiest_area(screen, 1.0, skip=biggest)
    check("... never back into the editor that was too small", found is None or found[0] != biggest)


# ======================================================================== windowed checks
OUT = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else work


def window_area(kind):
    """The biggest area of this kind (the Timeline is a small Dope Sheet too)."""
    window = bpy.context.window_manager.windows[0]
    areas = [area for area in window.screen.areas if area.type == kind]
    if not areas:
        return window, None, None
    area = max(areas, key=lambda candidate: candidate.width * candidate.height)
    return window, area, next(r for r in area.regions if r.type == "WINDOW")


def shot(name):
    window = bpy.context.window_manager.windows[0]
    path = OUT / (name + ".png")
    with bpy.context.temp_override(window=window, screen=window.screen, area=window.screen.areas[0]):
        bpy.ops.screen.screenshot(filepath=str(path), check_existing=False)
    LOG.append("screenshot " + str(path))


def simulate(kind, value, point, **modifiers):
    window = bpy.context.window_manager.windows[0]
    window.event_simulate(kind, value, x=int(point[0]), y=int(point[1]), **modifiers)


def to_window(editor, point):
    return editor.region.x + point[0], editor.region.y + point[1]


def click_chip(editor, name):
    """Steps that move to the preset chip `name` on the open card and click it."""
    chip = dict(editor.layout().chips)[name]
    spot = to_window(editor, (chip[0] + chip[2] / 2, chip[1] + chip[3] / 2))
    for kind, value in (("MOUSEMOVE", "NOTHING"), ("LEFTMOUSE", "PRESS"), ("LEFTMOUSE", "RELEASE")):
        simulate(kind, value, spot)
        yield


def invoke_in(kind):
    window, area, region = window_area(kind)
    with bpy.context.temp_override(window=window, screen=window.screen, area=area, region=region):
        return bpy.ops.kyoushvi.edit_curve("INVOKE_DEFAULT")


def finish(code):
    (OUT / "curve_editor_log.txt").write_text("\n".join(LOG), encoding="utf-8")
    print("R2 curve editor window run done: %s" % OUT, flush=True)
    os._exit(code)


STATE = {}


def windowed_steps():
    """Generator of steps; the timer runs one step per tick so Blender can redraw in between."""
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mover = make_mover()
    select_keys(mover, {0, 1})
    bpy.context.scene.frame_current = 9
    window, area, region = window_area("VIEW_3D")
    with bpy.context.temp_override(window=window, screen=window.screen, area=area):
        bpy.ops.ed.undo_push(message="curve editor test setup")
    original = key_state(mover)
    # a fresh config shows the first-run splash over the view; Esc closes it
    simulate("ESC", "PRESS", (40, 40))
    simulate("ESC", "RELEASE", (40, 40))
    yield

    # ---- 3D View: hover, drag the first handle, Esc ----
    result = invoke_in("VIEW_3D")
    editor = curve_editor.active_editor()
    check("W1 the card opens in the 3D View", result == {"RUNNING_MODAL"} and editor is not None, result)
    if editor is None:
        finish(1)
    yield
    layout = editor.layout()
    LOG.append("3D View card %s scale %.2f fits %s" % (tuple(round(v) for v in layout.card), layout.scale, layout.fits))
    spot = to_window(editor, layout.to_pixels(editor.yrange, editor.bezier[0], editor.bezier[1]))
    simulate("MOUSEMOVE", "NOTHING", spot)
    yield
    check("W2 hovering the first handle highlights it", editor.hover == "out", editor.hover)
    shot("1_view3d_hover")
    simulate("LEFTMOUSE", "PRESS", spot)
    yield
    target = (spot[0] + 50 * layout.scale, spot[1] + 45 * layout.scale)
    simulate("MOUSEMOVE", "NOTHING", target)
    yield
    check("W3 dragging changes the keys right away", key_state(mover) != original and matches(editor.bezier, mover),
          editor.bezier)
    shot("2_view3d_drag")
    simulate("LEFTMOUSE", "RELEASE", target)
    yield
    simulate("ESC", "PRESS", target)
    yield
    check("W4 Esc closes the card and restores the exact handles",
          curve_editor.active_editor() is None and key_state(mover) == original)
    shot("3_view3d_after_esc")

    # ---- Ctrl+Space would maximize the editor away (and drop the edit); Ctrl+Z undoes like Esc ----
    invoke_in("VIEW_3D")
    editor = curve_editor.active_editor()
    yield
    for step in click_chip(editor, "Overshoot"):
        yield step
    simulate("SPACE", "PRESS", target, ctrl=True)
    yield
    simulate("SPACE", "RELEASE", target, ctrl=True)
    yield
    check("W4a Ctrl+Space keeps the card open and the edit in place",
          curve_editor.active_editor() is editor and matches(PRESETS["Overshoot"], mover))
    for modifier in ("alt", "shift"):
        simulate("SPACE", "PRESS", target, **{modifier: True})
        yield
        simulate("SPACE", "RELEASE", target, **{modifier: True})
        yield
    check("W4a ... and so do Alt+Space and Shift+Space (only plain Space plays)",
          curve_editor.active_editor() is editor and matches(PRESETS["Overshoot"], mover)
          and not bpy.context.window_manager.windows[0].screen.is_animation_playing)
    simulate("Z", "PRESS", target, ctrl=True)
    yield
    simulate("Z", "RELEASE", target, ctrl=True)
    yield
    check("W4b Ctrl+Z closes the card and restores the exact handles",
          curve_editor.active_editor() is None and key_state(mover) == original)

    # ---- Graph Editor: chip, slider, Enter, one undo step ----
    area.type = "GRAPH_EDITOR"
    yield
    result = invoke_in("GRAPH_EDITOR")
    editor = curve_editor.active_editor()
    check("W5 the card opens in the Graph Editor", result == {"RUNNING_MODAL"} and editor is not None, result)
    if editor is None:
        finish(1)
    yield
    layout = editor.layout()
    _w, graph_area, graph_region = window_area("GRAPH_EDITOR")
    LOG.append("Graph region x %d y %d, card %s" % (graph_region.x, graph_region.y,
                                                    tuple(round(v) for v in layout.card)))
    chip = dict(layout.chips)["Strong"]
    chip_spot = to_window(editor, (chip[0] + chip[2] / 2, chip[1] + chip[3] / 2))
    simulate("MOUSEMOVE", "NOTHING", chip_spot)
    yield
    check("W6 hovering a chip in the Graph Editor finds it (region offset handled)",
          editor.hover == ("chip", "Strong"), editor.hover)
    simulate("LEFTMOUSE", "PRESS", chip_spot)
    yield
    simulate("LEFTMOUSE", "RELEASE", chip_spot)
    yield
    check("W7 clicking a chip applies it", matches(PRESETS["Strong"], mover))
    knob = to_window(editor, (layout.slider[0], layout.slider_y(editor.slider_value())))
    simulate("MOUSEMOVE", "NOTHING", knob)
    yield
    check("W8 hovering the slider", editor.hover == "slider", editor.hover)
    simulate("LEFTMOUSE", "PRESS", knob)
    yield
    goal = to_window(editor, (layout.slider[0], layout.slider_y(0.62)))
    simulate("MOUSEMOVE", "NOTHING", goal)
    yield
    check("W9 dragging the slider sets the influence", abs(editor.slider_value() - 0.62) < 0.02, editor.slider_value())
    shot("4_graph_slider")
    simulate("LEFTMOUSE", "RELEASE", goal)
    yield
    kept = editor.bezier
    simulate("RET", "PRESS", goal)
    yield
    check("W10 Enter keeps the new curve", curve_editor.active_editor() is None and matches(kept, mover), kept)
    shot("5_graph_after_enter")
    window, graph_area, graph_region = window_area("GRAPH_EDITOR")
    with bpy.context.temp_override(window=window, screen=window.screen, area=graph_area, region=graph_region):
        bpy.ops.ed.undo()
    yield
    mover = bpy.data.objects["Mover"]
    check("W11 one Ctrl+Z undoes the whole edit", key_state(mover) == original)

    # ---- UI scale ----
    prefs.view.ui_scale = 1.5
    yield
    select_keys(mover, {1, 2})
    result = invoke_in("GRAPH_EDITOR")
    editor = curve_editor.active_editor()
    yield
    if editor is not None:
        layout = editor.layout()
        check("W12 the card grows with the UI scale",
              layout.scale > 1.2 or not layout.fits, (layout.scale, prefs.system.ui_scale))
        shot("6_graph_scale_150")
        point = to_window(editor, (layout.card[0] + 5, layout.card[1] + 5))
        simulate("RIGHTMOUSE", "PRESS", point)
        yield
    check("W13 right click closes the card", curve_editor.active_editor() is None)
    prefs.view.ui_scale = 1.0
    yield

    # ---- clicking outside keeps the change ----
    area_type = "GRAPH_EDITOR"
    invoke_in(area_type)
    editor = curve_editor.active_editor()
    yield
    layout = editor.layout()
    simulate("MOUSEMOVE", "NOTHING", to_window(editor, (layout.chips[1][1][0] + 4, layout.chips[1][1][1] + 4)))
    yield
    simulate("LEFTMOUSE", "PRESS", to_window(editor, (layout.chips[1][1][0] + 4, layout.chips[1][1][1] + 4)))
    yield
    simulate("LEFTMOUSE", "RELEASE", to_window(editor, (layout.chips[1][1][0] + 4, layout.chips[1][1][1] + 4)))
    yield
    outside = to_window(editor, (layout.card[0] + layout.card[2] + 120, layout.card[1] + layout.card[3] + 60))
    simulate("MOUSEMOVE", "NOTHING", outside)
    yield
    simulate("LEFTMOUSE", "PRESS", outside)
    yield
    simulate("LEFTMOUSE", "RELEASE", outside)
    yield
    check("W14 a click outside the card keeps the change and closes it",
          curve_editor.active_editor() is None and matches(PRESETS[layout.chips[1][0]], mover, segment=1))

    # ---- Dope Sheet, then the editor under the card turns into another editor ----
    _w, graph_area, _region = window_area("GRAPH_EDITOR")
    graph_area.type = "DOPESHEET_EDITOR"
    yield
    select_keys(mover, {0, 1})
    before = key_state(mover)
    result = invoke_in("DOPESHEET_EDITOR")
    editor = curve_editor.active_editor()
    check("W15 the card opens in the Dope Sheet", result == {"RUNNING_MODAL"} and editor is not None, result)
    if editor is None:
        finish(1)
    yield
    layout = editor.layout()
    chip = dict(layout.chips)["Ease Out"]
    chip_spot = to_window(editor, (chip[0] + chip[2] / 2, chip[1] + chip[3] / 2))
    simulate("MOUSEMOVE", "NOTHING", chip_spot)
    yield
    simulate("LEFTMOUSE", "PRESS", chip_spot)
    yield
    simulate("LEFTMOUSE", "RELEASE", chip_spot)
    yield
    keys = curve_x(mover).keyframe_points
    check("W16 a chip in the Dope Sheet rewrites the keys", matches(PRESETS["Ease Out"], mover),
          (editor.bezier, len(editor.segments), [(tuple(k.co), tuple(k.handle_left), tuple(k.handle_right),
                                                  k.select_control_point) for k in keys[:2]]))
    shot("7_dopesheet")
    _w, sheet_area, _region = window_area("DOPESHEET_EDITOR")
    sheet_area.type = "GRAPH_EDITOR"
    yield
    simulate("MOUSEMOVE", "NOTHING", (chip_spot[0] + 5, chip_spot[1] + 5))
    yield
    check("W17 when the editor under the card changes, the card closes and puts the keys back",
          curve_editor.active_editor() is None and key_state(mover) == before)

    failed = [name for name, ok in RESULTS if not ok]
    LOG.append("R2 curve editor window %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS),
                                                                    len(failed)))
    print(LOG[-1], flush=True)
    finish(1 if failed else 0)


if bpy.app.background:
    headless_checks()
    failed = [name for name, ok in RESULTS if not ok]
    print("R2 curve editor %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
          flush=True)
    sys.exit(1 if failed else 0)
else:
    OUT.mkdir(parents=True, exist_ok=True)
    steps = windowed_steps()

    def tick():
        try:
            next(steps)
        except StopIteration:
            return None
        except Exception as error:  # report and leave: a stuck test window helps nobody
            import traceback
            LOG.append("ERROR " + "".join(traceback.format_exception(error)))
            print(LOG[-1], flush=True)
            finish(1)
        return 0.35

    bpy.app.timers.register(tick, first_interval=1.5)
