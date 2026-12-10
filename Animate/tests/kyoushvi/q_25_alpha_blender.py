# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-25 on synthetic objects through the three games' real compositors: does Background Alpha give a clean matte?

Spec: docs/kyoushvi/specs/Q-25.md. Finding SETUP-16. The compositor trees are the ones the setup builds today, from the
shader files shipped with the add-on (WuWa: GranTurismoWrapper from Gustling Waters.blend; Endfield: AKE.blend's
scene tree; NTE: YH Shader.blend's scene tree with bloom and its 6 px soft edge). The objects are three emissive
spheres (an outline-dark, a skin and a bright colour) whose anti-aliased rims are the partly covered pixels. Cycles on
the CPU, compositor on the CPU: no GPU lock needed.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_25_alpha_blender.py

Per game (wuwa, endfield, nte):
B   before: film transparent without Animate's Alpha (what every Alpha render gave until now), measured and printed
A1  Background Alpha keeps the render's own matte: alpha moved on at most 0.1 % of the covered pixels, no background
    pixel opaque, at most 0.1 % of the fully covered pixels see-through, at most 0.1 % of the empty pixels with a halo
A2  no dark fringe: at most 2 % of the edge pixels visibly (ΔL* 2) darker than the compositor's own mapping of their
    colour, and the median edge shift under ΔL* 1 either way
A3  away from the edges the picture is what the compositor gave before (under 1 % of the deep pixels change visibly)
A4  an opaque render through the patched tree is the opaque render through the game's tree (8-bit, one level)
A5  Keep gives the game's tree back exactly (same node/link hash, no Animate node, no record left)
A6  choosing Alpha twice adds the patch once
A7  a setup that rebuilds the compositor while Alpha is on: reapply_background puts the patch back
And once: N1 a compositor that only passes the render through is left alone; S1 the patch survives save + reopen and
Keep after reopening still restores the tree.
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi" / "qa"))
WORK = Path(tempfile.mkdtemp(prefix="q25_alpha_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

import numpy as np  # noqa: E402
import q24_look  # noqa: E402
import q25_alpha  # noqa: E402
from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
# Limits from SETUP-16's verify text ("clean matte, no dark fringe at 400 %"), see the spec: a clean matte is the
# render's own alpha (one 8-bit step of rounding, on all but 1 pixel in 1000); a fringe is a visible ΔL* of 2.
MATTE_SHARE = 0.001
DARK_SHARE = 0.02
MEDIAN_SHIFT = 1.0
DEEP_VISIBLE = 0.01
COLOURS = ((0.02, 0.02, 0.03), (0.62, 0.36, 0.26), (0.92, 0.86, 0.80))
METRICS = {}


def metric(name, value):
    METRICS[name] = value
    print("METRIC q25.%s %s" % (name, json.dumps(value)), flush=True)


def load(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    values = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return values.reshape(height, width, 4)[::-1]


def render(scene, name, compositing=True, transparent=True):
    settings = scene.render
    settings.use_compositing = compositing
    settings.film_transparent = transparent
    settings.image_settings.media_type = "IMAGE"
    settings.image_settings.file_format = "PNG"
    settings.image_settings.color_mode = "RGBA"
    settings.image_settings.color_depth = "8"
    settings.filepath = str(WORK / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    settings.use_compositing = True
    return load(WORK / (name + ".png"))


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    invariants.enable_addon()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    if hasattr(scene.render, "compositor_device"):
        scene.render.compositor_device = "CPU"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 192, 80, 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    world = bpy.data.worlds.new("Q-25 world")
    world.color = (0.05, 0.05, 0.05)
    scene.world = world
    for index, colour in enumerate(COLOURS):
        mesh = bpy.data.meshes.new("Q-25 sphere %d" % index)
        obj = bpy.data.objects.new(mesh.name, mesh)
        scene.collection.objects.link(obj)
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=0.45)
        bm.to_mesh(mesh)
        bm.free()
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        obj.location = (index - 1.0, 0.0, 0.0)
        material = bpy.data.materials.new("Q-25 colour %d" % index)
        tree = material.node_tree
        tree.nodes.clear()
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.inputs["Color"].default_value = (*colour, 1.0)
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(emission.outputs[0], output.inputs["Surface"])
        mesh.materials.append(material)
    camera = bpy.data.objects.new("Q-25 camera", bpy.data.cameras.new("Q-25 camera"))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 3.2
    camera.matrix_world = Matrix.Translation((0.0, -10.0, 0.0)) @ Matrix.Rotation(math.radians(90), 4, "X")
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.use_compositing = True
    return scene


def game_tree(scene, game):
    """The compositor the setup gives this game, built by the setup's own code."""
    from setup_wizard import misc_final_steps
    if game == "wuwa":
        misc_final_steps.setup_wuwa_compositor_nodes(scene=scene)
    elif game == "endfield":
        misc_final_steps.setup_ake_compositor_nodes(scene=scene)
    else:
        with bpy.context.temp_override(scene=scene):
            result = bpy.ops.neverness_to_everness.setup_compositor_nodes()
        if "FINISHED" not in result:
            raise RuntimeError("NTE compositor setup: %s" % result)
    scene.render.use_compositing = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    return scene.compositing_node_group


def animate_nodes(tree):
    from setup_wizard.kyoushvi import shot_extras
    return [node for node in tree.nodes if node.get(shot_extras.ALPHA_NODE_KEY)]


def level_diff(a, b):
    return int(np.abs(np.rint(a * 255.0) - np.rint(b * 255.0)).max())


def game(scene, name):
    from setup_wizard.kyoushvi import look, scene_guard, shot_extras
    tree = game_tree(scene, name)
    gate.check("%s G0 the setup built a game compositor" % name, look.game_compositor(scene), tree and tree.name)
    scene.ky_shot_background = "KEEP"
    original = scene_guard.tree_hash(scene.compositing_node_group)
    raw = render(scene, name + "_raw", compositing=False)
    before = render(scene, name + "_before")
    opaque_before = render(scene, name + "_opaque_before", transparent=False)
    matte_before, fringe_before = q25_alpha.matte(raw, before), q25_alpha.fringe(raw, before)
    metric(name + ".before.matte", q24_look.summary(matte_before))
    metric(name + ".before.fringe", q24_look.summary(fringe_before))

    scene.ky_shot_background = "TRANSPARENT"
    tree = scene.compositing_node_group
    patch = len(animate_nodes(tree))
    after = render(scene, name + "_after")
    matte, edge = q25_alpha.matte(raw, after), q25_alpha.fringe(raw, after)
    deep = q25_alpha.interior_change(before, after, raw)
    metric(name + ".after.matte", q24_look.summary(matte))
    metric(name + ".after.fringe", q24_look.summary(edge))
    metric(name + ".after.interior", q24_look.summary(deep))
    gate.check("%s A1 Alpha keeps the render's matte (alpha moved on <= 0.1 %% of covered pixels)" % name,
               matte["changed"] <= MATTE_SHARE, matte)
    gate.check("%s A1 ... no background pixel opaque, <= 0.1 %% see-through, <= 0.1 %% halo" % name,
               matte["background"] == 0.0 and matte["see_through"] <= MATTE_SHARE and matte["halo"] <= MATTE_SHARE,
               matte)
    gate.check("%s A2 no dark fringe (<= 2 %% of edge pixels ΔL* 2 darker, |median| < 1)" % name,
               edge["edge_pixels"] > 300 and edge["measured"] > 0.5 and edge["dark"] <= DARK_SHARE
               and abs(edge["median"]) < MEDIAN_SHIFT, edge)
    gate.check("%s A3 away from the edges the picture is unchanged (< 1 %% of deep pixels visibly)" % name,
               deep["pixels"] > 1000 and deep["visible"] < DEEP_VISIBLE, deep)

    opaque_after = render(scene, name + "_opaque_after", transparent=False)
    scene.render.film_transparent = True
    gate.check("%s A4 an opaque render through the patched tree is the game's opaque render" % name,
               level_diff(opaque_before, opaque_after) <= 1, level_diff(opaque_before, opaque_after))

    shot_extras.set_background(scene, "TRANSPARENT")   # the same choice again (an undo, a second setup)
    gate.check("%s A6 choosing Alpha twice adds the patch once" % name,
               patch > 0 and len(animate_nodes(scene.compositing_node_group)) == patch,
               (patch, len(animate_nodes(scene.compositing_node_group))))

    scene.ky_shot_background = "KEEP"
    tree = scene.compositing_node_group
    gate.check("%s A5 Keep gives the game's tree back exactly" % name,
               scene_guard.tree_hash(tree) == original and not animate_nodes(tree)
               and shot_extras.ALPHA_PATCH_KEY not in tree, (scene_guard.tree_hash(tree), original))

    scene.ky_shot_background = "TRANSPARENT"
    tree = game_tree(scene, name)   # a second setup rebuilds the compositor while Alpha is on
    rebuilt_hash = scene_guard.tree_hash(tree)
    scene.render.film_transparent = True
    redone = scene_guard.reapply_background(scene)
    again = q25_alpha.matte(raw, render(scene, name + "_rebuilt"))
    scene.ky_shot_background = "KEEP"
    gate.check("%s A7 after a rebuilt compositor, reapply_background puts the patch back (and Keep takes it out)"
               % name, redone == "Alpha output" and again["changed"] <= MATTE_SHARE
               and scene_guard.tree_hash(scene.compositing_node_group) == rebuilt_hash, (redone, again))


def pass_through(scene):
    from setup_wizard.kyoushvi import scene_guard
    tree = scene.compositing_node_group
    tree.nodes.clear()
    layers = tree.nodes.new("CompositorNodeRLayers")
    output = tree.nodes.new("NodeGroupOutput")
    if not tree.interface.items_tree:
        tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    tree.links.new(layers.outputs["Image"], output.inputs[0])
    original = scene_guard.tree_hash(tree)
    scene.ky_shot_background = "TRANSPARENT"
    gate.check("N1 a compositor that only passes the render through is left alone",
               scene_guard.tree_hash(tree) == original and not animate_nodes(tree), scene_guard.tree_hash(tree))
    scene.ky_shot_background = "KEEP"


def save_reopen():
    from setup_wizard.kyoushvi import scene_guard
    scene = bpy.context.scene
    game_tree(scene, "wuwa")
    original = scene_guard.tree_hash(scene.compositing_node_group)
    scene.ky_shot_background = "TRANSPARENT"
    patched = len(animate_nodes(scene.compositing_node_group))
    path = WORK / "q25_saved.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    kept = len(animate_nodes(scene.compositing_node_group))
    scene.ky_shot_background = "KEEP"
    gate.check("S1 the patch survives save + reopen, and Keep after reopening restores the tree",
               patched and kept == patched and scene_guard.tree_hash(scene.compositing_node_group) == original,
               (patched, kept))


def main():
    import setup_wizard
    scene = build_scene()
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    for name in ("wuwa", "endfield", "nte"):
        game(scene, name)
    pass_through(scene)
    save_reopen()
    (WORK / "metrics.json").write_text(json.dumps(METRICS, indent=1), encoding="utf-8")
    print("NOTE metrics in %s" % (WORK / "metrics.json"), flush=True)


main()
gate.finish()
