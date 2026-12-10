# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-25 on real characters: an Alpha PNG through each game's compositor keeps a clean matte, before vs after.

Spec: docs/kyoushvi/specs/Q-25.md. Finding SETUP-16, verify: "The PNGs from Changli, Yvonne and Nanally import into
AE with a clean matte and no dark fringe at 400 %". The three harness results are opened and never saved; each keeps
the compositor its setup gave it. It renders with EEVEE (360 x 640, 16 samples): hold E:/Keshii/Dev/wt/.gpu.lock when
running it by hand.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_25_alpha_harness_blender.py

Per character and camera (body, head), three renders: raw (compositing off: the true matte), before (film
transparent without Animate's Alpha: what every Alpha render gave until now) and after (Background Alpha).
H1  the file has a game compositor (else there is nothing to check)
B   before: matte and fringe numbers, printed (METRIC), not judged
A1  after: the render's own matte (alpha moved on <= 0.1 % of covered pixels, no opaque background, <= 0.1 % of
    fully covered pixels see-through, <= 0.1 % halo)
A2  after: no dark fringe (<= 2 % of measured edge pixels ΔL* 2 darker than the compositor's own mapping, |median| < 1)
A3  after: away from the edges the picture is what the compositor gave before (< 1 % of deep pixels visibly changed)
A5  Keep gives the file's compositor back exactly (same hash)
Numbers: METRIC lines and <temp>/q25_alpha_harness/metrics.json; the PNGs stay in that folder.
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi" / "qa"))
WORK = Path(os.environ.get("Q25_OUT", str(Path(tempfile.gettempdir()) / "q25_alpha_harness")))
WORK.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
CHARACTERS = (("wuwa", "Changli", HARNESS / "WUTHERING_WAVES" / "Changli_result.blend"),
              ("endfield", "Yvonne", HARNESS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"),
              ("nte", "Nanally", HARNESS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"))

import numpy as np  # noqa: E402
import q24_look  # noqa: E402
import q25_alpha  # noqa: E402
from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
# Same limits as the synthetic test (spec Q-25, from SETUP-16's verify text).
MATTE_SHARE = 0.001
DARK_SHARE = 0.02
MEDIAN_SHIFT = 1.0
DEEP_VISIBLE = 0.01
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


def render(scene, name, compositing=True):
    settings = scene.render
    settings.use_compositing = compositing
    settings.film_transparent = True
    settings.image_settings.media_type = "IMAGE"
    settings.image_settings.file_format = "PNG"
    settings.image_settings.color_mode = "RGBA"
    settings.image_settings.color_depth = "8"
    settings.resolution_x, settings.resolution_y, settings.resolution_percentage = 360, 640, 100
    settings.filepath = str(WORK / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    settings.use_compositing = True
    return load(WORK / (name + ".png"))


def camera(scene, name, centre, height):
    """A 50 mm camera in front (-Y) of `centre`, framing `height` metres of the 9:16 picture."""
    obj = bpy.data.objects.new("Q-25 " + name, bpy.data.cameras.new("Q-25 " + name))
    obj.data.lens = 50
    obj.data.sensor_fit = "VERTICAL"
    obj.data.sensor_height = 36
    distance = height * 50 / 36
    obj.matrix_world = Matrix.Translation(centre + Vector((0, -distance, 0))) @ Matrix.Rotation(
        math.radians(90), 4, "X")
    scene.collection.objects.link(obj)
    return obj


def cameras(scene, rig):
    from setup_wizard.kyoushvi import performance_mode as pm
    points = [mesh.matrix_world @ Vector(corner) for mesh in pm.character_meshes(scene, [rig])
              for corner in mesh.bound_box]
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    body = camera(scene, "body", (low + high) / 2, (high.z - low.z) * 1.1)
    bone = next((b for b in rig.pose.bones if b.name.lower() in ("head", "org-head", "def-head")), None)
    head = rig.matrix_world @ bone.head if bone is not None else Vector(((low.x + high.x) / 2, 0, high.z - 0.15))
    face = camera(scene, "head", head + Vector((0, 0, 0.08)), 0.55)
    return {"body": body, "head": face}


def character(game, name, path):
    from setup_wizard.kyoushvi import look, scene_guard
    from setup_wizard.kyoushvi import performance_mode as pm
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    rig = pm.find_characters(scene)[0]
    scene.ky_character = rig
    scene.eevee.taa_render_samples = 16
    scene.ky_shot_background = "KEEP"
    gate.check("%s H1 %s has a game compositor" % (game, name), look.game_compositor(scene),
               getattr(scene.compositing_node_group, "name", None))
    original = scene_guard.tree_hash(scene.compositing_node_group)
    shots = cameras(scene, rig)
    pictures = {}
    for shot, obj in shots.items():
        scene.camera = obj
        pictures[shot] = {"raw": render(scene, "%s_%s_raw" % (game, shot), compositing=False),
                          "before": render(scene, "%s_%s_before" % (game, shot))}
    scene.ky_shot_background = "TRANSPARENT"
    for shot, obj in shots.items():
        scene.camera = obj
        pictures[shot]["after"] = render(scene, "%s_%s_after" % (game, shot))
    scene.ky_shot_background = "KEEP"
    gate.check("%s A5 Keep gives %s's compositor back exactly" % (game, name),
               scene_guard.tree_hash(scene.compositing_node_group) == original,
               (scene_guard.tree_hash(scene.compositing_node_group), original))

    for shot, images in pictures.items():
        key = "%s.%s" % (game, shot)
        raw, before, after = images["raw"], images["before"], images["after"]
        metric(key + ".before.matte", q24_look.summary(q25_alpha.matte(raw, before)))
        metric(key + ".before.fringe", q24_look.summary(q25_alpha.fringe(raw, before)))
        matte, edge = q25_alpha.matte(raw, after), q25_alpha.fringe(raw, after)
        deep = q25_alpha.interior_change(before, after, raw)
        metric(key + ".after.matte", q24_look.summary(matte))
        metric(key + ".after.fringe", q24_look.summary(edge))
        metric(key + ".after.interior", q24_look.summary(deep))
        label = "%s %s %s" % (game, name, shot)
        gate.check("%s A1 Alpha keeps the render's matte (moved on <= 0.1 %% of covered pixels)" % label,
                   matte["changed"] <= MATTE_SHARE, matte)
        gate.check("%s A1 ... no opaque background, <= 0.1 %% see-through, <= 0.1 %% halo" % label,
                   matte["background"] == 0.0 and matte["see_through"] <= MATTE_SHARE
                   and matte["halo"] <= MATTE_SHARE, matte)
        gate.check("%s A2 no dark fringe (<= 2 %% of edge pixels ΔL* 2 darker, |median| < 1)" % label,
                   edge["edge_pixels"] > 300 and edge["measured"] > 0.5 and edge["dark"] <= DARK_SHARE
                   and abs(edge["median"]) < MEDIAN_SHIFT, edge)
        gate.check("%s A3 away from the edges the picture is unchanged (< 1 %% of deep pixels visibly)" % label,
                   deep["pixels"] > 1000 and deep["visible"] < DEEP_VISIBLE, deep)


def main():
    invariants.enable_addon()
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    for game, name, path in CHARACTERS:
        if not path.is_file():
            gate.check("%s H0 the harness has %s" % (game, name), False, str(path))
            continue
        character(game, name, path)
    (WORK / "metrics.json").write_text(json.dumps(METRICS, indent=1), encoding="utf-8")
    print("NOTE metrics and PNGs in %s" % WORK, flush=True)


main()
gate.finish()
