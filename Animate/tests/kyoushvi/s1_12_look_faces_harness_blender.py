# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-12 acceptance on real characters: Changli and Jinhsi in one scene, Look Night darkens both faces alike.

Spec: docs/kyoushvi/specs/S1-12.md. Finding SETUP-V3: the second WuWa character's shader groups arrive as '.001'
copies, and Look only ever changed the first character's 'Global Material Properties Main'.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/s1_12_look_faces_harness_blender.py

Uses the harness results under E:/Keshii/Dev/test-runs (KYOUSHVI_TEST_RUNS names another folder): Changli_result.blend
and runs2/WUWA_JINHSI/Jinhsi_result.blend are appended read-only with isolation_service.append_result, Set Up
Character's own last step, into a fresh scene that is never saved. Each face is rendered alone (EEVEE, 128 x 128,
transparent film, compositor off so only the shading is measured) before Night, with Night and after Reset Look.
Share = 1 - mean luminance with Night / mean luminance before, over the character's own pixels.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
WORK = Path(tempfile.mkdtemp(prefix="s1_12_faces_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
CHARACTERS = (("Changli", RUNS / "WUTHERING_WAVES" / "Changli_result.blend", None),
              ("Jinhsi", RUNS / "runs2" / "WUWA_JINHSI" / "Jinhsi_result.blend", ["R2T1Jinximd10011"]))
SIZE = 128
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


def eevee_engine():
    items = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    return next(i for i in items if "EEVEE" in i)


def face_camera(scene, rig):
    """A camera 0.5 m in front of the head (rigs face -Y), looking at it."""
    from setup_wizard.kyoushvi import shader_choice
    bone = shader_choice._head_bone(rig)
    head = rig.matrix_world @ ((bone.head + bone.tail) * 0.5)
    camera = bpy.data.objects.new("Face camera " + rig.name, bpy.data.cameras.new("Face camera " + rig.name))
    scene.collection.objects.link(camera)
    camera.location = (head.x, head.y - 0.5, head.z)
    camera.rotation_euler = (1.5707963, 0.0, 0.0)
    camera.data.lens = 50
    return camera


def mean_luminance(path):
    image = bpy.data.images.load(str(path))
    pixels = image.pixels[:]
    bpy.data.images.remove(image)
    total = count = 0.0
    for i in range(0, len(pixels), 4):
        if pixels[i + 3] > 0.9:
            total += 0.2126 * pixels[i] + 0.7152 * pixels[i + 1] + 0.0722 * pixels[i + 2]
            count += 1
    return (total / count if count else 0.0), int(count)


def render_faces(scene, rigs, cameras, tag):
    from setup_wizard.kyoushvi import performance_mode as pm
    found = {}
    for name, rig in rigs.items():
        others = [obj for other, r in rigs.items() if other != name for obj in pm.character_meshes(scene, [r])]
        for obj in others:
            obj.hide_render = True
        scene.camera = cameras[name]
        scene.render.filepath = str(WORK / ("%s_%s.png" % (name, tag)))
        bpy.ops.render.render(write_still=True)
        for obj in others:
            obj.hide_render = False
        found[name] = mean_luminance(scene.render.filepath)
    return found


def main():
    missing = [str(path) for _name, path, _c in CHARACTERS if not path.is_file()]
    if missing:
        raise SystemExit("FAILED: harness results missing: %s" % ", ".join(missing))
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    check("S1-12 faces: the add-on under test is this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
    from setup_wizard.kyoushvi import look
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.services.isolation import isolation_service
    scene = bpy.context.scene
    started = time.perf_counter()
    for _name, path, collections in CHARACTERS:
        isolation_service.append_result(str(path), manifest_collections=collections, target_scene=scene,
                                        game_type="WUTHERING_WAVES")
    rigs = dict(zip([name for name, _p, _c in CHARACTERS], pm.find_characters(scene)))
    print("NOTE appended both characters in %.1f s" % (time.perf_counter() - started), flush=True)
    groups = look.wuwa_light_groups(scene)
    check("S1-12 faces: the two characters use two shared light groups (the second a .001 copy)",
          len(groups) == 2, [g.name for g in groups])
    scene.render.engine = eevee_engine()
    scene.eevee.taa_render_samples = 4
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.use_compositing = False
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    cameras = {name: face_camera(scene, rig) for name, rig in rigs.items()}
    started = time.perf_counter()
    before = render_faces(scene, rigs, cameras, "before")
    print("NOTE first renders (shader compile included) took %.1f s: %s" % (time.perf_counter() - started, before),
          flush=True)
    check("S1-12 faces: each face fills the frame", all(count > SIZE * SIZE * 0.2 for _m, count in before.values()),
          before)
    scene.ky_look_preset = "NIGHT"
    night = render_faces(scene, rigs, cameras, "night")
    shares = {name: 1.0 - night[name][0] / before[name][0] for name in rigs}
    print("NOTE luminance before %s, with Night %s, share %s" % (
        {n: round(v[0], 4) for n, v in before.items()}, {n: round(v[0], 4) for n, v in night.items()},
        {n: round(v, 3) for n, v in shares.items()}), flush=True)
    check("S1-12 faces: Night darkens Changli's face", shares["Changli"] > 0.15, round(shares["Changli"], 3))
    check("S1-12 faces: Night darkens Jinhsi's face too (the .001 character)", shares["Jinhsi"] > 0.15,
          round(shares["Jinhsi"], 3))
    low, high = sorted(shares.values())
    check("S1-12 faces: both faces change by a similar share (within 10 points)", high - low < 0.10,
          "%.3f vs %.3f" % (shares["Changli"], shares["Jinhsi"]))
    bpy.ops.kyoushvi.reset_look()
    reset = render_faces(scene, rigs, cameras, "reset")
    drift = {name: abs(reset[name][0] - before[name][0]) / before[name][0] for name in rigs}
    check("S1-12 faces: Reset Look gives both faces their light back (within 1 %)",
          all(value < 0.01 for value in drift.values()), {n: round(v, 4) for n, v in drift.items()})

    failed = [name for name, ok in RESULTS if not ok]
    print("S1-12 faces %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
          flush=True)
    if failed:
        raise SystemExit("FAILED: %s" % ", ".join(failed))


main()
