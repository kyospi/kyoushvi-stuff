# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Scene-invariants harness: every Make/Update/Clear must leave alone what it does not own (ROADMAP-10 P0-09).

Spec: docs/kyoushvi/specs/P0-09.md. Findings: RELIABILITY-14, MOTION-13 (AUDIT-10.json). Needs Blender (bpy).

The scene (built once, then saved per fps): a Rigify rig generated from the human metarig ("Hero", the same
builder as f2_10) with a hair chain and a skirt chain in the Hair and Clothes bone collections, a face mesh with
vowel, blink, brow and smile shape keys, a body mesh, face and hand sliders made by the add-on, and a second
character ("Twin", a duplicate). Seeded like a user's file: keys on every control (before, inside and after the
scene's frames), on every kyf_ and kyh_ slider and on a custom property of the rig object; one control (chest) is
switched to Euler; the Shot background is Alpha; 6 seconds at 24, 30 or 60 fps.

For each feature the harness opens that file, takes a snapshot, presses Make, changes a setting and presses Make
again (Update), then Clear, and compares snapshots domain by domain:
    slider keys, other controls' keys, keys outside its frames, rotation modes, rig settings, face meshes,
    other character, scene settings
What a feature may change is its Policy (the channels it owns, inside the frames it reports). After Clear,
everything must be exactly as before Make. Variants repeat Clear after a save and reload, or after the add-on was
disabled and enabled again. Expected failures are listed in expected_red.json with their finding id.

Public API (used by tests/kyoushvi/p0_invariants_blender.py and p0_journey_blender.py):
    build_characters(work) -> Path of characters.blend; base_file(work, fps, seeded=True) -> Path
    open_file(path) -> Ctx (.scene, .hero, .twin, .roles, .fps, .notes); press(idname, **props) -> (ok, text)
    snapshot(ctx) -> Snapshot; compare(ctx, before, after, policy=None) -> ({domain: [changes]}, [owned Channel])
    Policy(...), FEATURES {name: Feature}; run_feature(gate, feature, fps, path, variant="plain"|"reload"|"re-enable")
    self_check, lipsync_two, magic_backup_gone, second_setup: scenarios (gate, fps, path, ...)
    measure_walk / measure_idle / measure_spring_step / measure_spring_jitter / measure_lipsync(ctx, ...) -> {numbers}
    beat_song(path, bpm, seconds), write_wav(path, samples): synthetic audio
"""
import hashlib
import json
import math
import random
import struct
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import addon_utils
import bpy

from . import metrics

ADDON = "setup_wizard"
HERO, TWIN = "Hero", "Twin"
SECONDS = 6.0                                   # scene length
SEED_TIMES = (-0.4, 0.5, 2.0, 3.5, 5.2, 7.0)   # seconds: one key before the scene, four inside, one after
MOUTH_KEYS = ("A", "I", "U", "E", "O", "Mouth_Smile")
FACE_KEYS = MOUTH_KEYS + ("Blink", "Brow_Up")
EULER_CONTROL = "chest"
INTERNAL = ("ORG-", "DEF-", "MCH-", "VIS_")
FINGER_NAMES = ("f_index", "f_middle", "f_ring", "f_pinky", "thumb", "palm")
FACE_NAMES = ("eye", "master_eye", "jaw", "teeth", "tongue", "lip", "brow", "lid", "nose", "cheek", "chin", "ear",
              "forehead", "temple", "mouth")
TRANSFORMS = (".location", ".rotation_quaternion", ".rotation_euler", ".rotation_axis_angle", ".scale")
DOMAINS = ("slider keys", "other controls' keys", "keys outside its frames", "rotation modes", "rig settings",
           "face meshes", "other character", "scene settings")
ROUND_TRIP = ("slider keys", "control keys", "rotation modes", "rig settings", "face meshes", "other character",
              "scene settings")


def _r(value, digits=5):
    return round(float(value), digits) + 0.0     # + 0.0 turns -0.0 into 0.0


def _plain(value):
    """A hashable, comparable form of a property value."""
    if isinstance(value, float):
        return _r(value)
    if isinstance(value, (int, str, bool)) or value is None:
        return value
    if hasattr(value, "to_dict"):
        return json.dumps(value.to_dict(), sort_keys=True, default=str)
    if hasattr(value, "to_list"):
        return tuple(_plain(v) for v in value.to_list())
    if hasattr(value, "__len__") and not isinstance(value, (bytes, bytearray)):
        try:
            return tuple(_plain(v) for v in value)
        except TypeError:
            return repr(value)
    if hasattr(value, "name"):
        return "ID:" + value.name
    return repr(value)


def bookkeeping(name):
    """Custom properties Animate keeps for itself (records, tags, ledger): not user data."""
    return name.startswith(("ky_", "_ky", "kyoushvi", "_RNA_UI", "cycles"))


# ---------------------------------------------------------------- building the scene
def enable_addon():
    def reraise(error):
        raise error
    addon_utils.enable(ADDON, default_set=True, handle_error=reraise)


def _wipe():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in (bpy.data.actions, bpy.data.armatures, bpy.data.meshes):
        for block in list(collection):
            collection.remove(block)


def _mesh(name, vertices, faces, rig, group):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = rig
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    obj.vertex_groups.new(name=group).add(list(range(len(vertices))), 1.0, "REPLACE")
    return obj


def _body(rig):
    """A tall box from the feet to the top of the head, skinned to the chest: Shot Ready frames it."""
    head_top = rig.data.bones["head"].tail_local.z + 0.05
    xs, ys = (-0.25, 0.25), (-0.15, 0.15)
    vertices = [(x, y, z) for z in (0.0, head_top) for y in ys for x in xs]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return _mesh(rig.name + "Body", vertices, faces, rig, "DEF-spine.003")


def _face(rig):
    """A small face in front of the head with the shape keys the face sliders and lipsync look for."""
    z = rig.data.bones["head"].head_local.z + 0.08
    vertices = [(-0.03, -0.09, z), (0.03, -0.09, z), (0.0, -0.09, z - 0.03), (0.0, -0.09, z + 0.03)]
    face = _mesh(rig.name + "Face", vertices, [(0, 2, 1), (0, 1, 3)], rig, "DEF-spine.006")
    face.shape_key_add(name="Basis")
    for number, name in enumerate(FACE_KEYS):
        block = face.shape_key_add(name=name, from_mix=False)
        block.data[2 if name in MOUTH_KEYS else 3].co.z -= 0.004 * (number + 1)
        block.value = 0.0          # Blender 5.2 gives a new shape key from Python 1.0 (CLAUDE.md, R5)
    return face


def _chain(rig, prefix, parent, start, step, count, collection):
    edit = rig.data.edit_bones
    previous = edit[parent]
    names = []
    for index in range(count):
        bone = edit.new("%s.%03d" % (prefix, index + 1))
        bone.head = start if index == 0 else previous.tail
        bone.tail = tuple(a + b for a, b in zip(bone.head, step))
        bone.parent = previous
        bone.use_connect = index > 0
        previous = bone
        names.append(bone.name)
    return names, collection


def build_characters(work):
    """Generate the two characters once and save them: <work>/characters.blend. Returns the path."""
    work = Path(work)
    path = work / "characters.blend"
    enable_addon()
    addon_utils.enable("rigify", default_set=True)
    _wipe()
    scene = bpy.context.scene
    bpy.ops.object.armature_human_metarig_add()
    metarig = bpy.context.active_object
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.pose.rigify_generate()
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not metarig)
    meta_data = metarig.data
    bpy.data.objects.remove(metarig, do_unlink=True)
    bpy.data.armatures.remove(meta_data)
    rig.name = rig.data.name = HERO
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = HERO
    for obj in scene.objects:
        obj.select_set(False)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    head = rig.data.edit_bones["DEF-spine.006"]
    hair = _chain(rig, "hair", "DEF-spine.006", (0.0, 0.08, head.tail.z - 0.02), (0.0, 0.02, -0.08), 4, "Hair")
    hips = rig.data.edit_bones["DEF-spine"]
    skirt = _chain(rig, "skirt", "DEF-spine", (0.1, -0.08, hips.head.z), (0.01, -0.01, -0.12), 3, "Clothes")
    bpy.ops.object.mode_set(mode="OBJECT")
    for names, collection_name in (hair, skirt):
        collection = rig.data.collections.new(collection_name)
        for name in names:
            collection.assign(rig.data.bones[name])
    _body(rig)
    _face(rig)
    bpy.context.view_layer.update()

    from setup_wizard.kyoushvi import face_sliders, hand_sliders
    face_sliders.set_up(scene, rig)
    hand_sliders.set_up(rig)

    # the second character: a duplicate (drivers, modifiers and parents follow the copies)
    for obj in scene.objects:
        obj.select_set(obj is rig or obj.parent is rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.duplicate()
    twin = bpy.context.view_layer.objects.active
    for obj in list(scene.objects):
        if obj.parent is twin:
            obj.name = obj.name.replace(HERO, TWIN).split(".")[0]
            obj.data.name = obj.name
    twin.name = twin.data.name = TWIN
    twin["gacha_character"] = TWIN
    twin.location.x = 1.5
    for obj in scene.objects:
        obj.select_set(False)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


def controls(rig):
    """Pose bones a user animates: everything but Rigify's ORG/DEF/MCH/VIS bones."""
    return [bone for bone in rig.pose.bones if not bone.name.startswith(INTERNAL)]


def roles(rig):
    """{bone name: BODY, FINGER, FACE, HAIR, CLOTHES, CHEST or INTERNAL}: what a bone is for, from the rig itself."""
    out = {}
    for bone in rig.pose.bones:
        name = bone.name
        collections = {c.name for c in bone.bone.collections}
        ancestors = set()
        parent = bone.parent
        while parent is not None:
            ancestors.add(parent.name)
            parent = parent.parent
        if "Hair" in collections:
            out[name] = "HAIR"
        elif "Clothes" in collections:
            out[name] = "CLOTHES"
        elif name.startswith(INTERNAL):
            out[name] = "INTERNAL"
        elif name.startswith("breast."):
            out[name] = "CHEST"
        elif name.startswith(FINGER_NAMES):
            out[name] = "FINGER"
        elif "ORG-face" in ancestors or name.startswith(FACE_NAMES):
            out[name] = "FACE"
        else:
            out[name] = "BODY"
    return out


def _sliders(rig):
    """[(pose bone or rig, property name)] of every kyf_/kyh_ slider."""
    found = []
    for owner in [rig] + list(rig.pose.bones):
        for name in owner.keys():
            if name.startswith(("kyf_", "kyh_")):
                found.append((owner, name))
    return found


def _seed_rig(rig, fps, chance):
    from setup_wizard.kyoushvi import keyops
    frames = [1 + round(t * fps) for t in SEED_TIMES]
    rig.pose.bones[EULER_CONTROL].rotation_mode = "XYZ"
    for bone in controls(rig):
        base = bone.path_from_id()
        group = bone.name
        for index in range(3):
            values = [chance.uniform(-0.02, 0.02) for _ in frames]
            keyops.write(rig, None, base + ".location", index, frames, values, group=group)
        if bone.rotation_mode == "QUATERNION":
            rows = []
            for _ in frames:
                axis = [chance.uniform(-1, 1) for _ in range(3)]
                length = math.sqrt(sum(a * a for a in axis)) or 1.0
                angle = math.radians(chance.uniform(-8.0, 8.0))
                rows.append([math.cos(angle / 2)] + [a / length * math.sin(angle / 2) for a in axis])
            for index in range(4):
                keyops.write(rig, None, base + ".rotation_quaternion", index, frames, [row[index] for row in rows],
                             group=group)
        elif bone.rotation_mode != "AXIS_ANGLE":
            for index in range(3):
                values = [math.radians(chance.uniform(-8.0, 8.0)) for _ in frames]
                keyops.write(rig, None, base + ".rotation_euler", index, frames, values, group=group)
    for owner, name in _sliders(rig):
        ui = owner.id_properties_ui(name).as_dict()
        low, high = ui.get("min", 0.0), ui.get("max", 1.0)
        values = [chance.uniform(max(low, -0.5), min(high, 1.0)) for _ in frames]
        path = owner.path_from_id('["%s"]' % bpy.utils.escape_identifier(name)) if owner is not rig else \
            '["%s"]' % bpy.utils.escape_identifier(name)
        keyops.write(rig, None, path, 0, frames, values, group="Face" if name.startswith("kyf_") else "Hands")
    rig["user_value"] = 0.25
    keyops.write(rig, None, '["user_value"]', 0, frames, [chance.uniform(0.0, 1.0) for _ in frames])


def base_file(work, fps, seeded=True):
    """<work>/base_<fps>.blend (seeded like a user's file) or clean_<fps>.blend (no keys): built from
    characters.blend the first time. Returns the path."""
    work = Path(work)
    path = work / ("%s_%d.blend" % ("base" if seeded else "clean", fps))
    if path.exists():
        return path
    characters = work / "characters.blend"
    if not characters.exists():
        build_characters(work)
    bpy.ops.wm.open_mainfile(filepath=str(characters), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = int(fps), 1.0
    scene.frame_start, scene.frame_end = 1, int(round(SECONDS * fps))
    scene.frame_current = 1
    from setup_wizard.kyoushvi import character
    reason = character.pick(bpy.context, bpy.data.objects[HERO])
    if reason:
        raise RuntimeError("cannot pick %s: %s" % (HERO, reason))
    scene.ky_spring_collide = False      # the harness is about what a button touches, not about collisions
    if seeded:
        for name, seed in ((HERO, 1), (TWIN, 2)):
            _seed_rig(bpy.data.objects[name], fps, random.Random(seed))
        scene.ky_shot_background = "TRANSPARENT"     # a shot background with alpha (its update sets the output)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


# ---------------------------------------------------------------- the open scene
@dataclass
class Ctx:
    path: Path
    scene: object = None
    hero: object = None
    twin: object = None
    roles: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)

    @property
    def fps(self):
        return self.scene.render.fps / self.scene.render.fps_base

    def refresh(self):
        self.scene = bpy.context.scene
        self.hero = bpy.data.objects.get(HERO)
        self.twin = bpy.data.objects.get(TWIN)
        self.roles = roles(self.hero) if self.hero else {}
        return self


def open_file(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    ctx = Ctx(Path(path)).refresh()
    from setup_wizard.kyoushvi import character
    character.pick(bpy.context, ctx.hero)
    return ctx


def meshes_of(rig):
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.parent is rig]


def press(idname, **props):
    """Run an operator like a script does (execute). (ok, text): ok is True for FINISHED; text says what came
    back, or the error Blender raised (a poll that failed, an ERROR report)."""
    from setup_wizard.kyoushvi import activity
    module, name = idname.split(".")
    operator = getattr(getattr(bpy.ops, module), name)
    seen = len(activity.history())
    started = time.perf_counter()
    try:
        result = operator(**props)
    except RuntimeError as error:
        return False, "%s raised: %s" % (idname, str(error).strip().splitlines()[-1][:300])
    seconds = time.perf_counter() - started
    said = [record["text"] for record in activity.history()[seen:]]
    return "FINISHED" in result, "%s -> %s in %.2f s%s" % (idname, sorted(result), seconds,
                                                           (": " + " / ".join(said)[:300]) if said else "")


# ---------------------------------------------------------------- snapshots
KEY_FIELDS = ("co", "handle_left", "handle_right")
ENUM_FIELDS = ("interpolation", "handle_left_type", "handle_right_type", "easing")


def _keys(curve):
    """[(frame, value, interpolation, handle types, easing, handles...)] of a curve, rounded."""
    points = curve.keyframe_points
    count = len(points)
    if not count:
        return ()
    arrays = {}
    for name in KEY_FIELDS:
        arrays[name] = [0.0] * (2 * count)
        points.foreach_get(name, arrays[name])
    for name in ENUM_FIELDS:
        arrays[name] = [0] * count
        points.foreach_get(name, arrays[name])
    out = []
    for i in range(count):
        co, left, right = arrays["co"], arrays["handle_left"], arrays["handle_right"]
        out.append((_r(co[2 * i], 3), _r(co[2 * i + 1]), arrays["interpolation"][i], arrays["handle_left_type"][i],
                    arrays["handle_right_type"][i], arrays["easing"][i],
                    _r(left[2 * i], 3), _r(left[2 * i + 1], 4), _r(right[2 * i], 3), _r(right[2 * i + 1], 4)))
    return tuple(out)


def _curve_meta(curve):
    return (curve.group.name if curve.group else "", curve.extrapolation, curve.mute, len(curve.modifiers))


@dataclass
class Channel:
    owner: str          # rig or mesh name
    kind: str           # "action" (the owner's own action), "layer:<track>" (an NLA strip's action), "shape"
    path: str
    index: int
    meta: tuple
    keys: tuple


@dataclass
class Snapshot:
    channels: dict = field(default_factory=dict)     # (owner, kind, path, index) -> Channel
    facts: dict = field(default_factory=dict)        # (owner, fact, key) -> value
    seconds: float = 0.0


def _bag_curves(action, slot):
    if action is None or slot is None:
        return []
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag is not None:
                curves.extend(bag.fcurves)
    return curves


def _add_curves(snap, owner, kind, curves):
    for curve in curves:
        key = (owner, kind, curve.data_path, curve.array_index)
        snap.channels[key] = Channel(owner, kind, curve.data_path, curve.array_index, _curve_meta(curve),
                                     _keys(curve))


def _driver_fact(curve):
    driver = curve.driver
    variables = []
    for variable in driver.variables:
        targets = [(t.id.name if t.id else "", t.data_path, t.bone_target, t.transform_type, t.transform_space)
                   for t in variable.targets]
        variables.append((variable.name, variable.type, tuple(targets)))
    return (driver.type, driver.expression, tuple(variables), curve.mute, len(curve.keyframe_points),
            tuple((m.type, m.mute) for m in curve.modifiers))


def _animated(snap, owner):
    """Channels the owner's action or one of its NLA layers writes: their current values follow the keys."""
    return {(path, index) for (o, _kind, path, index) in snap.channels if o == owner}


def _rotation_attr(mode):
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(mode, "rotation_euler")


def _props(snap, owner_name, holder, prefix, animated):
    for name in holder.keys():
        if bookkeeping(name):
            continue
        path = prefix + '["%s"]' % bpy.utils.escape_identifier(name)
        if (path, 0) in animated:
            continue
        snap.facts[(owner_name, "prop", path)] = _plain(holder[name])


def _driven(id_block):
    """{(data path, index)} a driver writes: their values follow other data, so they are not facts of their own."""
    animation = getattr(id_block, "animation_data", None)
    if animation is None:
        return set()
    return {(curve.data_path, curve.array_index) for curve in animation.drivers}


def _rig_facts(snap, rig):
    name = rig.name
    animated = _animated(snap, name) | _driven(rig)
    animation = rig.animation_data
    if animation is not None:
        snap.facts[(name, "anim", "settings")] = (
            animation.action is not None, animation.action_slot.identifier if animation.action_slot else "",
            animation.action_blend_type, _r(animation.action_influence), animation.action_extrapolation)
        for track in animation.nla_tracks:
            strips = tuple((s.name, s.action.name if s.action else "", _r(s.frame_start, 3), _r(s.frame_end, 3),
                            s.blend_type, _r(s.influence), s.mute) for s in track.strips)
            snap.facts[(name, "nla", track.name)] = (track.mute, track.is_solo, strips)
        for curve in animation.drivers:
            snap.facts[(name, "driver", "%s[%d]" % (curve.data_path, curve.array_index))] = _driver_fact(curve)
    for attr in ("location", "rotation_euler", "rotation_quaternion", "scale"):
        if not any((attr, i) in animated for i in range(4)):
            snap.facts[(name, "object", attr)] = _plain(getattr(rig, attr))
    snap.facts[(name, "object", "rotation_mode")] = rig.rotation_mode
    snap.facts[(name, "object", "parent")] = rig.parent.name if rig.parent else ""
    _props(snap, name, rig, "", animated)
    for bone in rig.pose.bones:
        base = bone.path_from_id()
        snap.facts[(name, "mode", bone.name)] = bone.rotation_mode
        # the rotation the bone shows (an Euler bone ignores its quaternion), with location and scale
        for attr in ("location", _rotation_attr(bone.rotation_mode), "scale"):
            path = base + "." + attr
            values = getattr(bone, attr)
            for index, value in enumerate(values):
                if (path, index) not in animated:
                    snap.facts[(name, "pose", "%s[%d]" % (path, index))] = _r(value)
        _props(snap, name, bone, base, animated)
        for constraint in bone.constraints:
            target = getattr(constraint, "target", None)
            influence_path = base + '.constraints["%s"].influence' % bpy.utils.escape_identifier(constraint.name)
            influence = "driven" if (influence_path, 0) in animated else _r(constraint.influence)
            snap.facts[(name, "constraint", "%s/%s" % (bone.name, constraint.name))] = (
                constraint.type, getattr(constraint, "mix_mode", ""), influence, constraint.mute,
                constraint.enabled if hasattr(constraint, "enabled") else True,
                target.name if target else "", getattr(constraint, "subtarget", ""))


def _mesh_facts(snap, obj):
    name = obj.name
    snap.facts[(name, "mesh", "modifiers")] = tuple((m.name, m.type, m.show_viewport, m.show_render)
                                                     for m in obj.modifiers)
    snap.facts[(name, "mesh", "materials")] = tuple(s.material.name if s.material else "" for s in obj.material_slots)
    snap.facts[(name, "mesh", "hidden")] = (obj.hide_viewport, obj.hide_render, obj.hide_get())
    key = obj.data.shape_keys
    if key is None:
        return
    animated = {(path, index) for (o, kind, path, index) in snap.channels if o == name and kind == "shape"}
    animated |= _driven(key)
    for block in key.key_blocks:
        path = 'key_blocks["%s"].value' % bpy.utils.escape_identifier(block.name)
        if (path, 0) not in animated:
            snap.facts[(name, "shape", block.name)] = (_r(block.value), block.mute)
    if key.animation_data is not None:
        for curve in key.animation_data.drivers:
            snap.facts[(name, "driver", "%s[%d]" % (curve.data_path, curve.array_index))] = _driver_fact(curve)


def _tree_hash(tree):
    if tree is None:
        return ""
    parts = []
    for node in sorted(tree.nodes, key=lambda n: n.name):
        values = []
        for socket in node.inputs:
            value = getattr(socket, "default_value", None)
            values.append(_plain(value) if value is not None else None)
        parts.append((node.name, node.bl_idname, tuple(values)))
    parts.extend(sorted((link.from_node.name, link.from_socket.identifier, link.to_node.name, link.to_socket.identifier)
                        for link in tree.links))
    return hashlib.sha1(repr(parts).encode("utf-8")).hexdigest()[:12]


def _scene_facts(snap, scene):
    render = scene.render
    image = render.image_settings
    facts = {
        "fps": (render.fps, _r(render.fps_base)), "frames": (scene.frame_start, scene.frame_end),
        "preview": (scene.use_preview_range, scene.frame_preview_start, scene.frame_preview_end),
        "film_transparent": render.film_transparent,
        "resolution": (render.resolution_x, render.resolution_y, render.resolution_percentage),
        "pixel_aspect": (_r(render.pixel_aspect_x), _r(render.pixel_aspect_y)), "engine": render.engine,
        "output": (render.filepath, image.media_type, image.file_format, image.color_mode),
        "ffmpeg": (render.ffmpeg.format, render.ffmpeg.codec, render.ffmpeg.audio_codec),
        "colour": (scene.view_settings.view_transform, scene.view_settings.look, _r(scene.view_settings.exposure),
                   _r(scene.view_settings.gamma), scene.display_settings.display_device),
        "eevee": (scene.eevee.use_shadows, getattr(scene.eevee, "use_raytracing", None)),
        "camera": scene.camera.name if scene.camera else "",
        "world": (scene.world.name if scene.world else "",
                  _tree_hash(scene.world.node_tree) if scene.world and scene.world.use_nodes else ""),
        "compositor": (getattr(scene, "use_nodes", None),
                       _tree_hash(getattr(scene, "compositing_node_group", None) or getattr(scene, "node_tree", None))),
        "simplify": (render.use_simplify, render.simplify_subdivision),
        "sync": scene.sync_mode,
        "objects": tuple(sorted((o.name, o.type) for o in scene.objects)),
        "collections": tuple(sorted(c.name for c in bpy.data.collections)),
    }
    strips = []
    editor = scene.sequence_editor
    if editor is not None:
        for strip in editor.strips_all:
            sound = getattr(strip, "sound", None)
            strips.append((strip.name, strip.type, strip.channel, _r(strip.frame_start, 3),
                           _r(strip.frame_final_duration, 3), strip.mute,
                           bpy.path.basename(sound.filepath) if sound is not None else ""))
    facts["strips"] = tuple(sorted(strips))
    for key, value in facts.items():
        snap.facts[("scene", "scene", key)] = value


def snapshot(ctx):
    """Everything a feature could touch, for the two characters, their meshes and the scene."""
    started = time.perf_counter()
    snap = Snapshot()
    for rig in (ctx.hero, ctx.twin):
        if rig is None:
            continue
        animation = rig.animation_data
        if animation is not None:
            _add_curves(snap, rig.name, "action", _bag_curves(animation.action, animation.action_slot))
            for track in animation.nla_tracks:
                for strip in track.strips:
                    _add_curves(snap, rig.name, "layer:%s/%s" % (track.name, strip.name),
                                _bag_curves(strip.action, strip.action_slot))
        _rig_facts(snap, rig)
        for obj in meshes_of(rig):
            key = obj.data.shape_keys
            if key is not None and key.animation_data is not None:
                shape_animation = key.animation_data
                _add_curves(snap, obj.name, "shape", _bag_curves(shape_animation.action, shape_animation.action_slot))
            _mesh_facts(snap, obj)
    _scene_facts(snap, ctx.scene)
    snap.seconds = time.perf_counter() - started
    return snap


# ---------------------------------------------------------------- what a feature owns
def split(path):
    """(bone name or None, the rest of the path) of an F-curve data path."""
    from setup_wizard.kyoushvi import keyops
    return keyops.split_bone_path(path)


def is_slider(path):
    return '["kyf_' in path or '["kyh_' in path


@dataclass
class Policy:
    """What one feature may change on the character it works on (Hero).

    bones: roles whose transform channels it owns; props: custom property names it owns on any bone or the rig
    (``"kyf_Blink"``; a name ending in ``*`` is a prefix); every: it owns every channel of Hero (Copy Motion);
    window: (first, last) frames of its keys; keys at window[0] - 1 and window[1] + 1 belong to it too (switch
    holds). layers: NLA tracks whose names start with one of these are its own; anim: it may change the action's
    blend settings while made. facts: (owner, fact) pairs or (owner, fact, text in the key) it may change; scene:
    scene fact keys it may change; objects_added: it may add objects (a camera, an appended character); shape: it
    owns the face mesh's shape key channels."""
    bones: tuple = ()
    props: tuple = ()
    every: bool = False
    window: tuple = None
    layers: tuple = ()
    anim: bool = False
    facts: tuple = ()
    scene: tuple = ()
    objects_added: bool = False
    shape: bool = False
    loose: bool = False       # every setting is its own while made (Fast preview); keys still must not change

    def owns_channel(self, ctx, channel):
        if channel.owner != HERO:
            return channel.owner == HERO + "Face" and self.shape
        if channel.kind != "action":
            return any(channel.kind.startswith("layer:" + prefix) for prefix in self.layers)
        if self.every:
            return True
        bone, rest = split(channel.path)
        if rest in TRANSFORMS:
            role = ctx.roles.get(bone) if bone else "OBJECT"
            return role in self.bones
        if rest.startswith('["') and rest.endswith('"]'):
            return self.owns_prop(rest[2:-2])
        return False

    def in_window(self, frame):
        if self.window is None:
            return True
        return self.window[0] - 1.0 - 1e-3 <= frame <= self.window[1] + 1.0 + 1e-3

    def owns_prop(self, prop):
        return any(prop.startswith(p[:-1]) if p.endswith("*") else prop == p for p in self.props)

    def owns_fact(self, key, ctx=None):
        owner, fact, name = key
        if self.loose:
            return True
        if owner == "scene":
            return name in self.scene
        if fact == "nla":
            return any(name.startswith(prefix) for prefix in self.layers)
        if fact == "anim":
            return self.anim and owner == HERO
        if owner == HERO and fact == "pose" and ctx is not None:
            # the unkeyed value of a channel it owns (it becomes keyed, or the feature poses it)
            if self.every or ctx.roles.get(split(name)[0]) in self.bones:
                return True
        if owner == HERO and fact == "prop":
            _bone, rest = split(name)
            if self.every or (rest.startswith('["') and self.owns_prop(rest[2:-2])):
                return True
        for allowed in self.facts:
            if allowed[0] in (owner, "*") and allowed[1] == fact and (len(allowed) < 3 or allowed[2] in name):
                return True
        return False


def _short(keys):
    return "%d keys%s" % (len(keys), (" %s..%s" % (keys[0][0], keys[-1][0])) if keys else "")


def _domain(ctx, channel):
    if channel.owner == TWIN or channel.owner.startswith(TWIN):
        return "other character"
    if channel.kind == "shape":
        return "face meshes"
    if is_slider(channel.path):
        return "slider keys"
    return "other controls' keys"


def _fact_domain(key):
    owner, fact, _name = key
    if owner == "scene":
        return "scene settings"
    if owner.startswith(TWIN):
        return "other character"
    if owner != HERO:
        return "face meshes"
    if fact == "mode":
        return "rotation modes"
    return "rig settings"


def compare(ctx, before, after, policy=None):
    """{domain: [what changed]} between two snapshots. With a policy, what the feature owns is left out (keys of
    its channels inside its window, its facts); without one (after Clear), every difference counts."""
    changes = {name: [] for name in DOMAINS + ROUND_TRIP}
    owned_changes = []
    for key in sorted(set(before.channels) | set(after.channels)):
        a, b = before.channels.get(key), after.channels.get(key)
        if a is not None and b is not None and a.meta == b.meta and a.keys == b.keys:
            continue
        channel = a or b
        label = "%s %s[%d]%s" % (channel.owner, channel.path, channel.index,
                                 "" if channel.kind == "action" else " (%s)" % channel.kind)
        what = "%s: %s -> %s" % (label, _short(a.keys) if a else "none", _short(b.keys) if b else "none")
        domain = _domain(ctx, channel)
        if policy is None:
            changes["control keys" if domain == "other controls' keys" else domain].append(what)
            continue
        if policy.owns_channel(ctx, channel):
            owned_changes.append(channel)
            outside_a = [k[:6] for k in (a.keys if a else ()) if not policy.in_window(k[0])]
            outside_b = [k[:6] for k in (b.keys if b else ()) if not policy.in_window(k[0])]
            if outside_a != outside_b:
                changes["keys outside its frames"].append("%s: %d -> %d keys outside frames %s" % (
                    label, len(outside_a), len(outside_b), policy.window))
            continue
        changes[domain].append(what)
    for key in sorted(set(before.facts) | set(after.facts), key=repr):
        a, b = before.facts.get(key, "<none>"), after.facts.get(key, "<none>")
        if a == b:
            continue
        if policy is not None and policy.owns_fact(key, ctx):
            continue
        if policy is not None and key == ("scene", "scene", "objects") and policy.objects_added:
            if set(a) <= set(b):
                continue
        changes[_fact_domain(key)].append("%s %s %s: %s -> %s" % (key[0], key[1], key[2], str(a)[:80], str(b)[:80]))
    return changes, owned_changes


def owned_keys_outside(policy, owned, before, after):
    """Keys the feature added or changed on its own channels outside the frames it reports."""
    found = []
    for channel in owned:
        key = (channel.owner, channel.kind, channel.path, channel.index)
        # frame, value, interpolation, handle types: Blender moves the auto handles of keys next to new ones
        old = {k[:6] for k in before.channels[key].keys} if key in before.channels else set()
        new = after.channels[key].keys if key in after.channels else ()
        found.extend("%s[%d] @ %s" % (channel.path, channel.index, k[0]) for k in new
                     if k[:6] not in old and not policy.in_window(k[0]))
    return found


# ---------------------------------------------------------------- features
@dataclass
class Feature:
    name: str
    make: tuple                       # (operator idname, {props}) or a callable(ctx) -> (ok, text)
    clears: tuple = ()                # operators run in order for Clear
    update: object = None             # callable(ctx) that changes a setting before Make runs again
    policy: object = None             # callable(ctx) -> Policy, called after Make
    prepare: object = None            # callable(ctx) before the first snapshot
    record: str = ""                  # results.py feature name whose frame range is the window
    after_make: object = None         # callable(gate, tag, ctx, snap) -> extra checks after Make
    after_update: object = None       # callable(gate, tag, ctx, snap)
    after_clear: object = None        # callable(gate, tag, ctx, snap_before_make, snap)
    round_trip_skip: tuple = ()       # channel paths (prefixes) a scenario changed on purpose after Make
    reload: bool = True               # also run the reload and re-enable variants
    note: str = ""


def _window(ctx, record):
    from setup_wizard.kyoushvi import results
    span = results.frame_range(ctx.hero, record) if record else None
    if span is None:
        return ctx.scene.frame_start, ctx.scene.frame_end
    return span


def _chest_on(ctx):
    return ("CHEST",) if getattr(ctx.scene, "ky_chest_bounce", False) else ()


def walk_policy(ctx):
    return Policy(bones=("BODY",) + _chest_on(ctx), props=("IK_FK",), window=_window(ctx, "walk"),
                  scene=("frames",))


def dance_policy(ctx):
    return Policy(layers=("Animate",), anim=True, window=_window(ctx, "dance"))


def idle_policy(ctx):
    return Policy(bones=("BODY",) + _chest_on(ctx), layers=("Animate",), anim=True, window=_window(ctx, "idle"))


def magic_policy(ctx):
    return Policy(bones=("BODY", "FINGER", "HAIR", "CLOTHES", "CHEST"), props=("kyf_Blink",), layers=("Animate",),
                  anim=True, window=_window(ctx, "magic"))


def spring_policy(ctx):
    # Q-12: Make Spring writes its own NLA layer ("Animate Spring", Combine) and makes the action Combine while made
    return Policy(bones=("HAIR", "CLOTHES"), layers=("Animate Spring",), anim=True, window=_window(ctx, "spring"))


def chest_policy(ctx):
    return Policy(bones=("CHEST",), window=_window(ctx, "chest"), scene=("frames",))


def ragdoll_policy(ctx):
    return Policy(bones=("BODY", "FINGER"), props=("IK_FK",), window=_window(ctx, "ragdoll"), scene=("frames",))


def lipsync_policy(ctx):
    mouth = tuple("kyf_" + name for name in MOUTH_KEYS)
    return Policy(bones=("FACE",), props=mouth, window=_window(ctx, "lipsync"), scene=("strips", "frames"))


def copy_policy(ctx):
    return Policy(every=True, layers=("Animate",), anim=True, window=(ctx.scene.frame_start, ctx.scene.frame_end),
                  facts=((HERO, "pose"), (HERO, "object")))


def hands_policy(ctx):
    return Policy(props=("kyh_*",), facts=((HERO, "driver", "MCH-"), (HERO, "constraint", "MCH-"),
                                           (HERO, "mode", "MCH-"), (HERO, "pose", "MCH-")))


def face_policy(ctx):
    return Policy(props=("kyf_*",), shape=True, facts=((HERO + "Face", "driver"), (HERO, "prop", '["kyf_'),
                                                       (HERO + "Face", "shape")))


def shot_policy(ctx):
    return Policy(scene=("camera", "resolution", "output", "ffmpeg", "collections", "engine", "simplify",
                         "pixel_aspect"), objects_added=True)


def fast_policy(ctx):
    return Policy(loose=True)


def _set(name, change):
    def update(ctx):
        scene = ctx.scene
        value = getattr(scene, name)
        setattr(scene, name, change(value, scene))
    return update


def _next_enum(name):
    def change(value, scene):
        items = [item.identifier for item in scene.bl_rna.properties[name].enum_items]
        return items[(items.index(value) + 1) % len(items)]
    return change


def _vocal(ctx):
    return ctx.notes["vocal"]


def lipsync_make(ctx):
    ctx.scene.frame_current = ctx.scene.frame_start
    ok, text = press("kyoushvi.lipsync", filepath=_vocal(ctx))
    ctx.notes["lipsync_start"] = ctx.scene.frame_start
    return ok, text


def lipsync_update(ctx):
    """The panel's Update after the playhead moved: strength changed, Make Lipsync pressed again."""
    ctx.scene.ky_lipsync_strength = 0.7
    ctx.scene.frame_current = ctx.scene.frame_start + int(round(1.5 * ctx.fps))
    return lambda: press("kyoushvi.lipsync", filepath=_vocal(ctx), again=True)


def _press_step(idname):
    """An update step that presses another button (Key Hands after Make Hand Sliders)."""
    def update(ctx):
        ctx.scene.frame_current = ctx.scene.frame_start + int(round(2.0 * ctx.fps))
        return lambda: press(idname)
    return update


def _remove_first(idname):
    """Start from a character without these sliders: the Make under test makes them."""
    def prepare(ctx):
        ok, text = press(idname)
        if not ok:
            raise RuntimeError("could not prepare: %s" % text)
    return prepare


def _vocal_strips(scene):
    from setup_wizard.kyoushvi import lipsync
    return lipsync.sound_strips(scene)


def lipsync_after_update(gate, tag, ctx, _snap):
    strips = _vocal_strips(ctx.scene)
    gate.check("%s update: one vocal strip, still where the lipsync starts" % tag,
               len(strips) == 1 and all(int(round(s.frame_start)) == ctx.notes["lipsync_start"] for s in strips),
               [(s.name, s.frame_start) for s in strips])


MAGIC_EDITED = ("hand_fk.L", "kyf_A")   # channels the Magic scenario edits after Make (left out of snapshots)


def _magic_edit(ctx):
    """A user's work after Magic (MOTION-02's case): a key on the left hand and a mouth key (what a lipsync writes),
    both at 2.5 s, on curves that already exist."""
    from setup_wizard.kyoushvi import keyops
    frame = ctx.scene.frame_start + int(round(2.5 * ctx.fps))
    hand = ctx.hero.pose.bones["hand_fk.L"]
    attr = "rotation_quaternion" if hand.rotation_mode == "QUATERNION" else "rotation_euler"
    edits = [(hand.path_from_id(attr), 1, frame, 0.3141), (face_holder(ctx.hero) + '["kyf_A"]', 0, frame, 0.777)]
    done = []
    for path, index, at, value in edits:
        curve = keyops.find_fcurve(ctx.hero, path, index)
        if curve is not None:
            keyops.write_curve(curve, [at], [value])
            done.append((path, index, at, value))
    ctx.notes["magic_edits"] = done


def face_holder(rig):
    from setup_wizard.kyoushvi import face_sliders
    holder = face_sliders.holder(rig)
    return holder.path_from_id() if holder is not None else ""


def _edits_kept(ctx):
    from setup_wizard.kyoushvi import keyops
    missing = []
    for path, index, at, value in ctx.notes.get("magic_edits", ()):
        curve = keyops.find_fcurve(ctx.hero, path, index)
        point = next((p for p in (curve.keyframe_points if curve else ()) if abs(p.co.x - at) < 1e-3), None)
        if point is None or abs(point.co.y - value) > 1e-4:
            missing.append("%s[%d] @ %d" % (path, index, at))
    return missing


def magic_after_make(gate, tag, ctx, _snap):
    _magic_edit(ctx)
    gate.check("%s make: the test added a hand key and a mouth key after Magic" % tag,
               len(ctx.notes["magic_edits"]) == 2, ctx.notes["magic_edits"])


def magic_after_update(gate, tag, ctx, _snap):
    missing = _edits_kept(ctx)
    gate.check("%s update: keys the user added after Magic stay" % tag, not missing, missing)


def magic_after_clear(gate, tag, ctx, _before, _snap):
    missing = _edits_kept(ctx)
    gate.check("%s clear: keys the user added after Magic stay" % tag, not missing, missing)


def build_features():
    return {
        "walk": Feature("walk", ("kyoushvi.make_walk_cycle", {}), ("kyoushvi.clear_walk",),
                        _set("ky_walk_stride", lambda v, _s: v * 1.2), walk_policy, record="walk"),
        "dance": Feature("dance", ("kyoushvi.make_bounce", {}), ("kyoushvi.clear_bounce",),
                         _set("ky_bounce_style", _next_enum("ky_bounce_style")), dance_policy,
                         prepare=lambda ctx: (setattr(ctx.scene, "ky_bounce_follow", False),
                                              setattr(ctx.scene, "ky_bounce_bpm", 120.0)), record="dance"),
        "idle": Feature("idle", ("kyoushvi.make_idle", {}), ("kyoushvi.clear_idle",),
                        _set("ky_idle_intensity", lambda v, _s: v * 1.5 + 0.1), idle_policy, record="idle"),
        "magic": Feature("magic", ("kyoushvi.magic", {}), ("kyoushvi.undo_magic",),
                         _set("ky_magic_strength", lambda v, _s: v * 0.5 + 0.2), magic_policy, record="magic",
                         after_make=magic_after_make, after_update=magic_after_update, after_clear=magic_after_clear,
                         round_trip_skip=MAGIC_EDITED),
        "spring": Feature("spring", ("kyoushvi.bake_spring", {}), ("kyoushvi.clear_spring",),
                          _set("ky_spring_preset", _next_enum("ky_spring_preset")), spring_policy, record="spring"),
        "chest": Feature("chest", ("kyoushvi.bake_chest", {}), ("kyoushvi.clear_chest",),
                         _set("ky_chest_bounce_strength", lambda v, _s: v + 0.5), chest_policy, record="chest"),
        "ragdoll": Feature("ragdoll", ("kyoushvi.make_ragdoll", {}), ("kyoushvi.clear_ragdoll",),
                           None, ragdoll_policy, record="ragdoll"),
        "lipsync": Feature("lipsync", lipsync_make, ("kyoushvi.clear_lipsync", "kyoushvi.lipsync_clear_audio"),
                           lipsync_update, lipsync_policy, record="lipsync", after_update=lipsync_after_update),
        "copy": Feature("copy", ("kyoushvi.copy_motion", {}), (), None, copy_policy, reload=False,
                        prepare=lambda ctx: setattr(ctx.scene, "ky_copy_source", ctx.twin)),
        "hands": Feature("hands", ("kyoushvi.hands_set_up", {}), ("kyoushvi.hands_remove",),
                         _press_step("kyoushvi.hands_key"), hands_policy,
                         prepare=_remove_first("kyoushvi.hands_remove"), reload=False),
        "face": Feature("face", ("kyoushvi.face_set_up", {}), ("kyoushvi.face_remove",),
                        _press_step("kyoushvi.face_key"), face_policy,
                        prepare=_remove_first("kyoushvi.face_remove"), reload=False),
        "shot": Feature("shot", ("kyoushvi.make_shot_ready", {}), (), None, shot_policy, reload=False),
        "fast": Feature("fast", ("kyoushvi.toggle_performance_mode", {}), ("kyoushvi.toggle_performance_mode",),
                        None, fast_policy, reload=False, note="Fast preview on, then off again"),
    }


FEATURES = build_features()


# ---------------------------------------------------------------- running one feature
def _domain_checks(gate, tag, step, changes, domains, verb):
    for domain in domains:
        found = changes.get(domain, [])
        gate.check("%s %s: %s %s" % (tag, step, domain, verb), not found,
                   "%d changed: %s" % (len(found), "; ".join(found[:4])) if found else "")


def _call(make, ctx):
    if callable(make):
        return make(ctx)
    idname, props = make
    return press(idname, **props)


def _skip_channels(snap, prefixes):
    if not prefixes:
        return snap
    out = Snapshot(dict(snap.channels), dict(snap.facts), snap.seconds)
    for key in list(out.channels):
        if any(prefix in key[2] for prefix in prefixes):
            del out.channels[key]
    return out


def reenable():
    addon_utils.disable(ADDON, default_set=False)
    enable_addon()


def run_feature(gate, feature, fps, path, variant="plain"):
    """Run one feature's Make, Update and Clear on the file at `path` and check the snapshots. Returns the context
    (the scene is left as Clear left it)."""
    ctx = open_file(path)
    ctx.notes.update(gate_notes)
    tag = "%s@%d%s" % (feature.name, fps, "" if variant == "plain" else " " + variant)
    if feature.prepare:
        feature.prepare(ctx)
    before = snapshot(ctx)
    ok, text = _call(feature.make, ctx)
    gate.check("%s make: finished" % tag, ok, text)
    if not ok:
        return ctx
    made = snapshot(ctx)
    policy = feature.policy(ctx)
    changes, owned = compare(ctx, before, made, policy)
    if variant == "plain":
        owned_facts = [key for key in set(before.facts) | set(made.facts)
                       if before.facts.get(key) != made.facts.get(key) and policy.owns_fact(key, ctx)]
        gate.check("%s make: writes something" % tag, bool(owned) or bool(owned_facts),
                   "%d owned curves, %d owned settings changed" % (len(owned), len(owned_facts)))
        outside = owned_keys_outside(policy, owned, before, made)
        gate.check("%s make: its keys are inside the frames it reports" % tag, not outside,
                   "%s reported, %d outside: %s" % (policy.window, len(outside), "; ".join(outside[:4])))
        _domain_checks(gate, tag, "make", changes, DOMAINS, "unchanged")
    if feature.after_make:
        feature.after_make(gate, tag, ctx, made)
    if feature.update is not None and variant == "plain":
        again = feature.update(ctx)
        ok, text = again() if callable(again) else _call(feature.make, ctx)
        gate.check("%s update: finished" % tag, ok, text)
        if ok:
            updated = snapshot(ctx)
            later = feature.policy(ctx)
            window = (min(policy.window[0], later.window[0]), max(policy.window[1], later.window[1])) \
                if policy.window and later.window else None
            later.window = window
            changes, _owned = compare(ctx, _skip_channels(before, feature.round_trip_skip),
                                      _skip_channels(updated, feature.round_trip_skip), later)
            _domain_checks(gate, tag, "update", changes, DOMAINS, "unchanged")
            if feature.after_update:
                feature.after_update(gate, tag, ctx, updated)
    if not feature.clears:
        return ctx
    if variant == "reload":
        saved = Path(path).with_name("reload_%s_%d.blend" % (feature.name, fps))
        bpy.ops.wm.save_as_mainfile(filepath=str(saved), copy=True, check_existing=False)
        notes = ctx.notes
        ctx = open_file(saved)
        ctx.notes = notes
    elif variant == "re-enable":
        reenable()
        ctx.refresh()
    for idname in feature.clears:
        ok, text = press(idname)
        gate.check("%s clear: %s finished" % (tag, idname.split(".")[1]), ok, text)
    cleared = snapshot(ctx)
    changes, _owned = compare(ctx, _skip_channels(before, feature.round_trip_skip),
                              _skip_channels(cleared, feature.round_trip_skip))
    _domain_checks(gate, tag, "clear", changes, ROUND_TRIP, "back as before Make")
    if feature.after_clear:
        feature.after_clear(gate, tag, ctx, before, cleared)
    return ctx


gate_notes = {}   # filled by the test: paths of the synthetic vocal and lyrics


# ---------------------------------------------------------------- synthetic audio
def write_wav(path, samples, rate=44100):
    """Mono 16-bit WAV from floats in -1..1."""
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples))
    return Path(path)


def beat_song(path, bpm=120.0, seconds=3.0, first=0.25, rate=44100):
    """A kick on every beat, starting `first` seconds in: a song whose tempo we know."""
    samples = [0.0] * int(seconds * rate)
    beat = 60.0 / bpm
    t = first
    kick = int(0.12 * rate)
    while t < seconds - 0.15:
        start = int(t * rate)
        for i in range(kick):
            if start + i >= len(samples):
                break
            s = i / rate
            samples[start + i] += 0.8 * math.sin(2 * math.pi * (55 + 90 * math.exp(-s * 40)) * s) * math.exp(-s * 18)
        t += beat
    return write_wav(path, samples, rate)


# ---------------------------------------------------------------- scenarios with two buttons or two characters
def _sound_files(scene):
    editor = scene.sequence_editor
    if editor is None:
        return []
    return [bpy.path.basename(strip.sound.filepath) for strip in editor.strips_all
            if getattr(strip, "sound", None) is not None]


def lipsync_two(gate, fps, path, vocal_a, vocal_b):
    """RELIABILITY-06: Hero lipsyncs a.wav, Twin b.wav. Hero's button must not light up as Update, and Remove
    Vocal while Twin is picked must leave Hero's vocal on the timeline."""
    from setup_wizard.kyoushvi import character, results
    ctx = open_file(path)
    tag = "lipsync two@%d" % fps
    ctx.scene.frame_current = ctx.scene.frame_start
    ok_a, text_a = press("kyoushvi.lipsync", filepath=str(vocal_a))
    character.pick(bpy.context, ctx.twin)
    ok_b, text_b = press("kyoushvi.lipsync", filepath=str(vocal_b))
    gate.check("%s: both characters lipsync" % tag, ok_a and ok_b, (text_a, text_b))
    if not (ok_a and ok_b):
        return
    character.pick(bpy.context, ctx.hero)
    gate.check("%s: Hero's Make Lipsync does not light up as Update after Twin's" % tag,
               not results.changed(ctx.scene, ctx.hero, results.LIPSYNC), ctx.scene.ky_lipsync_path)
    character.pick(bpy.context, ctx.twin)
    ok, text = press("kyoushvi.lipsync_clear_audio")
    files = _sound_files(ctx.scene)
    gate.check("%s: Remove Vocal on Twin leaves Hero's vocal on the timeline" % tag,
               ok and Path(vocal_a).name in files and Path(vocal_b).name not in files, (text, files))


def self_check(gate, path):
    """The harness must see what it checks: plant one change per domain by hand and find each in its own domain,
    and leave out a change the policy owns."""
    from setup_wizard.kyoushvi import keyops
    ctx = open_file(path)
    before = snapshot(ctx)
    hero, twin = ctx.hero, ctx.twin
    head = face_holder(hero)

    def nudge(rig, data_path, index=0, frame=None):
        curve = keyops.find_fcurve(rig, data_path, index)
        point = curve.keyframe_points[2] if frame is None else next(
            p for p in curve.keyframe_points if abs(p.co.x - frame) < 1e-3)
        keyops.write_curve(curve, [point.co.x], [point.co.y + 0.25])
        return point.co.x

    nudge(hero, head + '["kyf_Blink"]')
    inside = nudge(hero, hero.pose.bones["torso"].path_from_id("location"), 0)             # owned, inside
    outside = nudge(hero, hero.pose.bones["torso"].path_from_id("location"), 1,
                    frame=sorted(p.co.x for p in keyops.find_fcurve(
                        hero, hero.pose.bones["torso"].path_from_id("location"), 1).keyframe_points)[-1])
    finger = hero.pose.bones["f_index.02.L"]                       # not owned by a BODY policy
    nudge(hero, finger.path_from_id(_rotation_attr(finger.rotation_mode)))
    hero.pose.bones["neck"].rotation_mode = "XZY" if hero.pose.bones["neck"].rotation_mode != "XZY" else "YZX"
    constraint = next(c for b in hero.pose.bones for c in b.constraints)
    constraint.mute = not constraint.mute
    face_key = bpy.data.objects[HERO + "Face"].data.shape_keys
    face_key.animation_data.drivers[0].driver.expression += "*1"
    nudge(twin, twin.pose.bones["torso"].path_from_id("location"), 2)
    ctx.scene.render.fps += 1
    after = snapshot(ctx)
    policy = Policy(bones=("BODY",), window=(inside - 1, inside + 1))
    changes, owned = compare(ctx, before, after, policy)
    expected = {"slider keys": 1, "other controls' keys": 1, "keys outside its frames": 1, "rotation modes": 1,
                "rig settings": 1, "face meshes": 1, "other character": 1, "scene settings": 1}
    found = {domain: len(changes[domain]) for domain in expected}
    gate.check("I1 the harness finds one planted change in each domain and none in the others", found == expected
               and not any(changes[d] for d in changes if d not in expected), found)
    gate.check("I1 a key the policy owns, inside its frames, is the feature's own (not a foreign change)",
               any(c.path.endswith(".location") and c.index == 0 for c in owned) and outside > policy.window[1],
               [(c.path, c.index) for c in owned])


def magic_backup_gone(gate, fps, path):
    """RELIABILITY-V2: with Magic's backup action gone (an appended rig does not bring it), Update Magic must keep
    the animation and say what is wrong, not delete it."""
    ctx = open_file(path)
    tag = "magic backup@%d" % fps
    ok, text = press("kyoushvi.magic")
    record = json.loads(ctx.hero.get("ky_magic", "{}") or "{}")
    backup = bpy.data.actions.get(record.get("backup", "")) if record.get("backup") else None
    gate.check("%s: Magic made, with a backup action to delete" % tag, ok and backup is not None, (text, record))
    if backup is None:
        return
    bpy.data.actions.remove(backup)
    before = snapshot(ctx)
    ok, text = press("kyoushvi.magic")
    after = snapshot(ctx)
    changes, _owned = compare(ctx, before, after)
    lost = changes["control keys"] + changes["slider keys"]
    gate.check("%s: Update Magic without its backup keeps the animation" % tag, not lost,
               "%d curves changed: %s" % (len(lost), "; ".join(lost[:3])))
    gate.check("%s: ... and says the backup is missing instead of carrying on" % tag, not ok, text)


def result_file(work, name="NewChar"):
    """A finished setup as the isolated worker leaves it: a .blend with one character collection."""
    path = Path(work) / ("%s.blend" % name)
    if path.exists():
        return path
    collection = bpy.data.collections.new(name)
    rig = bpy.data.objects.new(name + "Rig", bpy.data.armatures.new(name + "Rig"))
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = name
    collection.objects.link(rig)
    bpy.data.libraries.write(str(path), {collection}, fake_user=True)
    bpy.data.objects.remove(rig, do_unlink=True)
    bpy.data.collections.remove(collection)
    return path


def second_setup(gate, fps, path, work):
    """RELIABILITY-V1 / SETUP-03 / PRODUCT-V1: setting up another character in a scene that already has one keeps
    the scene's fps, colour, compositor, world and alpha output, and the characters already there."""
    from setup_wizard.services.isolation import isolation_service
    ctx = open_file(path)
    result = result_file(work)
    tag = "second setup@%d" % fps
    before = snapshot(ctx)
    try:
        isolation_service.append_result(str(result), manifest_collections=["NewChar"], target_scene=ctx.scene,
                                        game_type="WUTHERING_WAVES")
        ok, text = True, "appended"
    except Exception as error:  # noqa: BLE001 - reported as a failed check with its message
        ok, text = False, "%s: %s" % (type(error).__name__, error)
    gate.check("%s: the character is appended" % tag, ok and "NewCharRig" in bpy.data.objects, text)
    after = snapshot(ctx.refresh())
    changes, _owned = compare(ctx, before, after, Policy(objects_added=True, scene=("collections",)))
    _domain_checks(gate, tag, "append", changes, DOMAINS, "unchanged")


# ---------------------------------------------------------------- outcomes (P0-10 metrics on real buttons)
# DEF-foot's head is the ankle (down from heel strike to heel-off), its tail the ball of the foot (down until
# toe-off): MOTION-04 measures the skate of the planted DEF-foot.
FEET = {"heel.L": ("DEF-foot.L", "head"), "heel.R": ("DEF-foot.R", "head"),
        "ball.L": ("DEF-foot.L", "tail"), "ball.R": ("DEF-foot.R", "tail")}


def _span(ctx, record):
    from setup_wizard.kyoushvi import results
    return results.frame_range(ctx.hero, record) or (ctx.scene.frame_start, ctx.scene.frame_end)


def _hide_meshes(ctx):
    for obj in ctx.scene.objects:
        if obj.type == "MESH":
            obj.hide_viewport = True


def measure_walk(ctx, step=0.25, mode="FORWARD"):
    """Make Walk on a clean character and measure its feet every `step` frames. {numbers} or {"error": text}."""
    scene = ctx.scene
    scene.ky_walk_mode = mode
    scene.frame_current = scene.frame_start
    ok, text = press("kyoushvi.make_walk_cycle")
    if not ok:
        return {"error": text}
    _hide_meshes(ctx)
    start, end = _span(ctx, "walk")
    frames = metrics.subframes(start, end, step)
    times = [(f - start) / ctx.fps for f in frames]
    readers = {key: metrics.bone_point(ctx.hero, bone, where) for key, (bone, where) in FEET.items()}
    rows = metrics.sample(scene, frames, lambda f: {key: read(f) for key, read in readers.items()})
    path = {key: [row[key] for row in rows] for key in FEET}
    out = {"frames": (start, end), "seconds": times[-1],
           "steps_per_minute": metrics.steps_per_minute(path["heel.L"], path["heel.R"], times),
           "double_support": metrics.double_support(path["heel.L"], path["heel.R"], times)}
    skate, jumps, pops = {}, 0.0, 0.0
    for key, points in path.items():
        skate[key] = metrics.foot_skate(points, times).worst * 1000.0
        pops = max(pops, metrics.pop_score(points, times))
        edges = [t for c in metrics.contacts(points, times) for t in (c.start, c.end)]
        near = [j for t, j in metrics.velocity_jumps(points, times, ctx.fps)
                if any(abs(t - edge) <= 1.0 / ctx.fps for edge in edges)]
        jumps = max([jumps] + near)
    out.update(skate_mm=max(skate.values()), skate_by_point={k: round(v, 2) for k, v in skate.items()},
               contact_jump_cm_per_frame=jumps, pop_score=pops)
    return out


def measure_idle(ctx):
    """Make Idle on a clean character: breaths per minute from the rise and fall of the chest."""
    scene = ctx.scene
    ok, text = press("kyoushvi.make_idle")
    if not ok:
        return {"error": text}
    _hide_meshes(ctx)
    start, end = _span(ctx, "idle")
    frames = list(range(int(start), int(end) + 1))
    chest = metrics.bone_point(ctx.hero, "DEF-spine.003", "head")
    heights = [p[2] for p in metrics.sample(scene, frames, chest)]
    times = [(f - start) / ctx.fps for f in frames]
    return {"breaths_per_minute": metrics.breaths_per_minute(heights, times), "frames": (start, end)}


def _tip(ctx):
    return metrics.bone_point(ctx.hero, "hair.004", "tail")


def _key_torso(ctx, offsets, interpolation="BEZIER"):
    """Key the torso control at {frame: offset along the rig's X in metres}."""
    from mathutils import Vector

    from setup_wizard.kyoushvi import keyops
    torso = ctx.hero.pose.bones["torso"]
    to_local = torso.bone.matrix_local.to_3x3().inverted()
    frames = sorted(offsets)
    local = [to_local @ Vector((offsets[f], 0.0, 0.0)) for f in frames]
    for index in range(3):
        keyops.write(ctx.hero, None, torso.path_from_id("location"), index, frames, [v[index] for v in local],
                     interpolation=interpolation)


def measure_spring_step(ctx, size=0.1, at=1.0):
    """The hair's answer to the body stepping `size` m sideways at `at` seconds: StepResponse numbers."""
    scene = ctx.scene
    start, end = scene.frame_start, scene.frame_end
    step_frame = start + int(round(at * ctx.fps))
    _key_torso(ctx, {start: 0.0, step_frame: size}, interpolation="CONSTANT")
    scene.ky_motion_target = "HAIR"
    # The step's frequency and settle are the solver's (SECONDARY-03): measured on the bake as made, every-frame
    # keys on. Q-06 thins those keys within its own tolerance (q_06_thin measures that); its residual of about
    # 1 mm moves the zero crossings this reads (L-spring merge: 30 fps read 0.0 Hz, 60 fps 3.0 Hz, 1.15 each
    # unthinned).
    if hasattr(scene, "ky_keys_every_frame"):
        scene.ky_keys_every_frame = True
    ok, text = press("kyoushvi.bake_spring")
    if not ok:
        return {"error": text}
    _hide_meshes(ctx)
    frames = list(range(start, end + 1))
    xs = [p[0] for p in metrics.sample(scene, frames, _tip(ctx))]
    times = [(f - start) / ctx.fps for f in frames]
    rest = xs[0]
    try:
        answer = metrics.step_response(times, [x - rest for x in xs], (step_frame - start) / ctx.fps, start=0.0,
                                       final=size)
    except ValueError as error:
        return {"error": "step response: %s" % error}
    return {"frequency": answer.frequency, "overshoot": answer.overshoot, "settle": answer.settle}


def measure_spring_jitter(ctx, amplitude=0.05, hz=0.5):
    """Jitter ratio of the hair tip against its path without the spring, while the body sways smoothly."""
    scene = ctx.scene
    start, end = scene.frame_start, scene.frame_end
    frames = list(range(start, end + 1))
    _key_torso(ctx, {f: amplitude * math.sin(2 * math.pi * hz * (f - start) / ctx.fps) for f in frames})
    _hide_meshes(ctx)
    rigid = metrics.sample(scene, frames, _tip(ctx))
    scene.ky_motion_target = "HAIR"
    ok, text = press("kyoushvi.bake_spring")
    if not ok:
        return {"error": text}
    moved = metrics.sample(scene, frames, _tip(ctx))
    return {"jitter": metrics.jitter_ratio(moved, rigid), "limit": metrics.jitter_limit(0.25, ctx.fps)}


def measure_lipsync(ctx, vocal, lyrics, closures):
    """Lipsync with lyrics on a clean character: how many frames the lips stay closed on each m/b/p."""
    from setup_wizard.kyoushvi import keyops
    scene = ctx.scene
    start = scene.frame_start
    scene.frame_current = start
    scene.ky_lipsync_lyrics = str(lyrics)
    ok, text = press("kyoushvi.lipsync", filepath=str(vocal))
    if not ok:
        return {"error": text}
    head = face_holder(ctx.hero)
    curves = [keyops.find_fcurve(ctx.hero, head + '["kyf_%s"]' % vowel, 0) for vowel in ("A", "I", "U", "E", "O")]
    curves = [c for c in curves if c is not None]
    if not curves:
        return {"error": "no vowel slider was keyed"}
    last = int(round(max(e for _s, e in closures) * ctx.fps)) + 10
    openness = [sum(c.evaluate(start + i) for c in curves) for i in range(last)]
    events = [int(round((s + e) / 2.0 * ctx.fps)) for s, e in closures]
    holds = metrics.mbp_holds(openness, events, threshold=0.1, reach=2)
    return {"holds": holds, "shortest": min(holds) if holds else 0, "events": len(events)}
