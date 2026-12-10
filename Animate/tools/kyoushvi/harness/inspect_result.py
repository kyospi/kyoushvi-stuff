# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Inspect a Gacha Setup result .blend, stamp HEAD + Blender version, and render a small preview (P0-04).

    blender --background --factory-startup <result.blend> --python tools/kyoushvi/harness/inspect_result.py -- <out_dir>
"""
import argparse
import json
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402


def parse_args():
    tail = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Inspect a setup result .blend and write stamped inspect.json.")
    parser.add_argument("out_dir", help="Output folder for inspect.json and preview.png")
    parser.add_argument("--root", default=None, help="Git checkout root to stamp (default: this harness's checkout)")
    parser.add_argument("--no-render", action="store_true", help="Skip rendering preview.png")
    return parser.parse_args(tail)


def walk_images(tree, seen, used_imgs, missing_imgs):
    if not tree or tree in seen:
        return
    seen.add(tree)
    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and node.image:
            img = node.image
            used_imgs.add(img.name)
            ok = (
                img.packed_file is not None
                or (img.filepath and os.path.exists(bpy.path.abspath(img.filepath)))
                or img.source == "GENERATED"
            )
            if not ok:
                missing_imgs.add("%s -> %s" % (img.name, img.filepath))
        if node.type == "GROUP":
            walk_images(node.node_tree, seen, used_imgs, missing_imgs)


def main():
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    repo_root = Path(args.root or os.environ.get("ANIMATE_HARNESS_ROOT") or common.REPO_ROOT).resolve()

    scene = bpy.context.scene
    report = common.make_stamp(repo_root, bpy.app.version_string)
    report["source_blend"] = bpy.data.filepath

    arms = [obj for obj in scene.objects if obj.type == "ARMATURE"]
    rigs = [obj for obj in arms if obj.data.get("rig_id")]
    rig = rigs[0] if rigs else (arms[0] if arms else None)
    report["armatures"] = [obj.name for obj in arms]
    report["rigify_rig"] = rig.name if rigs else None
    if rig:
        names = rig.pose.bones.keys()
        report["bones"] = len(names)
        report["has_ik_controls"] = all(n in names for n in ("hand_ik.L", "hand_ik.R", "foot_ik.L", "foot_ik.R"))
        face_like = [n for n in names if any(k in n.lower() for k in ("face", "mouth", "brow", "eyelid", "lid", "jaw"))]
        report["face_control_bones"] = len(face_like)
        report["bone_collections"] = [c.name for c in rig.data.collections_all][:30]

    meshes = [obj for obj in scene.objects if obj.type == "MESH"]
    report["meshes"] = len(meshes)
    sk = [(obj.name, len(obj.data.shape_keys.key_blocks)) for obj in meshes if obj.data.shape_keys]
    report["meshes_with_shape_keys"] = sk[:10]
    driven_sk = 0
    for obj in meshes:
        ad = obj.data.shape_keys.animation_data if obj.data.shape_keys else None
        if ad:
            driven_sk += len(ad.drivers)
    report["shape_key_drivers"] = driven_sk

    mats = {slot.material for obj in meshes for slot in obj.material_slots if slot.material}
    report["materials"] = sorted(m.name for m in mats)
    missing_imgs, used_imgs = set(), set()
    seen = set()
    for mat in mats:
        if mat.use_nodes:
            walk_images(mat.node_tree, seen, used_imgs, missing_imgs)
    report["images_used"] = len(used_imgs)
    report["images_missing"] = sorted(missing_imgs)[:40]
    report["images_missing_count"] = len(missing_imgs)

    pts = [obj.matrix_world @ Vector(corner) for obj in meshes if obj.visible_get() for corner in obj.bound_box]
    if pts:
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        center = (lo + hi) / 2
        height = hi.z - lo.z
        report["height_m"] = round(height, 3)
        if not args.no_render:
            cam_data = bpy.data.cameras.new("KyoPreviewCam")
            cam_data.type = "ORTHO"
            cam_data.ortho_scale = max(0.1, height * 1.1)
            cam = bpy.data.objects.new("KyoPreviewCam", cam_data)
            scene.collection.objects.link(cam)
            cam.location = (center.x, lo.y - max(3.0, height * 2), center.z)
            cam.rotation_euler = (1.5708, 0, 0)
            scene.camera = cam

    if args.no_render:
        report["preview_skipped"] = True
    else:
        scene.render.resolution_x, scene.render.resolution_y = 480, 720
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(out_dir / "preview.png")
        try:
            if hasattr(scene.eevee, "taa_render_samples"):
                scene.eevee.taa_render_samples = 8
            bpy.ops.render.render(write_still=True)
            report["preview"] = scene.render.filepath
        except Exception as exc:
            report["preview_error"] = repr(exc)

    (out_dir / "inspect.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary_keys = (
        "rigify_rig", "bones", "has_ik_controls", "face_control_bones",
        "shape_key_drivers", "meshes", "images_used", "images_missing_count",
        "preview_error", "blender_version",
    )
    print("INSPECT", json.dumps({k: report.get(k) for k in summary_keys}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
