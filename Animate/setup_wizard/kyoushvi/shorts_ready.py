# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shorts Ready: one click from a set-up character to a scene ready to render for short video.

Creates (or reuses) one camera, frames the character for the chosen format and framing,
and sets resolution and MP4 output. Once Make Shot Ready has made the camera, changing the
format or framing re-frames at once; Fast Render and Show Safe Area only change the size or the
overlay. Before that the choices only wait for the button (spec R2). The frame rate is not Make Shot
Ready's: Shot options sets it right away (the one place it is set) and nothing else moves with it.

The MP4 carries sound (S1-80): H.264 at CRF High with the Good preset, AAC 48 kHz 192 kbps stereo.
What plays in it is decided by song.py (the Song slot mutes the vocal stem and the reference sound
while rendering).

The user's camera is kept (S1-81). After placing the camera, its matrix and lens are stored on it
(ky_auto_matrix, ky_auto_lens, ky_shot_applied). A camera that differs from what Animate last wrote
(moved, turned, zoomed, shifted, parented, or keyframed) is the user's: it is never moved again, and
for another format or framing only the lens (or ortho scale) and the lens shift adapt. The user's own
composition is remembered with the format it was made in (ky_shot_user), so going back to that format
gives exactly the user's lens and shift. Reframe hands the camera back to Animate.

Shot camera v2 (Q-22, findings SETUP-05, PRODUCT-05, PRODUCT-V2):
- What is framed: every character that is in the render (not the picked one alone), over every frame of the
  scene's range, not the frame the playhead is on. A character is the box of its weighted deform bones (DEF-
  bones and the game's own deform chains such as hair) at that frame, grown by a rest-pose margin: how far its
  meshes reach past those bones in the rest pose (hair top, soles, skirt). A rig without weighted deform bones is
  framed by its evaluated meshes' bounding boxes.
- Where it may sit: the 9:16 safe zone is asymmetric (the platforms' button column on the right, the caption at
  the bottom, the title bar at the top), so the character sits a little left of the centre.
- How it is filmed: the Angle presets Hero (low, looking up a little, 35 mm), Mid (chest height, 50 mm),
  Close-up (85 mm from just above the eyes) and Low 3/4, plus Flat (the level front view from before Q-22).
  Auto picks Hero for Full Body, Mid for Half Body and Close-up for Face. The camera is placed by solving where
  it can stand closest to the characters with every sampled point inside the safe zone (fit_position), so any
  angle frames exactly.
- Camera moves (push-in, orbit, follow, handheld, beat zoom) are camera_moves.py's; their keys belong to the
  keyops feature "shot", so a camera whose keys are all Animate's is still Animate's to place (camera_kind).
- In render: this character / all (shot_extras.set_cast).

Line weight (Q-23, finding SETUP-11): Make Shot Ready points every outline modifier's Camera input at the shot
camera, and for outline groups that offer it (WuWa's 'WW - Outlines': Screen Space Switch and the distance clamps)
sets the outline's distance multiplier from the camera's distance to the face, the lens, the render size and the
mesh's own outline weight on the cheek (line_weight), so the cheek line is about LINE_PX pixels whatever the framing
and whatever the character (line_multiplier). What the outline had before is kept on
the mesh (ky_outline_base) and Even Line Weight off puts it back.

Spec: docs/kyoushvi/specs/F1.3.md, S1-80.md, S1-81.md, Q-22.md, Q-23.md.
"""
import json
import math
import re

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Vector

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi.anim_utils import action_fcurves

CAMERA_NAME = "Animate Shot Camera"

FORMATS = {  # label -> (width, height)
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "3:4": (1080, 1440),
    "16:9": (1920, 1080),
}
# Share of the character's height, measured from the top, that each framing shows.
FRAMINGS = {"FULL": 1.0, "HALF": 0.5, "FACE": 0.16}
_LENS = {"FULL": 50.0, "HALF": 50.0, "FACE": 85.0}   # the Flat angle's lenses (and every camera before Q-22)
_SENSOR = 36.0
# Free space kept around the subject as a share of the frame: (left, right, top, bottom). 9:16 platforms (TikTok,
# Reels, Shorts) put a column of buttons down the right (about 15 % of the width), the caption and music bar along the
# bottom (about 20 %) and a title bar along the top (about 10 %); the margins stay a little inside that so a move's
# in-between frames and the handheld wobble keep the character clear of them too.
_MARGINS = {"9:16": (0.07, 0.18, 0.12, 0.23)}
_DEFAULT_MARGINS = (0.06, 0.06, 0.06, 0.06)
# What Make Shot Ready used before Q-22, (sides, top, bottom): only to recognise a camera an older version placed.
_LEGACY_MARGINS = {"9:16": (0.06, 0.10, 0.16)}
_LEGACY_DEFAULT_MARGINS = (0.06, 0.06, 0.06)
_FAST_SAMPLES = 16

# Angle presets: (turn around the character in degrees, + towards its left side; tilt in degrees, + looks up;
# lens in mm, None = the Flat lenses per framing). The camera height is not part of a preset: a camera that looks
# up while it frames the whole character sits low on its own, which is what makes the Hero shot.
ANGLES = {
    "HERO": (8.0, 9.0, 35.0),
    "MID": (0.0, 2.0, 50.0),
    "CLOSE": (0.0, -4.0, 85.0),
    "LOW34": (35.0, 12.0, 40.0),
    "FLAT": (0.0, 0.0, None),
}
AUTO_ANGLE = {"FULL": "HERO", "HALF": "MID", "FACE": "CLOSE"}
_MAX_SAMPLES = 400        # frames sampled for the framing; a longer range is sampled evenly (ends included)
_NEAR_CAMERA = 0.15       # metres: the camera never comes closer than this to any part of a character
_GROUND_CLEARANCE = 0.15  # metres: Animate's camera stays this far above the characters' lowest point (the floor)
# B-17: the face framing is placed on the eyes, not on the top of the bounding box (horns, ears or tall
# hair pushed the face out of the shot). Anime bodies are about 7 heads tall with the eyes mid-head.
_EYE_BONES = re.compile(r"^(ORG-|DEF-)?eye[._][LR]$|eyeball", re.IGNORECASE)
_HEADS_TO_EYES = 6.5
_FACE_BELOW, _FACE_ABOVE = 0.62, 0.55   # share of a head shown below / above the eyes


def _subject(scene):
    """World-space (low, high) corners of the character to frame, and its rig; or None."""
    rig = pm.scene_rig(scene, bpy.context.view_layer)
    if rig is None:
        return None
    points = [obj.matrix_world @ Vector(corner)
              for obj in pm.character_meshes(scene, [rig]) for corner in obj.bound_box]
    if not points:
        return None
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high, rig


def _face_box(rig, low, high):
    """Chin to crown around the eyes, about as wide as tall; None when the rig has no eye bones."""
    eyes = [rig.matrix_world @ bone.head for bone in rig.pose.bones if _EYE_BONES.search(bone.name)]
    if not eyes:
        return None
    eye = sum(eyes, Vector()) / len(eyes)
    head = max(eye.z - low.z, 0.3) / _HEADS_TO_EYES
    bottom, top = eye.z - _FACE_BELOW * head, eye.z + _FACE_ABOVE * head
    # NTE heads have the eyes lower than mid-head: when the head control spans the head, keep its tip in.
    control = rig.pose.bones.get("head")
    if control is not None:
        crown = (rig.matrix_world @ control.tail).z
        if crown > eye.z + 0.05:
            top = max(top, crown)
    top = min(top, high.z)
    half = (top - bottom) * 0.55
    return Vector((eye.x - half, low.y, bottom)), Vector((eye.x + half, high.y, top))


def _target_box(low, high, framing, rig=None):
    """The part of the character the framing shows: the top share of its height (the face for FACE)."""
    if framing == "FACE" and rig is not None:
        face = _face_box(rig, low, high)
        if face is not None:
            return face
    height = (high.z - low.z) * FRAMINGS[framing]
    bottom = high.z - height
    if framing == "FACE":
        # A head is narrower than the shoulders: keep the box about as wide as it is tall.
        centre_x = (low.x + high.x) / 2
        half = min((high.x - low.x) / 2, height * 0.6)
        return Vector((centre_x - half, low.y, bottom)), Vector((centre_x + half, high.y, high.z))
    return Vector((low.x, low.y, bottom)), high.copy()


def _half_angles(lens, width, height):
    """Half field-of-view tangents (horizontal, vertical); the longer side uses the full sensor."""
    longer = _SENSOR / 2.0 / lens
    if width >= height:
        return longer, longer * height / width
    return longer * width / height, longer


def _legacy_fit(low, high, ratio, lens):
    """(aim point, distance from the subject's front) that Make Shot Ready used before Q-22: a level front view
    of one box with symmetric side margins. Kept to recognise cameras that version placed."""
    width, height = FORMATS[ratio]
    side, top, bottom = _LEGACY_MARGINS.get(ratio, _LEGACY_DEFAULT_MARGINS)
    tan_x, tan_y = _half_angles(lens, width, height)
    box_width, box_height = high.x - low.x, high.z - low.z
    # The frame must be this large at the subject so the box fills what the margins leave free.
    frame_width = box_width / (1.0 - 2.0 * side)
    frame_height = box_height / (1.0 - top - bottom)
    distance = max(frame_width / 2.0 / tan_x, frame_height / 2.0 / tan_y)
    visible_height = 2.0 * distance * tan_y
    # Shift the aim so the bottom margin is larger than the top one where the format asks for it.
    centre_z = (low.z + high.z) / 2.0 + (top - bottom) / 2.0 * visible_height
    return Vector(((low.x + high.x) / 2.0, low.y, centre_z)), distance


def camera_fcurves(camera):
    """F-curves animating the camera object."""
    return action_fcurves(camera)


# ---------------------------------------------------------------- what the shot frames (Q-22)
def margins_for(ratio):
    """(left, right, top, bottom) free share of the frame for the format."""
    return _MARGINS.get(ratio, _DEFAULT_MARGINS)


def _collection_parents():
    parents = {}
    for collection in bpy.data.collections:
        for child in collection.children:
            parents.setdefault(child.name, []).append(collection)
    return parents


def _collection_renders(collection, parents, seen=None):
    """False when this collection or every path up to the scene hides it from the render."""
    if collection.hide_render:
        return False
    above = parents.get(collection.name)
    if not above:
        return True   # the scene's master collection (or one only linked there)
    seen = seen or set()
    seen.add(collection.name)
    return any(_collection_renders(parent, parents, seen) for parent in above if parent.name not in seen)


def renders(obj, view_layer=None, parents=None):
    """True when the object shows in a render of this view layer: not hidden from the render itself, in the view
    layer (not in an excluded collection) and in at least one collection that renders."""
    view_layer = view_layer or bpy.context.view_layer
    if obj.hide_render or obj.name not in view_layer.objects:
        return False
    parents = parents if parents is not None else _collection_parents()
    return any(_collection_renders(collection, parents) for collection in obj.users_collection)


def character_renders(scene, rig, view_layer=None, parents=None):
    """True when at least one of the character's meshes shows in the render."""
    return any(renders(mesh, view_layer, parents) for mesh in pm.character_meshes(scene, [rig]))


def in_render(scene, view_layer=None):
    """The characters the shot frames: every one in the render; the picked one when none renders."""
    from setup_wizard.kyoushvi import character
    view_layer = view_layer or bpy.context.view_layer
    parents = _collection_parents()
    found = [rig for rig in character.all_rigs(scene) if character_renders(scene, rig, view_layer, parents)]
    if found:
        picked = pm.scene_rig(scene, view_layer)
        if picked in found:   # the picked character first: its facing turns the camera
            found.remove(picked)
            found.insert(0, picked)
        return found
    rig = pm.scene_rig(scene, view_layer)
    return [rig] if rig is not None else []


def _array(values, rows):
    import numpy as np
    return np.asarray(values, dtype=np.float64).reshape(rows, 3)


def _to_world(matrix, points):
    """numpy (n, 3) points through a 4x4 mathutils matrix."""
    import numpy as np
    m = np.asarray([list(row) for row in matrix], dtype=np.float64)
    return points @ m[:3, :3].T + m[:3, 3]


class _Probe:
    """What one character's box is made of: its weighted deform bones and how far its meshes reach past them in
    the rest pose; or its meshes' evaluated bounding boxes when it has no weighted deform bones."""

    def __init__(self, scene, rig, view_layer):
        import numpy as np
        self.rig = rig
        parents = _collection_parents()
        meshes = [mesh for mesh in pm.character_meshes(scene, [rig]) if renders(mesh, view_layer, parents)]
        self.meshes = meshes or pm.character_meshes(scene, [rig])
        weighted = {group.name for mesh in self.meshes for group in mesh.vertex_groups}
        bones = rig.pose.bones
        self.count = len(bones)
        self.deform = np.asarray([i for i, bone in enumerate(bones) if bone.bone.use_deform and bone.name in weighted],
                                 dtype=np.int64)
        self.eyes = [bone for bone in bones if _EYE_BONES.search(bone.name)]
        self.head = bones.get("head")
        rest_world = rig.matrix_world.copy()
        scale = sum(rest_world.to_scale()) / 3.0
        inverse = rest_world.inverted()
        mesh_low, mesh_high = None, None
        for mesh in self.meshes:
            count = len(mesh.data.vertices) if mesh.type == "MESH" else 0
            if not count:
                continue
            flat = np.empty(count * 3, dtype=np.float64)
            mesh.data.vertices.foreach_get("co", flat)
            local = _to_world(inverse @ mesh.matrix_world, flat.reshape(count, 3))
            low, high = local.min(axis=0), local.max(axis=0)
            mesh_low = low if mesh_low is None else np.minimum(mesh_low, low)
            mesh_high = high if mesh_high is None else np.maximum(mesh_high, high)
        self.height = float((mesh_high[2] - mesh_low[2]) * scale) if mesh_low is not None else 0.0
        self.margins = (0.0, 0.0, 0.0)   # (sides, top, bottom) in metres
        self.rest_eye_height = 0.0
        if mesh_low is not None and len(self.deform):
            data = rig.data.bones
            rest = np.asarray([tuple(data[bones[i].name].head_local) for i in self.deform]
                              + [tuple(data[bones[i].name].tail_local) for i in self.deform], dtype=np.float64)
            bone_low, bone_high = rest.min(axis=0), rest.max(axis=0)
            side = max(0.0, float(max(bone_low[0] - mesh_low[0], mesh_high[0] - bone_high[0],
                                      bone_low[1] - mesh_low[1], mesh_high[1] - bone_high[1])))
            top = max(0.0, float(mesh_high[2] - bone_high[2]))
            bottom = max(0.0, float(bone_low[2] - mesh_low[2]))
            # Only meshes that render count (a helper hidden from the render is left out above), so a large margin
            # is real: a mesh that reaches far past the bones it is weighted to (a skirt, a box skinned to the chest).
            self.margins = tuple(value * scale for value in (side, top, bottom))
        if mesh_low is not None and self.eyes:
            eye_z = sum(data_bone.head_local.z for data_bone in (rig.data.bones[b.name] for b in self.eyes))
            self.rest_eye_height = (eye_z / len(self.eyes) - mesh_low[2]) * scale

    def box(self):
        """(low, high) world corners of the character now (after frame_set), margins included."""
        import numpy as np
        if len(self.deform):
            heads = np.empty(self.count * 3, dtype=np.float64)
            tails = np.empty(self.count * 3, dtype=np.float64)
            self.rig.pose.bones.foreach_get("head", heads)
            self.rig.pose.bones.foreach_get("tail", tails)
            points = np.concatenate((_array(heads, self.count)[self.deform], _array(tails, self.count)[self.deform]))
            world = _to_world(self.rig.matrix_world, points)
            side, top, bottom = self.margins
            low, high = world.min(axis=0), world.max(axis=0)
            return (Vector((low[0] - side, low[1] - side, low[2] - bottom)),
                    Vector((high[0] + side, high[1] + side, high[2] + top)))
        points = [mesh.matrix_world @ Vector(corner) for mesh in self.meshes for corner in mesh.bound_box]
        if not points:
            location = self.rig.matrix_world.translation
            return location.copy(), location.copy()
        return (Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points))),
                Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points))))

    def framed(self, low, high, framing):
        """The part of the box the framing shows: all of it, the top half, or the face around the eyes."""
        if framing == "FULL":
            return low, high
        height = self.height or (high.z - low.z)
        if framing == "HALF":
            bottom = max(low.z, high.z - FRAMINGS["HALF"] * height)
            return Vector((low.x, low.y, bottom)), high.copy()
        if self.eyes:
            world = self.rig.matrix_world
            eye = sum((world @ bone.head for bone in self.eyes), Vector()) / len(self.eyes)
            head = max(self.rest_eye_height or (eye.z - low.z), 0.3) / _HEADS_TO_EYES
            bottom, top = eye.z - _FACE_BELOW * head, eye.z + _FACE_ABOVE * head
            if self.head is not None:
                crown = (world @ self.head.tail).z
                if crown > eye.z + 0.05:
                    top = max(top, crown)
            top = min(top, high.z)
            half = (top - bottom) * 0.55
            return Vector((eye.x - half, eye.y - half, bottom)), Vector((eye.x + half, eye.y + half, top))
        return _target_box(low, high, "FACE")


class Subject:
    """What the shot frames: for each sampled frame, one (low, high) box per character in the render."""

    def __init__(self, rigs, frames, boxes, full_boxes):
        self.rigs = rigs
        self.frames = frames          # sampled frame numbers, rising
        self.boxes = boxes            # boxes[i] = [(low, high) of each rig's framed part at frames[i]]
        self.full = full_boxes        # the same for the whole character (placement and moves need it)

    @staticmethod
    def corners(low, high):
        return [Vector((x, y, z)) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]

    def points(self, index):
        return [corner for low, high in self.boxes[index] for corner in self.corners(low, high)]

    def union(self, full=False):
        boxes = [box for frame in (self.full if full else self.boxes) for box in frame]
        low = Vector((min(b[0].x for b in boxes), min(b[0].y for b in boxes), min(b[0].z for b in boxes)))
        high = Vector((max(b[1].x for b in boxes), max(b[1].y for b in boxes), max(b[1].z for b in boxes)))
        return low, high

    def centre(self, index):
        """The middle of every character's whole box at a sampled frame."""
        boxes = self.full[index]
        low = Vector((min(b[0].x for b in boxes), min(b[0].y for b in boxes), min(b[0].z for b in boxes)))
        high = Vector((max(b[1].x for b in boxes), max(b[1].y for b in boxes), max(b[1].z for b in boxes)))
        return (low + high) / 2.0


def sample_frames(scene):
    """The frames the framing looks at: the render range, every frame up to _MAX_SAMPLES, else evenly."""
    first, last = scene.frame_start, max(scene.frame_end, scene.frame_start)
    count = last - first + 1
    if count <= _MAX_SAMPLES:
        return list(range(first, last + 1))
    step = (count - 1) / (_MAX_SAMPLES - 1)
    return sorted({first + int(round(index * step)) for index in range(_MAX_SAMPLES)} | {last})


def gather(scene, framing, view_layer=None, rigs=None, frames=None):
    """Subject of the shot: the characters in the render sampled over the scene's frames. The scene is put back on
    the frame it was on."""
    view_layer = view_layer or bpy.context.view_layer
    rigs = rigs if rigs is not None else in_render(scene, view_layer)
    if not rigs:
        return None
    probes = [_Probe(scene, rig, view_layer) for rig in rigs]
    frames = frames or sample_frames(scene)
    current, subframe = scene.frame_current, scene.frame_subframe
    # A character framed by its bones only needs its rig evaluated: its meshes (armature deform of 70k vertices,
    # shape keys, outline geometry) would cost about 80 ms a frame. They are left out of the viewport's evaluation
    # while sampling and put back exactly as they were, before anything else runs.
    resting = [mesh for probe in probes if len(probe.deform) for mesh in pm.character_meshes(scene, [probe.rig])
               if not mesh.hide_viewport]
    boxes, full = [], []
    try:
        for mesh in resting:
            mesh.hide_viewport = True
        for frame in frames:
            scene.frame_set(frame)
            whole = [probe.box() for probe in probes]
            full.append(whole)
            boxes.append([probe.framed(low, high, framing) for probe, (low, high) in zip(probes, whole)])
    finally:
        for mesh in resting:
            mesh.hide_viewport = False
        scene.frame_set(current, subframe=subframe)
    return Subject(rigs, list(frames), boxes, full)


def facing_yaw(rig):
    """The turn (radians, about Z) from a character facing -Y, as set-up characters do, to this one's facing."""
    facing = rig.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))
    if facing.xy.length < 1e-6:
        return 0.0
    return math.atan2(facing.x, -facing.y)


def angle_for(framing, angle):
    """(preset name, yaw degrees, pitch degrees, lens mm) the shot uses."""
    name = AUTO_ANGLE[framing] if angle == "AUTO" else angle
    yaw, pitch, lens = ANGLES[name]
    return name, yaw, pitch, lens if lens is not None else _LENS[framing]


def shot_rotation(subject, framing, angle, ratio=None, zoom=1.0):
    """(rotation Euler, lens, preset name) of Animate's camera for these characters.

    With `ratio`, a preset that looks up (Hero, Low 3/4) looks up less when the camera would otherwise have to stand
    lower than _GROUND_CLEARANCE above the characters' lowest point (under the floor, seeing its underside)."""
    name, yaw, pitch, lens = angle_for(framing, angle)
    turn = facing_yaw(subject.rigs[0]) + math.radians(yaw)

    def rotation_at(tilt):
        return Euler((math.radians(90.0 + tilt), 0.0, turn), "XYZ")

    rotation = rotation_at(pitch)
    if ratio is None or pitch <= 0.0:
        return rotation, lens, name
    floor = min(low.z for frame in subject.full for low, _high in frame) + _GROUND_CLEARANCE
    points = all_points(subject)
    frame_window = window(ratio, lens, zoom)
    if place_for(rotation, points, frame_window).z >= floor:
        return rotation, lens, name
    level, steep = 0.0, pitch   # the largest tilt whose camera stays above the floor, by bisection
    for _step in range(12):
        middle = (level + steep) / 2.0
        if place_for(rotation_at(middle), points, frame_window).z >= floor:
            level = middle
        else:
            steep = middle
    return rotation_at(level), lens, name


def window(ratio, lens, zoom=1.0, margins=None):
    """(left, right, bottom, top) of the safe part of a perspective frame, as tangents (x / depth)."""
    ax, ay = aspect(ratio)
    half = _SENSOR / 2.0 / (lens * zoom)
    left, right, top, bottom = margins or margins_for(ratio)
    hx, hy = half * ax, half * ay
    return -hx + 2.0 * hx * left, hx - 2.0 * hx * right, -hy + 2.0 * hy * bottom, hy - 2.0 * hy * top


def fit_position(local_points, frame_window, near=_NEAR_CAMERA):
    """(x, y, w) of the camera in its own rotated axes (x right, y up, w forward) that is as close to the points as
    possible with every point inside the window; centred in the window along the axis that has room to spare.

    A point (x, y, w) is inside when left <= (x - cx) / (w - cw) <= right (and the same for y): linear in the
    camera's position, so the closest feasible cw has a closed form per axis."""
    if not local_points:
        raise ValueError("nothing to frame")
    left, right, bottom, top = frame_window
    if not (left < 0.0 < right and bottom < 0.0 < top):
        raise ValueError("the safe zone must contain the middle of the frame")
    ax = min(x - left * w for x, _y, w in local_points)
    bx = max(x - right * w for x, _y, w in local_points)
    ay = min(y - bottom * w for _x, y, w in local_points)
    by = max(y - top * w for _x, y, w in local_points)
    cw = min((ax - bx) / (right - left), (ay - by) / (top - bottom), min(w for _x, _y, w in local_points) - near)
    cx = ((bx + right * cw) + (ax + left * cw)) / 2.0
    cy = ((by + top * cw) + (ay + bottom * cw)) / 2.0
    return cx, cy, cw


def local_of(rotation_matrix, point):
    """(x, y, w) of a world point in a camera rotation's axes (w = depth along the view)."""
    local = rotation_matrix.transposed() @ point
    return local.x, local.y, -local.z


def place_for(rotation, points, frame_window):
    """World location of a camera with this rotation that frames the points in the window (fit_position)."""
    matrix = rotation.to_matrix()
    cx, cy, cw = fit_position([local_of(matrix, point) for point in points], frame_window)
    return matrix @ Vector((cx, cy, -cw))


def overshoot(matrix_world, points, frame_window):
    """How far outside the window the worst point is, as a ratio (<= 1 inside; a point behind the camera: inf)."""
    inverse = matrix_world.inverted()
    left, right, bottom, top = frame_window
    worst = 0.0
    for point in points:
        local = inverse @ point
        depth = -local.z
        if depth <= _NEAR / 10.0:
            return math.inf
        u, v = local.x / depth, local.y / depth
        worst = max(worst, u / right if u > 0 else u / left if u < 0 else 0.0,
                    v / top if v > 0 else v / bottom if v < 0 else 0.0)
    return worst


# ---------------------------------------------------------------- the user's camera (S1-81)
AUTO_MATRIX_KEY = "ky_auto_matrix"   # on the camera: matrix_basis (16 numbers) of Animate's last placement
AUTO_LENS_KEY = "ky_auto_lens"       # on the camera: the lens of that placement
APPLIED_KEY = "ky_shot_applied"      # on the camera: JSON of what Animate wrote last (placement or adaptation)
USER_KEY = "ky_shot_user"            # on the camera: JSON of the user's composition, while the camera is theirs
AUTO, KEPT, KEYED, VMD = "AUTO", "KEPT", "KEYED", "VMD"   # VMD: a camera from Camera.vmd (motion_import)
_AUTO_ROTATION = (math.radians(90.0), 0.0, 0.0)
_MATRIX_TOLERANCE = 1e-5             # metres and matrix entries: well below a visible move, above float noise
_VIEW_TOLERANCE = 1e-6               # lens (mm), shift and ortho scale
_LEGACY_TOLERANCE = 1e-3             # 1 mm: a camera from before S1-81 that sits where Animate put it
_LENS_RANGE = (1.0, 5000.0)          # Blender's limits for the focal length
_NEAR = 1e-4                         # points closer to the camera plane than this cannot be framed
_CAMERA_PROPS = ("lens", "shift_x", "shift_y", "ortho_scale")


def _matrix_values(matrix):
    return [float(value) for row in matrix for value in row]


def _same_matrix(matrix, values, tolerance=_MATRIX_TOLERANCE):
    if values is None or len(values) != 16:
        return False
    return all(abs(a - b) <= tolerance for a, b in zip(_matrix_values(matrix), values))


def _read_json(camera, key):
    text = camera.get(key)
    if not text:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        # Written by hand or damaged: treated as missing, so the camera is judged afresh. Said once in Activity.
        from setup_wizard.kyoushvi import activity
        activity.log(bpy.context, activity.WARNING, "The shot camera's note %s could not be read, so Animate judges "
                     "the camera afresh" % key)
        del camera[key]
        return None
    return value if isinstance(value, dict) else None


def _view_of(data):
    """The settings Animate may adapt on a camera it does not move: type, lens, shift and ortho scale."""
    return {"type": data.type, "lens": float(data.lens), "shift": [float(data.shift_x), float(data.shift_y)],
            "ortho": float(data.ortho_scale)}


def _same_view(a, b):
    if a is None or b is None or a.get("type") != b.get("type"):
        return False
    numbers = [(a.get("lens"), b.get("lens")), (a.get("ortho"), b.get("ortho"))]
    numbers += list(zip(a.get("shift") or [], b.get("shift") or []))
    return len(numbers) == 4 and all(x is not None and y is not None and abs(x - y) <= _VIEW_TOLERANCE
                                     for x, y in numbers)


def _attached(camera):
    """True when something else moves the camera: a parent or a constraint the user added."""
    return camera.parent is not None or any(not c.mute and c.influence > 0.0 for c in camera.constraints)


def camera_matrix(camera):
    """The camera's world matrix, fresh even before the depsgraph ran (scripts set location directly)."""
    if not _attached(camera):
        return camera.matrix_basis.copy()
    return camera.matrix_world.copy()


def _set_rotation(obj, euler_xyz):
    """Give the object this rotation whatever its rotation mode is."""
    rotation = Euler(euler_xyz, "XYZ")
    if obj.rotation_mode == "QUATERNION":
        obj.rotation_quaternion = rotation.to_quaternion()
    elif obj.rotation_mode == "AXIS_ANGLE":
        axis, angle = rotation.to_quaternion().to_axis_angle()
        obj.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
    elif obj.rotation_mode == "XYZ":
        obj.rotation_euler = rotation
    else:
        obj.rotation_euler = rotation.to_matrix().to_euler(obj.rotation_mode)


def _legacy_location(low, high, ratio, framing):
    aim, distance = _legacy_fit(low, high, ratio, _LENS[framing])
    return Vector((aim.x, aim.y - distance, aim.z))


def _same_rotation(matrix, rotation):
    return all(abs(a - b) <= _MATRIX_TOLERANCE for a, b in zip(
        [v for row in matrix.to_3x3() for v in row], [v for row in rotation for v in row]))


def _matches_legacy_auto(camera, subject, placements=()):
    """A camera with no ky_auto_matrix (made before S1-81, or its notes were lost): True when it sits exactly where
    Make Shot Ready puts it, so it is still Animate's to move. `subject` is (low, high, rig) at this frame for the
    level front view of the versions before Q-22; `placements` are (location, rotation matrix, lens) where this
    version would put it for each format."""
    data = camera.data
    if data.type != "PERSP" or abs(data.shift_x) > _VIEW_TOLERANCE or abs(data.shift_y) > _VIEW_TOLERANCE:
        return False
    matrix = camera_matrix(camera)
    for location, rotation, lens in placements:
        if (abs(data.lens - lens) <= _VIEW_TOLERANCE and _same_rotation(matrix, rotation)
                and (matrix.translation - location).length <= _LEGACY_TOLERANCE):
            return True
    if subject is None or not _same_rotation(matrix, Euler(_AUTO_ROTATION, "XYZ").to_matrix()):
        return False
    for framing, lens in _LENS.items():
        if abs(data.lens - lens) > _VIEW_TOLERANCE:
            continue
        low, high = _target_box(subject[0], subject[1], framing, subject[2])
        for ratio in FORMATS:
            if (matrix.translation - _legacy_location(low, high, ratio, framing)).length <= _LEGACY_TOLERANCE:
                return True
    return False


def camera_kind(camera, subject=None, placements=()):
    """AUTO (Animate places it), KEPT (the user moved, turned, zoomed, shifted or attached it) or KEYED.

    A camera whose every key is Animate's own camera move (camera_moves.owns) is AUTO: the move is redone with
    the shot. Keys the user added or edited make it KEYED, like any keyframed camera."""
    from setup_wizard.kyoushvi import camera_moves
    if camera_moves.owns(camera):
        return AUTO
    if camera_fcurves(camera):
        return KEYED
    if camera.get(USER_KEY) or _attached(camera):
        return KEPT   # once the user's, it stays theirs until Reframe
    auto = camera.get(AUTO_MATRIX_KEY)
    if auto is None:
        if subject is None and not placements:
            return KEPT
        return AUTO if _matches_legacy_auto(camera, subject, placements) else KEPT
    applied = _read_json(camera, APPLIED_KEY)
    if not _same_matrix(camera_matrix(camera), list(auto)):
        return KEPT
    if applied is not None:
        return AUTO if _same_view(_view_of(camera.data), applied) else KEPT
    lens = camera.get(AUTO_LENS_KEY)
    same_lens = lens is not None and abs(camera.data.lens - float(lens)) <= _VIEW_TOLERANCE
    no_shift = abs(camera.data.shift_x) <= _VIEW_TOLERANCE and abs(camera.data.shift_y) <= _VIEW_TOLERANCE
    return AUTO if same_lens and no_shift and camera.data.type == "PERSP" else KEPT


def camera_state(scene):
    """What the Shot panel says about the camera: "" (no shot yet), AUTO, KEPT, KEYED or VMD."""
    if not shot_made(scene):
        return ""
    camera = scene.camera
    from setup_wizard.kyoushvi import motion_import
    if motion_import.is_vmd_camera(camera):
        return VMD
    from setup_wizard.kyoushvi import camera_moves
    if camera_moves.owns(camera):
        return AUTO
    if camera_fcurves(camera):
        return KEYED
    return KEPT if camera.get(USER_KEY) else AUTO


# Pure framing maths in the camera's own view. A point is (u, v): x / depth and y / depth for a perspective camera
# (tangents), x and y for an orthographic one. `half` is half the longer side of the frame in those units: sensor /
# (2 lens), or ortho scale / 2. The frame's centre is the lens shift times the longer side (2 half).
def aspect(ratio):
    """(horizontal, vertical) share of the longer side: Blender's Auto sensor fit spans the longer side."""
    width, height = FORMATS[ratio]
    return (1.0, height / width) if width >= height else (width / height, 1.0)


def project(matrix, points, ortho=False):
    """(u, v) of the points in front of a camera with this world matrix; points behind it are left out."""
    inverse = matrix.inverted()
    out = []
    for point in points:
        local = inverse @ Vector(point)
        depth = -local.z
        if ortho:
            out.append((local.x, local.y))
        elif depth > _NEAR:
            out.append((local.x / depth, local.y / depth))
    return out


def bounds(points):
    if not points:
        return None
    us, vs = [p[0] for p in points], [p[1] for p in points]
    return min(us), max(us), min(vs), max(vs)


def window_of_half(half, centre, ratio):
    """(left, right, bottom, top) of the frame."""
    ax, ay = aspect(ratio)
    return centre[0] - half * ax, centre[0] + half * ax, centre[1] - half * ay, centre[1] + half * ay


def _clip(box, frame):
    left, right = max(box[0], frame[0]), min(box[1], frame[1])
    bottom, top = max(box[2], frame[2]), min(box[3], frame[3])
    return (left, right, bottom, top) if left < right and bottom < top else None


def _inside_margins(box, half, centre, ratio, margins):
    left_m, right_m, top_m, bottom_m = margins
    left, right, low, high = window_of_half(half, centre, ratio)
    width, height = right - left, high - low
    eps = 1e-9 * max(1.0, abs(half))
    return (box[0] >= left + left_m * width - eps and box[1] <= right - right_m * width + eps
            and box[2] >= low + bottom_m * height - eps and box[3] <= high - top_m * height + eps)


def _needed_half(box, ratio, margins):
    """The smallest half that fits the box inside the format's margins."""
    left, right, top, bottom = margins
    ax, ay = aspect(ratio)
    return max((box[1] - box[0]) / (2.0 * ax * (1.0 - left - right)),
               (box[3] - box[2]) / (2.0 * ay * (1.0 - top - bottom)))


def _clamp_centre(box, half, centre, ratio, margins):
    """The centre nearest to `centre` that keeps the box inside the margins (the half must be large enough)."""
    left, right, top, bottom = margins
    ax, ay = aspect(ratio)
    hx, hy = half * ax, half * ay
    x_low, x_high = box[1] - hx * (1.0 - 2.0 * right), box[0] + hx * (1.0 - 2.0 * left)
    y_low, y_high = box[3] - hy * (1.0 - 2.0 * top), box[2] + hy * (1.0 - 2.0 * bottom)
    x = min(max(centre[0], x_low), x_high) if x_low <= x_high else (x_low + x_high) / 2.0
    y = min(max(centre[1], y_low), y_high) if y_low <= y_high else (y_low + y_high) / 2.0
    return x, y


def frame_box(box, ratio):
    """(half, centre) that frames the box in the format with its margins: Make Shot Ready's framing, done
    with the lens and the shift instead of moving the camera."""
    margins = margins_for(ratio)
    left, right, top, bottom = margins
    half = _needed_half(box, ratio, margins)
    ax, ay = aspect(ratio)
    centre = ((box[0] + box[1]) / 2.0 + half * ax * (right - left),
              (box[2] + box[3]) / 2.0 + half * ay * (top - bottom))
    return half, centre, "framed"


def keep_composition(box, base_half, base_centre, base_ratio, ratio):
    """(half, centre, how) for `ratio` that keeps what the user's frame showed in `base_ratio`.

    The part of the character the user's frame showed stays in the new frame, inside its margins, with as little
    change as possible: nothing when it already fits, else the shift moves the frame, else it zooms out (never in).
    In the user's own format the answer is the user's frame exactly."""
    if ratio == base_ratio or box is None:
        return base_half, base_centre, "kept"
    shown = _clip(box, window_of_half(base_half, base_centre, base_ratio))
    if shown is None:
        return base_half, base_centre, "kept"   # the character was not in the user's frame: nothing to keep
    margins = margins_for(ratio)
    if _inside_margins(shown, base_half, base_centre, ratio, margins):
        return base_half, base_centre, "kept"
    if _needed_half(shown, ratio, margins) <= base_half:
        return base_half, _clamp_centre(shown, base_half, base_centre, ratio, margins), "shifted"
    half = _needed_half(shown, ratio, margins)
    return half, _clamp_centre(shown, half, base_centre, ratio, margins), "zoomed"


def _half_of(view):
    if view["type"] == "ORTHO":
        return view["ortho"] / 2.0
    return _SENSOR / 2.0 / view["lens"]


def _centre_of(view):
    half = _half_of(view)
    return view["shift"][0] * 2.0 * half, view["shift"][1] * 2.0 * half


def _view_for(base, half, centre):
    """The camera settings that give this frame, starting from `base` (its type)."""
    view = {"type": base["type"], "lens": base["lens"], "ortho": base["ortho"], "shift": list(base["shift"])}
    if view["type"] == "ORTHO":
        view["ortho"] = max(half * 2.0, 1e-3)
        half = view["ortho"] / 2.0
    else:
        view["lens"] = min(max(_SENSOR / 2.0 / half, _LENS_RANGE[0]), _LENS_RANGE[1])
        half = _SENSOR / 2.0 / view["lens"]
    view["shift"] = [centre[0] / (2.0 * half), centre[1] / (2.0 * half)]
    return view


def _animated_view_props(data):
    return {curve.data_path for curve in action_fcurves(data) if curve.data_path in _CAMERA_PROPS}


def _write_view(data, view):
    """Set lens or ortho scale and the shift; settings the user keyframed on the camera data are left alone."""
    animated = _animated_view_props(data)
    if view["type"] == "ORTHO":
        if "ortho_scale" not in animated:
            data.ortho_scale = view["ortho"]
    elif "lens" not in animated:
        data.lens = view["lens"]
    if "shift_x" not in animated:
        data.shift_x = view["shift"][0]
    if "shift_y" not in animated:
        data.shift_y = view["shift"][1]
    return animated


def _store_applied(camera, ratio, framing):
    """Remember what Animate wrote, so a later difference is known to be the user's."""
    record = dict(_view_of(camera.data), format=ratio, framing=framing,
                  basis=_matrix_values(camera.matrix_basis))
    camera[APPLIED_KEY] = json.dumps(record)


def _user_composition(camera, kind, ratio, framing):
    """The composition to keep: the user's latest one. When the camera, its lens or its shift changed since Animate
    wrote them, the user composed this in the format Animate had applied then. A keyframed camera moves on its
    own from frame to frame, so for it only a lens or shift change counts."""
    current = _view_of(camera.data)
    applied = _read_json(camera, APPLIED_KEY)
    user = _read_json(camera, USER_KEY)
    changed = applied is None or not _same_view(current, applied) or (
        kind != KEYED and not _same_matrix(camera.matrix_basis, applied.get("basis")))
    if user is None or changed:
        made_in = applied if applied is not None and applied.get("format") in FORMATS else None
        user = dict(current, format=made_in["format"] if made_in else ratio,
                    framing=made_in.get("framing", framing) if made_in else framing)
        camera[USER_KEY] = json.dumps(user)
    return user


def _adapt_kept(camera, kind, low, high, ratio, framing):
    """Fit lens and shift of a camera Animate does not move. Returns (lens before, lens after, how, animated)."""
    data = camera.data
    before = data.ortho_scale if data.type == "ORTHO" else data.lens
    user = _user_composition(camera, kind, ratio, framing)
    corners = [(x, y, z) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]
    box = bounds(project(camera_matrix(camera), corners, ortho=user["type"] == "ORTHO"))
    if framing != user.get("framing") and box is not None:
        # A new framing asks for another part of the character: frame it from where the user put the camera.
        half, centre, how = frame_box(box, ratio)
        view = _view_for(user, half, centre)
        camera[USER_KEY] = json.dumps(dict(view, format=ratio, framing=framing))
    else:
        half, centre, how = keep_composition(box, _half_of(user), _centre_of(user), user.get("format", ratio), ratio)
        view = dict(user) if how == "kept" else _view_for(user, half, centre)
    animated = _write_view(data, view)
    after = data.ortho_scale if data.type == "ORTHO" else data.lens
    return before, after, ("behind" if box is None else how), animated


def all_points(subject):
    return [point for index in range(len(subject.frames)) for point in subject.points(index)]


def static_placement(subject, ratio, framing, angle, zoom=1.0):
    """(location, rotation Euler, lens, preset) of a still camera that frames the characters on every sampled frame
    inside the format's safe zone. `zoom` > 1 leaves room for a lens that zooms in that much."""
    rotation, lens, name = shot_rotation(subject, framing, angle, ratio, zoom)
    location = place_for(rotation, all_points(subject), window(ratio, lens, zoom))
    return location, rotation, lens, name


def _placements(subject, framing, angle):
    """Where this version puts a still camera for every format: (location, rotation matrix, lens)."""
    out = []
    for ratio in FORMATS:
        location, rotation, lens, _name = static_placement(subject, ratio, framing, angle)
        out.append((location, rotation.to_matrix(), lens))
    return out


def _place_auto(scene, camera, subject, ratio, framing, settings):
    """Animate's camera: placed (and moved) by camera_moves for the shot settings. Returns the note for the user."""
    from setup_wizard.kyoushvi import camera_moves
    data = camera.data
    data.type = "PERSP"
    data.shift_x = data.shift_y = 0.0
    note = camera_moves.place(scene, camera, subject, ratio, framing, settings)
    camera[AUTO_MATRIX_KEY] = _matrix_values(camera.matrix_basis)
    camera[AUTO_LENS_KEY] = float(data.lens)
    if USER_KEY in camera:
        del camera[USER_KEY]
    return note


def _kept_note(kind, before, after, how, animated, ortho):
    number = "%.2f" if ortho else "%.0f mm"
    size = ("ortho scale " if ortho else "lens ") + (
        number % after if abs(after - before) < 1e-3 else number % before + " -> " + number % after)
    who = "Camera keyframes kept" if kind == KEYED else "Camera kept (you moved it)"
    if how == "behind":
        return "%s; the character is behind it, so nothing was adapted" % who
    words = {"kept": "", "shifted": "; shifted so the character stays in the frame",
             "zoomed": "; zoomed out so the character fits", "framed": "; lens and shift frame the new framing"}
    left = " (animated, left alone: %s)" % ", ".join(sorted(animated)) if animated else ""
    return "%s; %s%s%s" % (who, size, words.get(how, ""), left)


def _get_camera(scene):
    """(camera, made now). A camera made now is Animate's to place."""
    camera = bpy.data.objects.get(CAMERA_NAME)
    made = camera is None or camera.type != "CAMERA"
    if made:
        camera = bpy.data.objects.new(CAMERA_NAME, bpy.data.cameras.new(CAMERA_NAME))
    if camera.name not in scene.collection.all_objects:
        scene.collection.objects.link(camera)
    return camera, made


_FULL_SAMPLES_KEY = "ky_shot_full_samples"  # the render samples Fast Render replaced, put back when it is off


def apply_size(scene, ratio, fast):
    """Render size (and samples) for the format: full size, or half size with fewer samples."""
    width, height = FORMATS[ratio]
    render = scene.render
    if fast:
        # Half size, kept even: H.264 refuses odd dimensions (1350 / 2 = 675).
        render.resolution_x, render.resolution_y = width // 4 * 2, height // 4 * 2
        if scene.eevee.taa_render_samples != _FAST_SAMPLES and _FULL_SAMPLES_KEY not in scene:
            scene[_FULL_SAMPLES_KEY] = scene.eevee.taa_render_samples
        scene.eevee.taa_render_samples = _FAST_SAMPLES
    else:
        render.resolution_x, render.resolution_y = width, height
        if _FULL_SAMPLES_KEY in scene:
            scene.eevee.taa_render_samples = int(scene[_FULL_SAMPLES_KEY])
            del scene[_FULL_SAMPLES_KEY]
    render.resolution_percentage = 100


def fps_label(render):
    """The scene's frame rate as people write it: "30", "23.98"."""
    return "%g" % round(render.fps / (render.fps_base or 1.0), 2)


# The MP4 Animate writes (S1-80, SETUP-04 / PRODUCT-01). Platforms re-encode every upload, so the master is
# high quality: CRF High (x264 crf 20) rather than Blender's Medium, which bands flat anime colours and gradients.
VIDEO_SETTINGS = {"format": "MPEG4", "codec": "H264", "constant_rate_factor": "HIGH", "ffmpeg_preset": "GOOD",
                  "audio_codec": "AAC", "audio_mixrate": 48000, "audio_bitrate": 192, "audio_channels": "STEREO"}


def apply_video_output(render):
    """MP4 with H.264 picture and AAC sound. What the sound contains is song.py's (render_sound)."""
    render.image_settings.media_type = "VIDEO"  # Blender 5: video formats are offered only for this type
    render.image_settings.file_format = "FFMPEG"
    render.image_settings.color_mode = "RGB"    # H.264 has no alpha: 8-bit RGB is written as yuv420p
    for name, value in VIDEO_SETTINGS.items():
        setattr(render.ffmpeg, name, value)


# ---------------------------------------------------------------- line weight (Q-23)
LINE_PX = 2.0                        # the cheek line's width in pixels at the format's full size (SETUP-11: 1.5-2.5)
# WuWa's 'WW - Outlines' pushes each vertex out along its normal by vertex green x Outline Thickness x 0.01 x a
# distance multiplier M: 1 in world space (Screen Space Switch 0), the distance to the camera in screen space (1),
# clamped by Minimum / Maximum Distance Mult when those are on (traced from the node group, Changli/Jinhsi/Carlotta).
# Animate sets the multiplier: screen space with both clamps at one value, chosen from the camera's distance to the
# face, its lens, the render size and this mesh's own line weight on the cheek (green x thickness on the vertices that
# make the cheek's outline as the camera sees it: line_weight), so the line is LINE_PX wide. The green there differs
# per character (Changli 0.40, Jinhsi 0.38, Carlotta 0.77 seen close up), which is why one constant for every
# character was not enough.
LINE_NODE_SCALE = 0.01               # the node group's own factor on Outline Thickness
# Rendered cheek line / the offset of the outline vertices, measured on 9 renders (Changli, Jinhsi, Carlotta in Full,
# Half and Face; docs/kyoushvi/specs/Q-23.md): 0.77-1.27, median 1.04. 1.02 keeps all 9 inside 1.5-2.5 px, with
# Carlotta's Half Body the widest line and her Full Body the thinnest (both near the edges).
LINE_GAIN = 1.02
LINE_FALLBACK_WEIGHT = 0.07          # green 0.35 x thickness 0.2 (Changli's cheek): a mesh whose weight cannot be read
CHEEK_BAND = (0.15, 0.45)            # share of the face's height from the chin that is the cheek (SETUP-11)
_CONTOUR_SLICES = 12                 # the cheek band is cut into this many height slices; each gives its outermost
#                                      vertex on the left and on the right as the camera sees them (the outline)
_FACE_SKIN = re.compile(r"face|顔|颜|脸", re.IGNORECASE)
_NOT_SKIN = re.compile(r"eye|brow|lash|outline|目|眉", re.IGNORECASE)
OUTLINE_BASE_KEY = "ky_outline_base"  # on the mesh: JSON {modifier: what its outline had before Animate set it}
_CAMERA_INPUT = "Camera"
_WEIGHT_INPUTS = ("Screen Space Switch", "Clamp Minimum Distance Mult?", "Minimum Distance Mult",
                  "Clamp Maximum Distance Mult?", "Maximum Distance Mult")


def _input_ids(modifier):
    """{input name: identifier} of a geometry nodes modifier's group."""
    group = modifier.node_group if modifier.type == "NODES" else None
    if group is None:
        return {}
    return {item.name: item.identifier for item in group.interface.items_tree
            if getattr(item, "item_type", "") == "SOCKET" and item.in_out == "INPUT"}


def outline_inputs(scene):
    """[(mesh, modifier, {name: identifier})] for every character outline that reads a camera."""
    from setup_wizard.kyoushvi import look
    found = []
    for obj, modifier in look.outline_modifiers(scene):
        ids = _input_ids(modifier)
        if _CAMERA_INPUT in ids:
            found.append((obj, modifier, ids))
    return found


def face_point(mesh):
    """World point of the face of the character a mesh belongs to: between its eye bones, else its head bone, else
    the top middle of the mesh."""
    rig = mesh.find_armature() or (mesh.parent if mesh.parent is not None and mesh.parent.type == "ARMATURE" else None)
    if rig is not None:
        eyes = [bone for bone in rig.pose.bones if _EYE_BONES.search(bone.name)]
        if eyes:
            return sum((rig.matrix_world @ bone.head for bone in eyes), Vector()) / len(eyes)
        head = rig.pose.bones.get("head")
        if head is not None:
            return rig.matrix_world @ head.head.lerp(head.tail, 0.5)
    corners = [mesh.matrix_world @ Vector(corner) for corner in mesh.bound_box]
    middle = sum(corners, Vector()) / len(corners)
    return Vector((middle.x, middle.y, max(c.z for c in corners)))


def _face_polygons(obj):
    """Material indices of the face skin (not the eyes, brows or outline materials) on this mesh."""
    return [index for index, slot in enumerate(obj.material_slots)
            if slot.material is not None and _FACE_SKIN.search(slot.material.name)
            and not _NOT_SKIN.search(slot.material.name)]


def _head_motion(obj, rig, vertices):
    """World matrix that takes the mesh's rest coordinates to where the face is now: the pose of the bone the face is
    weighted to most (the mesh is deformed by the rig). Identity times the mesh's matrix without such a bone."""
    totals = {}
    for index in vertices:
        for element in obj.data.vertices[int(index)].groups:
            totals[element.group] = totals.get(element.group, 0.0) + element.weight
    if rig is None or not totals:
        return obj.matrix_world.copy()
    bone = rig.pose.bones.get(obj.vertex_groups[max(totals, key=totals.get)].name)
    if bone is None:
        return obj.matrix_world.copy()
    return rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted() @ rig.matrix_world.inverted() \
        @ obj.matrix_world


def line_weight(obj, modifier, ids, camera):
    """Vertex green x Outline Thickness where this mesh's cheek is the face's outline as `camera` sees it: what the
    'WW - Outlines' hull offset is proportional to there. None when it cannot be read (no vertex colours in use, no
    face material, no thickness input); the caller then uses LINE_FALLBACK_WEIGHT."""
    import numpy as np
    from setup_wizard.utils.modifier_utils import get_modifier_property
    if "Outline Thickness" not in ids or "Vertex Colors" not in ids:
        return None
    if "Use Vertex Colors?" in ids and not get_modifier_property(modifier, ids["Use Vertex Colors?"]):
        return None
    mesh = obj.data
    attribute = mesh.color_attributes.get(
        get_modifier_property(modifier, ids["Vertex Colors"] + "_attribute_name") or "")
    slots = _face_polygons(obj)
    if attribute is None or not slots or attribute.domain not in ("CORNER", "POINT") or not len(mesh.polygons):
        return None
    materials = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("material_index", materials)
    sizes = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    loop_vertex = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", loop_vertex)
    on_face = np.repeat(np.isin(materials, slots), sizes)
    colours = np.empty(len(attribute.data) * 4, dtype=np.float32)
    attribute.data.foreach_get("color", colours)
    green = colours[1::4]
    count = len(mesh.vertices)
    if attribute.domain == "CORNER":   # the node group reads it on points: the corners of a vertex averaged
        hits = np.bincount(loop_vertex[on_face], minlength=count)
        green = np.bincount(loop_vertex[on_face], weights=green[on_face], minlength=count) / np.maximum(hits, 1)
    vertices = np.unique(loop_vertex[on_face])
    if not len(vertices):
        return None
    rest = np.empty(count * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", rest)
    rest = rest.reshape(-1, 3)[vertices]
    world = np.array(obj.matrix_world, dtype=np.float64)
    heights = rest @ world[:3, :3].T[:, 2] + world[2, 3]   # world height in the rest pose: chin to brow
    low, high = heights.min(), heights.max()
    band = (heights >= low + CHEEK_BAND[0] * (high - low)) & (heights <= low + CHEEK_BAND[1] * (high - low))
    if not band.any():
        return None
    rig = obj.find_armature() or (obj.parent if obj.parent is not None and obj.parent.type == "ARMATURE" else None)
    now = np.array(_head_motion(obj, rig, vertices[band]), dtype=np.float64)
    view = np.array(camera_matrix(camera).inverted(), dtype=np.float64) @ now   # rest -> camera space
    seen = rest[band] @ view[:3, :3].T + view[:3, 3]
    across = seen[:, 0] if camera.data.type == "ORTHO" else seen[:, 0] / np.maximum(-seen[:, 2], 1e-6)
    # Slices by height on the face, not by height in the picture: a ring of vertices at one height spreads over
    # several picture rows in perspective, and a picture slice holding only its near side has no outline vertex.
    cheek = heights[band]
    slices = np.minimum(((cheek - cheek.min()) / max(cheek.max() - cheek.min(), 1e-9)
                         * _CONTOUR_SLICES).astype(np.int32), _CONTOUR_SLICES - 1)
    cheek_green = green[vertices[band]]
    picked = []
    for index in range(_CONTOUR_SLICES):
        members = np.where(slices == index)[0]
        if len(members):
            picked += [cheek_green[members[np.argmin(across[members])]],
                       cheek_green[members[np.argmax(across[members])]]]
    thickness = float(get_modifier_property(modifier, ids["Outline Thickness"]) or 0.0)
    weight = float(np.median(picked)) * thickness
    return weight if weight > 0.0 else None


def line_multiplier(camera, ratio, point, weight=None):
    """The distance multiplier that draws the outline LINE_PX wide at `point` through this camera at the format's
    full size, for a mesh whose cheek line weight (line_weight) is `weight`. A camera move that changes the distance
    (push-in) changes the width by the same share."""
    width, height = FORMATS[ratio]
    longer = max(width, height)
    metres = LINE_GAIN * LINE_NODE_SCALE * (weight or LINE_FALLBACK_WEIGHT)   # line width per unit of multiplier
    data = camera.data
    if data.type == "ORTHO":
        return LINE_PX * data.ortho_scale / (metres * longer)
    depth = max(-(camera_matrix(camera).inverted() @ point).z, _NEAR_CAMERA)   # placed just now: not evaluated yet
    return LINE_PX * depth * (data.sensor_width or _SENSOR) / (metres * data.lens * longer)


def _read_bases(obj):
    text = obj.get(OUTLINE_BASE_KEY)
    if not text:
        return {}
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        from setup_wizard.kyoushvi import activity
        activity.log(bpy.context, activity.WARNING, "The outline note on %s could not be read: Animate takes its "
                     "outline as it is now as the one to put back" % obj.name)
        del obj[OUTLINE_BASE_KEY]
        return {}
    return value if isinstance(value, dict) else {}


def _same(values, other):
    return other is not None and len(values) == len(other) and all(
        a is not None and b is not None and abs(float(a) - float(b)) <= 1e-6 for a, b in zip(values, other))


def apply_line_weight(scene, camera, even=None, ratio=None):
    """Point every outline at the shot camera; with Even Line Weight, give the outlines that have the screen-space
    switch and the distance clamps the multiplier for this camera (line_multiplier), else put back what they had. An
    outline whose switch or clamps were changed by hand since Animate set them is the user's and is left alone.
    Returns a short note."""
    from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property
    even = getattr(scene, "ky_shot_even_lines", True) if even is None else even
    ratio = ratio or getattr(scene, "ky_shot_format", "9:16")
    bound, weighted, theirs = 0, 0, 0
    for obj, modifier, ids in outline_inputs(scene):
        bases = _read_bases(obj)
        record = bases.get(modifier.name)
        has_weight = all(name in ids for name in _WEIGHT_INPUTS)
        now = [get_modifier_property(modifier, ids[name]) for name in _WEIGHT_INPUTS] if has_weight else []
        if record is None:
            old = get_modifier_property(modifier, ids[_CAMERA_INPUT])
            record = {"camera": old.name if isinstance(old, bpy.types.Object) else "", "applied": None, "user": False}
        if record.get("applied") is None and not record.get("user"):
            # Not Animate's right now: the outline as it is now is what Even Line Weight off gives back.
            record["base"] = [float(value) for value in now]
        if get_modifier_property(modifier, ids[_CAMERA_INPUT]) != camera:
            set_modifier_property(modifier, ids[_CAMERA_INPUT], camera)
            bound += 1
        applied = record.get("applied")
        if has_weight and applied is not None and not _same(now, applied):
            record["user"] = True   # changed by hand since Animate wrote it: theirs from now on
        if has_weight and record.get("user"):
            theirs += 1
        elif has_weight and even:
            multiplier = line_multiplier(camera, ratio, face_point(obj), line_weight(obj, modifier, ids, camera))
            values = [1.0, True, multiplier, True, multiplier]
            for name, value in zip(_WEIGHT_INPUTS, values):
                set_modifier_property(modifier, ids[name], value)
            record["applied"] = [float(value) for value in values]
            weighted += 1
        elif has_weight and applied is not None:
            for name, value in zip(_WEIGHT_INPUTS, record.get("base") or []):
                set_modifier_property(modifier, ids[name], bool(value) if name.endswith("?") else value)
            record["applied"] = None
        if has_weight:
            obj.update_tag()   # the render reuses its evaluated scene: tell it the outline changed
        bases[modifier.name] = record
        obj[OUTLINE_BASE_KEY] = json.dumps(bases)
    if weighted:
        note = "Even line weight on %d outline%s" % (weighted, "" if weighted == 1 else "s")
    else:
        note = "Outlines follow the shot camera" if bound else ""
    if theirs:
        note += "%s%d outline weight%s you changed kept" % ("; " if note else "", theirs, "" if theirs == 1 else "s")
    return note


def shot_settings(scene, **overrides):
    """The Shot choices camera_moves needs: angle, move, handheld, beat_zoom (from the scene unless given)."""
    settings = {"angle": getattr(scene, "ky_shot_angle", "AUTO"), "move": getattr(scene, "ky_shot_move", "STILL"),
                "handheld": bool(getattr(scene, "ky_shot_handheld", False)),
                "beat_zoom": bool(getattr(scene, "ky_shot_beat_zoom", False))}
    settings.update({key: value for key, value in overrides.items() if value is not None})
    return settings


def make_shot_ready(scene, ratio, framing, fps=None, fast=False, show_safe_area=True, reframe=False, **choices):
    """Set the scene up for a short video. Returns a message for the user, or raises ValueError.

    `fps` None keeps the scene's frame rate: Shot options owns it (spec R2) and sets it on its own.
    The camera is placed only while it is Animate's; the user's camera keeps its place, and only its lens and
    shift adapt (S1-81). `reframe` hands the user's camera back to Animate (not a keyframed one).
    `choices` (angle, move, handheld, beat_zoom, even_lines) override the scene's Shot settings.
    The shot frames every character in the render over the scene's frames (Q-22).
    """
    legacy = _subject(scene)
    if legacy is None:
        raise ValueError("No character set up by Animate was found in this scene")
    even_lines = choices.pop("even_lines", None)
    settings = shot_settings(scene, **choices)
    subject = gather(scene, framing)
    low, high = subject.union()
    width, height = FORMATS[ratio]

    render = scene.render
    apply_size(scene, ratio, fast)
    if fps is not None:
        render.fps, render.fps_base = fps, 1.0
    apply_video_output(render)
    render.filepath = "//renders/shot_" + ratio.replace(":", "x") + "_"  # Blender appends the frame range
    if render.film_transparent:
        # A transparent background (Shot > Background) needs PNG frames with alpha instead of MP4.
        from setup_wizard.kyoushvi import shot_extras
        shot_extras._apply_output(scene, ratio)

    from setup_wizard.kyoushvi import motion_import
    vmd_camera = motion_import.vmd_camera(scene)
    if vmd_camera is not None:
        # Camera.vmd's camera (Q-27): the motion maker's framing. Animate never moves it, nor its lens or sensor
        # (S1-81); the size and the MP4 output above follow the format, and the safe zone is only measured.
        note = motion_import.shot_note(scene, vmd_camera, subject, ratio)
        lines = apply_line_weight(scene, vmd_camera, even_lines, ratio)
        if lines:
            note += ". " + lines
        output = "PNG frames with alpha" if render.film_transparent else "MP4 with sound"
        cast = "" if len(subject.rigs) < 2 else " (%d characters)" % len(subject.rigs)
        return "%s: %d x %d, %s fps, %s%s. %s" % (ratio, width, height, fps_label(render), output, cast, note)

    camera, made = _get_camera(scene)
    data = camera.data
    data.sensor_fit = "AUTO"
    data.sensor_width = _SENSOR
    data.show_safe_areas = show_safe_area
    left, right, top, bottom = margins_for(ratio)
    scene.safe_areas.title = (max(left, right) * 2.0, max(top, bottom) * 2.0)

    if made:
        kind = AUTO
    else:
        from setup_wizard.kyoushvi import camera_moves
        unnoted = AUTO_MATRIX_KEY not in camera and not camera_moves.owns(camera) and not camera_fcurves(camera)
        kind = camera_kind(camera, legacy, _placements(subject, framing, settings["angle"]) if unnoted else ())
    if reframe and kind == KEPT and not _attached(camera):
        for key in (USER_KEY, APPLIED_KEY):
            if key in camera:
                del camera[key]
        kind = AUTO
    if kind == AUTO:
        note = _place_auto(scene, camera, subject, ratio, framing, settings)
    else:
        # The user's camera (moved, zoomed or keyframed): it stays where it is; lens and shift adapt.
        before, after, how, animated = _adapt_kept(camera, kind, low, high, ratio, framing)
        note = _kept_note(kind, before, after, how, animated, data.type == "ORTHO")
    _store_applied(camera, ratio, framing)

    scene.camera = camera
    lines = apply_line_weight(scene, camera, even_lines, ratio)
    if lines:
        note += ". " + lines
    output = "PNG frames with alpha" if render.film_transparent else "MP4 with sound"
    cast = "" if len(subject.rigs) < 2 else " (%d characters)" % len(subject.rigs)
    return "%s: %d x %d, %s fps, %s%s. %s" % (ratio, width, height, fps_label(render), output, cast, note)


# ---------------------------------------------------------------- Blender glue
def shot_made(scene):
    """True once Make Shot Ready has made the shot: the scene films through Animate's camera (or through the VMD
    camera Import VMD Camera made, which Make Shot Ready films through as it is)."""
    camera = scene.camera
    if camera is None:
        return False
    from setup_wizard.kyoushvi import motion_import
    return camera.name == CAMERA_NAME or motion_import.is_vmd_camera(camera)


def _apply_from_scene(scene, _context=None):
    # Format and framing: before the first Make Shot Ready a new choice creates no camera and leaves
    # the render size and output alone; after it, the shot is framed again for the new choice.
    # Nothing to frame: the button reports it.
    if not shot_made(scene) or not pm.find_characters(scene):
        return
    message = make_shot_ready(scene, scene.ky_shot_format, scene.ky_shot_framing,
                              fast=scene.ky_shot_fast, show_safe_area=scene.ky_shot_safe_area)
    if camera_state(scene) != AUTO:
        # The camera did not move with the new choice: say so once, with the way back (RELIABILITY-V4).
        from setup_wizard.kyoushvi import activity
        activity.log(_context or bpy.context, activity.INFO,
                     message + (". Reframe puts Animate's framing back" if camera_state(scene) == KEPT else ""))


def _fast_update(scene, _context=None):
    # Only the render size and samples change: the camera and the output path stay as they are.
    if shot_made(scene):
        apply_size(scene, scene.ky_shot_format, scene.ky_shot_fast)


def _safe_area_update(scene, _context=None):
    if shot_made(scene):
        scene.camera.data.show_safe_areas = scene.ky_shot_safe_area


def _even_lines_update(scene, context=None):
    # Only the outlines change: the camera stays.
    if shot_made(scene):
        note = apply_line_weight(scene, scene.camera, scene.ky_shot_even_lines)
        if note:
            from setup_wizard.kyoushvi import activity
            activity.log(context or bpy.context, activity.INFO,
                         note if scene.ky_shot_even_lines else "Outline thickness as it was before Make Shot Ready")


# The frame rate choice IS the scene's frame rate (spec R2: set in one place, Shot options; Render and
# the rest only show it), so it never disagrees with what plays and renders. A scene at another rate
# (25, 23.98 from a reference video, or 60 from the setup) shows that rate as an extra choice until
# another one is picked. Changing it only changes the frame rate: the camera and the output stay.
FPS_CHOICES = (("24", "24", "Film look", 24), ("30", "30", "Standard for social video", 30),
               ("60", "60", "Very smooth. Characters set up by Animate start at 60", 60))
_OTHER_RATE = 0  # the item number of a rate that is not a whole number (23.98, 29.97)
_fps_items = []  # Blender needs the item strings kept alive while the list is open


def _rate(scene):
    return scene.render.fps / (scene.render.fps_base or 1.0)


def _is_whole(rate):
    return abs(rate - round(rate)) < 1e-3


def scene_fps(scene):
    return max(1, round(_rate(scene)))


def _list_fps(scene, _context):
    items = list(FPS_CHOICES)
    if scene is not None:
        rate = _rate(scene)
        if not _is_whole(rate):
            label = fps_label(scene.render)
            items.append((label, label, "This scene's frame rate", _OTHER_RATE))
        elif all(scene_fps(scene) != number for *_text, number in FPS_CHOICES):
            fps = scene_fps(scene)
            items.append((str(fps), str(fps), "This scene's frame rate", fps))
    _fps_items[:] = items
    return _fps_items


def _get_fps(scene):
    return scene_fps(scene) if _is_whole(_rate(scene)) else _OTHER_RATE


def set_frame_rate(scene, fps, fps_base=1.0):
    """The one place Animate sets the scene's frame rate (Shot options; Reference's "match the video"
    comes through here too). Only the rate changes: the camera, the size and the output stay. A scene that
    was as long as its song stays as long as the song (S1-80: the song is seconds, not frames)."""
    from setup_wizard.kyoushvi import song
    render = scene.render
    if (render.fps, abs(render.fps_base - fps_base) < 1e-6) != (fps, True):
        fitted = song.is_fitted(scene)
        render.fps, render.fps_base = fps, fps_base
        if fitted:
            song.fit_range(scene)
        _say_rate_changed(scene)


_UPDATES = {"walk": "Update Walk in Motion", "dance": "Update Dance in Motion", "idle": "Update Idle in Motion",
            "ragdoll": "Update Ragdoll", "lipsync": "Update Lipsync in Face & mouth"}


def _say_rate_changed(scene):
    """Keys made at the old rate keep their frames, so their timing in seconds changed: say which results now show
    Update (results.changed lights it, review fix)."""
    import bpy
    from setup_wizard.kyoushvi import activity, character, results
    rate = scene.render.fps / scene.render.fps_base
    lines = []
    for rig in character.all_rigs(scene):
        for feature, made_at in results.rate_changed(scene, rig):
            lines.append("%s on %s (made at %g fps: %s)" % (feature.capitalize(), rig.name, made_at,
                                                             _UPDATES.get(feature, "Update")))
    if lines:
        activity.log(bpy.context, activity.WARNING, "Frame rate now %g fps. Keys keep their frames, so these play at "
                     "another speed until updated: %s" % (rate, "; ".join(lines)))


def _set_fps(scene, value):
    if value == _OTHER_RATE:
        return  # the scene's own rate picked again: nothing changes
    set_frame_rate(scene, value)


class KYOUSHVI_OT_MakeShotReady(Operator):
    bl_idname = "kyoushvi.make_shot_ready"
    bl_label = "Make Shot Ready"
    bl_description = (
        "Create a camera aimed at the character and set the video size and MP4 output (with sound) for the "
        "chosen format (the frame rate is in Shot options). Run it again or change the format any time; "
        "a camera you moved or animated stays where it is, only its zoom adapts"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        try:
            message = make_shot_ready(scene, scene.ky_shot_format, scene.ky_shot_framing,
                                      fast=scene.ky_shot_fast, show_safe_area=scene.ky_shot_safe_area)
        except ValueError as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        for area in context.screen.areas if context.screen else []:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
        self.report({"INFO"}, message)
        return {"FINISHED"}


class KYOUSHVI_OT_Reframe(Operator):
    bl_idname = "kyoushvi.reframe_shot"
    bl_label = "Reframe"
    bl_description = (
        "Put the shot camera back where Animate frames the character for this format and framing. "
        "The place, angle and zoom you gave the camera are replaced (Ctrl+Z brings them back)"
    )
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        scene = context.scene
        state = camera_state(scene)
        if state == VMD:
            cls.poll_message_set("The VMD camera is the motion maker's: Animate does not move it")
            return False
        if state == KEYED:
            cls.poll_message_set("The camera has keyframes: Animate does not move an animated camera")
            return False
        if state != KEPT:
            cls.poll_message_set("Animate already frames this camera")
            return False
        if _attached(scene.camera):
            cls.poll_message_set("The camera follows a parent or a constraint: remove it to let Animate place it")
            return False
        return True

    def execute(self, context):
        scene = context.scene
        try:
            message = make_shot_ready(scene, scene.ky_shot_format, scene.ky_shot_framing, fast=scene.ky_shot_fast,
                                      show_safe_area=scene.ky_shot_safe_area, reframe=True)
        except ValueError as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, message)
        return {"FINISHED"}


def draw_camera_state(layout, context):
    """One line under the Shot button when the camera is the user's: what is kept, and the way back."""
    state = camera_state(context.scene)
    if state == KEPT:
        row = layout.row(align=True)
        row.label(text="Camera kept (you moved it)", icon="LOCKED")
        row.operator(KYOUSHVI_OT_Reframe.bl_idname, icon="FILE_REFRESH")
    elif state == KEYED:
        layout.label(text="Camera keyframes kept: only zoom and shift adapt", icon="DECORATE_KEYFRAME")
    elif state == VMD:
        layout.label(text="VMD camera: kept as its maker made it", icon="LOCKED")


def draw(layout, context, main_scale=1.25):
    """The Shot section of the Animate panel: format, framing, then its one main button."""
    scene = context.scene
    layout.row(align=True).prop(scene, "ky_shot_format", expand=True)
    layout.row(align=True).prop(scene, "ky_shot_framing", expand=True)
    from setup_wizard.kyoushvi import camera_moves, shot_extras
    camera_moves.draw(layout, context)
    shot_extras.draw_cast(layout, context)
    button = layout.row()
    button.scale_y = main_scale
    button.operator(KYOUSHVI_OT_MakeShotReady.bl_idname, icon="OUTLINER_OB_CAMERA")
    note = layout.row()
    note.alignment = "CENTER"
    if shot_made(scene):
        kind = "MP4" if scene.render.image_settings.file_format == "FFMPEG" else "PNG frames"
        note.label(text="%d x %d · %s fps · %s" % (
            scene.render.resolution_x, scene.render.resolution_y, fps_label(scene.render), kind))
        draw_camera_state(layout, context)
    else:
        note.label(text="creates the camera, sets the size")


def draw_advanced(layout, context):
    """Shot options: the frame rate is set here only (Render shows it)."""
    scene = context.scene
    layout.row(align=True).prop(scene, "ky_shot_fps", expand=True)
    layout.prop(scene, "ky_shot_fast")
    layout.prop(scene, "ky_shot_safe_area")
    layout.prop(scene, "ky_shot_even_lines")


_SCENE_PROPERTIES = {
    "ky_shot_format": bpy.props.EnumProperty(
        name="Format", default="9:16", update=_apply_from_scene,
        description="Shape of the video. Make Shot Ready uses it; after that the shot follows every change",
        items=[("9:16", "9:16", "TikTok, Reels, Shorts (1080 x 1920)"),
               ("4:5", "4:5", "Instagram feed (1080 x 1350)"),
               ("1:1", "1:1", "Square (1080 x 1080)"),
               ("3:4", "3:4", "Portrait (1080 x 1440)"),
               ("16:9", "16:9", "Landscape (1920 x 1080)")]),
    "ky_shot_framing": bpy.props.EnumProperty(
        name="Framing", default="FULL", update=_apply_from_scene,
        description="How much of the character the camera shows. Make Shot Ready uses it; after that the "
                    "shot follows every change",
        items=[("FULL", "Full Body", "Head to toe"),
               ("HALF", "Half Body", "From the waist up"),
               ("FACE", "Face", "Close-up of the head")]),
    "ky_shot_fps": bpy.props.EnumProperty(
        name="Frames per Second", items=_list_fps, get=_get_fps, set=_set_fps,
        options=set(),  # the scene's own frame rate, not something to keyframe
        description="How many pictures per second the video has: the scene's frame rate, changed right away. "
                    "Pick it before animating, since a motion keeps its frames"),
    "ky_shot_fast": bpy.props.BoolProperty(
        name="Fast Render", default=False, update=_fast_update,
        description="Render at half size with fewer samples. Quicker and lighter on a 4 GB graphics card, "
                    "for previews"),
    "ky_shot_safe_area": bpy.props.BoolProperty(
        name="Show Safe Area", default=True, update=_safe_area_update,
        description="Show in the camera view where platforms put titles, captions and buttons"),
    "ky_shot_angle": bpy.props.EnumProperty(
        name="Angle", default="AUTO", update=_apply_from_scene,
        description="Where the camera looks from. After Make Shot Ready the shot follows every change",
        items=[("AUTO", "Auto", "Hero for Full Body, Mid for Half Body, Close-up for Face"),
               ("HERO", "Hero", "Low camera looking up a little, wide lens: the character looks strong and tall"),
               ("MID", "Mid", "From chest height, nearly level"),
               ("CLOSE", "Close-up", "Portrait lens from just above the eyes"),
               ("LOW34", "Low 3/4", "Low and turned to the side, so the face and body show their shape"),
               ("FLAT", "Flat", "Level and straight from the front, like a reference sheet")]),
    "ky_shot_move": bpy.props.EnumProperty(
        name="Move", default="AUTO", update=_apply_from_scene,
        description="How the camera moves during the shot. Its keyframes are Animate's until you edit them",
        items=[("AUTO", "Auto", "Follow a character that walks somewhere, else stay still"),
               ("STILL", "Still", "The camera does not move"),
               ("PUSH_IN", "Push In", "The camera slowly comes closer over the whole shot"),
               ("ORBIT", "Orbit", "The camera slowly turns around the characters"),
               ("FOLLOW", "Follow", "The camera travels with the characters, smoothed")]),
    "ky_shot_handheld": bpy.props.BoolProperty(
        name="Handheld", default=False, update=_apply_from_scene,
        description="A light wobble, as if the camera were held in the hand"),
    "ky_shot_beat_zoom": bpy.props.BoolProperty(
        name="Beat Zoom", default=False, update=_apply_from_scene,
        description="A small zoom punch on every beat of the song (Song slot, or Dance's BPM)"),
    "ky_shot_even_lines": bpy.props.BoolProperty(
        name="Even Line Weight", default=True, update=_even_lines_update,
        description="Keep the outline about 2 pixels wide in every framing (thin lines also in close-ups). "
                    "Off puts the outline thickness back as it was"),
}


_CLASSES = (KYOUSHVI_OT_MakeShotReady, KYOUSHVI_OT_Reframe)


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    # The Song slot (S1-80) is a part of its own in kyoushvi/__init__ ("song", right after this one).


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
