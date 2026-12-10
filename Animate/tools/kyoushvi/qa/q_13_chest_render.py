# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-13 cek lokal: render the frames where the chest moves most in a Female Happy walk at Chest Strength 3, front and
three-quarter, to look for arm or clothes intersections. Opens a harness character read-only (never saved).

    blender -b --factory-startup <character>_result.blend -P tools/kyoushvi/qa/q_13_chest_render.py --
            --out <folder> --name <label> [--root <checkout>] [--frames 3]
GPU: take E:/Keshii/Dev/wt/.gpu.lock around the run (the caller does).
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def _arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"root": None, "out": None, "name": "character", "frames": "3"}
    for key, value in zip(argv[::2], argv[1::2]):
        out[key.lstrip("-")] = value
    return out


def main():
    args = _arguments()
    sys.path.insert(0, args["root"] or str(Path(__file__).resolve().parents[3]))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import addon_utils
    addon_utils.enable("setup_wizard", default_set=True)
    import q_13_chest_measure as measure
    from setup_wizard.kyoushvi import character
    scene = bpy.context.scene
    rig = next(o for o in scene.objects if o.type == "ARMATURE" and measure.chest_controls(o))
    character.pick(bpy.context, rig)
    fps = scene.render.fps / scene.render.fps_base
    scene.frame_start, scene.frame_end = 1, int(round(3.0 * fps))
    scene.ky_chest_bounce, scene.ky_chest_bounce_strength = True, 3.0
    scene.ky_walk_style, scene.ky_walk_body = "HAPPY", "FEMALE"
    bpy.ops.kyoushvi.make_walk_cycle()
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    heights = measure.side_heights(scene, rig, frames)
    size = [max(abs(values[i]) for values in heights.values()) for i in range(len(frames))]
    picked = sorted(range(len(frames)), key=lambda i: -size[i])
    chosen = []
    for index in picked:   # the largest peaks, at least 5 frames apart
        if all(abs(index - other) >= 5 for other in chosen):
            chosen.append(index)
        if len(chosen) >= int(args["frames"]):
            break
    camera_data = bpy.data.cameras.new("Q13Camera")
    camera_data.lens = 50.0
    camera = bpy.data.objects.new("Q13Camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    sun = bpy.data.objects.new("Q13Sun", bpy.data.lights.new("Q13Sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50.0), 0.0, math.radians(20.0))
    scene.collection.objects.link(sun)
    scene.render.resolution_x = scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    engines = [item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    scene.render.engine = next(name for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE") if name in engines)
    out = Path(args["out"])
    out.mkdir(parents=True, exist_ok=True)
    controls = measure.chest_controls(rig)
    for index in chosen:
        frame = frames[index]
        scene.frame_set(frame)
        centre = sum((rig.matrix_world @ bone.head for bone in controls), Vector()) / len(controls)
        forward = (rig.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
        side = (rig.matrix_world.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        for label, offset in (("front", forward * 0.9), ("three_quarter", (forward + side).normalized() * 0.9)):
            camera.location = centre + offset
            camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = str(out / ("%s_f%03d_%s.png" % (args["name"], frame, label)))
            bpy.ops.render.render(write_still=True)
        print("Q13RENDER %s frame %d chest %.2f cm" % (args["name"], frame, size[index]))


if __name__ == "__main__":
    main()
