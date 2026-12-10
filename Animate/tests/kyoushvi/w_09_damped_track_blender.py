# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-09: the Physics and Damped Tracking buttons (MikuMikuRig's damped tracking, baked; own code) and Limit Distance as
a switch of its own (Kyoushvi, 4 Dec 2026: "disini buat 2 tombol ... physics dan damped tracking", "damped tracking nya
ini pakai punya MMR lho", "ditambahkan opsi limit distance, jadi ada opsi kapan aku harus memilih limit distance saja").

1. Damped Tracking's numbers: Tracking Softness is MMR's influence at 30 fps and keeps the lag at any rate; the
   pre-roll; one Damped Track turn.
2. What a part and its record hold: Limit Distance as Body unless given (a bake before W-09), noted only when it
   differs from Body; a Damped Tracking record holds its method, softness and Limit Distance only, and after Physics
   also that and the Physics settings.
3. Limit Distance on its own: Animate Spring's pairs, PMX physics with Body off, the face keeper.
4. Damped Tracking on a synthetic chain: the hair is its animation while the body stands; it lags while the head
   turns (MMR) and comes back; further down the chain it lags more; the same lag at 24, 30 and 60 fps; a walk: it
   trails when the body starts all at once, a steady walk does not drag it (Yvonne's bangs in her face on Walk
   Forward), it swings forward when the body stops all at once and comes back; speeding up from standing (Make Walk
   Forward's first second) does not drag it; Softness 0 is the animation; two bakes alike; a bake of part of the
   frames carries on from the frames before it; after a cut into the first frame (Make Walk's lead-in) it starts on
   the animation and a walk cycle from there does not drag it; the face keeper is asked when Limit Distance is on, the
   bones under a bone it turns follow, the tracking is not fed back, a kept turn is held when nothing clears it and
   fades after.
   Round 2 (Kyoushvi: "Gunakan mmr setelah physics"): the tracking on a Physics result: Softness 0 is that result,
   the first frame too; a bone Physics swings steadily lags it as in MMR; a bone Physics left alone is not written;
   through engine_steps, Physics then the tracking.
5. The buttons, the panel and the records with After Physics off (round 1): Physics and Damped Tracking, Limit Distance
   under Body and Objects, Tracking Softness in More, the button the result was made with lights up, a re-bake after
   Motion stays Damped Tracking, Clear takes it away, the Physics button still bakes the spring.
6. After Physics on (the default): the Damped Tracking button bakes Physics and then the tracking, notes it, Feel
   lights it, the re-bake after Motion does both, the checkbox sits under Tracking Softness.
7. W-10 (Kyoushvi: "aku ingin dibuat lebih sempurna lagi hasilnya"): the synthetic chain has 4 bones, the chain
   Tracking Softness is MMR's influence on; a chain of any bone count lags at its tip as a 4-bone chain (head turning
   and nodding, within 20 %; the same at 24, 30 and 60 fps); After Physics leaves tails and clothes as Physics made
   them (Damped Tracking alone still tracks them); the hair does not go before the body speeding up from standing, nor
   fall back before it slows down to a stop, and swings on as it stops.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/w_09_damped_track_blender.py
"""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
RESULTS = []
Y = Vector((0.0, 1.0, 0.0))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def finish():
    failed = [name for name, ok in RESULTS if not ok]
    print("W-09: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
    if failed:
        raise SystemExit(1)
    print("ALL PASS")


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import (  # noqa: E402
    animate_sections, jobs, keyops, pmx_physics, results, rig_settings, secondary,
)
from setup_wizard.kyoushvi import sway_spring as motion  # noqa: E402

try:
    from setup_wizard.kyoushvi import damped_track  # noqa: E402
except ImportError as missing:   # before W-09
    check("the Damped Tracking module is there", False, missing)
    finish()
from qa import invariants  # noqa: E402
from qa import x_03_sidebar as sidebar  # noqa: E402

scene = bpy.context.scene
ICONS = animate_sections.ICONS
HAIR = motion.PRESETS["HAIR"]

# ---- 1. Damped Tracking's numbers ----
share, preroll = damped_track.share, damped_track.preroll
check("share: Tracking Softness is MMR's influence at 30 fps; more at a higher rate, less at a lower; 0 and 1 stay",
      abs(share(0.4, 30) - 0.4) < 1e-12 and share(0.4, 24) < 0.4 < share(0.4, 60)
      and share(0.0, 60) == 0.0 and share(1.0, 24) == 1.0, [round(share(0.4, fps), 4) for fps in (24, 30, 60)])
# a bone turning steadily lags share / (1 - share) times its turn per frame: the same in degrees at any rate
lags = [share(0.7, fps) / (1.0 - share(0.7, fps)) / fps for fps in (12, 24, 25, 30, 50, 60, 120)]
check("share: a steady turn lags the same in degrees at any frame rate", max(lags) - min(lags) < 1e-12, lags)
check("pre-roll: until a bone remembers less than 0.1 % of its turn, at most 2 s; none with nothing to remember",
      preroll([0.4], 30) == 8 and 0.4 ** 8 < damped_track.SETTLED <= 0.4 ** 7 and preroll([0.2, 0.4], 30) == 8
      and preroll([1.0], 30) == 60 and preroll([0.999], 60) == 120 and preroll([], 30) == 0
      and preroll([0.0], 30) == 0, [preroll([0.4], 30), preroll([1.0], 30), preroll([0.999], 60)])
aim = Vector((1.0, 0.0, 0.0))
whole, whole_angle = damped_track.tracked(Quaternion(), Vector(), aim, 1.0)
half, half_angle = damped_track.tracked(Quaternion(), Vector(), aim, 0.5)
kept, no_angle = damped_track.tracked(Quaternion(), Vector(), Vector(), 0.7)
check("one turn as a Damped Track: all of it aims the bone at the goal, half turns half way, a goal on the head none",
      (whole @ Y - aim).length < 1e-6 and abs(math.degrees(whole_angle) - 90.0) < 1e-4
      and abs(math.degrees((half @ Y).angle(Y)) - 45.0) < 1e-4 and abs(math.degrees(half_angle) - 45.0) < 1e-4
      and no_angle == 0.0 and kept == Quaternion(),
      (tuple(round(value, 4) for value in whole @ Y), math.degrees(whole_angle), math.degrees(half_angle)))

# ---- 2. what a part and its record hold ----
plain = motion.Part("HAIR", HAIR, 1, 10)
with_body = motion.Part("HAIR", HAIR, 1, 10, True)
alone = motion.Part("HAIR", HAIR, 1, 10, False, limit=True)
loose = motion.Part("HAIR", HAIR, 1, 10, method="DAMPED", softness=1.7)
try:
    motion.Part("HAIR", HAIR, 1, 10, method="SPRING")
except ValueError:
    refused = True
else:
    refused = False
check("a part: Physics at Tracking Softness 0.4 unless given; Limit Distance as Body unless given (a bake before W-09)",
      (plain.method, plain.softness, plain.limit, with_body.limit, alone.limit, alone.collide)
      == ("PHYSICS", 0.4, False, True, True, False) and motion.METHODS == ("PHYSICS", "DAMPED"),
      (plain.method, plain.softness, plain.limit, with_body.limit, alone.limit))
check("a part: Tracking Softness is kept within 0-1; a method other than Physics or Damped Tracking is refused",
      (loose.method, loose.softness) == ("DAMPED", 1.0) and refused, (loose.method, loose.softness, refused))

SPRING_PROPS = ("ky_spring_softness", "ky_spring_limit", "ky_spring_collide", "ky_spring_collide_scene",
                "ky_spring_preset_hair", "ky_spring_preset")
AFTER_PHYSICS = "ky_spring_after_physics"   # W-09 round 2: Damped Tracking on the Physics result


def defaults():
    """The panel's spring settings back as they were (not the method: the two buttons set it, per character; not
    After Physics: each part below sets it)."""
    for prop in SPRING_PROPS:
        scene.property_unset(prop)


def after_physics(on):
    """Set After Physics; False when it is not there (before round 2)."""
    if not hasattr(scene, AFTER_PHYSICS):
        return False
    setattr(scene, AFTER_PHYSICS, on)
    return True


scene.ky_spring_method, scene.ky_spring_collide, scene.ky_spring_limit = "PHYSICS", True, True
as_body = results._spring_part(scene, "HAIR")
scene.ky_spring_collide = False
limit_only = results._spring_part(scene, "HAIR")
scene.ky_spring_method, scene.ky_spring_softness = "DAMPED", 0.55
after_physics(False)
damped = results._spring_part(scene, "HAIR")
scene.ky_spring_preset_hair, scene.ky_spring_collide, scene.ky_spring_collide_scene = "SOFT", True, False
damped_after = results._spring_part(scene, "HAIR")
had_after = after_physics(True)
on_physics = results._spring_part(scene, "HAIR")
defaults()
after_physics(True)
scene.property_unset("ky_spring_method")
check("record: Limit Distance is noted only when it is not as Body (an older result does not light Update)",
      "limit" not in as_body and as_body.get("collide") is True
      and (limit_only.get("collide"), limit_only.get("limit")) == (False, True), (as_body, limit_only))
check("record: Damped Tracking alone notes its method, softness and Limit Distance; Feel, Body and Objects do not "
      "change it", damped == damped_after and set(damped) == {"method", "softness", "limit"}
      and damped["method"] == "DAMPED" and abs(damped["softness"] - 0.55) < 1e-6 and damped["limit"] is True,
      (damped, damped_after))
check("record: Damped Tracking after Physics notes that too, with the Physics settings it was made with",
      had_after and abs(on_physics.get("softness", 0.0) - 0.55) < 1e-6
      and {key: value for key, value in on_physics.items() if key != "softness"}
      == {"method": "DAMPED", "limit": True, "physics": True, "preset": "SOFT", "collide": True, "objects": False},
      on_physics)
seeded = results.scene_values(scene, results.SPRING, {"HAIR": {"settings": {"method": "DAMPED", "softness": 0.25,
                                                                             "limit": False}}})
seeded_after = results.scene_values(scene, results.SPRING, {"HAIR": {"settings": {
    "method": "DAMPED", "softness": 0.25, "limit": False, "physics": True, "preset": "SOFT", "collide": False}}})
older = results.scene_values(scene, results.SPRING, {"HAIR": {"settings": {"preset": "SOFT", "collide": False}}})
newer = results.scene_values(scene, results.SPRING, {"HAIR": {"settings": {"preset": "SOFT", "collide": False,
                                                                            "limit": True}}})
check("a character's panel comes back from a Damped Tracking record: the method, its softness, Limit Distance, "
      "After Physics off", seeded == {"ky_spring_method": "DAMPED", "ky_spring_softness": 0.25,
                                      "ky_spring_limit": False, AFTER_PHYSICS: False}, seeded)
check("... from a Damped Tracking after Physics record: After Physics on, and its Feel, Body and Objects",
      seeded_after == {"ky_spring_method": "DAMPED", "ky_spring_softness": 0.25, "ky_spring_limit": False,
                       AFTER_PHYSICS: True, "ky_spring_preset_hair": "SOFT", "ky_spring_collide": False,
                       "ky_spring_collide_scene": True}, seeded_after)
check("... and from a Physics record: Limit Distance as noted, or as Body in a record from before W-09",
      (older.get("ky_spring_method"), older.get("ky_spring_limit"), newer.get("ky_spring_limit"))
      == ("PHYSICS", False, True), (older, newer))
check("Limit Distance, Tracking Softness, After Physics and the method are kept per character (rig_settings)",
      {"ky_spring_limit", "ky_spring_softness", "ky_spring_method", AFTER_PHYSICS}
      <= {entry[1] for entry in rig_settings.DEFAULTS})
check("After Physics is on unless turned off", hasattr(scene, AFTER_PHYSICS)
      and scene.bl_rna.properties[AFTER_PHYSICS].default is True)


# ---- 3. Limit Distance on its own, in each engine ----
def armature(name, bones):
    """An armature object with `bones` [(name, head, tail, parent or None, connected)], in the scene, active."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    for bone_name, head, tail, parent, connected in bones:
        bone = edit.new(bone_name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = edit[parent]
            bone.use_connect = connected
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
limit_rig = armature("LimitRig", [
    ("DEF-spine.001", (0, 0, 1.0), (0, 0, 1.4), None, False),
    ("hair_01", (0, 0.07, 1.45), (0, 0.08, 1.25), "DEF-spine.001", False),    # its tip 8 cm behind the spine
    ("hair_mid", (0, 0.28, 1.45), (0, 0.30, 1.25), "DEF-spine.001", False),   # 30 cm: in reach, not near
    ("cloth_01", (0, -0.07, 1.25), (0, -0.08, 1.05), "DEF-spine.001", False)])
hair_chain, mid_chain, cloth_chain = ([limit_rig.pose.bones[name]] for name in ("hair_01", "hair_mid", "cloth_01"))
found, colliders, rest_tip = [hair_chain, mid_chain, cloth_chain], [("DEF-spine.001", 0.06)], 0.08
capsule, floor = min(0.06 + motion._MARGIN, rest_tip * 0.98), motion.LIMIT_SHARE * rest_tip
only = motion._pairs(limit_rig, found, colliders, limited=[hair_chain, mid_chain], only_limited=True)
both = motion._pairs(limit_rig, found, colliders, limited=[hair_chain, mid_chain])
plain_pairs = motion._pairs(limit_rig, found, colliders)


def keeps(pairs, name):
    return dict(pairs.get(name) or []).get("DEF-spine.001")


check("Animate Spring, Body off + Limit Distance on: only hair resting near the body keeps its rest gap, no capsule",
      (keeps(only, "hair_01") or 0.0) >= floor - 1e-6 and keeps(only, "hair_mid") is None
      and keeps(only, "cloth_01") is None, only)
check("Animate Spring, Body on + Limit Distance on: the floor near the body, the plain capsule elsewhere (W-08)",
      (keeps(both, "hair_01") or 0.0) >= floor - 1e-6 and abs((keeps(both, "hair_mid") or 0.0)
                                                             - (0.06 + motion._MARGIN)) < 1e-6
      and abs((keeps(both, "cloth_01") or 0.0) - capsule) < 1e-6, both)
check("Animate Spring, Body on + Limit Distance off: the plain capsule only, no floor",
      abs((keeps(plain_pairs, "hair_01") or 0.0) - capsule) < 1e-6 and capsule < floor, plain_pairs)


def mask(*groups):
    return tuple(index in groups for index in range(16))


bodies = [(False, 0, mask()), (True, 4, mask(0, 4)), (True, 4, mask(0, 4))]   # the body, two hair bodies
near = [(0, 1), (1, 2), (0, 2)]
apart_with = pmx_physics.plan_apart(bodies, near)
apart_without = pmx_physics.plan_apart(bodies, near, body=False)
check("PMX physics, Body on: the body and the hair masked from it get non-collision constraints (MMR)",
      apart_with == [(0, 1), (1, 2), (0, 2)], apart_with)
check("PMX physics, Body off: no pair with the body is needed (it touches no hair)", apart_without == [(1, 2)],
      apart_without)


class FakeBody:
    """What Build._collisions reads of a PMX rigid body object (MMD Tools' mmd_rigid, Blender's rigid_body)."""

    def __init__(self, group, groups, at):
        self.mmd_rigid = SimpleNamespace(collision_group_number=group, collision_group_mask=mask(*groups))
        self.matrix_world = Matrix.Translation(at)
        self.bound_box = [(-0.03,) * 3] * 6 + [(0.03,) * 3] * 2
        self.rigid_body = SimpleNamespace(linear_damping=0.5, angular_damping=0.5)


def collision_slots(body):
    """The collision collections each fake PMX body gets from Build._collisions (no MMD Tools needed), and the pairs
    it keeps apart."""
    build = pmx_physics.Build.__new__(pmx_physics.Build)
    objects = [FakeBody(0, (), (0, 0, 0)), FakeBody(4, (0, 4), (0, 0, 0.03)), FakeBody(4, (0, 4), (0, 0, 0.5))]
    apart = []
    build.body, build.report = body, {}
    build.bodies = [(obj, None, dynamic, None) for obj, dynamic in zip(objects, (False, True, True))]
    build._apart = lambda _objects, pairs: apart.extend(pairs)
    build._collisions([])
    return [[index for index, on in enumerate(obj.rigid_body.collision_collections) if on] for obj in objects], apart


slots_on, kept_on = collision_slots(True)
slots_off, kept_off = collision_slots(False)
check("PMX physics, Body on: every body in one collision collection (MMR), the body and the hair near it kept apart",
      slots_on == [[0], [0], [0]] and (0, 1) in kept_on, (slots_on, kept_on))
check("PMX physics, Body off: the body in a collision collection of its own, no constraint with it",
      slots_off == [[1], [0], [0]] and not any(0 in pair for pair in kept_off), (slots_off, kept_off))


def sphere(centre, radius, rings=16, segments=32):
    verts = [centre + radius * Vector((math.sin(math.pi * i / rings) * math.cos(2 * math.pi * j / segments),
                                       math.sin(math.pi * i / rings) * math.sin(2 * math.pi * j / segments),
                                       math.cos(math.pi * i / rings)))
             for i in range(1, rings) for j in range(segments)]
    top, bottom, last = len(verts), len(verts) + 1, (rings - 2) * segments
    verts += [centre + Vector((0.0, 0.0, radius)), centre - Vector((0.0, 0.0, radius))]
    faces = [(i * segments + j, i * segments + (j + 1) % segments, (i + 1) * segments + (j + 1) % segments,
              (i + 1) * segments + j) for i in range(rings - 2) for j in range(segments)]
    faces += [(top, (j + 1) % segments, j) for j in range(segments)]
    faces += [(bottom, last + j, last + (j + 1) % segments) for j in range(segments)]
    return [tuple(v) for v in verts], faces


# a PMX head (as W-08 2c): the face hangs on a helper bone under the head, the hair cap on the head, a bang in front
head_rig = armature("PMXHeadRig", [
    ("DEF-spine.004", (0.0, 0.0, 1.35), (0.0, 0.0, 1.45), None, False),
    ("DEF-spine.006", (0.0, 0.0, 1.45), (0.0, 0.0, 1.70), "DEF-spine.004", False),
    ("head_up_jnt", (0.0, -0.05, 1.55), (0.0, -0.05, 1.60), "DEF-spine.006", False),
    ("bang_02", (0.0, -0.115, 1.64), (0.0, -0.125, 1.52), "DEF-spine.006", False)])


def head_part(name, keep_face, group, radius, middle, rings=16, segments=32):
    points, polygons = sphere(Vector(middle), radius, rings, segments)
    polygons = [f for f in polygons if all(keep_face(Vector(points[i])) for i in f)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], polygons)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.vertex_groups.new(name=group).add(list(range(len(points))), 1.0, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = head_rig
    obj.shape_key_add(name="Basis")
    obj.shape_key_add(name="Smile").data[0].co.z += 0.002
    return obj


head_part("PMXFace", lambda v: v.y <= 1e-6, "head_up_jnt", 0.10, (0.0, 0.0, 1.55))
head_part("PMXHair", lambda v: v.y >= 0.0 or v.z >= 1.64, "DEF-spine.006", 0.12, (0.0, 0.01, 1.57), 24, 48)
bpy.context.view_layer.update()
bang = head_rig.pose.bones["bang_02"]


def face_keeper(collide, limit):
    part = SimpleNamespace(name="HAIR", collide=collide, limit=limit, chains=[[bang]], bones=[bang])
    return pmx_physics._Keep(scene, head_rig, SimpleNamespace(parts=[part]), {"bang_02"})


body_keep, limit_keep = face_keeper(True, False), face_keeper(False, True)
check("the face keeper goes with Limit Distance, not Body: Body alone keeps nothing, Limit Distance alone the bang",
      not body_keep and bool(limit_keep) and set(limit_keep.shells[0][1]) == {"bang_02"},
      ([sorted(needs) for _shell, needs in body_keep.shells], [sorted(needs) for _shell, needs in limit_keep.shells]))

# ---- 4. Damped Tracking on a synthetic chain ----
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
NAMES = ["hair.%d" % n for n in range(4)]   # W-10: 4 bones, the chain Tracking Softness is MMR's influence on
rig = armature("TrackerRig", [("torso", (0, 0, 1.0), (0, 0.2, 1.0), None, False),
                              ("head", (0, 0, 1.5), (0, 0.2, 1.5), "torso", False)]
               + [(name, (0, 0.1, 1.5 - 0.2 * n), (0, 0.1, 1.3 - 0.2 * n), "head" if n == 0 else NAMES[n - 1], n > 0)
                  for n, name in enumerate(NAMES)])
rig["gacha_game"] = "WUTHERING_WAVES"   # a character Animate set up: the buttons work on it
rig["gacha_character"] = "Tracker"
strands = rig.data.collections.new("Hair")
for name in NAMES:
    strands.assign(rig.data.bones[name])
REST = rig.data.bones["hair.0"].matrix_local.to_quaternion()   # every hair bone hangs straight down at rest
DOWN = REST @ Y
SPEED, STILL, MOVING, AFTER = 0.3, 0.5, 2.0, 2.5   # m/s along +X; seconds standing, walking, standing again
TURN = 90.0     # degrees a second the head turns about its own head (Z): the hair's root, 0.1 m off, goes round
WINDOW = round(getattr(damped_track, "ANCHOR_SECONDS", 1.0) * 30)   # frames of the anchor's mean move at 30 fps
HALF = WINDOW // 2   # the mean move is centred on the frame: it sees this far ahead


def moving(fps, torso_at, head_at):
    """Key the torso's place and the head's turn on every frame at `fps`: still for STILL s, moving for MOVING s (the
    seconds since it started go to `torso_at` and `head_at`), then still for AFTER s. Returns (first frame, frame it
    starts, frame it stops, last frame)."""
    scene.render.fps, scene.render.fps_base = fps, 1.0
    rig.animation_data_clear()
    torso, head = rig.pose.bones["torso"], rig.pose.bones["head"]
    head.rotation_mode = "QUATERNION"
    first = 1
    starts, stops = first + round(STILL * fps), first + round((STILL + MOVING) * fps)
    last = stops + round(AFTER * fps)
    for frame in range(first, last + 1):
        seconds = (min(max(frame, starts), stops) - starts) / fps
        torso.location = torso_at(seconds)
        head.rotation_quaternion = head_at(seconds)
        torso.keyframe_insert("location", frame=frame)
        head.keyframe_insert("rotation_quaternion", frame=frame)
    scene.frame_start, scene.frame_end = first, last
    return first, starts, stops, last


def walk(fps):
    """The torso walks SPEED m/s along +X (a steady speed: a key on every frame); the head does not turn."""
    return moving(fps, lambda seconds: (SPEED * seconds, 0.0, 0.0), lambda _seconds: Quaternion())


def turn_head(fps):
    """The head turns TURN degrees a second about its own head; the torso stays put."""
    return moving(fps, lambda _seconds: (0.0, 0.0, 0.0),
                  lambda seconds: Quaternion((0.0, 0.0, 1.0), math.radians(TURN * seconds)))


def speed_up(fps):
    """The torso speeds up from standing to SPEED m/s over its first second (as Make Walk Forward does), then walks on
    steadily until it stops; the head does not turn."""
    return moving(fps, lambda seconds: (SPEED * seconds * seconds / 2.0 if seconds < 1.0 else SPEED * (seconds - 0.5),
                                        0.0, 0.0), lambda _seconds: Quaternion())


def bake(softness, start=None, limit=False):
    part = motion.Part("HAIR", HAIR, scene.frame_start if start is None else start, scene.frame_end, limit=limit,
                       method="DAMPED", softness=softness)
    return jobs.run_sync(damped_track.damped_steps(scene, rig, [part]))


def turns(sim, name="hair.0"):
    """{frame: the bone's quaternion} of a bake."""
    return {int(frame): quat for frame, quat in sim.samples[name]}


def lag(quat):
    """Degrees the bone points away from its animation (no rotation keys: the animation is its rest direction)."""
    return math.degrees((quat @ Y).angle(Y))


def tip_x(quat):
    """Where hair.0's tip points along X (the walk's way): below 0 it trails, above 0 it leads."""
    return (REST @ quat @ Y).x


def chain_lag(sim, frame):
    """Degrees the end of the chain points away from straight down."""
    end = REST.copy()
    for name in NAMES:
        end = end @ turns(sim, name)[frame]
    return math.degrees((end @ Y).angle(DOWN))


# MMR's damped tracking: the head turns about its own head (the hair's anchor stays put, nothing is taken out)
first, starts, stops, last = turn_head(30)
spun = bake(0.7)
spun0 = turns(spun)
mid = starts + 45   # 1.5 s into the turn: a steady lag
LENGTH = rig.data.bones["hair.0"].length
expected = 0.7 / 0.3 * math.degrees(math.atan2(0.1 * math.radians(TURN) / 30, LENGTH))
check("Damped Tracking: while the body stands the hair is its animation (the first frame too)",
      min(spun0) == first and max(lag(spun0[frame]) for frame in range(first, starts + 1)) < 1e-4,
      [round(lag(spun0[frame]), 6) for frame in (first, starts)])
check("Damped Tracking (MMR): while the head turns the hair lags behind by softness / (1 - softness) x its move a "
      "frame", abs(lag(spun0[mid]) - expected) < 0.1 * expected, (round(lag(spun0[mid]), 3), round(expected, 3)))
check("Damped Tracking: when the head stops the hair comes back to its animation, without swinging past it",
      lag(spun0[stops + 30]) < 0.05 and lag(spun0[stops + 2]) > lag(spun0[stops + 10]) > lag(spun0[stops + 30]),
      [round(lag(spun0[frame]), 4) for frame in (stops, stops + 2, stops + 10, stops + 30)])
check("Damped Tracking: further down the chain the hair lags more (follow-through)",
      chain_lag(spun, mid) > lag(spun0[mid]) + 1.0, (round(chain_lag(spun, mid), 2), round(lag(spun0[mid]), 2)))
lag_at = {}
for fps in (24, 30, 60):
    _first, fps_starts, _stops, _last = turn_head(fps)
    lag_at[fps] = lag(turns(bake(0.7))[fps_starts + round(1.5 * fps)])
print("METRIC w09 lag_deg=%s" % {fps: round(value, 3) for fps, value in lag_at.items()}, flush=True)
check("the same lag at 24, 30 and 60 fps (Tracking Softness means the same at any frame rate)",
      max(lag_at.values()) / min(lag_at.values()) - 1.0 < 0.10, lag_at)

# a walk: the anchor (the head) moves with the body; a steady move is taken out, starting and stopping are not
first, starts, stops, last = walk(30)
sim = bake(0.7)
hair0 = turns(sim)
early, steady = starts + 5, starts + HALF + 20   # steady: the mean move is the walk's, and stays so until stops - HALF
moved = 0.7 / 0.3 * math.degrees(math.atan2(SPEED / 30, LENGTH))   # MMR's lag for the walk's move a frame
check("Damped Tracking: when the body starts walking all at once the hair trails behind",
      tip_x(hair0[early]) < 0.0 and lag(hair0[early]) > 0.2 * moved, (round(lag(hair0[early]), 3), round(moved, 3)))
check("W-09 Yvonne: a steady walk does not drag the hair back (MMR aims at last frame's tail where it was: on Walk "
      "Forward Yvonne's bangs went up to 9.9 cm into her face, on every frame)",
      lag(hair0[steady]) < 0.01 and max(lag(hair0[frame]) for frame in range(steady, stops - HALF)) < 0.01,
      (round(lag(hair0[steady]), 4), round(moved, 3)))
check("Damped Tracking: when the body stops all at once the hair swings forward, then comes back to its animation",
      tip_x(hair0[stops + 5]) > 0.0 and lag(hair0[stops + 5]) > 0.2 * moved
      and max(lag(hair0[frame]) for frame in range(stops + WINDOW + 20, last + 1)) < 0.01,
      [round(tip_x(hair0[frame]), 4) for frame in (stops, stops + 5, stops + WINDOW + 20, last)])
check("the bake's report: the bones, the share; standing before the first frame: no pre-roll (nothing to carry on)",
      sim.report.get("baked_bones") == len(NAMES) and sim.report.get("held") is True and sim.report.get("preroll") == 0
      and sim.report.get("share") == [0.7], sim.report)
still = bake(0.0)
check("Tracking Softness 0: exactly the animation",
      max(lag(quat) for name in NAMES for _frame, quat in still.samples[name]) < 1e-6)
again = bake(0.7)
check("two bakes are alike (the live constraint hangs on the frames shown before; the bake does not)",
      all(np.array_equal(sim.sample_arrays[name][1], again.sample_arrays[name][1]) for name in NAMES))
cut = stops + 5   # swinging forward: the walk's last second is in it
part = bake(0.7, start=cut)
part0 = turns(part)
worst = max(math.degrees((part0[frame] @ Y).angle(hair0[frame] @ Y)) for frame in part0)
check("a bake of part of the frames carries on from the frames before it (pre-roll until the tracking settles; the "
      "anchor's mean move is the animation's): as the whole bake there",
      min(part0) == cut and worst < 0.05 and lag(part0[cut]) > 1.0 and part.report.get("held") is False
      and part.report.get("preroll") == preroll([0.7], 30) == 20 and part.report.get("window") == WINDOW,
      (min(part0), round(worst, 5), round(lag(part0[cut]), 3), part.report.get("preroll"), part.report.get("window")))
first, starts, stops, last = speed_up(30)
ramp0 = turns(bake(0.7))
ramp_most = max(lag(ramp0[frame]) for frame in range(first, stops - HALF))   # before it stops all at once
check("W-09 Yvonne: speeding up from standing (Make Walk Forward's first second) does not drag the hair back (a mean "
      "move over the second before only: her bangs and locks went back 10 cm on average, 29 cm at most)",
      ramp_most < 0.25 * moved, (round(ramp_most, 4), round(moved, 3)))


def walk_from_cut(fps):
    """Make Walk's way: the pose it started from keyed on the frame before (the torso 0.2 m back, the head turned 20
    degrees), then a walk cycle walking SPEED m/s from its first frame on. Returns (first frame, last frame)."""
    scene.render.fps, scene.render.fps_base = fps, 1.0
    rig.animation_data_clear()
    torso, head = rig.pose.bones["torso"], rig.pose.bones["head"]
    head.rotation_mode = "QUATERNION"
    first, last = 1, 1 + round(2.0 * fps)
    for frame in range(first - 1, last + 1):
        torso.location = (-0.2, 0.0, 0.0) if frame < first else (SPEED * (frame - first) / fps, 0.0, 0.0)
        head.rotation_quaternion = (Quaternion((0.0, 0.0, 1.0), math.radians(20.0)) if frame < first
                                    else Quaternion())
        torso.keyframe_insert("location", frame=frame)
        head.keyframe_insert("rotation_quaternion", frame=frame)
    scene.frame_start, scene.frame_end = first, last
    return first, last


cut_first, cut_last = walk_from_cut(30)
from_cut = bake(0.7)
cut0 = turns(from_cut)
check("W-09 Yvonne: after a cut into the first frame (Make Walk's lead-in) the hair starts on the first frame's "
      "animation and a walk cycle that walks from it is not dragged (bangs swung 52-57 degrees in the first frames)",
      from_cut.report.get("held") is True and lag(cut0[cut_first]) < 1e-4
      and max(lag(cut0[frame]) for frame in range(cut_first, cut_last + 1)) < 0.05 * moved,
      (from_cut.report.get("held"), round(max(lag(cut0[frame]) for frame in range(cut_first, cut_last + 1)), 4),
       round(moved, 3)))
first, starts, stops, last = walk(30)


class Stub:
    """A face keeper that turns hair.0 by 10 degrees (and nothing else), and notes what it was asked."""

    def __init__(self):
        self.asked = []

    def turn(self, name, _matrix, _length):
        self.asked.append(name)
        return Quaternion((1.0, 0.0, 0.0), math.radians(10.0)) if name == "hair.0" else None


stub = Stub()
tracker = damped_track._Tracker(rig, damped_track.DampedSim(scene, rig, [
    motion.Part("HAIR", HAIR, first, last, method="DAMPED")]), 30.0, keep=stub)
jobs.run_sync(tracker.follow(scene, first, first))   # the anchors' path: the mean move around the frame
scene.frame_set(first)
read = tracker.read(first)
pushed = Quaternion(read["hair.0"])
check("Limit Distance turns the bone the keeper names about its head; the bones under it follow, not turned again",
      abs(lag(pushed) - 10.0) < 1e-4 and lag(Quaternion(read["hair.1"])) < 1e-6 and stub.asked == NAMES
      and ((REST @ pushed @ Y) - (Quaternion((1.0, 0.0, 0.0), math.radians(10.0)) @ DOWN)).length < 1e-6,
      (round(lag(pushed), 4), stub.asked))


class Once:
    """A face keeper that turns hair.0 by 10 degrees on frame `at` only, gives up on it (no turn clears it) on the
    frame after, and finds it clear from then on."""

    def __init__(self, at):
        self.at = at

    def turn(self, name, _matrix, _length):
        if name == "hair.0" and bpy.context.scene.frame_current == self.at:
            return Quaternion((1.0, 0.0, 0.0), math.radians(10.0))
        return None

    def clear(self, name, _matrix, _length):
        return not (name == "hair.0" and bpy.context.scene.frame_current == self.at + 1)


def tracked_frames(keep, frames):
    tracker = damped_track._Tracker(rig, damped_track.DampedSim(scene, rig, [
        motion.Part("HAIR", HAIR, first, last, method="DAMPED")]), 30.0, keep=keep)
    jobs.run_sync(tracker.follow(scene, frames[0], frames[-1]))
    out = {}
    for frame in frames:
        scene.frame_set(frame)
        out[frame] = {name: Quaternion(value) for name, value in tracker.read(frame).items()}
    return out


at = starts + 10   # the torso is moving: the hair lags
plain = tracked_frames(None, range(first, at + 7))
once = tracked_frames(Once(at), range(first, at + 7))
FADE = math.exp(-1.0 / (getattr(damped_track, "FADE_SECONDS", 0.25) * 30.0))   # what a kept turn keeps a frame


def apart(frame, name):
    return math.degrees((once[frame][name] @ plain[frame][name].inverted()).angle)


check("W-09 Yvonne: Limit Distance turns only what is written; the tracking carries on from its own last frame "
      "(a kept turn fed back made side locks jump 30-40 degrees on and off)",
      abs(apart(at, "hair.0") - 10.0) < 1e-3
      and max(apart(frame, name) for frame in range(at, at + 7) for name in NAMES[1:]) < 1e-4,
      [(frame, [round(apart(frame, name), 5) for name in NAMES]) for frame in (at, at + 1, at + 2)])
check("... a bone the keeper gives up on keeps its last turn, not jumping back into the face",
      abs(apart(at + 1, "hair.0") - 10.0) < 1e-3, [round(apart(at + 1, name), 5) for name in NAMES])
check("... once clear, the kept turn fades (FADE_SECONDS), not dropped at once (a lock the face let go jumped back)",
      all(abs(apart(at + 1 + k, "hair.0") - 10.0 * FADE ** k) < 1e-3 for k in range(1, 6)),
      [round(apart(frame, "hair.0"), 4) for frame in range(at, at + 7)])
keepers = []


class FakeKeep:
    def __init__(self, _scene, _rig, _sim, names):
        keepers.append(self)
        self.names, self.asked = set(names), 0
        self.shells, self.turned, self.most = [(None, dict.fromkeys(names))], 0, 0.0

    def turn(self, _name, _matrix, _length):
        self.asked += 1


real_keep = pmx_physics._Keep
pmx_physics._Keep = FakeKeep
try:
    bake(0.4, limit=False)
    without_limit = len(keepers)
    bake(0.4, limit=True)
    limited = bake(0.4, start=cut, limit=True)
finally:
    pmx_physics._Keep = real_keep
check("Damped Tracking asks the face keeper only with Limit Distance on: for its own bones, every frame",
      without_limit == 0 and len(keepers) == 2 and keepers[0].names == set(NAMES)
      and keepers[0].asked == len(NAMES) * (last - first + 1)
      and keepers[1].asked == len(NAMES) * (last - cut + 1 + limited.report.get("preroll", 0)),
      [(keeper.names, keeper.asked) for keeper in keepers])
check("... and with it on the pre-roll also lets a kept turn fade (the anchor's second, then the slower of the two)",
      limited.report.get("preroll") == preroll([0.4, FADE], 30), limited.report.get("preroll"))

# ---- 4, round 2. Damped Tracking after Physics (Kyoushvi: "Gunakan mmr setelah physics") ----
class Base:
    """A finished Physics bake as the tracking reads it: sample_arrays {bone: (frames, quaternions)}."""

    def __init__(self, rows):
        self.sample_arrays = {}
        for name, by_frame in rows.items():
            frames = sorted(by_frame)
            self.sample_arrays[name] = (np.array(frames, dtype=float),
                                        np.array([tuple(by_frame[frame]) for frame in frames], dtype=float))


def on_base(softness, base):
    """Damped Tracking on `base` (After Physics), or None before round 2."""
    try:
        part = motion.Part("HAIR", HAIR, scene.frame_start, scene.frame_end, limit=False, method="DAMPED",
                           softness=softness, on_physics=True)
        return jobs.run_sync(damped_track.damped_steps(scene, rig, [part], base=base))
    except TypeError as error:
        print("before round 2:", error)
        return None


def angle(a, b):
    return math.degrees(a.rotation_difference(b).angle)


RATE, OFF = 1.0, 20.0   # degrees a frame hair.0 swings in the Physics bake while the body stands; where it starts
first, starts, stops, last = moving(30, lambda _seconds: (0.0, 0.0, 0.0), lambda _seconds: Quaternion())
swing = {frame: Quaternion((1.0, 0.0, 0.0), math.radians(OFF + RATE * (min(max(frame, starts), stops) - starts)))
         for frame in range(first, last + 1)}
base = Base({"hair.0": swing, "hair.1": {frame: Quaternion() for frame in range(first, last + 1)}})   # hair.2-3: none
exact, soft = on_base(0.0, base), on_base(0.7, base)
check("After Physics: at Softness 0 the hair is the Physics result, frame by frame; a bone Physics left is not written",
      exact is not None and "hair.2" not in exact.sample_arrays
      and max(angle(turns(exact)[frame], swing[frame]) for frame in swing) < 1e-3
      and max(angle(turns(exact, "hair.1")[frame], Quaternion()) for frame in swing) < 1e-3,
      None if exact is None else sorted(exact.sample_arrays))
steady = starts + 30
expected_after = 0.7 / 0.3 * RATE
check("After Physics: the first frame is the Physics result (no pre-roll on the animation); a bone Physics swings "
      "steadily lags it by softness / (1 - softness) x its swing a frame (MMR)",
      soft is not None and min(turns(soft)) == first and angle(turns(soft)[first], swing[first]) < 1e-3
      and abs(angle(turns(soft)[steady], swing[steady]) - expected_after) < 0.05 * expected_after
      and "hair.2" not in soft.sample_arrays,
      None if soft is None else (round(angle(turns(soft)[steady], swing[steady]), 4), round(expected_after, 4)))
first, starts, stops, last = walk(30)


def engine(method, softness=0.4):
    """engine_steps on the walk with the panel's Feel, Body and Limit Distance off (no body mesh here)."""
    try:
        part = motion.Part("HAIR", motion.PRESETS[motion.preset_for(scene, "HAIR")], first, last, False, limit=False,
                           method=method, softness=softness, on_physics=True)
    except TypeError as error:
        print("before round 2:", error)
        return None
    return jobs.run_sync(motion.engine_steps(scene, rig, [part]))


spring, same, softer = engine("PHYSICS"), engine("DAMPED", 0.0), engine("DAMPED", 0.4)
if spring is not None and same is not None and softer is not None:
    alike = max(angle(turns(same, name)[frame], turns(spring, name)[frame]) for name in NAMES
                for frame in turns(spring, name))
    apart_most = max(angle(turns(softer, name)[frame], turns(spring, name)[frame]) for name in NAMES
                     for frame in turns(spring, name))
    said_on = softer.report.get("on_physics")
else:
    alike, apart_most, said_on = None, None, None
check("After Physics through engine_steps: Physics (Animate Spring here) then the tracking; Softness 0 is the spring",
      alike is not None and alike < 1e-3 and apart_most > 0.5 and said_on is True, (alike, apart_most, said_on))

# ---- 5. the buttons, the panel and the records (After Physics off: round 1) ----
defaults()
after_physics(False)
bpy.context.view_layer.objects.active = rig
ok, said = invariants.press("kyoushvi.make_damped_track")
check("the Damped Tracking button bakes the hair and says so",
      ok and "Damped Tracking baked on %d bones" % len(NAMES) in said, said)
made = results.spring_parts(rig).get("HAIR") or {}
check("... notes the result with its method, softness and Limit Distance, and the method for this character",
      made.get("settings") == {"method": "DAMPED", "softness": 0.4, "limit": True}
      and (made.get("start"), made.get("end")) == (first, last) and scene.ky_spring_method == "DAMPED", made)
button = turns(bake(0.4))   # the button's bake (no face here for Limit Distance to keep)
peak = max(button, key=lambda frame: lag(button[frame]))   # where the hair is furthest from its animation
want = REST @ button[peak] @ Y
scene.frame_set(peak)
shown = rig.pose.bones["hair.0"].matrix.to_3x3().normalized() @ Y
check("... and the hair plays it (the spring layer, its keys thinned: within keyops.THIN_TOL_DEG)",
      math.degrees(shown.angle(want)) < keyops.THIN_TOL_DEG + 0.01 and math.degrees(shown.angle(DOWN)) > 0.5,
      (peak, round(math.degrees(shown.angle(want)), 4), round(math.degrees(shown.angle(DOWN)), 3)))
status = animate_sections.hair_status(bpy.context, rig)[0]
check("the section's line says Damped Tracking, not Spring", "Damped Tracking" in status and "Spring" not in status,
      status)


def panel(open_more=False):
    layout = sidebar.RecordingLayout(open_folds={"ky_more_hair"} if open_more else set())
    animate_sections.draw_hair(layout, bpy.context)
    return layout.events


def mains(events):
    return [(event[1], event[2], event[3], event[7]) for event in events
            if event[0] == "operator" and abs(event[5] - animate_sections.MAIN_SCALE_Y) < 1e-6]


def props(events):
    return [event[1] for event in events if event[0] == "prop"]


closed, opened = panel(), panel(open_more=True)
at = {event[1]: n for n, event in enumerate(closed) if event[0] in ("prop", "operator")}
limit_text = next((event[2] for event in closed if event[0] == "prop" and event[1] == "ky_spring_limit"), None)
check("panel: Body and Objects, then Limit Distance, then the two buttons Physics and Damped Tracking",
      at.get("ky_spring_collide", 99) < at.get("ky_spring_collide_scene", 99) < at.get("ky_spring_limit", 99)
      < at.get("kyoushvi.make_hair_cloth", 99) < at.get("kyoushvi.make_damped_track", 99)
      and limit_text == "Limit Distance"
      and [(idname, text) for idname, text, _icon, _down in mains(closed)]
      == [("kyoushvi.make_hair_cloth", "Physics"), ("kyoushvi.make_damped_track", "Damped Tracking")],
      (at, limit_text, mains(closed)))
more_at = next((n for n, event in enumerate(opened) if event[:2] == ("panel", "ky_more_hair")), len(opened))
check("panel: Tracking Softness is the first slider in More, and not before it",
      "ky_spring_softness" not in props(closed)
      and next((event[1] for event in opened[more_at:] if event[0] == "prop"), None) == "ky_spring_softness",
      props(opened))
FRESH = [("kyoushvi.make_hair_cloth", "Physics", ICONS["hair"], False),
         ("kyoushvi.make_damped_track", "Damped Tracking", ICONS["damped_track"], False)]
check("panel: right after Damped Tracking neither button is lit", mains(closed) == FRESH, mains(closed))
scene.ky_spring_preset_hair, scene.ky_spring_collide, scene.ky_spring_collide_scene = "SOFT", False, False
unlit, unchanged = mains(panel()), not results.changed(scene, rig, results.SPRING)
defaults()
check("Feel, Body and Objects do not light a Damped Tracking result (it uses none of them)",
      unlit == FRESH and unchanged, unlit)
scene.ky_spring_softness = 0.6
lit, changed = mains(panel()), results.changed(scene, rig, results.SPRING)
defaults()
check("a new Tracking Softness lights Damped Tracking (refresh icon, pressed in), not Physics",
      lit == [FRESH[0], ("kyoushvi.make_damped_track", "Damped Tracking", ICONS["update"], True)] and changed, lit)
scene.ky_spring_limit = False
lit_limit = mains(panel())
defaults()
check("... and so does Limit Distance; back as it was nothing is lit",
      lit_limit == [FRESH[0], ("kyoushvi.make_damped_track", "Damped Tracking", ICONS["update"], True)]
      and mains(panel()) == FRESH, (lit_limit, mains(panel())))

plan = secondary.plan_spring(scene, rig)
check("a re-bake after Motion plans Damped Tracking with the noted softness and Limit Distance",
      plan.options.get("HAIR") == {"limit": True, "method": "DAMPED", "softness": 0.4, "on_physics": False},
      plan.options)
calls = []
real_steps = damped_track.damped_steps


def spy(*args, **kwargs):
    calls.append(len(args))
    return (yield from real_steps(*args, **kwargs))


damped_track.damped_steps = spy
try:
    secondary.rebake_spring(scene, rig)
finally:
    damped_track.damped_steps = real_steps
scene.frame_set(peak)
again_shown = rig.pose.bones["hair.0"].matrix.to_3x3().normalized() @ Y
check("a re-bake after Motion stays Damped Tracking and gives the same hair",
      len(calls) == 1 and math.degrees(again_shown.angle(shown)) < 0.01
      and ((results.spring_parts(rig).get("HAIR") or {}).get("settings") or {}).get("method") == "DAMPED",
      (calls, round(math.degrees(again_shown.angle(shown)), 5)))
ok_clear, said_clear = invariants.press("kyoushvi.clear_hair_cloth")
scene.frame_set(mid)
cleared = rig.pose.bones["hair.0"].matrix.to_3x3().normalized() @ Y
check("Clear takes the Damped Tracking result away: the hair is its animation again",
      ok_clear and math.degrees(cleared.angle(DOWN)) < 1e-3 and not results.spring_parts(rig), said_clear)
scene.ky_spring_collide, scene.ky_spring_limit = False, False   # no body mesh here to collide with
ok_physics, said_physics = invariants.press("kyoushvi.make_hair_cloth")
made = (results.spring_parts(rig).get("HAIR") or {}).get("settings") or {}
status = animate_sections.hair_status(bpy.context, rig)[0]
check("the Physics button still bakes the spring, notes a Physics result, and the section says Spring",
      ok_physics and "Spring baked on %d bones" % len(NAMES) in said_physics and scene.ky_spring_method == "PHYSICS"
      and "method" not in made and made.get("collide") is False and "Spring" in status
      and "Damped Tracking" not in status, (said_physics, made, status))
defaults()


# ---- 6. After Physics on (the default): the button, the panel, the records, the re-bake ----
def as_made():
    """The panel as section 6 bakes: After Physics on, Body and Limit Distance off (no body mesh here)."""
    defaults()
    after_physics(True)
    scene.ky_spring_collide, scene.ky_spring_limit = False, False


as_made()
first, starts, stops, last = walk(30)
ok_after, said_after = invariants.press("kyoushvi.make_damped_track")
made_after = (results.spring_parts(rig).get("HAIR") or {}).get("settings") or {}
check("After Physics: the Damped Tracking button bakes Physics, then the tracking on top, and says so",
      ok_after and "Spring, then Damped Tracking baked on %d bones" % len(NAMES) in said_after
      and made_after.get("method") == "DAMPED" and made_after.get("physics") is True
      and made_after.get("collide") is False and made_after.get("limit") is False, (said_after, made_after))
model = engine("DAMPED", 0.4)
frame_at = starts + 20
if model is not None:
    played = {}
    for frame in sorted(turns(model)):
        scene.frame_set(frame)
        played[frame] = math.degrees((rig.pose.bones["hair.0"].matrix.to_3x3().normalized() @ Y)
                                     .angle(REST @ turns(model)[frame] @ Y))
    off_by = max(played.values())
    scene.frame_set(frame_at)
    shown_after = rig.pose.bones["hair.0"].matrix.to_3x3().normalized() @ Y
else:
    off_by = None
check("... and the hair plays it on every frame, within the thinning of its keys (keyops.THIN_TOL_DEG)",
      off_by is not None and off_by < keyops.THIN_TOL_DEG + 0.01, off_by)
status_after = animate_sections.hair_status(bpy.context, rig)[0]
check("the section's line says Damped Tracking on Physics", "Damped Tracking on Physics" in status_after,
      status_after)
opened_after = panel(open_more=True)
more_props = props(opened_after)
check("panel: After Physics comes right under Tracking Softness in More",
      AFTER_PHYSICS in more_props and more_props.index(AFTER_PHYSICS) == more_props.index("ky_spring_softness") + 1
      and next((event[2] for event in opened_after if event[0] == "prop" and event[1] == AFTER_PHYSICS), None)
      == "After Physics", more_props)
check("panel: right after it neither button is lit", mains(panel()) == FRESH, mains(panel()))
scene.ky_spring_preset_hair = "SOFT"
lit_feel = mains(panel())
as_made()
after_physics(False)
lit_off = mains(panel())
as_made()
LIT_DAMPED = [FRESH[0], ("kyoushvi.make_damped_track", "Damped Tracking", ICONS["update"], True)]
check("Feel lights a Damped Tracking result made after Physics, and so does turning After Physics off",
      lit_feel == LIT_DAMPED and lit_off == LIT_DAMPED, (lit_feel, lit_off))
plan_after = secondary.plan_spring(scene, rig)
check("a re-bake after Motion plans Physics then the tracking, with the noted settings",
      plan_after.options.get("HAIR") == {"limit": False, "method": "DAMPED", "softness": 0.4, "on_physics": True},
      plan_after.options)
steps_called = []
real_physics = motion._physics_steps


def physics_spy(*args, **kwargs):
    steps_called.append("physics")
    return (yield from real_physics(*args, **kwargs))


def damped_spy(*args, **kwargs):
    steps_called.append("damped" + ("+base" if kwargs.get("base") is not None else ""))
    return (yield from real_steps(*args, **kwargs))


motion._physics_steps, damped_track.damped_steps = physics_spy, damped_spy
try:
    secondary.rebake_spring(scene, rig)
finally:
    motion._physics_steps, damped_track.damped_steps = real_physics, real_steps
scene.frame_set(frame_at)
again_after = rig.pose.bones["hair.0"].matrix.to_3x3().normalized() @ Y
check("a re-bake after Motion runs Physics, then the tracking on it, and gives the same hair",
      steps_called == ["physics", "damped+base"] and math.degrees(again_after.angle(shown_after)) < 0.01
      if off_by is not None else False, steps_called)
invariants.press("kyoushvi.clear_hair_cloth")
defaults()

# ---- 7. W-10 (Kyoushvi, 4 Dec 2026: "untuk physics, damped tracking dan hal serupa sudah mulai oke, aku ingin dibuat
# lebih sempurna lagi hasilnya") ----
chain_factor = getattr(damped_track, "chain_factor", None)
check("W-10 share: a 4-bone chain keeps MMR's influence (at 30 fps, and its lag at any rate); the bones of a longer "
      "chain take less, of a shorter one the same (more made Yvonne's bangs trail at a walk's start); 0 and 1 stay",
      chain_factor is not None and chain_factor(4) == 1.0
      and all(abs(share(s, fps, 4) - share(s, fps)) < 1e-12 for s in (0.2, 0.4, 0.7) for fps in (24, 30, 60))
      and share(0.4, 30, 1) == share(0.4, 30, 2) == share(0.4, 30, 4) > share(0.4, 30, 7) > share(0.4, 30, 11) > 0.0
      and share(0.0, 60, 11) == 0.0 and share(1.0, 24, 2) == 1.0,
      [round(share(0.4, 30, n), 4) for n in (1, 2, 4, 7, 11)] if chain_factor is not None else None)
if chain_factor is not None:
    long_lags = [share(0.7, fps, 11) / (1.0 - share(0.7, fps, 11)) / fps for fps in (12, 24, 30, 60, 120)]
else:
    long_lags = [0.0, 1.0]
check("W-10 share: on a long chain too a steady turn lags the same in degrees at any frame rate",
      max(long_lags) - min(long_lags) < 1e-12, long_lags)
tracker_rig = rig
for obj in [obj for obj in bpy.data.objects if obj is not tracker_rig]:
    bpy.data.objects.remove(obj, do_unlink=True)
fork = armature("ForkRig", [("root", (0, 0, 2.0), (0, 0, 1.9), None, False),
                            ("a.0", (0, 0, 1.9), (0, 0, 1.8), "root", True),
                            ("a.1", (0, 0, 1.8), (0, 0, 1.7), "a.0", True),
                            ("a.2", (0, 0, 1.7), (0, 0, 1.6), "a.1", True),
                            ("a.3", (0, 0, 1.6), (0, 0, 1.5), "a.2", True),
                            ("b.0", (0, 0, 1.7), (0.1, 0, 1.6), "a.1", False)])
chain_bones = getattr(damped_track, "chain_bones", None)
counted = (chain_bones([fork.pose.bones[name] for name in ("a.0", "a.1", "a.2", "a.3", "b.0")])
           if chain_bones is not None else None)
check("W-10 a bone's chain: its bones up to the anchor and its longest line down (a fork counts the longer way)",
      counted == {"a.0": 4, "a.1": 4, "a.2": 4, "a.3": 4, "b.0": 3}, counted)
bpy.data.objects.remove(fork, do_unlink=True)
COUNTS = (2, 4, 7, 11)      # bones of chains of the same length (Yvonne's PMX chains: 7 to 11)
CHAIN_LENGTH = 0.44


def chain_rig(name, roots):
    """An armature with a torso and head (as the TrackerRig) and one hair chain of each of COUNTS bones, CHAIN_LENGTH
    long, hanging straight down from `roots` [(x, y)] at the head's height."""
    bones = [("torso", (0, 0, 1.0), (0, 0.2, 1.0), None, False), ("head", (0, 0, 1.5), (0, 0.2, 1.5), "torso", False)]
    for (x, y), count in zip(roots, COUNTS):
        step = CHAIN_LENGTH / count
        bones += [("c%d.%d" % (count, k), (x, y, 1.5 - step * k), (x, y, 1.5 - step * (k + 1)),
                   "head" if k == 0 else "c%d.%d" % (count, k - 1), k > 0) for k in range(count)]
    made = armature(name, bones)
    hair = made.data.collections.new("Hair")
    for bone in made.data.bones:
        if bone.name.startswith("c"):
            hair.assign(bone)
    return made


def tip_points(owner, sim, count, frame):
    """(the tip of the `count`-bone chain as baked, as animated), armature space, on `frame` (the rig shows the
    animation: the bake is not written)."""
    scene.frame_set(frame)
    head = owner.pose.bones["head"]
    points = []
    for baked in (True, False):
        matrix, rest = head.matrix.copy(), head.bone.matrix_local
        for k in range(count):
            bone = owner.pose.bones["c%d.%d" % (count, k)]
            quat = turns(sim, bone.name)[frame] if baked else Quaternion()
            matrix = matrix @ (rest.inverted() @ bone.bone.matrix_local) @ quat.to_matrix().to_4x4()
            rest = bone.bone.matrix_local
        points.append(matrix @ Vector((0.0, bone.bone.length, 0.0)))
    return points


def tip_lags(owner, head_at, fps=30, softness=0.4):
    """{bones: how far the chain's tip is from its animation (m)} 1.5 s into a steady head turn (`head_at`)."""
    global rig
    rig = owner
    _first, at_starts, _stops, _last = moving(fps, lambda _seconds: (0.0, 0.0, 0.0), head_at)
    part = motion.Part("HAIR", HAIR, scene.frame_start, scene.frame_end, limit=False, method="DAMPED",
                       softness=softness)
    sim = jobs.run_sync(damped_track.damped_steps(scene, owner, [part]))
    frame = at_starts + round(1.5 * fps)
    out = {}
    for count in COUNTS:
        baked, animated = tip_points(owner, sim, count, frame)
        out[count] = (baked - animated).length
    return out


# the head turns about Z (W-09's MMR check): the roots, all 0.1 m off its axis, go round; it nods about X: roots all
# 0.1 m off that axis, the chains turn with it
around = chain_rig("ChainsAround", [(0.1 * math.cos(a), 0.1 * math.sin(a)) for a in (0.0, 1.5708, 3.1416, 4.7124)])
turned = tip_lags(around, lambda seconds: Quaternion((0.0, 0.0, 1.0), math.radians(TURN * seconds)))
nodder = chain_rig("ChainsNod", [(x, 0.1) for x in (-0.15, -0.05, 0.05, 0.15)])
nodded = tip_lags(nodder, lambda seconds: Quaternion((1.0, 0.0, 0.0), math.radians(TURN * seconds)))
print("METRIC w10 tip_lag_cm turn=%s nod=%s" % ({n: round(v * 100, 2) for n, v in turned.items()},
                                                {n: round(v * 100, 2) for n, v in nodded.items()}), flush=True)
check("W-10 Yvonne: at the same Tracking Softness a longer chain's tip lags as a 4-bone chain's (within 20 %; MMR: an "
      "11-bone chain 3 to 4 times as far, her PMX chains have 7 to 11), a shorter chain's less (as in MMR)",
      all(0.8 <= lags[count] / lags[4] <= 1.2 for lags in (turned, nodded) for count in COUNTS if count > 4)
      and all(lags[count] < lags[4] for lags in (turned, nodded) for count in COUNTS if count < 4),
      [{count: round(lags[count] / lags[4], 3) for count in COUNTS} for lags in (turned, nodded)])
long_at = {}
for fps in (24, 30, 60):   # the head turning as in W-09's check (nodding 90 degrees a second the 4 cm bones' tails
    #                         move half their length a frame at 24 fps, and the turn towards them falls short: 11 %)
    long_at[fps] = tip_lags(around, lambda seconds: Quaternion((0.0, 0.0, 1.0), math.radians(TURN * seconds)),
                            fps=fps)[11]
check("W-10: an 11-bone chain's tip lags the same at 24, 30 and 60 fps",
      max(long_at.values()) / min(long_at.values()) - 1.0 < 0.10, {fps: round(v, 4) for fps, v in long_at.items()})
for obj in (around, nodder):
    bpy.data.objects.remove(obj, do_unlink=True)

# After Physics: tails and clothes keep the Physics result (Kyoushvi's friend: physics for tails and clothes, damped
# tracking for bangs, ears and short hair; on Physics the tracking made Yvonne's tail whip)
TAILED = ["hair_w.%d" % n for n in range(4)]
TAIL = ["tail.%d" % n for n in range(4)]
SKIRT = ["skirt.%d" % n for n in range(3)]
rig = armature("TailRig", [("torso", (0, 0, 1.0), (0, 0.2, 1.0), None, False),
                           ("head", (0, 0, 1.5), (0, 0.2, 1.5), "torso", False)]
               + [(name, (0, 0.1, 1.5 - 0.1 * n), (0, 0.1, 1.4 - 0.1 * n), "head" if n == 0 else TAILED[n - 1], n > 0)
                  for n, name in enumerate(TAILED)]
               + [(name, (0, 0.1 + 0.1 * n, 1.0), (0, 0.2 + 0.1 * n, 1.0), "torso" if n == 0 else TAIL[n - 1], n > 0)
                  for n, name in enumerate(TAIL)]
               + [(name, (0.1, 0, 1.0 - 0.1 * n), (0.1, 0, 0.9 - 0.1 * n), "torso" if n == 0 else SKIRT[n - 1], n > 0)
                  for n, name in enumerate(SKIRT)])
tail_hair, tail_cloth = rig.data.collections.new("Hair"), rig.data.collections.new("Clothes")
for name in TAILED + TAIL:
    tail_hair.assign(rig.data.bones[name])
for name in SKIRT:
    tail_cloth.assign(rig.data.bones[name])
first, starts, stops, last = walk(30)


def both_parts(method, on_physics=True):
    return jobs.run_sync(motion.engine_steps(scene, rig, [
        motion.Part(part, motion.PRESETS[motion.preset_for(scene, part)], first, last, False, limit=False,
                    method=method, softness=0.4, on_physics=on_physics) for part in ("HAIR", "CLOTHES")]))


physics_only, on_top = both_parts("PHYSICS"), both_parts("DAMPED")


def most_apart(one, other, names):
    return max(angle(turns(one, name)[frame], turns(other, name)[frame]) for name in names
               for frame in turns(other, name))


kept_apart, hair_apart = most_apart(on_top, physics_only, TAIL + SKIRT), most_apart(on_top, physics_only, TAILED)
check("W-10 After Physics: the tail and the clothes are the Physics result exactly, the tracking goes on the hair "
      "(on Physics Yvonne's tail whipped, p99 14.5-16.7 degrees per 1/60 s, Physics 0.6-8.1)",
      kept_apart < 1e-4 and hair_apart > 0.5 and on_top.report.get("physics_kept") == len(TAIL + SKIRT),
      (round(kept_apart, 6), round(hair_apart, 3), on_top.report.get("physics_kept")))
alone_tail = jobs.run_sync(damped_track.damped_steps(scene, rig, [
    motion.Part(part, HAIR, first, last, limit=False, method="DAMPED", softness=0.4) for part in ("HAIR", "CLOTHES")]))
check("W-10 Damped Tracking alone (After Physics off) still tracks the tail and the clothes (no physics to keep)",
      all(name in alone_tail.sample_arrays for name in TAILED + TAIL + SKIRT), sorted(alone_tail.sample_arrays))
bpy.data.objects.remove(rig, do_unlink=True)

# no going before a move, nor falling back before a stop (the mean move around the frame sees ahead)
rig = tracker_rig


def slow_down(fps):
    """The torso walks SPEED m/s, slows down to standing over the last second of its walk; the head does not turn."""
    def place(seconds):
        slowing = max(0.0, seconds - (MOVING - 1.0))
        return (SPEED * seconds - SPEED * slowing * slowing / 2.0, 0.0, 0.0)
    return moving(fps, place, lambda _seconds: Quaternion())


first, starts, stops, last = speed_up(30)
ramp = turns(bake(0.7))
lead_most = max(tip_x(ramp[frame]) for frame in range(first, starts + 30))
check("W-10 Yvonne: speeding up from standing the hair does not go before the body (the mean move around the frame "
      "made her bangs lead 2.7 cm on Walk Forward's 4th frame)",
      lead_most < 1e-3 * LENGTH, (round(lead_most, 6), [round(tip_x(ramp[frame]), 4) for frame in
                                                         range(starts - 6, starts + 6, 2)]))
first, starts, stops, last = slow_down(30)
slowed = turns(bake(0.7))
slowing_at = stops - 30
fall_most = min(tip_x(slowed[frame]) for frame in range(starts + HALF + 20, stops))
check("W-10 slowing down to a stop the hair does not fall back first, and swings on as the body stops",
      fall_most > -1e-3 * LENGTH and max(tip_x(slowed[frame]) for frame in range(stops - 5, stops + 10)) > 0.0,
      (round(fall_most, 6), [round(tip_x(slowed[frame]), 4) for frame in range(slowing_at - 10, stops + 10, 4)]))

finish()
