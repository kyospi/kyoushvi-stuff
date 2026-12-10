# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Key ownership and fast key IO for every Animate feature that writes keyframes (ROADMAP-10 S1-02).

Audit MOTION-01, UX-V1, MOTION-07, RELIABILITY-08, PERF-05, RELIABILITY-13, MOTION-V1, RELIABILITY-V3, MOTION-15.
Features used to delete keys "by bone and frame range", which also took lipsync, slider and the user's own keys,
and wrote one keyframe_insert per frame. Here every write is recorded in a ledger, Clear removes exactly what
the feature wrote and puts back what that write covered, and keys are written in bulk.

Words
    owner     the ID whose keys change: the rig object (also a shape-key block, a camera, ...)
    feature   a short name such as "walk", "idle", "spring"; USER ("") means keys no feature wrote
    channelbag  the owner's own curves: Blender 5 keeps one per action slot, so two rigs sharing one action never
              see each other's curves here (RELIABILITY-13)
    ledger    what each feature wrote on each curve: the frames it owns (stored as runs) and the keys its writes
              covered ("displaced"), kept as an ID property LEDGER_KEY on the action, one section per slot

Where the ledger lives: on the owner's action, per slot (keyed by the slot's handle), not on the rig object. The
records describe keys, so they must follow the keys: Magic's backup copy and its Undo swap actions, Shift+D copies
an action, users rename actions and append characters into other files. A ledger on the rig would then point at
the wrong action and Clear would delete foreign keys. Callers never read it directly; use owned()/features().

Ownership rules (what Clear guarantees)
    - Each frame of a curve is a stack of layers: the user's key at the bottom, the newest write on top. A layer
      is a key, or a "hole" (a frame a displace window or a switch hold emptied). A feature owns the frames where
      its layer is on top; for every layer the ledger remembers what lies right beneath it.
    - clear_owned(owner, X) takes X's layers out of every stack: the curve then is exactly what it would be had X
      never written (randomized test: s1_02_keyops_test.py), and clearing every feature gives back the user's keys
      with all their fields. Keys and curves X never touched stay bit-identical (the Blender test hashes them).
    - A key the user deletes on a feature's frame becomes a hole of that feature; a key the user inserts on a
      feature's frame counts as the feature's (Blender cannot tell them apart).
    - Curves a feature created are removed when Clear leaves them empty.
    - Writes with feature=None (anim_utils helpers, layer actions) replace keys like keyframe_insert and forget
      the stack at those frames; nothing is saved for them. Holds, displace windows and replace=True need a
      feature name (ValueError otherwise), since only an owned write can be taken out again.

Paths (no bpy)
    TRANSFORM_PROPS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")
    escape_identifier(name) / unescape_identifier(text)     like bpy.utils.escape_identifier
    bone_path(bone) -> 'pose.bones["name"]'                bone = PoseBone, Bone or name
    transform_path(bone, prop) -> 'pose.bones["name"].prop'
    split_bone_path(data_path) -> (bone_name | None, rest)
    is_transform_path(data_path, bone=None, props=TRANSFORM_PROPS) -> bool
    transform_matcher(bones, props=TRANSFORM_PROPS) -> callable(data_path) -> bool
        Exact transform channels only: 'pose.bones["hand.L"]' never matches 'pose.bones["hand.L.001"]', and
        custom properties ('pose.bones["head"]["kyf_smile"]', '["IK_FK"]') or constraints never match.

Frame sets (no bpy)
    FrameSet.of(frames); len(); frame in set; .frames(); .first / .last; .within(lo, hi) -> [frames];
    .split(lo, hi) -> (inside, outside); .union(frames); .discard(frames); .nearest(frame)
    encode_runs(frames) -> [[start, end, step], ...]; decode_runs(runs) -> [frames]
    Frames match within FRAME_EPS (0.01, Blender's own same-key threshold).

Curves (Blender)
    channelbag(owner, ensure=False) -> ActionChannelbag | None    the owner's slot only; ensure=True creates the
                                      action ("<name>Action"), a slot for the owner and the channelbag
    fcurves(owner) -> [FCurve]                                   = anim_utils.action_fcurves
    find_fcurve(owner, data_path, index=0) -> FCurve | None
    remove_fcurves(owner, test) -> int                           = anim_utils.remove_fcurves (drops their records)
    write_curve(curve, frames, values, *, interpolation=None, handle_type=None) -> int
        bulk write into any F-curve (no ledger), replacing keys at the same frames like keyframe_insert
    remove_keys(curve, frames=None, frame_range=None) -> int     fast removal, one update() per curve
    curve_fingerprint(curve, frame_range=None, selection=False) -> str
    fingerprint(owner, paths=None, frame_range=None, selection=False) -> str
        sha1 over the owner's curves (path, index, group, extrapolation, every key field); for tests and the
        invariants harness. `paths`: None, a callable(data_path) -> bool, or a collection of data paths.

Owned writes (Blender). frames rise strictly (lists or numpy arrays); values are floats; interpolation and
handle_type are enum names such as 'CONSTANT' / 'VECTOR' (default BEZIER + AUTO_CLAMPED: what keyframe_insert
gives from Python, which ignores the preferences). Bulk-written keys equal keyframe_insert's in every field.
    write(owner, feature, data_path, index, frames, values, *, group=None, interpolation=None,
          handle_type=None, displace=None) -> Written
        displace=(lo, hi): first clear this feature's own keys in [lo, hi], then move every other key in that
        range out of the way (saved, restored on Clear), so the curve holds only the new keys there.
    write_bone(owner, feature, bone, prop, samples, *, group=None, interpolation=None) -> Written
        samples = [(frame, value_sequence), ...] for a pose bone property such as "rotation_quaternion"
    switch_hold(owner, feature, data_path, value, start, end, *, index=0, group=None) -> (before, after)
        IK/FK and similar switches: CONSTANT keys earlier value at start-1, `value` at start and end, and the
        value the curve had at end+1 again at end+1. Keys of others inside the window are moved out of the way
        and come back on Clear (MOTION-V1, RELIABILITY-V3).
    Writer(owner, feature, *, replace=False): batch the above (.keys(path, index, frames, values, ...),
        .bone(bone, prop, samples, ...), .hold(path, value, start, end, ...), then .commit() or a with-block).
        One ledger read and save per batch; each queued write is one pass over its curve. replace=True first
        clears everything the feature owns (Update). Nothing is written when the with-block raises. After
        commit: .result is Written, .holds[(path, index)] = (before, after) for each hold.
    clear_owned(owner, feature, frame_range=None, paths=None) -> Cleared(removed, restored, curves_removed)
    preview_clear(owner, feature, frame_range=None, paths=None) -> Cleared   the same, worked out on copies:
        nothing changes (the counts a Clear's question shows, S1-95)
    claim(owner, feature, data_path, index, frames) -> int       record keys written by older code as owned
    mend_buried(owner, data_path, index, frames, change) -> ([frames changed], [frames not found])
        edit (or move) user keys a feature's displace holds out of sight, so they come back edited on its Clear
    owned(owner, feature=None) -> [Owned(feature, data_path, index, first, last, count, displaced)]
        first/last/count = frames the feature owns on that curve (holes included); displaced = layers it covers
    features(owner) -> [feature names]
    forget(owner, feature) -> int                                drop the records, keep the keys
    rename_paths(action, {old path: new}, slot=None) -> int     the ledger follows renamed curves (S1-05)
    Written(keys written, curve writes, keys displaced, keys removed by replace/hold clears, keys restored)

Snapshots (Blender)
    snapshot(owner, frame_range=None, paths=None) -> Snapshot    the owner's curves (keys in the range) and the
                                                                 slot's ledger section
    restore(snap) -> int                                         curves changed; keys in the range become
        exactly the snapshot's again, curves made since are removed when empty, the ledger section returns
        (inside the range only, when a range was given). Blender recomputes auto handles of keys next to the
        range edge from their new neighbours. Curve modifiers and drivers are not captured.
    hold(owner) -> Hold          the whole action of the owner, held as one copy made in C (S1-04: a few ms where
                                 snapshot() reads every key, about 1.5 s for 584 curves x 1800 keys). The copy is
                                 an action named "Animate hold ..." with a fake user until release().
    put_back(held) -> int        curves changed: the owner's action and slot again, its curves exactly as held
                                 (every key field, group, extrapolation, mute...), curves, groups and slots made
                                 since removed, the ledger text as it was. Compares first, so untouched curves stay.
    release(held)                drop the copy (always call it: after put_back too)

Thinning (Blender + numpy; ROADMAP-10 Q-06, D-5, spec docs/kyoushvi/specs/Q-06.md)
    thin_owned(owner, feature, tol_deg=0.3, tol_mm=0.5, frame_range=None, paths=None, tol_scale=None,
               tol_value=None) -> Thinned
        Takes out of `feature`'s every-frame keys the ones the motion does not need: the curve Blender evaluates
        afterwards stays within tol_deg of the rotation (quaternion, Euler in the bone's order, axis-angle: the
        angle between the two rotations, channels of one rotation keep sharing their frames) and within tol_mm
        world millimetres of the location, at every quarter frame plus a curvature margin. Scale and other values
        (sliders, shape keys) only with tol_scale / tol_value. Only Bezier keys with Auto Clamped handles of type
        Keyframe/Generated inside runs of 3+ keys exactly one frame apart can go; kept keys stay on their frames;
        every other key keeps every field (guard keys stop Blender's handle smoothing from reaching it). The ledger
        is not changed: a removed key is a hole of the feature, so Clear and Update stay exact.
    thin_fcurves(curves, tol_deg=0.3, tol_mm=0.5, tol_scale=None, tol_value=None, frame_range=None,
                 world_scale=1.0, rotation_mode="XYZ") -> Thinned           plain curves, no ledger
    thin_owned_steps(...) / thin_fcurves_steps(...): the same as job steps (one yield per group, the keys change
        only after the last yield; stopped at a yield, nothing changed and the temporary action is gone)
    Thinned(keys_before, keys_after, curves, groups, worst {"deg", "mm", "scale", "value"}, skipped
            [(data_path, reason)], seconds). Reasons: "modifiers", "locked", "incomplete rotation", "keys on one
            frame", "model mismatch", "handles out of date", "rounds", "post-check" (the group stays as it was).
    Needs numpy (KeyOpsError without it); the module still imports without numpy and bpy.
    keeps_every_frame(scene) -> bool   the D-5 option Scene.ky_keys_every_frame (EVERY_FRAME_PROP, registered by
        animate_ui): True keeps every-frame keys as made. Make Spring, Copy Motion / Apply and Make Ragdoll thin
        their own keys when it is off (the default; also while the panel part did not load).

Errors: KeyOpsError (a RuntimeError) for a linked/uneditable action or a damaged ledger; ValueError for bad
arguments. Nothing here catches and hides an error.
"""
import array
import bisect
import collections
import hashlib
import json
import math
import re
import time

LEDGER_KEY = "_ky_keys"
SCHEMA = 2            # 2: covered keys saved as packed columns ("d"); 1 (a list per key) still loads
_READS = (1, 2)
USER = ""
FRAME_EPS = 0.01
TRANSFORM_PROPS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")
OBJECT_GROUP = "Object Transforms"
FAST_REMOVE_LIMIT = 32
DEFAULT_INTERPOLATION = "BEZIER"   # what keyframe_insert gives from Python, whatever the preferences say
DEFAULT_HANDLE = "AUTO_CLAMPED"

# One key as a flat record: frame, value, handles, easing settings, enum codes, selection.
FIELDS = (("co", 2, "f"), ("handle_left", 2, "f"), ("handle_right", 2, "f"), ("back", 1, "f"),
          ("amplitude", 1, "f"), ("period", 1, "f"), ("interpolation", 1, "i"), ("handle_left_type", 1, "i"),
          ("handle_right_type", 1, "i"), ("easing", 1, "i"), ("type", 1, "i"), ("select_control_point", 1, "b"),
          ("select_left_handle", 1, "b"), ("select_right_handle", 1, "b"))
RECORD_SIZE = sum(width for _name, width, _kind in FIELDS)
_COLUMNS = {}
_column = 0
for _name, _width, _kind in FIELDS:
    _COLUMNS[_name] = (_column, _width, _kind)
    _column += _width
del _column, _name, _width, _kind

# What keyframe_insert gives a new key besides frame, value and the preference's interpolation/handles
# (points.add() leaves back/amplitude/period at 0, which only shows once a key is switched to Back/Elastic).
KEY_BACK, KEY_AMPLITUDE, KEY_PERIOD = 1.70158, 0.8, 4.1

Cleared = collections.namedtuple("Cleared", "removed restored curves_removed")
Written = collections.namedtuple("Written", "keys curves displaced removed restored")
Owned = collections.namedtuple("Owned", "feature data_path index first last count displaced")


class KeyOpsError(RuntimeError):
    """Keys cannot be changed safely (linked action, damaged ledger); the message says what to do."""


# ----------------------------------------------------------------------------------------------- paths

_ESCAPES = {"\\": "\\\\", '"': '\\"', "\a": "\\a", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r",
            "\t": "\\t", "\v": "\\v"}
_UNESCAPES = {code[1]: char for char, code in _ESCAPES.items()}
_BONE_PATH = re.compile(r'pose\.bones\["((?:[^"\\]|\\.)*)"\]')


def escape_identifier(name):
    """`name` escaped for use inside a data path string (same rules as bpy.utils.escape_identifier)."""
    return "".join(_ESCAPES.get(char, char) for char in name)


def unescape_identifier(text):
    """The reverse of escape_identifier."""
    out, index = [], 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            out.append(_UNESCAPES.get(text[index + 1], text[index + 1]))
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


def _bone_name(bone):
    return bone if isinstance(bone, str) else bone.name


def bone_path(bone):
    """'pose.bones["name"]' for a pose bone, a bone or a bone name."""
    return 'pose.bones["%s"]' % escape_identifier(_bone_name(bone))


def transform_path(bone, prop):
    """'pose.bones["name"].prop' for one transform channel of a bone."""
    if prop not in TRANSFORM_PROPS:
        raise ValueError("%r is not a transform channel (one of %s)" % (prop, ", ".join(TRANSFORM_PROPS)))
    return bone_path(bone) + "." + prop


def split_bone_path(data_path):
    """('name', rest) for a path under pose.bones["name"], else (None, data_path)."""
    match = _BONE_PATH.match(data_path)
    if not match:
        return None, data_path
    return unescape_identifier(match.group(1)), data_path[match.end():]


def is_transform_path(data_path, bone=None, props=TRANSFORM_PROPS):
    """True for a pose bone's own transform channel (optionally of `bone` only), never for custom properties."""
    name, rest = split_bone_path(data_path)
    if name is None or (bone is not None and name != _bone_name(bone)):
        return False
    return rest[:1] == "." and rest[1:] in props


def transform_matcher(bones, props=TRANSFORM_PROPS):
    """callable(data_path) -> bool that is True only for the transform channels of `bones` (exact paths)."""
    for prop in props:
        if prop not in TRANSFORM_PROPS:
            raise ValueError("%r is not a transform channel" % (prop,))
    paths = frozenset(bone_path(bone) + "." + prop for bone in bones for prop in props)
    return paths.__contains__


def _path_test(paths):
    if paths is None:
        return None
    if callable(paths):
        return paths
    if isinstance(paths, str):
        raise ValueError("paths must be a collection of data paths or a callable, not one string")
    return frozenset(paths).__contains__


# ------------------------------------------------------------------------------------------ frame sets

def _q(frame):
    return round(float(frame), 4)


def _inside(frame, lo, hi):
    return (lo is None or frame >= lo - FRAME_EPS) and (hi is None or frame <= hi + FRAME_EPS)


def encode_runs(frames):
    """Frames (any order, duplicates allowed) as sorted arithmetic runs [[start, end, step], ...]."""
    values = sorted({_q(frame) for frame in frames})
    runs, index, count = [], 0, len(values)
    while index < count:
        start = values[index]
        if index + 1 == count:
            runs.append([start, start, 1.0])
            break
        step = _q(values[index + 1] - start)
        last = index + 1
        while last + 1 < count and abs(values[last + 1] - values[last] - step) <= 1e-6:
            last += 1
        runs.append([start, values[last], step])
        index = last + 1
    return runs


def _run_size(run):
    start, end, step = run
    return int(round((end - start) / step)) + 1


def decode_runs(runs):
    """Every frame of `runs`, rising."""
    out = []
    for run in runs:
        start, _end, step = run
        out.extend(_q(start + k * step) for k in range(_run_size(run)))
    return out


def _joined(left, right):
    """Runs `left` then `right` (every frame of right after every frame of left), the two runs where they meet
    made one when they continue the same step: two bakes side by side stay one run, not two."""
    if not left or not right:
        return [list(run) for run in left + right]
    a, b = left[-1], right[0]
    gap = _q(b[0] - a[1])
    a_alone, b_alone = a[0] == a[1], b[0] == b[1]
    step = None
    if not a_alone and abs(gap - a[2]) <= 1e-6 and (b_alone or abs(b[2] - a[2]) <= 1e-6):
        step = a[2]
    elif a_alone and not b_alone and abs(gap - b[2]) <= 1e-6:
        step = b[2]
    elif a_alone and b_alone and gap > 0:
        step = gap
    if step is None:
        return [list(run) for run in left + right]
    return [list(run) for run in left[:-1]] + [[a[0], b[1], step]] + [list(run) for run in right[1:]]


class FrameSet:
    """A sorted set of key frames kept as arithmetic runs (a 1800-frame bake is one run)."""

    __slots__ = ("runs", "_starts")

    def __init__(self, runs=()):
        self.runs = [[float(start), float(end), float(step)] for start, end, step in runs]
        self._starts = None

    @classmethod
    def of(cls, frames):
        return cls(encode_runs(frames))

    def __len__(self):
        return sum(_run_size(run) for run in self.runs)

    def __bool__(self):
        return bool(self.runs)

    def __iter__(self):
        return iter(self.frames())

    def __eq__(self, other):
        return isinstance(other, FrameSet) and self.frames() == other.frames()

    def __repr__(self):
        return "FrameSet(%r)" % (self.runs,)

    def frames(self):
        return decode_runs(self.runs)

    @property
    def first(self):
        return self.runs[0][0] if self.runs else None

    @property
    def last(self):
        return self.runs[-1][1] if self.runs else None

    def nearest(self, frame):
        """The member within FRAME_EPS of `frame`, or None."""
        if not self.runs:
            return None
        if self._starts is None:
            self._starts = [run[0] for run in self.runs]
        frame = float(frame)
        spot = bisect.bisect_right(self._starts, frame + FRAME_EPS) - 1
        for index in (spot, spot - 1):
            if 0 <= index < len(self.runs):
                start, end, step = self.runs[index]
                if start - FRAME_EPS <= frame <= end + FRAME_EPS:
                    k = min(max(int(round((frame - start) / step)), 0), _run_size(self.runs[index]) - 1)
                    member = _q(start + k * step)
                    if abs(member - frame) <= FRAME_EPS:
                        return member
        return None

    def __contains__(self, frame):
        return self.nearest(frame) is not None

    def within(self, lo=None, hi=None):
        """Members in [lo, hi] (None = no bound), rising."""
        inside, _outside = self.split(lo, hi)
        return inside.frames()

    def split(self, lo=None, hi=None):
        """(members in [lo, hi], the other members) as two FrameSets, without listing every frame."""
        if lo is None and hi is None:
            return FrameSet(self.runs), FrameSet()
        low = -math.inf if lo is None else float(lo) - FRAME_EPS
        high = math.inf if hi is None else float(hi) + FRAME_EPS
        inside, outside = [], []
        for run in self.runs:
            start, end, step = run
            if end < low or start > high:
                outside.append(list(run))
                continue
            size = _run_size(run)
            first = 0 if start >= low else int(math.ceil((low - start) / step - 1e-9))
            last = size - 1 if end <= high else int(math.floor((high - start) / step + 1e-9))
            if first > 0:
                outside.append([start, _q(start + (first - 1) * step), step])
            if first <= last:
                inside.append([_q(start + first * step), _q(start + last * step), step])
            if last < size - 1:
                outside.append([_q(start + (last + 1) * step), end, step])
        outside.sort(key=lambda run: run[0])
        return FrameSet(inside), FrameSet(outside)

    def union(self, frames):
        """A new set with `frames` (an iterable or a FrameSet) added."""
        other = frames if isinstance(frames, FrameSet) else FrameSet.of(frames)
        if not other.runs:
            return FrameSet(self.runs)
        if not self.runs:
            return FrameSet(other.runs)
        if other.first > self.last + FRAME_EPS:
            return FrameSet(_joined(self.runs, other.runs))
        if other.last < self.first - FRAME_EPS:
            return FrameSet(_joined(other.runs, self.runs))
        return FrameSet.of(self.frames() + other.frames())

    def discard(self, frames):
        """A new set without the members within FRAME_EPS of `frames`."""
        drop = {member for member in (self.nearest(frame) for frame in frames) if member is not None}
        if not drop:
            return FrameSet(self.runs)
        return FrameSet.of(frame for frame in self.frames() if frame not in drop)


# ------------------------------------------------------------------------------------------- the ledger

def _tick(frame):
    return int(math.floor(float(frame) / FRAME_EPS + 0.5))


# The saved form of the keys a layer covers (review fix: the older [frame, owner, 17 fields] list cost about 135
# bytes a key and a full JSON parse on every call). One column per field: a single JSON value when every key
# shares it, else a typed array in base64 ("f" float32 when that loses nothing, as Blender keeps keys, "d" float64
# otherwise, "b" small ints, "B" booleans). Frames as runs when they round-trip exactly.
_PACK_KINDS = [kind for _name, width, kind in FIELDS for _ in range(width)]


def _b64(typecode, values):
    import base64
    import sys
    packed = array.array(typecode, values)
    if sys.byteorder != "little":
        packed.byteswap()
    return typecode + ":" + base64.b64encode(packed.tobytes()).decode("ascii")


def _unb64(text):
    import base64
    import sys
    typecode, body = text.split(":", 1)
    packed = array.array(typecode)
    packed.frombytes(base64.b64decode(body))
    if sys.byteorder != "little":
        packed.byteswap()
    return packed.tolist()


def _same_values(left, right):
    """left == right as float64 with the sign of zero too: Python says -0.0 == 0.0, but Blender keeps the sign in a
    key's fields and keyops.fingerprint sees it, so a column of 0.0 and -0.0 must not come back as one of them
    (Q-06). Compares the bytes: a column of a million keys costs no Python call per key (S1-02 K1c, K1e)."""
    return len(left) == len(right) and array.array("d", left).tobytes() == array.array("d", right).tobytes()


def _pack_column(values, kind):
    first = values[0]
    if kind == "f" and first == 0.0:
        same = array.array("d", values).tobytes() == array.array("d", [first]).tobytes() * len(values)
    else:
        same = all(value == first for value in values)
    if same:
        return first
    if kind == "b":
        return _b64("B", [1 if value else 0 for value in values])
    if kind == "i":
        typecode = "b" if all(-128 <= value <= 127 for value in values) else "i"
        return _b64(typecode, values)
    narrow = array.array("f", values)
    return _b64("f", values) if list(narrow) == list(values) else _b64("d", values)


def _unpack_column(column, count, kind):
    if isinstance(column, str):
        values = _unb64(column)
        if kind == "b":
            return [bool(value) for value in values]
        return values
    return [column] * count


def _pack_displaced(items):
    """[(q, (owner, record | None)), ...] rising -> the packed dict saved in the ledger."""
    frames = [q for q, _layer in items]
    runs = encode_runs(frames)
    packed = {"n": len(items)}
    packed["q"] = runs if _same_values(decode_runs(runs), frames) else _b64("d", frames)
    owners = sorted({who for _q_, (who, _record) in items})
    packed["w"] = owners
    if len(owners) > 1:
        index = {who: spot for spot, who in enumerate(owners)}
        packed["wi"] = _b64("H", [index[who] for _q_, (who, _record) in items])
    rows = [record for _q_, (_who, record) in items if record is not None]
    if len(rows) != len(items):
        packed["r"] = _b64("B", [0 if record is None else 1 for _q_, (_who, record) in items])
    if rows:
        if _same_values([row[0] for row in rows], [q for q, (_who, row) in items if row is not None]):
            columns = ["=q"]
        else:
            columns = [_pack_column([row[0] for row in rows], _PACK_KINDS[0])]
        columns += [_pack_column([row[spot] for row in rows], _PACK_KINDS[spot]) for spot in range(1, RECORD_SIZE)]
        packed["c"] = columns
    return packed


def _unpack_displaced(packed):
    """The packed dict -> [(q, (owner, record | None)), ...]."""
    count = packed["n"]
    frames = packed["q"]
    frames = _unb64(frames) if isinstance(frames, str) else decode_runs(frames)
    owners = packed["w"]
    who = [owners[spot] for spot in _unb64(packed["wi"])] if "wi" in packed else [owners[0]] * count
    has = _unb64(packed["r"]) if "r" in packed else [1] * count
    rows = sum(has)
    columns = []
    if rows:
        kept = [q for q, here in zip(frames, has) if here]
        for spot, column in enumerate(packed["c"]):
            if column == "=q":
                columns.append(kept)
            else:
                columns.append(_unpack_column(column, rows, _PACK_KINDS[spot]))
    records = iter(zip(*columns)) if rows else iter(())
    out = []
    for q, owner, here in zip(frames, who, has):
        out.append((_q(q), (owner, tuple(next(records)) if here else None)))
    return out


def _legacy_dump(ledger):
    """The older saved form (before the review fix), for the tests that check it still loads."""
    curves = []
    for (path, index), owners in sorted(ledger.curves.items()):
        kept = {}
        for feature, owner in sorted(owners.items()):
            if owner.empty():
                continue
            kept[feature] = {"runs": owner.frames.runs, "created": owner.created,
                             "displaced": [[q, who, list(record) if record is not None else None]
                                           for q, (who, record) in sorted(owner.displaced.items())]}
        if kept:
            curves.append({"path": path, "index": index, "owners": kept})
    return {"curves": curves}


class _Owner:
    """One feature's record on one curve.

    Think of each frame as a stack of layers, the user's key at the bottom and the newest write on top. A layer
    is a key, or a "hole" (a frame a displace window emptied). `frames` are the frames where this feature's
    layer is on top. `displaced[q(frame)] = (owner, record)` is the layer right beneath this feature's layer at
    that frame, whether this layer is on top or buried: owner is a feature name or USER, record is the key's
    full record, or None when that layer is a hole. Change `displaced` only through put()/drop()/pop_beneath(),
    which keep the FRAME_EPS lookup index in step.

    One frame at a time, `frames` changes through has()/add_frame()/drop_frame(): they note the change and the
    FrameSet is rebuilt once, the next time `frames` is read. A write over (or a clear off) another feature's 900
    keys used to rebuild that feature's whole FrameSet for every frame, O(n^2) per curve (review: 17.6 s for 12
    curves x 900 frames)."""

    __slots__ = ("_frames", "_add", "_drop", "created", "_displaced", "_ticks", "_packed")

    def __init__(self, frames=None, created=False, displaced=None, packed=None):
        self._frames = frames if frames is not None else FrameSet()
        self._add = {}       # tick -> {q, ...}: frames joined since the last rebuild
        self._drop = set()   # members of _frames that left since the last rebuild
        self.created = bool(created)
        self._displaced = {}  # q(frame) -> (owner, record | None)
        self._ticks = {}     # frame / FRAME_EPS rounded -> {q, ...}: finds a frame within FRAME_EPS in O(1)
        self._packed = packed if packed and packed.get("n") else None   # the saved form, read on first use
        for q, layer in (displaced or {}).items():
            self.put(q, layer)

    @property
    def displaced(self):
        if self._packed is not None:
            packed, self._packed = self._packed, None
            for q, layer in _unpack_displaced(packed):
                self._displaced[q] = layer
                self._ticks.setdefault(_tick(q), set()).add(q)
        return self._displaced

    def displaced_count(self):
        return self._packed["n"] if self._packed is not None else len(self._displaced)

    def covers(self, feature):
        """True when a layer of `feature` lies right beneath this one somewhere."""
        if self._packed is not None:
            return feature in self._packed["w"]
        return any(who == feature for who, _record in self._displaced.values())

    @property
    def frames(self):
        if self._add or self._drop:
            kept = self._frames.frames()
            if self._drop:
                kept = [frame for frame in kept if frame not in self._drop]
            self._frames = FrameSet.of(kept + [q for bucket in self._add.values() for q in bucket])
            self._add, self._drop = {}, set()
        return self._frames

    @frames.setter
    def frames(self, value):
        self._frames = value
        self._add, self._drop = {}, set()

    def _added(self, frame):
        tick = _tick(frame)
        for near in (tick - 1, tick, tick + 1):
            for q in self._add.get(near, ()):
                if abs(q - frame) <= FRAME_EPS:
                    return q
        return None

    def has(self, frame):
        """`frame in self.frames`, without rebuilding the set."""
        if self._add and self._added(frame) is not None:
            return True
        member = self._frames.nearest(frame)
        return member is not None and member not in self._drop

    def add_frame(self, frame):
        if self.has(frame):
            return
        member = self._frames.nearest(frame)
        if member is not None:   # it left earlier in this pass and comes back
            self._drop.discard(member)
            return
        q = _q(frame)
        self._add.setdefault(_tick(q), set()).add(q)

    def drop_frame(self, frame):
        q = self._added(frame) if self._add else None
        if q is not None:
            bucket = self._add[_tick(q)]
            bucket.discard(q)
            if not bucket:
                del self._add[_tick(q)]
            return
        member = self._frames.nearest(frame)
        if member is not None:
            self._drop.add(member)

    def empty(self):
        return not self.frames and not self.displaced_count()

    def _find(self, frame):
        q = _q(frame)
        if q in self.displaced:
            return q
        tick = _tick(frame)
        for near in (tick - 1, tick, tick + 1):
            for key in self._ticks.get(near, ()):
                if abs(key - frame) <= FRAME_EPS:
                    return key
        return None

    def beneath(self, frame):
        """(owner, record | None) right beneath this feature's layer at `frame`, or None."""
        key = self._find(frame)
        return self.displaced[key] if key is not None else None

    def put(self, frame, layer):
        """Record `layer` beneath this feature's layer at `frame` (replacing what was recorded there)."""
        self.pop_beneath(frame)
        q = _q(frame)
        self.displaced[q] = layer
        self._ticks.setdefault(_tick(q), set()).add(q)

    def drop(self, q):
        """Forget the record stored under key `q` (a key of `displaced`); returns it."""
        layer = self.displaced.pop(q)
        bucket = self._ticks.get(_tick(q))
        if bucket is not None:
            bucket.discard(q)
            if not bucket:
                del self._ticks[_tick(q)]
        return layer

    def pop_beneath(self, frame):
        key = self._find(frame)
        return self.drop(key) if key is not None else None


class Ledger:
    """What each feature wrote on each curve of one slot. Pure Python; saved as JSON on the action."""

    def __init__(self):
        self.curves = {}  # (data_path, index) -> {feature: _Owner}

    @classmethod
    def load(cls, data):
        """From a dumped section. Both forms load: "d" (packed columns, read on first use) and the older
        "displaced" list of [frame, owner, record]."""
        ledger = cls()
        for curve in (data or {}).get("curves", []):
            key = (curve["path"], int(curve["index"]))
            owners = {}
            for feature, record in curve.get("owners", {}).items():
                displaced = {_q(frame): (who, tuple(row) if row is not None else None)
                             for frame, who, row in record.get("displaced", [])}
                owners[feature] = _Owner(FrameSet(record.get("runs", [])), record.get("created", False), displaced,
                                         packed=record.get("d"))
            if owners:
                ledger.curves[key] = owners
        return ledger

    def dump(self):
        curves = []
        for (path, index), owners in sorted(self.curves.items()):
            kept = {}
            for feature, owner in sorted(owners.items()):
                if owner.empty():
                    continue
                entry = {"runs": owner.frames.runs, "created": owner.created}
                if owner._packed is not None:
                    entry["d"] = owner._packed      # never read: saved as it came
                elif owner._displaced:
                    entry["d"] = _pack_displaced(sorted(owner._displaced.items()))
                kept[feature] = entry
            if kept:
                curves.append({"path": path, "index": index, "owners": kept})
        return {"curves": curves}

    def copy(self):
        return Ledger.load(json.loads(json.dumps(self.dump())))

    def owners(self, key):
        return self.curves.get(key, {})

    def get(self, key, feature):
        return self.curves.get(key, {}).get(feature)

    def ensure(self, key, feature):
        return self.curves.setdefault(key, {}).setdefault(feature, _Owner())

    def owner_of(self, key, frame):
        """The feature whose layer is on top at `frame` on curve `key`, or None."""
        for feature, owner in self.curves.get(key, {}).items():
            if owner.has(frame):
                return feature
        return None

    def above(self, key, feature, frame):
        """The feature whose layer lies right above `feature`'s layer at `frame`, or None."""
        for name, owner in self.curves.get(key, {}).items():
            if name != feature:
                hit = owner.beneath(frame)
                if hit is not None and hit[0] == feature:
                    return name
        return None

    def features(self):
        return sorted({feature for owners in self.curves.values() for feature, owner in owners.items()
                       if not owner.empty()})

    def keys_of(self, feature):
        """Curves where `feature` owns frames, or where its keys lie beneath another feature's keys."""
        return [key for key, owners in self.curves.items()
                if feature in owners or any(owner.covers(feature) for owner in owners.values())]

    def tidy(self, key):
        """Drop empty records on curve `key`; returns True when a dropped record had created the curve."""
        owners = self.curves.get(key)
        if not owners:
            self.curves.pop(key, None)
            return False
        orphaned = False
        for feature in [f for f, owner in owners.items() if owner.empty()]:
            if owners.pop(feature).created:
                heir = next(iter(owners.values()), None)
                if heir is not None:
                    heir.created = True
                else:
                    orphaned = True
        if not owners:
            del self.curves[key]
        return orphaned

    def created_by_ledger(self, key):
        return any(owner.created for owner in self.curves.get(key, {}).values())

    def forget(self, feature):
        dropped = 0
        for key in list(self.curves):
            if self.curves[key].pop(feature, None) is not None:
                dropped += 1
            for owner in self.curves[key].values():
                if owner.covers(feature):   # its keys under another feature's become the user's keys there
                    for q, (who, record) in list(owner.displaced.items()):
                        if who == feature:
                            owner.put(q, (USER, record))
            if not self.curves[key]:
                del self.curves[key]
        return dropped

    def merge_range(self, saved, lo, hi):
        """This ledger with frames in [lo, hi] taken from `saved` and the rest kept (snapshot restore)."""
        merged = Ledger()
        for key in set(self.curves) | set(saved.curves):
            for feature in set(self.owners(key)) | set(saved.owners(key)):
                now, then = self.get(key, feature), saved.get(key, feature)
                frames = FrameSet()
                displaced = {}
                if now is not None:
                    frames = now.frames.split(lo, hi)[1]
                    displaced.update({q: d for q, d in now.displaced.items() if not _inside(q, lo, hi)})
                if then is not None:
                    frames = frames.union(then.frames.split(lo, hi)[0])
                    displaced.update({q: d for q, d in then.displaced.items() if _inside(q, lo, hi)})
                created = bool((now is not None and now.created) or (then is not None and then.created))
                owner = _Owner(frames, created, displaced)
                if not owner.empty():
                    merged.curves.setdefault(key, {})[feature] = owner
        return merged


# ------------------------------------------------------------------------------- planning (pure Python)

class _Block:
    """New keys for one curve: frames rising, values, and the key settings shared by the block."""

    __slots__ = ("frames", "values", "attrs")

    def __init__(self, frames, values, attrs):
        self.frames, self.values, self.attrs = frames, values, attrs

    @property
    def count(self):
        return len(self.frames)

    def rows(self):
        for index, frame in enumerate(self.frames):
            yield float(frame), float(self.values[index])


class _Plan:
    """Every change to one F-curve in one pass, decided against `io`, then applied by io.commit(plan).

    The ledger is changed while planning; io is only read (io.frames, match, match_set, between, record,
    encode, exists) until commit. A plan holds at most one write, optionally after a clear."""

    def __init__(self, ledger, key, io):
        self.ledger, self.key, self.io = ledger, key, io
        self.base = io.frames()
        self.extra = {}     # q(frame) -> record: keys put back
        self._extra_ticks = {}   # tick -> {q, ...}: finds a put-back key within FRAME_EPS in O(1)
        self.blocks = []
        self.created_here = not io.exists
        self.delete_if_empty = False
        self.removed = self.restored = self.displaced = self.written = 0

    # -- keys put back
    def _put_extra(self, frame, record):
        q = _q(frame)
        self.extra[q] = record
        self._extra_ticks.setdefault(_tick(q), set()).add(q)

    def _pop_extra(self, q):
        record = self.extra.pop(q)
        bucket = self._extra_ticks.get(_tick(q))
        if bucket is not None:
            bucket.discard(q)
            if not bucket:
                del self._extra_ticks[_tick(q)]
        return record

    def _extra_at(self, frame):
        q = _q(frame)
        if q in self.extra:
            return q
        tick = _tick(frame)
        for near in (tick - 1, tick, tick + 1):
            for key in self._extra_ticks.get(near, ()):
                if abs(key - frame) <= FRAME_EPS:
                    return key
        return None

    # -- the curve as it is while planning
    def _visible(self, frame):
        """("base", pos) or ("extra", q) for the key the curve would show at `frame` now, or None."""
        _indices, positions = self.io.match([frame])
        if len(positions):
            return ("base", int(positions[0]))
        if self.extra:
            key = self._extra_at(frame)
            if key is not None:
                return ("extra", key)
        return None

    def _take(self, source):
        """Remove the key at `source` from the curve; returns its full record."""
        kind, where = source
        if kind == "base":
            self.io.remove([where])
            return self.io.record(where)
        return self._pop_extra(where)

    # -- the layer stack at one frame
    def _unlink(self, feature, frame):
        """Take `feature`'s buried layer out of the stack at `frame`: the layer above gets what lay beneath."""
        mine = self.ledger.get(self.key, feature)
        below = mine.pop_beneath(frame) if mine is not None else None
        above = self.ledger.above(self.key, feature, frame)
        if above is not None:
            owner = self.ledger.get(self.key, above)
            owner.pop_beneath(frame)
            if below is not None:
                owner.put(frame, below)

    def _expose(self, frame, layer):
        """`layer` (owner, record | None) is on top again at the now empty `frame`."""
        who, record = layer
        if record is not None:
            self._put_extra(frame, record)
            self.restored += 1
        if who != USER:
            self.ledger.ensure(self.key, who).add_frame(frame)

    def _cover(self, feature, mine, frame):
        """Put `feature`'s new layer on top at `frame` (its key comes with the block, or none: a hole)."""
        source = self._visible(frame)
        top = self.ledger.owner_of(self.key, frame)
        if feature is None:
            # An unowned write replaces the key for good, like keyframe_insert: every layer there is forgotten.
            if source is not None:
                self._take(source)
            for owner in self.ledger.owners(self.key).values():
                if owner.has(frame):
                    owner.drop_frame(frame)
                owner.pop_beneath(frame)
            return
        if top == feature:
            if source is not None:
                self._take(source)  # its own key (or one the user put on its frame): replaced
            return
        if mine.beneath(frame) is not None or self.ledger.above(self.key, feature, frame) is not None:
            self._unlink(feature, frame)  # an older layer of its own, buried: each feature once per stack
        if top is not None:
            record = self._take(source) if source is not None else None  # None: the top layer was a hole
            self.ledger.get(self.key, top).drop_frame(frame)
            mine.put(frame, (top, record))
            self.displaced += 1
        elif source is not None:
            mine.put(frame, (USER, self._take(source)))
            self.displaced += 1

    # -- operations
    def clear(self, feature, lo=None, hi=None):
        """Take `feature`'s layers out of every stack in [lo, hi]: its keys go, what they covered returns."""
        mine = self.ledger.get(self.key, feature)
        if mine is not None:
            on_top = mine.frames.split(lo, hi)[0]
            hits = self.io.match_set(on_top)
            self.io.remove(hits)
            self.removed += len(hits)
            for q in [q for q in self.extra if q in on_top]:
                self._pop_extra(q)
                self.removed += 1
            for q in sorted(q for q in mine.displaced if _inside(q, lo, hi)):
                layer = mine.drop(q)
                if q in on_top:
                    self._expose(q, layer)
                    continue
                above = self.ledger.above(self.key, feature, q)
                if above is not None:  # buried: the layer above now lies on what was beneath
                    owner = self.ledger.get(self.key, above)
                    owner.put(q, layer)
            mine.frames = mine.frames.split(lo, hi)[1]
        for name, owner in list(self.ledger.owners(self.key).items()):
            if name != feature:
                for q in [q for q, (who, _record) in owner.displaced.items()
                          if who == feature and _inside(q, lo, hi)]:
                    owner.drop(q)  # a buried layer of `feature` with nothing beneath it
        if self.ledger.tidy(self.key):
            self.delete_if_empty = True

    def write(self, feature, frames, values, attrs, displace=None):
        """Add keys owned by `feature` (None = nobody) on top of every stack at `frames`.

        displace=(lo, hi): every other key in [lo, hi] is moved out of the way too (that frame becomes this
        feature's hole), so the range shows only the new keys. Session.write clears this feature's older
        layers in the range first."""
        if self.blocks:
            raise RuntimeError("keyops: one write per curve pass")
        mine = None
        if feature is not None:
            mine = self.ledger.ensure(self.key, feature)
            if self.created_here or self.delete_if_empty:
                # delete_if_empty: this pass's clear emptied the record that had made the curve (an Update over
                # its own keys). The writer made it then, so Clear still removes it once it is empty.
                mine.created = True
                self.delete_if_empty = False
        count = len(frames)
        look = set(int(index) for index in self.io.match(frames)[0])
        owners = self.ledger.owners(self.key)
        if count:
            first, last = float(frames[0]), float(frames[-1])
            spans = [owner for owner in owners.values()
                     if owner.displaced_count() or (owner.frames and owner.frames.last >= first - FRAME_EPS
                                            and owner.frames.first <= last + FRAME_EPS)]
            if spans or self.extra:
                for index in range(count):
                    if index in look:
                        continue
                    frame = float(frames[index])
                    # not in `look`: no live key of the curve at this frame, so only a put-back key can be there
                    if (self.extra and self._extra_at(frame) is not None) or any(
                            owner.has(frame) or owner.beneath(frame) is not None for owner in spans):
                        look.add(index)
        for index in sorted(look):
            self._cover(feature, mine, float(frames[index]))
        holes = []
        if displace is not None and feature is not None:
            lo, hi = displace
            written = FrameSet.of(float(frame) for frame in frames)
            candidates = [float(self.base[pos]) for pos in self.io.between(lo, hi)]
            candidates += [float(q) for q in self.extra if _inside(q, lo, hi)]
            for name, owner in owners.items():
                if name != feature:
                    candidates += owner.frames.within(lo, hi)
            for frame in sorted({_q(frame) for frame in candidates}):
                if frame not in written:
                    self._cover(feature, mine, frame)
                    holes.append(frame)
        if mine is not None:
            mine.frames = mine.frames.union(self.io.encode(frames))
            if holes:
                mine.frames = mine.frames.union(holes)
        self.blocks.append(_Block(frames, values, attrs))
        self.written += count
        self.ledger.tidy(self.key)  # a record emptied by this write passes "created" on

    def _bottom(self, frame):
        """(feature whose layer is the lowest at `frame`, what lies beneath it) or (None, None) for an empty stack."""
        name = self.ledger.owner_of(self.key, frame)
        if name is None:
            return None, None
        seen = set()
        while name not in seen:
            seen.add(name)
            layer = self.ledger.get(self.key, name).beneath(frame)
            if layer is None or layer[0] == USER:
                return name, layer
            name = layer[0]
        raise KeyOpsError("Animate's record of its keys on %r loops at frame %g" % (self.key[0], frame))

    def mend(self, frames, change):
        """Edit the user's keys that lie beneath features' layers (out of sight) at `frames`.

        change(frame, record) -> None (leave it) or (new frame, new record). The key then lies at the new frame
        in the same way: beneath the lowest layer there, or on the curve when no feature has a layer there.
        Every key's place is decided first (keys may move into frames other moved keys leave); a key whose new
        frame holds a key of the user's stays where it was. Returns ([frames changed], [frames not found]), as
        given."""
        moves, missing = [], []
        for frame in frames:
            name, layer = self._bottom(frame)
            if layer is None or layer[1] is None:
                missing.append(frame)
                continue
            new = change(float(frame), layer[1])
            if new is not None:
                moves.append((float(frame), name, layer[1], float(new[0]), tuple(new[1])))
        if not moves:
            return [], missing
        leaving = {_tick(frame) for frame, _name, _record, _new_frame, _new_record in moves}
        taken, vacated = set(), set()

        def free(frame):
            tick = _tick(frame)
            if tick in taken:
                return False
            if tick in vacated:
                return True
            if tick in leaving:
                return False   # a moving key not decided yet: it may stay
            name, below = self._bottom(frame)
            return below is None if name is not None else self._visible(frame) is None

        # keys moving earlier go first from the earliest, keys moving later from the latest, so a key that leaves
        # a frame is decided before the key that wants that frame
        order = sorted((m for m in moves if m[3] < m[0]), key=lambda m: m[0]) + \
            sorted((m for m in moves if m[3] >= m[0]), key=lambda m: -m[0])
        places = []
        for frame, name, _record, new_frame, new_record in order:
            if abs(new_frame - frame) <= FRAME_EPS or free(new_frame):
                places.append((frame, name, new_frame, new_record))
                taken.add(_tick(new_frame))
                if abs(new_frame - frame) > FRAME_EPS:
                    vacated.add(_tick(frame))
            else:
                taken.add(_tick(frame))   # stays: nothing else may land on it
        for frame, name, _new_frame, _new_record in places:
            self.ledger.get(self.key, name).pop_beneath(frame)
        for _frame, _name, new_frame, new_record in places:
            below_name, _below = self._bottom(new_frame)
            if below_name is not None:
                self.ledger.get(self.key, below_name).put(new_frame, (USER, new_record))
            else:
                self._put_extra(new_frame, new_record)
                self.restored += 1
        return [frame for frame, _name, _new_frame, _new_record in places], missing

    def claim(self, feature, frames):
        """Record existing keys at `frames` as written by `feature` (older code wrote them directly)."""
        present = [float(self.base[pos]) for pos in self.io.match(frames)[1]]
        if not present:
            return 0
        mine = self.ledger.ensure(self.key, feature)
        for frame in present:
            top = self.ledger.owner_of(self.key, frame)
            if top == feature:
                continue
            if mine.beneath(frame) is not None or self.ledger.above(self.key, feature, frame) is not None:
                self._unlink(feature, frame)
            if top is not None:  # older code replaced that feature's key: its layer is gone
                held = self.ledger.get(self.key, top)
                held.drop_frame(frame)
                below = held.pop_beneath(frame)
                if below is not None:
                    mine.put(frame, below)
        mine.frames = mine.frames.union(present)
        self.ledger.tidy(self.key)
        return len(present)


class MemoryCurve:
    """An F-curve stand-in for the unit tests and dry runs: {q(frame): record}. Same interface as the Blender IO:

    frames() sorted frames (starts a pass), match(frames) -> (indices, positions) of live keys within FRAME_EPS,
    match_set(FrameSet) -> positions, between(lo, hi) -> positions, remove(positions), record(pos),
    encode(frames) -> FrameSet, exists, commit(plan)."""

    def __init__(self, records=(), exists=None):
        self.keys = {_q(record[0]): tuple(record) for record in records}
        self.exists = bool(self.keys) if exists is None else exists
        self._sorted = None
        self._gone = set()

    @staticmethod
    def new_record(frame, value, attrs=None):
        attrs = attrs or {}
        return (float(frame), float(value), float(frame) - 1.0, float(value), float(frame) + 1.0, float(value),
                KEY_BACK, KEY_AMPLITUDE, KEY_PERIOD, attrs.get("interpolation", 2), attrs.get("handle_type", 4),
                attrs.get("handle_type", 4), 0, 0, True, True, True)

    def frames(self):
        self._sorted = sorted(self.keys)
        self._gone = set()
        return list(self._sorted)

    def match(self, frames):
        base = self._sorted if self._sorted is not None else self.frames()
        indices, positions, seen = [], [], set()   # a set: `in positions` made a long preview_clear O(k^2)
        for index, frame in enumerate(frames):
            spot = bisect.bisect_left(base, float(frame) - FRAME_EPS)
            if (spot < len(base) and abs(base[spot] - float(frame)) <= FRAME_EPS and spot not in self._gone
                    and spot not in seen):
                indices.append(index)
                positions.append(spot)
                seen.add(spot)
        return indices, positions

    def match_set(self, frame_set):
        return self.match(frame_set.frames())[1]

    def between(self, lo, hi):
        base = self._sorted if self._sorted is not None else self.frames()
        first = 0 if lo is None else bisect.bisect_left(base, float(lo) - FRAME_EPS)
        last = len(base) if hi is None else bisect.bisect_right(base, float(hi) + FRAME_EPS)
        return [pos for pos in range(first, last) if pos not in self._gone]

    def remove(self, positions):
        self._gone.update(int(pos) for pos in positions)

    def record(self, pos):
        return self.keys[self._sorted[pos]]

    def encode(self, frames):
        return FrameSet.of(frames)

    def commit(self, plan):
        kept = {q: self.keys[q] for pos, q in enumerate(self._sorted or []) if pos not in self._gone}
        for record in plan.extra.values():
            kept[_q(record[0])] = tuple(record)
        for block in plan.blocks:
            for frame, value in block.rows():
                kept[_q(frame)] = self.new_record(frame, value, block.attrs)
        self.keys = kept
        self._sorted = None
        self._gone = set()
        if not kept and plan.delete_if_empty:
            self.exists = False
            return {"deleted": True}
        if kept:
            self.exists = True
        return {"deleted": False}


class _Session:
    """One ledger and many curves: the shared engine behind Writer, clear_owned and claim.

    open_io(key, for_write) -> io or None (None: the curve does not exist and nothing will be written)."""

    def __init__(self, ledger, open_io):
        self.ledger, self.open_io = ledger, open_io
        self.stats = collections.Counter()
        self.orphaned = set()   # curve keys whose maker's record a pass emptied while keys stayed

    def _run(self, key, steps, for_write):
        io = self.open_io(key, for_write)
        if io is None:
            self.ledger.curves.pop(key, None)  # the curve is gone (deleted by hand): no key of it is left
            return None
        plan = _Plan(self.ledger, key, io)
        if key in self.orphaned:
            # An earlier pass of this session (Writer replace=True) emptied the record that had made this curve:
            # the next writer inherits it, so Clear still removes the curve once it is empty.
            plan.delete_if_empty = True
        for step in steps:
            step(plan)
        result = io.commit(plan) or {}
        if plan.delete_if_empty and not result.get("deleted"):
            self.orphaned.add(key)
        else:
            self.orphaned.discard(key)
        self.stats["removed"] += plan.removed
        self.stats["restored"] += plan.restored
        self.stats["displaced"] += plan.displaced
        self.stats["keys"] += plan.written
        if plan.blocks:
            self.stats["curves"] += 1
        if result.get("deleted"):
            self.stats["curves_removed"] += 1
            self.ledger.curves.pop(key, None)
        return plan

    def clear(self, feature, lo=None, hi=None, test=None):
        for key in sorted(self.ledger.keys_of(feature)):
            if test is not None and not test(key[0]):
                continue
            self._run(key, [lambda plan: plan.clear(feature, lo, hi)], for_write=False)

    def write(self, key, feature, frames, values, attrs, displace=None):
        if isinstance(frames, (list, tuple)):
            _check_samples(frames, values)  # the Blender path checks its numpy arrays in _samples()
        steps = []
        if displace is not None and feature is not None:
            steps.append(lambda plan: plan.clear(feature, displace[0], displace[1]))
        steps.append(lambda plan: plan.write(feature, frames, values, attrs, displace))
        self._run(key, steps, for_write=True)

    def claim(self, key, feature, frames):
        counted = []
        self._run(key, [lambda plan: counted.append(plan.claim(feature, frames))], for_write=False)
        return counted[0] if counted else 0


def _check_samples(frames, values):
    if len(frames) != len(values):
        raise ValueError("%d frames but %d values" % (len(frames), len(values)))
    previous = None
    for frame, value in zip(frames, values):
        frame, value = float(frame), float(value)
        if not (math.isfinite(frame) and math.isfinite(value)):
            raise ValueError("Frames and values must be finite numbers")
        if previous is not None and frame - previous <= 2 * FRAME_EPS:
            raise ValueError("Frames must rise (at least %.2f apart): %r after %r" % (2 * FRAME_EPS, frame,
                                                                                    previous))
        previous = frame


# ------------------------------------------------------------------------------------- Blender: curves

def _np():
    import numpy
    return numpy


def _bpy():
    import bpy
    return bpy


def _slot_for(owner, animation, action):
    """The slot `owner` should animate from `action`: its last one, one named after it, or a new one."""
    wanted = {animation.last_slot_identifier} if animation.last_slot_identifier else set()
    for slot in animation.action_suitable_slots:
        users = list(slot.users())
        free = not users or all(user == owner for user in users)
        if free and (slot.identifier in wanted or slot.name_display == owner.name):
            return slot
    return action.slots.new(id_type=owner.id_type, name=owner.name)


def _bag_for(action, slot):
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag is not None:
                return bag
    return None


def channelbag(owner, ensure=False):
    """The channelbag of the action slot `owner` uses, or None. ensure=True creates what is missing."""
    animation = getattr(owner, "animation_data", None)
    if animation is None:
        if not ensure:
            return None
        animation = owner.animation_data_create()
    action = animation.action
    if action is None:
        if not ensure:
            return None
        action = _bpy().data.actions.new(owner.name + "Action")
        animation.action = action
    slot = animation.action_slot
    if slot is None:
        if not ensure:
            return None
        slot = _slot_for(owner, animation, action)
        animation.action_slot = slot
    bag = _bag_for(action, slot)
    if bag is None and ensure:
        _editable(action)
        layer = action.layers[0] if len(action.layers) else action.layers.new("Layer")
        strip = layer.strips[0] if len(layer.strips) else layer.strips.new(type="KEYFRAME")
        bag = strip.channelbag(slot, ensure=True)
    return bag


def _editable(action):
    if action is not None and not action.is_editable:
        raise KeyOpsError("The action %r comes from a linked file and cannot be changed here. "
                          "Make it local first (Object > Library Override or Make Local)." % action.name)


def fcurves(owner):
    """F-curves of the action slot animating `owner`; other slots of a shared action are left out."""
    bag = channelbag(owner)
    return list(bag.fcurves) if bag is not None else []


def find_fcurve(owner, data_path, index=0):
    bag = channelbag(owner)
    return bag.fcurves.find(data_path, index=index) if bag is not None else None


def _remove_curve(bag, curve):
    """Remove `curve`; its group goes too once empty (Blender 5.2 already does that itself)."""
    name = curve.group.name if curve.group is not None else None
    bag.fcurves.remove(curve)
    group = bag.groups.get(name) if name is not None else None
    if group is not None and not len(group.channels):
        bag.groups.remove(group)


def remove_fcurves(owner, test):
    """Remove the owner's F-curves for which test(curve) is true (and their ledger records). Returns how many."""
    bag = channelbag(owner)
    if bag is None:
        return 0
    doomed = [curve for curve in bag.fcurves if test(curve)]
    if not doomed:
        return 0
    action, slot = owner.animation_data.action, owner.animation_data.action_slot
    _editable(action)
    ledger = _load(action, slot)
    for curve in doomed:
        ledger.curves.pop((curve.data_path, curve.array_index), None)
        _remove_curve(bag, curve)
    _save(action, slot, ledger)
    return len(doomed)


# ------------------------------------------------------------------------------- Blender: key tables

_ENUM_CODES = {}


def _enum_code(field, name):
    code = _ENUM_CODES.get((field, name))
    if code is None:
        code = _bpy().types.Keyframe.bl_rna.properties[field].enum_items[name].value
        _ENUM_CODES[(field, name)] = code
    return code


def _key_settings(interpolation, handle_type):
    """Interpolation and handle codes for new keys: the caller's, else what keyframe_insert gives from Python.
    That is BEZIER with AUTO_CLAMPED handles whatever the preferences say (measured in Blender 5.2, test K2c);
    Animate's features always keyed through Python, so their keys keep looking the same."""
    return {"interpolation": _enum_code("interpolation", interpolation or DEFAULT_INTERPOLATION),
            "handle_type": _enum_code("handle_left_type", handle_type or DEFAULT_HANDLE)}


def _dtype(kind):
    np = _np()
    return {"f": np.float32, "i": np.int32, "b": np.bool_}[kind]


def _read_table(points):
    """Every field of every key of `points`, in stored order: {field: array (n, width)}."""
    np = _np()
    count = len(points)
    table = {}
    for name, width, kind in FIELDS:
        data = np.empty(count * width, dtype=_dtype(kind))
        if count:
            points.foreach_get(name, data)
        table[name] = data.reshape(count, width)
    return table


def _write_table(points, table, start, fields):
    """Set `fields` of keys start.. from `table` (rows for those keys); keys before `start` keep their values."""
    np = _np()
    total = len(points)
    for name in fields:
        _offset, width, kind = _COLUMNS[name]
        rows = np.ascontiguousarray(table[name], dtype=_dtype(kind)).reshape(-1)
        if start:
            data = np.empty(total * width, dtype=_dtype(kind))
            points.foreach_get(name, data)
            data[start * width:] = rows
            rows = data
        points.foreach_set(name, rows)


def _add_defaults(points, first_new):
    """What points.add() put in the new key at `first_new` (read per curve: it may follow preferences)."""
    point = points[first_new]
    return {"back": point.back, "amplitude": point.amplitude, "period": point.period,
            "interpolation": _enum_code("interpolation", point.interpolation),
            "handle_left_type": _enum_code("handle_left_type", point.handle_left_type),
            "handle_right_type": _enum_code("handle_right_type", point.handle_right_type),
            "easing": _enum_code("easing", point.easing), "type": _enum_code("type", point.type),
            "select_control_point": point.select_control_point, "select_left_handle": point.select_left_handle,
            "select_right_handle": point.select_right_handle}


def _records_table(records):
    np = _np()
    rows = np.asarray(records, dtype=np.float64).reshape(-1, RECORD_SIZE)
    table = {}
    for name, (offset, width, kind) in _COLUMNS.items():
        column = rows[:, offset:offset + width]
        table[name] = column.astype(_dtype(kind)) if kind != "b" else column != 0.0
    return table


def _block_table(block):
    """A block of new keys as key fields, like keyframe_insert makes them (handles start one frame aside)."""
    np = _np()
    frames = np.asarray(block.frames, dtype=np.float64)
    values = np.asarray(block.values, dtype=np.float64)
    count = len(frames)
    handle = block.attrs.get("handle_type", 4)

    def full(value, kind):
        return np.full((count, 1), value, dtype=_dtype(kind))

    co = np.empty((count, 2), dtype=np.float32)
    co[:, 0], co[:, 1] = frames, values
    left, right = co.copy(), co.copy()
    left[:, 0] -= 1.0
    right[:, 0] += 1.0
    return {"co": co, "handle_left": left, "handle_right": right,
            "back": full(KEY_BACK, "f"), "amplitude": full(KEY_AMPLITUDE, "f"), "period": full(KEY_PERIOD, "f"),
            "interpolation": full(block.attrs.get("interpolation", 2), "i"),
            "handle_left_type": full(handle, "i"), "handle_right_type": full(handle, "i"),
            "easing": full(0, "i"), "type": full(0, "i"), "select_control_point": full(True, "b"),
            "select_left_handle": full(True, "b"), "select_right_handle": full(True, "b")}


def _concat(tables):
    """Tables joined and sorted by frame (update() sorts with a bubble sort, so keys must arrive in order)."""
    np = _np()
    tables = [table for table in tables if len(table["co"])]
    if not tables:
        return None
    if len(tables) == 1:
        frames = tables[0]["co"][:, 0]
        if len(frames) < 2 or bool((np.diff(frames) >= 0).all()):
            return tables[0]
    joined = {name: np.concatenate([table[name] for table in tables]) for name, _w, _k in FIELDS}
    order = np.argsort(joined["co"][:, 0], kind="stable")
    return {name: column[order] for name, column in joined.items()}


_FREE_HANDLES = (0, 3)  # FREE, ALIGNED: Blender keeps their positions, so they must be written


class _BlenderIO:
    """A Blender F-curve seen by _Plan: frames read once, records read only when needed, one write pass."""

    def __init__(self, bag, data_path, index, curve=None, group=None, color_mode=None):
        np = _np()
        self.bag, self.data_path, self.index = bag, data_path, index
        self.curve = curve if curve is not None else (bag.fcurves.find(data_path, index=index) if bag else None)
        self.group, self.color_mode = group, color_mode
        self.exists = self.curve is not None
        self._table = None
        if self.curve is not None and len(self.curve.keyframe_points):
            points = self.curve.keyframe_points
            co = np.empty(len(points) * 2, dtype=np.float32)
            points.foreach_get("co", co)
            frames = co[0::2].astype(np.float64)
            self.in_order = bool(len(frames) < 2 or (np.diff(frames) >= 0.0).all())
            self.order = np.arange(len(frames)) if self.in_order else np.argsort(frames, kind="stable")
            self.sorted_frames = frames if self.in_order else frames[self.order]
        else:
            self.order = np.empty(0, dtype=np.int64)
            self.sorted_frames = np.empty(0, dtype=np.float64)
            self.in_order = True
        self.gone = np.zeros(len(self.sorted_frames), dtype=bool)

    def frames(self):
        return self.sorted_frames

    def match(self, frames):
        """(indices into `frames`, positions of live keys) for frames within FRAME_EPS of a key, each key once."""
        np = _np()
        base = self.sorted_frames
        if not len(base) or not len(frames):
            empty = np.empty(0, dtype=np.int64)
            return empty, empty
        wanted = np.asarray(frames, dtype=np.float64)
        spot = np.searchsorted(base, wanted)
        left = np.clip(spot - 1, 0, len(base) - 1)
        right = np.clip(spot, 0, len(base) - 1)
        near_left = np.abs(base[left] - wanted)
        near_right = np.abs(base[right] - wanted)
        pos = np.where(near_right <= near_left, right, left)
        hit = np.minimum(near_left, near_right) <= FRAME_EPS
        indices = np.nonzero(hit)[0]
        positions = pos[hit]
        live = ~self.gone[positions]
        indices, positions = indices[live], positions[live]
        if len(positions) > 1 and not (np.diff(positions) > 0).all():
            _unique, first = np.unique(positions, return_index=True)
            first.sort()
            indices, positions = indices[first], positions[first]
        return indices, positions

    def match_set(self, frame_set):
        np = _np()
        if not frame_set.runs:
            return np.empty(0, dtype=np.int64)
        parts = [run[0] + run[2] * np.arange(_run_size(run), dtype=np.float64) for run in frame_set.runs]
        return self.match(np.concatenate(parts))[1]

    def between(self, lo, hi):
        np = _np()
        base = self.sorted_frames
        low = -np.inf if lo is None else lo - FRAME_EPS
        high = np.inf if hi is None else hi + FRAME_EPS
        return np.nonzero((base >= low) & (base <= high) & ~self.gone)[0].tolist()

    def remove(self, positions):
        np = _np()
        if len(positions):
            self.gone[np.asarray(positions, dtype=np.int64)] = True

    def _full(self):
        if self._table is None:
            self._table = _read_table(self.curve.keyframe_points)
        return self._table

    def record(self, pos):
        table = self._full()
        row = int(self.order[pos])
        out = []
        for name, _width, kind in FIELDS:
            values = table[name][row].tolist()
            out.extend(bool(v) if kind == "b" else (int(v) if kind == "i" else float(v)) for v in values)
        return tuple(out)

    def encode(self, frames):
        np = _np()
        values = np.round(np.asarray(frames, dtype=np.float64), 4)
        if len(values) > 1 and not (np.diff(values) > 0).all():
            values = np.unique(values)
        if len(values) > 2:
            steps = np.round(np.diff(values), 4)
            if steps[0] > 0 and (steps == steps[0]).all():
                return FrameSet([[float(values[0]), float(values[-1]), float(steps[0])]])
        return FrameSet.of(values.tolist())

    def _create(self):
        if self.group:
            curve = self.bag.fcurves.new(self.data_path, index=self.index, group_name=self.group)
        else:
            curve = self.bag.fcurves.new(self.data_path, index=self.index)
        if self.color_mode:
            curve.color_mode = self.color_mode
        return curve

    def commit(self, plan):
        np = _np()
        gone = np.nonzero(self.gone)[0]
        new_tables = []
        if plan.extra:
            new_tables.append(_records_table(list(plan.extra.values())))
        new_tables.extend(_block_table(block) for block in plan.blocks if block.count)
        new = _concat(new_tables)
        if self.curve is None:
            if new is None:
                return {"deleted": False}
            self.curve = self._create()
        points = self.curve.keyframe_points
        kept_count = len(self.sorted_frames) - len(gone)
        if new is None and kept_count == 0 and plan.delete_if_empty:
            _remove_curve(self.bag, self.curve)
            self.curve = None
            return {"deleted": True}
        if not len(gone) and new is None:
            return {"deleted": False}
        remaining = self.sorted_frames[~self.gone] if len(gone) else self.sorted_frames
        appends_in_order = (new is None or not len(remaining) or
                            float(new["co"][0, 0]) > float(remaining[-1]) + FRAME_EPS)
        if self.in_order and appends_in_order and len(gone) <= FAST_REMOVE_LIMIT:
            for row in sorted(self.order[gone].tolist(), reverse=True):
                points.remove(points[row], fast=True)
            if new is not None:
                self._append(points, new, kept_count, plan)
        elif kept_count == 0:
            points.clear()
            if new is not None:
                points.add(len(new["co"]))
                _write_table(points, new, 0, [name for name, _w, _k in FIELDS])
        else:
            table = self._full()
            keep = np.ones(len(self.sorted_frames), dtype=bool)
            keep[self.order[gone]] = False
            merged = _concat([{name: column[keep] for name, column in table.items()}] +
                             ([new] if new is not None else []))
            points.clear()
            points.add(len(merged["co"]))
            _write_table(points, merged, 0, [name for name, _w, _k in FIELDS])
        self.curve.update()
        return {"deleted": False}

    def _append(self, points, new, start, plan):
        np = _np()
        points.add(len(new["co"]))
        defaults = _add_defaults(points, start)
        fields = ["co"]
        has_records = bool(plan.extra)
        codes = np.unique(np.concatenate([new["handle_left_type"].ravel(), new["handle_right_type"].ravel()]))
        kept_handles = any(int(code) in _FREE_HANDLES for code in codes.tolist())
        for name, _width, kind in FIELDS[1:]:
            if has_records:
                fields.append(name)  # keys put back: every field exactly as it was
            elif name in ("handle_left", "handle_right"):
                if kept_handles:  # auto/vector handles are recomputed by update()
                    fields.append(name)
            elif kind == "f":
                if not bool((np.abs(new[name] - defaults[name]) <= 1e-6).all()):
                    fields.append(name)
            elif not bool((new[name] == defaults[name]).all()):
                fields.append(name)
        _write_table(points, new, start, fields)


def _samples(frames, values):
    """frames and values as float64 arrays, checked like _check_samples but without a Python loop per key."""
    np = _np()
    frames = np.asarray(frames, dtype=np.float64).reshape(-1)
    values = np.asarray(values, dtype=np.float64).reshape(-1)
    if len(frames) != len(values):
        raise ValueError("%d frames but %d values" % (len(frames), len(values)))
    if not (np.isfinite(frames).all() and np.isfinite(values).all()):
        raise ValueError("Frames and values must be finite numbers")
    if len(frames) > 1 and not (np.diff(frames) > 2 * FRAME_EPS).all():
        raise ValueError("Frames must rise, at least %.2f apart" % (2 * FRAME_EPS))
    return frames, values


def write_curve(curve, frames, values, *, interpolation=None, handle_type=None):
    """Bulk keys into any F-curve (no ledger): keys at the same frames are replaced, like keyframe_insert."""
    frames, values = _samples(frames, values)
    attrs = _key_settings(interpolation, handle_type)
    io = _BlenderIO(None, curve.data_path, curve.array_index, curve=curve)
    plan = _Plan(Ledger(), (curve.data_path, curve.array_index), io)
    plan.write(None, frames, values, attrs)
    io.commit(plan)
    return len(frames)


def remove_keys(curve, frames=None, frame_range=None):
    """Remove keys of `curve` at `frames` and/or inside `frame_range` (lo, hi); one update(). Returns how many."""
    io = _BlenderIO(None, curve.data_path, curve.array_index, curve=curve)
    plan = _Plan(Ledger(), (curve.data_path, curve.array_index), io)
    if frames is None and frame_range is None:
        io.remove(range(len(io.frames())))
    if frames is not None:
        io.remove(io.match(sorted(float(f) for f in frames))[1])
    if frame_range is not None:
        io.remove(io.between(*frame_range))
    removed = int(io.gone.sum())
    if removed:
        io.commit(plan)
    return removed


def _curve_bytes(curve, frame_range=None, selection=False):
    np = _np()
    table = _read_table(curve.keyframe_points)
    order = np.argsort(table["co"][:, 0], kind="stable")
    rows = order
    if frame_range is not None:
        lo, hi = frame_range
        frames = table["co"][order, 0]
        rows = order[(frames >= lo - FRAME_EPS) & (frames <= hi + FRAME_EPS)]
    parts = []
    for name, _width, _kind in FIELDS:
        if not selection and name.startswith("select"):
            continue
        parts.append(np.ascontiguousarray(table[name][rows]).tobytes())
    return b"".join(parts)


def curve_fingerprint(curve, frame_range=None, selection=False):
    """sha1 of every key field of `curve` (keys in frame_range only, when given)."""
    digest = hashlib.sha1()
    digest.update(_curve_bytes(curve, frame_range, selection))
    return digest.hexdigest()


def fingerprint(owner, paths=None, frame_range=None, selection=False):
    """sha1 over the owner's curves: path, index, group, extrapolation, mute and every key field."""
    test = _path_test(paths)
    digest = hashlib.sha1()
    curves = sorted(fcurves(owner), key=lambda c: (c.data_path, c.array_index))
    for curve in curves:
        if test is not None and not test(curve.data_path):
            continue
        header = "%s|%d|%s|%s|%s\n" % (curve.data_path, curve.array_index, curve.group.name if curve.group else "",
                                       curve.extrapolation, curve.mute)
        digest.update(header.encode("utf-8"))
        digest.update(_curve_bytes(curve, frame_range, selection))
    return digest.hexdigest()


# --------------------------------------------------------------------------------- Blender: the ledger

# The parsed ledger text per action: owned(), features(), preview_clear and every Writer read the same text again
# and again (review fix). Checked against the text itself (length and hash), so undo, a copied action or a file
# load never see a stale entry. Callers never change what is cached: Ledger.load builds its own records.
_PARSED = collections.OrderedDict()
_PARSED_SIZE = 16


def _cache_key(action):
    return getattr(action, "session_uid", None) or action.as_pointer()


def _parsed(action, text):
    key = _cache_key(action)
    sign = (len(text), hash(text))
    hit = _PARSED.get(key)
    if hit is not None and hit[0] == sign:
        _PARSED.move_to_end(key)
        return hit[1]
    try:
        data = json.loads(text)
    except ValueError as error:
        raise KeyOpsError("Animate's record of its keys on %r is damaged (%s). Nothing was changed, so no key is "
                          "lost; Copy Debug Info in About and send it to Kyoushvi." % (action.name, error)) from error
    if not isinstance(data, dict) or data.get("schema") not in _READS:
        raise KeyOpsError("Animate's record of its keys on %r was written by another version (schema %r). "
                          "Update Animate before changing these keys."
                          % (action.name, data.get("schema") if isinstance(data, dict) else None))
    _remember(key, sign, data)
    return data


def _remember(key, sign, data):
    _PARSED[key] = (sign, data)
    _PARSED.move_to_end(key)
    while len(_PARSED) > _PARSED_SIZE:
        _PARSED.popitem(last=False)


def _load(action, slot):
    text = action.get(LEDGER_KEY) if action is not None else None
    if not text:
        return Ledger()
    return Ledger.load(_parsed(action, text).get("slots", {}).get(str(slot.handle)))


def _save(action, slot, ledger):
    text = action.get(LEDGER_KEY)
    old = _parsed(action, text) if text else {"slots": {}}
    data = {"schema": SCHEMA, "slots": dict(old.get("slots", {}))}   # never change the cached dict
    section = ledger.dump()
    if section["curves"]:
        section["slot"] = slot.identifier
        data["slots"][str(slot.handle)] = section
    else:
        data["slots"].pop(str(slot.handle), None)
    if data["slots"]:
        new = json.dumps(data, separators=(",", ":"))
        if new != text:
            action[LEDGER_KEY] = new
        _remember(_cache_key(action), (len(new), hash(new)), data)
    elif LEDGER_KEY in action:
        del action[LEDGER_KEY]


def _target(owner):
    animation = getattr(owner, "animation_data", None)
    if animation is None or animation.action is None or animation.action_slot is None:
        return None, None
    return animation.action, animation.action_slot


def _group_for(owner, data_path, group):
    if group:
        return group
    name, _rest = split_bone_path(data_path)
    if name is not None:
        return name
    if data_path in TRANSFORM_PROPS or data_path == "delta_location":
        return OBJECT_GROUP
    return None


_RGB_SUBTYPES = frozenset(("TRANSLATION", "XYZ", "XYZ_LENGTH", "EULER", "COLOR", "COLOR_GAMMA", "COORDINATES"))


def _color_mode(owner, data_path):
    """The colour keyframe_insert gives a new curve: X/Y/Z red/green/blue for vectors, W/X/Y/Z for quaternions."""
    if not _bpy().context.preferences.edit.use_insertkey_xyz_to_rgb:
        return "AUTO_RAINBOW"
    name, rest = split_bone_path(data_path)
    if name is not None:
        pose = getattr(owner, "pose", None)
        bone = pose.bones.get(name) if pose is not None else None
        struct, prop_name = (bone, rest[1:]) if bone is not None and rest[:1] == "." else (None, None)
    elif "." not in data_path and "[" not in data_path:
        struct, prop_name = owner, data_path
    else:
        struct, prop_name = None, None
    prop = struct.bl_rna.properties.get(prop_name) if struct is not None else None
    if prop is None or getattr(prop, "array_length", 0) < 2:
        return "AUTO_RAINBOW"
    if prop.subtype == "QUATERNION":
        return "AUTO_YRGB"
    return "AUTO_RGB" if prop.subtype in _RGB_SUBTYPES else "AUTO_RAINBOW"


def _open(owner, ensure):
    if ensure:
        bag = channelbag(owner, ensure=True)
        action, slot = owner.animation_data.action, owner.animation_data.action_slot
    else:
        action, slot = _target(owner)
        bag = channelbag(owner) if action is not None else None
    _editable(action)
    return bag, action, slot


class Writer:
    """A batch of key writes by one feature on one owner. Use as a with-block, or call commit().

        with keyops.Writer(rig, "walk", replace=True) as keys:
            keys.bone(rig.pose.bones["torso"], "location", [(1, (0, 0, 0)), (13, (0, 0, 0.02))])
            keys.hold('pose.bones["upper_arm_parent.L"]["IK_FK"]', 1.0, 1, 120)
    """

    def __init__(self, owner, feature, *, replace=False):
        if feature is not None and (not isinstance(feature, str) or not feature):
            raise ValueError("A feature name is a non-empty string (or None for unowned writes)")
        if replace and feature is None:
            raise ValueError("replace=True clears a feature's keys first, so it needs a feature name")
        self.owner, self.feature, self.replace = owner, feature, replace
        self._ops = []
        self.result = None
        self.holds = {}  # (data_path, index) -> (value before, value after), filled by commit()

    def keys(self, data_path, index, frames, values, *, group=None, interpolation=None, handle_type=None,
             displace=None):
        """Queue keys on one curve. frames rise strictly; values are numbers (lists or numpy arrays)."""
        frames, values = _samples(frames, values)
        if displace is not None:
            if self.feature is None:
                raise ValueError("displace needs a feature name: only an owned write can put the moved keys back")
            displace = (float(displace[0]), float(displace[1]))
        attrs = _key_settings(interpolation, handle_type)
        self._ops.append(("keys", (data_path, int(index)), frames, values, attrs, displace, group))
        return len(frames)

    def bone(self, bone, prop, samples, *, group=None, interpolation=None, handle_type=None):
        """Queue [(frame, value_sequence), ...] for a pose bone property (all of its array items)."""
        if not samples:
            return 0
        data_path = bone.path_from_id(prop) if hasattr(bone, "path_from_id") else bone_path(bone) + "." + prop
        width = len(samples[0][1])
        frames = [frame for frame, _value in samples]
        for index in range(width):
            self.keys(data_path, index, frames, [value[index] for _frame, value in samples], group=group,
                      interpolation=interpolation, handle_type=handle_type)
        return len(samples) * width

    def hold(self, data_path, value, start, end, *, index=0, group=None):
        """Queue a switch hold: CONSTANT keys so `value` holds from start to end and the earlier values
        stay before start-1 and after end+1. The earlier values are read when the batch is committed, after
        this feature's own older keys in that window are cleared. Returns the queue position."""
        if self.feature is None:
            raise ValueError("A hold needs a feature name, so Clear can take it out again")
        start, end = int(round(start)), int(round(end))
        if end < start:
            raise ValueError("A hold needs end >= start, got %r..%r" % (start, end))
        self._ops.append(("hold", (data_path, int(index)), float(value), start, end, group))
        return len(self._ops) - 1

    def __enter__(self):
        return self

    def __exit__(self, kind, _error, _trace):
        if kind is None:
            self.commit()
        return False

    def _value_before(self, curve, data_path, index, frame):
        if curve is not None and len(curve.keyframe_points):
            return float(curve.evaluate(frame))
        current = self.owner.path_resolve(data_path)
        return float(current[index]) if hasattr(current, "__len__") else float(current)

    def commit(self):
        """Write everything queued: one ledger read/save, one pass per curve. Returns Written."""
        owner, feature = self.owner, self.feature
        writes = any(op[0] in ("keys", "hold") for op in self._ops)
        bag, action, slot = _open(owner, ensure=writes)
        if action is None:
            self.result = Written(0, 0, 0, 0, 0)
            self._ops = []
            return self.result
        ledger = _load(action, slot)
        groups = {}

        def open_io(key, for_write):
            if bag is None:
                return None
            curve = bag.fcurves.find(key[0], index=key[1])
            if curve is None and not for_write:
                return None
            return _BlenderIO(bag, key[0], key[1], curve=curve, group=_group_for(owner, key[0], groups.get(key)),
                              color_mode=None if curve is not None else _color_mode(owner, key[0]))

        session = _Session(ledger, open_io)
        try:
            # Phase 1: clears (Update, and this feature's own older keys inside each hold window).
            if self.replace:
                session.clear(feature)
            for op in self._ops:
                if op[0] == "hold":
                    _kind, key, _value, start, end, _group = op
                    session._run(key, [lambda plan, s=start, e=end: plan.clear(feature, s - 1, e + 1)],
                                 for_write=False)
            # Phase 2: writes, holds reading the curve as it is now.
            for op in self._ops:
                if op[0] == "keys":
                    _kind, key, frames, values, attrs, displace, group = op
                    groups[key] = group
                    session.write(key, feature, frames, values, attrs, displace)
                else:
                    _kind, key, value, start, end, group = op
                    groups[key] = group
                    curve = bag.fcurves.find(key[0], index=key[1])
                    before = self._value_before(curve, key[0], key[1], start - 1)
                    after = self._value_before(curve, key[0], key[1], end + 1)
                    if end == start:
                        frames, values = [start - 1, start, end + 1], [before, value, after]
                    else:
                        frames, values = [start - 1, start, end, end + 1], [before, value, value, after]
                    attrs = _key_settings("CONSTANT", None)
                    frames, values = _samples(frames, values)
                    session.write(key, feature, frames, values, attrs, (float(start - 1), float(end + 1)))
                    self.holds[key] = (before, after)
        finally:
            _save(action, slot, ledger)
        stats = session.stats
        self.result = Written(stats["keys"], stats["curves"], stats["displaced"], stats["removed"], stats["restored"])
        self._ops = []
        return self.result


def write(owner, feature, data_path, index, frames, values, *, group=None, interpolation=None, handle_type=None,
          displace=None):
    """Bulk keys on one curve, owned by `feature` (None = unowned). Returns Written."""
    writer = Writer(owner, feature)
    writer.keys(data_path, index, frames, values, group=group, interpolation=interpolation,
                handle_type=handle_type, displace=displace)
    return writer.commit()


def write_bone(owner, feature, bone, prop, samples, *, group=None, interpolation=None, handle_type=None):
    """Bulk keys for a pose bone property: samples = [(frame, value_sequence), ...]. Returns Written."""
    writer = Writer(owner, feature)
    writer.bone(bone, prop, samples, group=group, interpolation=interpolation, handle_type=handle_type)
    return writer.commit()


def switch_hold(owner, feature, data_path, value, start, end, *, index=0, group=None):
    """Hold a switch (IK_FK...) at `value` from start to end with CONSTANT keys. Returns (before, after)."""
    writer = Writer(owner, feature)
    writer.hold(data_path, value, start, end, index=index, group=group)
    writer.commit()
    return writer.holds[(data_path, int(index))]


def clear_owned(owner, feature, frame_range=None, paths=None):
    """Remove the keys `feature` wrote (inside frame_range only, when given) and put back what they covered."""
    if not isinstance(feature, str) or not feature:
        raise ValueError("clear_owned needs a feature name")
    action, slot = _target(owner)
    if action is None:
        return Cleared(0, 0, 0)
    _editable(action)
    bag = channelbag(owner)
    ledger = _load(action, slot)
    lo, hi = (None, None) if frame_range is None else (float(frame_range[0]), float(frame_range[1]))

    def open_io(key, _for_write):
        curve = bag.fcurves.find(key[0], index=key[1]) if bag is not None else None
        if curve is None:
            ledger.curves.pop(key, None)  # the curve was deleted by hand: nothing of it is left to clear
            return None
        return _BlenderIO(bag, key[0], key[1], curve=curve)

    session = _Session(ledger, open_io)
    try:
        session.clear(feature, lo, hi, _path_test(paths))
    finally:
        _save(action, slot, ledger)
    stats = session.stats
    return Cleared(stats["removed"], stats["restored"], stats["curves_removed"])


def preview_clear(owner, feature, frame_range=None, paths=None):
    """What clear_owned(owner, feature, frame_range, paths) would do now, changing nothing: Cleared(removed,
    restored, curves_removed). The same clear runs on a fresh copy of the ledger (parsed from the action, never
    saved) and on in-memory stand-ins of the curves (MemoryCurve, frames only). For the question a Clear asks
    first (S1-95)."""
    if not isinstance(feature, str) or not feature:
        raise ValueError("preview_clear needs a feature name")
    action, slot = _target(owner)
    if action is None:
        return Cleared(0, 0, 0)
    bag = channelbag(owner)
    ledger = _load(action, slot)
    lo, hi = (None, None) if frame_range is None else (float(frame_range[0]), float(frame_range[1]))

    def open_io(key, _for_write):
        curve = bag.fcurves.find(key[0], index=key[1]) if bag is not None else None
        if curve is None:
            return None   # deleted by hand: clear_owned forgets it too, nothing of it is removed
        co = array.array("f", bytes(8 * len(curve.keyframe_points)))   # (frame, value) per key, as Blender keeps them
        curve.keyframe_points.foreach_get("co", co)
        return MemoryCurve(((frame,) for frame in co[0::2]), exists=True)

    session = _Session(ledger, open_io)
    session.clear(feature, lo, hi, _path_test(paths))
    stats = session.stats
    return Cleared(stats["removed"], stats["restored"], stats["curves_removed"])


def mend_buried(owner, data_path, index, frames, change):
    """Edit keys of the user's that a feature's write moved out of sight (displace), so they come back edited when
    that feature is cleared. For Undo Magic: a key Magic shifted or eased and a later Walk then covered.

    frames: where the keys lie now; change(frame, record) -> None or (new frame, new record), a record being the
    flat tuple of FIELDS. A key moved to a frame no feature covers shows on the curve at once. Returns
    ([frames changed], [frames not found]): a frame with no buried key of the user's is not found."""
    action, slot = _target(owner)
    if action is None or not frames:
        return [], list(frames or ())
    _editable(action)
    bag = channelbag(owner)
    ledger = _load(action, slot)
    key = (data_path, int(index))
    counted = []

    def open_io(at, _for_write):
        curve = bag.fcurves.find(at[0], index=at[1]) if bag is not None else None
        return _BlenderIO(bag, at[0], at[1], curve=curve) if curve is not None else None

    session = _Session(ledger, open_io)
    try:
        session._run(key, [lambda plan: counted.append(plan.mend(sorted(float(f) for f in frames), change))],
                     for_write=False)
    finally:
        _save(action, slot, ledger)
    return counted[0] if counted else ([], list(frames))


def claim(owner, feature, data_path, index, frames):
    """Record existing keys at `frames` as written by `feature` (for code that still keys directly)."""
    if not isinstance(feature, str) or not feature:
        raise ValueError("claim needs a feature name")
    action, slot = _target(owner)
    if action is None:
        return 0
    _editable(action)
    bag = channelbag(owner)
    ledger = _load(action, slot)

    def open_io(key, _for_write):
        curve = bag.fcurves.find(key[0], index=key[1]) if bag is not None else None
        return _BlenderIO(bag, key[0], key[1], curve=curve) if curve is not None else None

    session = _Session(ledger, open_io)
    try:
        count = session.claim((data_path, int(index)), feature, sorted(float(frame) for frame in frames))
    finally:
        _save(action, slot, ledger)
    return count


def owned(owner, feature=None):
    """What features wrote on the owner's curves: [Owned(feature, data_path, index, first, last, count, displaced)]."""
    action, slot = _target(owner)
    if action is None:
        return []
    ledger = _load(action, slot)
    out = []
    for (path, index), owners in sorted(ledger.curves.items()):
        for name, record in sorted(owners.items()):
            if feature is not None and name != feature:
                continue
            out.append(Owned(name, path, index, record.frames.first, record.frames.last, len(record.frames),
                             record.displaced_count()))
    return out


def features(owner):
    """Names of the features with keys recorded on the owner's curves."""
    action, slot = _target(owner)
    return _load(action, slot).features() if action is not None else []


def forget(owner, feature):
    """Drop `feature`'s records without touching any key (its keys become the user's). Returns curves dropped."""
    action, slot = _target(owner)
    if action is None:
        return 0
    _editable(action)
    ledger = _load(action, slot)
    dropped = ledger.forget(feature)
    _save(action, slot, ledger)
    return dropped


def rename_paths(action, renames, slot=None):
    """Follow curves renamed in `action` ({old data path: new}) in the key ledger, in `slot`'s section or in every
    slot's. A feature's record on the old path is merged into its record on the new path. Returns the curve
    records renamed. Raises KeyOpsError for a linked action or a damaged ledger, before anything changes (S1-05:
    migrate.py moves slider curves onto their bones)."""
    text = action.get(LEDGER_KEY) if action is not None else None
    if not text or not renames:
        return 0
    _editable(action)
    cached = _parsed(action, text)
    data = {"schema": SCHEMA, "slots": dict(cached.get("slots", {}))}   # never change the cached dict
    sections = data["slots"]
    handles = [str(slot.handle)] if slot is not None else list(sections)
    renamed = 0
    for handle in handles:
        section = sections.get(handle)
        if not section:
            continue
        ledger = Ledger.load(section)
        for path, index in [key for key in ledger.curves if key[0] in renames]:
            moved = ledger.curves.pop((path, index))
            target = ledger.curves.setdefault((renames[path], index), {})
            for feature, owner in moved.items():
                there = target.get(feature)
                if there is None:
                    target[feature] = owner
                    continue
                displaced = dict(there.displaced)
                displaced.update(owner.displaced)
                target[feature] = _Owner(there.frames.union(owner.frames), there.created or owner.created, displaced)
            renamed += 1
        dumped = ledger.dump()
        if dumped["curves"]:
            dumped["slot"] = section.get("slot", "")
            sections[handle] = dumped
        else:
            sections.pop(handle, None)
    if sections:
        action[LEDGER_KEY] = json.dumps(data, separators=(",", ":"))
    else:
        del action[LEDGER_KEY]
    return renamed


# ------------------------------------------------------------------------------------- Blender: snapshots

class Snapshot:
    """The owner's curves (keys inside frame_range) and ledger section at one moment; see restore()."""

    __slots__ = ("owner", "action", "slot_handle", "frame_range", "test", "curves", "ledger")

    def __init__(self, owner, action, slot_handle, frame_range, test, curves, ledger):
        self.owner, self.action, self.slot_handle = owner, action, slot_handle
        self.frame_range, self.test, self.curves, self.ledger = frame_range, test, curves, ledger


def _table_in_range(curve, frame_range):
    np = _np()
    table = _read_table(curve.keyframe_points)
    order = np.argsort(table["co"][:, 0], kind="stable")
    if frame_range is not None:
        frames = table["co"][order, 0]
        order = order[(frames >= frame_range[0] - FRAME_EPS) & (frames <= frame_range[1] + FRAME_EPS)]
    return {name: column[order].copy() for name, column in table.items()}


def snapshot(owner, frame_range=None, paths=None):
    """Remember the owner's curves (keys in frame_range, or all) and its ledger section, for restore()."""
    action, slot = _target(owner)
    test = _path_test(paths)
    frame_range = None if frame_range is None else (float(frame_range[0]), float(frame_range[1]))
    curves = {}
    ledger = None
    if action is not None:
        ledger = _load(action, slot)
        bag = channelbag(owner)
        for curve in (bag.fcurves if bag is not None else []):
            if test is not None and not test(curve.data_path):
                continue
            curves[(curve.data_path, curve.array_index)] = {
                "group": curve.group.name if curve.group else None,
                "settings": {name: getattr(curve, name) for name in ("extrapolation", "color_mode",
                                                                     "auto_smoothing", "mute", "hide", "lock")},
                "keys": _table_in_range(curve, frame_range),
                "digest": curve_fingerprint(curve, frame_range, selection=True)}
    return Snapshot(owner, action, slot.handle if slot is not None else None, frame_range, test, curves, ledger)


def restore(snap):
    """Put the owner's keys inside the snapshot's range (all keys without one) back as they were. Returns how
    many curves changed."""
    np = _np()
    owner = snap.owner
    animation = owner.animation_data
    lo_hi = snap.frame_range
    changed = 0
    if snap.action is None:
        bag = channelbag(owner)
        if bag is not None:
            _editable(animation.action)
            for curve in [c for c in bag.fcurves if snap.test is None or snap.test(c.data_path)]:
                remove_keys(curve, frame_range=lo_hi)
                if not len(curve.keyframe_points):
                    _remove_curve(bag, curve)
                changed += 1
            if not len(bag.fcurves):
                animation.action = None
        return changed
    if animation is None:
        animation = owner.animation_data_create()
    if animation.action != snap.action:
        animation.action = snap.action
    slot = next((s for s in snap.action.slots if s.handle == snap.slot_handle), None)
    if slot is None:
        raise KeyOpsError("The action slot this snapshot was taken from no longer exists on %r." % snap.action.name)
    if animation.action_slot != slot:
        animation.action_slot = slot
    _editable(snap.action)
    bag = channelbag(owner, ensure=True)
    current = {(c.data_path, c.array_index): c for c in bag.fcurves
               if snap.test is None or snap.test(c.data_path)}
    for key in sorted(set(current) | set(snap.curves)):
        curve, saved = current.get(key), snap.curves.get(key)
        if curve is not None and saved is not None:
            if curve_fingerprint(curve, lo_hi, selection=True) == saved["digest"]:
                continue
            table = _read_table(curve.keyframe_points)
            frames = table["co"][:, 0]
            if lo_hi is None:
                keep = np.zeros(len(frames), dtype=bool)
            else:
                keep = (frames < lo_hi[0] - FRAME_EPS) | (frames > lo_hi[1] + FRAME_EPS)
            merged = _concat([{name: column[keep] for name, column in table.items()}, saved["keys"]])
            points = curve.keyframe_points
            points.clear()
            if merged is not None:
                points.add(len(merged["co"]))
                _write_table(points, merged, 0, [name for name, _w, _k in FIELDS])
            if lo_hi is None:
                for name, value in saved["settings"].items():
                    setattr(curve, name, value)
            curve.update()
            changed += 1
        elif saved is not None:
            if saved["group"]:
                curve = bag.fcurves.new(key[0], index=key[1], group_name=saved["group"])
            else:
                curve = bag.fcurves.new(key[0], index=key[1])
            for name, value in saved["settings"].items():
                setattr(curve, name, value)
            points = curve.keyframe_points
            if len(saved["keys"]["co"]):
                points.add(len(saved["keys"]["co"]))
                _write_table(points, saved["keys"], 0, [name for name, _w, _k in FIELDS])
            curve.update()
            changed += 1
        else:
            removed = remove_keys(curve, frame_range=lo_hi)
            if not len(curve.keyframe_points):
                _remove_curve(bag, curve)
                removed += 1
            changed += 1 if removed else 0
    now = _load(snap.action, slot)
    saved_ledger = snap.ledger if snap.ledger is not None else Ledger()
    if lo_hi is None:
        merged_ledger = saved_ledger.copy()
    else:
        merged_ledger = now.merge_range(saved_ledger, lo_hi[0], lo_hi[1])
    _save(snap.action, slot, merged_ledger)
    return changed


# ------------------------------------------------------------------------- Blender: holds (whole-action copies)

HOLD_PREFIX = "Animate hold "
_CURVE_SETTINGS = ("extrapolation", "color_mode", "auto_smoothing", "mute", "hide", "lock")
_holds = [0]   # a counter for the copies' names


class Hold:
    """The owner's action at one moment, as a copy; see hold(), put_back() and release()."""

    __slots__ = ("owner", "action", "slot_handle", "backup", "slot_handles")

    def __init__(self, owner, action, slot_handle, backup, slot_handles):
        self.owner, self.action, self.slot_handle = owner, action, slot_handle
        self.backup, self.slot_handles = backup, slot_handles


def hold(owner):
    """Hold the owner's whole action (keys, curves, ledger) for put_back(). Raises KeyOpsError for a linked action:
    nothing could be written to it anyway."""
    action, slot = _target(owner)
    if action is None:
        return Hold(owner, None, None, None, frozenset())
    _editable(action)
    backup = action.copy()
    _holds[0] += 1
    backup.name = "%s%d %s" % (HOLD_PREFIX, _holds[0], action.name)   # never takes a name the button may want
    backup.use_fake_user = True   # an orphan purge inside the button must not take it away
    return Hold(owner, action, slot.handle, backup, frozenset(item.handle for item in action.slots))


def _curve_state(curve):
    return (curve.group.name if curve.group is not None else None,
            tuple(getattr(curve, name) for name in _CURVE_SETTINGS))


def _same_curve(curve, saved):
    """Whether `curve` equals `saved` in its settings and in every field of every key, in stored order."""
    if _curve_state(curve) != _curve_state(saved) or len(curve.keyframe_points) != len(saved.keyframe_points):
        return False
    now, then = _read_table(curve.keyframe_points), _read_table(saved.keyframe_points)
    return all(now[name].tobytes() == then[name].tobytes() for name, _width, _kind in FIELDS)


def _copy_into(curve, saved):
    for name, value in zip(_CURVE_SETTINGS, _curve_state(saved)[1]):
        if getattr(curve, name) != value:
            setattr(curve, name, value)
    table = _read_table(saved.keyframe_points)
    points = curve.keyframe_points
    points.clear()
    if len(table["co"]):
        points.add(len(table["co"]))
        _write_table(points, table, 0, [name for name, _width, _kind in FIELDS])
    curve.update()


def put_back(held):
    """Make the owner's action what hold() saw. Returns how many curves changed."""
    owner = held.owner
    animation = owner.animation_data
    if held.action is None:
        if animation is not None and animation.action is not None:
            animation.action = None   # the button gave it an action: the owner had none
            return 1
        return 0
    if animation is None:
        animation = owner.animation_data_create()
    if animation.action != held.action:
        animation.action = held.action
    slot = next((item for item in held.action.slots if item.handle == held.slot_handle), None)
    if slot is None:
        raise KeyOpsError("The action slot %r held for %r no longer exists." % (held.slot_handle, owner.name))
    if animation.action_slot != slot:
        animation.action_slot = slot
    _editable(held.action)
    saved_slot = (next((item for item in held.backup.slots if item.handle == held.slot_handle), None)
                  or next((item for item in held.backup.slots if item.identifier == slot.identifier), None))
    if saved_slot is None:   # never guess: an empty match would delete every curve
        raise KeyOpsError("The copy held for %r has no slot %r." % (owner.name, slot.identifier))
    bag = channelbag(owner, ensure=True)
    saved_bag = _bag_for(held.backup, saved_slot)
    saved = {(c.data_path, c.array_index): c for c in saved_bag.fcurves} if saved_bag is not None else {}
    current = {(c.data_path, c.array_index): c for c in bag.fcurves}
    changed = 0
    for key in sorted(set(current) | set(saved)):
        curve, then = current.get(key), saved.get(key)
        if curve is not None and then is not None:
            if _same_curve(curve, then):
                continue
            group = then.group.name if then.group is not None else None
            if (curve.group.name if curve.group is not None else None) != group:
                curve.group = (bag.groups.get(group) or bag.groups.new(group)) if group else None
            _copy_into(curve, then)
        elif then is not None:
            group = then.group.name if then.group is not None else None
            curve = (bag.fcurves.new(key[0], index=key[1], group_name=group) if group
                     else bag.fcurves.new(key[0], index=key[1]))
            _copy_into(curve, then)
        else:
            _remove_curve(bag, curve)
        changed += 1
    kept_groups = {group.name for group in saved_bag.groups} if saved_bag is not None else set()
    for group in [group for group in bag.groups if group.name not in kept_groups and not len(group.channels)]:
        bag.groups.remove(group)
    for item in [item for item in held.action.slots if item.handle not in held.slot_handles]:
        if not list(item.users()):
            held.action.slots.remove(item)
    text = held.backup.get(LEDGER_KEY)
    if text is None:
        if LEDGER_KEY in held.action:
            del held.action[LEDGER_KEY]
    elif held.action.get(LEDGER_KEY) != text:
        held.action[LEDGER_KEY] = text
    return changed


def release(held):
    """Remove the copy hold() made. Safe to call twice."""
    backup, held.backup = held.backup, None
    if backup is None:
        return
    try:
        _bpy().data.actions.remove(backup)
    except ReferenceError:
        return   # already gone (a file load, an undo step): nothing left to remove


# ------------------------------------------------------------------------------------- thinning (Q-06)
#
# Make Spring, Copy Motion and Ragdoll key every frame (PERF-12, MOTION-08). The thinner takes keys out of runs of
# every-frame keys while the curve Blender evaluates afterwards stays within a tolerance of the curve as it was, at
# every quarter frame of the run plus a curvature margin for what lies between. Blender computes the handles of each
# candidate set of keys itself, on the curves of a temporary action (auto-clamped handles with Continuous
# Acceleration depend on a whole run of keys: a copy of that solver would drift from Blender's), and numpy evaluates
# the Bezier segments with Blender's own formula. Spec: docs/kyoushvi/specs/Q-06.md.

THIN_TOL_DEG = 0.3          # ROADMAP-10 Q-06 and D-5: the largest angle a thinned rotation strays
THIN_TOL_MM = 0.5           # ROADMAP-10 Q-06 and D-5: the largest distance (world millimetres) a location strays
THIN_CHECKS_PER_FRAME = 4   # the search measures every quarter frame of a run
THIN_SAFETY = 0.99          # and keeps the estimated error under this share of the tolerance
THIN_GUARD_KEYS = 16        # most keys kept at first next to a key that must not change (Continuous Acceleration)
THIN_ROUNDS = 400           # a group that needs more search rounds stays as it was
THIN_START_STEP = 16        # a moving run starts from a key every this many frames, then keys come back or go
THIN_POLISH_SWEEPS = 2      # times the search tries again without every third key
THIN_PRECHECK = 32          # points per curve where the model must agree with FCurve.evaluate before thinning
THIN_POSTCHECK = 16         # points per curve checked again on the real curve after the keys went
THIN_MODEL_EPS = 1e-6       # how close model and FCurve.evaluate must be, times the curve's value range (at least 1)
THIN_STEP_EPS = 1e-4        # keys of a run lie one frame apart within this

Thinned = collections.namedtuple("Thinned", "keys_before keys_after curves groups worst skipped seconds")

EVERY_FRAME_PROP = "ky_keys_every_frame"   # D-5: the Scene option that keeps every-frame keys (animate_ui)


def keeps_every_frame(scene):
    """True when the user keeps every-frame keys exactly as made (D-5 option on). Off, the default, the features
    that bake every frame thin their own keys (Q-06); a scene without the option (its panel part did not load)
    gets that default too."""
    return bool(getattr(scene, EVERY_FRAME_PROP, False))

# Blender's enum values (Keyframe.interpolation, handle types, type); tests check them against Keyframe.bl_rna.
_IPO_CONSTANT, _IPO_LINEAR, _IPO_BEZIER = 0, 1, 2
_HANDLE_AUTO_CLAMPED = 4
_THIN_TYPES = (0, 5)        # KEYFRAME, GENERATED. BREAKDOWN, EXTREME, JITTER, MOVING_HOLD are an animator's intent
_FLT_EPSILON = 1.1920929e-07
# data path ending -> (kind, channels a group of that kind needs; 0 = any)
_THIN_KINDS = (("rotation_quaternion", "quaternion", 4), ("rotation_axis_angle", "axis_angle", 4),
               ("rotation_euler", "euler", 3), ("location", "location", 0), ("scale", "scale", 0))
_ROTATIONS = ("quaternion", "axis_angle", "euler")
_ALL_FIELDS = [name for name, _width, _kind in FIELDS]
_PLAIN_FIELDS = ["co", "interpolation", "handle_left_type", "handle_right_type"]


def _thin_kind(data_path):
    """(kind, channels its group needs) of a data path: 'pose.bones["a"].rotation_quaternion' -> ("quaternion", 4),
    'delta_location' -> ("location", 0), a custom property or a shape key value -> ("value", 0)."""
    for suffix, kind, channels in _THIN_KINDS:
        if data_path == suffix or data_path.endswith("." + suffix) or data_path.endswith("delta_" + suffix):
            return kind, channels
    return "value", 0


def _thin_tolerance(kind, tol_deg, tol_mm, tol_scale, tol_value):
    """The tolerance in the unit the error of `kind` is measured in (radians, metres, factor, value), or None."""
    if kind in _ROTATIONS:
        tol, unit = tol_deg, math.radians
    elif kind == "location":
        tol, unit = tol_mm, lambda mm: mm / 1000.0
    else:
        tol, unit = (tol_scale if kind == "scale" else tol_value), float
    if tol is None:
        return None
    if not (math.isfinite(float(tol)) and float(tol) > 0.0):
        raise ValueError("A thinning tolerance must be a number above 0, not %r" % (tol,))
    return unit(float(tol))


# -- rotation and error math (numpy arrays: channels on axis 0, points on axis 1)

def _quat_mul(np, a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw])


def _euler_quat(np, euler, order="XYZ"):
    """Euler angles (3, n) with Blender's rotation `order` ('XYZ': X turns first, then Y, then Z) as quaternions."""
    result = None
    for axis in order:
        index = "XYZ".index(axis)
        turn = np.zeros((4, euler.shape[1]))
        turn[0] = np.cos(0.5 * euler[index])
        turn[1 + index] = np.sin(0.5 * euler[index])
        result = turn if result is None else _quat_mul(np, turn, result)
    return result


def _axis_angle_quat(np, rows):
    """Axis-angle channels (4, n): angle, then the axis (any length) -> quaternions. A zero axis is no rotation,
    as Blender's axis_angle_to_quat makes it."""
    angle, axis = rows[0], rows[1:4]
    length = np.linalg.norm(axis, axis=0)
    zero = length == 0.0
    factor = np.sin(0.5 * angle) / np.where(zero, 1.0, length)
    quat = np.stack([np.cos(0.5 * angle), axis[0] * factor, axis[1] * factor, axis[2] * factor])
    if zero.any():
        quat[:, zero] = np.array([[1.0], [0.0], [0.0], [0.0]])
    return quat


def _unit_quat(np, quat):
    """Quaternions normalized like a pose: a zero quaternion becomes (0, 1, 0, 0), as Blender's normalize_qt does."""
    length = np.linalg.norm(quat, axis=0)
    zero = length == 0.0
    unit = quat / np.where(zero, 1.0, length)
    if zero.any():
        unit[:, zero] = np.array([[0.0], [1.0], [0.0], [0.0]])
    return unit


def _quat_angle(np, ref, cand, ref_is_unit=False):
    """Angle in radians between the rotations of quaternion rows (4, n); q and -q are the same rotation. From the
    chord between the unit quaternions, which keeps its precision for small angles (arccos of the dot does not)."""
    if not ref_is_unit:
        ref = _unit_quat(np, ref)
    cand = _unit_quat(np, cand)
    flip = np.where(np.sum(ref * cand, axis=0) < 0.0, -1.0, 1.0)
    chord = np.linalg.norm(ref - cand * flip, axis=0)
    return 4.0 * np.arcsin(np.minimum(1.0, 0.5 * chord))


def _as_quat(np, kind, rows, order="XYZ"):
    """The rotation channels of `kind` (quaternion, axis_angle or euler rows) as quaternion rows (4, n)."""
    if kind == "quaternion":
        return rows
    if kind == "axis_angle":
        return _axis_angle_quat(np, rows)
    return _euler_quat(np, rows, order)


def _thin_error(np, kind, ref, cand, scale=1.0, order="XYZ", unit_ref=None):
    """How far `cand` is from `ref` (channel rows of one group at the same points), in the kind's unit: the angle
    between the two rotations (radians), the distance times `scale` (metres), else the largest channel difference.
    unit_ref: the reference rotations as unit quaternions already (the search computes them once)."""
    if kind in _ROTATIONS:
        if unit_ref is not None:
            return _quat_angle(np, unit_ref, _as_quat(np, kind, cand, order), ref_is_unit=True)
        return _quat_angle(np, _as_quat(np, kind, ref, order), _as_quat(np, kind, cand, order))
    if kind == "location":
        return np.sqrt(np.sum((ref - cand) ** 2, axis=0)) * scale
    return np.abs(ref - cand).max(axis=0)


def _with_margin(np, err, inner):
    """err plus what may lie between two grid points: for a smooth error on [t_i, t_i+1] with spacing h,
    max e <= max(e_i, e_i+1) + h^2 max|e''| / 8, and h^2 e'' is about the second difference. inner[i]: point i has
    both neighbours on the same evenly spaced stretch of the grid."""
    second = np.zeros_like(err)
    if len(err) >= 3:
        second[1:-1] = np.where(inner[1:-1], np.abs(err[:-2] - 2.0 * err[1:-1] + err[2:]), 0.0)
    spread = second.copy()
    spread[1:] = np.maximum(spread[1:], second[:-1])
    spread[:-1] = np.maximum(spread[:-1], second[1:])
    return err + spread / 8.0


# -- the curve model (Blender's fcurve_eval_keyframes for CONSTANT, LINEAR and BEZIER keys)

def _bezier_t(np, x0, x1, x2, x3, target):
    """t in [0, 1] with x(t) = target on the cubic x0, x1, x2, x3 (monotone once the handles are corrected).
    Automatic handles under Continuous Acceleration sit a third of the way, so x(t) is nearly a line: two Newton
    steps from the straight-line guess settle it. Points where they do not (other handles) go through Newton kept
    inside a bracket."""
    c3 = x3 - x0 + 3.0 * (x1 - x2)
    c2 = 3.0 * (x0 - 2.0 * x1 + x2)
    c1 = 3.0 * (x1 - x0)
    goal = target - x0
    span = x3 - x0
    t = goal / span
    for _ in range(2):
        t = _newton_step(np, c3, c2, c1, goal, t)
    loose = np.flatnonzero(~_settled(np, c3, c2, c1, goal, span, t))
    if len(loose):
        # handles that are not a third of the way (smoothing NONE: about 0.39): a few more steps on those points
        sub = t[loose]
        for _ in range(4):
            sub = _newton_step(np, c3[loose], c2[loose], c1[loose], goal[loose], sub)
        t[loose] = sub
        loose = loose[~_settled(np, c3[loose], c2[loose], c1[loose], goal[loose], span[loose], sub)]
        if len(loose):
            t[loose] = _bezier_t_bracketed(np, c3[loose], c2[loose], c1[loose], goal[loose], span[loose])
    return np.clip(t, 0.0, 1.0)


def _newton_step(np, c3, c2, c1, goal, t):
    slope = (3.0 * c3 * t + 2.0 * c2) * t + c1
    return t - (((c3 * t + c2) * t + c1) * t - goal) / np.where(slope > 0.0, slope, np.inf)


def _settled(np, c3, c2, c1, goal, span, t):
    miss = ((c3 * t + c2) * t + c1) * t - goal
    return (np.abs(miss) <= 1e-12 * span) & (t >= 0.0) & (t <= 1.0)


def _bezier_t_bracketed(np, c3, c2, c1, goal, span):
    t = np.clip(goal / span, 0.0, 1.0)
    low = np.zeros_like(t)
    high = np.ones_like(t)
    for _ in range(60):
        miss = ((c3 * t + c2) * t + c1) * t - goal
        low = np.where(miss < 0.0, t, low)
        high = np.where(miss > 0.0, t, high)
        slope = (3.0 * c3 * t + 2.0 * c2) * t + c1
        step = t - miss / np.where(slope > 0.0, slope, 1.0)
        wild = (slope <= 0.0) | (step <= low) | (step >= high)
        step = np.where(miss == 0.0, t, np.where(wild, 0.5 * (low + high), step))
        if not len(t) or float(np.abs(step - t).max()) <= 1e-13:
            return step
        t = step
    return t


def _bezier_at(np, kx, ky, left, right, xs, seg=None):
    """Values at `xs` (inside [kx[0], kx[-1]]) of the Bezier segments between keys at frames kx (float64, rising)
    with values ky and handles left / right ((n, 2), as stored), the way fcurve_eval_keyframes_interpolate gives
    them: a segment whose four values agree within FLT_EPSILON is flat, BKE_fcurve_correct_bezpart shortens a
    handle that reaches past the other key, x(t) = frame is solved, then y(t)."""
    return _bezier_rows(np, kx, [ky], [left], [right], xs, seg)[0]


def _bezier_rows(np, kx, kys, lefts, rights, xs, seg=None):
    """_bezier_at for several channels at once (rows of the result): their keys sit on the frames kx and their
    handles on the same frames (x) as the first channel's, so x(t) = frame is solved once for all of them."""
    count = len(kx)
    out = np.empty((len(kys), len(xs)))
    if count == 1:
        for row, ky in enumerate(kys):
            out[row] = float(ky[0])
        return out
    # per segment (the search asks for thousands of points on about a hundred segments)
    x0, x3 = kx[:-1], kx[1:]
    span = x3 - x0
    x1 = rights[0][:-1, 0].astype(np.float64)
    x2 = lefts[0][1:, 0].astype(np.float64)
    reach = np.abs(x0 - x1)
    over1 = reach > span
    fac1 = span / np.where(over1, reach, 1.0)
    if over1.any():
        x1 = np.where(over1, x0 - fac1 * (x0 - x1), x1)
    reach = np.abs(x3 - x2)
    over2 = reach > span
    fac2 = span / np.where(over2, reach, 1.0)
    if over2.any():
        x2 = np.where(over2, x3 - fac2 * (x3 - x2), x2)
    c3 = x3 - x0 + 3.0 * (x1 - x2)
    c2 = 3.0 * (x0 - 2.0 * x1 + x2)
    c1 = 3.0 * (x1 - x0)
    # handles a third of the way within 1e-4 of the span (automatic handles under Continuous Acceleration, as float32
    # keeps them): from the straight-line guess, one Newton step leaves t within about 1e-11
    third = span / 3.0
    straight = (np.abs(x1 - x0 - third) <= 1e-4 * span) & (np.abs(x3 - x2 - third) <= 1e-4 * span)
    # per point (seg: the segment of each point, when the caller knows it)
    if seg is None:
        seg = np.clip(np.searchsorted(kx, xs, side="right") - 1, 0, count - 2)
    goal = xs - x0[seg]
    t = goal / span[seg]
    s3, s2, s1 = c3[seg], c2[seg], c1[seg]
    slope = (3.0 * s3 * t + 2.0 * s2) * t + s1
    t = t - (((s3 * t + s2) * t + s1) * t - goal) / np.where(slope > 0.0, slope, np.inf)
    hard = ~straight[seg]
    if hard.any():
        bent = seg[hard]
        t[hard] = _bezier_t(np, x0[bent], x1[bent], x2[bent], x3[bent], xs[hard])
    t = np.clip(t, 0.0, 1.0)
    for row, (ky, left, right) in enumerate(zip(kys, lefts, rights)):
        y0, y3 = ky[:-1], ky[1:]
        y1 = right[:-1, 1].astype(np.float64)
        y2 = left[1:, 1].astype(np.float64)
        flat = ((np.abs(y0 - y3) < _FLT_EPSILON) & (np.abs(y1 - y2) < _FLT_EPSILON)
                & (np.abs(y2 - y3) < _FLT_EPSILON))
        if over1.any():
            y1 = np.where(over1, y0 - fac1 * (y0 - y1), y1)
        if over2.any():
            y2 = np.where(over2, y3 - fac2 * (y3 - y2), y2)
        still = np.where(flat, 0.0, 1.0)
        b1 = 3.0 * (y1 - y0) * still
        b2 = 3.0 * (y0 - 2.0 * y1 + y2) * still
        b3 = (y3 - y0 + 3.0 * (y1 - y2)) * still
        out[row] = ((b3[seg] * t + b2[seg]) * t + b1[seg]) * t + y0[seg]
    return out


def _curve_at(np, table, xs, extrapolation="CONSTANT"):
    """Values at `xs` of a curve from its key table (rows rising by frame): CONSTANT, LINEAR and BEZIER segments
    and Blender's extrapolation before the first and after the last key. NaN where a segment uses an easing mode
    (BACK, SINE, ...), which this model does not know."""
    xs = np.asarray(xs, dtype=np.float64)
    kx = table["co"][:, 0].astype(np.float64)
    ky = table["co"][:, 1].astype(np.float64)
    left, right = table["handle_left"], table["handle_right"]
    ipo = table["interpolation"].reshape(-1)
    out = np.full(len(xs), np.nan)
    count = len(kx)
    if not count:
        return out
    for side, mask in ((0, xs <= kx[0]), (count - 1, xs >= kx[-1])):
        if not mask.any():
            continue
        y = float(ky[side])
        if count == 1 or ipo[side] == _IPO_CONSTANT or extrapolation == "CONSTANT":
            out[mask] = y
            continue
        if ipo[side] == _IPO_LINEAR:
            other = 1 if side == 0 else count - 2
            run = kx[other] - kx[side]
            slope = (ky[other] - y) / run if run != 0.0 else 0.0
        else:
            handle = (left if side == 0 else right)[side].astype(np.float64)
            run = kx[side] - handle[0]
            slope = (y - handle[1]) / run if run != 0.0 else 0.0
        out[mask] = y - slope * (kx[side] - xs[mask])
    inside = (xs > kx[0]) & (xs < kx[-1])
    if not inside.any():
        return out
    seg = np.clip(np.searchsorted(kx, xs, side="right") - 1, 0, count - 2)
    near = np.minimum(np.abs(xs - kx[seg]), np.abs(xs - kx[seg + 1])) < 1e-4    # Blender's "exact" key threshold
    on_key = inside & near
    out[on_key] = np.where(np.abs(xs[on_key] - kx[seg[on_key]]) < 1e-4, ky[seg[on_key]], ky[seg[on_key] + 1])
    rest = inside & ~near
    kind = ipo[seg]
    hold = rest & (kind == _IPO_CONSTANT)
    out[hold] = ky[seg[hold]]
    line = rest & (kind == _IPO_LINEAR)
    if line.any():
        s = seg[line]
        out[line] = ky[s] + (ky[s + 1] - ky[s]) * (xs[line] - kx[s]) / (kx[s + 1] - kx[s])
    bez = rest & (kind == _IPO_BEZIER)
    if bez.any():
        out[bez] = _bezier_at(np, kx, ky, left, right, xs[bez])
    return out


# -- which keys may go

def _thin_movable(np, table):
    """True for each key the thinner may remove: Bezier with both handles Auto Clamped, of type Keyframe or
    Generated. Everything else (Constant, Linear, Vector, Free, Aligned, Auto, Breakdown, ...) is left alone."""
    return ((table["interpolation"][:, 0] == _IPO_BEZIER) & (table["handle_left_type"][:, 0] == _HANDLE_AUTO_CLAMPED)
            & (table["handle_right_type"][:, 0] == _HANDLE_AUTO_CLAMPED)
            & np.isin(table["type"][:, 0], _THIN_TYPES))


def _near_any(np, frames, targets):
    """True for each of `frames` within FRAME_EPS of one of `targets` (rising)."""
    targets = np.asarray(targets, dtype=np.float64)
    if not len(targets) or not len(frames):
        return np.zeros(len(frames), dtype=bool)
    spot = np.searchsorted(targets, frames)
    below = targets[np.clip(spot - 1, 0, len(targets) - 1)]
    above = targets[np.clip(spot, 0, len(targets) - 1)]
    return np.minimum(np.abs(below - frames), np.abs(above - frames)) <= FRAME_EPS


class _GiveUp(Exception):
    """The search cannot finish a group; it stays as it was. args[0] is the reason Thinned.skipped shows."""


class _ThinSearch:
    """The search for one group of curves (the channels of one rotation, location, scale or value), numpy only.

    tables    per channel: every field of its keys, rows rising by frame (_read_table, sorted)
    movable   per channel: True for each key that may go (_thin_movable, ownership, frame range)
    handles   handles([rows per channel]) -> [(left, right) per channel]: the float32 (k, 2) handles Blender gives
              each curve when only the keys `rows` (rising positions in its table) are left
    local     per channel: True when a key's automatic handles depend on its two neighbours only (smoothing NONE)
    tol       the tolerance in the kind's unit; `scale` multiplies location errors, `order` is the Euler order

    A frame can go only when every channel has a movable key there and it lies inside a run of at least three such
    frames exactly one frame apart; the first and last key of a run stay. Decisions are per frame, so the channels
    of a rotation keep sharing their frames. Keys outside the runs keep every handle bit for bit: the keys next to
    a run edge that faces one stay as a guard, as far as Blender's handle smoothing reaches from there.
    After search(): keep (per frame of .frames), gone(channel) -> rows to remove, left / right (the handles of the
    kept keys), cand (the curve on the grid), worst (largest error left on the grid), rounds."""

    def __init__(self, np, kind, tables, movable, tol, handles, local, scale=1.0, order="XYZ"):
        self.np, self.kind, self.tol, self.scale, self.order = np, kind, float(tol), float(scale), order
        self.handles_of, self.local = handles, list(local)
        self.x = [table["co"][:, 0].astype(np.float64) for table in tables]
        self.y = [table["co"][:, 1].astype(np.float64) for table in tables]
        self.stored = [(table["handle_left"], table["handle_right"]) for table in tables]
        rounded = [np.round(x, 3) for x in self.x]
        frames = np.unique(np.concatenate(rounded)) if rounded else np.empty(0)
        count = len(frames)
        self.frames = frames
        self.rows, self.frame_of = [], []
        free = np.ones(count, dtype=bool)
        exact = frames.copy()
        for x, keys, ok in zip(self.x, rounded, movable):
            spot = np.searchsorted(frames, keys)
            rows = np.full(count, -1, dtype=np.int64)
            rows[spot] = np.arange(len(x))
            self.rows.append(rows)
            self.frame_of.append(spot)
            here = np.zeros(count, dtype=bool)
            here[spot] = ok
            free &= here
        for x, rows in reversed(list(zip(self.x, self.rows))):
            has = rows >= 0
            exact[has] = x[rows[has]]
        self.free, self.exact = free, exact
        steady = np.abs(np.diff(exact) - 1.0) <= THIN_STEP_EPS
        link = np.concatenate([[False], free[:-1] & free[1:] & steady, [False]])
        starts = np.flatnonzero(free & ~link[:-1])
        ends = np.flatnonzero(free & ~link[1:])
        self.runs = [(int(a), int(b)) for a, b in zip(starts, ends) if b - a >= 2]
        self.keep = np.ones(count, dtype=bool)
        self.run_of = np.full(count, -1, dtype=np.int64)
        self.guard = {}
        self.rounds = 0
        self.worst = 0.0
        if not self.runs:
            return
        steps = THIN_CHECKS_PER_FRAME
        xs, pos, near, inner = [], [], [], []
        for number, (a, b) in enumerate(self.runs):
            self.run_of[a:b + 1] = number
            self.keep[a + 1:b] = False
            i = np.repeat(np.arange(a, b), steps)
            j = np.tile(np.arange(steps), b - a)
            xs += [exact[i] + j * (exact[i + 1] - exact[i]) / steps, exact[b:b + 1]]
            pos += [i + j / steps, np.array([float(b)])]
            near += [np.where(j > steps // 2, i + 1, i), np.array([b])]
            edge = np.ones(len(i) + 1, dtype=bool)
            edge[0] = edge[-1] = False
            inner.append(edge)
        self.gx, self.gpos = np.concatenate(xs), np.concatenate(pos)
        self.gnear, self.ginner = np.concatenate(near), np.concatenate(inner)
        self.ref = np.stack([_bezier_at(np, x, y, left, right, self.gx)
                             for x, y, (left, right) in zip(self.x, self.y, self.stored)])
        self.unit_ref = (_unit_quat(np, _as_quat(np, kind, self.ref, order)) if kind in _ROTATIONS else None)
        self.cand = self.ref.copy()
        self.err = np.zeros(len(self.gx))
        self.seg_start = np.full(len(self.gx), -1, dtype=np.int64)
        self.seg_end = np.full(len(self.gx), -1, dtype=np.int64)
        self.seen = np.zeros(count, dtype=bool)
        self.left = [np.full((len(x), 2), np.nan, dtype=np.float32) for x in self.x]
        self.right = [np.full((len(x), 2), np.nan, dtype=np.float32) for x in self.x]
        self.pin_left, self.pin_right, self.pinned = [], [], []
        for x, rows in zip(self.x, self.rows):
            pin_left = np.ones(len(x), dtype=bool)
            pin_right = np.ones(len(x), dtype=bool)
            for a, b in self.runs:
                inside = rows[a + 1:b]
                pin_left[inside] = pin_right[inside] = False
                pin_right[rows[a]] = False      # the handles facing into the run may change
                pin_left[rows[b]] = False
            self.pin_left.append(pin_left)
            self.pin_right.append(pin_right)
            pinned = np.flatnonzero(pin_left | pin_right)    # keys outside the runs and the run ends
            self.pinned.append((pinned, pin_left[pinned], pin_right[pinned], self.stored[len(self.pinned)][0][pinned],
                                self.stored[len(self.pinned)][1][pinned]))
        self.edges = np.array([edge for a, b in self.runs for edge in (a, b)], dtype=np.int64)
        # grid points grouped by the frame they are nearest to (gnear rises), for the error per frame
        self.near_starts = np.concatenate([[0], np.flatnonzero(np.diff(self.gnear)) + 1])
        self.near_frames = self.gnear[self.near_starts]

    # -- guards
    def _set_guard(self, number, side, size):
        a, b = self.runs[number]
        size = min(int(size), b - a + 1)
        self.guard[(number, side)] = size
        if side == 0:
            self.keep[a:a + size] = True
        else:
            self.keep[b - size + 1:b + 1] = True

    def _seed_guards(self):
        np = self.np
        for number, (a, b) in enumerate(self.runs):
            for side in (0, 1):
                need = 0
                for channel, rows in enumerate(self.rows):
                    edge = rows[a] if side == 0 else rows[b]
                    if (edge == 0) if side == 0 else (edge == len(self.x[channel]) - 1):
                        continue                    # no key of this curve lies beyond the edge
                    if self.local[channel]:
                        need = max(need, 2)
                        continue
                    span = rows[a:b + 1] if side == 0 else rows[a:b + 1][::-1]
                    y = self.y[channel][span]
                    turn = np.flatnonzero((y[1:-1] - y[:-2]) * (y[2:] - y[1:-1]) <= 0.0)
                    first = int(turn[0]) + 1 if len(turn) else len(y)
                    need = max(need, min(first + 2, THIN_GUARD_KEYS))
                if need:
                    self._set_guard(number, side, need)

    def _grow_guards(self, frames):
        """Keys outside the runs whose handles moved: the guard at the nearest run edge doubles. Returns how many
        guards grew."""
        np = self.np
        spot = np.clip(np.searchsorted(self.edges, frames), 0, len(self.edges) - 1)
        below = np.clip(spot - 1, 0, len(self.edges) - 1)
        nearest = np.where(np.abs(self.edges[below] - frames) <= np.abs(self.edges[spot] - frames), below, spot)
        grew = 0
        for slot in np.unique(nearest).tolist():
            number, side = divmod(slot, 2)
            a, b = self.runs[number]
            size = self.guard.get((number, side), 1)
            if size < b - a + 1:
                self._set_guard(number, side, max(2, 2 * size))
                grew += 1
        return grew

    # -- one look at the current keys
    def _measure(self):
        """Blender's handles for the kept keys, the curve on the grid where it may have changed, the error with its
        margin. Returns (kept frames, segment start per grid point, error with margin, frames of keys outside the
        runs whose handles moved, or None)."""
        np = self.np
        self.rounds += 1
        if self.rounds > THIN_ROUNDS:
            raise _GiveUp("rounds")
        kept = np.flatnonzero(self.keep)
        chosen = []
        for rows in self.rows:
            here = rows[kept]
            chosen.append(here[here >= 0])
        found = self.handles_of(chosen)
        back = self.keep & ~self.seen             # keys back since the last look count as changed
        self.seen = self.keep.copy()
        spot = np.searchsorted(kept, self.gpos, side="right") - 1
        start = kept[spot]
        end = kept[np.minimum(spot + 1, len(kept) - 1)]
        regrouped = (start != self.seg_start) | (end != self.seg_end)
        self.seg_start, self.seg_end = start, end
        moved, changes = [], []
        for channel, (rows, (left, right)) in enumerate(zip(chosen, found)):
            same = (self.left[channel][rows] == left).all(axis=1) & (self.right[channel][rows] == right).all(axis=1)
            changed = back.copy()
            changed[self.frame_of[channel][rows[~same]]] = True
            changes.append(changed)
            self.left[channel][rows] = left
            self.right[channel][rows] = right
            # keys outside the runs and the run ends are always kept: compare only them with the stored handles
            pinned, pin_left, pin_right, stored_left, stored_right = self.pinned[channel]
            place = np.searchsorted(rows, pinned)
            off = (((left[place] != stored_left).any(axis=1) & pin_left)
                   | ((right[place] != stored_right).any(axis=1) & pin_right))
            if off.any():
                moved.append(self.frame_of[channel][pinned[off]])
        first_rows, (first_left, first_right) = chosen[0], found[0]
        shared = len(kept) > 1 and all(
            len(rows) == len(kept) and (self.x[channel][rows] == self.x[0][first_rows]).all()
            and (left[:, 0] == first_left[:, 0]).all() and (right[:, 0] == first_right[:, 0]).all()
            for channel, (rows, (left, right)) in enumerate(zip(chosen, found)))
        if shared:
            # every channel has a key on every kept frame with handles on the same frames (automatic handles do):
            # x(t) is solved once for the group, where any channel changed
            changed = np.logical_or.reduce(changes)
            dirty = np.flatnonzero(regrouped | changed[start] | changed[end])
            if len(dirty):
                self.cand[:, dirty] = _bezier_rows(
                    np, self.x[0][first_rows], [self.y[c][rows] for c, rows in enumerate(chosen)],
                    [left for left, _right in found], [right for _left, right in found], self.gx[dirty],
                    np.minimum(spot[dirty], len(kept) - 2))
        else:
            dirty_any = np.zeros(len(self.gx), dtype=bool)
            for channel, (rows, (left, right)) in enumerate(zip(chosen, found)):
                dirty = np.flatnonzero(regrouped | changes[channel][start] | changes[channel][end])
                if len(dirty):
                    self.cand[channel, dirty] = _bezier_at(np, self.x[channel][rows], self.y[channel][rows], left,
                                                           right, self.gx[dirty])
                    dirty_any[dirty] = True
            dirty = np.flatnonzero(dirty_any)
        if len(dirty):
            self.err[dirty] = _thin_error(np, self.kind, self.ref[:, dirty], self.cand[:, dirty], self.scale,
                                          self.order, None if self.unit_ref is None else self.unit_ref[:, dirty])
        hat = _with_margin(np, self.err, self.ginner)
        return kept, start, hat, (np.unique(np.concatenate(moved)) if moved else None)

    def _add_back(self, kept, start, hat, bad):
        """Each segment between two kept keys with an error over the limit gets back the removed key where the
        error is largest; a failing segment with no removed key inside gets back the removed keys next to it."""
        np = self.np
        spare = np.flatnonzero(self.free & ~self.keep)
        if not len(spare):
            return 0
        local = np.zeros(len(self.frames))
        local[self.near_frames] = np.maximum.reduceat(hat, self.near_starts)
        failing = np.unique(start[bad])
        owner = kept[np.searchsorted(kept, spare, side="right") - 1]
        inside = np.isin(owner, failing)
        added = 0
        served = np.empty(0, dtype=np.int64)
        if inside.any():
            frames, segments = spare[inside], owner[inside]
            order = np.lexsort((-local[frames], segments))
            frames, segments = frames[order], segments[order]
            _unique, first = np.unique(segments, return_index=True)
            self.keep[frames[first]] = True
            added += len(first)
            served = segments[first]
        for segment in np.setdiff1d(failing, served).tolist():
            after = np.searchsorted(kept, segment, side="right")
            end = int(kept[after]) if after < len(kept) else segment
            run = self.run_of[segment]
            left = np.searchsorted(spare, segment) - 1
            right = np.searchsorted(spare, end, side="right")
            for spot in (left, right):
                if 0 <= spot < len(spare) and self.run_of[spare[spot]] == run and not self.keep[spare[spot]]:
                    self.keep[spare[spot]] = True
                    added += 1
        return added

    def _round(self):
        """Measure, then put keys back where needed. True when the current keys are within the bound."""
        kept, start, hat, moved = self._measure()
        grew = self._grow_guards(moved) if moved is not None else 0
        bad = hat > self.tol * THIN_SAFETY
        if moved is None and not bad.any():
            return True
        added = self._add_back(kept, start, hat, bad) if bad.any() else 0
        if not (added or grew):
            raise _GiveUp("rounds")
        return False

    def _polish(self, phase, phases=3):
        """Try again without every third kept key inside the runs (past the guards); a key whose absence breaks the
        bound between its second neighbours on both sides comes back. Returns how many stayed out."""
        np = self.np
        kept = np.flatnonzero(self.keep)
        inner = np.zeros(len(self.frames), dtype=bool)
        for number, (a, b) in enumerate(self.runs):
            low, high = a + self.guard.get((number, 0), 1), b - self.guard.get((number, 1), 1)
            if high >= low:
                inner[low:high + 1] = True
        tries = kept[inner[kept]]
        trial = tries[np.searchsorted(kept, tries) % phases == phase]
        if not len(trial):
            return 0
        self.keep[trial] = False
        now, _start, hat, moved = self._measure()
        if moved is not None:
            self.keep[trial] = True
            return 0
        bad = self.gpos[hat > self.tol * THIN_SAFETY]
        if not len(bad):
            return len(trial)
        spot = np.searchsorted(now, trial)
        low = now[np.clip(spot - 2, 0, len(now) - 1)]
        high = now[np.clip(spot + 1, 0, len(now) - 1)]
        back = np.searchsorted(bad, high, side="right") > np.searchsorted(bad, low, side="left")
        self.keep[trial[back]] = True
        return int((~back).sum())

    def _settle(self):
        while not self._round():
            pass

    def _check_stored(self):
        """With every key still there, Blender must give the keys outside the runs the handles they have now. When
        it does not, they are out of date (set by a script, or by an older Blender) and writing the curve would
        change them: the group stays as it is. The handles found are where change detection starts."""
        np = self.np
        chosen = [np.arange(len(x)) for x in self.x]
        for channel, (left, right) in enumerate(self.handles_of(chosen)):
            stored_left, stored_right = self.stored[channel]
            if ((((left != stored_left).any(axis=1) & self.pin_left[channel])
                 | ((right != stored_right).any(axis=1) & self.pin_right[channel])).any()):
                raise _GiveUp("handles out of date")
            self.left[channel][:] = left
            self.right[channel][:] = right
        self.seen[:] = True

    def search(self):
        """Find the keys to remove. Raises _GiveUp when the group cannot be finished (it then stays as it was)."""
        if not self.runs:
            return
        self._check_stored()
        self._seed_guards()
        if not self._round():
            # the run moves: start again from a key every THIN_START_STEP frames, which needs far fewer rounds (each
            # one asks Blender for every curve's handles) than growing the keys from the run's ends
            for a, b in self.runs:
                self.keep[a:b + 1:THIN_START_STEP] = True
            self._settle()
        for _sweep in range(THIN_POLISH_SWEEPS):
            dropped = sum(self._polish(phase) for phase in range(3))
            self._settle()
            if not dropped:
                break
        self.worst = float(self.err.max()) if len(self.err) else 0.0

    def gone(self, channel):
        """Rows of the channel's table the search removes."""
        rows = self.rows[channel]
        return rows[~self.keep & (rows >= 0)]


# -- Blender side

def _thin_numpy():
    try:
        return _np()
    except ImportError as error:
        raise KeyOpsError("numpy is needed to thin keys and this Python has none. Nothing was changed.") from error


class _ThinScratch:
    """The thinner's temporary action. Its curves get each candidate set of keys, so Blender itself computes the
    handles they would have. Removed in close(); the only action the thinner ever removes."""

    NAME = "Animate thinning (temporary)"

    def __init__(self):
        bpy = _bpy()
        self.action = bpy.data.actions.new(self.NAME)
        slot = self.action.slots.new(id_type="OBJECT", name="Thinning")
        strip = self.action.layers.new("Thinning").strips.new(type="KEYFRAME")
        self.bag = strip.channelbag(slot, ensure=True)
        self.pool = []
        # what points.add() gives a new key: when that is Bezier with Auto Clamped handles (Blender 5.2 ignores the
        # preferences there), plain keys need only their frame and value written
        probe = self.bag.fcurves.new("thinning", index=0)
        self.pool.append(probe)
        probe.keyframe_points.add(1)
        made = probe.keyframe_points[0]
        plain = (made.interpolation == "BEZIER" and made.handle_left_type == "AUTO_CLAMPED"
                 and made.handle_right_type == "AUTO_CLAMPED")
        probe.keyframe_points.clear()
        self.plain_fields = ["co"] if plain else _PLAIN_FIELDS

    def curves(self, like):
        """One scratch curve per real curve, with its auto smoothing and extrapolation (both shape the handles)."""
        while len(self.pool) < len(like):
            self.pool.append(self.bag.fcurves.new("thinning", index=len(self.pool)))
        out = self.pool[:len(like)]
        for scratch, real in zip(out, like):
            scratch.auto_smoothing = real.auto_smoothing
            scratch.extrapolation = real.extrapolation
        return out

    def close(self):
        action, self.action = self.action, None
        if action is None:
            return
        try:
            _bpy().data.actions.remove(action)
        except ReferenceError:
            return   # it went with the file it was made in (another file was opened while a job ran)


def _scratch_handles(np, scratch, scratch_curves, tables, plain):
    """The search's handles(): the kept rows of each table on its scratch curve, update(), the handles back."""
    def handles(chosen):
        out = []
        for curve, table, rows, simple in zip(scratch_curves, tables, chosen, plain):
            points = curve.keyframe_points
            points.clear()
            points.add(len(rows))
            fields = scratch.plain_fields if simple else _ALL_FIELDS
            _write_table(points, {name: table[name][rows] for name in fields}, 0, fields)
            curve.update()
            left = np.empty(len(rows) * 2, dtype=np.float32)
            right = np.empty(len(rows) * 2, dtype=np.float32)
            points.foreach_get("handle_left", left)
            points.foreach_get("handle_right", right)
            out.append((left.reshape(-1, 2), right.reshape(-1, 2)))
        return out
    return handles


def _sorted_table(np, curve):
    table = _read_table(curve.keyframe_points)
    order = np.argsort(table["co"][:, 0], kind="stable")
    return {name: column[order] for name, column in table.items()}


def _rewrite(curve, table, keep=None):
    """The curve holds exactly the rows `keep` of `table` (all of them when None), every field, then update()."""
    rows = table if keep is None else {name: column[keep] for name, column in table.items()}
    points = curve.keyframe_points
    points.clear()
    points.add(len(rows["co"]))
    _write_table(points, rows, 0, _ALL_FIELDS)
    curve.update()


def _model_agrees(np, curve, model, xs, values):
    """True when FCurve.evaluate gives `model` at `xs`, within THIN_MODEL_EPS of the curve's value range."""
    scale = max(1.0, float(np.ptp(values))) if len(values) else 1.0
    real = np.array([curve.evaluate(float(x)) for x in xs], dtype=np.float64)
    return bool(np.all(np.abs(real - model) <= THIN_MODEL_EPS * scale))


def _sample(np, count, size):
    return np.unique(np.linspace(0, count - 1, min(count, size)).round().astype(np.int64))


class _ThinItem:
    """One group as Blender holds it: its curves (by array index), the frames the caller owns on each (None = any),
    the kind, tolerance, location scale and Euler order; after the search its tables and _ThinSearch, or the reason
    it was left alone."""

    __slots__ = ("path", "curves", "owned", "kind", "tol", "scale", "order", "reason", "tables", "search")

    def __init__(self, path, curves, owned, kind, tol, scale=1.0, order="XYZ", reason=None):
        self.path, self.curves, self.owned, self.kind, self.tol = path, curves, owned, kind, tol
        self.scale, self.order, self.reason = scale, order, reason
        self.tables = self.search = None


def _thin_group(np, item, scratch, frame_range):
    """Read and search one group (no key changes). Sets item.tables and item.search, or item.reason."""
    curves = item.curves
    if any(len(curve.modifiers) for curve in curves):
        item.reason = "modifiers"
        return
    if any(curve.lock for curve in curves):
        item.reason = "locked"
        return
    item.tables = [_sorted_table(np, curve) for curve in curves]
    movable = []
    for table, owned in zip(item.tables, item.owned):
        frames = table["co"][:, 0].astype(np.float64)
        if len(frames) > 1 and bool((np.diff(np.round(frames, 3)) <= 0.0).any()):
            item.reason = "keys on one frame"
            return
        ok = _thin_movable(np, table)
        if owned is not None:
            ok &= _near_any(np, frames, owned)
        if frame_range is not None:
            ok &= (frames >= frame_range[0] - FRAME_EPS) & (frames <= frame_range[1] + FRAME_EPS)
        movable.append(ok)
    if not all(ok.any() for ok in movable):
        return                                  # a frame can only go when every channel may lose its key there
    plain = [bool(_thin_movable(np, table).all()) for table in item.tables]
    search = _ThinSearch(np, item.kind, item.tables, movable, item.tol,
                         _scratch_handles(np, scratch, scratch.curves(curves), item.tables, plain),
                         [curve.auto_smoothing == "NONE" for curve in curves], item.scale, item.order)
    if not search.runs:
        return
    picks = _sample(np, len(search.gx), THIN_PRECHECK)
    for channel, curve in enumerate(curves):
        if not _model_agrees(np, curve, search.ref[channel, picks], search.gx[picks], search.y[channel]):
            item.reason = "model mismatch"
            return
    try:
        search.search()
    except _GiveUp as stop:
        item.reason = stop.args[0]
        return
    item.search = search


def _unchanged(np, curve, table):
    co = np.empty(len(curve.keyframe_points) * 2, dtype=np.float32)
    curve.keyframe_points.foreach_get("co", co)
    co = co.reshape(-1, 2)
    if len(co) != len(table["co"]):
        return False
    co = co[np.argsort(co[:, 0], kind="stable")]
    return bool((co == table["co"]).all())


def _thin_write(np, item):
    """Remove the keys item.search let go, then check the real curves: their handles must equal the ones Blender
    gave the scratch curves bit for bit, and FCurve.evaluate must equal the model. Otherwise the group's curves get
    every key back exactly ("post-check"). Returns the keys removed."""
    search = item.search
    written = []
    picks = _sample(np, len(search.gx), THIN_POSTCHECK)
    for channel, (curve, table) in enumerate(zip(item.curves, item.tables)):
        gone = search.gone(channel)
        if not len(gone):
            continue
        keep = np.ones(len(table["co"]), dtype=bool)
        keep[gone] = False
        _rewrite(curve, table, keep)
        written.append(channel)
        rows = np.flatnonzero(keep)
        left = np.empty(len(rows) * 2, dtype=np.float32)
        right = np.empty(len(rows) * 2, dtype=np.float32)
        curve.keyframe_points.foreach_get("handle_left", left)
        curve.keyframe_points.foreach_get("handle_right", right)
        if (not (left.reshape(-1, 2) == search.left[channel][rows]).all()
                or not (right.reshape(-1, 2) == search.right[channel][rows]).all()
                or not _model_agrees(np, curve, search.cand[channel, picks], search.gx[picks], search.y[channel])):
            for back in written:
                _rewrite(item.curves[back], item.tables[back])
            item.reason = "post-check"
            item.search = None
            return 0
    return sum(len(search.gone(channel)) for channel in written)


def _thin_steps(np, items, frame_range):
    """The thinning as job steps: one yield per group (reading and searching it); the keys change only after the
    last yield. Stopped at a yield (Esc), nothing has changed and the temporary action is gone. Returns Thinned."""
    spent = 0.0
    mark = time.perf_counter()
    scratch = None
    try:
        for item in items:
            if item.reason is None:
                if scratch is None:
                    scratch = _ThinScratch()
                _thin_group(np, item, scratch, frame_range)
            spent += time.perf_counter() - mark
            yield
            mark = time.perf_counter()
        if scratch is not None:
            scratch.close()
        for item in items:
            if item.search is not None:
                for curve, table in zip(item.curves, item.tables):
                    if not _unchanged(np, curve, table):
                        raise KeyOpsError("The keys of %r changed while Animate was thinning them. Nothing was "
                                          "changed; try again." % item.path)
        removed = sum(_thin_write(np, item) for item in items if item.search is not None)
    finally:
        if scratch is not None:
            scratch.close()
    after = sum(len(curve.keyframe_points) for item in items for curve in item.curves)
    worst = {"deg": 0.0, "mm": 0.0, "scale": 0.0, "value": 0.0}
    for item in items:
        if item.search is None:
            continue
        if item.kind in _ROTATIONS:
            worst["deg"] = max(worst["deg"], math.degrees(item.search.worst))
        elif item.kind == "location":
            worst["mm"] = max(worst["mm"], item.search.worst * 1000.0)
        else:
            unit = "scale" if item.kind == "scale" else "value"
            worst[unit] = max(worst[unit], item.search.worst)
    skipped = [(item.path, item.reason) for item in items if item.reason is not None]
    spent += time.perf_counter() - mark
    return Thinned(after + removed, after, sum(len(item.curves) for item in items), len(items), worst, skipped,
                   spent)


def _run_frames(np, runs):
    """decode_runs(runs) as one numpy array (a 900-frame bake on 584 curves: no Python loop per frame)."""
    parts = [run[0] + run[2] * np.arange(_run_size(run), dtype=np.float64) for run in runs]
    return np.sort(np.round(np.concatenate(parts), 4)) if parts else np.empty(0)


def _drain(steps):
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def _range(frame_range):
    if frame_range is None:
        return None
    low, high = float(frame_range[0]), float(frame_range[1])
    if not (math.isfinite(low) and math.isfinite(high)) or high < low:
        raise ValueError("frame_range must be (first, last) with first <= last, not %r" % (frame_range,))
    return low, high


def _complete(needed, indices):
    """None when a group with these array indices can be thinned, else the reason it cannot: a rotation needs all
    its channels (the angle between two rotations depends on every one)."""
    if needed and sorted(indices) != list(range(needed)):
        return "incomplete rotation"
    return None


def _world_scale(owner, data_path):
    """What one unit of a location channel is in world units: the armature's world scale for a bone's channel (the
    pose scale of parent bones is left out), the parent's for an object's own."""
    matrix = None
    if split_bone_path(data_path)[0] is not None:
        matrix = getattr(owner, "matrix_world", None)
    elif getattr(owner, "parent", None) is not None:
        matrix = owner.parent.matrix_world @ owner.matrix_parent_inverse
    if matrix is None:
        return 1.0
    return max(abs(value) for value in matrix.to_scale())


def _rotation_order(owner, data_path):
    """The Euler order of the bone or object a rotation_euler path belongs to ('XYZ' when it is not an Euler mode:
    Blender then reads those channels as XYZ)."""
    name, _rest = split_bone_path(data_path)
    holder = owner
    if name is not None:
        pose = getattr(owner, "pose", None)
        holder = pose.bones.get(name) if pose is not None else None
    mode = getattr(holder, "rotation_mode", "XYZ") if holder is not None else "XYZ"
    return mode if len(mode) == 3 and set(mode) == set("XYZ") else "XYZ"


def thin_fcurves_steps(curves, tol_deg=THIN_TOL_DEG, tol_mm=THIN_TOL_MM, tol_scale=None, tol_value=None,
                       frame_range=None, world_scale=1.0, rotation_mode="XYZ"):
    """thin_fcurves as job steps (one yield per group; keys change only after the last yield). Returns Thinned."""
    np = _thin_numpy()
    span = _range(frame_range)
    groups = {}
    order = []
    for curve in curves:
        action = curve.id_data
        _editable(action)
        key = (action.as_pointer() if action is not None else 0, curve.data_path)
        for group in groups.setdefault(key, []):
            if curve.array_index not in group:
                group[curve.array_index] = curve
                break
        else:
            groups[key].append({curve.array_index: curve})
            order.append((curve.data_path, key, len(groups[key]) - 1))
    items = []
    for path, key, number in sorted(order, key=lambda entry: (entry[0], entry[1][0], entry[2])):
        kind, needed = _thin_kind(path)
        tol = _thin_tolerance(kind, tol_deg, tol_mm, tol_scale, tol_value)
        if tol is None:
            continue
        group = groups[key][number]
        mode = rotation_mode(path) if callable(rotation_mode) else rotation_mode
        items.append(_ThinItem(path, [group[index] for index in sorted(group)], [None] * len(group), kind, tol,
                               world_scale, mode or "XYZ", _complete(needed, sorted(group))))
    return (yield from _thin_steps(np, items, span))


def thin_fcurves(curves, tol_deg=THIN_TOL_DEG, tol_mm=THIN_TOL_MM, tol_scale=None, tol_value=None,
                 frame_range=None, world_scale=1.0, rotation_mode="XYZ"):
    """Thin plain F-curves (no ledger). Curves with one data path on one action form a group (a rotation's channels
    share their kept frames). rotation_mode: the Euler order, or callable(data_path) -> order. Returns Thinned."""
    return _drain(thin_fcurves_steps(curves, tol_deg, tol_mm, tol_scale, tol_value, frame_range, world_scale,
                                     rotation_mode))


def thin_owned_steps(owner, feature, tol_deg=THIN_TOL_DEG, tol_mm=THIN_TOL_MM, frame_range=None, paths=None,
                     tol_scale=None, tol_value=None):
    """thin_owned as job steps (one yield per group; keys change only after the last yield). Returns Thinned."""
    if not isinstance(feature, str) or not feature:
        raise ValueError("thin_owned needs a feature name")
    np = _thin_numpy()
    span = _range(frame_range)
    action, slot = _target(owner)
    items = []
    if action is not None:
        _editable(action)
        ledger = _load(action, slot)
        test = _path_test(paths)
        wanted = {}
        for (path, index), owners in ledger.curves.items():
            record = owners.get(feature)
            if record is None or not record.frames or (test is not None and not test(path)):
                continue
            wanted.setdefault(path, {})[index] = _run_frames(np, record.frames.runs)
        bag = channelbag(owner) if wanted else None
        found = {}
        for curve in (bag.fcurves if bag is not None else ()):
            if curve.data_path in wanted:
                found.setdefault(curve.data_path, []).append(curve)
        for path in sorted(wanted):
            kind, needed = _thin_kind(path)
            tol = _thin_tolerance(kind, tol_deg, tol_mm, tol_scale, tol_value)
            group = sorted(found.get(path, []), key=lambda curve: curve.array_index)
            if tol is None or not group:
                continue
            owned = [wanted[path].get(curve.array_index, []) for curve in group]
            scale = _world_scale(owner, path) if kind == "location" else 1.0
            order = _rotation_order(owner, path) if kind == "euler" else "XYZ"
            items.append(_ThinItem(path, group, owned, kind, tol, scale, order,
                                   _complete(needed, [curve.array_index for curve in group])))
    return (yield from _thin_steps(np, items, span))


def thin_owned(owner, feature, tol_deg=THIN_TOL_DEG, tol_mm=THIN_TOL_MM, frame_range=None, paths=None,
               tol_scale=None, tol_value=None):
    """Thin the keys `feature` owns on the owner's curves (inside frame_range, on `paths`, when given). The ledger
    is not changed: a removed key is a hole of the feature, so Clear still gives back exactly what lay beneath, and
    Update (Writer replace=True) works as before. Returns Thinned."""
    return _drain(thin_owned_steps(owner, feature, tol_deg, tol_mm, frame_range, paths, tol_scale, tol_value))
