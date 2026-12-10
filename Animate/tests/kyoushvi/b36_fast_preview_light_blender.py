# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-36: the light empty turns the character's shading in Fast preview (and the hair in the Full look).

Bug: docs/kyoushvi/BUGS.md B-36. Fast preview swapped every character material for a flat emission of its base
texture, so moving or rotating the light empty ("Light", "Light Direction") changed nothing in the viewport. Its
light materials now get a two-tone toon term whose direction comes from the empty through drivers on one shared
node group. Endfield setups also left the light modifier off the hair (Full look): Use Light Direction adds it.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/b36_fast_preview_light_blender.py

Synthetic part (no game assets; renders 8x8 px with Cycles on the CPU, no GPU needed):
T1  Fast preview finds the light empty; the character's light materials share one group, driven by the empty
T2  the driven direction is the empty's -Z axis, and follows a rotation, a turning parent and keyframes
T3  what the light material renders: base texture lit at Front, base texture x SHADOW_TINT with the light behind,
    also on an animated frame
T4  a character without a light empty keeps the flat emission
T5  renders keep the full look; switching on twice keeps one group
T6  Full look leaves nothing behind (no group, no light material, no driver reading the empty)
T7  Use Light Direction gives a part without the AKE light modifier its own (the hair, B-36)
Harness part (Yvonne, Endfield; R36_SKIP_HARNESS=1 or no file skips it, the file is never saved):
H1  the Fast preview direction equals the LightDirection the game's Light modifier computes (same axis)
H2  rotating Light flips it; Full look leaves nothing behind
H3  Use Light Direction gives the hair the Light modifier: hair LightDirection = body LightDirection
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
work = Path(tempfile.mkdtemp(prefix="b36_light_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))  # never the user's own config folder
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
YVONNE = HARNESS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import look  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

check("S0 the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)
GROUP_NAME = getattr(pm, "LIGHT_GROUP_NAME", "KY Fast Light")
TINT = np.array(getattr(pm, "SHADOW_TINT", (0.72, 0.66, 0.80)))


def light_groups():
    return [g for g in bpy.data.node_groups if g.name.startswith(GROUP_NAME)]


def driven_direction(group):
    node = group.nodes.get(getattr(pm, "LIGHT_NODE", "Light Direction"))
    return Vector([s.default_value for s in node.inputs[:3]]) if node is not None else None


def minus_z(obj):
    return -obj.matrix_world.col[2].xyz.normalized()


def close(a, b, limit=1e-3):
    return a is not None and b is not None and (Vector(a) - Vector(b)).length < limit


def every_driver():
    """(owner, data path, variable targets) of every driver in the file."""
    found = []
    for collection in (bpy.data.objects, bpy.data.materials, bpy.data.node_groups, bpy.data.meshes,
                       bpy.data.scenes, bpy.data.worlds, bpy.data.armatures, bpy.data.shape_keys):
        for block in collection:
            holders = [block, getattr(block, "node_tree", None)]
            for holder in holders:
                data = getattr(holder, "animation_data", None) if holder is not None else None
                for curve in (data.drivers if data else ()):
                    targets = [t.id for v in curve.driver.variables for t in v.targets]
                    found.append((holder.name, curve.data_path, targets))
    return found


def group_node_of(material):
    return next((n for n in material.node_tree.nodes if n.type == "GROUP" and n.node_tree
                 and n.node_tree.name.startswith(GROUP_NAME)), None)


# ---------------------------------------------------------------- synthetic scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
scene = bpy.context.scene
texture_path = work / "T_body_D.png"
writer = bpy.data.images.new("writer", 4, 4)
writer.generated_color = (0.8, 0.45, 0.25, 1.0)
writer.save(filepath=str(texture_path))
bpy.data.images.remove(writer)
texture = bpy.data.images.load(str(texture_path))


def textured_material(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = texture
    node.interpolation = "Closest"
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    return material


def quad(name, rig, collection, material, x=0.0, size=1.0):
    """A square facing the camera (normal -Y), skinned to the rig."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x - size, 0, -size), (x + size, 0, -size), (x + size, 0, size), (x - size, 0, size)], [],
                     [(0, 1, 2, 3)])
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    return obj


def character(name):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    rig = bpy.data.objects.new(name + "Rig", bpy.data.armatures.new(name + "Rig"))
    collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    return rig, collection


rig, hero = character("Hero")
body = quad("Body", rig, hero, textured_material("BodyMat"))
hair = quad("Hair", rig, hero, textured_material("HairMat"), x=0.0, size=0.2)
hair.location.z = 3.0  # out of the camera's view
light = bpy.data.objects.new("Light", None)
light.empty_display_type = "SINGLE_ARROW"
light.rotation_euler = (math.radians(-90), 0.0, 0.0)  # as the AKE preset leaves it: -Z towards the camera
hero.objects.link(light)
stranger_rig, stranger = character("Stranger")
stranger_body = quad("StrangerBody", stranger_rig, stranger, textured_material("StrangerMat"), x=5.0)

camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
camera.data.type = "ORTHO"
camera.data.ortho_scale = 1.0
camera.location = (0.0, -5.0, 0.0)
camera.rotation_euler = (math.radians(90), 0.0, 0.0)
scene.collection.objects.link(camera)
scene.camera = camera
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 1
scene.cycles.use_denoising = False
scene.render.resolution_x = scene.render.resolution_y = 8
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "OPEN_EXR"
scene.view_settings.view_transform = "Standard"
scene.frame_start, scene.frame_end = 1, 10
bpy.context.view_layer.update()
texture_linear = np.array(texture.pixels[:3])  # sRGB as stored
texture_linear = np.where(texture_linear <= 0.04045, texture_linear / 12.92, ((texture_linear + 0.055) / 1.055) ** 2.4)


def render(name):
    """Mean RGB of a render (linear, scene-referred: EXR)."""
    scene.render.filepath = str(work / (name + ".exr"))
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(work / (name + ".exr")), check_existing=False)
    pixels = np.array(image.pixels[:]).reshape(-1, 4)[:, :3]
    bpy.data.images.remove(image)
    return pixels.mean(axis=0)


def viewport_look(on=True):
    """Renders see the Fast preview look only through its viewport-only override: show it for a render."""
    for obj in (body, stranger_body):
        override = obj.modifiers.get(pm.MODIFIER_NAME)
        if override is not None:
            override.show_render = on


counts_before = (len(bpy.data.materials), len(bpy.data.node_groups))
drivers_before = every_driver()
light_matrix_before = light.matrix_world.copy()
full_render = render("full_off")

# ---------------------------------------------------------------- T1 Fast preview finds the light
summary = pm.enable(scene)
bpy.context.view_layer.update()
groups = light_groups()
low_body = next((m for m in bpy.data.materials if m.get("ky_perf_source") == "BodyMat"), None)
low_hair = next((m for m in bpy.data.materials if m.get("ky_perf_source") == "HairMat"), None)
low_stranger = next((m for m in bpy.data.materials if m.get("ky_perf_source") == "StrangerMat"), None)
check("T1 Fast preview finds the character's light empty", summary.get("lights") == 1, summary)
check("T1 one light group, shared by the character's light materials (not one per material)",
      len(groups) == 1 and low_body is not None and low_hair is not None
      and group_node_of(low_body) is not None and group_node_of(low_hair) is not None
      and group_node_of(low_body).node_tree == group_node_of(low_hair).node_tree == groups[0],
      [g.name for g in groups])
drivers = groups[0].animation_data.drivers if groups and groups[0].animation_data else []
check("T1 the group's light direction is driven by the empty: three drivers that run without Python",
      len(drivers) == 3 and all(d.driver.is_valid and d.driver.is_simple_expression for d in drivers)
      and all(t.id == light for d in drivers for v in d.driver.variables for t in v.targets),
      [(d.data_path, d.driver.expression) for d in drivers])
check("T1 no driver on any light material",
      not any(m.node_tree.animation_data and m.node_tree.animation_data.drivers for m in (low_body, low_hair)
              if m is not None))
count = sum(len(n.node_tree.nodes) for n in [group_node_of(low_body)] if n is not None)
print("METRIC b36.group_nodes %d" % count, flush=True)
print("METRIC b36.light_material_nodes %d" % (len(low_body.node_tree.nodes) if low_body else -1), flush=True)

# ---------------------------------------------------------------- T2 the direction follows the empty, live
group = groups[0] if groups else None
check("T2 the driven direction is the empty's -Z (the axis the games' shaders read)",
      group is not None and close(driven_direction(group), minus_z(light)),
      (driven_direction(group) if group else None, minus_z(light)))
viewport_look(True)
front = render("front")
light.rotation_euler.z = math.radians(180)
bpy.context.view_layer.update()
check("T2 rotating the empty turns the light without switching Fast preview again",
      group is not None and close(driven_direction(group), minus_z(light)) and minus_z(light).y > 0.99,
      driven_direction(group) if group else None)
back = render("back")
light.rotation_euler.z = 0.0
pivot = bpy.data.objects.new("Pivot", None)
hero.objects.link(pivot)
light.parent = pivot
pivot.rotation_euler.z = math.radians(90)
bpy.context.view_layer.update()
check("T2 a parent turning the empty turns the light too",
      group is not None and close(driven_direction(group), minus_z(light)) and abs(minus_z(light).x) > 0.99,
      (driven_direction(group) if group else None, minus_z(light)))
light.parent = None
bpy.data.objects.remove(pivot, do_unlink=True)
light.matrix_world = light_matrix_before
light.keyframe_insert("rotation_euler", frame=1)
light.rotation_euler.z = math.radians(180)
light.keyframe_insert("rotation_euler", frame=10)
scene.frame_set(10)
at_ten = driven_direction(group) if group else None
animated_back = render("animated_back")
scene.frame_set(1)
check("T2 keyframes on the empty turn the light on playback (frame 10 from behind, frame 1 in front)",
      group is not None and close(at_ten, (0, 1, 0)) and close(driven_direction(group), (0, -1, 0)),
      (at_ten, driven_direction(group) if group else None))
animated_front = render("animated_front")
light.animation_data_clear()
light.matrix_world = light_matrix_before
bpy.context.view_layer.update()

# ---------------------------------------------------------------- T3 what the light material renders
print("METRIC b36.front_rgb %s back_rgb %s texture_rgb %s" % (np.round(front, 4), np.round(back, 4),
                                                              np.round(texture_linear, 4)), flush=True)
check("T3 light in front: the light material shows the base texture as before",
      np.allclose(front, texture_linear, atol=0.01), (front, texture_linear))
check("T3 light behind: base texture x shadow tint", np.allclose(back, texture_linear * TINT, atol=0.01),
      (back, texture_linear * TINT))
check("T3 an animated light renders the same as a turned one",
      np.allclose(animated_back, back, atol=0.005) and np.allclose(animated_front, front, atol=0.005),
      (animated_back, animated_front))

# ---------------------------------------------------------------- T4 no light empty: flat as before
check("T4 a character without a light empty keeps the flat emission",
      low_stranger is not None and group_node_of(low_stranger) is None
      and any(n.type == "EMISSION" for n in low_stranger.node_tree.nodes))

# ---------------------------------------------------------------- T5 renders, re-apply
viewport_look(False)
check("T5 a render with Fast preview on keeps the full look (the override is viewport only)",
      np.allclose(render("full_on"), full_render, atol=1e-5))
pm.enable(scene)
check("T5 switching Fast preview on twice keeps one light group", len(light_groups()) == 1,
      [g.name for g in light_groups()])

# ---------------------------------------------------------------- T6 Full look leaves nothing behind
problems = pm.disable(scene)
bpy.context.view_layer.update()
check("T6 Full look reports no problem", problems == [], problems)
check("T6 nothing Fast preview made is left: no light group, no light material, same datablock counts",
      not light_groups() and not any(m.name.startswith(pm.LOW_PREFIX) for m in bpy.data.materials)
      and (len(bpy.data.materials), len(bpy.data.node_groups)) == counts_before,
      ((len(bpy.data.materials), len(bpy.data.node_groups)), counts_before))
check("T6 no driver is left anywhere (none reads the light empty)", every_driver() == drivers_before,
      every_driver())
check("T6 the light empty itself is untouched", light.animation_data is None
      and all(close(a, b, 1e-6) for a, b in zip(light.matrix_world, light_matrix_before)))

# ---------------------------------------------------------------- T7 Full look: a part without the light modifier
light_ng = bpy.data.node_groups.new("Light", "GeometryNodeTree")
light_ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
light_ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
store = light_ng.nodes.new("GeometryNodeStoreNamedAttribute")
store.data_type = "FLOAT_VECTOR"
store.inputs["Name"].default_value = "LightDirection"
light_ng.links.new(light_ng.nodes.new("NodeGroupInput").outputs[0], store.inputs["Geometry"])
light_ng.links.new(store.outputs["Geometry"], light_ng.nodes.new("NodeGroupOutput").inputs[0])
for material in (bpy.data.materials["BodyMat"], bpy.data.materials["HairMat"]):
    attribute = material.node_tree.nodes.new("ShaderNodeAttribute")
    attribute.attribute_type = "GEOMETRY"
    attribute.attribute_name = "LightDirection"
body.modifiers.new("Light", "NODES").node_group = light_ng
body.modifiers.new("Outlines", "NODES")
hair.modifiers.new("Outlines", "NODES")
unlit = getattr(look, "unlit_meshes", lambda _scene, _rig: [])(scene, rig)
check("T7 Look sees the hair without the AKE light modifier and offers Use Light Direction",
      [mesh.name for mesh, _source in unlit] == ["Hair"] and look.light_missing(scene, rig), unlit)
changed = look.prepare_light(scene, rig)
order = [m.name for m in hair.modifiers]
check("T7 Use Light Direction gives the hair the light modifier, after its Armature",
      order == ["Armature", "Light", "Outlines"] and hair.modifiers["Light"].node_group == light_ng,
      (changed, order))
check("T7 nothing is left to plug in and a second call changes nothing",
      not look.light_missing(scene, rig) and look.prepare_light(scene, rig) == [])


# ---------------------------------------------------------------- harness: Yvonne (Endfield)
def light_direction(obj):
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    attribute = data.attributes.get("LightDirection")
    return Vector(attribute.data[0].vector) if attribute is not None and len(attribute.data) else None


def harness():
    if os.environ.get("R36_SKIP_HARNESS") == "1":
        print("SKIP harness part (R36_SKIP_HARNESS=1)", flush=True)
        return
    if not YVONNE.is_file():
        print("SKIP harness part (no %s)" % YVONNE, flush=True)
        return
    bpy.ops.wm.open_mainfile(filepath=str(YVONNE), load_ui=False)
    scene = bpy.context.scene
    rig = pm.find_characters(scene)[0]
    meshes = pm.character_meshes(scene, [rig])
    body = next(m for m in meshes if "body" in m.name.lower())
    hair = next(m for m in meshes if "hair_01" in m.name.lower())
    light = bpy.data.objects["Light"]
    light.rotation_euler = (math.radians(-60), math.radians(20), math.radians(35))  # every component counts
    bpy.context.view_layer.update()
    game_direction = light_direction(body)
    counts = (len(bpy.data.materials), len(bpy.data.node_groups))
    flags = {m.name: [(x.name, x.show_viewport, x.show_render) for x in m.modifiers] for m in meshes}
    drivers = every_driver()

    summary = pm.enable(scene)
    bpy.context.view_layer.update()
    groups = light_groups()
    lows = [m for m in bpy.data.materials if m.get("ky_perf_source") is not None]
    check("H1 Yvonne: Fast preview follows her light empty with one group",
          summary.get("lights") == 1 and len(groups) == 1 and lows and all(group_node_of(m) for m in lows),
          (summary, len(lows)))
    check("H1 its direction is the LightDirection the game's Light modifier computes (same axis)",
          groups and close(driven_direction(groups[0]), game_direction), (game_direction,
                                                                          groups and driven_direction(groups[0])))
    light.rotation_euler.z += math.radians(180)
    bpy.context.view_layer.update()
    check("H2 rotating Light turns it", groups and close(driven_direction(groups[0]), minus_z(light))
          and not close(driven_direction(groups[0]), game_direction), groups and driven_direction(groups[0]))
    light.rotation_euler.z -= math.radians(180)
    problems = pm.disable(scene)
    bpy.context.view_layer.update()
    check("H2 Full look leaves nothing behind on Yvonne",
          not problems and (len(bpy.data.materials), len(bpy.data.node_groups)) == counts
          and every_driver() == drivers
          and {m.name: [(x.name, x.show_viewport, x.show_render) for x in m.modifiers] for m in meshes} == flags,
          (problems, (len(bpy.data.materials), len(bpy.data.node_groups)), counts))

    before = light_direction(hair)
    offered = look.light_missing(scene, rig)
    changed = look.prepare_light(scene, rig)
    bpy.context.view_layer.update()
    check("H3 Use Light Direction is offered for Yvonne's hair and gives it the Light modifier",
          before is None and offered and "Light" in hair.modifiers, (before, offered, changed))
    check("H3 the hair now reads the same light direction as the body",
          close(light_direction(hair), light_direction(body)), (light_direction(hair), light_direction(body)))


harness()
failed = [name for name, ok in RESULTS if not ok]
print("B-36 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
