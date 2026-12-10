# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R8: cloth of a sitting character (Kyoushvi, 27 Nov 2026, Laevatain PMX sitting on a car's wing: "perbaiki physics,
collision, dan skirt dari ini").

A. MMD / Endfield physics bone names (スカート, spring_base__*, 髪, リボン) are hair or clothes; ornaments are not.
B. Skirt Follows Legs files a skirt left in "Other" itself, and a chain hung from the waist turns towards the raised
   thighs (as R7: with the thighs, about the hip joint, which lays it over the lap).
C. A following skirt still keeps its rings (neighbouring chains tied together).
D. Collide with Objects: a skirt chain hanging over a still box stays on top of it; with it off it goes through; a
   box that moves during the shot and the character's own meshes are not obstacles.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r8_sitting_cloth_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import physics_bones, skirt_follow, sway_spring  # noqa: E402

# ---------------------------------------------------------------- A. names
EXPECTED = {
    "スカート_0_0": "CLOTHES", "スカート_7_15": "CLOTHES", "ｽｶｰﾄ前1": "CLOTHES", "Skirt_F_01": "CLOTHES",
    "裙摆_01": "CLOTHES", "spring_base__a_01_jnt.L": "CLOTHES", "spring__jnt.R": "CLOTHES",
    "リボン1": "CLOTHES", "ネクタイ1": "CLOTHES", "マント_1": "CLOTHES",
    "前髪1": "HAIR", "後髪1_2": "HAIR", "髪_L_3": "HAIR", "Hair_base_F_001_jnt": "HAIR", "Bn_liuhai_l_E01": "HAIR",
    "髪飾り": None, "发饰_01": None, "quan_jnt": None, "beijia_jnt": None, "DEF-spine.001": None,
    "MCH-skirt_follow.スカート_0_0": None, "MCH-skirt_pivot.スカート_0_0": None, "胸上2.L": None, "+EyeBone L A01": None,
}
found = {name: physics_bones.kind_of(name) for name in EXPECTED}
check("A names: MMD skirt/hair/ribbon and Endfield spring bones are filed, ornaments and body bones are not",
      found == EXPECTED, {k: v for k, v in found.items() if v != EXPECTED[k]})

# ---------------------------------------------------------------- a sitting rig with a waist skirt
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.frame_start, scene.frame_end = 1, 40
scene.render.fps = 30
rig = bpy.data.objects.new("Sitter", bpy.data.armatures.new("Sitter"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
hips = edit.new("DEF-spine.001")
hips.head, hips.tail = (0, 0, 0.95), (0, 0, 1.12)
for side, x in (("L", 0.09), ("R", -0.09)):
    for prefix in ("ORG", "DEF"):
        thigh = edit.new("%s-thigh.%s" % (prefix, side))
        thigh.head, thigh.tail, thigh.parent = (x, 0, 0.95), (x, 0, 0.55), hips
COLUMNS = 8
for column in range(COLUMNS):   # a skirt from the waist (17 cm above the hip joint), as on Laevatain
    angle = 2.0 * math.pi * column / COLUMNS - math.pi / 2.0   # column 0 in front (-Y)
    out = Vector((math.cos(angle), math.sin(angle), 0.0))
    previous = hips
    for row in range(3):
        bone = edit.new("スカート_%d_%d" % (row, column))
        bone.head = Vector((0, 0, 1.12 - 0.12 * row)) + out * (0.15 + 0.05 * row)
        bone.tail = Vector((0, 0, 1.00 - 0.12 * row)) + out * (0.20 + 0.05 * row)
        bone.parent = previous
        previous = bone
bpy.ops.object.mode_set(mode="OBJECT")
other = rig.data.collections.new("Other")
rig.data.collections.new("Clothes")
for bone in rig.data.bones:
    if bone.name.startswith("スカート"):
        other.assign(bone)
for bone in rig.pose.bones:
    bone.rotation_mode = "QUATERNION"

legs = bpy.data.meshes.new("Legs")   # thigh skin (the leg capsules measure it)
shape = bmesh.new()
for x in (0.09, -0.09):
    for ring in range(12):
        bmesh.ops.create_circle(shape, cap_ends=False, segments=16, radius=0.07,
                                matrix=Matrix.Translation((x, 0, 0.55 + 0.035 * ring)))
shape.to_mesh(legs)
shape.free()
body = bpy.data.objects.new("Legs", legs)
scene.collection.objects.link(body)
body.parent = rig
body.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()

# ---------------------------------------------------------------- B. follow about the chain's own head
check("B before: the skirt sits in Other, no clothes chain", sway_spring.chains(rig, "CLOTHES") == [])
count = skirt_follow.apply(scene, rig, True)
front = "スカート_0_0"
check("B Skirt Follows Legs files the skirt itself and follows with the front chains",
      count >= 3 and front in skirt_follow.helpers(rig),
      (count, sorted(skirt_follow.helpers(rig))))
rest_axis = (rig.data.bones[front].tail_local - rig.data.bones[front].head_local).normalized()
thigh = rig.pose.bones["ORG-thigh.L"]
other_thigh = rig.pose.bones["ORG-thigh.R"]
for bone in (thigh, other_thigh):   # sitting: both thighs forward, 80 degrees
    bone.rotation_quaternion = Matrix.Rotation(math.radians(-80), 4, "X").to_quaternion()
bpy.context.view_layer.update()
pose = rig.pose.bones[front]
axis = (pose.tail - pose.head).normalized()
turned = math.degrees(rest_axis.angle(axis))
check("B the front chain turns towards the raised thighs (>= 35 deg)", turned >= 35.0, "%.1f deg" % turned)
check("B the front chain turns forward (towards -Y), like the thighs", axis.y < rest_axis.y - 0.3, tuple(axis))

# ---------------------------------------------------------------- C. rings
chains_now = sway_spring.chains(rig, "CLOTHES")
bones = [bone for chain in chains_now for bone in chain]
rings = sway_spring.skirt_rings(chains_now, {bone.name: index for index, bone in enumerate(bones)})
check("C a following skirt keeps its rings (every neighbour pair at every depth)", len(rings) == COLUMNS * 3,
      len(rings))

# ---------------------------------------------------------------- D. other objects
skirt_follow.apply(scene, rig, False)
for bone in (thigh, other_thigh):
    bone.rotation_quaternion = (1, 0, 0, 0)
bpy.context.view_layer.update()


def make_box(name, centre, size):
    mesh = bpy.data.meshes.new(name)
    shape = bmesh.new()
    bmesh.ops.create_cube(shape, size=1.0)
    shape.to_mesh(mesh)
    shape.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location, obj.scale = centre, size
    return obj


seat = make_box("Seat", (0.0, 0.25, 0.86), (0.6, 0.3, 0.04))   # a still board behind the hips, 12 cm below the waist
mover = make_box("Mover", (0.0, -0.25, 0.86), (0.6, 0.3, 0.04))   # one in front that is keyed: not an obstacle
mover.keyframe_insert("location", frame=1)
mover.location.x += 0.01
mover.keyframe_insert("location", frame=40)
bpy.context.view_layer.update()
names = {obj.name for obj in sway_spring.obstacle_objects(scene)}
check("D obstacles: the still seat only (not the keyed board, not the character's own mesh)", names == {"Seat"}, names)


def lowest_back(on):
    sway_spring.clear_spring(rig, "CLOTHES")
    scene.ky_spring_collide_scene = on
    scene.frame_set(1)
    sway_spring.bake_spring(rig, scene, "CLOTHES", 1, 40, *sway_spring.PRESETS["CLOTH"], collide=True)
    worst = 9.0
    for frame in (1, 20, 40):
        scene.frame_set(frame)
        for column in range(COLUMNS):
            for row in range(3):
                bone = rig.pose.bones["スカート_%d_%d" % (row, column)]
                tip = rig.matrix_world @ bone.tail
                if 0.12 < tip.y < 0.38 and abs(tip.x) < 0.28:   # over the seat
                    worst = min(worst, tip.z)
    return worst


top = 0.86 + 0.02
off = lowest_back(False)
on = lowest_back(True)
check("D without Collide with Objects the back of the skirt goes through the seat", off < top - 0.03, "%.3f" % off)
check("D with it on the back of the skirt stays on top of the seat (>= 0.5 cm above)", on >= top + 0.005,
      "%.3f (top %.3f)" % (on, top))

# ---------------------------------------------------------------- E. no shimmer on the seat (Kyoushvi: "riak air")
pts = []
for frame in range(1, 41):
    scene.frame_set(frame)
    pts.append([tuple(rig.matrix_world @ b.tail) for b in rig.pose.bones if b.name.startswith("スカート")])
pts = np.array(pts)
acc = np.linalg.norm(pts[2:] - 2.0 * pts[1:-1] + pts[:-2], axis=2)
check("E a still body: the skirt lying on and over the seat stays still (largest change of speed < 0.5 mm/frame²)",
      acc.max() < 0.0005, "%.2f mm" % (acc.max() * 1000))

# ---------------------------------------------------------------- F. Breeze on a long skirt
sway_spring.clear_spring(rig, "CLOTHES")
scene.ky_sway_strength, scene.ky_sway_speed = 1.0, 1.0
sway_spring.add_sway(rig, "CLOTHES", 1.0, 1.0, scene)
waves = {b.name: [float(v) for v in b["ky_sway_wave"]] for b in rig.pose.bones if "ky_sway_wave" in b}
chain_total = sum(waves["スカート_%d_0" % row][0] for row in range(3))
hair_total = sway_spring._SWAY_ANGLE * sway_spring._SWAY_CHAIN
check("F a chain never swings more in all than a 4-bone lock", chain_total <= hair_total + 1e-9,
      (round(chain_total, 4), round(hair_total, 4)))
phases = [waves["スカート_0_%d" % column][2] for column in range(COLUMNS)]
steps = [abs(math.remainder(phases[(c + 1) % COLUMNS] - phases[c], 2.0 * math.pi)) for c in range(COLUMNS)]
check("F a skirt sways as one ring (neighbouring chains <= 1/6 swing apart)", max(steps) <= math.pi / 3.0 + 1e-6,
      [round(v, 2) for v in steps])


def amplitude_of(name):
    expression = rig.animation_data.drivers.find('pose.bones["%s"].rotation_quaternion' % name, index=1).driver.expression
    return float(expression.split("*")[0])


before = amplitude_of("スカート_2_3")
scene.ky_sway_strength = 0.0
zero = amplitude_of("スカート_2_3")
scene.ky_sway_strength = 0.5
half = amplitude_of("スカート_2_3")
check("F Strength changes a sway already made, also back from 0 (no Make Sway again)",
      zero == 0.0 and abs(half - before * 0.5) < 2e-5, (before, zero, half))
sway_spring.remove_sway(rig, "CLOTHES", scene)

failed = [name for name, ok in RESULTS if not ok]
print("R8: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
sys.exit(1 if failed else 0)
