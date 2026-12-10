# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-14: Turn and Height sliders aim the character's Light empty without knowing axes (Kyoushvi 4 Dec 2026, "Ya,
buatkan"). Spec: docs/kyoushvi/specs/X-14.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_14_light_aim_blender.py
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from setup_wizard.kyoushvi import light_aim  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def character(scene, name="x14"):
    """A rig and AKE's Light empty (rot -90 deg on X = light from the front) with LC / LF children."""
    collection = bpy.data.collections.new(name + " Character")
    scene.collection.children.link(collection)
    rig = bpy.data.objects.new(name + " Rig", bpy.data.armatures.new(name + " Rig"))
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    collection.objects.link(rig)
    light = bpy.data.objects.new("Light", None)
    light.location = (0.3, -0.2, 1.5)
    light.rotation_euler = (math.radians(-90), 0.0, 0.0)
    collection.objects.link(light)
    lc, lf = bpy.data.objects.new("LC", None), bpy.data.objects.new("LF", None)
    for empty, z in ((lc, 0.0), (lf, 1.0)):       # LF on the Light's +Z: LC - LF = the Light's -Z
        empty.parent = light
        empty.location = (0.0, 0.0, z)
        collection.objects.link(empty)
    return rig, light, lc, lf


def toward(lc, lf):
    bpy.context.view_layer.update()
    return (lc.matrix_world.translation - lf.matrix_world.translation).normalized()


def near(a, b, tol=0.01):
    return abs(a - b) < tol


def keys(light):
    action = light.animation_data.action if light.animation_data else None
    if action is None:
        return 0
    from setup_wizard.kyoushvi.anim_utils import action_fcurves
    return sum(len(fc.keyframe_points) for fc in action_fcurves(light) if fc.data_path == "rotation_euler")


def main():
    scene = bpy.context.scene
    for obj in list(scene.objects):     # the factory scene's own lamp is also called "Light"
        bpy.data.objects.remove(obj)
    light_aim.register()
    try:
        run(scene)
    finally:
        light_aim.unregister()
    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


def run(scene):
    rig, light, lc, lf = character(scene)
    bpy.context.view_layer.update()
    check("X-14 a the light starts from the front", toward(lc, lf).dot((0, -1, 0)) > 0.999, tuple(toward(lc, lf)))
    check("X-14 1 front light reads Turn 0, Height 0", near(rig.ky_light_turn, 0) and near(rig.ky_light_height, 0),
          (math.degrees(rig.ky_light_turn), math.degrees(rig.ky_light_height)))
    check("X-14 b the rig shows the sliders", light_aim.has_light(scene, rig))

    where = light.matrix_world.translation.copy()
    rig.ky_light_turn = math.radians(90)
    d = toward(lc, lf)
    check("X-14 2 Turn 90 = light from the right of the frame (+X)", d.dot((1, 0, 0)) > 0.999, tuple(d))
    check("X-14 2 ... Height stays 0", near(rig.ky_light_height, 0), math.degrees(rig.ky_light_height))
    check("X-14 5 Turn keeps the Light where it is", (light.matrix_world.translation - where).length < 1e-4)

    rig.ky_light_height = math.radians(45)
    d = toward(lc, lf)
    check("X-14 3 Height 45 = light from above at 45 deg", near(d.z, math.sin(math.radians(45)), 0.002)
          and d.x > 0.7 and abs(d.y) < 0.002, tuple(d))
    check("X-14 3 ... Turn stays 90", near(math.degrees(rig.ky_light_turn), 90, 0.1), math.degrees(rig.ky_light_turn))

    light.rotation_euler = (math.radians(-90), 0.0, math.radians(30))   # turned by hand
    bpy.context.view_layer.update()
    check("X-14 4 the sliders show a hand-turned Light (no stale value)",
          near(math.degrees(rig.ky_light_turn), 30, 0.1) and near(rig.ky_light_height, 0),
          (math.degrees(rig.ky_light_turn), math.degrees(rig.ky_light_height)))

    rig.ky_light_height = math.radians(120)
    check("X-14 6 Height stops at 89", near(math.degrees(rig.ky_light_height), 89, 0.1),
          math.degrees(rig.ky_light_height))
    rig.ky_light_height = 0.0
    check("X-14 c back to level", near(rig.ky_light_height, 0), math.degrees(rig.ky_light_height))

    bare = bpy.data.objects.new("x14 bare", bpy.data.armatures.new("x14 bare"))
    own = bpy.data.collections.new("x14 bare")
    scene.collection.children.link(own)
    own.objects.link(bare)
    bare.ky_light_turn = math.radians(40)
    check("X-14 7 no Light: no sliders, reads 0, setting does nothing", not light_aim.has_light(scene, bare)
          and bare.ky_light_turn == 0.0)

    settings = scene.tool_settings
    settings.use_keyframe_insert_auto = False
    rig.ky_light_turn = math.radians(10)
    check("X-14 8 no key without Auto Keying or animation", keys(light) == 0, keys(light))
    settings.use_keyframe_insert_auto = True
    scene.frame_set(5)
    rig.ky_light_turn = math.radians(20)
    check("X-14 8 Auto Keying on: Turn keys the Light's rotation", keys(light) == 3, keys(light))
    settings.use_keyframe_insert_auto = False
    scene.frame_set(15)
    rig.ky_light_turn = math.radians(-30)
    check("X-14 9 animated rotation: Turn keys it too (no snap back)", keys(light) == 6, keys(light))
    scene.frame_set(5)
    check("X-14 9 ... frame 5 still has its own direction", near(math.degrees(rig.ky_light_turn), 20, 0.1),
          math.degrees(rig.ky_light_turn))
    scene.frame_set(15)
    check("X-14 9 ... frame 15 keeps the new one", near(math.degrees(rig.ky_light_turn), -30, 0.1),
          math.degrees(rig.ky_light_turn))

    scene.frame_set(25)
    light_aim.key_direction(scene, rig)
    check("X-14 10 Key adds the Light's rotation at this frame", keys(light) == 9, keys(light))

    rig2, light2, lc2, lf2 = character(scene, "x14b")
    from setup_wizard.kyoushvi import shot_extras
    bpy.context.view_layer.update()
    pivot = light2.matrix_world.translation.copy()
    light2.matrix_world = (Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(60), 4, "Z")
                           @ Matrix.Translation(-pivot) @ light2.matrix_world)
    bpy.context.view_layer.update()
    check("X-14 11 the Shot preset Right (+60 on Z) reads Turn 60", near(math.degrees(rig2.ky_light_turn), 60, 0.1),
          math.degrees(rig2.ky_light_turn))
    check("X-14 d each rig reads its own Light", shot_extras.light_objects(scene, rig2) == [light2])


main()
