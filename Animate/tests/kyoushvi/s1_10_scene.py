# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Synthetic finished setups and the Set Up Character host flow, for the S1-10 / S1-11 / S1-12 Blender tests.

Not a test itself. make_result() writes what the isolated worker of a game's setup saves (one collection: a rig with
gacha_game, a skinned mesh whose toon material is fed by a base colour texture, an outline modifier and a light empty
read by a geometry nodes modifier); run_setup() ends a setup the way Set Up Character ends one: isolation_service.
_poll_job with the worker's status, log and result file and a finished stand-in process.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(tempfile.mkdtemp(prefix="s1_setup_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []
SHOT_FPS = 30   # D-6: the Shot frame rate a first character gets (written here, not read from the code)


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


def enable():
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)


def png(path, colour=(0.8, 0.6, 0.5, 1.0)):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = bpy.data.images.new("tmp_" + path.stem, 4, 4)
    image.pixels = list(colour) * 16
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def shader_group(name, inputs, outputs=(("Shader", "NodeSocketShader"),)):
    group = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, "ShaderNodeTree")
    if not group.interface.items_tree:
        for socket, kind in inputs:
            group.interface.new_socket(socket, in_out="INPUT", socket_type=kind)
        for socket, kind in outputs:
            group.interface.new_socket(socket, in_out="OUTPUT", socket_type=kind)
    return group


def geometry_group(name, object_inputs=()):
    group = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, "GeometryNodeTree")
    if not group.interface.items_tree:
        group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        for socket in object_inputs:
            group.interface.new_socket(socket, in_out="INPUT", socket_type="NodeSocketObject")
        group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        group_in, group_out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
        group.links.new(group_in.outputs[0], group_out.inputs[0])
    return group


def toon_material(name, game, texture):
    """A material as each game's setup leaves it, as far as Look and Fast preview read it."""
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    for node in list(tree.nodes):
        if node.type != "OUTPUT_MATERIAL":
            tree.nodes.remove(node)
    output = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    image = tree.nodes.new("ShaderNodeTexImage")
    image.name = "Base Color"     # Gustling's node name, which Jonn's materials take their textures by
    image.image = bpy.data.images.load(str(texture), check_existing=True)
    socket = {"WUTHERING_WAVES": "Base Color", "ARKNIGHTS_ENDFIELD": "_D(sRGB)R.G.B"}.get(game, "Base Color")
    toon = tree.nodes.new("ShaderNodeGroup")
    toon.node_tree = shader_group({"WUTHERING_WAVES": "WW - Main", "ARKNIGHTS_ENDFIELD": "Endfield_PBRToonBase"}
                                  .get(game, "NTE Toon Base"), [(socket, "NodeSocketColor")])
    if game == "ARKNIGHTS_ENDFIELD":
        hue = tree.nodes.new("ShaderNodeHueSaturation")
        tree.links.new(image.outputs[0], hue.inputs["Color"])
        tree.links.new(hue.outputs[0], toon.inputs[socket])
    else:
        tree.links.new(image.outputs[0], toon.inputs[socket])
    tree.links.new(toon.outputs[0], output.inputs["Surface"])
    if game == "WUTHERING_WAVES":   # Gustling's shared light group, used by every WuWa material
        shared = bpy.data.node_groups.get("Global Material Properties Main")
        if shared is None:
            shared = shader_group("Global Material Properties Main", (),
                                  (("Light Colour", "NodeSocketColor"), ("Ambient Colour", "NodeSocketColor")))
            rgb, out = shared.nodes.new("ShaderNodeRGB"), shared.nodes.new("NodeGroupOutput")
            shared.links.new(rgb.outputs[0], out.inputs["Light Colour"])
            shared.links.new(rgb.outputs[0], out.inputs["Ambient Colour"])
        tree.nodes.new("ShaderNodeGroup").node_tree = shared
    return material


def eye_material(name, strength=2.0):
    """A WuWa eye material: Gustling's 'WW - Eye' group with its own Emission Strength."""
    material = bpy.data.materials.new(name)
    group = shader_group("WW - Eye", [("Emission Strength", "NodeSocketFloat")])
    node = material.node_tree.nodes.new("ShaderNodeGroup")
    node.node_tree = group
    node.inputs["Emission Strength"].default_value = strength
    output = next(n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL")
    for other in [n for n in material.node_tree.nodes if n not in (node, output)]:
        material.node_tree.nodes.remove(other)
    material.node_tree.links.new(node.outputs[0], output.inputs["Surface"])
    return material


def make_result(name, game, tagged=True, texture=None, eye=False, depth=0.0):
    """<name>_result.blend with collection <name>: what the worker of a <game> setup saves. tagged=False leaves the
    rig without gacha_game; `texture` is the path of the base colour file to use (default: a real 4 x 4 PNG);
    eye=True adds a WuWa eye material; depth > 0 gives the body that many metres along Y (the default body is a flat
    triangle, which no other character's box can stand inside)."""
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    rig = bpy.data.objects.new("RIG-" + name, bpy.data.armatures.new("RIG-" + name))
    collection.objects.link(rig)
    rig["gacha_character"] = name
    if tagged:
        rig["gacha_game"] = game
    mesh = bpy.data.meshes.new(name + "Body")
    if depth > 0.0:
        mesh.from_pydata([(0, 0, 0), (0.4, 0, 0), (0, 0, 1.6), (0.2, depth, 0.8)], [], [(0, 1, 2), (0, 1, 3)])
    else:
        mesh.from_pydata([(0, 0, 0), (0.4, 0, 0), (0, 0, 1.6)], [], [(0, 1, 2)])
    body = bpy.data.objects.new(name + "Body", mesh)
    collection.objects.link(body)
    body.parent = rig
    body.modifiers.new("Armature", "ARMATURE").object = rig
    if texture is None:
        texture = WORK / "characters" / name / ("T_%s_D.png" % name)
        png(texture)
    mesh.materials.append(toon_material("M_%s_Body" % name, game, texture))
    if eye:
        mesh.materials.append(eye_material("M_%s_Eye" % name))
    light = bpy.data.objects.new("Light Direction", None)
    collection.objects.link(light)
    light.location = (0.0, -2.0, 2.0)
    vectors = body.modifiers.new("Light Vectors", "NODES")
    vectors.node_group = geometry_group("Light Vectors", ("Light Direction",))
    from setup_wizard.utils.modifier_utils import set_modifier_property
    item = next(i for i in vectors.node_group.interface.items_tree if i.name == "Light Direction")
    set_modifier_property(vectors, item.identifier, light)
    body.modifiers.new("WW - Outlines", "NODES").node_group = geometry_group("WW - Outlines")
    path = WORK / "results" / ("%s_result.blend" % name)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(path), {collection}, fake_user=True)
    return path


def finished_process():
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process


def make_job(name, game, result, is_archive=False, process=None):
    """The host's record of a setup job (isolation_service._ACTIVE_JOB), its status and log written as the worker
    writes them. `process` defaults to one that has finished."""
    job = WORK / "jobs" / name
    job.mkdir(parents=True, exist_ok=True)
    status = job / "status.json"
    status.write_text(json.dumps({
        "state": "SUCCESS", "message": "Setup completed successfully.", "collections": [name], "loose_objects": [],
        "game_type": game, "steps": [{"name": "import_outlines", "state": "done"}],
        "audit": {"missing_images": [], "unreadable_images": [], "invalid_drivers": {"count": 0, "examples": []}}}),
        encoding="utf-8")
    log = job / "isolated_blender.log"
    log.write_text("[GACHA SETUP WORKER] done\n", encoding="utf-8")
    return {
        "process": process or finished_process(), "status_path": str(status), "result_path": str(result),
        "job_dir": str(job), "log_path": str(log), "log_handle": open(log.with_suffix(".host"), "w"),
        "originating_scene_name": bpy.context.scene.name, "game_type": game, "is_archive": is_archive,
        "character_directory": str(WORK / "characters" / name)}


def run_setup(name, game, result, is_archive=False):
    """End a setup the way Set Up Character ends one: _poll_job with the worker's status, log and result file."""
    from setup_wizard.services.isolation import isolation_service
    isolation_service._ACTIVE_JOB = make_job(name, game, result, is_archive)
    bpy.context.scene.gacha_setup_is_running = True
    isolation_service._poll_job()
    return bpy.data.objects.get("RIG-" + name)


def scene_facts(scene):
    from setup_wizard.kyoushvi import scene_guard
    render, view = scene.render, scene.view_settings
    image = render.image_settings
    return {
        "fps": (render.fps, round(render.fps_base, 5)),
        "colour": (view.view_transform, view.look, round(view.exposure, 4), round(view.gamma, 4),
                   scene.display_settings.display_device),
        "alpha": render.film_transparent,
        "eevee": (scene.eevee.use_shadows, scene.eevee.use_raytracing, scene.eevee.ray_tracing_method),
        "compositor": (scene.use_nodes, render.use_compositing,
                       scene.compositing_node_group.name if scene.compositing_node_group else "",
                       scene_guard.tree_hash(scene.compositing_node_group)),
        "world": (scene.world.name if scene.world else "", scene_guard.world_hash(scene.world)),
        "output": (render.filepath, image.media_type, image.file_format, image.color_mode),
    }


def character_facts(rig):
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import scene_guard
    scene = bpy.context.scene
    facts = {}
    for obj in pm.character_meshes(scene, [rig]):
        facts[obj.name] = (tuple(s.material.name if s.material else "" for s in obj.material_slots),
                           tuple((m.name, m.type, m.show_viewport, m.show_render) for m in obj.modifiers),
                           tuple(scene_guard.tree_hash(s.material.node_tree) for s in obj.material_slots
                                 if s.material and not s.material.name.startswith("KY_Low_")))
    lights = [o for o in rig.users_collection[0].all_objects if o.type == "EMPTY"]
    facts["lights"] = tuple(tuple(round(v, 4) for row in o.matrix_world for v in row) for o in lights)
    return facts


def light_turn(scene, rig):
    """Degrees the rig's light empty is turned about Z from where the setup left it."""
    from setup_wizard.kyoushvi import shot_extras
    from mathutils import Matrix
    light = shot_extras.light_objects(scene, rig)[0]
    stored = list(light.get("ky_light_rest", [v for row in light.matrix_world for v in row]))
    rest = Matrix([stored[0:4], stored[4:8], stored[8:12], stored[12:16]])
    a = rest.col[1].xy.normalized()
    b = light.matrix_world.col[1].xy.normalized()
    return math.degrees(math.atan2(a.x * b.y - a.y * b.x, a.dot(b)))


def tint_of(rig):
    """The light colour multiplying rig's base colour (tint node), or its WuWa shared group's light multiply."""
    from setup_wizard.kyoushvi import look
    from setup_wizard.kyoushvi import performance_mode as pm
    scene = bpy.context.scene
    for obj in pm.character_meshes(scene, [rig]):
        for slot in obj.material_slots:
            material = slot.material
            if material is None or material.name.startswith("KY_Low_"):
                continue
            for node in material.node_tree.nodes:
                if node.name.startswith("KY Look Tint"):
                    return tuple(round(v, 4) for v in node.inputs[7].default_value[:3])
                if node.type == "GROUP" and node.node_tree and look._base(node.node_tree.name) == \
                        "Global Material Properties Main":
                    multiply = node.node_tree.nodes.get("KY Look Light Colour")
                    if multiply is not None:
                        return tuple(round(v, 4) for v in multiply.inputs[7].default_value[:3])
    return None


def activity_texts():
    from setup_wizard.kyoushvi import activity
    return [record["text"] for record in activity.history()]
