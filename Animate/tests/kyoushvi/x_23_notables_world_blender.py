# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-23: Apply NoTables lights the scene with NoTables' world, as the file does in Goo Engine.

Measured on Tangtang (6 Dec 2026): the file's world 'ENDFIELD CHARACTER WORLD' lights with a packed HDR (the camera
sees a flat grey); with it instead of the setup's world, hair 9.57 -> 3.42 and face 7.07 -> 2.46 against Goo.
Spec: docs/kyoushvi/specs/X-23.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_23_notables_world_blender.py
"""
import importlib.util
import json
import os
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_shader, shader_choice, shot_extras  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402

FILE_WORLD = "ENDFIELD CHARACTER WORLD"
HDR = "photo_studio_01_1k.hdr"
KEPT = "ky_shader_kept"


def stand_in_with_world(path):
    """X-11's stand-in file whose scene is lit by a world of its own: a flat grey for the camera, a packed image
    for the light (as Tangtang's file)."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for datablock in list(target.materials) + list(target.node_groups):
        datablock.use_fake_user = True
    world = bpy.data.worlds.new(FILE_WORLD)
    tree = world.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputWorld")
    seen, lit = tree.nodes.new("ShaderNodeBackground"), tree.nodes.new("ShaderNodeBackground")
    seen.inputs[0].default_value = (0.0588, 0.0588, 0.0588, 1.0)
    lit.inputs[1].default_value = 0.345
    image = bpy.data.images.new(HDR, 8, 4, float_buffer=True)
    image.pack()
    texture = tree.nodes.new("ShaderNodeTexEnvironment")
    texture.image = image
    path_node, mix = tree.nodes.new("ShaderNodeLightPath"), tree.nodes.new("ShaderNodeMixShader")
    tree.links.new(texture.outputs["Color"], lit.inputs[0])
    tree.links.new(path_node.outputs["Is Camera Ray"], mix.inputs[0])
    tree.links.new(lit.outputs[0], mix.inputs[1])
    tree.links.new(seen.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], output.inputs["Surface"])
    scene = bpy.context.scene
    own = scene.world
    scene.world = world
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)
    scene.world = own
    bpy.data.worlds.remove(world)
    bpy.data.images.remove(image)
    for material in target.materials:
        bpy.data.materials.remove(material)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)


def second_character():
    rig = bpy.data.objects.new("Lumi", bpy.data.armatures.new("Lumi"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    material = x11.append_ake(["hair_01"])[0]
    material.name = "Avatar_PMX_Hair.002"
    obj = bpy.data.objects.new("Lumi hair", bpy.data.meshes.new("Lumi hair"))
    obj.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    obj.data.materials.append(material)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    bpy.context.scene.collection.objects.link(obj)
    return rig


def switch(scene, rig, choice):
    scene.ky_shader_endfield = choice
    bpy.context.view_layer.objects.active = rig
    return shader_choice.switch(bpy.context, rig)


def file_worlds():
    return sorted(w.name for w in bpy.data.worlds if w.get("ky_notables_world"))


def file_images():
    # local ones: the fixture's append leaves the file's library behind, so reading its scene links a copy too
    return sorted(i.name for i in bpy.data.images if i.name.startswith(HDR) and i.library is None)


def main():
    shader_choice.register()
    ake.register_ake_properties()
    # set_background names the output after the Shot format (shorts_ready's property, not registered here)
    bpy.types.Scene.ky_shot_format = bpy.props.StringProperty(default="9:16")
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    stand_in_with_world(tt_file)
    own = scene.world
    check("X-23 the scene starts with its own world", own is not None and not own.use_fake_user,
          own.name if own else None)

    rig, _meshes = x11.character()
    notables_shader.remember_file(str(tt_file))
    message = switch(scene, rig, "NOTABLES")
    check("X-23 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    world = scene.world
    check("X-23 Apply lights the scene with NoTables' world",
          world is not None and world.name.startswith(FILE_WORLD) and world.get("ky_notables_world"),
          world.name if world else None)
    check("X-23 the world brings its packed image along", file_images() and all(
        bpy.data.images[n].get("ky_notables") for n in file_images()), file_images())
    check("X-23 the scene's own world is kept while NoTables' is on (tagged fake user)",
          bpy.data.worlds.get(own.name) is not None and own.use_fake_user and own.get(KEPT), own.use_fake_user)
    check("X-23 the Apply message names the world", "world from NoTables' file" in message, message)

    lumi = second_character()
    message = switch(scene, lumi, "NOTABLES")
    check("X-23 a second character with the same file uses the same world",
          file_worlds() == [world.name] and scene.world == world, (file_worlds(), scene.world.name))
    switch(scene, lumi, "BUILT_IN")
    check("X-23 back to AKE for one character keeps the world while another still uses NoTables",
          scene.world == world, scene.world.name)

    switch(scene, rig, "BUILT_IN")
    check("X-23 back to AKE gives the scene its own world again", scene.world == own, scene.world.name)
    check("X-23 ... and lets go of its fake user", not own.use_fake_user and KEPT not in own, own.use_fake_user)
    check("X-23 ... and removes NoTables' world and its image", not file_worlds() and not file_images(),
          (file_worlds(), file_images()))

    switch(scene, rig, "NOTABLES")
    mine = bpy.data.worlds.new("Mine")
    scene.world = mine
    switch(scene, rig, "BUILT_IN")
    check("X-23 a world the user picked after Apply stays after back to AKE", scene.world == mine, scene.world.name)
    check("X-23 ... and the kept world is let go", not own.use_fake_user and KEPT not in own, own.use_fake_user)
    scene.world = own

    shot_extras.set_background(scene, "SOLID")
    background = scene.world
    message = switch(scene, rig, "NOTABLES")
    check("X-23 a Solid Shot background keeps its world on Apply",
          background is not None and background.name == shot_extras.WORLD_NAME and scene.world == background,
          scene.world.name)
    check("X-23 ... and the Apply message says so", "Shot background" in message, message)
    switch(scene, rig, "BUILT_IN")
    shot_extras.set_background(scene, "KEEP")
    check("X-23 the Shot background's Keep gives the own world back", scene.world == own, scene.world.name)

    switch(scene, rig, "NOTABLES")
    shot_extras.set_background(scene, "SOLID")
    switch(scene, rig, "BUILT_IN")
    check("X-23 Background on top of NoTables' world: the own world keeps its fake user till Keep gives it back",
          own.use_fake_user, own.use_fake_user)
    shot_extras.set_background(scene, "KEEP")
    check("X-23 Background on top of NoTables' world: Keep after back to AKE gives the own world",
          scene.world == own, scene.world.name if scene.world else None)
    check("X-23 ... and NoTables' world is gone", not file_worlds(), file_worlds())

    # XIYAG's bridge notes the scene's look (its world too) on its first use, here on top of NoTables' world
    switch(scene, rig, "NOTABLES")
    scene["ky_shader_scene_look"] = json.dumps({"world": scene.world.name})
    switch(scene, rig, "BUILT_IN")
    noted = json.loads(scene["ky_shader_scene_look"]).get("world")
    check("X-23 back to AKE gives the look XIYAG noted the own world, not NoTables' (deleted)",
          noted == own.name, noted)
    del scene["ky_shader_scene_look"]

    temp = bpy.data.worlds.new("Temp")
    scene.world = temp
    switch(scene, rig, "NOTABLES")
    bpy.data.worlds.remove(temp)
    left = scene.world.name
    scene["ky_shader_scene_look"] = json.dumps({"world": left})
    switch(scene, rig, "BUILT_IN")
    check("X-23 the scene's own world deleted meanwhile: back to AKE leaves NoTables' world, never none",
          scene.world is not None and scene.world.get("ky_notables_world"), scene.world)
    noted = json.loads(scene["ky_shader_scene_look"]).get("world")
    check("X-23 ... and the look XIYAG noted keeps naming that world", noted == left, noted)
    del scene["ky_shader_scene_look"]
    switch(scene, rig, "NOTABLES")
    switch(scene, rig, "BUILT_IN")
    check("X-23 Apply and back to AKE again on that scene keep NoTables' world, never none",
          scene.world is not None and scene.world.name == left, scene.world)
    scene.world = own
    for world in [w for w in bpy.data.worlds if w.get("ky_notables_world")]:
        bpy.data.worlds.remove(world)

    del bpy.types.Scene.ky_shot_format
    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
