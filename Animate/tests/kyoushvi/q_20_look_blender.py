# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-20 NTE pre-flight, Repair Look (whole-rip index + stand-ins) and opt-in Borrow Texture with preview.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_20_look_blender.py

Set R20_SKIP_HARNESS=1 to skip the real harness characters (Nanally, Mint swimsuit in E:/Keshii/Dev/test-runs).
Spec: docs/kyoushvi/specs/Q-20.md. Findings: SETUP-01, SETUP-10 (AUDIT-10.json).
"""
import json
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
SKIP_HARNESS = os.environ.get("R20_SKIP_HARNESS") == "1"

work = Path(tempfile.mkdtemp(prefix="q20_look_test_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(work / "config")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


def write_png(path, colour=(190, 140, 130), size=4):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = (b"\x00" + bytes(colour) * size) * size
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    )


def fake_uemodel(materials):
    out = bytearray(b"UEMODEL\x00")
    for name in materials:
        raw = name.encode("ascii")
        out += struct.pack("<i", len(raw)) + raw + b"\x00"
    return bytes(out)


class StandInProcess:
    def __init__(self, *_args, **_kwargs):
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 1

    def wait(self, timeout=None):
        return self.returncode


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": [], "icons": []} if log is None else log
        self.operator_context = "INVOKE_DEFAULT"

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def prop(self, _data, prop, **_kwargs):
        self.log["props"].append(prop)

    def template_icon(self, icon_value=0, **_kwargs):
        self.log["icons"].append(icon_value)

    def operator(self, idname, text="", **_kwargs):
        props = SimpleNamespace(outfit="", anyway=False, cancel=False, material="", filepath="")
        self.log["operators"].append((idname, text, props))
        return props

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


def build_fake_rip(base):
    rip = base / "rip"
    broken = rip / "Character" / "Hero" / "Hero"
    complete = rip / "Character" / "Hero" / "Hero swimsuit"
    other = rip / "Character" / "Other" / "Other"
    shared = rip / "Texture" / "CoreMaterials"
    for d in (broken, complete, other, shared):
        d.mkdir(parents=True, exist_ok=True)

    (broken / "player_010_hero_skin.uemodel").write_bytes(fake_uemodel([
        "MI_player_010_hero_face", "MI_player_010_female_cloth_a",
        "MI_player_010_female_hair_a", "MI_player_010_female_hair_b",
    ]))
    (broken / "MI_player_010_hero_face.json").write_text(
        json.dumps({"Textures": {"BaseColor": "/Game/T_player_010_hero_face_d.T_player_010_hero_face_d"}}),
        encoding="utf-8")
    (broken / "MI_player_010_female_hair_b.json").write_text(
        json.dumps({"Textures": {"BaseColor": "/Game/T_player_010_hero_hair_02_d.T_player_010_hero_hair_02_d"}}),
        encoding="utf-8")

    # Complete sibling outfit
    (complete / "player_010_hero_swimsuit.uemodel").write_bytes(fake_uemodel([
        "MI_player_010_hero_face", "MI_player_010_hero_swim_hair",
    ]))
    write_png(complete / "T_player_010_hero_face_d.png", (240, 210, 195))
    (complete / "MI_player_010_hero_swim_hair.json").write_text(
        json.dumps({"Textures": {"BaseColor": "/Game/T_player_010_hero_swim_hair_d.T_player_010_hero_swim_hair_d"}}),
        encoding="utf-8")
    write_png(complete / "T_player_010_hero_swim_hair_d.png", (190, 110, 120))

    # Exact texture for hair_b sits in another character's folder in the rip
    write_png(other / "T_player_010_hero_hair_02_d.png", (160, 130, 180))
    return rip, broken, complete, other


def build_synthetic_broken_scene(scene, broken_dir, complete_dir):
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new("RIG-Hero", bpy.data.armatures.new("RIG-Hero"))
    rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
    scene.collection.objects.link(rig)

    # Four quads facing -Y so a front camera sees all 4 materials cleanly
    mesh = bpy.data.meshes.new("player_010_hero_LOD0")
    verts = []
    faces = []
    for idx in range(4):
        x0 = -1.0 + idx * 0.5
        base = len(verts)
        verts.extend([(x0, 0.0, 0.0), (x0 + 0.45, 0.0, 0.0), (x0 + 0.45, 0.0, 1.5), (x0, 0.0, 1.5)])
        faces.append((base, base + 1, base + 2, base + 3))
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new("player_010_hero_LOD0", mesh)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    scene.collection.objects.link(obj)

    def make_mat(name, image=None):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeBsdfPrincipled")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], em.inputs["Base Color"])
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs["BSDF"], out.inputs["Surface"])
        return mat

    face_img = bpy.data.images.load(str(complete_dir / "T_player_010_hero_face_d.png"))
    # Slot 0: cloth_a.001 (empty, no tex in rip -> stand-in)
    m_cloth1 = make_mat("MI_player_010_female_cloth_a.001", None)
    # Slot 1: cloth_a.002 (duplicate copy of cloth_a -> must ALSO get repaired!)
    m_cloth2 = make_mat("MI_player_010_female_cloth_a.002", None)
    # Slot 2: hair_a (material_without_data wearing face sample texture -> stand-in, NOT auto sibling!)
    m_hair_a = make_mat("MI_player_010_female_hair_a.001", face_img)
    # Slot 3: hair_b (empty, exact tex T_player_010_hero_hair_02_d.png sits in Other/ -> rip_texture!)
    m_hair_b = make_mat("MI_player_010_female_hair_b.001", None)

    for idx, mat in enumerate((m_cloth1, m_cloth2, m_hair_a, m_hair_b)):
        mesh.materials.append(mat)
        mesh.polygons[idx].material_index = idx

    scene.ky_character_path = str(broken_dir)
    from setup_wizard.kyoushvi import setup_audit, setup_report, setup_report_ui
    audit = setup_audit.collect_audit(str(broken_dir), scene)
    status = {
        "state": "SUCCESS",
        "materials_without_data": ["MI_player_010_female_cloth_a", "MI_player_010_female_hair_a"],
        "audit": audit,
    }
    report = setup_report.build_report(status, "")
    setup_report_ui.store_report(scene, report)
    return rig, obj, (m_cloth1, m_cloth2, m_hair_a, m_hair_b)


def main():
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    check("Q-20 add-on loads from this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)

    from setup_wizard.kyoushvi import activity, setup_audit, setup_report, setup_report_ui, texture_fix, texture_search
    from setup_wizard.services.isolation import isolation_service
    from qa import q20_look   # the outcome measure's near-black line (40/255), not the add-on's own floor

    rip, broken_dir, complete_dir, other_dir = build_fake_rip(work)
    scene = bpy.context.scene

    # ---- 1. Pre-flight blocks incomplete NTE outfit and offers complete sibling outfit
    real_popen = isolation_service.subprocess.Popen

    def safe_popen(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and "blender" in str(cmd[0]).lower():
            return StandInProcess(cmd, *args, **kwargs)
        return real_popen(cmd, *args, **kwargs)

    def cancel_job():
        if isolation_service._ACTIVE_JOB:
            isolation_service.cancel_job()
        if bpy.app.timers.is_registered(isolation_service._poll_job):
            bpy.app.timers.unregister(isolation_service._poll_job)
        isolation_service._POLL_TIMER_REGISTERED = False

    isolation_service.subprocess.Popen = safe_popen
    try:
        res = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(broken_dir) + os.sep)
        waiting = texture_search.preflight_waiting(scene)
        check("Q-20 NTE pre-flight stops incomplete outfit before job starts (ROADMAP Q-20, SETUP-01)",
              res == {"CANCELLED"} and isolation_service._ACTIVE_JOB is None and waiting is not None,
              (res, isolation_service._ACTIVE_JOB is not None, bool(waiting)))
        check("Q-20 pre-flight lists missing parts and suggests complete sibling outfit",
              waiting is not None
              and {p["material"] for p in waiting["parts"]} == {
                  "MI_player_010_female_cloth_a", "MI_player_010_female_hair_a"}
              and [Path(p) for p in waiting["complete"]] == [complete_dir],
              waiting)

        layout = FakeLayout()
        setup_report_ui.draw_summary(layout, bpy.context)
        check("Q-20 pre-flight box draws complete outfit button and anyway button under Set Up Character",
              any(op == "kyoushvi.choose_outfit" for op, _t, _p in layout.log["operators"]), layout.log["operators"])

        # Picking the complete outfit starts setup on that folder
        res = bpy.ops.kyoushvi.choose_outfit("EXEC_DEFAULT", outfit=str(complete_dir))
        job = dict(isolation_service._ACTIVE_JOB or {})
        check("Q-20 choosing suggested complete outfit starts setup on that outfit",
              res == {"FINISHED"} and Path(job.get("character_directory", "")) == complete_dir
              and texture_search.preflight_waiting(scene) is None,
              (res, job.get("character_directory")))
        cancel_job()

        # Choosing 'Set up anyway' on the broken outfit runs it and remembers acceptance
        bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(broken_dir) + os.sep)
        res = bpy.ops.kyoushvi.choose_outfit("EXEC_DEFAULT", anyway=True)
        job = dict(isolation_service._ACTIVE_JOB or {})
        check("Q-20 'Set up anyway' launches the incomplete outfit",
              res == {"FINISHED"} and Path(job.get("character_directory", "")) == broken_dir,
              (res, job.get("character_directory")))
        cancel_job()

        res = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(broken_dir) + os.sep)
        check("Q-20 second launch of accepted outfit does not stop again",
              res == {"FINISHED"} and isolation_service._ACTIVE_JOB is not None, res)
        cancel_job()
    finally:
        cancel_job()
        isolation_service.subprocess.Popen = real_popen

    # ---- 2. Repair Look on synthetic broken character
    rig, obj, (m_cloth1, m_cloth2, m_hair_a, m_hair_b) = build_synthetic_broken_scene(scene, broken_dir, complete_dir)
    check("Q-20 scene starts with 3 broken parts counted", scene.ky_broken_parts == 3, scene.ky_broken_parts)

    # Pre-Q-20 .blend compatibility: ky_broken_parts defaults to 0 on old files, but Repair Look still draws
    scene.ky_broken_parts = 0
    old_layout = FakeLayout()
    texture_fix.draw(old_layout, bpy.context)
    check("Q-20 pre-Q-20 file (ky_broken_parts == 0) still shows Repair Look from stored report",
          any(op == "kyoushvi.repair_look" for op, _t, _p in old_layout.log["operators"]), old_layout.log["operators"])
    scene.ky_broken_parts = 3

    # Data safety: one Ctrl+Z after Repair Look gives back every material, image and the stored report exactly.
    def look_state():
        slots = sorted((m.name, tuple(n.image.name if n.image else "" for n in setup_audit.base_colour_nodes(m)))
                       for m in bpy.data.materials if m.node_tree)
        return (slots, sorted(image.name for image in bpy.data.images), bpy.context.scene.ky_setup_report,
                bpy.context.scene.ky_broken_parts, bpy.context.scene.ky_broken_textures)

    names = (rig.name, obj.name, m_cloth1.name, m_cloth2.name, m_hair_a.name, m_hair_b.name)
    bpy.ops.ed.undo_push(message="Q-20 before Repair Look")
    before_repair = look_state()
    undo_res = bpy.ops.kyoushvi.repair_look("EXEC_DEFAULT", True)   # as a click runs it: with its undo step
    repaired_state = look_state()
    bpy.ops.ed.undo()
    scene = bpy.context.scene      # undo reloads the file's data: earlier Python references are stale
    check("Q-20 one Ctrl+Z after Repair Look restores materials, images and the report exactly",
          undo_res == {"FINISHED"} and repaired_state != before_repair and look_state() == before_repair,
          (undo_res, repaired_state == before_repair))
    rig, obj = bpy.data.objects[names[0]], bpy.data.objects[names[1]]
    m_cloth1, m_cloth2, m_hair_a, m_hair_b = (bpy.data.materials[name] for name in names[2:])

    mark = activity.mark()
    res = bpy.ops.kyoushvi.repair_look("EXEC_DEFAULT")
    repair_logs = activity.logged_since(mark)
    repair_line = activity.line_text(activity.entries()[0]) if activity.entries() else ""
    check("Q-20 Repair Look operator finishes cleanly", res == {"FINISHED"}, res)
    check("Q-20 Repair Look logs once to Activity with Ctrl+Z hint (no duplicate entry)",
          len(repair_logs) == 1 and "Ctrl+Z" in repair_line, (repair_logs, repair_line))

    # Exact-name match in Other/ linked for hair_b
    img_hair_b = setup_audit.base_colour_nodes(m_hair_b)[0].image
    check("Q-20 Repair Look links exact texture found elsewhere in the rip (SETUP-10)",
          img_hair_b is not None and Path(bpy.path.abspath(img_hair_b.filepath)) == other_dir / "T_player_010_hero_hair_02_d.png",
          img_hair_b and img_hair_b.filepath)

    # Stand-ins created for cloth_a (.001 AND .002) and hair_a (NOT sibling swim_hair auto-borrowed!)
    img_c1 = setup_audit.base_colour_nodes(m_cloth1)[0].image
    img_c2 = setup_audit.base_colour_nodes(m_cloth2)[0].image
    img_ha = setup_audit.base_colour_nodes(m_hair_a)[0].image
    c1_rgb = tuple(img_c1.pixels[:3]) if img_c1 else (0.0, 0.0, 0.0)
    ha_rgb = tuple(img_ha.pixels[:3]) if img_ha else (0.0, 0.0, 0.0)
    check("Q-20 Repair Look fills both .001 and .002 copies with packed MISSING TEX stand-in above near-black",
          img_c1 is not None and img_c1 == img_c2 and img_c1.name.startswith("MISSING TEX - ")
          and img_c1.packed_file is not None and min(c1_rgb) > q20_look.NEAR_BLACK,
          (img_c1 and img_c1.name, img_c2 and img_c2.name, c1_rgb))
    check("Q-20 Repair Look replaces foreign face texture on material_without_data with stand-in, never auto-borrowing sibling",
          img_ha is not None and img_ha.name.startswith("MISSING TEX - ") and img_ha.packed_file is not None
          and min(ha_rgb) > q20_look.NEAR_BLACK,
          (img_ha and img_ha.name, ha_rgb))
    check("Q-20 Repair Look leaves 0 materials without base colour (SETUP-10 verify)",
          all(setup_audit.base_colour_state(m) == "ok" for m in (m_cloth1, m_cloth2, m_hair_a, m_hair_b))
          and scene.ky_broken_parts == 0,
          (scene.ky_broken_parts, [setup_audit.base_colour_state(m) for m in (m_cloth1, m_cloth2, m_hair_a, m_hair_b)]))

    report = setup_report_ui.load_report(scene)
    text = setup_report.format_text(report)
    check("Q-20 report moves repaired parts out of Looks broken and names every stand-in under May look different (ROADMAP Q-20)",
          "Looks broken" not in text and "May look different (2)" in text
          and img_c1.name in text and img_ha.name in text
          and any(f["category"] == "rip_texture" and f["name"] == "MI_player_010_female_hair_b"
                  for f in report["findings"]),
          text)

    # ---- 3. Opt-in Borrow Texture with preview
    layout = FakeLayout()
    texture_fix.draw(layout, bpy.context)
    check("Q-20 texture_fix.draw shows Borrow Texture when stand-ins exist",
          any(op == "kyoushvi.borrow_texture" for op, _t, _p in layout.log["operators"]), layout.log["operators"])

    swim_hair = complete_dir / "T_player_010_hero_swim_hair_d.png"
    borrow_layout = FakeLayout()
    texture_fix.KYOUSHVI_OT_BorrowTexture.draw(
        SimpleNamespace(layout=borrow_layout, material="MI_player_010_female_hair_a",
                        filepath=str(swim_hair), part_choice="MI_player_010_female_hair_a",
                        candidate=str(swim_hair)),
        bpy.context,
    )
    check("Q-20 Borrow Texture dialog draws texture preview box and UV warning cleanly",
          "T_player_010_hero_swim_hair_d.png" in borrow_layout.log["labels"]
          and any("UV" in label for label in borrow_layout.log["labels"]), borrow_layout.log["labels"])

    mark = activity.mark()
    res = bpy.ops.kyoushvi.borrow_texture("EXEC_DEFAULT", material="MI_player_010_female_hair_a",
                                          filepath=str(swim_hair))
    borrow_logs = activity.logged_since(mark)
    img_ha_after = setup_audit.base_colour_nodes(m_hair_a)[0].image
    report_after = setup_report_ui.load_report(scene)
    check("Q-20 opt-in Borrow Texture applies chosen sibling texture and records outfit_texture in report (SETUP-10)",
          res == {"FINISHED"} and img_ha_after is not None
          and Path(bpy.path.abspath(img_ha_after.filepath)) == swim_hair
          and any(f["category"] == "outfit_texture" and f["name"] == "MI_player_010_female_hair_a"
                  and setup_report.tier_of(f) == setup_report.DIFFERENT for f in report_after["findings"]),
          (res, img_ha_after and img_ha_after.filepath))
    check("Q-20 Borrow Texture logs once to Activity without duplicate entry",
          len(borrow_logs) == 1, borrow_logs)

    # Multi-character safety: a second character with the same short name and a different colour keeps the first intact
    orig_c1_rgb = tuple(img_c1.pixels[:3])
    other_standin = texture_fix._stand_in_image("MI_player_011_female_cloth_a", (0.25, 0.85, 0.35))
    check("Q-20 second character's stand-in colour does not overwrite the first character's stand-in",
          other_standin != img_c1 and other_standin.packed_file is not None
          and all(abs(a - b) < 1e-4 for a, b in zip(img_c1.pixels[:3], orig_c1_rgb)),
          (img_c1.name, other_standin.name, tuple(img_c1.pixels[:3]), orig_c1_rgb))

    # Multi-character colour sampling isolation & slotless material honesty
    rig2 = bpy.data.objects.new("RIG-Other", bpy.data.armatures.new("RIG-Other"))
    rig2["gacha_game"] = "NEVERNESS_TO_EVERNESS"
    scene.collection.objects.link(rig2)
    other_mesh = bpy.data.meshes.new("Other_LOD0")
    other_mesh.from_pydata([(2, 0, 0), (3, 0, 0), (2, 0, 1)], [], [(0, 1, 2)])
    other_obj = bpy.data.objects.new("Other_LOD0", other_mesh)
    other_obj.modifiers.new("Armature", "ARMATURE").object = rig2
    scene.collection.objects.link(other_obj)
    bright_green_png = work / "T_other_hair_d.png"
    write_png(bright_green_png, (10, 240, 20))
    mat_other_hair = bpy.data.materials.new("MI_player_099_other_hair")
    mat_other_hair.use_nodes = True
    nt_o = mat_other_hair.node_tree
    nt_o.nodes.clear()
    bsdf_o = nt_o.nodes.new("ShaderNodeBsdfPrincipled")
    tex_o = nt_o.nodes.new("ShaderNodeTexImage")
    tex_o.image = bpy.data.images.load(str(bright_green_png))
    nt_o.links.new(tex_o.outputs["Color"], bsdf_o.inputs["Base Color"])
    out_o = nt_o.nodes.new("ShaderNodeOutputMaterial")
    nt_o.links.new(bsdf_o.outputs["BSDF"], out_o.inputs["Surface"])
    other_mesh.materials.append(mat_other_hair)
    mat_slotless = bpy.data.materials.new("MI_player_010_slotless_hair")
    mat_slotless.use_nodes = True
    mat_slotless.node_tree.nodes.clear()
    obj.data.materials.append(mat_slotless)
    grouped_two = texture_fix._character_materials(scene)
    sampled_hero_hair = texture_fix._sample_part_colour(
        scene, "hair", grouped_two, ["MI_player_010_female_hair_a", "MI_player_010_female_hair_b"],
        target_meshes=[obj])
    check("Q-20 _sample_part_colour ignores another character's hair colour in a 2-character scene",
          sampled_hero_hair[1] < 0.6, sampled_hero_hair)
    slotless_err = ""
    try:
        texture_fix.borrow_texture(scene, "MI_player_010_slotless_hair", str(swim_hair))
    except ValueError as err:
        slotless_err = str(err)
    slotless_report = setup_report.build_report({
        "state": "SUCCESS",
        "materials_without_data": ["MI_player_010_slotless_hair"],
        "audit": setup_audit.collect_audit(str(broken_dir), scene),
    }, "")
    setup_report_ui.store_report(scene, slotless_report)
    slotless_repaired = texture_fix.repair_look(scene)
    check("Q-20 slotless material is not falsely marked repaired and Borrow Texture rejects it cleanly",
          "no colour texture slot" in slotless_err and slotless_repaired == []
          and "MI_player_010_slotless_hair" in setup_report.broken_parts(setup_report_ui.load_report(scene)),
          (slotless_err, slotless_repaired))
    bpy.data.objects.remove(other_obj, do_unlink=True)
    bpy.data.objects.remove(rig2, do_unlink=True)
    obj.data.materials.pop()

    # Multi-character data safety (merged review 26 Nov 2026, MEDIUM): two copies of one character, MI_..._body
    # working on A and MI_..._body.001 with an empty slot on B. Repair Look and Borrow Texture for B change only B's
    # empty slot: A's texture and B's own working copy (.002) stay exactly as they were.
    def twin(name, materials):
        twin_rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
        twin_rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
        scene.collection.objects.link(twin_rig)
        twin_mesh = bpy.data.meshes.new(name + "_LOD0")
        twin_mesh.from_pydata([(4, 0, 0), (5, 0, 0), (4, 0, 1)], [], [(0, 1, 2)])
        twin_obj = bpy.data.objects.new(name + "_LOD0", twin_mesh)
        twin_obj.modifiers.new("Armature", "ARMATURE").object = twin_rig
        scene.collection.objects.link(twin_obj)
        for mat_name, image in materials:
            mat = bpy.data.materials.new(mat_name)
            mat.use_nodes = True
            tree = mat.node_tree
            tree.nodes.clear()
            bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = image
            tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            tree.links.new(bsdf.outputs["BSDF"], tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
            twin_mesh.materials.append(mat)
        return twin_rig, twin_obj

    twin_png = work / "T_player_012_twin_body_d.png"
    write_png(twin_png, (200, 150, 120))
    twin_image = bpy.data.images.load(str(twin_png))
    own_png = work / "T_player_012_twin_body_own_d.png"
    write_png(own_png, (120, 200, 150))
    own_image = bpy.data.images.load(str(own_png))
    rig_a, obj_a = twin("RIG-TwinA", [("MI_player_012_twin_body", twin_image)])
    rig_b, obj_b = twin("RIG-TwinB", [("MI_player_012_twin_body.001", None),
                                      ("MI_player_012_twin_body.002", own_image)])
    mat_a = obj_a.data.materials[0]
    mat_b_empty, mat_b_own = obj_b.data.materials[0], obj_b.data.materials[1]

    def colour_of(mat):
        node = setup_audit.base_colour_nodes(mat)[0]
        return node.image.name if node.image else ""

    a_before, own_before = colour_of(mat_a), colour_of(mat_b_own)
    twin_repaired = texture_fix.repair_look(scene, rig_b)
    check("Q-20 Repair Look for one character fills only its empty slot: another character's same-name texture and "
          "its own working copy stay",
          colour_of(mat_a) == a_before == twin_image.name and colour_of(mat_b_own) == own_before == own_image.name
          and colour_of(mat_b_empty).startswith("MISSING TEX - ")
          and [item["material"] for item in twin_repaired] == ["MI_player_012_twin_body"],
          (colour_of(mat_a), colour_of(mat_b_empty), colour_of(mat_b_own), twin_repaired))
    texture_fix.borrow_texture(scene, "MI_player_012_twin_body", str(swim_hair), rig_b)
    swim_name = bpy.data.images.load(str(swim_hair), check_existing=True).name
    check("Q-20 Borrow Texture for one character changes only its stand-in slot, not another character's texture",
          colour_of(mat_a) == twin_image.name and colour_of(mat_b_own) == own_image.name
          and colour_of(mat_b_empty) == swim_name,
          (colour_of(mat_a), colour_of(mat_b_empty), colour_of(mat_b_own)))
    check("Q-20 Repair Look parts are counted per character: A has none, B's are its own",
          texture_fix.broken_parts(scene, rig_a) == [] and "MI_player_012_twin_body" not in
          texture_fix.broken_parts(scene, rig_b),
          (texture_fix.broken_parts(scene, rig_a), texture_fix.broken_parts(scene, rig_b)))
    for twin_obj in (obj_a, rig_a, obj_b, rig_b):
        bpy.data.objects.remove(twin_obj, do_unlink=True)

    # Whole-rip index in Fix Textures: broken image whose file sits in Other/ is relinked
    missing_rip_img = bpy.data.images.new("T_player_010_hero_hair_02_d.png", 2, 2)
    missing_rip_img.source = "FILE"
    missing_rip_img.filepath = str(work / "gone" / "T_player_010_hero_hair_02_d.png")
    extra_node = m_cloth1.node_tree.nodes.new("ShaderNodeTexImage")
    extra_node.image = missing_rip_img
    fixed_map, still_missing = texture_fix.fix(scene)
    check("Q-20 Fix Textures uses whole-rip index to find textures in other character folders (SETUP-10)",
          missing_rip_img.name in fixed_map and not still_missing
          and Path(fixed_map[missing_rip_img.name]) == other_dir / "T_player_010_hero_hair_02_d.png",
          (fixed_map, still_missing))

    # Replacing a broken base-colour file via Repair Look also drops its stale character_texture finding
    stale_img = bpy.data.images.new("T_missing_cloth_file_d.png", 2, 2)
    stale_img.source = "FILE"
    stale_img.filepath = str(work / "gone" / "T_missing_cloth_file_d.png")
    setup_audit.base_colour_nodes(m_cloth1)[0].image = stale_img
    setup_audit.base_colour_nodes(m_cloth2)[0].image = stale_img
    stale_report = setup_report.build_report({
        "state": "SUCCESS",
        "audit": setup_audit.collect_audit(str(broken_dir), scene),
    }, "")
    setup_report_ui.store_report(scene, stale_report)
    bpy.ops.kyoushvi.repair_look("EXEC_DEFAULT")
    cleaned_report = setup_report_ui.load_report(scene)
    check("Q-20 Repair Look drops replaced broken-file character_texture finding from Looks broken",
          "Looks broken" not in setup_report.format_text(cleaned_report)
          and not any(f["name"] == "T_missing_cloth_file_d.png" for f in cleaned_report["findings"]),
          cleaned_report["findings"])

    # ---- 4. Harness characters (Nanally & Mint swimsuit): ROADMAP Q-20 / SETUP-01 & SETUP-10 verify
    if not SKIP_HARNESS and (RUNS / "NEVERNESS_TO_EVERNESS").is_dir():
        for name, expected_standins in (("NANALLY", 5), ("MINT", 3)):
            found = q20_look.run_character(name, "repair_look", work)
            # ROADMAP Q-20 / SETUP-01 verify: black/magenta under 2 % of the character mask
            check("Q-20 harness %s near-black + magenta < 2%% after Repair Look (ROADMAP Q-20, SETUP-01 verify)" % name,
                  found["mask"] > 1000 and found["bad"] < 0.02, found)
            check("Q-20 harness %s lists all %d stand-ins and leaves 0 broken parts (SETUP-10 verify)"
                  % (name, expected_standins),
                  len(found["stand_ins"]) == expected_standins and bpy.context.scene.ky_broken_parts == 0,
                  (found["stand_ins"], bpy.context.scene.ky_broken_parts))
            rep = setup_report_ui.load_report(bpy.context.scene)
            rep_text = setup_report.format_text(rep)
            check("Q-20 harness %s report names each stand-in under May look different with 0 Looks broken" % name,
                  "Looks broken" not in rep_text and all(s in rep_text for s in found["stand_ins"]),
                  (found["stand_ins"], "Looks broken" in rep_text))
    else:
        print("INFO harness checks skipped (R20_SKIP_HARNESS=%s)" % os.environ.get("R20_SKIP_HARNESS", ""), flush=True)

    failed = [name for name, ok in RESULTS if not ok]
    print("Q-20 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    sys.exit(1 if failed else 0)


main()
