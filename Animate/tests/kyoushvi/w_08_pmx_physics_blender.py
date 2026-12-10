# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-08: Make Spring with the PMX author's physics in Bullet (MikuMikuRig's Assign Physics method, own code) and the
automatic limit distance on hair and tails.

Part 1 (always, no game assets): MMR's collisions (masked neighbours get a non-collision constraint, everything else
collides); the limit distance keeps a hair tip resting near the body at most of its rest gap (cloth keeps the plain
capsule); after Bullet a bone that came too close to the face is turned about its head until it keeps its gap, and a
bone no right-angle turn clears stays as Bullet put it (round 2: the friend's Limit Distance, on every Bullet bone near
the face); that face is the face itself, also on a PMX whose face hangs on helper bones under the head and whose hair
cap has shape keys (Yvonne); PMX Physics on a character with no PMX file falls back to Animate's spring and says so;
clothes the PMX author gave no physics follow the body as in MMD, while such hair and tails get Animate's spring.
Part 2 (harness, R308_SKIP_HARNESS=1 skips it): Kay (set up from her PMX) walks; Make Hair & Cloth on Auto bakes with
PMX physics, the stiff tail gets Animate's spring, nothing is left in the scene, and the hair stays out of the skin.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/w_08_pmx_physics_blender.py
"""
import math
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
RESULTS = []
KAY = Path(r"E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Kay_result.blend")


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import jobs, pmx_physics  # noqa: E402
from setup_wizard.kyoushvi import sway_spring as motion  # noqa: E402

# ---- 1. PMX collision masks -> Bullet collision collections ----
NONE = (False,) * 16


def mask(*groups):
    return tuple(index in groups for index in range(16))


check("PMX: bodies collide unless a mask names the other's group",
      pmx_physics.collides(0, NONE, 4, mask(4)) and not pmx_physics.collides(4, mask(4), 4, mask(4))
      and not pmx_physics.collides(0, mask(4), 4, NONE))
# a static body (group 0) and three hair bodies of group 4 that ignore each other, side by side over it
bodies = [(False, 0, NONE), (True, 4, mask(4)), (True, 4, mask(4)), (True, 4, mask(4))]
centres = [(0, 0, 0), (0.03, 0, 0.05), (0.06, 0, 0.05), (0.09, 0, 0.05)]
near = pmx_physics.near_pairs(centres, [0.06, 0.04, 0.04, 0.04])
apart = pmx_physics.plan_apart(bodies, near)
check("near pairs are found by size", (1, 2) in near and (0, 1) in near and (1, 3) not in near, near)
check("MMR: masked neighbours get a non-collision constraint", (1, 2) in apart and (2, 3) in apart, apart)
check("MMR: the static body and the hair collide (no constraint)", not any(0 in pair for pair in apart), apart)
check("MMR: masked bodies far apart collide (no constraint)", (1, 3) not in apart, apart)
apart = pmx_physics.plan_apart(bodies, near, joined=[(1, 2)])
check("MMR: a jointed pair needs no constraint (no joint lets its bodies collide)",
      (1, 2) not in apart and (2, 3) in apart, apart)
check("two kinematic bodies never touch in Bullet: no constraint",
      not pmx_physics.plan_apart([(False, 4, mask(4)), (False, 4, mask(4))], [(0, 1)]))

# ---- 2. the limit distance, on a minimal rig ----
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene = bpy.context.scene
rig = bpy.data.objects.new("LimitRig", bpy.data.armatures.new("LimitRig"))
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
spine = edit.new("DEF-spine.001")
spine.head, spine.tail = (0, 0, 1.0), (0, 0, 1.4)
hair = edit.new("hair_01")   # a lock resting on the back: its tip 8 cm behind the spine, the capsule 6 cm
hair.head, hair.tail = (0, 0.07, 1.45), (0, 0.08, 1.25)
hair.parent = spine
cloth = edit.new("cloth_01")
cloth.head, cloth.tail = (0.0, -0.07, 1.25), (0.0, -0.08, 1.05)
cloth.parent = spine
far_hair = edit.new("hair_far")   # 40 cm behind the back: outside the limit's reach
far_hair.head, far_hair.tail = (0, 0.40, 1.45), (0, 0.40, 1.25)
far_hair.parent = spine
bang = edit.new("bang_01")   # a lock in front of a face (a 10 cm sphere round (0, -0.2, 1.3)), its tip 7 cm off it
bang.head, bang.tail = (0, -0.33, 1.42), (0, -0.36, 1.25)
bang.parent = spine
bpy.ops.object.mode_set(mode="OBJECT")
rest_tip = 0.08
hair_chain, cloth_chain = [rig.pose.bones["hair_01"]], [rig.pose.bones["cloth_01"]]
colliders = [("DEF-spine.001", 0.06)]
limited = motion._pairs(rig, [hair_chain, cloth_chain], colliders, limited=[hair_chain])
keep_hair = dict(limited["hair_01"])["DEF-spine.001"]
keep_cloth = dict(limited["cloth_01"])["DEF-spine.001"]
check("a hair tip resting near the body keeps most of its rest gap (auto limit distance)",
      keep_hair >= motion.LIMIT_SHARE * rest_tip - 1e-6, round(keep_hair, 4))
check("cloth keeps the plain capsule", abs(keep_cloth - min(0.06 + motion._MARGIN, rest_tip * 0.98)) < 1e-6,
      round(keep_cloth, 4))
far_chain = [rig.pose.bones["hair_far"]]
far = dict(motion._pairs(rig, [far_chain], colliders, limited=[far_chain])["hair_far"])
check("a tip far from the capsule is not limited (plain capsule)",
      abs(far.get("DEF-spine.001", 0.0) - (0.06 + motion._MARGIN)) < 1e-6, far)

# ---- 2b. round 2 (the friend's Limit Distance): after Bullet, a bone too close to the face is turned about its head --
def keeper(shells=()):
    made = pmx_physics._Keep.__new__(pmx_physics._Keep)
    made.rig, made.shells, made.turned, made.most = rig, list(shells), 0, 0.0
    return made


def about_head(matrix, rotation):
    head = matrix.to_translation()
    return Matrix.Translation(head) @ rotation.to_matrix().to_4x4() @ Matrix.Translation(-head) @ matrix


def tip(matrix, bone):
    return matrix @ Vector((0.0, bone.length, 0.0))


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


# the face: a 10 cm sphere in the holder bone's rest space, as head_shell builds it
holder = rig.data.bones["DEF-spine.001"]
centre = holder.matrix_local.inverted() @ Vector((0.0, -0.2, 1.3))
verts, faces = sphere(centre, 0.1)
face = motion.HeadShell(holder.name, BVHTree.FromPolygons(verts, faces), centre, 0.3)
motion._depth_map(face)
bang_bone = rig.data.bones["bang_01"]
keep = keeper(shells=[(face, {"bang_01": [motion._FACE_GAP, motion._FACE_GAP, []]})])


def face_gap(matrix):
    return face.clearance(holder.matrix_local.inverted() @ tip(matrix, bang_bone))


rest = bang_bone.matrix_local.copy()
# W-10: Limit Distance keeps a soft zone inside each gap (pmx_physics.soft_gap): a tip deep in is kept up to the zone
# nearer the face (3 mm of the 12 mm face gap), never in it
ZONE = min(getattr(pmx_physics._Keep, "SOFT", 0.0), getattr(pmx_physics._Keep, "SOFT_SHARE", 0.0) * motion._FACE_GAP)
into = next((m for m in (about_head(rest, Quaternion((1.0, 0.0, 0.0), math.radians(a))) for a in range(15, 60, 5))
             if -0.05 < face_gap(m) < -0.005), None)
turn = keep.turn("bang_01", into, bang_bone.length) if into is not None else None
after = about_head(into, turn) if turn is not None else into
check("keep: a bang Bullet swung into the face is turned out to the face gap, less its soft zone (frame 52 on "
      "Yvonne)",
      into is not None and after is not None
      and motion._FACE_GAP - ZONE - 1e-3 <= face_gap(after) <= motion._FACE_GAP + 3e-3
      and (after.to_translation() - into.to_translation()).length < 1e-6,
      (into is not None and round(face_gap(into), 4), after is not None and round(face_gap(after), 4)))
check("keep: a bang off the face stays", keep.turn("bang_01", rest, bang_bone.length) is None)
# a gap no turn up to a right angle gives (round 2 on Yvonne: side locks held by surfaces that were not her face
# turned the whole right angle on every frame of a walk) leaves the bone as Bullet put it
held = keeper(shells=[(face, {"bang_01": [0.25, motion._FACE_GAP, []]})])
check("keep: a bone no right-angle turn clears is not turned",
      held._check("bang_01", rest, bang_bone.length)[0] > 0.05
      and held.turn("bang_01", rest, bang_bone.length) is None and held.turned == 0,
      round(held._check("bang_01", rest, bang_bone.length)[0], 3))

# ---- 2c. the keeper's face is the face itself (Yvonne, set up from her PMX) ----
# A PMX face hangs on helper bones under the head (head_up_jnt, the eyes, the brows) and every PMX mesh has shape keys:
# the default face shell took the hair cap (weighted to the head) and had no face in front of the bangs.
head_rig = bpy.data.objects.new("PMXHeadRig", bpy.data.armatures.new("PMXHeadRig"))
scene.collection.objects.link(head_rig)
bpy.context.view_layer.objects.active = head_rig
bpy.ops.object.mode_set(mode="EDIT")
edit = head_rig.data.edit_bones
neck = edit.new("DEF-spine.004")
neck.head, neck.tail = (0.0, 0.0, 1.35), (0.0, 0.0, 1.45)
skull = edit.new("DEF-spine.006")
skull.head, skull.tail, skull.parent = (0.0, 0.0, 1.45), (0.0, 0.0, 1.70), neck
helper = edit.new("head_up_jnt")
helper.head, helper.tail, helper.parent = (0.0, -0.05, 1.55), (0.0, -0.05, 1.60), skull
lock = edit.new("bang_02")   # a bang in front of the face (a 10 cm sphere round (0, 0, 1.55)), its tip 3 cm off it
lock.head, lock.tail, lock.parent = (0.0, -0.115, 1.64), (0.0, -0.125, 1.52), skull
bpy.ops.object.mode_set(mode="OBJECT")
made = [head_rig]


def head_part(name, keep_face, group, radius, middle, rings=16, segments=32):
    """A part of a sphere as a PMX mesh: shape keys (one moving), weighted fully to `group`, bound to the head rig."""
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
    made.append(obj)
    return obj


head_part("PMXFace", lambda v: v.y <= 1e-6, "head_up_jnt", 0.10, (0.0, 0.0, 1.55))
# denser: the head bone holds more vertices than any helper (Yvonne: 9873 against head_up_jnt's 148)
head_part("PMXHair", lambda v: v.y >= 0.0 or v.z >= 1.64, "DEF-spine.006", 0.12, (0.0, 0.01, 1.57), 24, 48)
bpy.context.view_layer.update()
hscan = motion.MeshScan(scene, head_rig)
plain = motion.head_shell(scene, head_rig, {"bang_02"}, hscan)
only = motion.head_shell(scene, head_rig, {"bang_02"}, hscan, face_only=True)
to_skull = head_rig.data.bones["DEF-spine.006"].matrix_local.inverted()
front = to_skull @ Vector((0.0, -0.12, 1.55))   # 2 cm in front of the face
under_cap = to_skull @ Vector((0.0, 0.03, 1.66))   # under the hair cap, behind the face
check("PMX head: the default face shell has no face in front of the bangs (the hair cap only, as on Yvonne)",
      plain is not None and plain.clearance(front) is None and (plain.clearance(under_cap) or 0.0) < 0.0,
      plain and (plain.clearance(front), plain.clearance(under_cap)))
check("face only: the face hung on a helper bone under the head is the shell, the hair cap is not",
      only is not None and only.clearance(front) is not None and abs(only.clearance(front) - 0.02) < 0.004
      and only.clearance(under_cap) is None, only and (only.clearance(front), only.clearance(under_cap)))
lock_pose = head_rig.pose.bones["bang_02"]
sim = SimpleNamespace(parts=[SimpleNamespace(name="HAIR", collide=True, chains=[[lock_pose]], bones=[lock_pose])])
face_keep = pmx_physics._Keep(scene, head_rig, sim, {"bang_02"})
check("the keeper keeps the bang from that face", bool(face_keep) and len(face_keep.shells) == 1
      and set(face_keep.shells[0][1]) == {"bang_02"}, [(s.bone_name, sorted(n)) for s, n in face_keep.shells])
lock_bone = head_rig.data.bones["bang_02"]
face = face_keep.shells[0][0] if face_keep.shells else only


def lock_gap(matrix):
    return face.clearance(to_skull @ tip(matrix, lock_bone))


rest = lock_bone.matrix_local.copy()
into = next((m for m in (about_head(rest, Quaternion((1.0, 0.0, 0.0), math.radians(a))) for a in range(5, 60, 5))
             if -0.04 < (lock_gap(m) or 0.0) < -0.005), None)   # the tip swings back (+Y), into the face
turn = face_keep.turn("bang_02", into, lock_bone.length) if into is not None else None
after = about_head(into, turn) if turn is not None else into
check("the keeper turns a bang swung into that face back out to the face gap, less its soft zone",
      into is not None and after is not None and lock_gap(after) is not None
      and motion._FACE_GAP - ZONE - 1e-3 <= lock_gap(after) <= motion._FACE_GAP + 3e-3
      and face_keep.turn("bang_02", rest, lock_bone.length) is None,
      (into is not None and round(lock_gap(into), 4), after is not None and lock_gap(after)))
for obj in made:
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.context.view_layer.objects.active = rig

# ---- 3. PMX Physics without a PMX file falls back to Animate's spring ----
rig.data.collections.new("Hair").assign(rig.data.bones["hair_01"])
scene.ky_spring_engine = "PMX"
check("no PMX file: PMX physics is not wanted", not pmx_physics.wanted(scene, rig))
done = {}
sim = jobs.run_sync(motion.engine_steps(scene, rig, [motion.Part("HAIR", motion.PRESETS["HAIR"], 1, 10)], done))
check("falls back to Animate's spring and says why", isinstance(sim, motion.Spring) and "PMX file" in
      done.get("fallback", "") and "engine" not in done, done)
scene.ky_spring_engine = "ANIMATE"
rig["setup_wizard_pmx"] = str(Path(__file__))   # a file that exists: still not wanted on Animate Spring
check("Animate Spring is never PMX physics", not pmx_physics.wanted(scene, rig))

# ---- 3b. round 2: clothes the PMX author gave no physics follow the body (as in MMD); hair and tails get the spring ----
bpy.ops.object.mode_set(mode="EDIT")
stub = rig.data.edit_bones.new("tail_01")   # a tail filed under Clothes, with no PMX physics either
stub.head, stub.tail, stub.parent = (0.0, 0.10, 1.0), (0.0, 0.30, 0.9), rig.data.edit_bones["DEF-spine.001"]
bpy.ops.object.mode_set(mode="OBJECT")
rig.data.collections["Hair"].assign(rig.data.bones["hair_far"])
clothes = rig.data.collections.new("Clothes")
clothes.assign(rig.data.bones["cloth_01"])
clothes.assign(rig.data.bones["tail_01"])
real = (pmx_physics.available, pmx_physics.wanted, pmx_physics.bullet_steps, motion.spring_steps)
seen = {}


def fake_bullet(scene, rig, parts, *, text="frame", skip=()):
    sim = pmx_physics.BulletSim(scene, rig, parts, skip)
    sim.sample_arrays = {"hair_01": ([1.0], [(1.0, 0.0, 0.0, 0.0)])}   # Bullet moved hair_01 only
    return sim
    yield   # a generator, as bullet_steps is


def fake_spring(scene, rig, parts, *args, **kwargs):
    seen["skip"] = set(kwargs.get("skip", ()))
    return SimpleNamespace(parts=[])
    yield


pmx_physics.available = pmx_physics.wanted = lambda *args: True
pmx_physics.bullet_steps, motion.spring_steps = fake_bullet, fake_spring
scene.ky_spring_engine = "PMX"
done = {}
try:
    jobs.run_sync(motion.engine_steps(scene, rig, [motion.Part("HAIR", motion.PRESETS["HAIR"], 1, 10),
                                                   motion.Part("CLOTHES", motion.PRESETS["CLOTH"], 1, 10)], done))
finally:
    pmx_physics.available, pmx_physics.wanted, pmx_physics.bullet_steps, motion.spring_steps = real
    scene.ky_spring_engine = "ANIMATE"
skip = seen.get("skip", set())
check("PMX physics: clothes with no PMX physics follow the body (no Animate spring), as in MMD (Yvonne's sleeves)",
      "cloth_01" in skip and done.get("still") == 1, (sorted(skip), done.get("still")))
check("PMX physics: hair and tails with no PMX physics still get Animate's spring",
      "hair_far" not in skip and "tail_01" not in skip and "hair_01" in skip, sorted(skip))

# ---- 4. Kay: PMX physics on a real PMX character (harness) ----
if os.environ.get("R308_SKIP_HARNESS") == "1" or not KAY.is_file():
    print("SKIP Kay (harness)")
else:
    try:
        addon_utils.enable("bl_ext.blender_org.mmd_tools", default_set=True, handle_error=reraise)
    except Exception as error:  # noqa: BLE001 - no MMD Tools on this machine: the Kay part cannot run
        print("SKIP Kay: MMD Tools could not be enabled (%s)" % error)
    else:
        from qa import invariants
        from qa import w_04_physics as w04
        said = {}
        press = invariants.press

        def pressed(idname, *args, **kwargs):
            if idname == "kyoushvi.make_hair_cloth":
                bpy.context.scene.ky_spring_engine = "AUTO"
            ok, text = press(idname, *args, **kwargs)
            said[idname] = text
            return ok, text

        invariants.press = w04.invariants.press = pressed
        kay, start, end = w04.prepare(KAY)
        text = said.get("kyoushvi.make_hair_cloth", "")
        check("Kay: Auto bakes with PMX physics", "PMX physics baked" in text, text)
        took = re.search(r" in ([\d.]+) s", text)
        check("Kay: the bake takes under 300 s (its 20.222 non-collision constraints made and removed in one go; "
              "one at a time it took 445 s)", took is not None and float(took.group(1)) < 300.0,
              took.group(1) if took else text)
        scene = bpy.context.scene
        left = [obj.name for obj in bpy.data.objects if getattr(obj, "mmd_type", "NONE") not in ("", "NONE")
                or obj.name.startswith("Animate PMX")]
        check("Kay: nothing of the PMX physics is left in the scene", not left and scene.rigidbody_world is None
              and pmx_physics.COLLECTION not in bpy.data.collections, (left[:4], scene.rigidbody_world))
        layer = set(motion.layer_bones(kay))
        check("Kay: hair and the tail are in the spring layer", "hair__a_01_jnt.L" in layer and
              any(name.startswith("tail_jnt") for name in layer), len(layer))
        tails = [bone for bone in kay.pose.bones if bone.name.startswith("tail_jnt")]
        tails.sort(key=lambda bone: len(bone.parent_recursive))   # root first
        drops = []
        for frame in (start, start + 60, start + 120):   # the tip swings; the whole tail hangs below its root
            scene.frame_set(frame)
            drops.append(round((kay.matrix_world @ tails[-1].tail).z - (kay.matrix_world @ tails[0].head).z, 3))
        check("Kay: the tail hangs (Animate's spring, not the author's locked stick): tip >= 10 cm under its root",
              max(drops) < -0.1, drops)
        found = w04.measure(kay, start, end, step=4)
        check("Kay: hair stays out of the skin (<= 10 points > 1 cm inside per frame)",
              found["hair"]["new_skin_max"] <= 10, found["hair"]["new_skin_max"])
        check("Kay: hair does not flicker (p99 <= 5 degrees per 1/60 s)", found["hair"]["flicker_p99"] <= 5.0,
              found["hair"]["flicker_p99"])
        check("Kay: no swing past 52 degrees", all(found[k]["over_limit"] < 0.01 for k in found), {
            k: found[k]["over_limit"] for k in found})

failed = [name for name, ok in RESULTS if not ok]
print("W-08: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit(1)
print("ALL PASS")
