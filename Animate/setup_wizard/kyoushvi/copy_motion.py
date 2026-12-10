# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Copy Motion: the animation made on one character, onto another (R5, Kyoushvi 19 Nov 2026: "jika aku ingin buat
lagi dikarakter lain sangat melelahkan jika mengulang dari awal").

Two ways, one code path: Copy Motion takes it straight from another character in the scene; Save Motion keeps it in
the library (library_store.py) for other files, and Apply puts it on. Kyoushvi's choices (19 Nov 2026): body, face
and mouth, the movement of the whole character, hair/cloth/chest baked again; keyed on every frame.
- Body: read and written by the Pose & Motion Library (pose_library.py): bone turns in rig space, matched by rest
  direction, so other games, proportions and A-poses work; arms and legs end up in FK.
- Face and mouth: the shape key values as they show on screen in every frame (sliders, face rig, keys of the shape
  keys themselves, all summed). Blender works the drivers out on a one-vertex stand-in (_FaceReader), so the
  character's heavy meshes are not evaluated on every frame. On the other character they go to its face
  sliders (face_sliders.py), matched by name first, then by meaning between games: mouth vowels
  (lipsync.mouth_keys_for), mouth expressions (mouth_shapes.expressions_for) and blinks (BLINKS). A key with no
  match is named in the report. The lower jaw/teeth follow the copied mouth as in lipsync (Jaw Follow).
- Eyes (Kyoushvi, 20 Nov 2026: "motion mata tidak tercopy sama sekali"): every game moves them its own way (eyeball
  bones turned by a target bone, a face rig control over look shape keys), so the gaze itself is kept per frame and
  put on through the other character's own eye control (eye_gaze.py).
- Movement: the rig object's own movement (a jump keyed in Object Mode) and the root bone's, from the first frame
  on, turned to the other character's facing and scaled by the hip heights.
- Hair, cloth, chest: not copied (every character has its own hair bones); the spring and chest bounce the source
  had, or the target already had, are baked again on the target over the copied frames (secondary.py).
The target's motion in those frames is replaced: body controls, the face sliders that get a match, and the hand
sliders (the copied fingers already hold them). A Dance layer of the target stays on top (said in the report).
Spec: docs/kyoushvi/specs/R5-copy-motion.md.

S1-50 (docs/kyoushvi/specs/S1-50.md; audit MOTION-15, PERF-05, MOTION-V1): Copy Motion, library Apply of a motion
and Save Motion are jobs (jobs.py): one frame per step, a status line with progress, Esc stops and puts everything
back (the target is held by a character.Transaction from its first write). Frames are stepped inside stepped():
bake.stepping, which also hides the other characters' rigs and keeps the hidden ones still. Keys are written in
bulk by keyops (owned by FEATURE, so the keys a copy covers stay in the ledger), the IK/FK switches as CONSTANT
holds and the hand sliders as level holds that keep the earlier values outside the copied frames; every control is
keyed in its own rotation mode. When nothing animates the target over the copied frames, Copy Motion reads the
source's frame k and solves the target's frame k-1 in one evaluation (_copy_one_pass); otherwise it reads the
source first and solves afterwards. The body keys are the same as before S1-50, bit for bit, either way. Hair,
cloth and chest are baked again inside a stepping block that hides every other character.
"""
import re
import traceback
from contextlib import contextmanager

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import (activity, anim_utils, bake, character, character_profile, chest_bounce, eye_gaze,
                                   face_sliders, hand_sliders, jobs, keyops, lipsync, mouth_follow, mouth_shapes,
                                   pose_library, results, secondary, sway_spring)
from setup_wizard.kyoushvi import library_store as store
from setup_wizard.kyoushvi import performance_mode as pm

FEATURE = "copy"   # keyops owner of every key a pasted motion writes (Copy Motion and library Apply alike)
LIMB_ITEMS = (
    ("IK", "IK Limbs", "Arms and legs end up in IK: planted feet stay put and sit on the floor, hands on the body "
                       "stay on it, whatever the body size (Back to FK with the rig's IK-FK slider)"),
    ("FK", "FK Limbs", "Arms and legs end up in FK with the other character's bone angles (feet may slide or "
                       "sink on other proportions)"),
)
# Frames are stepped with every other object that does not feed the rig hidden: geometry and the other rigs too.
STEPPED = bake.GEOMETRY_TYPES | {"ARMATURE"}


@contextmanager
def stepped(scene, rigs, *, keep=(), bare=()):
    """bake.stepping() that also keeps the hidden characters still while the frames are stepped.

    A rig hidden in the viewport is still evaluated on every frame when it is animated: Blender keeps it for the
    objects that follow it (WuWa's Head Origin and highlight empties have constraints and drivers on its head). On
    the harness files that is the other character's whole pose, 2-4 ms a frame (S1-50: Changli -> Yvonne). So for
    as long as the frames are stepped, each hidden rig's action is taken off (and its NLA switched off), and put
    back exactly (action, slot, NLA) when the block ends, also on Esc or an error. Rigs that stay visible (needed,
    or in Pose Mode) are left alone. The same goes for the shape-key drivers of the hidden meshes (a WuWa face has
    over 100; they are worked out on every frame although the mesh is hidden): muted while the frames are stepped,
    on again afterwards. Copy Motion reads the face through its own stand-in (_FaceReader). Yields the
    bake.Stepping record."""
    with bake.stepping(scene, rigs, keep=keep, bare=bare, types=STEPPED) as state:
        stilled, muted = [], []
        try:
            for obj in state.hidden:
                keys = getattr(obj.data, "shape_keys", None) if obj.type == "MESH" else None
                animation = keys.animation_data if keys is not None else None
                for driver in animation.drivers if animation is not None else ():
                    if not driver.mute:
                        driver.mute = True
                        muted.append(driver)
            for obj in state.hidden:
                animation = obj.animation_data if obj.type == "ARMATURE" else None
                if animation is None or animation.use_tweak_mode:
                    continue
                nla = animation.use_nla and len(animation.nla_tracks) > 0
                if animation.action is None and not nla:
                    continue
                stilled.append((obj, animation.action, animation.action_slot, animation.use_nla))
                if animation.action is not None:
                    animation.action = None
                if nla:
                    animation.use_nla = False
            yield state
        finally:
            for driver in reversed(muted):
                try:
                    driver.mute = False
                except ReferenceError:   # its mesh was removed while the frames were stepped
                    state.gone += 1
            for obj, action, slot, use_nla in reversed(stilled):
                try:
                    animation = obj.animation_data
                    if action is not None:
                        animation.action = action
                        if slot is not None and animation.action_slot != slot:
                            animation.action_slot = slot
                    if animation.use_nla != use_nla:
                        animation.use_nla = use_nla
                except ReferenceError:   # removed while the frames were stepped: nothing to put back
                    state.gone += 1

VOWELS = lipsync.VOWELS
# Eyes closing, per game (WuWa E_Close, Endfield Blink, NTE biyan = 闭眼, MMD まばたき, VRoid, ARKit).
BLINKS = character_profile.COPY_BLINKS
_HAND_PARTS = ("WHOLE", "UPPER", "HANDS")   # library parts whose copy holds the fingers
_MOVED = 1e-4                               # less than this (hip heights, radians) is no movement


# ---------------------------------------------------------------- face: which key goes where
def face_map(source_names, target_names, wanted=None):
    """({source key: [(target key, factor), ...]}, [source keys with no match]) for the keys in `wanted`
    (default: all). Same name first, then mouth vowels, mouth expressions and blinks by meaning. No bpy data."""
    wanted = list(source_names if wanted is None else wanted)
    exact = set(target_names)
    lower = {name.strip().lower(): name for name in target_names}

    def find(name):
        return name if name in exact else lower.get(name.strip().lower())

    mapping = {}

    def put(source, pairs):
        if source in wanted and source not in mapping and pairs:
            mapping[source] = pairs

    for name in wanted:
        if find(name):
            put(name, [(find(name), 1.0)])
    source_mouth, target_mouth = lipsync.mouth_keys_for(source_names), lipsync.mouth_keys_for(target_names)
    if target_mouth["OPEN"] is not None:
        for vowel in VOWELS:
            if source_mouth[vowel]:
                own = target_mouth[vowel]
                put(source_mouth[vowel], [(own or target_mouth["OPEN"], 1.0 if own else lipsync.OPENNESS[vowel])])
        if source_mouth["OPEN"]:
            put(source_mouth["OPEN"], [(target_mouth["A"] or target_mouth["OPEN"], 1.0)])
    source_faces, target_faces = mouth_shapes.expressions_for(source_names), mouth_shapes.expressions_for(target_names)
    for expression, keys in source_faces.items():
        found = target_faces.get(expression)
        if not found:
            continue
        if len(keys) == len(found):
            for source, target in zip(keys, found):
                put(source, [(target, 1.0)])
        else:   # WuWa's two smile halves onto one smile key: half each, so both together are the whole smile
            for source in keys:
                put(source, [(target, 1.0 / len(keys)) for target in found])
    source_lower = {name.strip().lower(): name for name in source_names}
    for candidates in BLINKS.values():   # NTE writes biyan_L on one character and biyan_l on another
        source = next((source_lower[c.lower()] for c in candidates if c.lower() in source_lower), None)
        target = next((find(name) for name in candidates if find(name)), None)
        if source and target:
            put(source, [(target, 1.0)])
    return mapping, sorted(name for name in wanted if name not in mapping)


# ---------------------------------------------------------------- reading the source
def _has_shape_key_animation(obj):
    keys = getattr(obj.data, "shape_keys", None) if obj.type == "MESH" else None
    anim = keys.animation_data if keys is not None else None
    if anim is None:
        return False
    if any(not drv.mute for drv in anim.drivers):
        return True
    if anim.use_nla and any(not track.mute and len(track.strips) for track in anim.nla_tracks):
        return True
    return any(not curve.mute and len(curve.keyframe_points) for curve in anim_utils.action_fcurves(keys))


def _linked_armatures(scene, rig):
    """Armatures whose pose bones follow `rig` via constraints (e.g. an MMR base armature driven by Rigify)."""
    linked = []
    for obj in scene.objects:
        if obj == rig or obj.type != "ARMATURE" or obj.pose is None:
            continue
        if any(getattr(con, "target", None) == rig for bone in obj.pose.bones for con in bone.constraints):
            linked.append(obj)
    return linked


def _face_blocks(scene, rig):
    """{shape key name: (mesh object, key block)}: where each of the character's expressions is read."""
    blocks = {name: entries[0] for name, entries in face_sliders.face_keys(scene, rig).items()}
    if blocks or not character.is_motion_source(rig):
        return blocks
    # External Rigify rigs (like MMR's RIG-*) often drive a second base armature that holds the face meshes:
    # read those meshes' shape keys only when they actually carry animation or drivers (W-07).
    for slave in _linked_armatures(scene, rig):
        for name, entries in face_sliders.face_keys(scene, slave).items():
            if name not in blocks and any(_has_shape_key_animation(obj) for obj, _block in entries):
                blocks[name] = entries[0]
    return blocks


_TARGET_FIELDS = ("data_path", "bone_target", "transform_type", "transform_space", "rotation_mode",
                  "context_property", "use_fallback_value", "fallback_value")


def _copy_driver(source, copy, swap):
    """Make driver F-curve `copy` work like `source`; `swap` replaces IDs (the face's own key and mesh) with
    the stand-in's. Returns False for what is not copied (F-curve modifiers)."""
    if len(source.modifiers):
        return False
    old, new = source.driver, copy.driver
    while copy.modifiers:   # a new driver may come with a default modifier or variable
        copy.modifiers.remove(copy.modifiers[0])
    for variable in list(new.variables):
        new.variables.remove(variable)
    new.type, new.use_self = old.type, old.use_self
    for variable in old.variables:
        made = new.variables.new()
        made.name, made.type = variable.name, variable.type
        for target, into in zip(variable.targets, made.targets):
            if variable.type == "SINGLE_PROP":
                into.id_type = target.id_type
            into.id = swap.get(target.id, target.id)
            for field in _TARGET_FIELDS:
                if hasattr(target, field):
                    setattr(into, field, getattr(target, field))
    new.expression = old.expression
    copy.keyframe_points.clear()
    copy.keyframe_points.add(len(source.keyframe_points))
    for point, into in zip(source.keyframe_points, copy.keyframe_points):
        into.co, into.interpolation = point.co, point.interpolation
        into.handle_left_type, into.handle_right_type = point.handle_left_type, point.handle_right_type
        into.handle_left, into.handle_right = point.handle_left, point.handle_right
    copy.extrapolation = source.extrapolation
    copy.update()
    return True


_ARRAY_SUFFIX = re.compile(r"(\[\d+\]|\.[xyzw])$")
_FINGER_ANY = re.compile(r"(thumb|f_index|f_middle|f_ring|f_pinky|palm)")


def _driver_stays_still(driver, rig, active_paths):
    """True when `driver` reads only unkeyed, undriven single properties on `rig` (and `rig` has no NLA), so its
    evaluated value cannot change across frames."""
    if active_paths is None or len(driver.modifiers):
        return False
    if driver.driver.type == "SCRIPTED" and _TIME_WORD.search(driver.driver.expression):
        return False
    for var in driver.driver.variables:
        if var.type != "SINGLE_PROP":
            return False
        for tgt in var.targets:
            path = tgt.data_path or ""
            if (tgt.id != rig or not path or path in active_paths
                    or _ARRAY_SUFFIX.sub("", path) in active_paths):
                return False
    return True


def _active_rig_paths(rig):
    """Set of keyed or driven data_paths on `rig` when `rig` has no active NLA tracks, else None."""
    anim = rig.animation_data
    if anim is not None and anim.use_nla and any(not t.mute and len(t.strips) for t in anim.nla_tracks):
        return None
    paths = {curve.data_path for curve in keyops.fcurves(rig) if not curve.mute and len(curve.keyframe_points)}
    if anim is not None:
        paths.update(drv.data_path for drv in anim.drivers if not drv.mute)
    return paths


class _FaceReader:
    """The character's shape key values per frame, without evaluating its meshes (a WuWa body of 69k vertices
    took ~45 ms a frame): a one-vertex stand-in mesh carries copies of the face's shape key drivers, so Blender
    works them out itself (sliders, WuWa and Endfield face rigs alike); keys without a driver are read off their
    own curves. A driver that cannot be copied (F-curve modifiers) makes it read the real meshes instead
    (`needs_meshes`). The stand-in is removed by close()."""

    def __init__(self, scene, blocks, rig_swap=None, rig=None, active_paths=None, depsgraph=None):
        self.blocks = blocks
        self.own, self.driven, self.needs_meshes = [], [], False
        self.mesh = bpy.data.meshes.new("KY Copy Motion face")
        self.mesh.from_pydata([(0.0, 0.0, 0.0)], [], [])
        self.object = bpy.data.objects.new("KY Copy Motion face", self.mesh)
        scene.collection.objects.link(self.object)
        self.object.shape_key_add(name="Basis")
        key = self.mesh.shape_keys
        key.animation_data_create()
        extra_swap = rig_swap or {}
        eval_keys = {}
        for name, (obj, block) in blocks.items():
            source_key = block.id_data
            path = 'key_blocks["%s"].value' % bpy.utils.escape_identifier(name)
            drivers = source_key.animation_data.drivers if source_key.animation_data else None
            driver = drivers.find(path) if drivers is not None else None
            lo, hi = float(block.slider_min), float(block.slider_max)
            if driver is None or driver.mute:
                curve = next((c for c in anim_utils.action_fcurves(source_key) if c.data_path == path), None)
                self.own.append((name, curve, float(block.value), lo, hi))
                continue
            if rig is not None and _driver_stays_still(driver, rig, active_paths):
                if depsgraph is not None:
                    if source_key not in eval_keys:
                        eval_keys[source_key] = source_key.evaluated_get(depsgraph)
                    val = float(eval_keys[source_key].key_blocks[name].value)
                else:
                    val = float(block.value)
                self.own.append((name, None, val, lo, hi))
                continue
            made = self.object.shape_key_add(name=name, from_mix=False)
            made.slider_min, made.slider_max, made.value = lo, hi, 0.0
            swap = {source_key: key, obj: self.object, obj.data: self.mesh}
            swap.update(extra_swap)
            if not _copy_driver(driver, made.driver_add("value"), swap):
                self.needs_meshes = True
            self.driven.append((name, lo, hi))
        self._buf = np.empty(len(self.driven) + 1, dtype=np.float64) if self.driven else None

    def read(self, depsgraph, frame):
        values = {}
        if self.driven:
            evaluated = self.mesh.shape_keys.evaluated_get(depsgraph)
            evaluated.key_blocks.foreach_get("value", self._buf)
            for idx, (name, lo, hi) in enumerate(self.driven, start=1):
                val = float(self._buf[idx])
                values[name] = lo if val < lo else (hi if val > hi else val)
        for name, curve, default, lo, hi in self.own:
            val = float(curve.evaluate(frame)) if curve is not None and not curve.mute else default
            values[name] = lo if val < lo else (hi if val > hi else val)
        return values

    def close(self):
        bpy.data.objects.remove(self.object, do_unlink=True)
        bpy.data.meshes.remove(self.mesh)


def _read_face(blocks, depsgraph):
    """The shape key values as evaluated now (drivers, sliders and keys included)."""
    evaluated, values = {}, {}
    for name, (_obj, block) in blocks.items():
        key = block.id_data
        if key not in evaluated:
            evaluated[key] = key.evaluated_get(depsgraph)
        values[name] = evaluated[key].key_blocks[name].value
    return values


def _world_height(rig):
    return pose_library._hip_height(rig) * rig.matrix_world.to_scale().z


def _rows(rotations, translations):
    return [[round(float(v), 6) for v in list(t) + list(q)] for t, q in zip(translations, rotations)]


def _move_entry(rig, worlds, roots):
    """The "move" part of an item from the rig object's world matrix and the root bone's matrix per frame."""
    entry = {"object": None, "root": None}
    first = worlds[0]
    turn = first.to_3x3().normalized().to_quaternion()
    height = _world_height(rig) or 1.0
    rotations, translations, moved = [], [], False
    for world in worlds:
        shift = turn.inverted() @ (world.translation - first.translation) / height
        rotation = turn.inverted() @ world.to_3x3().normalized().to_quaternion()
        if rotations:
            rotation.make_compatible(rotations[-1])
        rotations.append(rotation)
        translations.append(shift)
        moved = moved or shift.length > _MOVED or rotation.angle > _MOVED
    if moved:
        entry["object"] = _rows(rotations, translations)
    if roots:
        height = pose_library._hip_height(rig)
        rotations, translations, moved = [], [], False
        for basis in roots:
            rotation = basis.to_quaternion()
            if rotations:
                rotation.make_compatible(rotations[-1])
            rotations.append(rotation)
            translations.append(basis.translation / height)
            moved = moved or translations[-1].length > _MOVED or rotation.angle > _MOVED
        if moved:
            entry["root"] = _rows(rotations, translations)
    return entry if entry["object"] or entry["root"] else None


def _secondary_entry(scene, rig):
    """What hair, cloth and chest the source has, to bake again on the target."""
    spring = {part: entry.get("settings") or {} for part, entry in results.spring_parts(rig).items()}
    chest = None
    if results.chest_span(rig) is not None:
        made = (results.record(rig, results.CHEST) or {}).get("settings") or {}
        chest = float(made.get("strength", scene.ky_chest_bounce_strength))
    return {"spring": spring, "chest": chest}


class Progress:
    """Counts the steps of a Copy Motion, Apply or Save Motion job for its status line: step(text) -> jobs.Progress."""

    def __init__(self, total):
        self.done, self.total = 0, max(1, int(total))

    def step(self, text):
        self.done += 1
        return jobs.Progress(min(self.done, self.total), self.total, text)


def _step(progress, text):
    return progress.step(text) if progress is not None else None


def _thin_steps(rig, start, end, progress, feature=FEATURE):
    """keyops.thin_owned_steps on the copy keys of start-end, one yield per bone group (D-5, Q-06). The status line
    stays where it is (the job's total does not count these steps). Esc there: the Transaction puts the rig back.
    Returns keyops.Thinned."""
    steps = keyops.thin_owned_steps(rig, feature, frame_range=(start, end))
    if progress is None:
        return (yield from steps)
    return (yield from jobs.relabel(steps, min(progress.done, progress.total), progress.total, "fewer keys"))


class _Capture:
    """Reads a source rig frame by frame for a library item: body turns, face values, gaze and movement. Made before
    the frames are stepped (its face stand-in must be kept visible: keep / bare), read() after each frame_set(),
    item() at the end, close() always (it removes the face stand-in). The source rig itself is read, not a
    stripped copy: only the target is solved on a SolveRig."""

    def __init__(self, context, rig, face=True, move=True, contacts=True, exclude_controls=()):
        scene = context.scene
        self.context, self.rig, self.move = context, rig, move
        self.exclude_controls = set(exclude_controls)
        # Q-05: where the source's soles and palms touch, read on every frame (item "contacts")
        self.measures = pose_library.body_measures(rig)
        self.body = pose_library.Body(rig) if contacts else None
        self.body_reads = self.body.source_reads() if self.body is not None else []
        self.touches, self.floor = [], None
        self.blocks = _face_blocks(scene, rig) if face else {}
        self.faces = {key: [] for key in self.blocks}
        self.rest, self.frames, self.offsets, self.worlds, self.roots = None, [], [], [], []
        self.gaze = None
        self.reader = None
        active_paths = _active_rig_paths(rig) if self.blocks else None
        try:
            gaze = eye_gaze.Reader(scene, rig, list(self.blocks)) if face else None
            self.gaze = gaze if gaze is not None and gaze.works else None
            if self.blocks:
                rig.update_tag()
                context.view_layer.update()
                depsgraph = context.evaluated_depsgraph_get()
                self.reader = _FaceReader(scene, self.blocks, rig=rig, active_paths=active_paths, depsgraph=depsgraph)
        except Exception:
            self.close()
            raise
        self.root = rig.pose.bones.get("root")
        full_known = pose_library.controls(rig)
        self.full_rest = {
            name: pose_library._rounded((entry.source.bone.matrix_local.to_3x3() @ pose_library._Y).normalized())
            for name, entry in full_known.items()
        }
        active_known = {name: entry for name, entry in full_known.items() if name not in self.exclude_controls}
        self.read_pose = pose_library.capture_reader(rig, known=active_known)
        self.bare = []
        if self.reader is not None and self.reader.needs_meshes:
            for obj, _block in self.blocks.values():
                if obj not in self.bare:
                    self.bare.append(obj)
        self.keep = [self.reader.object] if self.reader is not None else []

    def read(self, frame):
        """Read the rig as it is now (the scene is on `frame`). Returns the body turns of this frame."""
        _now_rest, turns, offset = self.read_pose()
        self.rest = self.rest or self.full_rest
        self.frames.append(turns)
        self.offsets.append(offset)
        reader = self.reader
        if reader is not None:
            depsgraph = self.context.evaluated_depsgraph_get()
            values = _read_face(self.blocks, depsgraph) if reader.needs_meshes else reader.read(depsgraph, frame)
            for key, value in values.items():
                self.faces[key].append(round(float(value), 4))
        if self.gaze is not None:
            self.gaze.sample()
        if self.move:
            self.worlds.append(self.rig.matrix_world.copy())
            if self.root is not None:
                self.roots.append(self.root.matrix_basis.copy())
        if self.body is not None:
            if self.floor is None:
                self.floor = (pose_library._placement(self.rig) @ Vector((0.0, 0.0, self.body.floor))).z
            self.touches.append(self.body.points(pose_library.world_matrices(self.rig, self.body_reads)))
        return turns, offset

    def close(self):
        if self.reader is not None:
            self.reader.close()
            self.reader = None

    def item(self, kind="motion", name="", category=""):
        scene, rig = self.context.scene, self.rig
        source_tag = str(rig.get(pm.GAME_KEY, "")) or ("MOTION_SOURCE" if character.is_motion_source(rig) else "")
        item = store.new_item(kind, name or rig.name, category, scene.render.fps / scene.render.fps_base, self.rest,
                              self.frames, self.offsets, source=source_tag)
        item["body"] = dict(self.measures)
        if self.blocks:
            item["face"] = {"names": list(self.blocks),
                            "values": {key: values for key, values in self.faces.items()
                                       if max(map(abs, values)) > 1e-4}}
        if self.gaze is not None:
            gazes = self.gaze.finish(self.faces, len(self.frames))
            if gazes:
                item["gaze"] = gazes
                if self.gaze.look_keys() and item.get("face"):
                    item["face"]["look"] = self.gaze.look_keys()
        if self.move and kind == "motion":
            item["move"] = _move_entry(rig, self.worlds, self.roots)
        if self.body is not None and kind == "motion" and self.touches:
            item["contacts"] = pose_library.contact_signals(
                self.body, self.touches, scene.render.fps / scene.render.fps_base, self.floor,
                pose_library.world_scale(rig))
        if kind == "motion":
            item["secondary"] = _secondary_entry(scene, rig)
        return item


def capture_steps(context, rig, first, last, kind="motion", name="", category="", face=True, move=True,
                  progress=None):
    """A generator (one frame per yield) that returns a library item (library_store) of the rig's animation over
    [first, last]: body, and face / movement when asked. Reads only; the frame is put back at the end, and so is
    everything bake.stepping hid, also when it is stopped early."""
    scene = context.scene
    reading = _Capture(context, rig, face, move)
    try:
        with stepped(scene, [rig], keep=reading.keep, bare=reading.bare):
            for frame in range(first, last + 1):
                scene.frame_set(frame)
                reading.read(frame)
                yield _step(progress, "reading %s frame %d" % (display_name(rig), frame))
    finally:
        reading.close()
    return reading.item(kind, name, category)


def capture(context, rig, first, last, kind="motion", name="", category="", face=True, move=True):
    """capture_steps() run to the end right here (inside a running job: as part of it). Returns the item."""
    return jobs.run_sync(capture_steps(context, rig, first, last, kind, name, category, face, move))


# ---------------------------------------------------------------- writing on the target
def curve_map(rig):
    """{(data path, index): F-curve} of the rig's own channelbag, looked up once (S1-50: each slider used to search
    every curve of the action)."""
    return {(curve.data_path, curve.array_index): curve for curve in keyops.fcurves(rig)}


def _now(curves, owner, prop, path, frames):
    """A slider's values over `frames` as they are before the copy (its curve, or its fixed value)."""
    curve = curves.get((path, 0))
    if curve is None:
        return np.full(len(frames), float(owner.get(prop, 0.0)))
    return np.array([curve.evaluate(frame) for frame in frames])


def _face_targets(context, rig, face):
    """(mapping, unmatched, target names) for putting `face` on the rig; makes its face sliders when needed."""
    values = face.get("values") or {}
    if not values:
        return {}, [], []
    if not face_sliders.is_set_up(rig):
        face_sliders.set_up(context.scene, rig)
    targets = face_sliders.names(rig)
    mapping, unmatched = face_map(face.get("names") or list(values), targets, list(values))
    return mapping, unmatched, targets


def _sums(face, mapping, positions):
    """{target key: values at `positions`}: every source key that maps there, times its factor."""
    sums = {}
    for source, pairs in mapping.items():
        series = face["values"][source]
        values = np.interp(positions, np.arange(len(series)), series)
        for target, factor in pairs:
            sums[target] = sums.get(target, 0.0) + factor * values
    return sums


def _clip(owner, prop, values):
    limits = owner.id_properties_ui(prop).as_dict()
    return np.clip(values, limits.get("min", 0.0), limits.get("max", 1.0))


def _queue_span(writer, path, index, values, start, group):
    """Queue one key per frame from `start`, replacing that channel's keys in those frames (owned displace)."""
    values = np.asarray(values, dtype=np.float64).reshape(-1)
    frames = np.arange(start, start + len(values), dtype=np.float64)
    writer.keys(path, index, frames, values, group=group, displace=(float(start), float(start + len(values) - 1)))


def _follow_jaw(context, rig, targets, sums, start, feature=FEATURE):
    """The lower jaw / teeth follow the copied mouth (as lipsync does). Returns the plan kind or ""."""
    scene = context.scene
    mouth = lipsync.mouth_keys_for(targets)
    if mouth["OPEN"] is None or scene.ky_lipsync_jaw <= 0.0:
        return ""
    opening, seen = 0.0, set()
    for vowel in VOWELS:
        key = mouth[vowel] or mouth["OPEN"]
        if key in sums and key not in seen:
            seen.add(key)
            opening = opening + sums[key] * (mouth_follow.JAW[vowel] if mouth[vowel] else 1.0)
    if not seen:
        return ""
    plan = mouth_shapes.jaw_plan(context, rig, mouth["OPEN"])
    drop = np.clip(np.asarray(opening) * scene.ky_lipsync_jaw, 0.0, 1.5)
    channels = mouth_follow.channel_values(plan, drop)
    paths = [path for path, _index in channels]
    if plan["kind"] == "shape":
        owner = face_sliders.owner(rig)
        paths += [face_sliders.slider_path(rig, face_sliders.prop_name(name)) for name in plan["keys"]
                  if face_sliders.prop_name(name) in owner]
    clear_own(rig, paths, (start, start + len(drop) - 1), feature)
    with keyops.Writer(rig, feature) as keys:
        if plan["kind"] == "shape":
            owner = face_sliders.owner(rig)
            for name in plan["keys"]:
                prop = face_sliders.prop_name(name)
                if prop in owner:
                    _queue_span(keys, face_sliders.slider_path(rig, prop), 0, _clip(owner, prop, drop), start, "Face")
        for (path, index), values in channels.items():
            _queue_span(keys, path, index, values, start, "Face")
    return plan["kind"]


def apply_face(context, rig, face, positions, start, weights=None, feature=FEATURE):
    """Key the copied face on the rig's face sliders from `start`, one key per frame. `weights`: per frame, how
    much of the copy shows over what was there (the library's Ease). `feature`: the keyops owner of the keys
    (motion_import passes its own). Returns (sliders keyed, unmatched keys)."""
    mapping, unmatched, targets = _face_targets(context, rig, face)
    if not mapping:
        return 0, unmatched
    sums = _sums(face, mapping, positions)
    owner = face_sliders.owner(rig)
    frames = [start + index for index in range(len(positions))]
    curves = curve_map(rig) if weights is not None else {}
    count = 0
    clear_own(rig, [face_sliders.slider_path(rig, face_sliders.prop_name(target)) for target in sums
                    if face_sliders.prop_name(target) in owner], (start, start + len(positions) - 1), feature)
    with keyops.Writer(rig, feature) as keys:
        for target, values in sums.items():
            prop = face_sliders.prop_name(target)
            if prop not in owner:
                continue
            path = face_sliders.slider_path(rig, prop)
            values = _clip(owner, prop, values)
            if weights is not None:
                values = _now(curves, owner, prop, path, frames) * (1.0 - weights) + values * weights
            _queue_span(keys, path, 0, values, start, "Face")
            count += 1
    # After the face is keyed: the jaw plan looks at the mouth as it is now.
    _follow_jaw(context, rig, targets, sums, start, feature)
    rig.update_tag()
    return count, unmatched


def _without_look(face, eyes):
    """The face without the look keys the gaze was read from, once the gaze is written (not put on twice)."""
    look = set(face.get("look") or ()) if eyes else set()
    if not look:
        return face
    return dict(face, names=[n for n in face.get("names", []) if n not in look],
                values={n: v for n, v in (face.get("values") or {}).items() if n not in look})


def apply_gaze(context, rig, gazes, positions, start, weights=None):
    """Key the copied gaze from `start` through the rig's own eye control. Returns what moved the eyes, or ""."""
    if not gazes:
        return ""
    way = eye_gaze.writer(context, rig)
    if way is None:
        return ""
    gazes = np.asarray(gazes, dtype=float)
    index = np.arange(len(gazes))
    values = np.stack([np.interp(positions, index, gazes[:, 0]), np.interp(positions, index, gazes[:, 1])], axis=1)
    if weights is not None:   # Ease: in and out of looking straight ahead
        values = values * np.asarray(weights)[:, None]
    done = way.write(rig, values, start)
    rig.update_tag()
    return done


def apply_pose_gaze(context, rig, item, key=False):
    """Put a library pose's gaze on the rig now (keyed at the current frame when `key`). Returns what moved the
    eyes, or ""."""
    gazes = item.get("gaze")
    way = eye_gaze.writer(context, rig) if gazes else None
    if way is None:
        return ""
    return way.put(rig, gazes[0], context.scene.frame_current if key else None)


def apply_pose_face(context, rig, face, key=False, eyes=""):
    """Put a library pose's face on the rig's face sliders now (keyed at the current frame when `key`). `eyes`:
    the gaze was put on (apply_pose_gaze), so the source's look keys are left out."""
    mapping, unmatched, _targets = _face_targets(context, rig, _without_look(face, eyes))
    if not mapping:
        return 0, unmatched
    owner = face_sliders.owner(rig)
    frame = context.scene.frame_current
    count = 0
    for target, values in _sums(face, mapping, [0.0]).items():
        prop = face_sliders.prop_name(target)
        if prop not in owner:
            continue
        owner[prop] = float(_clip(owner, prop, values)[0])
        if key:
            owner.keyframe_insert('["%s"]' % bpy.utils.escape_identifier(prop), frame=frame, group="Face")
        count += 1
    rig.update_tag()
    return count, unmatched


def move_channels(context, rig, move, positions, start, placements=None, height=None):
    """The copied movement of the whole character from `start`, as channels to key: (what moves ["object", "root"],
    {(data path, index): (values per frame, group)}). Steps the scene to `start` to read where the rig stands.
    `placements`: a dict that gets, per frame, the rig's world matrix ("object") and the root control's move
    ("root") the keys give, for what moves (Q-05: the contact pass places feet where the character will be).
    `height`: what the moves are scaled by, in rig units (pose_library.travel_height; default the hip height)."""
    scene = context.scene
    moved, channels = [], {}
    placements = placements if placements is not None else {}
    root_height = height
    rows = move.get("object")
    if rows:
        scene.frame_set(start)
        base = rig.matrix_world.copy()
        turn = base.to_3x3().normalized().to_quaternion()
        size = base.to_scale()
        height = root_height * size.z if root_height else _world_height(rig)
        parent = (rig.parent.matrix_world @ rig.matrix_parent_inverse).inverted() if rig.parent else Matrix.Identity(4)
        locations, rotations = [], []
        for position in positions:
            row = store.transform_at(rows, position)
            world = Matrix.LocRotScale(base.translation + turn @ (Vector(row[:3]) * height),
                                       turn @ Quaternion(row[3:]), size)
            location, rotation, _scale = (parent @ world).decompose()
            if rotations:
                rotation.make_compatible(rotations[-1])
            locations.append(location)
            rotations.append(rotation)
            placements.setdefault("object", []).append(world)
        curves = {("location", i): [v[i] for v in locations] for i in range(3)}
        curves.update(pose_library.rotation_channels("", rig.rotation_mode, rotations))
        channels.update({key: (values, "Object Transforms") for key, values in curves.items()})
        moved.append("object")
    rows, root = move.get("root"), rig.pose.bones.get("root")
    if rows and root is not None:
        # The root's movement from the first frame on, put on top of where the target's root is at `start`: where
        # the source's root stood is placement, not motion (Kyoushvi's Endfield character stood turned 19 deg on
        # its root, and the NTE character turned with it, 19 Nov 2026). Items keep the root as it was, so the
        # first row is taken out here; items saved before this work the same way.
        scene.frame_set(start)
        base = root.matrix_basis.copy()
        height = root_height or pose_library._hip_height(rig)
        first = store.transform_at(rows, 0.0)
        undo = Quaternion(first[3:]).inverted()
        locations, rotations = [], []
        for position in positions:
            row = store.transform_at(rows, position)
            shift = undo @ (Vector(row[:3]) - Vector(first[:3])) * height
            moved_root = base @ Matrix.LocRotScale(shift, undo @ Quaternion(row[3:]), None)
            rest = root.bone.matrix_local
            placements.setdefault("root", []).append(rest @ moved_root @ rest.inverted())
            location, rotation, _scale = moved_root.decompose()
            if rotations:
                rotation.make_compatible(rotations[-1])
            locations.append(location)
            rotations.append(rotation)
        prefix = root.path_from_id()
        curves = {(prefix + ".location", i): [v[i] for v in locations] for i in range(3)}
        curves.update(pose_library.rotation_channels(prefix, root.rotation_mode, rotations))
        channels.update({key: (values, "root") for key, values in curves.items()})
        moved.append("root")
    return moved, channels


def apply_move(context, rig, move, positions, start):
    """Key the copied movement of the whole character from `start`: the rig object's and the root bone's.
    Returns what moved ("object", "root")."""
    moved, channels = move_channels(context, rig, move, positions, start)
    clear_own(rig, [path for path, _index in channels], (start, start + len(positions) - 1))
    with keyops.Writer(rig, FEATURE) as keys:
        for (path, index), (values, group) in channels.items():
            _queue_span(keys, path, index, values, start, group)
    return moved


def clear_own(rig, paths, frame_range, feature=FEATURE):
    """Take this feature's own earlier keys out of `paths` in `frame_range` before they are written again, so an
    earlier paste is replaced and not buried under the new one (keyops then also still knows which curves the
    feature made: a write that replaces all of its own keys on a curve forgot that). Returns keyops.Cleared."""
    paths = set(paths)
    if not paths:
        return keyops.Cleared(0, 0, 0)
    return keyops.clear_owned(rig, feature, frame_range=frame_range, paths=paths)


def _segment_interpolation(curve, frame):
    """The interpolation a curve's value at `frame` comes from: that of the last key at or before it (CONSTANT
    before the first key, where the curve holds the first key's value)."""
    if curve is None or curve.mute or not len(curve.keyframe_points):
        return "CONSTANT"
    points = curve.keyframe_points
    co = np.empty(2 * len(points), dtype=np.float64)
    points.foreach_get("co", co)
    frames = co[0::2]
    earlier = np.nonzero(frames <= frame + keyops.FRAME_EPS)[0]
    if not len(earlier):
        return "CONSTANT"
    return points[int(earlier[np.argmax(frames[earlier])])].interpolation


def queue_level(writer, rig, path, value, start, end, *, group=None, curve=None):
    """Queue a number property held at `value` over [start, end] (a hand slider under copied fingers).

    Like keyops' switch hold: CONSTANT keys with the earlier value at start-1, `value` at start and end, and the
    value the curve had at end+1 again at end+1, other keys in [start-1, end+1] moved out of the way (they come
    back on Clear). But a slider is keyed smoothly, so the key at end+1 takes the interpolation of the key it
    interrupts: the curve after the copy then runs on to its next key as before (exactly for CONSTANT and LINEAR
    keys, all but unchanged for BEZIER) instead of staying flat until it. Read after clear_own() on `path`."""
    before = pose_library._value_at(rig, path, start - 1)
    after = pose_library._value_at(rig, path, end + 1)
    onward = _segment_interpolation(curve if curve is not None else keyops.find_fcurve(rig, path), end + 1)
    frames, values = [start - 1, start], [before, value]
    if end > start:
        frames.append(end)
        values.append(value)
    writer.keys(path, 0, frames, values, group=group, interpolation="CONSTANT", displace=(start - 1, end + 1))
    writer.keys(path, 0, [end + 1], [after], group=group, interpolation=onward)


def _hand_paths(rig, start, end):
    """[(path, curve)] of the rig's own hand sliders that are not 0 everywhere in [start, end]."""
    curves = curve_map(rig)
    found = []
    for prop in hand_sliders.all_props():
        owner = hand_sliders.home_of(rig, prop)
        if prop not in owner:
            continue
        path = hand_sliders.slider_path(rig, prop)
        curve = curves.get((path, 0))
        if curve is None or not len(curve.keyframe_points) or curve.mute:
            if abs(float(owner[prop])) < 1e-6:
                continue
        elif all(abs(curve.evaluate(frame)) < 1e-6 for frame in range(start, end + 1)):
            continue
        found.append((path, curve))
    return found


def queue_quiet_hand_sliders(writer, rig, start, end):
    """The copied fingers already hold the source's hand sliders: the target's own are held at 0 in those frames
    (queue_level: their values before start and after end stay as they were, MOTION-V1; before S1-50 a slider with
    keys ramped from its previous key down to the copy and back up to its next one)."""
    for path, curve in _hand_paths(rig, start, end):
        queue_level(writer, rig, path, 0.0, start, end, group="Hands", curve=curve)


def remake_secondary(context, rig, wanted, start, end):
    """remake_secondary_steps() run to the end now. Returns (what was baked, problem or "")."""
    return jobs.run_sync(remake_secondary_steps(context, rig, wanted, start, end))


def remake_secondary_steps(context, rig, wanted, start, end):
    """Bake hair, cloth and chest again on the rig over [start, end]: the parts the source had (`wanted`, from
    the item) and the ones the rig already had. A generator, one frame per yield (review fix: it ran inside one step
    of the Copy Motion job, 2 s and more with no redraw and no Esc). Returns (what was baked, problem or ""). Every
    other character is hidden while it steps the frames (bake.stepping, rigs included)."""
    scene = context.scene
    current = scene.frame_current
    done = []
    try:
        with stepped(scene, [rig]):
            # The chest first (Q-13): the hair's breast colliders then follow the new chest.
            own = ((results.record(rig, results.CHEST) or {}).get("settings") or {}).get("strength")
            strength = own if own is not None else wanted.get("chest")
            if strength is None and results.chest_span(rig) is not None:
                strength = scene.ky_chest_bounce_strength
            if strength is not None and chest_bounce.chest_bones(rig):
                if (yield from chest_bounce.bake_steps(scene, rig, start, end, float(strength))) is not None:
                    done.append("chest")
                    if own is None:
                        results.remember(rig, results.CHEST, {"settings": {"strength": round(float(strength), 4)}})
            parts = results.spring_parts(rig)
            for part, settings in (wanted.get("spring") or {}).items():
                if part not in parts and sway_spring.chains(rig, part):
                    parts[part] = {"settings": settings, "start": start, "end": end}
            for entry in parts.values():   # the copied frames are baked too
                entry["start"] = min(int(entry.get("start", start)), start)
                entry["end"] = max(int(entry.get("end", end)), end)
            if parts:
                results.remember(rig, results.SPRING, parts)
                if (yield from secondary.rebake_spring_steps(scene, rig)):
                    done.append("hair & cloth")
    except Exception as error:  # noqa: BLE001 - the motion is copied; the user is told what is missing
        traceback.print_exc()
        return done, str(error)
    finally:
        scene.frame_set(current)
    return done, ""


def _facts(rig, start, end):
    return {"start": start, "end": end, "controls": [], "face": 0, "unmatched": [], "moved": [], "hair": [],
            "problem": "", "dance": results.has_result(rig, results.DANCE), "eyes": "",
            "motion_source": False, "face_requested": False}


def _prepare_body(scene, rig, plan, part, feature=FEATURE):
    """Before solving, the switches go to FK and the hand sliders to 0 over the pasted frames (they change the
    bones the copy hangs on). Earlier keys of this feature there are taken out first (clear_own)."""
    start, end = plan.start, plan.end
    holds = [pose_library._switch_path(bone) for bone in plan.switches]
    if part in _HAND_PARTS:   # all of them: one an earlier copy already holds at 0 too
        holds += [hand_sliders.slider_path(rig, prop) for prop in hand_sliders.all_props()
                  if prop in hand_sliders.home_of(rig, prop)]
    clear_own(rig, holds, (start - 1, end + 1), feature)
    with keyops.Writer(rig, feature) as prep:
        if part in _HAND_PARTS:
            queue_quiet_hand_sliders(prep, rig, start, end)
        pose_library.queue_switches(prep, scene, plan)
    rig.update_tag()


def _final_placements(plan, placements, count):
    """Per pasted frame, where the character will stand once the copied movement is keyed: the rig's world matrix
    and the root's move from move_channels() where they move, else as the solve had them (plan.stood)."""
    stood = plan.stood or [pose_library.placement_parts(plan.rig)] * count
    objects, roots = placements.get("object"), placements.get("root")
    return [(objects[index] if objects else stood[index][0]) @ (roots[index] if roots else stood[index][1])
            for index in range(count)]


def _finish_steps(context, rig, item, plan, records, start, facts, ease, face, move, hair, progress, limbs="FK",
                  feature=FEATURE):
    """After solving (a generator): with IK limbs the contact pass (Q-05: feet and hands placed as IK goals), then
    key the body, the IK limbs and the movement in one pass, then the gaze and the face, then thin the keys (D-5)
    and bake hair, cloth and chest again. Fills `facts`."""
    scene = context.scene
    fps = scene.render.fps / scene.render.fps_base
    positions = store.resample(len(item["frames"]), item.get("fps", fps), fps)
    end = start + len(positions) - 1
    weights = None
    if ease > 0:
        weights = np.array([store.blend_weight(index, len(positions), ease) for index in range(len(positions))])
    channels, placements = {}, {}
    if move and item.get("move"):
        facts["moved"], channels = move_channels(context, rig, item["move"], positions, start, placements,
                                                 plan.height if plan is not None else None)
    if records is not None:
        facts["controls"] = list(plan.names)
    contacts = None
    if records is not None and limbs == "IK" and getattr(plan, "contacts", None):
        stood = [world @ root for world, root in plan.stood]
        final = _final_placements(plan, placements, len(positions))
        contacts = yield from pose_library.contact_steps(context, rig, plan, plan.contacts, item, positions, stood,
                                                          final, item.get("contacts"), progress)
        facts["ik"] = [limb.kind + limb.side for limb in contacts.limbs]
        facts["ik_error_mm"] = round(contacts.worst * 1000.0, 2)
        facts["ik_misses"] = {key: (round(miss * 1000.0, 1), frame) for key, (miss, frame) in contacts.misses.items()}
        facts["contacts"] = "source" if item.get("contacts") else "detected"
        for name, rows in contacts.body_values.items():   # controls solved again after the IK controls
            for index, value in enumerate(rows):
                records[index][name] = value
    ik_paths = []
    skip_fk = set()
    if contacts is not None:
        ik_paths = pose_library.contact_paths(rig, contacts)
        switches = [pose_library._switch_path(rig.pose.bones[limb.switch]) for limb in contacts.limbs]
        clear_own(rig, switches, (start - 1, end + 1), feature)   # the FK hold of the solve goes; the IK hold below
        if not ease:   # limbs are held in IK for the whole copy: skip dead FK limb channels (faster keying & thinning)
            skip_fk = {base + "_fk" + limb.side for limb in contacts.limbs for base in pose_library._LIMBS[limb.kind]}
    clear_own(rig, list(plan.paths(skip=skip_fk) if records is not None else ())
              + [path for path, _index in channels] + ik_paths, (start, end), feature)
    with keyops.Writer(rig, feature) as keys:   # body, IK limbs and movement: one ledger pass, one write per curve
        if records is not None:
            pose_library.queue_motion(keys, plan, records, skip=skip_fk)
        if contacts is not None:
            pose_library.queue_contacts(keys, rig, contacts, start, weights)
            pose_library.queue_ik_switches(keys, plan, contacts.limbs)
        for (path, index), (values, group) in channels.items():
            _queue_span(keys, path, index, values, start, group)
    facts["frames"] = len(positions)
    yield _step(progress, "keying")
    if face and item.get("gaze"):
        facts["eyes"] = apply_gaze(context, rig, item["gaze"], positions, start, weights)
    if face and item.get("face"):
        facts["face"], facts["unmatched"] = apply_face(context, rig, _without_look(item["face"], facts["eyes"]),
                                                       positions, start, weights, feature)
    if not keyops.keeps_every_frame(scene):   # D-5: only the keys the motion needs (Q-06), before hair is baked on it
        yield from _thin_steps(rig, start, end, progress, feature)
    if hair:
        yield _step(progress, "hair & cloth")
        facts["hair"], facts["problem"] = yield from remake_secondary_steps(context, rig, item.get("secondary") or {},
                                                                            start, end)
    scene.frame_set(start)


def _rollback(context, held, name):
    """Put the rig back after Esc or an error (inside the except block), or when Copy Motion gives up its one pass;
    says in Activity what could not be put back."""
    for problem in held.rollback():
        activity.log(context, "WARNING", "%s could not put back %s: %s" % (name, problem.what, problem.error),
                     problem.details)


def apply_steps(context, rig, item, start, part="WHOLE", ease=0, body=True, face=True, move=True, hair=True,
                progress=None, plan=None, name="Copy Motion", limbs="FK", feature=FEATURE, ik_limbs=("leg", "arm")):
    """A generator that puts a motion item on the rig from frame `start` (one solved frame per yield), and returns
    facts for the report. `plan`: pose_library.plan_motion() made beforehand (it raises
    library_store.LibraryError when the item holds nothing for this character's body); made here when None.
    `limbs`: "IK" (Q-05: planted feet and hands on the body kept, arms and legs end in IK) or "FK" (bone angles
    only). The keys are thinned unless the scene keeps every frame (D-5). `feature`: the keyops owner of every key
    written (FEATURE; the VMD import passes its own, motion_import.FEATURE, so its Clear leaves copies alone).
    `ik_limbs`: with limbs "IK", which limb kinds end in IK ("leg", "arm"); the VMD import keeps MMD's arms in FK.

    From the first write on, the rig is held by a character.Transaction: stopped (Esc) or failed, every key,
    property and pose it changed is put back. Its face sliders are made first when it has none (a set-up step
    that stays)."""
    scene = context.scene
    fps = scene.render.fps / scene.render.fps_base
    facts = _facts(rig, start, start + len(store.resample(len(item["frames"]), item.get("fps", fps), fps)) - 1)
    facts["motion_source"] = item.get("source") == "MOTION_SOURCE"
    facts["face_requested"] = bool(face)
    if body and plan is None:
        plan = pose_library.plan_motion(context, rig, item, start, part, ease)
    if face and (item.get("face") or {}).get("values") and not face_sliders.is_set_up(rig):
        face_sliders.set_up(scene, rig)
    held = character.Transaction(context, [rig], name).begin()
    try:
        records = None
        if body:
            plan.height = pose_library.travel_height(rig, item, limbs)
            plan.contacts = pose_library.contact_plan(rig, plan.names, ik_limbs) if limbs == "IK" else None
            with stepped(scene, [rig]):
                _prepare_body(scene, rig, plan, part, feature)
                records = yield from pose_library.solve_steps(context, plan, item, progress,
                                                              reads=plan.contacts.reads if plan.contacts else ())
        yield from _finish_steps(context, rig, item, plan if body else None, records, start, facts, ease, face, move,
                                 hair and (body or move), progress, limbs, feature)
    except BaseException:   # Esc (GeneratorExit at a yield) or an error: put the rig back as it was
        _rollback(context, held, name)
        raise
    held.close()
    return facts


def apply(context, rig, item, start, part="WHOLE", ease=0, body=True, face=True, move=True, hair=True, limbs="FK"):
    """apply_steps() run to the end right here (inside a running job: as part of it). Returns facts for the report.
    Raises library_store.LibraryError when the item holds nothing for this character's body."""
    return jobs.run_sync(apply_steps(context, rig, item, start, part, ease, body, face, move, hair, limbs=limbs))


def report_lines(facts, source_name, target_name):
    """[(level, text)] for Activity: what was copied, then what did not come across."""
    parts = []
    body_only = (
        bool(facts.get("motion_source"))
        and bool(facts["controls"])
        and not facts["face"]
        and not facts.get("eyes")
        and not facts["unmatched"]
    )
    if facts["controls"]:
        parts.append("body only" if body_only else "body")
    if facts["face"]:
        parts.append(activity.count_text(facts["face"], "face slider"))
    if facts.get("eyes"):
        parts.append("eyes")
    if facts["moved"]:
        parts.append("movement")
    parts += facts["hair"]
    span = "%d-%d" % (facts["start"], facts["end"])
    lines = [("INFO", "%s copied onto %s, frames %s: %s" % (source_name, target_name, span,
                                                             ", ".join(parts) or "nothing to copy"))]
    if body_only and facts.get("face_requested"):
        lines.append(("INFO", "%s has no animated face shape keys or face rig: copied body only" % source_name))
    unmatched = facts["unmatched"]
    if unmatched:
        names = ", ".join(unmatched[:4]) + (" ..." if len(unmatched) > 4 else "")
        lines.append(("WARNING", "%s of %s's face has no match on %s: %s" % (
            activity.count_text(len(unmatched), "shape key"), source_name, target_name, names)))
    if facts["problem"]:
        lines.append(("WARNING", "Hair & cloth could not be baked again (%s): press Make Spring in Hair & cloth"
                      % facts["problem"]))
    if facts["dance"] and facts["controls"]:
        lines.append(("INFO", "%s has a Dance layer: it plays on top of the copied motion (Clear it in Motion if "
                      "not wanted)" % target_name))
    return lines


# ---------------------------------------------------------------- Blender glue
def display_name(rig):
    """A character's name as the character picker shows it (U-04: character.display_name)."""
    return character.display_name(rig)


def _is_source(scene, obj):
    return (pm.is_character(obj) or character.is_motion_source(obj)) and obj != pm.current_rig(bpy.context)


def _others(scene):
    view_layer = bpy.context.view_layer if bpy.context.scene == scene else None
    target = pm.scene_rig(scene, view_layer)
    sources = list(pm.find_characters(scene)) + character.all_motion_sources(scene)
    return [rig for rig in sources if rig != target]


def _source_in(scene, others):
    chosen = scene.ky_copy_source
    return chosen if chosen in others else (others[0] if others else None)


def source_of(context):
    """The character to copy from: the one chosen in From, else the first other character."""
    others = _others(context.scene)
    return _source_in(context.scene, others)


# From: a dropdown of the other characters that always names the one used (the stored pick is ky_copy_source;
# an index-based enum alone would point at another character when characters are added or removed).
_from_items = []


def _from_choices(scene, _context):
    others = _others(scene) if scene is not None else []
    names = [display_name(rig) for rig in others]
    items = [(rig.name, names[i] if names.count(names[i]) == 1 else "%s (%s)" % (names[i], rig.name),
              "Copy the motion of %s" % names[i], "ARMATURE_DATA", i) for i, rig in enumerate(others)]
    _from_items[:] = items or [("NONE", "No other character", "Set up a second character first", "BLANK1", 0)]
    return _from_items


def _get_from(scene):
    others = _others(scene)
    source = _source_in(scene, others)
    return others.index(source) if source in others else 0


def _set_from(scene, value):
    others = _others(scene)
    if 0 <= value < len(others):
        scene.ky_copy_source = others[value]


def copy_range(scene):
    return ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range
            else (scene.frame_start, scene.frame_end))


def _finish_lines(context, lines):
    """Activity lines after the first (the job's own SUCCESS line carries that one)."""
    for level, text in lines[1:]:
        activity.log(context, level, text)


def apply_job(context, rig, item, start, *, part="WHOLE", ease=0, body=True, face=True, move=True, hair=True,
              label="Motion", name="Apply Motion", target_name=None, limbs="FK", feature=FEATURE, commit_extra=None,
              ik_limbs=("leg", "arm")):
    """A job that pastes a library motion onto the rig from `start` (pose_library's Apply). Raises
    library_store.LibraryError now when the item holds nothing for this character's body. `label` and
    `target_name` name the two sides in the Activity lines. limbs: "IK" / "FK" (Q-05; the button passes the
    scene's Limbs, IK by default). `feature` and `ik_limbs`: as apply_steps. `commit_extra(ctx,
    facts)`: called when the job has finished, before the Activity lines (the VMD import writes its record there)."""
    plan = pose_library.plan_motion(context, rig, item, start, part, ease) if body else None
    count = len(plan.positions) if plan is not None else 0
    progress = Progress(count + 1 + (1 if hair and (body or move) else 0) + (1 if limbs == "IK" and body else 0))
    steps = apply_steps(context, rig, item, start, part, ease, body, face, move, hair, progress, plan, name, limbs,
                        feature, ik_limbs)
    target = target_name or display_name(rig)

    def commit(ctx, facts):
        if commit_extra is not None:   # the caller's own record of the paste (motion_import: the VMD record)
            commit_extra(ctx, facts)
        _finish_lines(ctx, report_lines(facts, label, target))
        return facts

    return jobs.Job(name, steps, commit=commit, summary=lambda facts: report_lines(facts, label, target)[0][1],
                    total=progress.total, text="starting")


_TIME_WORD = re.compile(r"\bframe\b")   # Blender's driver namespace gives the current frame as `frame`
_TIMED_CONSTRAINTS = frozenset({"FOLLOW_PATH", "CLAMP_TO", "SPLINE_IK", "CAMERA_SOLVER", "OBJECT_SOLVER",
                                 "FOLLOW_TRACK"})


def _changes(curve, first, last):
    """Whether an F-curve can give another value anywhere in [first, last] (every whole and sub-frame there)."""
    if curve.mute:
        return False
    if len(curve.modifiers):
        return True
    points = curve.keyframe_points
    if not len(points):
        return False
    co = np.empty(2 * len(points), dtype=np.float64)
    points.foreach_get("co", co)
    frames, values = co[0::2], co[1::2]
    inside = (frames > first + keyops.FRAME_EPS) & (frames < last - keyops.FRAME_EPS)
    if inside.any():
        return True
    # No key strictly inside: the range lies on one segment (or before the first / after the last key).
    before = np.nonzero(frames <= first + keyops.FRAME_EPS)[0]
    after = np.nonzero(frames >= last - keyops.FRAME_EPS)[0]
    if not len(before):   # before the first key: its value until it, unless the curve extrapolates a slope
        return curve.extrapolation != "CONSTANT"
    low = int(before[np.argmax(frames[before])])
    if not len(after) or int(after[np.argmin(frames[after])]) == low:   # after the last key
        return curve.extrapolation != "CONSTANT"
    if points[low].interpolation == "CONSTANT":
        return False
    high = int(after[np.argmin(frames[after])])
    return values[low] != values[high] or any(abs(curve.evaluate(frame) - values[low]) > 0.0
                                              for frame in range(first, last + 1))


def _holds_still(scene, source, target, first, last):
    """Whether the target's evaluation does not depend on the frame anywhere in [first, last], so a frame can be
    solved during the next frame's evaluation: no curve of its action changes there, no NLA track plays, no driver
    reads the time, no time-based constraint, and nothing it depends on (bake.needs) is animated or the source."""
    animation = target.animation_data
    if animation is not None:
        if animation.use_nla and any(not track.mute and len(track.strips) for track in animation.nla_tracks):
            return False
        for driver in animation.drivers:
            if driver.mute:
                continue
            # A driver's curve modifiers shape its value, not the time; the time comes in through `frame`
            if driver.driver.type == "SCRIPTED" and _TIME_WORD.search(driver.driver.expression):
                return False
            for variable in driver.driver.variables:
                if variable.type == "SINGLE_PROP" and any(t.id_type == "SCENE" for t in variable.targets):
                    return False
        if any(_changes(curve, first, last) for curve in keyops.fcurves(target)):
            return False
    for bone in target.pose.bones:
        if any(c.type in _TIMED_CONSTRAINTS and getattr(c, "enabled", True) for c in bone.constraints):
            return False
    for obj in bake.needs([target], scene):
        if obj is target:
            continue
        if obj is source or (obj.animation_data is not None and (obj.animation_data.action is not None
                                                                 or len(obj.animation_data.drivers)
                                                                 or len(obj.animation_data.nla_tracks))):
            return False
    return True


def _static_fingers_for(source, target, first, last):
    """Finger controls that hold completely still on `source` over [first, last] (no F-curve on any finger, master
    finger or palm bone of `source`, no driver there that can change across frames, and no active hand sliders on
    `source` or `target`). On long clips (>= 500 frames, MOTION-15) these fingers are solved once on `first` and
    held constant across the clip instead of adding 30 goal empties and ~100 finger mechanism bones to every
    frame's evaluation. Rigify's own curl drivers ((1-sy)*pi on MCH-*_drv, reading the unkeyed master's scale)
    stay still and do not count: before 26 Nov 2026 they made every Rigify rig look like moving fingers."""
    if last - first < 500:
        return set()
    active = _active_rig_paths(source)
    if active is None or _hand_paths(source, first, last) or _hand_paths(target, first, last):
        return set()
    moving = {curve.data_path for curve in keyops.fcurves(source)
              if not curve.mute and len(curve.keyframe_points)}
    if source.animation_data is not None:
        moving.update(driver.data_path for driver in source.animation_data.drivers
                      if not driver.mute and not _driver_stays_still(driver, source, active))
    for path in moving:
        m = pose_library._BONE_PATH.match(path)
        if m and _FINGER_ANY.search(pose_library._bone_name(m.group(1))):
            return set()
    src_controls = pose_library.controls(source)
    tgt_controls = pose_library.controls(target)
    fingers = [name for name in src_controls if name in tgt_controls and pose_library._FINGER.match(name)]
    if not fingers or not all(tgt_controls[name].control.bone.use_inherit_rotation for name in fingers):
        return set()
    return set(fingers)


def _copy_one_pass(context, source, target, first, last, options, progress):
    """Copy Motion in one pass over the frames (a generator; returns (item, plan, records) or None when the
    target does not hold still). Frame k is read from the source and the target's frame k-1 is solved in the
    same evaluation, Blender working both rigs out side by side: about the cost of the slower rig instead of the
    sum of both. Exact because the target's evaluation does not depend on the frame (_holds_still, checked after
    its switches and sliders are prepared); its placement is checked on every frame too. The caller holds the
    target (Transaction) and has made its face sliders.
    Since Q-05 the target is solved on a static pose_library.SolveRig (only the bones its controls need; the same
    values, a third of the evaluation), and the FK result of the `reads` bones is kept per frame in plan.seen."""
    scene = context.scene
    static_fingers = _static_fingers_for(source, target, first, last)
    finger_turns0 = {}
    reading = _Capture(context, source, options["face"], options["move"],
                       contacts=(options["limbs"] == "IK"), exclude_controls=static_fingers)
    solver = solve = None
    try:
        with stepped(scene, [source, target], keep=reading.keep, bare=reading.bare):
            scene.frame_set(first)
            if static_fingers:
                _r0, full_turns0, _o0 = pose_library.capture(source)
                finger_turns0 = {name: full_turns0[name] for name in static_fingers if name in full_turns0}
            reading.read(first)
            if finger_turns0:
                reading.frames[0].update(finger_turns0)
            probe = {"rest": reading.rest, "frames": [reading.frames[0]], "root": [reading.offsets[0]],
                     "fps": scene.render.fps / scene.render.fps_base, "body": dict(reading.measures)}
            plan = pose_library.plan_motion(context, target, probe, first, options["part"], 0)
            plan.positions = [float(index) for index in range(last - first + 1)]
            plan.count, plan.end = len(plan.positions), last
            _prepare_body(scene, target, plan, options["part"])
            if not _holds_still(scene, source, target, first, last):
                return None
            if progress is not None:   # one pass: a step per frame, then keying (and hair, and the contacts)
                progress.total = (last - first + 1) + 1 + (1 if options["hair"] else 0) + (
                    1 if options["limbs"] == "IK" else 0)
            plan.height = pose_library.travel_height(target, probe, options["limbs"])
            plan.contacts = pose_library.contact_plan(target, plan.names) if options["limbs"] == "IK" else None
            reads = plan.contacts.reads if plan.contacts else ()
            finger_const = {}
            solve_names = list(plan.names)
            if static_fingers and (set(plan.names) & static_fingers):
                full_desire = pose_library._Desire(target, plan.known, probe, plan.names, height=plan.height)
                with pose_library.SolveRig(context, target, list(plan.names), static=True) as s0:
                    on0 = s0.obj
                    sv0 = pose_library._Solver(scene, on0, plan.names)
                    try:
                        sv0.aim(full_desire(reading.frames[0], reading.offsets[0], pose_library._placement(on0)), 1.0)
                        context.view_layer.update()
                        rec0 = sv0.read()
                        finger_const = {name: rec0[name] for name in plan.names if name in static_fingers}
                    finally:
                        sv0.close()
                solve_names = [name for name in plan.names if name not in finger_const]
            desire = pose_library._Desire(target, plan.known, probe, solve_names, height=plan.height)
            solve = pose_library.SolveRig(context, target, list(solve_names) + list(reads), static=True)
            on = solve.obj
            solver = pose_library._Solver(scene, on, solve_names)
            scene.frame_set(first)
            stood = pose_library._placement(on)
            solver.aim(desire(reading.frames[0], reading.offsets[0], stood), 1.0)
            records, seen = [], []
            yield _step(progress, "reading %s frame %d" % (display_name(source), first))
            for frame in range(first + 1, last + 1):
                scene.frame_set(frame)   # the source on this frame, the target still on the frame before
                if not pose_library._same_matrix(pose_library._placement(on), stood):
                    raise RuntimeError("Copy Motion: %s moved although nothing animates it" % target.name)
                rec = solver.read()
                if finger_const:
                    rec.update(finger_const)
                records.append(rec)
                if reads:
                    seen.append(pose_library.world_matrices(on, reads))
                turns, offset = reading.read(frame)
                if finger_turns0:
                    turns.update(finger_turns0)
                solver.aim(desire(turns, offset, stood), 1.0)
                yield _step(progress, "copying frame %d" % frame)
            context.view_layer.update()   # the last frame's goals
            rec = solver.read()
            if finger_const:
                rec.update(finger_const)
            records.append(rec)
            if reads:
                seen.append(pose_library.world_matrices(on, reads))
            plan.seen = seen
            plan.stood = [pose_library.placement_parts(on)] * len(records)
            yield _step(progress, "copying frame %d" % last)
    finally:
        if solver is not None:
            solver.close()
        if solve is not None:
            solve.close()
        reading.close()
    return reading.item(), plan, records


def _copy_steps(context, source, target, first, last, options, progress):
    body = options["body"]
    scene = context.scene
    if body and not options["flip"]:
        if options["face"] and _face_blocks(scene, source) and not face_sliders.is_set_up(target):
            face_sliders.set_up(scene, target)
        held = character.Transaction(context, [target], "Copy Motion").begin()
        try:
            done = yield from _copy_one_pass(context, source, target, first, last, options, progress)
            if done is not None:
                item, plan, records = done
                facts = _facts(target, first, last)
                facts["passes"] = 1
                facts["motion_source"] = character.is_motion_source(source)
                facts["face_requested"] = bool(options["face"])
                yield from _finish_steps(context, target, item, plan, records, first, facts, 0, options["face"],
                                         options["move"], options["hair"], progress, options["limbs"])
        except BaseException:
            _rollback(context, held, "Copy Motion")
            raise
        if done is not None:
            held.close()
            return facts
        _rollback(context, held, "Copy Motion")   # the target does not hold still: its prepared switches go, and
        # the copy runs in two passes (read the source, then solve the target)
    item = yield from capture_steps(context, source, first, last, face=options["face"], move=options["move"],
                                    progress=progress)
    if options["flip"]:
        item = store.mirror_item(item)
    facts = yield from apply_steps(context, target, item, first, options["part"], 0, body, options["face"],
                                   options["move"], options["hair"], progress, None, "Copy Motion",
                                   options["limbs"])
    facts["passes"] = 2
    return facts


def copy_job(context, source, target, first, last, *, part="WHOLE", flip=False, body=True, face=True, move=True,
             hair=True, limbs="FK"):
    """A job that copies the source's animation over [first, last] onto the target (the Copy Motion button).
    Raises library_store.LibraryError now when the source has nothing for that part of the target's body.
    limbs: "IK" / "FK" (Q-05; the button passes the scene's Limbs, IK by default)."""
    if body:
        known = pose_library.controls(target)
        names = pose_library.controls(source)
        if not any(name in known and pose_library._in_part(known[name], part) for name in names):
            raise store.LibraryError("This item holds nothing for that part of this character")
    count = last - first + 1
    progress = Progress(2 * count + 1 + (1 if hair and (body or move) else 0) + (1 if limbs == "IK" and body else 0))
    options = {"part": part, "flip": flip, "body": body, "face": face, "move": move, "hair": hair,
               "limbs": limbs}
    source_name, target_name = display_name(source), display_name(target)

    def commit(ctx, facts):
        _finish_lines(ctx, report_lines(facts, source_name, target_name))
        return facts

    return jobs.Job("Copy Motion", _copy_steps(context, source, target, first, last, options, progress),
                    commit=commit, summary=lambda facts: report_lines(facts, source_name, target_name)[0][1],
                    total=progress.total, text="starting")


class KYOUSHVI_OT_CopyMotion(Operator):
    bl_idname = "kyoushvi.copy_motion"
    bl_label = "Copy Motion"
    bl_description = ("Copy the animation of the character in From onto this character, every frame of the "
                      "scene's frame range: the body (works between games and body sizes), the face and mouth "
                      "(matched by meaning between games), the whole character's movement, and hair, cloth and "
                      "chest baked again, as chosen above. What this character did in those frames is replaced. "
                      "Part and Flip apply too. Runs a frame at a time with progress below; Esc stops it and "
                      "changes nothing")
    bl_options = {"REGISTER"}   # the job pushes its own undo step when it is done (jobs.py)

    @classmethod
    def poll(cls, context):
        # Not character.poll_rig: copying works in any mode and while Pose Mode is on the source (it was so before).
        if character.current(context) is None:
            cls.poll_message_set(character.why_none(context) or "Set up a character first (Character tab)")
            return False
        if source_of(context) is None:
            cls.poll_message_set("Set up a second character to copy its motion from")
            return False
        if jobs.would_refuse():
            cls.poll_message_set(jobs.busy_text())
            return False
        return True

    def invoke(self, context, _event):
        return self._start(context, None)

    def execute(self, context):
        return self._start(context, False)

    def _start(self, context, modal):
        scene = context.scene
        target, source = character.current(context), source_of(context)
        first, last = copy_range(scene)
        if last < first:
            self.report({"WARNING"}, "The frame range is empty")
            return {"CANCELLED"}
        if not (scene.ky_copy_body or scene.ky_copy_face or scene.ky_copy_move):
            self.report({"WARNING"}, "Turn on Body, Face or Move first")
            return {"CANCELLED"}
        try:
            job = copy_job(bpy.context, source, target, first, last, part=scene.ky_library_part,
                           flip=scene.ky_library_flip, body=scene.ky_copy_body, face=scene.ky_copy_face,
                           move=scene.ky_copy_move, hair=scene.ky_copy_hair, limbs=scene.ky_copy_limbs)
            return jobs.start(context, job, operator=self, modal=modal)
        except store.LibraryError as error:
            self.report({"ERROR"}, "%s: %s" % (source.name, error))
            return {"CANCELLED"}


def draw_includes(layout, context):
    """Body / Face / Move / Hair toggles (they apply to library motions and to Copy Motion). The Limbs choice is
    drawn by draw_limbs only where it is used (a library motion, Copy Motion): a library Pose leaves the limbs in FK
    whatever it says."""
    scene = context.scene
    row = layout.row(align=True)
    row.prop(scene, "ky_copy_body", toggle=True, icon="ARMATURE_DATA")
    row.prop(scene, "ky_copy_face", toggle=True, icon="SHAPEKEY_DATA")
    row.prop(scene, "ky_copy_move", toggle=True, icon="ORIENTATION_GLOBAL")
    row.prop(scene, "ky_copy_hair", toggle=True, icon="MOD_CLOTH")


def draw_limbs(layout, context):
    """The Limbs IK/FK choice of a copied or pasted motion (Copy Motion, Apply of a library motion)."""
    layout.prop(context.scene, "ky_copy_limbs", text="")


_DRAW_CACHE_MAX = 64
_WRAP_CACHE_MAX = 64
_draw_cache = {}
_wrap_cache = {}
_draw_epoch = 0
_draw_cache_enabled = True
_draw_stats = {"hits": 0, "misses": 0}
_last_draw_obj_count = -1
_DRAW_HARD_HANDLERS = ("load_pre", "load_post", "undo_pre", "undo_post", "redo_pre", "redo_post")


def invalidate_draw_cache(*_args):
    """Forget cached Copy Motion draw queries and wrapped labels (X-03)."""
    global _draw_epoch
    _draw_epoch += 1
    _draw_cache.clear()
    _wrap_cache.clear()


@persistent
def _on_draw_invalidate(*_args):
    global _last_draw_obj_count
    _last_draw_obj_count = -1
    invalidate_draw_cache()


@persistent
def _on_draw_depsgraph(_scene, depsgraph=None):
    """Invalidate on structural/geometry updates; keep draw memo warm on transform-only posing/scrubbing."""
    global _last_draw_obj_count
    obj_count = len(bpy.data.objects)
    if obj_count != _last_draw_obj_count or depsgraph is None:
        _last_draw_obj_count = obj_count
        invalidate_draw_cache()
        return
    updates = depsgraph.updates
    if not updates:
        return
    for update in updates:
        if update.is_updated_geometry or not isinstance(update.id, bpy.types.Object) or not update.is_updated_transform:
            invalidate_draw_cache()
            return


def set_draw_cache(enabled):
    """Turn the Copy Motion draw cache on or off (for tests)."""
    global _draw_cache_enabled
    _draw_cache_enabled = bool(enabled)
    invalidate_draw_cache()


def draw_cache_stats():
    """{"hits", "misses"} since the last reset_draw_cache_stats()."""
    return dict(_draw_stats)


def reset_draw_cache_stats():
    _draw_stats.update(hits=0, misses=0)


def _rig_signature(rig):
    """X-03 core rig key: (rig pointer, ky_made, action pointer, F-curve count)."""
    if rig is None:
        return (0, "", 0, 0)
    anim = rig.animation_data
    action = anim.action if anim is not None else None
    bag = keyops.channelbag(rig)
    return (
        rig.as_pointer(),
        str(rig.get(results.RECORD, "")),
        action.as_pointer() if action is not None else 0,
        len(bag.fcurves) if bag is not None else 0,
    )


def _draw_wrapped(layout, context, icon, text):
    """Memoized wrapped text for Copy Motion's draw path (matches activity.draw_wrapped)."""
    if not _draw_cache_enabled:
        return activity.draw_wrapped(layout, context, icon, text)
    region = getattr(context, "region", None)
    width = region.width if region is not None else 0
    scale = round(float(activity.ui_scale(context)), 4)
    key = (text, width, scale, activity.MAX_LINES)
    lines = _wrap_cache.get(key)
    if lines is None:
        lines = activity.wrap(text, context, activity.MAX_LINES)
        if len(_wrap_cache) >= _WRAP_CACHE_MAX:
            _wrap_cache.clear()
        _wrap_cache[key] = lines
    column = layout.column(align=True)
    column.alert = False
    follow = "BLANK1" if icon != "NONE" else "NONE"
    for number, line in enumerate(lines):
        column.label(text=line, icon=icon if number == 0 else follow)
    return column


class KYOUSHVI_OT_UseAsMotionSource(Operator):
    bl_idname = "kyoushvi.use_as_motion_source"
    bl_label = "Use as Motion Source"
    bl_description = (
        "Mark this Rigify rig as a motion source so Copy Motion and Save Motion can read its animation, "
        "without setting it up as an Animate character. Does not change the rig's bones or materials; "
        "can be undone or removed anytime"
    )
    bl_options = {"REGISTER", "UNDO"}
    rig_name: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        if character.candidate_motion_source(context) is None:
            cls.poll_message_set("No non-Animate Rigify rig found in this scene")
            return False
        return True

    def execute(self, context):
        scene = context.scene
        rig = scene.objects.get(self.rig_name) if self.rig_name else character.candidate_motion_source(context)
        if rig is None or not character.can_be_motion_source(rig):
            self.report({"WARNING"}, "No Rigify rig that can be used as a motion source was found")
            return {"CANCELLED"}
        character.mark_motion_source(rig, True)
        if character.current(context) is not None:
            scene.ky_copy_source = rig
        invalidate_draw_cache()
        pose_library.invalidate_draw_cache()
        self.report({"INFO"}, "%s is now a Motion Source (for Copy Motion and Save Motion only)" % display_name(rig))
        return {"FINISHED"}


class KYOUSHVI_OT_ClearMotionSource(Operator):
    bl_idname = "kyoushvi.clear_motion_source"
    bl_label = "Stop Using as Motion Source"
    bl_description = (
        "Remove the Motion Source mark from this rig so Copy Motion and Save Motion stop listing it. "
        "Does not delete the rig or its animation"
    )
    bl_options = {"REGISTER", "UNDO"}
    rig_name: StringProperty(default="", options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        if not character.all_motion_sources(context.scene):
            cls.poll_message_set("No rig is marked as a motion source")
            return False
        return True

    def execute(self, context):
        scene = context.scene
        rig = scene.objects.get(self.rig_name) if self.rig_name else None
        if rig is None or not character.is_motion_source(rig):
            chosen = scene.ky_copy_source
            if character.is_motion_source(chosen):
                rig = chosen
            else:
                rig = character.current_motion_source(context)
        if rig is None:
            sources = character.all_motion_sources(scene)
            rig = sources[0] if sources else None
        if rig is None or not character.is_motion_source(rig):
            self.report({"WARNING"}, "No marked motion source found")
            return {"CANCELLED"}
        label = display_name(rig)
        character.mark_motion_source(rig, False)
        if scene.ky_copy_source == rig:
            scene.ky_copy_source = None
        invalidate_draw_cache()
        pose_library.invalidate_draw_cache()
        self.report({"INFO"}, "%s is no longer a Motion Source" % label)
        return {"FINISHED"}


def draw_motion_source_card(layout, context):
    """Card for scenes with no Animate character (W-07): mark an external Rigify rig and save its motion/pose.
    Draws nothing when an Animate character is active or when no Rigify rig is in the scene."""
    if pm.current_rig(context) is not None:
        return
    marked = character.current_motion_source(context)
    candidate = character.candidate_motion_source(context)
    if marked is None and candidate is None:
        return
    scene = context.scene
    box = layout.box()
    if marked is None:
        _draw_wrapped(box, context, "ARMATURE_DATA",
                      "Rigify rig found: %s (not set up by Animate)" % display_name(candidate))
        op = box.operator(KYOUSHVI_OT_UseAsMotionSource.bl_idname, icon="ACTION")
        op.rig_name = candidate.name
        return
    head = box.row(align=True)
    head.label(text="Motion Source", icon="ARMATURE_DATA")
    clear = head.operator(KYOUSHVI_OT_ClearMotionSource.bl_idname, text="", icon="X")
    clear.rig_name = marked.name
    _draw_wrapped(box, context, "BLANK1", display_name(marked))
    scol = box.column(align=True)
    scol.prop(scene, "ky_library_name")
    scol.prop(scene, "ky_library_category")
    srow = box.row(align=True)
    srow.operator(pose_library.KYOUSHVI_OT_SavePose.bl_idname, icon="OUTLINER_OB_ARMATURE")
    srow.operator(pose_library.KYOUSHVI_OT_SaveMotion.bl_idname, icon="ACTION")
    srow.operator(pose_library.KYOUSHVI_OT_OpenLibraryFolder.bl_idname, text="", icon="FILE_FOLDER")
    first, last = copy_range(scene)
    _draw_wrapped(box, context, "BLANK1", "Frames %d-%d (Save Motion reads this rig)" % (first, last))
    if candidate is not None:
        op = box.operator(KYOUSHVI_OT_UseAsMotionSource.bl_idname, icon="ARMATURE_DATA")
        op.rig_name = candidate.name


def draw_copy(layout, context):
    """The Copy Motion box of Poses & library."""
    scene = context.scene
    target = pm.current_rig(context)
    if _draw_cache_enabled:
        chosen = scene.ky_copy_source
        chosen_key = (chosen.as_pointer(), display_name(chosen)) if chosen is not None else (0, "")
        target_name = display_name(target) if target is not None else ""
        span = copy_range(scene)
        view_layer = getattr(context, "view_layer", None)
        active = view_layer.objects.active if view_layer is not None else None
        key = (
            _draw_epoch,
            character.motion_source_epoch(),
            scene.as_pointer(),
            len(scene.objects),
            _rig_signature(target),
            target_name,
            chosen_key,
            active.as_pointer() if active is not None else 0,
            span,
        )
        cached = _draw_cache.get(key)
        if cached is not None:
            _draw_stats["hits"] += 1
            has_others, summary, external_name, candidate_pair = cached
        else:
            _draw_stats["misses"] += 1
            sources = list(pm.find_characters(scene)) + character.all_motion_sources(scene)
            others = [rig for rig in sources if rig != target]
            has_others = bool(others)
            external_name = ""
            if has_others:
                source = _source_in(scene, others)
                summary = "%s onto %s, frames %d-%d" % (
                    display_name(source) if source else "-", target_name or "-", span[0], span[1])
                if character.is_motion_source(source):
                    external_name = source.name
            else:
                summary = ""
            candidate = character.candidate_motion_source(context)
            candidate_pair = (candidate.name, display_name(candidate)) if candidate is not None else None
            if len(_draw_cache) >= _DRAW_CACHE_MAX:
                _draw_cache.clear()
            _draw_cache[key] = (has_others, summary, external_name, candidate_pair)
    else:
        sources = list(pm.find_characters(scene)) + character.all_motion_sources(scene)
        others = [rig for rig in sources if rig != target]
        has_others = bool(others)
        external_name = ""
        if has_others:
            source = _source_in(scene, others)
            first, last = copy_range(scene)
            summary = "%s onto %s, frames %d-%d" % (
                display_name(source) if source else "-", display_name(target) if target else "-", first, last)
            if character.is_motion_source(source):
                external_name = source.name
        else:
            summary = ""
        candidate = character.candidate_motion_source(context)
        candidate_pair = (candidate.name, display_name(candidate)) if candidate is not None else None
    box = layout.box()
    _draw_wrapped(box, context, "DUPLICATE", "Copy motion from another character in this scene")
    if not has_others:
        _draw_wrapped(box, context, "INFO", "Set up a second character to copy its motion here")
        if candidate_pair is not None:
            _draw_wrapped(box, context, "ARMATURE_DATA", "Rigify rig found: %s" % candidate_pair[1])
            op = box.operator(KYOUSHVI_OT_UseAsMotionSource.bl_idname, icon="ARMATURE_DATA")
            op.rig_name = candidate_pair[0]
        return
    row = box.row(align=True)
    row.prop(scene, "ky_copy_from", text="From")
    if external_name:
        clear = row.operator(KYOUSHVI_OT_ClearMotionSource.bl_idname, text="", icon="X")
        clear.rig_name = external_name
    draw_limbs(box, context)
    box.operator(KYOUSHVI_OT_CopyMotion.bl_idname, icon="DUPLICATE")
    _draw_wrapped(box, context, "BLANK1", summary)
    if candidate_pair is not None:
        _draw_wrapped(box, context, "ARMATURE_DATA", "Rigify rig: %s" % candidate_pair[1])
        op = box.operator(KYOUSHVI_OT_UseAsMotionSource.bl_idname, icon="ARMATURE_DATA")
        op.rig_name = candidate_pair[0]


_CLASSES = (KYOUSHVI_OT_CopyMotion, KYOUSHVI_OT_UseAsMotionSource, KYOUSHVI_OT_ClearMotionSource)
_SCENE_PROPERTIES = {
    "ky_copy_source": PointerProperty(
        type=bpy.types.Object, name="From", poll=_is_source,
        description="The character whose animation Copy Motion copies onto this one"),
    "ky_copy_from": EnumProperty(
        name="From", items=_from_choices, get=_get_from, set=_set_from, options=set(),
        description="The character whose animation Copy Motion copies onto this one"),
    "ky_copy_body": BoolProperty(
        name="Body", default=True,
        description="Copy the body's motion (bones; Part chooses which). Limbs chooses whether arms and legs end "
                    "up in IK or FK"),
    "ky_copy_face": BoolProperty(
        name="Face", default=True,
        description="Copy the face and mouth (shape keys: lipsync, expressions, blinks), matched by meaning "
                    "between games. Keys with no match are named in Activity"),
    "ky_copy_move": BoolProperty(
        name="Move", default=True,
        description="Copy how the whole character moves: jumps or travel keyed on the rig in Object Mode, and the "
                    "root bone. Scaled to this character's height"),
    "ky_copy_hair": BoolProperty(
        name="Hair", default=True,
        description="Bake hair, cloth and chest bounce again for the new motion (the ones the other character had "
                    "and the ones this one already had)"),
    "ky_copy_limbs": EnumProperty(
        name="Limbs", items=LIMB_ITEMS, default="IK",
        description="How arms and legs of a copied or pasted motion are keyed: IK keeps planted feet and hands "
                    "on the body in place on any body size; FK copies the bone angles only"),
}


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name in _DRAW_HARD_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_draw_invalidate not in handlers:
            handlers.append(_on_draw_invalidate)
    if _on_draw_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_draw_depsgraph)
    invalidate_draw_cache()


def unregister():
    if _on_draw_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_draw_depsgraph)
    for name in _DRAW_HARD_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_draw_invalidate in handlers:
            handlers.remove(_on_draw_invalidate)
    invalidate_draw_cache()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
