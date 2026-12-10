# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Repair Look and Borrow Texture search the picked character's own folder, not the scene's last setup's
(merged review 26 Nov 2026, texture_fix finding; lane L-review-rest). Headless Blender, synthetic characters.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_20_source_folder_blender.py

A. Set Up Character on a zip keeps the zip's path in the job (its extracted folder is removed after the setup).
B. Each finished setup notes on its rig what it was set up from (folder, or the archive for an archive setup).
C. Two characters, Alpha then Bravo: with Alpha picked, Repair Look links Alpha's own texture and Borrow Texture
   offers Alpha's files, never the same-name decoy in Bravo's folder (the last setup's pick).
D. Rigs set up before the note: the pick is used for the only character of a scene, or when the rig's own texture
   files sit in the pick's folder; otherwise no folder is searched (a stand-in, never another character's file).
Spec: docs/kyoushvi/specs/Q-20.md; handoff docs/kyoushvi/specs/L-review-rest-handoff.md.
"""
import os
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import RESULTS, ROOT, WORK, check, enable, make_job, make_result, png, run_setup  # noqa: E402

NOTE = "ky_source_path"   # the rig's note, written here and not read from the code under test


class StandInProcess:
    """The isolated worker, not started: launch_job only needs poll/terminate/wait."""

    def __init__(self, *_args, **_kwargs):
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 1

    def wait(self, timeout=None):
        return self.returncode


def same_path(first, second):
    return bool(first) and bool(second) and (os.path.normcase(os.path.abspath(str(first)))
                                             == os.path.normcase(os.path.abspath(str(second))))


def inside(path, folder):
    path, folder = (os.path.normcase(os.path.abspath(str(p))) for p in (path, folder))
    return path.startswith(folder + os.sep)


def launch_archive():
    """A. Set Up Character on a WuWa zip: the job keeps the zip, the model file and the extracted folder."""
    from setup_wizard.services.isolation import isolation_service
    models = WORK / "models"
    source = models / "Changli"
    source.mkdir(parents=True, exist_ok=True)
    (source / "R2T1ChangLiMd10011.fbx").write_bytes(b"Kaydara FBX Binary  \x00")
    png(source / "T_R2T1ChangLiMd10011Hair_D.png")
    archive = models / "Changli.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for path in source.iterdir():
            handle.write(path, "Changli/" + path.name)
    real_popen = isolation_service.subprocess.Popen

    def stand_in(command, *args, **kwargs):
        if isinstance(command, (list, tuple)) and command and "blender" in str(command[0]).lower():
            return StandInProcess(command, *args, **kwargs)
        return real_popen(command, *args, **kwargs)

    isolation_service.subprocess.Popen = stand_in
    try:
        result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", filepath=str(archive))
        job = dict(isolation_service._ACTIVE_JOB or {})
    finally:
        isolation_service.subprocess.Popen = real_popen
        if isolation_service._ACTIVE_JOB:
            isolation_service.cancel_job()
        if bpy.app.timers.is_registered(isolation_service._poll_job):
            bpy.app.timers.unregister(isolation_service._poll_job)
        isolation_service._POLL_TIMER_REGISTERED = False
    check("A1 Set Up Character on a zip starts a job", result == {"FINISHED"} and bool(job), (result, sorted(job)))
    check("A2 the job keeps the zip the user chose (its extracted folder is removed after the setup)",
          same_path(job.get("archive_path"), archive), job.get("archive_path"))
    check("A3 ... and the model file found inside it",
          Path(job.get("selected_model_file") or "x").name == "R2T1ChangLiMd10011.fbx", job.get("selected_model_file"))
    check("A4 the extracted folder is not the zip's folder (so it cannot be the rig's note)",
          bool(job.get("character_directory")) and not same_path(job.get("character_directory"), models),
          job.get("character_directory"))


def base_material(name, image=None):
    """A part as the NTE/Endfield setup leaves it: Principled Base Colour fed by an image node (empty = black)."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(bsdf.outputs["BSDF"], tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return material


def colour_image(material):
    from setup_wizard.kyoushvi import setup_audit
    node = setup_audit.base_colour_nodes(material)[0]
    return node.image


def images_of(obj):
    """(material, image name, file) of every image node of `obj`'s materials."""
    return [(m.name, n.image.name if n.image else "", n.image.filepath if n.image else "")
            for m in obj.data.materials if m and m.node_tree for n in m.node_tree.nodes if n.type == "TEX_IMAGE"]


def empty_slot(material):
    from setup_wizard.kyoushvi import setup_audit
    setup_audit.base_colour_nodes(material)[0].image = None


def main():
    enable()
    import setup_wizard
    check("the add-on under test is this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
    bpy.ops.wm.read_homefile(use_empty=True)
    launch_archive()

    # ---- B. the setup notes the source on each new rig
    paths = {name: make_result(name, "WUTHERING_WAVES") for name in ("Alpha", "Bravo", "Charlie")}
    folder = {name: WORK / "characters" / name for name in paths}
    bpy.ops.wm.read_homefile(use_empty=True)
    alpha = run_setup("Alpha", "WUTHERING_WAVES", paths["Alpha"])
    check("B1 a setup notes on the new rig the folder it was set up from",
          alpha is not None and same_path(alpha.get(NOTE), folder["Alpha"]), alpha and alpha.get(NOTE))
    bravo = run_setup("Bravo", "WUTHERING_WAVES", paths["Bravo"])
    alpha = bpy.data.objects.get("RIG-Alpha")
    check("B2 the second setup notes its own folder and leaves the first rig's note as it was",
          bravo is not None and same_path(bravo.get(NOTE), folder["Bravo"]) and same_path(alpha.get(NOTE),
                                                                                         folder["Alpha"]),
          (bravo and bravo.get(NOTE), alpha.get(NOTE)))
    from setup_wizard.services.isolation import isolation_service
    zipped = WORK / "downloads" / "Charlie.zip"
    job = make_job("Charlie", "WUTHERING_WAVES", paths["Charlie"], is_archive=True)
    job["archive_path"] = str(zipped)   # what launch_job keeps for an archive (part A)
    isolation_service._ACTIVE_JOB = job
    bpy.context.scene.gacha_setup_is_running = True
    isolation_service._poll_job()
    charlie = bpy.data.objects.get("RIG-Charlie")
    check("B3 an archive setup notes the archive, not its temporary extracted folder",
          charlie is not None and same_path(charlie.get(NOTE), zipped), charlie and charlie.get(NOTE))
    bpy.data.objects.remove(charlie, do_unlink=True)

    # ---- C. Alpha picked, Bravo set up last: Alpha's own folder is searched
    from setup_wizard.kyoushvi import texture_fix
    scene = bpy.context.scene
    own = folder["Alpha"] / "T_player_020_alpha_hair_d.png"
    png(own, (0.2, 0.5, 0.9, 1.0))
    decoy = folder["Bravo"] / own.name   # same name, another character's folder (the scene's last pick)
    png(decoy, (0.9, 0.1, 0.1, 1.0))
    body = next(obj for obj in scene.objects if obj.type == "MESH" and obj.parent is alpha)
    hair = base_material("MI_player_020_alpha_hair")
    body.data.materials.append(hair)
    bravo_body = next(obj for obj in scene.objects if obj.type == "MESH" and obj.parent is bravo)
    bravo_before = images_of(bravo_body)
    scene.ky_character_path = str(folder["Bravo"])
    scene.ky_character = alpha
    candidates = texture_fix._borrow_candidate_items(SimpleNamespace(material=hair.name, part_choice="NONE"),
                                                     bpy.context)
    offered = [item[0] for item in candidates if item[0] != "NONE"]
    check("C1 Borrow Texture for the picked character offers its own folder's texture, not the last setup's",
          offered and all(inside(path, folder["Alpha"]) for path in offered), offered)
    result = bpy.ops.kyoushvi.repair_look("EXEC_DEFAULT")
    linked = colour_image(hair)
    check("C2 Repair Look with Alpha picked links Alpha's own texture, not the same-name file of the last setup",
          result == {"FINISHED"} and linked is not None and same_path(bpy.path.abspath(linked.filepath), own),
          (result, linked and bpy.path.abspath(linked.filepath)))
    check("C3 ... and Bravo's materials are not touched",
          images_of(bravo_body) == bravo_before and len(bravo_before) > 0, bravo_before)

    # ---- D. rigs set up before the note
    del alpha[NOTE]
    empty_slot(hair)
    repaired = texture_fix.repair_look(scene, alpha)
    linked = colour_image(hair)
    check("D1 a rig without a note in a scene of several characters, the pick being another one's folder: a stand-in,"
          " never the other character's file",
          linked is not None and linked.name.startswith("MISSING TEX - ")
          and [r["kind"] for r in repaired] == ["stand_in"], (linked and linked.name, repaired))
    empty_slot(hair)
    scene.ky_character_path = str(folder["Alpha"])
    texture_fix.repair_look(scene, alpha)
    linked = colour_image(hair)
    check("D2 a rig without a note whose own textures sit in the pick's folder still gets the pick's texture",
          linked is not None and same_path(bpy.path.abspath(linked.filepath), own),
          linked and bpy.path.abspath(linked.filepath))
    alone = bpy.data.scenes.new("Alone")
    alone.collection.objects.link(alpha)
    alone.collection.objects.link(body)
    alone.ky_character_path = str(folder["Alpha"])
    empty_slot(hair)
    texture_fix.repair_look(alone, alpha)
    linked = colour_image(hair)
    check("D3 the only character of a scene without a note uses the scene's pick, as before",
          linked is not None and same_path(bpy.path.abspath(linked.filepath), own),
          linked and bpy.path.abspath(linked.filepath))
    bpy.data.scenes.remove(alone)
    alpha[NOTE] = str(WORK / "moved away" / "Alpha")
    scene.ky_character_path = str(folder["Bravo"])
    empty_slot(hair)
    texture_fix.repair_look(scene, alpha)
    linked = colour_image(hair)
    check("D4 a note whose folder is gone falls back like a rig without one (stand-in, not Bravo's file)",
          linked is not None and linked.name.startswith("MISSING TEX - "), linked and linked.name)

    failed = [name for name, ok in RESULTS if not ok]
    print("Q-20 source folder %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS),
                                                          len(failed)), flush=True)
    if failed:
        raise SystemExit("FAILED: %s" % ", ".join(failed))


main()
