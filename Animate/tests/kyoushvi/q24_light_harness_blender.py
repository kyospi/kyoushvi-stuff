# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-24 on Nanally (NTE) from the harness: can the light turn, and does Back give a rim? Measured on renders.

Spec: docs/kyoushvi/specs/Q-24.md. Finding SETUP-15, whose verify text gives the limits: Left vs Right differ on more
than 20 % of the face pixels, Back gives a visible rim on 3 % or more of the silhouette pixels. "Differ" and "visible"
are ΔE00 >= 2 (tools/kyoushvi/qa/q24_look.py). The file is opened and never saved. It renders (EEVEE, 384 px, 16
samples): hold E:/Keshii/Dev/wt/.gpu.lock when running it by hand.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q24_light_harness_blender.py

N0  before: Left, Right and Back as today's Look leaves them (the presets refuse: no light); the shares are
    measured from those renders, not judged
N1  Use Light Direction plugs the shader's own light in
N2  Front after it still matches the set-up picture (mean ΔE00 under 2 on the face and on the silhouette)
N3  Left vs Right differ on more than 20 % of the face pixels
N4  Back gives a rim on 3 % or more of the silhouette pixels (brighter than Front, ΔE00 >= 2)
N5  Rim 0 takes the rim away again
Then Yvonne (Endfield) as she is, measured and printed only (endfield.* METRIC lines).
Numbers: METRIC lines and <temp>/q24_light/metrics.json.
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
WORK = Path(tempfile.gettempdir()) / "q24_light"
WORK.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
NANALLY = HARNESS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"
YVONNE = HARNESS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"

import numpy as np  # noqa: E402
import q24_look  # noqa: E402
from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
FACE_SHARE = 0.20      # SETUP-15 verify: Left vs Right differ on more than 20 % of face pixels
RIM_SHARE = 0.03       # SETUP-15 verify: a visible rim on >= 3 % of silhouette pixels
# Front must still look as set up, by the same standard as the viewport/render match: mean ΔE00 under 2 (SETUP-12).
# The face's own SDF shadow, plugged in now, may darken a few pixels (nose, under the fringe) at Front.
MATCH = 2.0
METRICS = {}


def metric(name, value):
    METRICS[name] = round(float(value), 4)
    print("METRIC q24.%s %.4f" % (name, value), flush=True)


def load(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    values = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return values.reshape(height, width, 4)[::-1]


def render(scene, name):
    scene.render.filepath = str(WORK / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    return load(WORK / (name + ".png"))


def face_material(mesh):
    """The face skin: the material whose shader is NTE's face group (异环-面部)."""
    for slot in mesh.material_slots:
        material = slot.material
        if material and material.node_tree and any(
                n.type == "GROUP" and n.node_tree and n.node_tree.name.split(".")[0] == "异环-面部"
                for n in material.node_tree.nodes):
            return material
    return None


def face_camera(scene, mesh, material):
    """A camera in front of the face material's bounding box (evaluated mesh, world space)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = mesh.evaluated_get(depsgraph)
    data = evaluated.to_mesh()
    index = [i for i, slot in enumerate(mesh.material_slots) if slot.material == material][0]
    points = [evaluated.matrix_world @ data.vertices[v].co for p in data.polygons if p.material_index == index
              for v in p.vertices]
    evaluated.to_mesh_clear()
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    centre, size = (low + high) / 2, max(high.x - low.x, high.z - low.z)
    camera = bpy.data.objects.new("Q-24 face", bpy.data.cameras.new("Q-24 face"))
    camera.data.lens = 85
    distance = size * 1.6 * 85 / 36 + 0.2
    camera.matrix_world = Matrix.Translation(centre + Vector((0, -distance, 0))) @ Matrix.Rotation(
        math.radians(90), 4, "X")
    scene.collection.objects.link(camera)
    scene.camera = camera
    return centre


def mask_render(scene, mesh, material):
    """White where the face material is seen, black elsewhere (other materials swapped for black emission)."""
    scene.render.use_compositing = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    for slot in mesh.material_slots:
        other = slot.material
        if not other or not other.node_tree:
            continue
        tree = other.node_tree
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.inputs["Color"].default_value = (1, 1, 1, 1) if other == material else (0, 0, 0, 1)
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(emission.outputs[0], output.inputs["Surface"])
        for node in tree.nodes:
            if node.type == "OUTPUT_MATERIAL":
                node.is_active_output = node == output
    return q24_look.bright_mask(render(scene, "mask"))


def render_settings(scene):
    settings = scene.render
    settings.resolution_x = settings.resolution_y = 384
    settings.resolution_percentage = 100
    settings.image_settings.file_format = "PNG"
    settings.image_settings.color_mode = "RGBA"
    settings.film_transparent = True
    scene.eevee.taa_render_samples = 16


def head_camera(scene, rig):
    """A camera in front of the head bone (85 mm, head and shoulders), for a shader without NTE's face group."""
    bone = next((b for b in rig.pose.bones if b.name.lower() in ("head", "org-head", "def-head")), None)
    head = rig.matrix_world @ (bone.head if bone else max((b.tail for b in rig.pose.bones), key=lambda v: v.z))
    camera = bpy.data.objects.new("Q-24 head", bpy.data.cameras.new("Q-24 head"))
    camera.data.lens = 85
    camera.matrix_world = Matrix.Translation(head + Vector((0, -1.3, 0.05))) @ Matrix.Rotation(
        math.radians(90), 4, "X")
    scene.collection.objects.link(camera)
    scene.camera = camera


def endfield():
    """Yvonne (Endfield) as it is: its light empty turns already (F1.3). Measured and printed, not judged: the
    ROADMAP limits are for NTE, and Look adds no rim to AKE's shader."""
    if not YVONNE.is_file():
        print("NOTE Yvonne is not in the harness: Endfield not measured", flush=True)
        return
    from setup_wizard.kyoushvi import look, shot_extras
    from setup_wizard.kyoushvi import performance_mode as pm
    bpy.ops.wm.open_mainfile(filepath=str(YVONNE), load_ui=False)
    scene = bpy.context.scene
    rig = pm.find_characters(scene)[0]
    scene.ky_character = rig
    head_camera(scene, rig)
    render_settings(scene)
    pictures = {}
    for preset in ("FRONT", "LEFT", "RIGHT", "BACK"):
        scene.ky_shot_light = preset
        pictures[preset] = render(scene, "yvonne_" + preset.lower())
    silhouette = q24_look.alpha_mask(pictures["FRONT"])
    metric("endfield.light_objects", len(shot_extras.light_objects(scene, rig)))
    metric("endfield.use_light_direction_offered", look.light_missing(scene, rig))
    metric("endfield.left_vs_right_silhouette", q24_look.changed_share(pictures["LEFT"], pictures["RIGHT"],
                                                                       silhouette))
    metric("endfield.back_rim_silhouette", q24_look.rim_share(pictures["FRONT"], pictures["BACK"], silhouette))


def main():
    if not NANALLY.is_file():
        gate.check("H0 the harness has Nanally", False, str(NANALLY))
        return
    invariants.enable_addon()
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    from setup_wizard.kyoushvi import look, shot_extras
    from setup_wizard.kyoushvi import performance_mode as pm
    bpy.ops.wm.open_mainfile(filepath=str(NANALLY), load_ui=False)
    scene = bpy.context.scene
    rig = pm.find_characters(scene)[0]
    scene.ky_character = rig
    mesh = max(pm.character_meshes(scene, [rig]), key=lambda o: len(o.data.vertices))
    material = face_material(mesh)
    gate.check("H1 Nanally's face material is found", material is not None, mesh.name)
    face_camera(scene, mesh, material)
    render_settings(scene)

    as_set_up = render(scene, "as_set_up")
    silhouette = q24_look.alpha_mask(as_set_up)
    refused, before = [], {}
    for preset in ("LEFT", "RIGHT", "BACK"):  # what the Light row does today (greyed out, the operator refuses)
        try:
            shot_extras.set_light(scene, preset)
        except ValueError as error:
            refused.append(str(error))
        before[preset] = render(scene, preset.lower() + "_before")
    if len(refused) < 3:
        shot_extras.set_light(scene, "FRONT")
    left_before, right_before, back_before = before["LEFT"], before["RIGHT"], before["BACK"]

    changed = look.prepare_light(scene, rig)
    gate.check("N1 Use Light Direction plugs the shader's own light in", changed and not look.light_missing(scene, rig)
               and shot_extras.light_objects(scene, rig), changed)
    scene.ky_shot_light = "FRONT"
    front = render(scene, "front")
    scene.ky_shot_light = "LEFT"
    left = render(scene, "left")
    scene.ky_shot_light = "RIGHT"
    right = render(scene, "right")
    scene.ky_shot_light = "BACK"
    back = render(scene, "back")
    scene.ky_look_rim = 0.0
    back_no_rim = render(scene, "back_no_rim")
    scene.ky_look_rim = 1.0
    scene.ky_shot_light = "FRONT"
    face = mask_render(scene, mesh, material)

    metric("face_pixels", int(face.sum()))
    metric("silhouette_pixels", int(silhouette.sum()))
    metric("left_vs_right_face.before", q24_look.changed_share(left_before, right_before, face))
    metric("back_rim_silhouette.before", q24_look.rim_share(as_set_up, back_before, silhouette))
    metric("front_vs_set_up_face_mean_delta_e.after", q24_look.mean_delta_e(as_set_up, front, face))
    metric("front_vs_set_up_silhouette_mean_delta_e.after", q24_look.mean_delta_e(as_set_up, front, silhouette))
    metric("front_vs_set_up_face.after", q24_look.changed_share(as_set_up, front, face))
    metric("front_vs_set_up_silhouette.after", q24_look.changed_share(as_set_up, front, silhouette))
    metric("left_vs_right_face.after", q24_look.changed_share(left, right, face))
    metric("left_vs_right_silhouette.after", q24_look.changed_share(left, right, silhouette))
    metric("back_rim_silhouette.after", q24_look.rim_share(front, back, silhouette))
    metric("back_rim_vs_rim_off.after", q24_look.rim_share(back_no_rim, back, silhouette))
    metric("back_no_rim_rim_silhouette.after", q24_look.rim_share(front, back_no_rim, silhouette))
    gate.check("N0 before: Left, Right and Back are refused on Nanally (no light to turn)",
               len(refused) == 3, refused[:1])
    gate.check("N2 Front after Use Light Direction still matches the set-up picture on the face (mean ΔE under 2)",
               METRICS["front_vs_set_up_face_mean_delta_e.after"] < MATCH,
               METRICS["front_vs_set_up_face_mean_delta_e.after"])
    gate.check("N2 ... and on the whole silhouette",
               METRICS["front_vs_set_up_silhouette_mean_delta_e.after"] < MATCH,
               METRICS["front_vs_set_up_silhouette_mean_delta_e.after"])
    gate.check("N3 Left vs Right differ on more than 20 % of the face pixels",
               METRICS["left_vs_right_face.after"] > FACE_SHARE, METRICS["left_vs_right_face.after"])
    gate.check("N4 Back gives a rim on 3 % or more of the silhouette pixels",
               METRICS["back_rim_silhouette.after"] >= RIM_SHARE, METRICS["back_rim_silhouette.after"])
    gate.check("N5 Rim 0 takes the rim away (the brighter outline comes from the rim)",
               METRICS["back_no_rim_rim_silhouette.after"] < RIM_SHARE, METRICS["back_no_rim_rim_silhouette.after"])
    endfield()
    (WORK / "metrics.json").write_text(json.dumps(METRICS, indent=1), encoding="utf-8")


main()
gate.finish()
