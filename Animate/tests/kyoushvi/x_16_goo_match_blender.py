# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16 Blender test: goo_match/render.py renders a small test scene, paints the region mask, and never saves.

Spec: docs/kyoushvi/specs/X-16.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_16_goo_match_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi" / "goo_match"))
work = Path(tempfile.mkdtemp(prefix="x16_goo_match_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


import render  # noqa: E402


def material(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = colour
    return m


def build(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=0.2, location=(0, 0, 1.5))
    face = bpy.context.object
    face.name = "S_actor_test_face_01"
    face.data.materials.append(material("M_face_01", (0.9, 0.7, 0.6, 1)))
    bpy.ops.mesh.primitive_cube_add(size=0.05, location=(0.06, -0.12, 1.5))
    hair = bpy.context.object
    hair.name = "hair_card"
    hair.data.materials.append(material("M_hair_01", (0.1, 0.6, 0.2, 1)))
    bpy.ops.object.light_add(type="SUN", location=(0, -2, 3))
    scene.world = bpy.data.worlds.new("w")
    scene.world.color = (0.2, 0.2, 0.2)
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    return path


def run(png, variant):
    render.main(["blender", "--", "--out", str(png), "--camera", "face", "--variant", variant, "--samples", "1",
                 "--res", "60x80", "--face", "face_01", "--repo", str(ROOT)])
    return np.asarray(bpy.data.images.load(str(png)).pixels[:]).reshape(80, 60, 4)[::-1, :, :3]


blend = build(work / "scene.blend")
stamp = (blend.stat().st_mtime_ns, blend.stat().st_size)

check("R1 region names map as in the Endfield files",
      [render.region_of(n) for n in ("M_actor_hair_01", "Outline_face", "M_iris_L", "M_cloth_jacket_01",
                                     "M_face_01", "M_body_01", "Thing")]
      == ["hair", "outline", "eyes", "cloth", "face", "body", "other"])
check("R2 PMX material names (Animate's NoTables copies) map to their regions",
      [render.region_of(n) for n in ("NT Avatar_PMX_面", "NT Avatar_PMX_目白", "NT Avatar_PMX_睫眉", "NT Avatar_PMX_发影",
                                     "NT Avatar_PMX_肌", "NT Avatar_PMX_尾", "NT Avatar_PMX_口内", "NT Avatar_PMX_Cloth1")]
      == ["face", "eyes", "eyes", "hair", "body", "hair", "face", "cloth"])

bpy.ops.wm.open_mainfile(filepath=str(blend))
mask = run(work / "mask.png", "mask")
# The face camera sits 0.18 m under the face's centre (85 mm, 1.9 m away: 0.40 m half height over 40 rows), so the
# 0.2 m cube shows 8-28 rows above the image centre; row 16 col 26 is on the cube and clear of the hair card.
centre, corner = mask[16, 26], mask[2, 2]
check("M1 the mask render has the asked size", mask.shape[:2] == (80, 60), mask.shape)
check("M2 the face is painted the face colour (green)", centre[1] > 0.9 and centre[0] < 0.1 and centre[2] < 0.1,
      centre.tolist())
check("M3 the hair card is painted the hair colour (red)",
      any(p[0] > 0.9 and p[1] < 0.1 for row in mask for p in row), "")
check("M4 the background is black", corner.max() < 0.05, corner.tolist())
info = json.loads((work / "mask.png.json").read_text(encoding="utf-8"))
check("M5 the report names each material's region", info["regions"].get("M_hair_01") == "hair", info["regions"])

bpy.ops.wm.open_mainfile(filepath=str(blend))
lit = run(work / "lit.png", "vp+std+vanilla+ko:Cast Shadows")
info = json.loads((work / "lit.png.json").read_text(encoding="utf-8"))
check("L1 the lit render is not flat", float(lit.std()) > 0.01, float(lit.std()))
check("L2 std and the knock-outs run where the file has no Goo nodes",
      info["std"] == [0, 0] and info["vanilla_unlinked"] == 0 and info["ko:Cast Shadows"] == 0, info)
check("L3 the render engine is reported", bool(info["engine"]), info["engine"])

check("F1 the source file is never saved", (blend.stat().st_mtime_ns, blend.stat().st_size) == stamp)

failed = [name for name, ok in RESULTS if not ok]
print("X-16 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
