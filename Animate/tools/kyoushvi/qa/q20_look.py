# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-20 outcome measure: how much of a character renders black or missing-texture magenta.

Spec: docs/kyoushvi/specs/Q-20.md. Finding SETUP-01 (AUDIT-10.json); its verify text gives the check: "near-black
pixels inside the character mask ... must drop below 2%" on Nanally and Mint swimsuit.

How: the harness result (read only) is appended into a fresh scene the way Set Up Character's last step does and its
Setup Report is made as a setup makes it (qa/q21_report.py). Then the repair under test runs: "none", the old Fix
Textures button ("fix_textures"), or Repair Look ("repair_look", Q-20). An orthographic camera in front of the
character frames all its meshes; EEVEE renders it with a transparent film and the compositor off (only the shading
is measured), and every pixel the character covers (alpha >= 0.5) is classed:
- near-black: every channel at most NEAR_BLACK (40/255 in the 8-bit PNG). Measured on Nanally (21 Nov 2026, outlines
  on): the parts whose base colour slot holds no texture render at 20-39/255 under the NTE toon shader (89 % of her
  pixels sit at or below 39, 74 % in 20-29), so a line at 10/255 would count only the deepest shadows;
- magenta: red and blue at least 0.8 and green at most 0.2: Blender's colour for an image it cannot load.
The share is over the character's own pixels. Outlines are switched off for the render (modifiers named or built
from a node group named "outline" / 描边): they are dark by design, not a missing texture. Nothing here reads the
add-on's repair code, so an older checkout is measured the same way (BEFORE).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q20_look.py -- \
        --root <checkout> [--character NANALLY|MINT|...] [--repair none|fix_textures|repair_look] [--out x.json]

Rendering needs the GPU: hold E:/Keshii/Dev/wt/.gpu.lock around the run.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

NEAR_BLACK = 40.0 / 255.0
_OUTLINE_WORDS = ("outline", "描边")
MAGENTA_HIGH = 0.8
MAGENTA_LOW = 0.2
MASK_ALPHA = 0.5
SIZE = (360, 640)


def look_shares(pixels, alpha_min=MASK_ALPHA):
    """{'mask': character pixels, 'black': share, 'magenta': share, 'bad': share of either} for flat RGBA values
    (0-1, as stored in the image: sRGB for a PNG). Pure Python: unit-testable without Blender."""
    mask = black = magenta = 0
    for i in range(0, len(pixels) - 3, 4):
        if pixels[i + 3] < alpha_min:
            continue
        mask += 1
        r, g, b = pixels[i], pixels[i + 1], pixels[i + 2]
        if max(r, g, b) <= NEAR_BLACK:
            black += 1
        elif r >= MAGENTA_HIGH and b >= MAGENTA_HIGH and g <= MAGENTA_LOW:
            magenta += 1
    share = (lambda n: n / mask) if mask else (lambda n: 0.0)
    return {"mask": mask, "black": share(black), "magenta": share(magenta), "bad": share(black + magenta)}


def _corners(meshes):
    import bpy
    from mathutils import Vector
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        for corner in evaluated.bound_box:
            yield evaluated.matrix_world @ Vector(corner)


def front_camera(scene, meshes, margin=1.08):
    """An orthographic camera in front of the meshes (characters face -Y) that frames all of them."""
    import bpy
    points = list(_corners(meshes))
    low = [min(p[i] for p in points) for i in range(3)]
    high = [max(p[i] for p in points) for i in range(3)]
    data = bpy.data.cameras.new("Q20 look camera")
    data.type = "ORTHO"
    width, height = high[0] - low[0], high[2] - low[2]
    data.ortho_scale = max(height, width * SIZE[1] / SIZE[0]) * margin
    camera = bpy.data.objects.new("Q20 look camera", data)
    scene.collection.objects.link(camera)
    camera.location = ((low[0] + high[0]) / 2, low[1] - 5.0, (low[2] + high[2]) / 2)
    camera.rotation_euler = (1.5707963, 0.0, 0.0)
    data.clip_end = 50.0
    return camera


def render_shares(scene, camera, path):
    """Render through `camera` into `path` (PNG) and class the character's pixels."""
    import bpy
    items = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    scene.render.engine = next(i for i in items if "EEVEE" in i)
    scene.eevee.taa_render_samples = 4
    scene.render.resolution_x, scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.use_compositing = False
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.camera = camera
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path))
    try:
        pixels = list(image.pixels[:])
    finally:
        bpy.data.images.remove(image)
    return look_shares(pixels)


def repair(scene, how):
    """Run the repair under test; returns what its operator returned (or 'none')."""
    import bpy
    if how == "none":
        return "none"
    if how == "fix_textures":
        return sorted(bpy.ops.kyoushvi.fix_textures())
    if how == "repair_look":
        return sorted(bpy.ops.kyoushvi.repair_look())
    raise ValueError("unknown repair %r" % how)


def run_character(name, how, work):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from qa import q21_report
    from setup_wizard.kyoushvi import performance_mode as pm
    run = q21_report.Run(name)
    scene = q21_report.fresh_scene()
    rig, objects = q21_report.append(run)
    q21_report.make_report(scene, run, objects)
    meshes = pm.character_meshes(scene, [rig])
    for obj in meshes:
        for modifier in obj.modifiers:
            group = modifier.node_group.name.lower() if modifier.type == "NODES" and modifier.node_group else ""
            if any(word in group or word in modifier.name.lower() for word in _OUTLINE_WORDS):
                modifier.show_render = False
    camera = front_camera(scene, meshes)
    result = {"repair": how, "returned": repair(scene, how)}
    result.update(render_shares(scene, camera, Path(work) / ("q20_%s_%s.png" % (run.name.lower(), how))))
    from setup_wizard.kyoushvi import setup_report_ui
    report = setup_report_ui.load_report(scene)
    result["report_status"] = report["status"] if report else None
    result["stand_ins"] = sorted({node.image.name for obj in meshes for slot in obj.material_slots
                                 if slot.material and slot.material.node_tree
                                 for node in slot.material.node_tree.nodes
                                 if node.type == "TEX_IMAGE" and node.image
                                 and node.image.name.startswith("MISSING TEX")})
    return result


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root = Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path(__file__).resolve().parents[3]
    target = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    names = [argv[argv.index("--character") + 1]] if "--character" in argv else ["NANALLY", "MINT"]
    how = argv[argv.index("--repair") + 1] if "--repair" in argv else "none"
    sys.path.insert(0, str(root))
    work = Path(tempfile.mkdtemp(prefix="q20_look_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    import addon_utils

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    print("INFO add-on from %s, renders in %s" % (Path(setup_wizard.__file__).resolve().parent, work), flush=True)
    results = {}
    for name in names:
        results[name.upper()] = found = run_character(name, how, work)
        print("METRIC q20 %s %s" % (name.upper(), json.dumps(found, sort_keys=True)), flush=True)
    if target is not None:
        target.write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
