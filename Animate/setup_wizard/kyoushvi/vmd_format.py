# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""VMD (MikuMikuDance motion) files: read them and evaluate their keys. No bpy (ROADMAP-10 Q-27).

The upstream utility (setup_wizard/utilites/vmd_motion.py) reads VMD through MMD Tools (core.vmd.File) and needs
that add-on installed. Animate reads the same binary layout itself, so the import works with or without MMD Tools;
tests/kyoushvi/q27_vmd_format_test.py checks that both readers give the same keys when MMD Tools is installed.

Layout (all little endian; names are cp932 (Shift JIS), cut at the first NUL after the first byte):
    header      30 bytes signature ("Vocaloid Motion Data 0002", or "... file" for the old v1), model name 20 bytes
                (10 bytes in v1)
    bones       uint32 count, then per key: name 15, frame uint32, location 3 floats, rotation 4 floats (x y z w),
                interpolation 64 bytes (row 0 holds X_x1 Y_x1 Z_x1 R_x1 X_y1 ... R_y2: curve c has x1 = b[c],
                y1 = b[4 + c], x2 = b[8 + c], y2 = b[12 + c]; the other rows repeat it shifted)
    morphs      uint32 count, then per key: name 15, frame uint32, weight float
    camera      uint32 count, then per key: frame uint32, distance float, location 3 floats, rotation 3 floats
                (radians), interpolation 24 bytes (6 curves X Y Z R D V, each x1 x2 y1 y2), view angle uint32 (degrees),
                orthographic flag byte (0 = perspective)
    light       uint32 count, then 28 bytes per key (read past, not used)
    self shadow uint32 count, then 9 bytes per key (read past, not used)
    properties  uint32 count, then per key: frame uint32, visible byte, uint32 n, n x (IK name 20, enabled byte)
The sections after the morphs are optional: a motion file written by an old tool ends early, as MMD Tools allows.

Values stay in MMD's own coordinates (left handed, Y up, the model faces -Z, units of MMD: about 8 cm). The move to
Blender's axes is motion_import's.
"""
import math
import struct
from collections import namedtuple

SIGN_V2 = b"Vocaloid Motion Data 0002"
SIGN_V1 = b"Vocaloid Motion Data file"
VMD_FPS = 30.0   # every VMD key frame number counts frames at 30 per second

BoneKey = namedtuple("BoneKey", "frame location rotation curves")   # rotation (x, y, z, w); curves 4 x (x1, y1, x2, y2)
MorphKey = namedtuple("MorphKey", "frame weight")
CameraKey = namedtuple("CameraKey", "frame distance location rotation curves fov perspective")   # curves 6 x 4
PropertyKey = namedtuple("PropertyKey", "frame visible ik")   # ik: {IK bone name: enabled}
LINEAR = (20, 20, 107, 107)   # the curve MMD writes for "linear" (any x1 == y1 and x2 == y2 is a straight line)


class VMDError(ValueError):
    """The file is not a VMD motion, or it is cut short inside the bone or morph keys."""


class Motion:
    """A VMD file's keys: bones {name: [BoneKey]}, morphs {name: [MorphKey]}, camera [CameraKey] and properties
    [PropertyKey], each list sorted by frame (one key per frame: a later duplicate wins, as in MMD)."""

    def __init__(self, model_name="", bones=None, morphs=None, camera=None, properties=None, version=2):
        self.model_name = model_name
        self.version = version
        self.bones = bones or {}
        self.morphs = morphs or {}
        self.camera = camera or []
        self.properties = properties or []

    def last_frame(self, parts=("bones", "morphs", "camera")):
        """The highest key frame of the given parts (0 when they hold no key)."""
        last = 0
        for part in parts:
            value = getattr(self, part)
            lists = value.values() if isinstance(value, dict) else [value]
            for keys in lists:
                if keys:
                    last = max(last, keys[-1].frame)
        return last

    def is_camera(self):
        """True for a camera motion (Camera.vmd): camera keys and no bone or morph key."""
        return bool(self.camera) and not any(self.bones.values()) and not any(self.morphs.values())


def decode_name(raw):
    """A VMD name (bytes) as text: cut at the first NUL after the first byte, cp932. MMD marks a name it could not
    encode with a NUL first byte; that byte reads as U+FFFD, like MMD Tools does."""
    end = raw.find(b"\x00", 1)
    if end != -1:
        raw = raw[:end]
    if raw[:1] == b"\x00":
        return "�" + raw[1:].decode("cp932", errors="replace").replace("?", "�")
    return raw.decode("cp932", errors="replace")


def _sorted(keys):
    """Keys sorted by frame with one key per frame (the last one read wins)."""
    by_frame = {}
    for key in keys:
        by_frame[key.frame] = key
    return [by_frame[frame] for frame in sorted(by_frame)]


def _clamp_curve(values):
    """A VMD curve's control points kept inside 0..127 (a byte read as signed can come out negative)."""
    return tuple(min(127, max(0, int(v))) for v in values)


def parse(data):
    """A Motion from the bytes of a .vmd file. Raises VMDError when it is not one."""
    if len(data) < 50:
        raise VMDError("The file is too short to be a VMD motion")
    signature = data[:30]
    if signature.startswith(SIGN_V2):
        version, name_size = 2, 20
    elif signature.startswith(SIGN_V1):
        version, name_size = 1, 10
    else:
        raise VMDError("Not a VMD motion file (the signature is %r)" % signature[:25])
    offset = 30
    model_name = decode_name(data[offset:offset + name_size])
    offset += name_size
    size = len(data)

    def count_at(pos):
        if pos + 4 > size:
            return None, pos
        return struct.unpack_from("<I", data, pos)[0], pos + 4

    bones = {}
    count, offset = count_at(offset)
    if count is None:
        raise VMDError("The file ends before its bone keys")
    if offset + count * 111 > size:
        raise VMDError("The file ends inside its bone keys (%d keys announced)" % count)
    bone_struct = struct.Struct("<15sI3f4f64b")
    for _ in range(count):
        raw = bone_struct.unpack_from(data, offset)
        offset += 111
        interp = raw[9:]
        curves = tuple(_clamp_curve((interp[c], interp[4 + c], interp[8 + c], interp[12 + c])) for c in range(4))
        rotation = raw[5:9]
        if not any(rotation):
            rotation = (0.0, 0.0, 0.0, 1.0)
        bones.setdefault(decode_name(raw[0]), []).append(BoneKey(raw[1], raw[2:5], rotation, curves))

    morphs = {}
    count, offset = count_at(offset)
    if count is not None:
        if offset + count * 23 > size:
            raise VMDError("The file ends inside its morph keys (%d keys announced)" % count)
        morph_struct = struct.Struct("<15sIf")
        for _ in range(count):
            name, frame, weight = morph_struct.unpack_from(data, offset)
            offset += 23
            morphs.setdefault(decode_name(name), []).append(MorphKey(frame, weight))

    camera = []
    count, offset = count_at(offset)
    if count is not None and offset + count * 61 <= size:
        camera_struct = struct.Struct("<If3f3f24bIB")
        for _ in range(count):
            raw = camera_struct.unpack_from(data, offset)
            offset += 61
            interp = raw[8:32]
            # per curve x1 x2 y1 y2 in the file; kept here as (x1, y1, x2, y2) like the bone curves
            curves = tuple(_clamp_curve((interp[4 * c], interp[4 * c + 2], interp[4 * c + 1], interp[4 * c + 3]))
                           for c in range(6))
            camera.append(CameraKey(raw[0], raw[1], raw[2:5], raw[5:8], curves, raw[32], raw[33] == 0))
    else:
        count = None

    properties = []
    if count is not None:
        for width in (28, 9):   # light, self shadow: read past
            count, offset = count_at(offset)
            if count is None or offset + count * width > size:
                count = None
                break
            offset += count * width
    if count is not None:
        count, offset = count_at(offset)
        for _ in range(count or 0):
            if offset + 9 > size:
                break
            frame, visible, links = struct.unpack_from("<IBI", data, offset)
            offset += 9
            if offset + links * 21 > size:
                break
            states = {}
            for _link in range(links):
                states[decode_name(data[offset:offset + 15])] = data[offset + 20] != 0
                offset += 21
            properties.append(PropertyKey(frame, visible != 0, states))

    return Motion(model_name, {name: _sorted(keys) for name, keys in bones.items()},
                  {name: _sorted(keys) for name, keys in morphs.items()}, _sorted(camera), _sorted(properties),
                  version)


def read(path):
    """A Motion from a .vmd file on disk."""
    with open(path, "rb") as handle:
        return parse(handle.read())


# ---------------------------------------------------------------- evaluating keys
def bezier_progress(curve, t):
    """How far a VMD curve (x1, y1, x2, y2 in 0..127) is at time share `t` (0..1): solve x(s) = t, return y(s)."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    x1, y1, x2, y2 = (value / 127.0 for value in curve)
    if x1 == y1 and x2 == y2:
        return t
    low, high = 0.0, 1.0
    s = t
    for _ in range(40):   # x(s) rises monotonically on 0..1 for control points inside 0..1: bisect to 1e-12
        u = 1.0 - s
        x = 3.0 * u * u * s * x1 + 3.0 * u * s * s * x2 + s * s * s
        if abs(x - t) < 1e-12:
            break
        if x < t:
            low = s
        else:
            high = s
        s = 0.5 * (low + high)
    u = 1.0 - s
    return 3.0 * u * u * s * y1 + 3.0 * u * s * s * y2 + s * s * s


def _span(keys, frame):
    """(index of the key at or before `frame`, index after) in a sorted key list: (i, i) outside or on a key."""
    low, high = 0, len(keys) - 1
    if frame <= keys[0].frame:
        return 0, 0
    if frame >= keys[high].frame:
        return high, high
    while high - low > 1:
        middle = (low + high) // 2
        if keys[middle].frame <= frame:
            low = middle
        else:
            high = middle
    if keys[low].frame == frame:
        return low, low
    return low, high


def slerp(first, second, factor):
    """Spherical blend of two quaternions given as (x, y, z, w), along the shorter way (MMD blends bones so)."""
    dot = sum(a * b for a, b in zip(first, second))
    if dot < 0.0:
        second = tuple(-v for v in second)
        dot = -dot
    if dot > 0.9995:
        mixed = [a + (b - a) * factor for a, b in zip(first, second)]
    else:
        angle = math.acos(min(1.0, dot))
        sin = math.sin(angle)
        one, two = math.sin((1.0 - factor) * angle) / sin, math.sin(factor * angle) / sin
        mixed = [a * one + b * two for a, b in zip(first, second)]
    length = math.sqrt(sum(v * v for v in mixed)) or 1.0
    return tuple(v / length for v in mixed)


def bone_at(keys, frame):
    """(location, rotation (x, y, z, w)) of a bone track at a (fractional) VMD frame. The curves of the later key
    shape the way from the earlier one, per axis, as in MMD."""
    low, high = _span(keys, frame)
    first = keys[low]
    if low == high:
        return tuple(first.location), tuple(first.rotation)
    second = keys[high]
    t = (frame - first.frame) / float(second.frame - first.frame)
    curves = second.curves
    location = tuple(a + (b - a) * bezier_progress(curves[axis], t)
                     for axis, (a, b) in enumerate(zip(first.location, second.location)))
    return location, slerp(first.rotation, second.rotation, bezier_progress(curves[3], t))


def morph_at(keys, frame):
    """A morph track's weight at a (fractional) VMD frame: straight lines between keys, as in MMD."""
    low, high = _span(keys, frame)
    first = keys[low]
    if low == high:
        return float(first.weight)
    second = keys[high]
    t = (frame - first.frame) / float(second.frame - first.frame)
    return float(first.weight + (second.weight - first.weight) * t)


def camera_at(keys, frame):
    """(distance, location, rotation, fov degrees, perspective) of the camera at a (fractional) VMD frame. Two keys
    one frame apart are a cut: the earlier one holds until the later frame (MMD Tools keys them CONSTANT)."""
    low, high = _span(keys, frame)
    first = keys[low]
    if low == high or keys[high].frame - first.frame <= 1:
        return first.distance, tuple(first.location), tuple(first.rotation), float(first.fov), first.perspective
    second = keys[high]
    t = (frame - first.frame) / float(second.frame - first.frame)
    curves = second.curves
    location = tuple(a + (b - a) * bezier_progress(curves[axis], t)
                     for axis, (a, b) in enumerate(zip(first.location, second.location)))
    turn = bezier_progress(curves[3], t)
    rotation = tuple(a + (b - a) * turn for a, b in zip(first.rotation, second.rotation))
    distance = first.distance + (second.distance - first.distance) * bezier_progress(curves[4], t)
    fov = first.fov + (second.fov - first.fov) * bezier_progress(curves[5], t)
    return distance, location, rotation, fov, first.perspective


def ik_enabled(properties, name, frame):
    """Whether the IK bone `name` is on at a VMD frame (the latest property key at or before it; on when none)."""
    state = True
    for key in properties:
        if key.frame > frame:
            break
        if name in key.ik:
            state = key.ik[name]
    return state


def ik_switch_frames(properties, name):
    """[(frame, enabled)] where the property keys change IK bone `name` (the first key always counts)."""
    out, last = [], None
    for key in properties:
        if name in key.ik and key.ik[name] != last:
            out.append((key.frame, key.ik[name]))
            last = key.ik[name]
    return out
