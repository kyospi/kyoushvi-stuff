# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Curve editor overlay for the Easing section (R2 step 4).

A small dark card drawn in a corner of the 3D View, Graph Editor or Dope Sheet shows the ease
between the selected keyframes as a speed/value curve, the way After Effects' graph and
KyoushviCurve do: two round handles shape the curve, a vertical slider sets the influence of
both handles, and preset chips set a known ease. Every drag rewrites the selected keyframes at
once, so the preview is the result. Enter or a click outside the card keeps the change as one
undo step; Esc or right click puts the original handles back exactly.

The math is F2.1's (ease_math.py) and the keyframes are written by ae_curve.write_segments.
Spec: docs/kyoushvi/specs/F2.1.md (curve editor section).
"""
import math

import blf
import bpy
import gpu
from setup_wizard.kyoushvi.activity import Operator
from gpu_extras.batch import batch_for_shader

from setup_wizard.kyoushvi import ae_curve, ease_math

CHIPS = ("Linear", "Easy Ease", "Ease In", "Ease Out", "Strong", "Overshoot", "Anticipate")
SPACES = {"VIEW_3D": "SpaceView3D", "GRAPH_EDITOR": "SpaceGraphEditor", "DOPESHEET_EDITOR": "SpaceDopeSheetEditor"}

# Card metrics in pixels at UI scale 1.
WIDTH = 300
PAD = 12
HEADER = 16
GAP = 8
PLOT_HEIGHT = 158
SLIDER_WIDTH = 34
CHIP_HEIGHT = 19
CHIP_GAP = 5
CHIP_PAD = 8
FOOTER = 12
MARGIN = 14
RADIUS = 10
TEXT_TITLE = 12
TEXT_SMALL = 10
HANDLE_RADIUS = 6.0
HIT_RADIUS = 11
MIN_SCALE = 0.5

# Colors (display RGBA).
CARD = (0.045, 0.045, 0.05, 1.0)
BORDER = (1.0, 1.0, 1.0, 0.07)
GRID = (1.0, 1.0, 1.0, 0.07)
FILL_TOP, FILL_BOTTOM = 0.10, 0.015  # opacity of the soft fill under the curve
DIAGONAL = (1.0, 1.0, 1.0, 0.25)
ACCENT = (0.957, 0.635, 0.635, 1.0)
HANDLE_LINE = (0.86, 0.78, 0.78, 0.65)
ENDPOINT = (0.52, 0.52, 0.55, 1.0)
TEXT = (0.93, 0.93, 0.94, 1.0)
TEXT_DIM = (0.60, 0.60, 0.63, 1.0)
TEXT_FAINT = (0.42, 0.42, 0.45, 1.0)
CHIP = (1.0, 1.0, 1.0, 0.06)
CHIP_HOVER = (1.0, 1.0, 1.0, 0.13)

# Events that still reach the editor under the card, so the view can be moved and played.
_PASS_THROUGH = {
    "MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE", "TRACKPADPAN",
    "TRACKPADZOOM", "MOUSEROTATE", "MOUSESMARTZOOM", "NDOF_MOTION", "SPACE", "LEFT_ARROW", "RIGHT_ARROW",
    "UP_ARROW", "DOWN_ARROW", "HOME", "NUMPAD_0", "NUMPAD_1", "NUMPAD_2", "NUMPAD_3", "NUMPAD_4", "NUMPAD_5",
    "NUMPAD_6", "NUMPAD_7", "NUMPAD_8", "NUMPAD_9", "NUMPAD_PERIOD", "NUMPAD_PLUS", "NUMPAD_MINUS",
    "TIMER", "TIMER_REPORT", "TIMERREGION", "WINDOW_DEACTIVATE", "NONE",
}
_MOVES = {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"}

_active = None  # the open CurveEditor, if any (one at a time)


def active_editor():
    """The curve editor that is open right now, or None (used by the tests)."""
    return _active


# ---------------------------------------------------------------- layout (no drawing)

def _inside(rect, point, grow=0.0):
    x, y, w, h = rect
    return x - grow <= point[0] <= x + w + grow and y - grow <= point[1] <= y + h + grow


def _chip_rows(scale, measure):
    room = (WIDTH - 2 * PAD) * scale
    rows, row, used = [], [], 0.0
    for name in CHIPS:
        width = measure(name, TEXT_SMALL * scale) + 2 * CHIP_PAD * scale
        if row and used + CHIP_GAP * scale + width > room:
            rows.append(row)
            row, used = [], 0.0
        used += (CHIP_GAP * scale if row else 0.0) + width
        row.append((name, width))
    rows.append(row)
    return rows


def _card_height(rows):
    chips = rows * CHIP_HEIGHT + (rows - 1) * CHIP_GAP
    return PAD + HEADER + GAP + PLOT_HEIGHT + GAP + 6 + chips + GAP + FOOTER + PAD


class CardLayout:
    """Where every part of the card goes, in region pixels (origin at the region's bottom left).

    free: (x0, y0, x1, y1), the part of the region not covered by toolbars or sidebars.
    measure(text, size): width of `text` in pixels at font size `size`.
    The card sits in the bottom-right corner: clear of the Graph Editor's value labels and of
    the redo panel at the bottom left, and next to the sidebar that holds the Edit Curve button.
    """

    def __init__(self, free, ui_scale, measure):
        x0, y0, x1, y1 = free
        base_height = _card_height(len(_chip_rows(1.0, measure)))
        fit = min((x1 - x0) / (WIDTH + 2 * MARGIN), (y1 - y0) / (base_height + 2 * MARGIN))
        scale = max(MIN_SCALE, min(ui_scale, fit))
        self.scale = scale
        self.fits = scale <= fit + 1e-6
        rows = _chip_rows(scale, measure)
        width, height = WIDTH * scale, _card_height(len(rows)) * scale
        x, y = x1 - MARGIN * scale - width, y0 + MARGIN * scale
        self.card = (x, y, width, height)
        self.radius = RADIUS * scale
        top = y + height - PAD * scale
        self.title = (x + PAD * scale, top - HEADER * scale + 4 * scale)
        plot_width = width - (2 * PAD + SLIDER_WIDTH) * scale
        plot_top = top - (HEADER + GAP) * scale
        self.plot = (x + PAD * scale, plot_top - PLOT_HEIGHT * scale, plot_width, PLOT_HEIGHT * scale)
        self.readout_right = x + PAD * scale + plot_width
        slider_x = x + PAD * scale + plot_width + SLIDER_WIDTH * scale / 2
        self.slider = (slider_x, self.plot[1], plot_top)
        self.chips = []
        row_top = self.plot[1] - (GAP + 6) * scale
        for row in rows:
            chip_x = x + PAD * scale
            for name, chip_width in row:
                self.chips.append((name, (chip_x, row_top - CHIP_HEIGHT * scale, chip_width, CHIP_HEIGHT * scale)))
                chip_x += chip_width + CHIP_GAP * scale
            row_top -= (CHIP_HEIGHT + CHIP_GAP) * scale
        self.footer = (x + PAD * scale, y + PAD * scale)

    def to_pixels(self, yrange, x, y):
        px, py, width, height = self.plot
        low, high = yrange
        return px + x * width, py + (y - low) / (high - low) * height

    def from_pixels(self, yrange, point):
        px, py, width, height = self.plot
        low, high = yrange
        return (point[0] - px) / width, low + (point[1] - py) / height * (high - low)

    def slider_rect(self):
        x, low, high = self.slider
        half = 10 * self.scale
        return x - half, low - 6 * self.scale, 2 * half, high - low + 12 * self.scale

    def slider_y(self, influence):
        _x, low, high = self.slider
        return low + influence * (high - low)

    def hit(self, yrange, bezier, point):
        """What is under `point`: 'out', 'in', 'slider', ('chip', name), 'card' or None."""
        grab = HIT_RADIUS * self.scale
        handles = (("out", self.to_pixels(yrange, bezier[0], bezier[1])),
                   ("in", self.to_pixels(yrange, bezier[2], bezier[3])))
        near = [(math.dist(spot, point), name) for name, spot in handles if math.dist(spot, point) <= grab]
        if near:
            return min(near)[1]
        if _inside(self.slider_rect(), point):
            return "slider"
        for name, rect in self.chips:
            if _inside(rect, point):
                return ("chip", name)
        if _inside(self.card, point):
            return "card"
        return None


HEIGHT_LIMITS = (-1.0, 2.0)  # how far a handle may go below the start or above the end value


def _clamp_height(value):
    return min(max(value, HEIGHT_LIMITS[0]), HEIGHT_LIMITS[1])


def fit_range(bezier):
    """Value range the plot shows: 0..1 with a margin, wider when the curve or a handle leaves it."""
    values = [y for _x, y in ease_math.sample_bezier(bezier, 32)] + [bezier[1], bezier[3]]
    low, high = min(0.0, min(values)), max(1.0, max(values))
    margin = 0.07 * (high - low)
    return low - margin, high + margin


# ---------------------------------------------------------------- the editing session

def _snapshot(segments):
    keys = {}
    for curve, index in segments:
        for i in (index, index + 1):
            key = curve.keyframe_points[i]
            keys[(curve.as_pointer(), i)] = (
                curve, i, key.co[0], key.interpolation, key.handle_left_type, key.handle_right_type,
                tuple(key.handle_left), tuple(key.handle_right))
    return list(keys.values())


def _initial_bezier(segments):
    """The ease the first changing segment has now, so the card starts from what the user sees."""
    for curve, index in segments:
        first, second = curve.keyframe_points[index], curve.keyframe_points[index + 1]
        if abs(second.co[1] - first.co[1]) < 1e-9:
            continue
        if first.interpolation == "BEZIER":
            bezier = ease_math.bezier_from_handles(tuple(first.co), tuple(first.handle_right),
                                                   tuple(second.handle_left), tuple(second.co))
            if bezier is not None:
                return bezier, (curve, index)
        return ease_math.PRESETS["Linear"], (curve, index)
    return ease_math.PRESETS["Easy Ease"], None


def _measure(text, size):
    blf.size(0, size)
    return blf.dimensions(0, text)[0]


def _free_rect(area, region):
    """The part of `region` (WINDOW) not hidden behind toolbars and sidebars that overlap it."""
    x0, y0 = region.x, region.y
    x1, y1 = x0 + region.width, y0 + region.height
    left, bottom, right, top = x0, y0, x1, y1
    for other in area.regions:
        if other.type == "WINDOW" or other.width <= 1 or other.height <= 1:
            continue
        if other.x >= x1 or other.x + other.width <= x0 or other.y >= y1 or other.y + other.height <= y0:
            continue
        if other.alignment == "LEFT":
            left = max(left, other.x + other.width)
        elif other.alignment == "RIGHT":
            right = min(right, other.x)
        elif other.alignment == "BOTTOM":
            bottom = max(bottom, other.y + other.height)
        elif other.alignment == "TOP":
            top = min(top, other.y)
    return left - x0, bottom - y0, right - x0, top - y0


def _floats(keys, name, count):
    values = [0.0] * count
    keys.foreach_get(name, values)
    return values


def _key_frames(curve):
    keys = curve.keyframe_points
    return _floats(keys, "co", 2 * len(keys))[0::2]


class CurveEditor:
    """One editing session: the selected segments, their original handles and the card state."""

    def __init__(self, segments):
        self.segments = segments
        self.original = _snapshot(segments)
        self.curves = {}  # curve address: (curve, first key of every edited segment on it)
        for curve, index in segments:
            self.curves.setdefault(curve.as_pointer(), (curve, []))[1].append(index)
        self.frames = {pointer: _key_frames(curve) for pointer, (curve, _starts) in self.curves.items()}
        self.prepared = False  # interpolation and handle types already set for the ease
        self.bezier, self.reference = _initial_bezier(segments)
        self.yrange = fit_range(self.bezier)
        self.hover = None
        self.drag = None
        self.changed = False
        self.area = self.region = self.region_pointer = self.area_pointer = self.space = self.handler = None
        self._layout_key = self._layout = None
        self.static = self.dynamic = None  # GPU batches kept between redraws (see draw_card)

    # -- keyframes
    def valid(self):
        """False when keyframes were added, removed or moved on an edited curve since the editor opened."""
        for pointer, (curve, _starts) in self.curves.items():
            frames = self.frames[pointer]
            if len(curve.keyframe_points) != len(frames):
                return False
            if any(abs(now - then) > 1e-6 for now, then in zip(_key_frames(curve), frames)):
                return False
        return True

    def set_bezier(self, bezier):
        """Show `bezier` and write it to every selected segment at once.

        The first write goes through ae_curve.write_segments (Bezier interpolation, free handles).
        While dragging only the handle positions change, so later writes set them a whole curve
        at a time (thousands of selected keys stay smooth to drag) with the same F2.1 math.
        """
        self.bezier = tuple(float(value) for value in bezier)
        shape = self.bezier
        if self.prepared:
            self._write_handles(shape)
        else:
            ae_curve.write_segments(self.segments, lambda k0, k1: ease_math.handles_from_bezier(k0, k1, shape))
            self.prepared = True
        self.changed = True

    def _write_handles(self, shape):
        for curve, starts in self.curves.values():
            keys = curve.keyframe_points
            count = 2 * len(keys)
            co, left, right = (_floats(keys, name, count) for name in ("co", "handle_left", "handle_right"))
            for index in starts:
                at = 2 * index
                (right[at], right[at + 1]), (left[at + 2], left[at + 3]) = ease_math.handles_from_bezier(
                    (co[at], co[at + 1]), (co[at + 2], co[at + 3]), shape)
            keys.foreach_set("handle_left", left)
            keys.foreach_set("handle_right", right)
            curve.update()

    def apply_preset(self, name):
        self.set_bezier(ease_math.PRESETS[name])
        self.yrange = fit_range(self.bezier)

    def curves_exist(self):
        """True when every edited F-curve is still in bpy.data (address check, safe after a file load)."""
        wanted = set(self.curves)
        found = set()
        for action in bpy.data.actions:
            if hasattr(action, "layers"):
                curves = (curve for layer in action.layers for strip in layer.strips
                          for bag in strip.channelbags for curve in bag.fcurves)
            else:
                curves = action.fcurves
            found.update(curve.as_pointer() for curve in curves)
        return wanted <= found

    def restore(self, by_frame=False):
        """Put back the exact interpolation, handle types and handles every key had.

        by_frame: keys were added or removed since the card opened, so find each key by its
        frame instead of its index; a key that is gone or moved is left as it is.
        """
        curves = {}
        frames = {}  # curve address: {frame: index} now
        for curve, index, frame, interpolation, left_type, right_type, left, right in self.original:
            if by_frame:
                pointer = curve.as_pointer()
                if pointer not in frames:
                    frames[pointer] = {round(now, 4): i for i, now in enumerate(_key_frames(curve))}
                index = frames[pointer].get(round(frame, 4))
                if index is None:
                    continue
            key = curve.keyframe_points[index]
            key.handle_left_type = left_type
            key.handle_right_type = right_type
            key.interpolation = interpolation
            key.handle_left = left
            key.handle_right = right
            curves[curve.as_pointer()] = curve
        for curve in curves.values():
            curve.update()
        self.changed = False
        self.prepared = False

    def influence(self):
        """(out influence %, out speed, in influence %, in speed), speeds relative to the average."""
        return ease_math.influence_from_bezier(self.bezier)

    def slider_value(self):
        out_influence, _out_speed, in_influence, _in_speed = self.influence()
        return (out_influence + in_influence) / 200.0

    # -- dragging
    def begin_drag(self, target, point, layout):
        self.drag = {"target": target, "start": point, "bezier": self.bezier}
        if target == "slider":
            self.drag_to(point, layout)

    def drag_to(self, point, layout, snap=False, fine=False):
        target, start, bezier = self.drag["target"], self.drag["start"], self.drag["bezier"]
        if target == "slider":
            _x, low, high = layout.slider
            value = (point[1] - low) / (high - low)
            if snap:
                value = round(value * 20) / 20
            value = min(max(value, 0.001), 1.0)
            _oi, out_speed, _ii, in_speed = ease_math.influence_from_bezier(bezier)
            shape = list(ease_math.bezier_from_influence(value * 100, out_speed, value * 100, in_speed))
            # a handle squeezed against its key reads as a huge speed; keep the heights a handle
            # drag allows, or a longer handle would throw the keys far past their values
            shape[1], shape[3] = _clamp_height(shape[1]), _clamp_height(shape[3])
            self.set_bezier(shape)
            return
        start_x, start_y = layout.from_pixels(self.yrange, start)
        now_x, now_y = layout.from_pixels(self.yrange, point)
        factor = 0.2 if fine else 1.0
        offset = 0 if target == "out" else 2
        x = bezier[offset] + (now_x - start_x) * factor
        y = bezier[offset + 1] + (now_y - start_y) * factor
        if snap:
            x, y = round(x * 20) / 20, round(y * 20) / 20
        shape = list(bezier)
        shape[offset], shape[offset + 1] = min(max(x, 0.0), 1.0), _clamp_height(y)
        self.set_bezier(shape)

    def end_drag(self):
        self.drag = None
        self.yrange = fit_range(self.bezier)

    # -- card on screen
    def attach(self, area, region):
        self.area, self.region, self.region_pointer = area, region, region.as_pointer()
        self.area_pointer, self.space = area.as_pointer(), SPACES[area.type]
        self.handler = getattr(bpy.types, self.space).draw_handler_add(_draw_callback, (self,), "WINDOW", "POST_PIXEL")

    def on_screen(self, window_manager):
        """True while the editor the card is drawn in still exists with the same view.

        Compares addresses only, so it is safe after the area was closed, maximized or changed
        to another editor type (the stored area must not be touched then).
        """
        if window_manager is None:
            return False
        for window in window_manager.windows:
            for area in window.screen.areas:
                if area.as_pointer() == self.area_pointer:
                    return (SPACES.get(area.type) == self.space
                            and any(region.as_pointer() == self.region_pointer for region in area.regions))
        return False

    def detach(self, redraw=True):
        if self.handler is not None:
            getattr(bpy.types, self.space).draw_handler_remove(self.handler, "WINDOW")
            self.handler = None
        if redraw and self.area is not None:
            self.area.tag_redraw()

    def layout(self, area=None, region=None):
        """The card layout for the editor now; measured again only when its size or the UI scale changed."""
        key = (_free_rect(area or self.area, region or self.region), bpy.context.preferences.system.ui_scale)
        if key != self._layout_key:
            self._layout_key, self._layout = key, CardLayout(key[0], key[1], _measure)
        return self._layout

    def local(self, event):
        return event.mouse_x - self.region.x, event.mouse_y - self.region.y

    def matches_preset(self, name):
        return all(abs(a - b) < 1e-3 for a, b in zip(self.bezier, ease_math.PRESETS[name]))

    def playhead(self):
        """Normalized (x, y) of the current frame on the curve, when it lies inside the first segment."""
        if self.reference is None:
            return None
        curve, index = self.reference
        keys = curve.keyframe_points
        if index + 1 >= len(keys):  # keys removed; the modal closes the card on the next event
            return None
        start, end = keys[index].co[0], keys[index + 1].co[0]
        frame = bpy.context.scene.frame_current
        if not start < frame < end:
            return None
        x = (frame - start) / (end - start)
        x1, y1, x2, y2 = self.bezier
        return x, ease_math.bezier_value((0.0, 0.0), (x1, y1), (x2, y2), (1.0, 1.0), x)

    def footer_text(self):
        out_influence, out_speed, in_influence, in_speed = self.influence()
        target = self.drag["target"] if self.drag else self.hover
        if target == "out":
            return "First key: influence %.0f%%  ·  speed %.0f%%" % (out_influence, out_speed * 100)
        if target == "in":
            return "Second key: influence %.0f%%  ·  speed %.0f%%" % (in_influence, in_speed * 100)
        if target == "slider":
            return "Influence of both handles: %.0f%%" % (self.slider_value() * 100)
        if isinstance(target, tuple):
            return "Click to use %s" % target[1]
        count = len(self.segments)
        return "%d segment%s  ·  Enter keep  ·  Esc / Ctrl+Z undo" % (count, "" if count == 1 else "s")


# ---------------------------------------------------------------- drawing
#
# Blender draws the card again on every redraw of the editor, so on every frame during playback.
# Everything that only changes with the card's place, size or value range is built once
# (CurveEditor.static); the curve, handles and slider level only when the curve changes
# (CurveEditor.dynamic); dots reuse one unit circle moved into place.

_shaders = {}
_blend = {"linear": False}  # set per draw: the 3D View blends overlays in linear light
_unit_circle = {}  # batches of a circle of radius 1 around (0, 0)
_tones = {}  # color: the same color for linear blending (see linear_alpha)


def _shader(name):
    if name not in _shaders:
        _shaders[name] = gpu.shader.from_builtin(name)
    return _shaders[name]


def _to_linear(value):
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def linear_alpha(color, base=CARD):
    """`color` with the opacity that looks, blended in linear light, like `color` blended in display space.

    The 3D View mixes overlays in linear light, the Graph Editor and Dope Sheet in display
    space, so a faint white line that is barely there in one is bright in the other. Over the
    dark card the difference is large; this keeps the card looking the same in all three.
    """
    red, green, blue, alpha = color
    if alpha <= 0.0 or alpha >= 1.0:
        return color
    total = weight_sum = 0.0
    for source, below, weight in zip((red, green, blue), base[:3], (0.2126, 0.7152, 0.0722)):
        span = _to_linear(source) - _to_linear(below)
        if abs(span) < 1e-6:
            continue
        wanted = _to_linear(below + alpha * (source - below)) - _to_linear(below)
        total += weight * wanted / span
        weight_sum += weight
    if weight_sum == 0.0:
        return color
    return red, green, blue, min(max(total / weight_sum, 0.0), 1.0)


def _tone(color):
    if not _blend["linear"]:
        return color
    toned = _tones.get(color)
    if toned is None:
        toned = _tones[color] = linear_alpha(color)
    return toned


def _round_points(x, y, width, height, radius, steps=6):
    radius = min(radius, width / 2, height / 2)
    corners = ((x + width - radius, y + height - radius, 0), (x + radius, y + height - radius, 90),
               (x + radius, y + radius, 180), (x + width - radius, y + radius, 270))
    points = []
    for center_x, center_y, start in corners:
        for step in range(steps + 1):
            angle = math.radians(start + 90 * step / steps)
            points.append((center_x + radius * math.cos(angle), center_y + radius * math.sin(angle)))
    return points


def _circle_points(x, y, radius, steps=24):
    return [(x + radius * math.cos(2 * math.pi * i / steps), y + radius * math.sin(2 * math.pi * i / steps))
            for i in range(steps)]


def fill_batch(*outlines):
    """One batch filling every convex outline; where they overlap the color adds up, as separate fills would."""
    positions, indices = [], []
    for points in outlines:
        first, count = len(positions), len(points)
        positions.append((sum(p[0] for p in points) / count, sum(p[1] for p in points) / count))
        positions.extend(points)
        indices.extend((first, first + 1 + i, first + 1 + (i + 1) % count) for i in range(count))
    return batch_for_shader(_shader("UNIFORM_COLOR"), "TRIS", {"pos": positions}, indices=indices)


def lines_batch(pairs):
    """Line segments; pairs is a flat list of points, two per segment. None when there is nothing to draw."""
    if not pairs:
        return None
    return batch_for_shader(_shader("POLYLINE_UNIFORM_COLOR"), "LINES", {"pos": [(x, y, 0.0) for x, y in pairs]})


def _draw_fill(batch, color, on_card=True):
    if batch is None:
        return
    shader = _shader("UNIFORM_COLOR")
    shader.uniform_float("color", _tone(color) if on_card else color)
    gpu.state.blend_set("ALPHA")
    batch.draw(shader)


def _draw_lines(batch, color, width):
    """Anti-aliased lines `width` pixels wide."""
    if batch is None:
        return
    shader = _shader("POLYLINE_UNIFORM_COLOR")
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    shader.uniform_float("lineWidth", width)
    shader.uniform_float("color", _tone(color))
    gpu.state.blend_set("ALPHA")
    batch.draw(shader)


def _strip(points, closed=False):
    pairs = []
    for a, b in zip(points, points[1:]):
        pairs += [a, b]
    if closed and len(points) > 2:
        pairs += [points[-1], points[0]]
    return pairs


def _dashes(a, b, dash, gap):
    length = math.dist(a, b)
    if length <= 0:
        return []
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    pairs, along = [], 0.0
    while along < length:
        end = min(along + dash, length)
        pairs += [(a[0] + ux * along, a[1] + uy * along), (a[0] + ux * end, a[1] + uy * end)]
        along = end + gap
    return pairs


def _dot(x, y, radius, color, outline=None):
    if not _unit_circle:
        points = _circle_points(0.0, 0.0, 1.0)
        _unit_circle["fill"] = fill_batch(points)
        _unit_circle["ring"] = lines_batch(_strip(points, closed=True))
    with gpu.matrix.push_pop():
        gpu.matrix.translate((x, y))
        gpu.matrix.scale((radius, radius))
        _draw_fill(_unit_circle["fill"], color)
        _draw_lines(_unit_circle["ring"], outline or color, 1.0)


def _text(text, x, y, size, color, align="LEFT"):
    blf.size(0, size)
    if align == "RIGHT":
        x -= blf.dimensions(0, text)[0]
    elif align == "CENTER":
        x -= blf.dimensions(0, text)[0] / 2
    blf.position(0, x, y, 0)
    blf.color(0, *color)
    blf.draw(0, text)


def _fill_under_batch(points, base_y, color):
    """Soft fill between the curve and the bottom of the plot, fading downwards."""
    top_color = _tone((color[0], color[1], color[2], FILL_TOP))
    bottom_color = _tone((color[0], color[1], color[2], FILL_BOTTOM))
    positions, colors, indices = [], [], []
    for i, (x, y) in enumerate(points):
        positions += [(x, y), (x, base_y)]
        colors += [top_color, bottom_color]
        if i:
            a, b, c, d = 2 * i - 2, 2 * i - 1, 2 * i, 2 * i + 1
            indices += [(a, b, c), (b, d, c)]
    return batch_for_shader(_shader("SMOOTH_COLOR"), "TRIS", {"pos": positions, "color": colors}, indices=indices)


def _draw_callback(editor):
    region, area = bpy.context.region, bpy.context.area
    if region is None or area is None or region.as_pointer() != editor.region_pointer:
        return
    draw_card(editor, editor.layout(area, region))


def _static_parts(editor, layout):
    """Batches that change only with the card's place, size and value range."""
    key = (layout.card, layout.scale, editor.yrange)
    if editor.static is not None and editor.static[0] == key:
        return editor.static[1]
    s = layout.scale
    x, y, width, height = layout.card
    yrange = editor.yrange
    shadow = [_round_points(x - grow, y - grow - 2 * s, width + 2 * grow, height + 2 * grow, layout.radius + grow)
              for grow in (step * 2.0 * s for step in range(4, 0, -1))]
    outline = _round_points(x, y, width, height, layout.radius)

    # grid, value 0 and 1 when the curve overshoots, and the linear diagonal
    px, py, pw, ph = layout.plot
    grid = []
    for quarter in (0.25, 0.5, 0.75):
        grid += [(px + quarter * pw, py), (px + quarter * pw, py + ph)]
        level = layout.to_pixels(yrange, 0.0, quarter)[1]
        grid += [(px, level), (px + pw, level)]
    for level in (0.0, 1.0):
        level_y = layout.to_pixels(yrange, 0.0, level)[1]
        grid += [(px, level_y), (px + pw, level_y)]
    start, end = layout.to_pixels(yrange, 0.0, 0.0), layout.to_pixels(yrange, 1.0, 1.0)

    slider_x, low, high = layout.slider
    track = 1.6 * s
    blf.size(0, TEXT_SMALL * s)
    cap = blf.dimensions(0, "E")[1]
    chips = [(name, fill_batch(_round_points(cx, cy, cw, ch, ch / 2)),
              cx + (cw - blf.dimensions(0, name)[0]) / 2, cy + (ch - cap) / 2)
             for name, (cx, cy, cw, ch) in layout.chips]
    parts = {
        "shadow": fill_batch(*shadow),
        "card": fill_batch(outline),
        "border": lines_batch(_strip(outline, closed=True)),
        "grid": lines_batch(grid),
        "diagonal": lines_batch(_dashes(start, end, 4 * s, 4 * s)),
        "track": fill_batch(_round_points(slider_x - track, low, 2 * track, high - low, track)),
        "start": start, "end": end, "chips": chips, "cap": cap,
    }
    editor.static = (key, parts)
    return parts


def _curve_parts(editor, layout, static):
    """Batches that change with the curve: the curve and its fill, the handles, the slider level."""
    key = (editor.static[0], editor.bezier, _blend["linear"])
    if editor.dynamic is not None and editor.dynamic[0] == key:
        return editor.dynamic[1]
    yrange, bezier = editor.yrange, editor.bezier
    points = [layout.to_pixels(yrange, cx, cy) for cx, cy in ease_math.sample_bezier(bezier, 64)]
    out_spot = layout.to_pixels(yrange, bezier[0], bezier[1])
    in_spot = layout.to_pixels(yrange, bezier[2], bezier[3])
    slider_x, low, _high = layout.slider
    knob_y = layout.slider_y(editor.slider_value())
    track = 1.6 * layout.scale
    level = None
    if knob_y - low > 2 * track:
        level = fill_batch(_round_points(slider_x - track, low, 2 * track, knob_y - low, track))
    parts = {
        "under": _fill_under_batch(points, layout.plot[1], ACCENT),
        "curve": lines_batch(_strip(points)),
        "handles": lines_batch([static["start"], out_spot, static["end"], in_spot]),
        "out": out_spot, "in": in_spot, "knob_y": knob_y, "level": level,
    }
    editor.dynamic = (key, parts)
    return parts


def draw_card(editor, layout):
    s = layout.scale
    _blend["linear"] = editor.space == SPACES["VIEW_3D"]
    gpu.state.blend_set("ALPHA")
    static = _static_parts(editor, layout)
    dynamic = _curve_parts(editor, layout, static)

    # card with a soft shadow, grid and the linear diagonal
    _draw_fill(static["shadow"], (0, 0, 0, 0.07), on_card=False)
    _draw_fill(static["card"], CARD)
    _draw_lines(static["border"], BORDER, 1.0)
    _draw_lines(static["grid"], GRID, 1.0)
    _draw_lines(static["diagonal"], DIAGONAL, 1.0)

    # the curve and its handles
    gpu.state.blend_set("ALPHA")
    dynamic["under"].draw(_shader("SMOOTH_COLOR"))
    _draw_lines(dynamic["curve"], ACCENT, 2.2 * s)
    _draw_lines(dynamic["handles"], HANDLE_LINE, 1.2 * s)
    start, end = static["start"], static["end"]
    _dot(start[0], start[1], 3.2 * s, ENDPOINT)
    _dot(end[0], end[1], 3.2 * s, ENDPOINT)

    # the current frame: a playhead rising from its time on the plot's bottom edge (a tick) and
    # ending at the dot on the curve whose value it shows, never running on into the slider
    playhead = editor.playhead()
    if playhead is not None:
        spot = layout.to_pixels(editor.yrange, *playhead)
        bottom = layout.plot[1]
        if spot[1] - bottom > 8 * s:
            _draw_lines(lines_batch(_dashes((spot[0], bottom + 4 * s), (spot[0], spot[1] - 5 * s), 3 * s, 3 * s)),
                        (1, 1, 1, 0.28), 1.0)
        _draw_lines(lines_batch([(spot[0], bottom - 2 * s), (spot[0], bottom + 4 * s)]), (1, 1, 1, 0.8), 1.6 * s)
        _dot(spot[0], spot[1], 4.2 * s, (1, 1, 1, 1), outline=(0.1, 0.1, 0.1, 1))

    active = editor.drag["target"] if editor.drag else editor.hover
    for name in ("out", "in"):
        spot = dynamic[name]
        radius = HANDLE_RADIUS * s
        if active == name:
            _dot(spot[0], spot[1], radius * 2.1, (ACCENT[0], ACCENT[1], ACCENT[2], 0.22))
            radius *= 1.25
        _dot(spot[0], spot[1], radius, ACCENT, outline=(0.12, 0.08, 0.08, 1))

    # influence slider
    slider_x, low, _high = layout.slider
    knob_y = dynamic["knob_y"]
    _draw_fill(static["track"], (1, 1, 1, 0.12))
    _draw_fill(dynamic["level"], (ACCENT[0], ACCENT[1], ACCENT[2], 0.75))
    knob = 5.5 * s * (1.25 if active == "slider" else 1.0)
    if active == "slider":
        _dot(slider_x, knob_y, knob * 2.0, (1, 1, 1, 0.12))
    _dot(slider_x, knob_y, knob, (1, 1, 1, 1), outline=(0.1, 0.1, 0.1, 1))

    # preset chips: every shape first, then the words, because blf.draw leaves a blend mode
    # behind that turns later translucent fills opaque
    small = TEXT_SMALL * s
    labels = []
    for name, batch, label_x, label_y in static["chips"]:
        chosen = editor.matches_preset(name)
        hovered = active == ("chip", name)
        if chosen:
            color = (ACCENT[0], ACCENT[1], ACCENT[2], 0.30 if hovered else 0.22)
        else:
            color = CHIP_HOVER if hovered else CHIP
        _draw_fill(batch, color)
        labels.append((name, label_x, label_y, ACCENT if chosen else (TEXT if hovered else TEXT_DIM)))
    for name, label_x, label_y, color in labels:
        _text(name, label_x, label_y, small, color)

    # words
    out_influence, _out_speed, in_influence, _in_speed = editor.influence()
    _text("Ease curve", layout.title[0], layout.title[1], TEXT_TITLE * s, TEXT)
    _text("Out %.0f%%  ·  In %.0f%%" % (out_influence, in_influence), layout.readout_right, layout.title[1],
          small, TEXT_DIM, align="RIGHT")
    _text("100%", slider_x, layout.title[1], small * 0.9, TEXT_FAINT, align="CENTER")
    _text("0%", slider_x, low - 6 * s - static["cap"], small * 0.9, TEXT_FAINT, align="CENTER")
    _text(editor.footer_text(), layout.footer[0], layout.footer[1], small, TEXT_FAINT)
    gpu.state.blend_set("NONE")


def clear_draw_caches():
    """Forget the shared GPU objects (when the add-on is turned off)."""
    _shaders.clear()
    _unit_circle.clear()
    _tones.clear()


# ---------------------------------------------------------------- operator

def _window_region(area, region):
    if region is not None and region.type == "WINDOW":
        return region
    windows = [candidate for candidate in area.regions if candidate.type == "WINDOW"]
    return max(windows, key=lambda candidate: candidate.width * candidate.height) if windows else None


EDITOR_NAMES = {"VIEW_3D": "3D View", "GRAPH_EDITOR": "Graph Editor", "DOPESHEET_EDITOR": "Dope Sheet"}


def roomiest_area(screen, ui_scale, skip=None):
    """(area, WINDOW region) of the biggest 3D View, Graph Editor or Dope Sheet the whole card fits in, or None."""
    best, best_size = None, 0
    for area in screen.areas if screen is not None else []:
        if area.type not in SPACES or (skip is not None and area.as_pointer() == skip.as_pointer()):
            continue
        region = _window_region(area, None)
        if region is None or not CardLayout(_free_rect(area, region), ui_scale, _measure).fits:
            continue
        size = region.width * region.height
        if size > best_size:
            best, best_size = (area, region), size
    return best


_CURSORS = {"out": "HAND", "in": "HAND", "slider": "MOVE_Y"}


class KYOUSHVI_OT_EditCurve(Operator):
    bl_idname = "kyoushvi.edit_curve"
    bl_label = "Edit Curve"
    bl_description = (
        "Open a small curve card over this editor to shape the motion between the selected keyframes. "
        "Drag the two round handles (like the speed graph in After Effects) or click a preset; the "
        "keyframes change while you drag. Enter or a click outside keeps it; Esc, right click or Ctrl+Z "
        "puts it back"
    )
    bl_options = {"REGISTER", "UNDO"}

    bezier: bpy.props.FloatVectorProperty(
        # HIDDEN: scripts and redo still use it, but Adjust Last Operation does not show four raw numbers
        name="Curve", size=4, default=ease_math.PRESETS["Easy Ease"], options={"SKIP_SAVE", "HIDDEN"},
        description="The ease as four cubic-bezier numbers: first handle (time, value), second handle (time, value)")

    @classmethod
    def poll(cls, context):
        area = context.area
        if area is not None and area.type not in SPACES:
            cls.poll_message_set("Open the curve editor from the 3D View, Graph Editor or Dope Sheet")
            return False
        return True

    def execute(self, context):
        segments = ae_curve.selected_segments(context)
        if not segments:
            self.report({"WARNING"}, ae_curve.NOTHING_SELECTED)
            return {"CANCELLED"}
        shape = tuple(self.bezier)
        ae_curve.write_segments(segments, lambda k0, k1: ease_math.handles_from_bezier(k0, k1, shape))
        self.report({"INFO"}, "Curve applied to %d segment(s)" % len(segments))
        return {"FINISHED"}

    def invoke(self, context, _event):
        global _active
        if _active is not None:
            self.report({"WARNING"}, "The curve editor is already open")
            return {"CANCELLED"}
        area = context.area
        if area is None or area.type not in SPACES:
            self.report({"ERROR"}, "Open the curve editor from the 3D View, Graph Editor or Dope Sheet")
            return {"CANCELLED"}
        region = _window_region(area, context.region)
        if region is None:
            self.report({"ERROR"}, "This editor has no view to draw the curve card in")
            return {"CANCELLED"}
        segments = ae_curve.selected_segments(context)
        if not segments:
            self.report({"WARNING"}, ae_curve.NOTHING_SELECTED)
            return {"CANCELLED"}
        ui_scale = context.preferences.system.ui_scale
        if not CardLayout(_free_rect(area, region), ui_scale, _measure).fits:
            # e.g. the Timeline: the keys come from this editor, the card goes where it fits
            roomier = roomiest_area(context.screen, ui_scale, skip=area)
            if roomier is None:
                self.report({"ERROR"}, "This editor is too small for the curve card. Open Edit Curve from the "
                                       "Graph Editor or 3D View, or make this editor bigger")
                return {"CANCELLED"}
            small = "The Timeline" if getattr(area, "ui_type", "") == "TIMELINE" else "This editor"
            area, region = roomier
            self.report({"INFO"}, "%s is too small, so the curve card opened in the %s. Next time use Edit "
                                  "Curve in the Graph Editor (Easing in its sidebar) to see the curve next to "
                                  "the keys" % (small, EDITOR_NAMES[area.type]))
        editor = CurveEditor(segments)
        editor.attach(area, region)
        _active = editor
        self.editor = editor
        context.window_manager.modal_handler_add(self)
        area.tag_redraw()
        return {"RUNNING_MODAL"}

    def _close(self, context, redraw=True):
        global _active
        self.editor.detach(redraw)
        if context.window is not None:
            context.window.cursor_modal_restore()
        _active = None

    def _keep(self, context, extra=frozenset()):
        editor = self.editor
        self._close(context)
        if not editor.changed:
            return {"CANCELLED"} | set(extra)
        self.bezier = editor.bezier
        self.report({"INFO"}, "Curve kept on %d segment(s). Ctrl+Z undoes it" % len(editor.segments))
        return {"FINISHED"} | set(extra)

    def _undo(self, context):
        changed = self.editor.changed
        self.editor.restore()
        self._close(context)
        if changed:
            self.report({"INFO"}, "Curve change undone, the keyframes are as before")
        return {"CANCELLED"}

    def _set_cursor(self, context, target):
        if self.editor.drag:
            target = self.editor.drag["target"]
        kind = _CURSORS.get(target, "HAND" if isinstance(target, tuple) else None)
        if kind:
            context.window.cursor_modal_set("SCROLL_XY" if self.editor.drag and target != "slider" else kind)
        else:
            context.window.cursor_modal_restore()

    def modal(self, context, event):
        editor = self.editor
        kind, value = event.type, event.value
        if not editor.on_screen(context.window_manager):
            # the editor under the card was closed, maximized or turned into another editor
            if editor.valid():
                editor.restore()
            self._close(context, redraw=False)
            self.report({"WARNING"}, "The editor under the curve card closed, so the keyframes were put back")
            return {"CANCELLED"}
        if not editor.valid():
            # keys were added, removed or moved by something else: put back the keys that are
            # still where they were (found by frame), only if their curves still exist
            if editor.curves_exist():
                editor.restore(by_frame=True)
            self._close(context)
            self.report({"WARNING"}, "The keyframes changed while the curve card was open, so it closed and "
                                     "put back the easing of the keys that are still there")
            return {"CANCELLED"}
        point = editor.local(event)
        layout = editor.layout()
        undo_key = kind == "Z" and value == "PRESS" and (event.ctrl or event.oskey) and not event.shift

        if editor.drag:
            if kind in _MOVES:
                editor.drag_to(point, layout, snap=event.ctrl, fine=event.shift)
                editor.area.tag_redraw()
            elif kind == "LEFTMOUSE" and value == "RELEASE":
                editor.end_drag()
                editor.hover = layout.hit(editor.yrange, editor.bezier, point)
                self._set_cursor(context, editor.hover)
                editor.area.tag_redraw()
            elif (kind in {"ESC", "RIGHTMOUSE"} and value == "PRESS") or undo_key:
                return self._undo(context)
            return {"RUNNING_MODAL"}

        target = layout.hit(editor.yrange, editor.bezier, point)
        if kind in _MOVES:
            if target != editor.hover:
                editor.hover = target
                self._set_cursor(context, target)
                editor.area.tag_redraw()
            return {"PASS_THROUGH"}
        if kind == "LEFTMOUSE" and value in {"PRESS", "DOUBLE_CLICK"}:
            if target is None:
                return self._keep(context, {"PASS_THROUGH"})
            if target in ("out", "in", "slider"):
                editor.begin_drag(target, point, layout)
                self._set_cursor(context, target)
            elif isinstance(target, tuple):
                editor.apply_preset(target[1])
            editor.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if kind in {"RET", "NUMPAD_ENTER"} and value == "PRESS":
            return self._keep(context)
        if (kind in {"ESC", "RIGHTMOUSE"} and value == "PRESS") or undo_key:
            return self._undo(context)
        if kind == "SPACE" and (event.ctrl or event.alt or event.shift or event.oskey):
            # only plain Space (play / pause) reaches the editor: Ctrl/Alt+Space maximize it, which
            # would close the card and drop the edit, and Shift+Space opens a menu over the card
            if value == "PRESS":
                self.report({"WARNING"}, "Close the curve card first: Enter keeps the curve, Esc undoes it")
            return {"RUNNING_MODAL"}
        if kind in _PASS_THROUGH and not (target is not None and kind.startswith("WHEEL")):
            return {"PASS_THROUGH"}
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        """Blender is closing the operator (file load, window closed): leave the keys as they were.

        Only addresses are compared before touching anything, because on a file load the edited
        F-curves and the editor may already be gone.
        """
        editor = getattr(self, "editor", None)
        if editor is None or _active is not editor:
            return
        if editor.curves_exist() and editor.valid():
            editor.restore()
        self._close(context, redraw=editor.on_screen(context.window_manager))


def register():
    if not KYOUSHVI_OT_EditCurve.is_registered:
        bpy.utils.register_class(KYOUSHVI_OT_EditCurve)


def unregister():
    global _active
    if _active is not None:
        _active.detach()
        _active = None
    clear_draw_caches()
    if KYOUSHVI_OT_EditCurve.is_registered:
        bpy.utils.unregister_class(KYOUSHVI_OT_EditCurve)
