# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-21: Apply NoTables aims the character's light as NoTables' file does (Kyoushvi, 6 Dec 2026: "terlihat pucat ...
rambutnya tidak akurat").

Measured against Tangtang's file in Goo Engine: the file's light comes from Turn +6.5 deg, Height +39 deg (its
'Tangtang LC' - 'Tangtang LF'), a set-up character's light from the front at Height 0, which lit the hair and the
cloth evenly (character MAE 17.35; with the file's direction 5.91). Spec: docs/kyoushvi/specs/X-21.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_21_notables_light_blender.py
"""
import importlib.util
import math
import os
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import light_aim, notables_shader, shader_choice  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402

FILE_TURN, FILE_HEIGHT = 6.5, 39.0     # Tangtang's file (6 Dec 2026)
CLOSE = 0.5                            # degrees


def stand_in_with_light(path, light=True):
    """X-11's stand-in file plus, in its scene, the file's light pair 'Tangtang LC' / 'Tangtang LF'. Saved as a copy of
    this session while it holds only the file's data (bpy.data.libraries.write crashes on a scene, X-20)."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for datablock in list(target.materials) + list(target.node_groups):
        datablock.use_fake_user = True
    empties = []
    if light:
        # as Tangtang's file: LC / LF follow an animated 'Tangtang Light' through Child Of constraints, so only the
        # evaluated scene knows where they are (the saved rotation is not the keyed one)
        lamp = bpy.data.objects.new("Tangtang Light", None)
        bpy.context.scene.collection.objects.link(lamp)
        lamp.rotation_euler = (math.radians(-FILE_HEIGHT), 0.0, math.radians(FILE_TURN))
        lamp.keyframe_insert("rotation_euler", frame=1)
        lamp.rotation_euler = (0.0, 0.0, 0.0)
        empties.append(lamp)
        for name, where in (("Tangtang LF", (0.0, 0.5, 0.0)), ("Tangtang LC", (0.0, 0.5 - 0.74, 0.0))):
            empty = bpy.data.objects.new(name, None)
            empty.location = where
            follow = empty.constraints.new("CHILD_OF")
            follow.target = lamp
            bpy.context.scene.collection.objects.link(empty)
            follow.inverse_matrix = Matrix.Identity(4)   # setting the target set an inverse that cancels the lamp
            follow.set_inverse_pending = False
            empties.append(empty)
        bpy.context.scene.frame_current = 1
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)
    for empty in empties:
        bpy.data.objects.remove(empty)
    for action in [a for a in bpy.data.actions if a.users == 0]:
        bpy.data.actions.remove(action)
    for material in target.materials:
        bpy.data.materials.remove(material)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)


def character_light(rig):
    """AKE's light: a 'Light' empty beside the rig with LC in front of LF (light from the front, Height 0)."""
    collection = rig.users_collection[0]
    light = bpy.data.objects.new("Light", None)
    light.location = (-0.234, 0.194, 1.494)
    collection.objects.link(light)
    for name, y in (("LC", -0.5), ("LF", 0.5)):
        child = bpy.data.objects.new(name, None)
        child.parent = light
        child.location = (0.0, y, 0.0)
        collection.objects.link(child)
    bpy.context.view_layer.update()
    return light


def aimed(light):
    turn, height = light_aim.turn_height(light_aim.direction(light))
    return round(math.degrees(turn), 2), round(math.degrees(height), 2)


def near(found, wanted):
    return abs(found[0] - wanted[0]) < CLOSE and abs(found[1] - wanted[1]) < CLOSE


def switch(scene, rig, choice):
    scene.ky_shader_endfield = choice
    message = shader_choice.switch(bpy.context, rig)
    bpy.context.view_layer.update()
    return message


def main():
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene
    read_light = getattr(notables_shader, "read_light", None)
    check("X-21 notables_shader can read the file's light", read_light is not None)

    plain = x11.WORK / "plain" / "Tangtang plain.blend"
    stand_in_with_light(plain, light=False)
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    stand_in_with_light(tt_file)
    if read_light is not None:
        found = read_light(str(tt_file))
        angles = tuple(math.degrees(v) for v in light_aim.turn_height(Vector(found))) if found else None
        check("X-21 the file's light is read from its LC - LF",
              angles is not None and near(angles, (FILE_TURN, FILE_HEIGHT)), angles)
        check("X-21 a file without an LC / LF pair has no light", read_light(str(plain)) is None, read_light(str(plain)))

    rig, _meshes = x11.character()
    light = character_light(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    before = aimed(light)
    basis = [list(row) for row in light.matrix_basis]
    check("X-21 the set-up light comes from the front at Height 0", near(before, (0.0, 0.0)), before)

    notables_shader.remember_file(str(tt_file))
    message = switch(scene, rig, "NOTABLES")
    check("X-21 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    check("X-21 Apply aims the light as NoTables' file", near(aimed(light), (FILE_TURN, FILE_HEIGHT)), aimed(light))
    check("X-21 the Apply message says where the light comes from", "light from NoTables' file" in message, message)

    message = switch(scene, rig, "BUILT_IN")
    check("X-21 back to AKE", rig.get(shader_choice.APPLIED) != "NOTABLES", message)
    check("X-21 back to AKE aims the light as before", near(aimed(light), before), aimed(light))
    check("X-21 back to AKE puts the light empty back exactly",
          all(abs(a - b) < 1e-4 for r1, r2 in zip(light.matrix_basis, basis) for a, b in zip(r1, r2)))

    # a light the user turned after Apply stays theirs
    switch(scene, rig, "NOTABLES")
    light_aim.aim(light, math.radians(30.0), math.radians(10.0))
    bpy.context.view_layer.update()
    switch(scene, rig, "BUILT_IN")
    check("X-21 a light the user turned after Apply stays", near(aimed(light), (30.0, 10.0)), aimed(light))

    # a light the user moved (not turned) after Apply stays where they put it
    light_aim.aim(light, 0.0, 0.0)
    switch(scene, rig, "NOTABLES")
    light.location.z += 0.25
    bpy.context.view_layer.update()
    moved = light.location.z
    switch(scene, rig, "BUILT_IN")
    check("X-21 a light the user moved after Apply stays", abs(light.location.z - moved) < 1e-5, light.location.z)

    # an animated light keeps its keys
    light_aim.aim(light, 0.0, 0.0)
    light.keyframe_insert("rotation_euler", frame=scene.frame_current)
    bpy.context.view_layer.update()
    message = switch(scene, rig, "NOTABLES")
    check("X-21 Apply leaves an animated light", near(aimed(light), (0.0, 0.0)), aimed(light))
    check("X-21 the Apply message says the animated light was left", "animated" in message, message)
    switch(scene, rig, "BUILT_IN")
    light.animation_data_clear()

    # a NoTables file with no light pair leaves the light
    notables_shader.remember_file(str(plain))
    light_aim.aim(light, math.radians(-20.0), math.radians(5.0))
    bpy.context.view_layer.update()
    message = switch(scene, rig, "NOTABLES")
    check("X-21 a file with no light leaves the character's light", near(aimed(light), (-20.0, 5.0)), aimed(light))
    switch(scene, rig, "BUILT_IN")

    # a light that cannot be read still applies the materials and names the problem
    real = notables_shader._light_direction

    def broken(_scene):
        raise RuntimeError("test light read")
    notables_shader._light_direction = broken
    notables_shader._SCENE_CACHE.clear()
    notables_shader.remember_file(str(tt_file))
    try:
        message = switch(scene, rig, "NOTABLES")
    finally:
        notables_shader._light_direction = real
        notables_shader._SCENE_CACHE.clear()
    check("X-21 an unreadable light still applies NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    check("X-21 the message names the unreadable light", "could not be read (test light read)" in message, message)
    check("X-21 an unreadable light leaves the character's light", near(aimed(light), (-20.0, 5.0)), aimed(light))
    switch(scene, rig, "BUILT_IN")

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
