# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-16 review pack: one contact sheet per game of every face control and face expression, with the real shader.

Spec: docs/kyoushvi/specs/Q-16.md (the audit's verify step for SECONDARY-05 and PRODUCT-09: "render a contact sheet
of every semantic control and expression with the real shader and get Kyoushvi's sign-off"). Each cell is the
character's face rendered with its own scene (engine, shader, light) through a camera 0.6 m in front of the eyes,
with the control or expression at full strength and its name stamped on it; the first cell is the neutral face.

    blender --background --factory-startup --python tools/kyoushvi/qa/q16_contact_sheet.py -- --out <folder> \
        [--root <checkout>] [--characters Changli,Yvonne,Nanally,Laevatain] [--size 256]

Renders: take the GPU lock first (E:/Keshii/Dev/wt/.gpu.lock, see the lane brief). The harness results are opened
read-only; nothing is saved but the sheets (<folder>/q16_<character>.jpg) and their index (q16_sheets.json).
"""
import json
import math
import sys
import tempfile
from pathlib import Path

FILES = {"Changli": "WUTHERING_WAVES/Changli_result.blend", "Yvonne": "ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
         "Nanally": "NEVERNESS_TO_EVERNESS/Nanally_result.blend", "Mint": "runs2/NTE_MINT_SWIMSUIT/Mint_result.blend",
         "Laevatain": "runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend"}
_EYES = (("ORG-eye.L", "ORG-eye.R"), ("Eye.L", "Eye.R"), ("Bon_eyeball_L", "Bon_eyeball_R"))
COLUMNS = 7
_STAMPS = ("use_stamp_date", "use_stamp_time", "use_stamp_render_time", "use_stamp_frame", "use_stamp_frame_range",
           "use_stamp_memory", "use_stamp_hostname", "use_stamp_camera", "use_stamp_lens", "use_stamp_scene",
           "use_stamp_marker", "use_stamp_filename", "use_stamp_sequencer_strip", "use_stamp_labels")


def _args(argv):
    def value(name, default):
        return argv[argv.index(name) + 1] if name in argv else default
    root = Path(value("--root", str(Path(__file__).resolve().parents[3])))
    return (root, Path(value("--out", tempfile.mkdtemp(prefix="q16_sheets_"))),
            value("--characters", "Changli,Yvonne,Nanally,Laevatain").split(","), int(value("--size", "256")))


def _camera(scene, rig):
    import bpy
    from mathutils import Vector
    pair = next((a, b) for a, b in _EYES if a in rig.data.bones and b in rig.data.bones)
    world = rig.matrix_world
    middle = world @ ((rig.data.bones[pair[0]].head_local + rig.data.bones[pair[1]].head_local) / 2.0)
    forward = (world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    camera = bpy.data.objects.new("Q16Sheet", bpy.data.cameras.new("Q16Sheet"))
    scene.collection.objects.link(camera)
    camera.data.lens = 85.0
    look = middle - Vector((0.0, 0.0, 0.03))
    camera.location = look + forward * 0.6
    camera.rotation_euler = (look - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    camera.data.clip_start = 0.05
    return camera


def _render(scene, path, text):
    import bpy
    render = scene.render
    render.use_stamp = True
    for attr in _STAMPS:
        if hasattr(render, attr):
            setattr(render, attr, False)
    render.use_stamp_note = True
    render.stamp_note_text = text
    render.stamp_font_size = 14
    render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def sheet(name, root, out, size):
    import bpy
    import numpy as np
    sys.path.insert(0, str(root))
    from setup_wizard.kyoushvi import face_semantic, face_sliders
    from setup_wizard.kyoushvi import performance_mode as pm
    harness = Path(r"E:\Keshii\Dev\test-runs")
    bpy.ops.wm.open_mainfile(filepath=str(harness / FILES[name]), load_ui=False)
    if not hasattr(bpy.types.Scene, "ky_eyes_look"):
        face_semantic.register()
    scene = bpy.context.scene
    rig = pm.find_characters(scene)[0]
    face_sliders.set_up(scene, rig)
    found = face_semantic.controls(rig)
    recipes = face_semantic.recipes_for(found)
    _camera(scene, rig)
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = 8
    home = face_sliders.owner(rig)
    keys = sorted({k for v in found.values() for k in v} | {k for v in recipes.values() for k in v})
    cells = [("Neutral", {})]
    order = [c for c in face_semantic.character_profile.CONTROL_IDS if c in found]
    order += [m[1] for m in face_semantic.MOUTH if m[1] in found and m[1] not in order]
    cells += [(face_semantic.label(c), {k: 1.0 for k in found[c]}) for c in order]
    cells += [("= " + e[1], recipes[e[0]]) for e in face_semantic.EXPRESSIONS if e[0] in recipes]
    work = Path(tempfile.mkdtemp(prefix="q16_cells_"))
    images = []
    for index, (text, values) in enumerate(cells):
        for key in keys:
            home[face_sliders.prop_name(key)] = float(values.get(key, 0.0))
        rig.update_tag()
        bpy.context.view_layer.update()
        path = work / ("cell_%02d.png" % index)
        _render(scene, path, "%s: %s" % (name, text))
        image = bpy.data.images.load(str(path))
        pixels = np.array(image.pixels[:], dtype=np.float32).reshape(size, size, 4)
        images.append(pixels)
        bpy.data.images.remove(image)
    rows = math.ceil(len(images) / COLUMNS)
    canvas = np.ones((rows * size, COLUMNS * size, 4), dtype=np.float32)
    for index, pixels in enumerate(images):
        row, column = divmod(index, COLUMNS)
        top = (rows - 1 - row) * size   # Blender images start at the bottom row
        canvas[top:top + size, column * size:(column + 1) * size] = pixels
    result = bpy.data.images.new("q16_" + name, COLUMNS * size, rows * size, alpha=False)
    result.pixels.foreach_set(canvas.ravel())   # the cells' display values as they are: no view transform again
    result.filepath_raw = str(out / ("q16_%s.jpg" % name))
    result.file_format = "JPEG"
    result.save(quality=85)
    return {"file": "q16_%s.jpg" % name, "cells": [text for text, _values in cells], "columns": COLUMNS,
            "game": rig.get("gacha_game", "")}


def main(argv):
    import addon_utils
    root, out, characters, size = _args(argv)
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(root))

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    index = {}
    for name in characters:
        index[name] = sheet(name.strip(), root, out, size)
        print("SHEET %s %s (%d cells)" % (name, out / index[name]["file"], len(index[name]["cells"])), flush=True)
    (out / "q16_sheets.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
