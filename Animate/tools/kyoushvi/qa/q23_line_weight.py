# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-23 outcome measure: how many pixels wide the outline is on the cheek, in a 1080 x 1920 render.

Spec: docs/kyoushvi/specs/Q-23.md. Finding SETUP-11 (AUDIT-10.json); its verify text gives the check: "measure line
width on the cheek silhouette at 1080x1920 in Full, Half and Face: each must be 1.5-2.5 px".

How: the character's materials are swapped, in the unsaved test scene only, for flat colours (the face green, the
face's own outline red, the other outlines magenta, everything else blue; Standard view, transparent film), the shot
camera renders the head at the format's full size with 16 samples into a linear EXR, every pixel is split into the
share of each colour, and on every row of the cheek band (15-45 % of the face's height from the chin) the red share
right outside the face's edge is summed on each side: the line's width in pixels to a tenth of a pixel (an aliased
render can only say 1, 2 or 3 px, which cannot tell 1.6 from 2.4). A side where the face does not border an outline
(hair in front of the cheek) is left out. The line width ("px") is the median over rows and sides: the cheek's own
line. "px_all" sums red and magenta together, so a hair or collar outline right behind the cheek adds to it (until
21 Nov 2026 the measure counted every outline, aliased). The face's outline is the outline
material the modifier pairs with the face material (Outline N Mask / Outline N Material). Nothing here reads the
add-on's line-weight code, so the same function measures an older checkout (BEFORE).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q23_line_weight.py -- \
        --root <checkout> [--character CHANGLI|JINHSI|CARLOTTA|<result.blend>] [--thickness T] [--out result.json]

renders the character (default Changli; harness result, appended read-only) after Make Shot Ready in Full, Half and
Face (9:16) and prints one METRIC line per framing. Rendering needs the GPU: hold E:/Keshii/Dev/wt/.gpu.lock around
the run.
"""
import json
import os
import statistics
import sys
import tempfile
from pathlib import Path

import bpy

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
CHANGLI = RUNS / "WUTHERING_WAVES" / "Changli_result.blend"
JINHSI = RUNS / "runs2" / "WUWA_JINHSI" / "Jinhsi_result.blend"
CARLOTTA = RUNS / "runs2" / "WUWA_CARLOTTA" / "Carlotta_result.blend"
CHARACTERS = {"CHANGLI": CHANGLI, "JINHSI": JINHSI, "CARLOTTA": CARLOTTA}   # WuWa: the outline group Q-23 weighs
CHEEK_BAND = (0.15, 0.45)        # share of the face's height from the chin that counts as the cheek
COLOURS = {"face": (0.0, 1.0, 0.0), "outline": (1.0, 0.0, 0.0), "other": (0.0, 0.0, 1.0),
           "other outline": (1.0, 0.0, 1.0)}


def _is_face(material):
    name = material.name.lower()
    return "face" in name and "eye" not in name and "brow" not in name and "outline" not in name


def _flat(material, colour):
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = colour + (1.0,)
    emission.inputs["Strength"].default_value = 1.0
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], output.inputs["Surface"])


def paint(meshes, outline_mods):
    """Swap every material the meshes and their outline modifiers use for flat colours. Returns {role: [names]}."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    outline, face_outline = set(), set()
    for modifier in outline_mods:
        values = {}
        for item in modifier.node_group.interface.items_tree:
            if getattr(item, "item_type", "") == "SOCKET" and item.in_out == "INPUT" \
                    and item.socket_type == "NodeSocketMaterial":
                values[item.name] = get_modifier_property(modifier, item.identifier)
        for name, value in values.items():
            if isinstance(value, bpy.types.Material) and "Mask" not in name:
                outline.add(value)
                mask = values.get(name.replace("Material", "Mask"))
                if isinstance(mask, bpy.types.Material) and _is_face(mask):
                    face_outline.add(value)
    if not face_outline:   # no mask pairing: an outline material named after the face
        face_outline = {m for m in outline if "face" in m.name.lower()}
    roles = {"face": [], "outline": [], "other": [], "other outline": []}
    seen = set()

    def colour(material, role):
        seen.add(material)
        roles[role].append(material.name)
        _flat(material, COLOURS[role])

    for mesh in meshes:
        for slot in mesh.material_slots:
            material = slot.material
            if material is None or material in seen:
                continue
            if material in face_outline:
                colour(material, "outline")
            elif material in outline or "outline" in material.name.lower():
                colour(material, "other outline")
            else:
                colour(material, "face" if _is_face(material) else "other")
    for material in outline - seen:
        colour(material, "outline" if material in face_outline else "other outline")
    return roles


def _head_border(scene, rig):
    """Render border (min x, max x, min y, max y in 0..1) around the head, generous."""
    from bpy_extras.object_utils import world_to_camera_view
    bpy.context.view_layer.update()   # the camera was just placed: its world matrix is not evaluated yet
    names = [bone.name for bone in rig.pose.bones if "eye" in bone.name.lower() or bone.name.lower() == "head"]
    points = []
    for name in names:
        bone = rig.pose.bones[name]
        points += [rig.matrix_world @ bone.head, rig.matrix_world @ bone.tail]
    views = [world_to_camera_view(scene, scene.camera, point) for point in points]
    xs, ys = [v.x for v in views], [v.y for v in views]
    size = max(max(xs) - min(xs), max(ys) - min(ys), 0.02)
    pad = 1.6 * size
    return (max(0.0, min(xs) - pad), min(1.0, max(xs) + pad), max(0.0, min(ys) - pad), min(1.0, max(ys) + pad))


def render_layers(scene, rig, path):
    """Render the head through the scene camera at full size (16 samples, linear EXR) and split every pixel into the
    share of each flat colour: {"face", "outline" (the face's own), "other", "other outline", "alpha"}, each a
    (height, width) array. With the colours above, R = outline + other outline, G = face, B = other + other outline and
    alpha = their sum, which has one solution per pixel."""
    import numpy as np
    render = scene.render
    try:
        render.engine = "BLENDER_EEVEE"
    except TypeError:
        render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 16
    render.filter_size = 1.0
    render.film_transparent = True
    render.use_compositing = False
    render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure, scene.view_settings.gamma = 0.0, 1.0
    render.image_settings.media_type = "IMAGE"
    render.image_settings.file_format = "OPEN_EXR"
    render.image_settings.color_mode = "RGBA"
    render.image_settings.color_depth = "32"
    render.use_border, render.use_crop_to_border = True, False
    render.border_min_x, render.border_max_x, render.border_min_y, render.border_max_y = _head_border(scene, rig)
    render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path))
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    red, green, blue, alpha = np.clip(pixels.reshape(height, width, 4), 0.0, 1.0).transpose(2, 0, 1)
    both = np.clip(red + blue + green - alpha, 0.0, None)   # the other outline is the colour in both R and B
    return {"face": green, "outline": np.clip(red - both, 0.0, None), "other": np.clip(blue - both, 0.0, None),
            "other outline": both, "alpha": alpha}


INWARD = 2   # pixels inside the face's edge that can still hold some of the line (the 1 px reconstruction filter)
TRACE = 0.05  # a pixel with less of an outline than this ends the line


def _widths(layers, band):
    """Per row and side: (the face's own outline, every outline) in pixels, each the sum of its share over the pixels
    from INWARD inside the face's edge out to where the outlines end. A side where something other than an outline
    borders the face (hair in front of the cheek) is left out, as is a row where the face comes back right after the
    line."""
    import numpy as np
    face = layers["face"] >= 0.5
    own = layers["outline"]
    every = layers["outline"] + layers["other outline"]
    left_widths, right_widths = [], []
    width = face.shape[1]
    for row in band:
        columns = np.where(face[row])[0]
        if not len(columns):
            continue
        for edge, step, out in ((columns.min(), -1, left_widths), (columns.max(), 1, right_widths)):
            column, steps = edge + step, 0
            while 0 <= column < width and every[row, column] >= TRACE and not face[row, column]:
                column += step
                steps += 1
            if not steps or (0 <= column < width and face[row, column]):
                continue
            low, high = sorted((edge - step * INWARD, column - step))
            span = slice(max(low, 0), min(high, width - 1) + 1)
            out.append((float(own[row, span].sum()), float(every[row, span].sum())))
    return left_widths, right_widths


def cheek_width(layers):
    """The face's own outline width right outside the face on the cheek band rows, sub-pixel: {"px", "runs", "rows",
    "left", "right"}. A row side counts when the face's own outline is at least half of the line there; where it is
    not, another part's outline (hair, a collar) runs along the cheek and is the line, so that side is left out like
    hair in front. "px_all" / "runs_all": every outline counted on every side (see the module docstring)."""
    import numpy as np
    rows = np.where((layers["face"] >= 0.5).any(axis=1))[0]
    if not len(rows):
        return {"px": None, "runs": 0, "rows": 0, "left": [], "right": [], "px_all": None, "runs_all": 0}
    low, high = rows.min(), rows.max()
    band = range(int(low + CHEEK_BAND[0] * (high - low)), int(low + CHEEK_BAND[1] * (high - low)) + 1)
    left, right = _widths(layers, band)
    left_own = [own for own, every in left if own >= 0.5 * every]
    right_own = [own for own, every in right if own >= 0.5 * every]
    widths = left_own + right_own
    every = [total for _own, total in left + right]
    return {"px": round(statistics.median(widths), 2) if widths else None, "runs": len(widths), "rows": len(band),
            "left": [round(w, 2) for w in left_own[:40]], "right": [round(w, 2) for w in right_own[:40]],
            "px_all": round(statistics.median(every), 2) if every else None, "runs_all": len(every)}


def measure(scene, rig, framing, work):
    """Make Shot Ready in 9:16 with this framing, then the cheek line width in pixels."""
    scene.ky_shot_format, scene.ky_shot_framing = "9:16", framing
    result = bpy.ops.kyoushvi.make_shot_ready()
    if "FINISHED" not in result:
        raise RuntimeError("Make Shot Ready did not finish")
    layers = render_layers(scene, rig, Path(work) / ("q23_%s.exr" % framing.lower()))
    numbers = cheek_width(layers)
    numbers["lens"] = round(scene.camera.data.lens, 2)
    numbers["resolution"] = [scene.render.resolution_x, scene.render.resolution_y]
    return numbers


def outline_modifiers(scene, rig):
    from setup_wizard.kyoushvi import performance_mode as pm
    found = []
    for mesh in pm.character_meshes(scene, [rig]):
        for modifier in mesh.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is not None and "outline" in (group.name + modifier.name).lower():
                found.append(modifier)
    return found


def character_path(name_or_path):
    """A harness character by name (CHARACTERS) or a result .blend path."""
    return CHARACTERS.get(str(name_or_path).upper(), Path(name_or_path))


def clear_characters(scene):
    """Remove the characters a previous run appended (rig, its children and meshes), so the next one is alone."""
    from setup_wizard.kyoushvi import performance_mode as pm
    for rig in pm.find_characters(scene):
        doomed = {rig, *rig.children_recursive, *pm.character_meshes(scene, [rig])}
        for obj in doomed:
            bpy.data.objects.remove(obj, do_unlink=True)


FRAMINGS = ("FULL", "HALF", "FACE")


def run(work, blend=CHANGLI, thickness=None, framings=FRAMINGS):
    """Append the character (after removing any appended before) and measure each framing. `thickness` sets every
    outline's Outline Thickness first (the line must keep its width whatever the thickness)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from qa import q22_framing
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.utils.modifier_utils import set_modifier_property
    scene = bpy.context.scene
    clear_characters(scene)
    for obj in [obj for obj in scene.objects if obj.type == "MESH"]:
        bpy.data.objects.remove(obj, do_unlink=True)   # the startup file's cube would hide a low camera's view
    rig = q22_framing.append(Path(blend))
    scene.ky_character = rig
    meshes = pm.character_meshes(scene, [rig])
    modifiers = outline_modifiers(scene, rig)
    # The outline's show_render follows a scripted driver, which does not run with Python auto-execution off
    # (headless tests): the outline is switched on here so there is a line to measure.
    print("INFO outline show_render before %s" % [m.show_render for m in modifiers], flush=True)
    for modifier in modifiers:
        modifier.show_render = True
        if thickness is not None:
            for item in modifier.node_group.interface.items_tree:
                if getattr(item, "item_type", "") == "SOCKET" and item.in_out == "INPUT" \
                        and item.name == "Outline Thickness":
                    set_modifier_property(modifier, item.identifier, float(thickness))
                    modifier.id_data.update_tag()
    bpy.context.view_layer.update()
    roles = paint(meshes, modifiers)
    if thickness is not None:
        # Blender 5.2 headless: after a thickness written from Python (update_tag, view_layer.update and the group's
        # interface_update tried), every render still draws the old thickness until Make Shot Ready writes the outline
        # again after a first render (measured on Changli: 1.0 px, 1.0 px, then 2.0 px). The values Make Shot Ready
        # writes itself show in the first render. So one throw-away render runs before the measured ones. Open issue
        # in docs/kyoushvi/specs/Q-23.md.
        scene.ky_shot_format, scene.ky_shot_framing = "9:16", framings[0]
        bpy.ops.kyoushvi.make_shot_ready()
        render_layers(scene, rig, Path(work) / "q23_warm_up.exr")
    print("INFO materials %s" % json.dumps(roles), flush=True)
    return {framing: measure(scene, rig, framing, work) for framing in framings}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root = Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path(__file__).resolve().parents[3]
    target = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    blend = character_path(argv[argv.index("--character") + 1]) if "--character" in argv else CHANGLI
    thickness = float(argv[argv.index("--thickness") + 1]) if "--thickness" in argv else None
    if not blend.is_file():
        raise SystemExit("FAILED: harness result missing: %s" % blend)
    sys.path.insert(0, str(root))
    work = Path(tempfile.mkdtemp(prefix="q23_lines_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    import addon_utils

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    print("INFO add-on from %s" % Path(setup_wizard.__file__).resolve().parent, flush=True)
    print("INFO character %s thickness %s" % (blend, thickness), flush=True)
    results = run(work, blend, thickness)
    for framing, numbers in results.items():
        print("METRIC q23 %s %s %s" % (blend.stem, framing, json.dumps(numbers, sort_keys=True)), flush=True)
    if target is not None:
        target.write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
