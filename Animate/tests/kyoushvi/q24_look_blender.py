# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-24 wiring on synthetic characters: viewport compositor choice, Tint cap and its migration, NTE light direction.

Spec: docs/kyoushvi/specs/Q-24.md. Findings SETUP-12, SETUP-15. No game assets: the pictures themselves (viewport vs
F12, Nanally's Left/Right and Back) are measured in q24_viewport_windowed.py and q24_light_harness_blender.py.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q24_look_blender.py

The NTE-like character copies the shape of YH Shader's wiring as read from Nanally's file: a Light Vectors modifier
whose light object input is empty and whose face outputs (FM, LR) have no attribute name, a face group with an
unconnected Face Factor group next to a lit/shadow mix whose Factor is free, and a Dot Creation group with NdotV,
L and V outputs. A WuWa-like character has only its compositor and shared light group.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Euler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q24_look_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
TINT_LIMIT = 1.3   # ROADMAP-10 Q-24 / SETUP-15 fix: "cap Brightness at about 1.3 and rename it Tint"


def character(scene, name, game):
    rig = bpy.data.objects.new(name + "Rig", bpy.data.armatures.new(name + "Rig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = game
    mesh = bpy.data.meshes.new(name + "Body")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    body = bpy.data.objects.new(name + "Body", mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    return rig, body


def shader_group(name, inputs, outputs):
    group = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for socket, kind in inputs:
        group.interface.new_socket(socket, in_out="INPUT", socket_type=kind)
    for socket, kind in outputs:
        group.interface.new_socket(socket, in_out="OUTPUT", socket_type=kind)
    group.nodes.new("NodeGroupInput")
    group.nodes.new("NodeGroupOutput")
    return group


def nte_character(scene):
    rig, body = character(scene, "Nte", "NEVERNESS_TO_EVERNESS")
    vectors = bpy.data.node_groups.new("Light Vectors", "GeometryNodeTree")
    vectors.interface.new_socket("几何体", in_out="INPUT", socket_type="NodeSocketGeometry")
    vectors.interface.new_socket("光照方向", in_out="INPUT", socket_type="NodeSocketObject")
    vectors.interface.new_socket("头部原点", in_out="INPUT", socket_type="NodeSocketObject")
    vectors.interface.new_socket("几何体", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for name in ("lightDir", "FM", "LR"):
        vectors.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketVector")
    group_in, group_out = vectors.nodes.new("NodeGroupInput"), vectors.nodes.new("NodeGroupOutput")
    vectors.links.new(group_in.outputs[0], group_out.inputs[0])
    light_info = vectors.nodes.new("GeometryNodeObjectInfo")
    vectors.links.new(group_in.outputs["光照方向"], light_info.inputs["Object"])
    vectors.links.new(light_info.outputs["Rotation"], group_out.inputs["lightDir"])
    for name, axis in (("FM", (0.0, 1.0, 0.0)), ("LR", (0.0, 0.0, -1.0))):   # YH Shader's: Object input left empty
        info = vectors.nodes.new("GeometryNodeObjectInfo")
        info.name = "Face info " + name
        base = vectors.nodes.new("ShaderNodeCombineXYZ")
        base.inputs[0].default_value, base.inputs[1].default_value, base.inputs[2].default_value = axis
        turn = vectors.nodes.new("ShaderNodeVectorRotate")
        turn.rotation_type = "EULER_XYZ"
        vectors.links.new(base.outputs[0], turn.inputs["Vector"])
        vectors.links.new(info.outputs["Rotation"], turn.inputs["Rotation"])
        unit = vectors.nodes.new("ShaderNodeVectorMath")
        unit.operation = "NORMALIZE"
        vectors.links.new(turn.outputs[0], unit.inputs[0])
        vectors.links.new(unit.outputs[0], group_out.inputs[name])
    modifier = body.modifiers.new("Light Vectors - 灯光矢量", "NODES")
    modifier.node_group = vectors
    light_dir = next(i.identifier for i in vectors.interface.items_tree if i.name == "lightDir")
    getattr(modifier.properties.outputs, light_dir).attribute_name = "lightDir"   # named in Nanally's file too

    dot = shader_group("Dot Creation Main", [], [("NdotV", "NodeSocketFloat"), ("NdotL", "NodeSocketFloat"),
                                                 ("L", "NodeSocketVector"), ("V", "NodeSocketVector")])
    attribute = dot.nodes.new("ShaderNodeAttribute")
    attribute.attribute_name = "lightDir"
    factor = shader_group("Face Factor Main", [], [("FACE SDF", "NodeSocketFloat")])
    for name in ("FM", "LR"):
        factor.nodes.new("ShaderNodeAttribute").attribute_name = name
    face = shader_group("异环-面部", [("Color", "NodeSocketColor")], [("Result", "NodeSocketColor")])
    face_in = next(n for n in face.nodes if n.type == "GROUP_INPUT")
    face_out = next(n for n in face.nodes if n.type == "GROUP_OUTPUT")
    lit, shadow = face.nodes.new("ShaderNodeHueSaturation"), face.nodes.new("ShaderNodeHueSaturation")
    shadow.inputs["Value"].default_value = 0.75
    for node in (lit, shadow):
        face.links.new(face_in.outputs[0], node.inputs["Color"])
    mix = face.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MIX"
    mix.inputs["Factor"].default_value = 1.0
    face.links.new(shadow.outputs[0], mix.inputs[6])
    face.links.new(lit.outputs[0], mix.inputs[7])
    face.links.new(mix.outputs[2], face_out.inputs[0])
    face.nodes.new("ShaderNodeGroup").node_tree = factor
    shading = face.nodes.new("ShaderNodeGroup")
    shading.node_tree = dot
    material = bpy.data.materials.new("MI_nte_face")
    tree = material.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = face
    tree.links.new(texture.outputs[0], node.inputs[0])
    output = tree.nodes.get("Material Output") or tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs[0], output.inputs["Surface"])
    body.data.materials.append(material)
    return rig, body, modifier, face, mix


def wuwa_compositor(scene):
    group = bpy.data.node_groups.new("Compositing Nodetree", "CompositorNodeTree")
    group.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers = group.nodes.new("CompositorNodeRLayers")
    output = group.nodes.new("NodeGroupOutput")
    group.links.new(layers.outputs["Image"], output.inputs[0])
    scene.compositing_node_group = group
    scene.render.use_compositing = True
    return group, layers, output


def switch(scene, fast):
    """What the Full look | Fast preview switch does to the scene, then a depsgraph update (the views follow it)."""
    scene.ky_perf_enabled = fast
    scene.update_tag()
    bpy.context.view_layer.update()


def view_3d_spaces():
    return [space for window in bpy.context.window_manager.windows for area in window.screen.areas
            for space in area.spaces if space.type == "VIEW_3D"]


def round_trips(scene, views):
    """C13-C15 (merged review #1): Fast preview and back gives each view the setting it had, with and without the
    game's post-process (the review's probe: Always came back Disabled, or Camera with a game compositor)."""
    def trip(start):
        for space in views:
            space.shading.use_compositor = start
        bpy.context.view_layer.update()
        switch(scene, True)
        during = [space.shading.use_compositor for space in views]
        switch(scene, False)
        return during, [space.shading.use_compositor for space in views]

    scene.render.use_compositing = False   # no game post-process: Full look leaves the views as the user set them
    scene.update_tag()
    bpy.context.view_layer.update()
    for start in ("ALWAYS", "CAMERA"):
        during, after = trip(start)
        gate.check("C13 no game post-process: %s -> Fast preview (off) -> Full look gives %s back" % (
            start.title(), start.title()), set(during) == {"DISABLED"} and set(after) == {start}, (during, after))
    scene.render.use_compositing = True
    scene.update_tag()
    bpy.context.view_layer.update()
    for start in ("ALWAYS", "CAMERA", "DISABLED"):
        during, after = trip(start)
        gate.check("C14 with the game's post-process: %s -> Fast preview (off) -> Full look gives %s back" % (
            start.title(), start.title()), set(during) == {"DISABLED"} and set(after) == {start}, (during, after))
    for space in views:
        space.shading.use_compositor = "CAMERA"
    bpy.context.view_layer.update()
    switch(scene, True)
    views[0].shading.use_compositor = "ALWAYS"   # the user's own choice while Fast preview is on
    switch(scene, False)
    gate.check("C15 a view the user changed during Fast preview keeps the user's choice in Full look",
               views[0].shading.use_compositor == "ALWAYS", views[0].shading.use_compositor)


def place_checks(scene):
    """P1-P2 (LOW 5, review 26 Nov): the value Fast preview keeps goes back to the 3D view it was taken from, not to
    whatever view is at its old place on the screen now. Giving the 3D view's area another editor during Fast preview
    moves the view in the area's editor list (before: Full look lost its Always); splitting, joining and swapping
    areas need a window (P2 checks the matching on the places such moves leave)."""
    from setup_wizard.kyoushvi import look
    screen = bpy.context.window_manager.windows[0].screen
    scene.render.use_compositing = False   # no game post-process: Full look gives each view exactly its value back
    scene.update_tag()
    bpy.context.view_layer.update()
    area = next(a for a in screen.areas if a.type == "VIEW_3D")
    view = area.spaces[0]
    pointer = view.as_pointer()
    view.shading.use_compositor = "ALWAYS"
    bpy.context.view_layer.update()
    switch(scene, True)
    during = view.shading.use_compositor
    area.type = "IMAGE_EDITOR"   # the user's own layout change while Fast preview is on
    switch(scene, False)
    hidden = view.shading.use_compositor   # the 3D view is still in the area, behind the Image Editor
    area.type = "VIEW_3D"
    back = area.spaces[0]
    gate.check("P1 a 3D view whose area got another editor during Fast preview gets its own Always back in Full "
               "look (the view moved from place 0 to 1 in its area)",
               during == "DISABLED" and back.as_pointer() == pointer and hidden == "ALWAYS"
               and back.shading.use_compositor == "ALWAYS",
               (during, hidden, back.shading.use_compositor, back.as_pointer() == pointer))
    scene.render.use_compositing = True
    scene.update_tag()
    bpy.context.view_layer.update()

    match = getattr(look, "match_saved", None)
    record = {"saved": {"2/0": "CAMERA", "3/0": "ALWAYS"}, "at": {"2/0": "111", "3/0": "222"}}
    swapped = match(record, [("2/0", "222"), ("3/0", "111")]) if match else None   # areas 2 and 3 swapped
    joined = match(record, [("2/0", "222")]) if match else None                    # area 2 joined: 3 moved to 2
    opened = match({"saved": record["saved"]}, [("2/0", "900"), ("3/0", "901")]) if match else None
    gate.check("P2 a kept value goes to its own view after areas are swapped or joined (the view now at its old "
               "place gets none), and by place in a file just opened",
               swapped == {"222": "ALWAYS", "111": "CAMERA"} and joined == {"222": "ALWAYS"}
               and opened == {"900": "CAMERA", "901": "ALWAYS"}, (swapped, joined, opened))


def reopen(path, prepare):
    """Save the file with the views as prepare(screens, views) leaves them and open it again (load_post runs)."""
    prepare([window.screen for window in bpy.context.window_manager.windows], view_3d_spaces())
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True)
    return bpy.context.scene, view_3d_spaces()


def reopen_checks():
    """O1-O3 (merged review #2): opening a file keeps a view the user set to Disabled; a file saved in Fast preview
    gives its views back on Full look; a file from before the record (Q-24 as merged) gets the camera view once."""
    from setup_wizard.kyoushvi import look
    scene = bpy.context.scene
    if not look.game_compositor(scene):
        group = wuwa_compositor(scene)[0]
        group.nodes.new("CompositorNodeGroup").node_tree = bpy.data.node_groups.new("GranTurismoWrapper",
                                                                                   "CompositorNodeTree")
    switch(scene, False)

    def old_file(screens, views):
        for space in views:
            space.shading.use_compositor = "DISABLED"
        record = getattr(look, "_VIEW_RECORD", "")   # what Fast preview turned off (none before merged review #1)
        for screen in screens:
            if record and record in screen:
                del screen[record]

    scene, views = reopen(WORK / "views_before_record.blend", old_file)
    gate.check("O1 a file from before the record (Disabled views, the game's post-process): Full look gives the "
               "camera view once on opening it (as Q-24 did)", views and all(
                   space.shading.use_compositor == "CAMERA" for space in views),
               [space.shading.use_compositor for space in views])

    def user_disabled(_screens, views):
        views[0].shading.use_compositor = "DISABLED"

    scene, views = reopen(WORK / "views_user_disabled.blend", user_disabled)
    gate.check("O2 a view the user set to Disabled stays Disabled when the file is opened again (game post-process, "
               "Full look)", views and views[0].shading.use_compositor == "DISABLED",
               views[0].shading.use_compositor if views else None)

    def saved_in_fast_preview(_screens, views):
        views[0].shading.use_compositor = "ALWAYS"
        bpy.context.view_layer.update()
        switch(bpy.context.scene, True)

    scene, views = reopen(WORK / "views_fast_preview.blend", saved_in_fast_preview)
    during = views[0].shading.use_compositor if views else None
    switch(scene, False)
    gate.check("O3 saved in Fast preview: after opening, Full look gives the view's Always back",
               during == "DISABLED" and views[0].shading.use_compositor == "ALWAYS",
               (during, views[0].shading.use_compositor if views else None))


def main():
    invariants.enable_addon()
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    from setup_wizard.kyoushvi import look, migrate, shot_extras
    from setup_wizard.utils.modifier_utils import get_modifier_property

    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    # ------------------------------------------------ C: viewport compositor choice (SETUP-12)
    gate.check("C1 no compositor: Full look leaves the viewport as the user set it",
               look.viewport_compositor(scene) is None, look.viewport_compositor(scene))
    group, layers, output = wuwa_compositor(scene)
    gate.check("C2 a compositor that only passes the render through is not a game's post-process",
               not look.game_compositor(scene) and look.viewport_compositor(scene) is None)
    tone = group.nodes.new("CompositorNodeGroup")
    tone.node_tree = bpy.data.node_groups.new("GranTurismoWrapper", "CompositorNodeTree")
    gate.check("C3 Full look with the game's post-process: the camera view uses the compositor",
               look.game_compositor(scene) and look.viewport_compositor(scene) == "CAMERA",
               look.viewport_compositor(scene))
    scene.render.use_compositing = False
    gate.check("C4 compositing switched off for renders: the viewport is left alone too",
               look.viewport_compositor(scene) is None)
    scene.render.use_compositing = True
    scene.ky_perf_enabled = True
    gate.check("C5 Fast preview turns the viewport compositor off (GPU time on a 4 GB card)",
               look.viewport_compositor(scene) == "DISABLED")
    scene.ky_perf_enabled = False
    views = [space for window in bpy.context.window_manager.windows for area in window.screen.areas
             for space in area.spaces if space.type == "VIEW_3D"]
    gate.check("C6 the startup screen has a 3D view to switch (background runs keep the window data)", bool(views))
    for space in views:
        space.shading.use_compositor = "DISABLED"
    changed = look.sync_viewport_compositor(scene)
    gate.check("C6 Full look switches the 3D views showing this scene to the camera-view compositor",
               changed == len(views) and all(s.shading.use_compositor == "CAMERA" for s in views), changed)
    scene.ky_perf_enabled = True
    look.sync_viewport_compositor(scene)
    gate.check("C7 Fast preview switches them off", all(s.shading.use_compositor == "DISABLED" for s in views))
    scene.ky_perf_enabled = False
    views[0].shading.use_compositor = "ALWAYS"
    look.sync_viewport_compositor(scene)
    gate.check("C8 a view the user set to Always keeps it in Full look",
               views[0].shading.use_compositor == "ALWAYS", views[0].shading.use_compositor)
    other = bpy.data.scenes.new("Other")
    gate.check("C9 a scene not shown in any window changes no view", look.sync_viewport_compositor(other) == 0)
    bpy.data.scenes.remove(other)
    views[0].shading.use_compositor = "CAMERA"
    bpy.context.view_layer.update()                 # the handler notes the scene as it is now
    scene.ky_perf_enabled = True                    # what the Full look | Fast preview switch writes, and it
    scene.update_tag()                              # changes render settings too (Simplify), which tags the scene
    bpy.context.view_layer.update()
    gate.check("C10 the views follow the switch by themselves (depsgraph update, no call from the switch)",
               views[0].shading.use_compositor == "DISABLED", views[0].shading.use_compositor)
    scene.ky_perf_enabled = False
    scene.update_tag()
    bpy.context.view_layer.update()
    gate.check("C10 ... and back to the camera-view compositor in Full look",
               views[0].shading.use_compositor == "CAMERA", views[0].shading.use_compositor)
    views[0].shading.use_compositor = "DISABLED"
    scene.update_tag()
    bpy.context.view_layer.update()
    gate.check("C11 between switches the user's own choice stays", views[0].shading.use_compositor == "DISABLED")
    # Adding a character while Fast preview is on (hooks.after_append: disable -> apply_changed -> enable):
    scene.ky_perf_enabled = True
    scene.update_tag()
    bpy.context.view_layer.update()
    scene.ky_perf_enabled = False
    look.apply_changed(scene)
    scene.ky_perf_enabled = True
    scene.update_tag()
    bpy.context.view_layer.update()
    gate.check("C12 a temporary Full look sync during Fast preview (after_append) returns to Disabled",
               views[0].shading.use_compositor == "DISABLED", views[0].shading.use_compositor)
    scene.ky_perf_enabled = False
    scene.update_tag()
    bpy.context.view_layer.update()
    round_trips(scene, views)
    views[0].shading.use_compositor = "CAMERA"
    place_checks(scene)

    # ------------------------------------------------ T: Tint (SETUP-15 first step)
    prop = bpy.types.Scene.bl_rna.properties["ky_look_brightness"]
    gate.check("T1 the slider is called Tint and stops at %.1f" % TINT_LIMIT,
               prop.name == "Tint" and abs(prop.hard_max - TINT_LIMIT) < 1e-6, (prop.name, prop.hard_max))
    scene.ky_look_brightness = 2.0
    gate.check("T2 a value above the cap is held at it", abs(scene.ky_look_brightness - TINT_LIMIT) < 1e-6,
               scene.ky_look_brightness)
    gate.check("T3 every preset stays within the cap",
               all(scene.bl_rna.properties["ky_look_preset"].enum_items.get(name) is not None
                   for name in ("NEUTRAL", "WARM", "COOL", "NIGHT", "STUDIO")))
    for name in ("WARM", "COOL", "NIGHT", "STUDIO"):
        scene.ky_look_preset = name
        if scene.ky_look_brightness > TINT_LIMIT + 1e-6:
            gate.check("T3 preset %s within the cap" % name, False, scene.ky_look_brightness)
    scene.ky_look_preset = "NEUTRAL"

    # A file from before Q-24: Brightness 2.4 written into the nodes of an Endfield-like character.
    _rig, body = character(scene, "Old", "ARKNIGHTS_ENDFIELD")
    material = bpy.data.materials.new("M_old_cloth")
    tree = material.node_tree
    shader = bpy.data.node_groups.new("Endfield_PBRToonBase", "ShaderNodeTree")
    shader.interface.new_socket("_D(sRGB)R.G.B", in_out="INPUT", socket_type="NodeSocketColor")
    shader.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = shader
    texture = tree.nodes.new("ShaderNodeTexImage")
    tree.links.new(texture.outputs[0], node.inputs[0])
    body.data.materials.append(material)
    look.set_light(scene, (1.0, 1.0, 1.0), 2.4)       # what Brightness 2.4 left in the file
    tint = next(n for n in tree.nodes if n.name.startswith("KY Look Tint"))
    old = tuple(round(v, 4) for v in tint.inputs[7].default_value[:3])
    upgraded = migrate.upgrade()
    capped = tuple(round(v, 4) for v in tint.inputs[7].default_value[:3])
    gate.check("T4 opening an old file brings a tint above the cap down to it (migrate step 'look tint')",
               old == (2.4, 2.4, 2.4) and capped == (TINT_LIMIT,) * 3 and upgraded["counts"].get("look tint") == 1,
               (old, capped, upgraded["counts"]))
    gate.check("T5 the Activity line says so", "tint capped" in (upgraded.get("line") or ""), upgraded.get("line"))
    again = migrate.upgrade()
    gate.check("T6 the step runs once: a second load changes nothing", not again["counts"].get("look tint"),
               again["counts"])
    scene.ky_look_preset = "NEUTRAL"
    for obj in (body, _rig):
        bpy.data.objects.remove(obj, do_unlink=True)

    # ------------------------------------------------ L: NTE light direction (SETUP-15)
    from setup_wizard.kyoushvi import animate_ui
    from types import SimpleNamespace

    class _FakeLayout:
        def __init__(self, log=None):
            self.log = log if log is not None else {"operators": [], "props": []}
            self.enabled = True

        def operator(self, idname, **_kwargs):
            self.log["operators"].append(idname)
            return SimpleNamespace()

        def prop(self, _data, name, **_kwargs):
            self.log["props"].append((name, self.enabled))

        def __getattr__(self, _name):
            return lambda *_args, **_kwargs: _FakeLayout(self.log)

    rig, body, modifier, face, mix = nte_character(scene)
    scene.ky_character = rig
    ids = {item.name: item.identifier for item in modifier.node_group.interface.items_tree}
    gate.check("L0 before: the shot's light presets find no light on this character (F1.3 'Nanally: tidak ada')",
               shot_extras.light_objects(scene, rig) == [])
    gate.check("L1 Look sees that the shader can take a light direction", look.light_missing(scene, rig))
    before_draw = _FakeLayout()
    look.draw(before_draw, bpy.context)
    gate.check("L1 opening or drawing does not change the character (old files stay as they are until asked)",
               get_modifier_property(modifier, ids["光照方向"]) is None and not mix.inputs["Factor"].is_linked
               and not look.rim_trees(scene)
               and "kyoushvi.use_light_direction" in before_draw.log["operators"]
               and "ky_look_rim" not in [p for p, _e in before_draw.log["props"]])
    with bpy.context.temp_override(scene=scene):
        outcome = bpy.ops.kyoushvi.use_light_direction()
    after_draw = _FakeLayout()
    look.draw(after_draw, bpy.context)
    light = get_modifier_property(modifier, ids["光照方向"])
    gate.check("L2 Use Light Direction plugs a light object into the shader's own input",
               outcome == {"FINISHED"} and isinstance(light, bpy.types.Object) and light.name in scene.objects
               and "kyoushvi.use_light_direction" not in after_draw.log["operators"]
               and ("ky_look_rim", True) in after_draw.log["props"],
               (outcome, light, after_draw.log))
    # YH Shader.blend's Light Direction, read from the file (Z -15.6556 there): the same turn as below.
    yh = Euler((1.5708, 0.0, -15.6556)).to_matrix()
    gate.check("L2 the new light points like YH Shader's own Light Direction",
               light is not None and all(abs(a - b) < 1e-3 for row_a, row_b in zip(light.rotation_euler.to_matrix(), yh)
                                         for a, b in zip(row_a, row_b)), light and tuple(light.rotation_euler))
    names = [look.output_attribute(modifier, ids[n]) for n in ("lightDir", "FM", "LR")]
    gate.check("L3 the face attributes the shader reads get their names; lightDir keeps its own",
               names == ["lightDir", "FM", "LR"], names)
    vectors = modifier.node_group

    def fed_by(name):
        socket = vectors.nodes["Face info " + name].inputs["Object"]
        return socket.links[0].from_socket.name if socket.is_linked else None
    gate.check("L3 the face vectors turn with their objects: FM with the head, LR with the light",
               fed_by("FM") == "头部原点" and fed_by("LR") == "光照方向", (fed_by("FM"), fed_by("LR")))
    factor = next(n for n in face.nodes if n.type == "GROUP" and n.node_tree.name == "Face Factor Main")
    gate.check("L4 the face's own SDF shadow drives its lit/shadow mix",
               mix.inputs["Factor"].is_linked and mix.inputs["Factor"].links[0].from_node == factor)
    gate.check("L5 a rim light is added on top of the face colour, in the shared group",
               look.rim_trees(scene) == [face] and face.nodes.get("KY Look Rim Add") is not None)
    gate.check("L6 Left/Right/Back now find the light", shot_extras.light_objects(scene, rig) == [light],
               shot_extras.light_objects(scene, rig))
    gate.check("L7 nothing is left to plug in", not look.light_missing(scene, rig))
    gate.check("L7 a second call changes nothing", look.prepare_light(scene, rig) == [])
    record = json.loads(rig.get("ky_look_light", "{}"))
    gate.check("L8 the rig notes what was plugged in",
               record.get("schema") == 1 and record.get("light") == light.name and record.get("created") is True
               and record.get("attributes") == ["FM", "LR"], record)
    scene.ky_look_rim = 0.4
    gate.check("L9 the Rim slider sets the rim strength and Look's header offers Reset Look",
               abs(face.nodes["KY Look Rim Strength"].inputs[1].default_value - 0.4) < 1e-6
               and animate_ui.look_status(scene) == ("Rim 0.4", True), animate_ui.look_status(scene))
    scene.ky_look_preset = "WARM"
    warm = tuple(round(v, 3) for v in face.nodes["KY Look Rim Add"].inputs[7].default_value[:3])
    gate.check("L10 the rim takes the light colour", warm == tuple(round(v, 3) for v in scene.ky_look_color), warm)
    bpy.ops.kyoushvi.reset_look()
    gate.check("L11 Reset Look puts the rim back to 1 and white",
               abs(face.nodes["KY Look Rim Strength"].inputs[1].default_value - 1.0) < 1e-6
               and tuple(face.nodes["KY Look Rim Add"].inputs[7].default_value[:3]) == (1.0, 1.0, 1.0))
    rest = light.matrix_world.copy()
    scene.ky_shot_light = "LEFT"
    turned = light.matrix_world.copy()
    scene.ky_shot_light = "FRONT"

    def apart(a, b):
        return max(abs(x - y) for row_a, row_b in zip(a, b) for x, y in zip(row_a, row_b))
    gate.check("L12 Left turns the plugged-in light and Front puts it back",
               apart(turned, rest) > 0.5 and apart(light.matrix_world, rest) < 1e-5,
               (apart(turned, rest), apart(light.matrix_world, rest)))

    # A character whose light object exists but was taken out of the scene (Nanally's harness file).
    rig2, body2, modifier2, _face2, _mix2 = nte_character(scene)
    kept = bpy.data.objects.new("Light Direction", None)
    kept.rotation_euler = (1.5708, 0.0, -3.0892)
    from setup_wizard.utils.modifier_utils import set_modifier_property
    ids2 = {item.name: item.identifier for item in modifier2.node_group.interface.items_tree}
    set_modifier_property(modifier2, ids2["光照方向"], kept)
    gate.check("L13 a light object outside the scene counts as missing", look.light_missing(scene, rig2))
    scene.ky_character = rig2
    scene.ky_shot_light = "LEFT"
    with bpy.context.temp_override(scene=scene):
        bpy.ops.kyoushvi.use_light_direction()
    turned2 = kept.matrix_world.copy()
    scene.ky_shot_light = "FRONT"
    gate.check("L13 Use Light Direction brings that same object into the character's collection and turns it",
               get_modifier_property(modifier2, ids2["光照方向"]) == kept and kept.name in scene.objects
               and apart(turned2, kept.matrix_world) > 0.5, (kept.name, apart(turned2, kept.matrix_world)))
    gate.check("L14 a game without a light modifier is not offered the button",
               not look.light_missing(scene, None))


main()
reopen_checks()
gate.finish()
