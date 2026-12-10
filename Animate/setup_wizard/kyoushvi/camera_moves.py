# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Camera moves for the Shot camera (Q-22, finding PRODUCT-05): push-in, orbit, follow, handheld and beat zoom.

The moves animate "Animate Shot Camera" itself with a few keys (D-5: sparse, editable in the Graph Editor):
- Push In: two location keys, from a little farther away to the framing, eased.
- Orbit: location and rotation keys every ORBIT_KEY_SECONDS, turning ORBIT_DEGREES around the characters.
- Follow: location keys every FOLLOW_KEY_SECONDS along the characters' path, smoothed over FOLLOW_SMOOTH seconds
  and kept level, so a walk towards the camera stays the same size instead of walking into the lens.
- Handheld: a Noise modifier on the location and rotation curves (two keys when the move has none).
- Beat Zoom: lens keys on the camera data, a short zoom punch on every beat of the Song slot (or Dance's BPM).
Auto follows when a character travels more than FOLLOW_MIN_TRAVEL metres over the shot, else the camera stays still.
Times are seconds (D-6): the same move at 24, 30 and 60 fps.

Framing with a move: the characters' sampled points are carried into the camera's moving frame (the inverse of the
move at that frame), the still placement is solved there (shorts_ready.fit_position), and the keys are written.
Then every sampled frame is checked through the curves as Blender evaluates them (Bezier in-betweens and the noise
included); a frame that pokes out of the safe zone backs the whole move off a little, until none does.

Ownership: the keys are written through keyops as the feature FEATURE ("shot") on the camera and its data. The
camera notes in MOVE_KEY what it wrote and the keyops fingerprints of both. A camera whose curves still match is
Animate's (owns(): shorts_ready.camera_kind says AUTO and the move is redone with the shot); a key added, moved or
deleted by the user makes the camera the user's (KEYED), and Animate never touches its keys again.

Spec: docs/kyoushvi/specs/Q-22.md.
"""
import json
import math

import bpy
from mathutils import Euler, Matrix, Vector

from setup_wizard.kyoushvi import keyops, shorts_ready, timebase

FEATURE = "shot"
MOVE_KEY = "ky_shot_move"            # on the camera: JSON of the move Animate keyed and the curves' fingerprints
MOVES = ("AUTO", "STILL", "PUSH_IN", "ORBIT", "FOLLOW")
PUSH_IN_SHARE = 0.18                 # the push-in starts this share of the distance farther away
ORBIT_DEGREES = 24.0                 # total turn of an orbit, half each side of the angle preset
ORBIT_KEY_SECONDS = 0.5
FOLLOW_SMOOTH = 0.6                  # seconds of the characters' path averaged into the camera's path
FOLLOW_KEY_SECONDS = 0.5
FOLLOW_MIN_TRAVEL = 0.6              # metres the characters' middle must travel for Auto to follow
HANDHELD_TURN = 0.35                 # degrees of wobble (each way) on tilt and pan, a third of it on roll
HANDHELD_SHIFT = 0.004               # metres of wobble (each way) on the location
HANDHELD_PERIOD = 1.4                # seconds per wobble
BEAT_ZOOM = 0.05                     # the lens gets this much longer on a beat
BEAT_DECAY = 0.25                    # seconds back to the normal lens after a beat
_FIT_ROUNDS = 8                      # back-off rounds before giving up (each moves the camera back a little)
_NOISE_PHASES = {("location", 0): 1.7, ("location", 1): 4.3, ("location", 2): 7.1,
                 ("rotation_euler", 0): 2.9, ("rotation_euler", 1): 5.5, ("rotation_euler", 2): 8.3}
_BEAT_CACHE = {}


# ---------------------------------------------------------------- ownership
def _record(camera):
    text = camera.get(MOVE_KEY)
    if not text:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        from setup_wizard.kyoushvi import activity
        activity.log(bpy.context, activity.WARNING, "The shot camera's move note could not be read: its keys are "
                     "treated as yours")
        del camera[MOVE_KEY]
        return None
    return value if isinstance(value, dict) else None


def _prints(camera):
    return keyops.fingerprint(camera), keyops.fingerprint(camera.data)


def _has_curves(camera):
    return bool(keyops.fcurves(camera) or keyops.fcurves(camera.data))


def owns(camera):
    """True when every key on the camera and its data is the move Animate wrote, untouched since."""
    if camera is None or camera.type != "CAMERA" or not _has_curves(camera):
        return False
    record = _record(camera)
    if record is None:
        return False
    data = camera.data
    if data.type != "PERSP" or abs(data.shift_x) > 1e-6 or abs(data.shift_y) > 1e-6:
        return False
    if camera.parent is not None or any(not c.mute and c.influence > 0.0 for c in camera.constraints):
        return False
    return list(_prints(camera)) == list(record.get("prints") or [])


def current(camera):
    """The move the camera carries (record), or None."""
    return _record(camera) if owns(camera) else None


def clear(camera):
    """Take Animate's move keys off the camera and its data (keyops puts back what they covered). Returns the
    number of keys removed."""
    removed = 0
    for owner in (camera, camera.data):
        for curve in keyops.fcurves(owner):
            for modifier in [m for m in curve.modifiers if m.type == "NOISE"]:
                curve.modifiers.remove(modifier)
        if FEATURE in keyops.features(owner):
            removed += keyops.clear_owned(owner, FEATURE).removed
    if MOVE_KEY in camera:
        del camera[MOVE_KEY]
    return removed


# ---------------------------------------------------------------- the move as numbers
def resolve(move, subject):
    """The move Auto stands for: Follow when the characters travel far enough, else Still."""
    if move != "AUTO":
        return move
    start = subject.centre(0)
    travel = max(((subject.centre(i) - start).xy.length for i in range(len(subject.frames))), default=0.0)
    return "FOLLOW" if travel > FOLLOW_MIN_TRAVEL else "STILL"


def _ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _progress(frame, first, last):
    return 0.0 if last <= first else (frame - first) / (last - first)


def _orbit_turn(frame, first, last):
    """Radians of the orbit at a frame: from -half to +half, eased."""
    return math.radians(ORBIT_DEGREES) * (_ease(_progress(frame, first, last)) - 0.5)


def _follow_path(subject, fps):
    """Per sampled frame, the level offset of the characters' middle from the first frame, averaged over
    FOLLOW_SMOOTH seconds (frames are the sampled ones, so a long range is averaged over samples)."""
    frames = subject.frames
    centres = [subject.centre(i) for i in range(len(frames))]
    half = timebase.frames(FOLLOW_SMOOTH, fps) / 2.0
    smooth = []
    for frame in frames:
        near = [c for f, c in zip(frames, centres) if abs(f - frame) <= half] or [centres[frames.index(frame)]]
        smooth.append(sum(near, Vector()) / len(near))
    origin = smooth[0]
    return [Vector(((s - origin).x, (s - origin).y, 0.0)) for s in smooth]


class Plan:
    """A move worked out for one shot: where the camera is on every sampled frame."""

    def __init__(self, move, subject, rotation, lens, pivot, fps):
        self.move, self.subject, self.rotation, self.lens, self.pivot, self.fps = move, subject, rotation, lens, \
            pivot, fps
        self.first, self.last = subject.frames[0], subject.frames[-1]
        self.offsets = _follow_path(subject, fps) if move == "FOLLOW" else None

    def turn(self, frame):
        return _orbit_turn(frame, self.first, self.last) if self.move == "ORBIT" else 0.0

    def offset_at(self, frame):
        """Follow offset at any frame (linear between samples)."""
        if self.offsets is None:
            return Vector()
        frames = self.subject.frames
        if frame <= frames[0]:
            return self.offsets[0].copy()
        if frame >= frames[-1]:
            return self.offsets[-1].copy()
        import bisect
        index = bisect.bisect_right(frames, frame) - 1
        f0, f1 = frames[index], frames[index + 1]
        t = (frame - f0) / (f1 - f0)
        return self.offsets[index].lerp(self.offsets[index + 1], t)

    def carried(self, index):
        """The sampled points of frame `index` carried into the move's still frame (the inverse of the move)."""
        frame = self.subject.frames[index]
        points = self.subject.points(index)
        turn = self.turn(frame)
        if turn:
            back = Matrix.Rotation(-turn, 3, "Z")
            points = [self.pivot + back @ (point - self.pivot) for point in points]
        if self.offsets is not None:
            shift = self.offsets[index]
            points = [point - shift for point in points]
        return points

    def camera_at(self, base, frame, back=0.0):
        """(location, rotation Euler) of the moved camera at a frame, for a still placement `base`, moved `back`
        metres away along its view."""
        forward = self.rotation.to_matrix() @ Vector((0.0, 0.0, -1.0))
        location = base - forward * back
        if self.move == "PUSH_IN":
            distance = (self.subject_middle() - base).length
            location = location - forward * (PUSH_IN_SHARE * distance * (1.0 - _ease(_progress(frame, self.first,
                                                                                               self.last))))
        turn = self.turn(frame)
        rotation = self.rotation.copy()
        if turn:
            location = self.pivot + Matrix.Rotation(turn, 3, "Z") @ (location - self.pivot)
            rotation.z += turn
        if self.offsets is not None:
            location = location + self.offset_at(frame)
        return location, rotation

    def subject_middle(self):
        low, high = self.subject.union()
        return (low + high) / 2.0


# ---------------------------------------------------------------- beats
def beat_frames(scene, first, last):
    """(frames of the beats from `first` to `last`, where the beat comes from). The Song slot's song first, else
    the beat Dance would use (bounce.beat_grid: the timeline's sound or Dance's BPM)."""
    from setup_wizard.kyoushvi import bounce, song
    fps = timebase.fps(scene)
    item = song.strip(scene)
    path = song.song_path(item)
    if item is not None and path:
        import os
        key = (path, os.path.getmtime(path) if os.path.isfile(path) else 0.0)
        if key not in _BEAT_CACHE:
            _BEAT_CACHE[key] = bounce.detect_beats(path)
        bpm, offset = _BEAT_CACHE[key]
        period, start, source = fps * 60.0 / bpm, item.frame_start + offset * fps, song.file_name(item)
    else:
        period, start, bpm, source = bounce.beat_grid(scene)
        source = source or "%g BPM" % bpm
    if period <= 0:
        return [], source
    beat = start - math.floor((start - first) / period) * period
    frames = []
    while beat <= last + 1e-6:
        if beat >= first - 1e-6:
            frames.append(beat)
        beat += period
    return frames, source


def _zoom_keys(beats, lens, fps, first, last):
    """(frames, lens values) for beat zoom: normal lens one frame before a beat, longer on it, normal again after
    BEAT_DECAY seconds."""
    decay = max(timebase.frames(BEAT_DECAY, fps), 2.0)
    keys = {float(first): lens, float(last): lens}
    for beat in beats:
        start = round(beat)
        keys[float(start)] = lens * (1.0 + BEAT_ZOOM)
        before = start - 1
        if before >= first and not any(abs(f - before) < 1.0 and v != lens for f, v in keys.items()):
            keys.setdefault(float(before), lens)
        after = round(start + decay)
        if after <= last:
            keys.setdefault(float(after), lens)
    frames = sorted(keys)
    return frames, [keys[f] for f in frames]


# ---------------------------------------------------------------- writing and checking
def _key_frames(first, last, seconds, fps):
    step = max(1.0, timebase.frames(seconds, fps))
    count = max(1, int(math.ceil((last - first) / step)))
    return sorted({float(round(first + (last - first) * i / count)) for i in range(count + 1)})


def _write(camera, plan, base, back, handheld, zoom_keys):
    """Write the move's keys for a still placement `base` moved `back` metres away (replaces Animate's last move)."""
    first, last = plan.first, plan.last
    move = plan.move
    if move == "PUSH_IN":
        frames = [float(first), float(last)]
    elif move == "ORBIT":
        frames = _key_frames(first, last, ORBIT_KEY_SECONDS, plan.fps)
    elif move == "FOLLOW":
        frames = _key_frames(first, last, FOLLOW_KEY_SECONDS, plan.fps)
    else:
        frames = [float(first), float(last)]
    keyed_location = move in ("PUSH_IN", "ORBIT", "FOLLOW") or handheld
    keyed_rotation = move == "ORBIT" or handheld
    placed = [plan.camera_at(base, frame, back) for frame in frames]
    camera.rotation_mode = "XYZ"
    if keyed_location or keyed_rotation:
        with keyops.Writer(camera, FEATURE, replace=True) as keys:
            if keyed_location:
                for axis in range(3):
                    keys.keys("location", axis, frames, [location[axis] for location, _r in placed],
                              group=keyops.OBJECT_GROUP)
            if keyed_rotation:
                for axis in range(3):
                    keys.keys("rotation_euler", axis, frames, [rotation[axis] for _l, rotation in placed],
                              group=keyops.OBJECT_GROUP)
    if zoom_keys is not None:
        with keyops.Writer(camera.data, FEATURE, replace=True) as keys:
            keys.keys("lens", 0, zoom_keys[0], zoom_keys[1])
    if handheld:
        _add_noise(camera, plan.fps)
    # What the move does not key stays as the still placement: the camera's own location and rotation.
    if not keyed_location:
        camera.location = placed[0][0]
    if not keyed_rotation:
        camera.rotation_euler = plan.rotation
    return keyed_location, keyed_rotation


def _add_noise(camera, fps):
    scale = timebase.frames(HANDHELD_PERIOD, fps)
    for curve in keyops.fcurves(camera):
        key = (curve.data_path, curve.array_index)
        if key not in _NOISE_PHASES:
            continue
        noise = curve.modifiers.new("NOISE")
        noise.blend_type = "REPLACE"   # centred on the curve: +- strength / 2
        noise.scale = scale
        noise.phase = _NOISE_PHASES[key]
        noise.depth = 1
        if curve.data_path == "location":
            noise.strength = 2.0 * HANDHELD_SHIFT
        else:
            turn = HANDHELD_TURN / 3.0 if curve.array_index == 1 else HANDHELD_TURN
            noise.strength = 2.0 * math.radians(turn)


def _evaluate(owner, path, index, frame, fallback):
    curve = keyops.find_fcurve(owner, path, index)
    return curve.evaluate(frame) if curve is not None else fallback


def evaluated_matrix(camera, frame):
    """The camera's world matrix at a frame from its curves (keys, in-betweens and modifiers), without frame_set.
    Only for a camera without parent or constraints (Animate's)."""
    location = Vector([_evaluate(camera, "location", i, frame, camera.location[i]) for i in range(3)])
    rotation = Euler([_evaluate(camera, "rotation_euler", i, frame, camera.rotation_euler[i]) for i in range(3)],
                     camera.rotation_mode if camera.rotation_mode in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX")
                     else "XYZ")
    return Matrix.LocRotScale(location, rotation.to_matrix(), camera.scale)


def evaluated_lens(camera, frame):
    return _evaluate(camera.data, "lens", 0, frame, camera.data.lens)


def worst_frame(camera, subject, ratio):
    """(overshoot ratio, frame) of the sampled frame whose characters reach farthest past the safe zone, as the
    camera's curves place it (<= 1: every frame inside)."""
    worst, at = 0.0, subject.frames[0]
    for index, frame in enumerate(subject.frames):
        frame_window = shorts_ready.window(ratio, evaluated_lens(camera, frame))
        over = shorts_ready.overshoot(evaluated_matrix(camera, frame), subject.points(index), frame_window)
        if over > worst:
            worst, at = over, frame
    return worst, at


# ---------------------------------------------------------------- the one entry point
def place(scene, camera, subject, ratio, framing, settings):
    """Place Animate's camera for the shot, with the chosen move. Returns the note for the user."""
    fps = timebase.fps(scene)
    move = resolve(settings.get("move", "STILL"), subject)
    handheld, beat_zoom = bool(settings.get("handheld")), bool(settings.get("beat_zoom"))
    clear(camera)
    _name, _yaw, _pitch, lens = shorts_ready.angle_for(framing, settings.get("angle", "AUTO"))
    camera.data.lens = lens
    zoom_keys, beat_note = None, ""
    if beat_zoom:
        try:
            beats, source = beat_frames(scene, subject.frames[0], subject.frames[-1])
        except ValueError as error:   # the song is too short or silent to find a beat in: said in the note
            beats, source = [], str(error)
        if beats:
            zoom_keys = _zoom_keys(beats, lens, fps, subject.frames[0], subject.frames[-1])
            beat_note = ", beat zoom on %d beats (%s)" % (len(beats), source)
        else:
            beat_note = ", no beat to zoom on (%s)" % source
    zoom = 1.0 + BEAT_ZOOM if zoom_keys is not None else 1.0
    rotation, lens, angle = shorts_ready.shot_rotation(subject, framing, settings.get("angle", "AUTO"), ratio, zoom)
    low, high = subject.union(full=True)
    plan = Plan(move, subject, rotation, lens, Vector(((low.x + high.x) / 2.0, (low.y + high.y) / 2.0, 0.0)), fps)
    frame_window = shorts_ready.window(ratio, lens, zoom)
    points = [point for index in range(len(subject.frames)) for point in plan.carried(index)]
    base = shorts_ready.place_for(rotation, points, frame_window)
    still = move == "STILL" and not handheld and zoom_keys is None
    if still:
        camera.rotation_mode = "XYZ"
        camera.location = base
        camera.rotation_euler = rotation
        return "Camera placed (%s, %d mm)" % (_angle_label(angle), round(lens))
    back = 0.0
    distance = max((plan.subject_middle() - base).length, 0.1)
    for _round in range(_FIT_ROUNDS):
        clear(camera)
        _write(camera, plan, base, back, handheld, zoom_keys)
        worst, _frame = worst_frame(camera, subject, ratio)
        if worst <= 1.0:
            break
        # A point behind the camera (inf) backs off by a whole distance; else by what the worst frame needs.
        back += distance if math.isinf(worst) else distance * (worst - 1.0) * 1.1 + 0.002
    else:
        from setup_wizard.kyoushvi import activity
        activity.log(bpy.context, activity.WARNING, "The %s move could not keep every frame inside the safe zone "
                     "(worst frame %.0f%% out): try another move or framing" % (move.lower().replace("_", " "),
                                                                                  (worst - 1.0) * 100.0))
    camera[MOVE_KEY] = json.dumps({"move": move, "asked": settings.get("move", "STILL"), "handheld": handheld,
                                   "beat_zoom": zoom_keys is not None, "frames": [plan.first, plan.last],
                                   "fps": fps, "angle": angle, "prints": list(_prints(camera))})
    scene_frame = scene.frame_current
    camera.matrix_basis = evaluated_matrix(camera, scene_frame)
    if zoom_keys is not None:
        camera.data.lens = evaluated_lens(camera, scene_frame)
    words = {"PUSH_IN": "push-in", "ORBIT": "orbit", "FOLLOW": "follow", "STILL": "still"}
    extra = (", handheld" if handheld else "") + beat_note
    return "Camera %s (%s, %d mm%s)" % (words[move], _angle_label(angle), round(lens), extra)


def _angle_label(angle):
    return {"HERO": "Hero", "MID": "Mid", "CLOSE": "Close-up", "LOW34": "Low 3/4", "FLAT": "Flat"}.get(angle, angle)


def stale(scene, camera):
    """'' or why Animate's move no longer covers the shot (the frame range or the frame rate changed)."""
    record = current(camera)
    if record is None:
        return ""
    if list(record.get("frames") or []) != [scene.frame_start, scene.frame_end]:
        return "The frames changed since the camera move was made"
    if abs(float(record.get("fps", 0.0)) - timebase.fps(scene)) > 1e-3:
        return "The frame rate changed since the camera move was made"
    return ""


# ---------------------------------------------------------------- panel
def draw(layout, context):
    """Angle and Move rows of the Shot section (drawn by shorts_ready.draw)."""
    scene = context.scene
    column = layout.column(align=True)
    column.prop(scene, "ky_shot_angle", text="Angle")
    row = column.row(align=True)
    row.prop(scene, "ky_shot_move", text="Move")
    row.prop(scene, "ky_shot_handheld", text="", icon="VIEW_PAN", toggle=True)
    row.prop(scene, "ky_shot_beat_zoom", text="", icon="SOUND", toggle=True)
    camera = scene.camera
    if shorts_ready.shot_made(scene):
        why = stale(scene, camera)
        if why:
            from setup_wizard.kyoushvi import activity
            activity.draw_wrapped(layout, context, "INFO", why + ": press Make Shot Ready again")
