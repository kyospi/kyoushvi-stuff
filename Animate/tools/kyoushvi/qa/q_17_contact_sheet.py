# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-17 review pack: one contact sheet per character of the left hand as the measuring tool reads it.

Spec: docs/kyoushvi/specs/Q-17.md (SECONDARY-15 verify: "the thumb pad facing the index (render contact sheet)").
Each cell is the character's own hand mesh, skinned by hand exactly as tools/kyoushvi/qa/q_17_hands.py measures it
(not the evaluated mesh: WuWa meshes evaluate empty in a background run), rebuilt as a plain mesh coloured by part
(palm grey, thumb red, index orange, middle yellow, ring green, pinky blue) and rendered with Workbench through an
orthographic camera: top row from the palm side, bottom row from the thumb side. Columns: as modelled, Relax Hands,
Fist 1, point (Fist 1 + Index -1), Spread 1.

    blender --background --factory-startup --python tools/kyoushvi/qa/q_17_contact_sheet.py -- --out <folder> \
        [--root <checkout>] [--characters Changli,Yvonne] [--size 256]

Renders: take the GPU lock first (E:/Keshii/Dev/wt/.gpu.lock). The harness results are opened read-only; nothing is
saved but the sheets (<folder>/q17_<character>.jpg).
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

COLOURS = {"palm": (0.55, 0.55, 0.55, 1.0), "thumb": (0.85, 0.25, 0.2, 1.0), "index": (0.95, 0.55, 0.15, 1.0),
           "middle": (0.9, 0.85, 0.2, 1.0), "ring": (0.3, 0.75, 0.3, 1.0), "pinky": (0.25, 0.45, 0.9, 1.0)}
POSES = (("modelled", {}), ("Relax Hands", None), ("Fist 1", {"fist": 1.0}),
         ("point", {"fist": 1.0, "index": -1.0}), ("Spread 1", {"spread": 1.0}))
_STAMPS = ("use_stamp_date", "use_stamp_time", "use_stamp_render_time", "use_stamp_frame", "use_stamp_frame_range",
           "use_stamp_memory", "use_stamp_hostname", "use_stamp_camera", "use_stamp_lens", "use_stamp_scene",
           "use_stamp_marker", "use_stamp_filename", "use_stamp_sequencer_strip", "use_stamp_labels")


def _tool():
    path = Path(__file__).resolve().parent / "q_17_hands.py"
    spec = importlib.util.spec_from_file_location("q_17_hands", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _args(argv):
    def value(name, default):
        return argv[argv.index(name) + 1] if name in argv else default
    root = Path(value("--root", str(Path(__file__).resolve().parents[3])))
    return (root, Path(value("--out", tempfile.mkdtemp(prefix="q17_sheets_"))),
            value("--characters", "Changli,Jinhsi,Carlotta,Yvonne,Nanally,Mint,Elyms,Laevatain").split(","),
            int(value("--size", "256")))


def _hand_object(bpy, hand, points, world, materials):
    """A plain mesh of the hand where the pose puts it, one material per part."""
    kinds = [k for k in COLOURS if hand.tris.get(k)]
    faces, index = [], []
    for slot, kind in enumerate(kinds):
        faces += hand.tris[kind]
        index += [slot] * len(hand.tris[kind])
    mesh = bpy.data.meshes.new("Q17 sheet hand")
    mesh.from_pydata([world @ p for p in points], [], faces)
    for kind in kinds:
        mesh.materials.append(materials[kind])
    mesh.polygons.foreach_set("material_index", index)
    mesh.update()
    obj = bpy.data.objects.new("Q17 sheet hand", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _frame(scene, centre, view, up, extent):
    """Put the orthographic camera 1 m out along `view`, looking at `centre`, with `up` up in the image."""
    from mathutils import Matrix
    camera = scene.camera
    camera.data.ortho_scale = extent
    forward = -view.normalized()
    right = forward.cross(up).normalized()
    true_up = right.cross(forward).normalized()
    rotation = Matrix((right, true_up, -forward)).transposed()
    camera.matrix_world = Matrix.Translation(centre + view.normalized() * 1.0) @ rotation.to_4x4()


def _render(bpy, scene, path, text):
    render = scene.render
    render.use_stamp = True
    for attr in _STAMPS:
        if hasattr(render, attr):
            setattr(render, attr, False)
    render.use_stamp_note = True
    render.stamp_note_text = text
    render.stamp_font_size = 12
    render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def sheet(bpy, qa, hs, name, out, size):
    import numpy as np
    from mathutils import Vector
    bpy.ops.wm.open_mainfile(filepath=str(qa.HARNESS / qa.FILES[name]), load_ui=False)
    scene, layer = bpy.context.scene, bpy.context.view_layer
    rig = qa._find_rig(bpy)
    scene.ky_character = rig
    layer.objects.active = rig
    meshes = qa._meshes(rig, scene)
    hand = qa.HandMesh(rig, "L", meshes)
    if hs.is_set_up(rig):
        hs.remove(rig)
    hs.set_up(rig)
    for obj in meshes:
        obj.hide_render = True
    materials = {}
    for kind, colour in COLOURS.items():
        material = bpy.data.materials.new("Q17 " + kind)
        material.diffuse_color = colour
        materials[kind] = material
    camera = bpy.data.objects.new("Q17 sheet", bpy.data.cameras.new("Q17 sheet"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.clip_start, camera.data.clip_end = 0.01, 10.0
    scene.camera = camera
    try:
        scene.render.engine = "BLENDER_WORKBENCH"
    except TypeError as error:
        raise RuntimeError("Workbench is needed for the sheet: %s" % error) from error
    shading = scene.display.shading
    shading.light, shading.color_type = "STUDIO", "MATERIAL"
    shading.show_object_outline = False
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    world = rig.matrix_world
    # the view: from the palm side and from the thumb side, framed on the modelled hand
    for prop in hs.all_props():
        home = hs.home_of(rig, prop)
        if prop in home:
            home[prop] = 0.0
    rig.update_tag()
    layer.update()
    rest = [world @ p for p in hand.skinned()]
    centre = sum(rest, Vector()) / len(rest)
    palmar = (world.to_3x3() @ qa.palmar(rig, "L", layer)).normalized()
    bone = rig.pose.bones.get("DEF-hand.L") or rig.pose.bones.get("ORG-hand.L")
    along = (world.to_3x3() @ (bone.tail - bone.head)).normalized()
    across = palmar.cross(along).normalized()
    extent = 2.4 * max((p - centre).length for p in rest)
    work = Path(tempfile.mkdtemp(prefix="q17_cells_"))
    images = []
    for row, (view, up) in enumerate(((palmar, along), (across, along))):
        for column, (label, values) in enumerate(POSES):
            for prop in hs.all_props():
                home = hs.home_of(rig, prop)
                if prop in home:
                    home[prop] = 0.0
            if values is None:
                hs.relax(rig)
            else:
                for kind, value in values.items():
                    prop = hs.prop_name(kind, "L")
                    hs.home_of(rig, prop)[prop] = value
            rig.update_tag()
            layer.update()
            obj = _hand_object(bpy, hand, hand.skinned(), world, materials)
            _frame(scene, centre, view, up, extent)
            path = work / ("cell_%d_%d.png" % (row, column))
            _render(bpy, scene, path, "%s L %s, %s" % (name, label, "palm side" if row == 0 else "thumb side"))
            bpy.data.objects.remove(obj)
            image = bpy.data.images.load(str(path))
            images.append(((row, column), np.array(image.pixels[:], dtype=np.float32).reshape(size, size, 4)))
            bpy.data.images.remove(image)
    columns, rows = len(POSES), 2
    canvas = np.ones((rows * size, columns * size, 4), dtype=np.float32)
    for (row, column), pixels in images:
        top = (rows - 1 - row) * size   # Blender images start at the bottom row
        canvas[top:top + size, column * size:(column + 1) * size] = pixels
    result = bpy.data.images.new("q17_" + name, columns * size, rows * size, alpha=False)
    result.pixels.foreach_set(canvas.ravel())
    result.filepath_raw = str(out / ("q17_%s.jpg" % name))
    result.file_format = "JPEG"
    result.save(quality=88)
    return out / ("q17_%s.jpg" % name)


def main(argv):
    import addon_utils
    import bpy
    root, out, names, size = _args(argv)
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(root))
    qa = _tool()

    def reraise(error):
        raise error

    written = []
    for name in names:
        addon_utils.enable("rigify", default_set=True, handle_error=reraise)
        addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
        from setup_wizard.kyoushvi import hand_sliders as hs
        written.append(sheet(bpy, qa, hs, name, out, size))
        print("SHEET %s" % written[-1], flush=True)
    return written


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    print("q17 contact sheets done", flush=True)
