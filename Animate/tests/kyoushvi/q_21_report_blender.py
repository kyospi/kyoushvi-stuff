# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-21 Setup Report by visible impact: tiers, Fix count from broken_images(), part names and Show-me.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_21_report_blender.py

Set R21_SKIP_HARNESS=1 to skip the real harness characters (E:/Keshii/Dev/test-runs).
Spec: docs/kyoushvi/specs/Q-21.md. Findings: SETUP-09, RELIABILITY-15 (AUDIT-10.json).
"""
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
SKIP_HARNESS = os.environ.get("R21_SKIP_HARNESS") == "1"

work = Path(tempfile.mkdtemp(prefix="q21_report_test_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(work / "config")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


def write_png(path, colour=(200, 160, 150), size=4):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = (b"\x00" + bytes(colour) * size) * size
    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    )


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "icons": []} if log is None else log

    def label(self, text="", icon="NONE", **_kwargs):
        self.log["labels"].append(text)
        self.log["icons"].append(icon)

    def operator(self, idname, text="", **_kwargs):
        props = SimpleNamespace(material="")
        self.log["operators"].append((idname, text, props))
        return props

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


def make_synthetic_character(scene):
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig_data = bpy.data.armatures.new("RIG-Hero")
    rig = bpy.data.objects.new("RIG-Hero", rig_data)
    rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
    scene.collection.objects.link(rig)

    mesh_data = bpy.data.meshes.new("Hero_LOD0")
    mesh_data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 0, 1)], [], [(0, 1, 2)])
    body = bpy.data.objects.new("Hero_LOD0", mesh_data)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    scene.collection.objects.link(body)

    # Material 0: face with valid readable image
    face_png = work / "T_hero_face_d.png"
    write_png(face_png)
    mat_face = bpy.data.materials.new("MI_player_010_hero_face")
    mat_face.use_nodes = True
    nt = mat_face.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(face_png))
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Material 1: hair with empty base colour node (Looks broken)
    mat_hair = bpy.data.materials.new("MI_player_010_female_hair_a.001")
    mat_hair.use_nodes = True
    nt2 = mat_hair.node_tree
    nt2.nodes.clear()
    bsdf2 = nt2.nodes.new("ShaderNodeBsdfPrincipled")
    tex2 = nt2.nodes.new("ShaderNodeTexImage")
    tex2.label = "Base Color"
    nt2.links.new(tex2.outputs["Color"], bsdf2.inputs["Base Color"])
    out2 = nt2.nodes.new("ShaderNodeOutputMaterial")
    nt2.links.new(bsdf2.outputs["BSDF"], out2.inputs["Surface"])

    # Material 2: cloth with empty mask slot only (base colour OK)
    cloth_png = work / "T_hero_cloth_d.png"
    write_png(cloth_png, (90, 110, 190))
    mat_cloth = bpy.data.materials.new("MI_player_010_female_cloth_a")
    mat_cloth.use_nodes = True
    nt3 = mat_cloth.node_tree
    nt3.nodes.clear()
    bsdf3 = nt3.nodes.new("ShaderNodeBsdfPrincipled")
    tex3 = nt3.nodes.new("ShaderNodeTexImage")
    tex3.image = bpy.data.images.load(str(cloth_png))
    nt3.links.new(tex3.outputs["Color"], bsdf3.inputs["Base Color"])
    mask_tex = nt3.nodes.new("ShaderNodeTexImage")
    mask_tex.label = "Texture_RGID (Non-Color)"
    nt3.links.new(mask_tex.outputs["Color"], bsdf3.inputs["Roughness"])
    out3 = nt3.nodes.new("ShaderNodeOutputMaterial")
    nt3.links.new(bsdf3.outputs["BSDF"], out3.inputs["Surface"])

    for m in (mat_face, mat_hair, mat_cloth):
        mesh_data.materials.append(m)
    return rig, body


def main():
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    check("Q-21 add-on loads from this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)

    from setup_wizard.kyoushvi import setup_audit, setup_report, setup_report_ui, texture_fix
    scene = bpy.context.scene
    rig, body = make_synthetic_character(scene)

    # 1. Worker audit collects sampled_images and the parts with their mesh names
    audit = setup_audit.collect_audit(str(work), scene)
    check("Q-21 collect_audit finds parts with mesh names and missing base colour",
          audit["parts"].get("MI_player_010_female_hair_a", {}).get("base_colour") == "missing"
          and audit["parts"]["MI_player_010_female_hair_a"]["meshes"] == ["Hero_LOD0"]
          and audit["parts"]["MI_player_010_hero_face"]["base_colour"] == "ok",
          audit["parts"])

    # 2. The eye highlight a render compare cleared drops to Info; a missing mask goes to May look different; the
    # hair without its colour goes to Looks broken
    log = (
        "[TEXTURE UTILS] Texture file not found: E:\\c\\T_EyesSecondHeightLight04_EG.png\n"
        "[TEXTURE UTILS] Texture file not found: E:\\c\\T_DefaultNormalMask_M.png\n"
    )
    report = setup_report.build_report({"state": "SUCCESS", "audit": audit}, log)
    setup_report_ui.store_report(scene, report)
    text = setup_report.format_text(report)
    check("Q-21 report separates Looks broken, May look different and Info tiers (ROADMAP Q-21)",
          "Looks broken (1)" in text and "May look different (1)" in text and "Info (1)" in text, text)
    check("Q-21 Looks broken names the part and mesh",
          "MI_player_010_female_hair_a" in text and "Hero_LOD0" in text)

    # 3. ROADMAP Q-21 / SETUP-09: Fix button count comes from broken_images(scene), NOT report warnings
    check("Q-21 Fix button count comes from broken_images() (0 here despite 2 report warnings)",
          len(texture_fix.broken_images(scene)) == 0 and scene.ky_broken_textures == 0,
          (len(texture_fix.broken_images(scene)), scene.ky_broken_textures))

    # 4. draw_summary renders tiered headings, part names, and Show-me button
    layout = FakeLayout()
    setup_report_ui.draw_summary(layout, bpy.context)
    labels = " | ".join(layout.log["labels"])
    show_ops = [(op, txt, p.material) for op, txt, p in layout.log["operators"] if op == "kyoushvi.show_part"]
    check("Q-21 panel summary shows Looks broken and May look different sections",
          "Looks broken" in labels and "May look different" in labels, labels)
    check("Q-21 panel summary includes a Show-me button for the broken part (ROADMAP Q-21)",
          len(show_ops) == 1 and show_ops[0][2] == "MI_player_010_female_hair_a", show_ops)

    # 5. Show-me operator selects the mesh and sets active_material_index to the broken slot (no data changed)
    verts_before = len(body.data.vertices)
    excluded_col = bpy.data.collections.new("ExcludedProp")
    scene.collection.children.link(excluded_col)
    prop_obj = bpy.data.objects.new("ExcludedBox", bpy.data.meshes.new("ExcludedBox"))
    excluded_col.objects.link(prop_obj)
    bpy.context.view_layer.layer_collection.children["ExcludedProp"].exclude = True
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    body.hide_viewport = True
    bpy.context.view_layer.objects.active = rig
    body.active_material_index = 0
    try:
        hidden_res = bpy.ops.kyoushvi.show_part("EXEC_DEFAULT", material="MI_player_010_female_hair_a")
    except RuntimeError as error:   # a WARNING report does not raise; keep any other error visible
        hidden_res = {"ERROR: %s" % error}
    check("Q-21 Show-me leaves a mesh the user hid hidden and unselected (the user's visibility is theirs)",
          hidden_res == {"CANCELLED"} and body.hide_viewport and not body.select_get()
          and body.active_material_index == 0, (hidden_res, body.hide_viewport, body.select_get()))
    body.hide_viewport = False
    res = bpy.ops.kyoushvi.show_part("EXEC_DEFAULT", material="MI_player_010_female_hair_a")
    check("Q-21 Show-me selects the mesh, ignores excluded collections and keeps geometry unchanged",
          res == {"FINISHED"} and body.select_get() and prop_obj.name not in bpy.context.view_layer.objects
          and bpy.context.view_layer.objects.active == body
          and body.active_material_index == 1 and len(body.data.vertices) == verts_before,
          (res, body.hide_viewport, body.select_get(), body.active_material_index))

    # 6. Harness characters (Changli, Carlotta, Nanally): ROADMAP Q-21 / SETUP-09 verify
    if not SKIP_HARNESS and (RUNS / "WUTHERING_WAVES").is_dir():
        from qa import q21_report
        for name in ("CHANGLI", "CARLOTTA"):
            found = q21_report.run_character(name)
            check("Q-21 harness %s is SUCCESS with 0 warnings and 0 Fix count (ROADMAP Q-21, SETUP-09 verify)" % name,
                  found["status"] == "SUCCESS" and found["warnings"] == 0 and found["button_count"] == 0,
                  {k: found[k] for k in ("status", "warnings", "button_count", "warning_lines")})
        nanally = q21_report.run_character("NANALLY")
        check("Q-21 harness NANALLY has Looks broken naming its mesh and 0 Fix count (ROADMAP Q-21, SETUP-09 verify)",
              nanally["looks_broken_section"]
              and nanally["mesh_named"].get("player_010_nanally_skin_LOD0") is True
              and nanally["button_count"] == 0,
              {k: nanally[k] for k in ("looks_broken_section", "mesh_named", "button_count", "warnings")})
    else:
        print("INFO harness checks skipped (R21_SKIP_HARNESS=%s)" % os.environ.get("R21_SKIP_HARNESS", ""), flush=True)

    failed = [name for name, ok in RESULTS if not ok]
    print("Q-21 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    sys.exit(1 if failed else 0)


main()
