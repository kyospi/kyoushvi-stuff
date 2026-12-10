# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-07 headless Blender test (synthetic Hero rig, no GPU/window needed):
verifies review capture_worker camera framing (front, 3/4, face), evaluated mesh bounds,
contact sheet stitching, and pixel gate on real Blender PNGs.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_07_review_blender.py

Spec: docs/kyoushvi/specs/P0-07.md.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from tools.kyoushvi.review import capture_worker, metrics  # noqa: E402

CHECKS = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    CHECKS.append((name, bool(cond), detail))
    print("%s %s%s" % (tag, name, (" - " + detail) if detail else ""), flush=True)


def _build_synthetic_character():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Simple armature with head and eye bones
    arm_data = bpy.data.armatures.new("HeroArm")
    arm_obj = bpy.data.objects.new("HeroRig", arm_data)
    scene.collection.objects.link(arm_obj)
    arm_obj["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    head = arm_data.edit_bones.new("head")
    head.head = (0.0, 0.0, 1.45)
    head.tail = (0.0, 0.0, 1.68)
    eye_l = arm_data.edit_bones.new("ORG-eye.L")
    eye_l.head = (0.035, -0.08, 1.56)
    eye_l.tail = (0.035, -0.11, 1.56)
    eye_r = arm_data.edit_bones.new("ORG-eye.R")
    eye_r.head = (-0.035, -0.08, 1.56)
    eye_r.tail = (-0.035, -0.11, 1.56)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Body mesh cube parented to armature (1.70 m tall)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.85))
    body = bpy.context.active_object
    body.name = "HeroBody"
    body.scale = (0.35, 0.2, 1.70)
    bpy.ops.object.transform_apply(scale=True)
    body.parent = arm_obj
    bpy.context.view_layer.update()
    return scene, arm_obj, [body]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="p0_07_blender_"))
    os.environ["ANIMATE_CONFIG_DIR"] = str(tmp / "cfg")
    try:
        scene, rig, meshes = _build_synthetic_character()

        verts, low, high = capture_worker.evaluated_mesh_stats(meshes)
        check("evaluated_mesh_stats counts verts and bounds", verts == 8 and (high.z - low.z) > 1.5,
              "verts=%d height=%.2f" % (verts, high.z - low.z))

        face_center = capture_worker.find_face_center(rig, low, high)
        check("find_face_center locates midpoint of eye bones",
              abs(face_center.x) < 0.01 and abs(face_center.z - 1.54) < 0.05,
              "center=%s" % (tuple(round(v, 3) for v in face_center),))

        # Verify all three view cameras look at the character from distinct positions
        positions = {}
        for vname in ("front", "three_quarter", "face"):
            cam = capture_worker.place_view_camera(scene, rig, low, high, vname)
            positions[vname] = Vector(cam.location)
        check("front camera sits far enough in front (-Y) to frame full body",
              positions["front"].y <= -2.4 and abs(positions["front"].x) < 0.05,
              "front=%s" % (tuple(round(v, 2) for v in positions["front"]),))
        check("3/4 camera orbits away from front axis",
              abs(positions["three_quarter"].x) > 0.5 and positions["three_quarter"].y < -0.5,
              "3/4=%s" % (tuple(round(v, 2) for v in positions["three_quarter"]),))
        check("face camera frames closer than full-body front",
              (positions["face"] - face_center).length < (positions["front"] - (low + high) * 0.5).length,
              "face_dist=%.2f front_dist=%.2f" % (
                  (positions["face"] - face_center).length,
                  (positions["front"] - (low + high) * 0.5).length,
              ))

        # Write 3 synthetic RGBA view PNGs via Blender's image API and verify stitch + pixel gate
        view_paths = []
        colors = ((0.85, 0.7, 0.65, 1.0), (0.75, 0.7, 0.85, 1.0), (0.9, 0.8, 0.72, 1.0))
        for idx, (vname, col) in enumerate(zip(("front", "three_quarter", "face"), colors)):
            img = bpy.data.images.new("p007_%s" % vname, width=32, height=48, alpha=True)
            pixels = [0.0, 0.0, 0.0, 0.0] * (32 * 48)
            for y in range(8, 40):
                for x in range(6, 26):
                    i = (y * 32 + x) * 4
                    pixels[i:i + 4] = col
            img.pixels.foreach_set(pixels)
            vpath = tmp / ("%s.png" % vname)
            img.filepath_raw = str(vpath)
            img.file_format = "PNG"
            img.save()
            bpy.data.images.remove(img)
            view_paths.append(vpath)

        gate = metrics.evaluate_pixel_gate_file(view_paths[0])
        check("Blender-saved clean RGBA PNG passes pixel gate",
              gate["passed"] and gate["mask_pixels"] == 20 * 32 and gate["black_share"] < 0.01,
              str(gate))

        sheet = tmp / "Hero_contact.png"
        capture_worker.stitch_contact_sheet(view_paths, sheet)
        sw, sh, sch, _raw = metrics.read_png(sheet)
        check("stitch_contact_sheet writes 3-panel RGB PNG",
              sheet.is_file() and sw == 32 * 3 + 12 and sh == 48 and sch == 3,
              "%dx%dx%d" % (sw, sh, sch))

        failed = [c for c in CHECKS if not c[1]]
        print("SUMMARY %d passed, %d failed" % (len(CHECKS) - len(failed), len(failed)), flush=True)
        sys.exit(1 if failed else 0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
