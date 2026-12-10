# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-11 setup job, undo and post-append audit, through the real Set Up Character host code (no worker Blender).

Spec: docs/kyoushvi/specs/S1-11.md. Findings: RELIABILITY-V5, SETUP-08, PERF-13, ENG-V3.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_11_setup_job_blender.py

1. The poll timer: _ensure_poll_timer asks Blender whether the timer is there, not a flag a file load leaves behind.
2. A file opened while a setup still runs (a stand-in worker that sleeps): the job is stopped with an Activity line
   naming the character, its process ends, a file saved mid-setup no longer says "running", and the next setup
   arrives.
3. A forced append error and a rig without gacha_game: the Setup Report and the panel's line say FAILED.
4. A zero-byte PNG named like a required NTE texture: load_or_get_image prints 'Texture unreadable', the worker audit
   and the second audit in the user's scene report it, Fix Textures counts it and links a readable copy.
5. An archive setup packs only its own images. In background mode no undo step is pushed (there is no undo stack);
   tests/kyoushvi/s1_11_setup_windowed.py checks Ctrl+Z in a window.
"""
import contextlib
import io
import subprocess
import sys
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import (ROOT, RESULTS, WORK, activity_texts, check, enable, make_job, make_result,  # noqa: E402
                         png, run_setup)


def sleeping_process(seconds=60):
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(%d)" % seconds])


def report():
    from setup_wizard.kyoushvi import setup_report_ui
    return setup_report_ui.load_report(bpy.context.scene)


def categories(found, level=None):
    return {(f["category"], f["name"]) for f in found["findings"] if level is None or f["level"] == level}


def main():
    enable()
    import setup_wizard
    check("S1-11 the add-on under test is this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
    paths = {name: make_result(name, "WUTHERING_WAVES") for name in ("Echo", "Foxtrot", "Golf")}
    paths["Untagged"] = make_result("Untagged", "WUTHERING_WAVES", tagged=False)
    nte = WORK / "characters" / "Nanally" / "Nanally fashion"
    nte.mkdir(parents=True, exist_ok=True)
    broken = nte / "T_player_010_nanally_face_d.png"
    broken.write_bytes(b"")
    png(WORK / "characters" / "Nanally" / "Nanally swimsuit" / broken.name, (0.9, 0.7, 0.6, 1.0))
    paths["Nanally"] = make_result("Nanally", "NEVERNESS_TO_EVERNESS", texture=broken)

    bpy.ops.wm.read_homefile(use_empty=True)
    enable()
    from setup_wizard.kyoushvi import hooks, setup_audit, setup_report, texture_fix
    from setup_wizard.services.isolation import isolation_service
    from setup_wizard.utils import texture_utils
    scene = bpy.context.scene

    # ---- 1. the poll timer
    if bpy.app.timers.is_registered(isolation_service._poll_job):
        bpy.app.timers.unregister(isolation_service._poll_job)
    isolation_service._POLL_TIMER_REGISTERED = True     # what a file load used to leave behind
    isolation_service._ensure_poll_timer()
    check("S1-11 the poll timer is registered again although the old flag says it is",
          bpy.app.timers.is_registered(isolation_service._poll_job))
    bpy.app.timers.unregister(isolation_service._poll_job)

    # ---- 2. a file opened while a setup runs
    worker = sleeping_process()
    job = make_job("Echo", "WUTHERING_WAVES", paths["Echo"], process=worker)
    job["character_directory"] = str(WORK / "characters" / "Echo")
    isolation_service._ACTIVE_JOB = job
    isolation_service._ensure_poll_timer()
    scene.gacha_setup_is_running = True
    scene.gacha_setup_status = "Importing textures..."
    saved = WORK / "saved_mid_setup.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(saved), copy=True)
    started = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    scene = bpy.context.scene
    ended = worker.wait(timeout=10) is not None
    check("S1-11 opening a file stops the setup job that was still running",
          isolation_service._ACTIVE_JOB is None and not isolation_service.job_is_running(), isolation_service._ACTIVE_JOB)
    check("S1-11 its background Blender is ended", ended and worker.returncode is not None,
          "%.2f s" % (time.perf_counter() - started))
    check("S1-11 its temporary folder is removed", not Path(job["job_dir"]).exists(), job["job_dir"])
    lines = [t for t in activity_texts() if "stopped the setup of Echo" in t]
    check("S1-11 Activity says which setup stopped and what to press", lines and "Set Up Character again" in lines[-1],
          activity_texts()[-3:])
    check("S1-11 a file saved mid-setup no longer says the setup is running",
          not scene.gacha_setup_is_running and "did not finish" in scene.gacha_setup_status, scene.gacha_setup_status)
    isolation_service._ACTIVE_JOB = make_job("Foxtrot", "WUTHERING_WAVES", paths["Foxtrot"])
    isolation_service._ensure_poll_timer()
    check("S1-11 the next setup gets its poll timer", bpy.app.timers.is_registered(isolation_service._poll_job))
    bpy.app.timers.unregister(isolation_service._poll_job)
    scene.gacha_setup_is_running = True
    isolation_service._poll_job()
    rig = bpy.data.objects.get("RIG-Foxtrot")
    check("S1-11 the next setup after the file load arrives", rig is not None and rig.name in scene.objects)
    check("S1-11 ... with a clean report", report()["status"] == setup_report.SUCCESS and report()["scene_checked"],
          report()["headline"])
    check("S1-11 ... and the panel is not stuck on running", not scene.gacha_setup_is_running)
    check("S1-11 in background mode no undo step is pushed (no undo stack), without an error",
          hooks.last_run().get("undo") is False and not any("undo step" in t for t in activity_texts()))

    # ---- 3. a forced append error, and a rig nobody tagged
    real_append = isolation_service.append_result

    def broken_append(*_args, **_kwargs):
        raise RuntimeError("the result file could not be read")

    isolation_service.append_result = broken_append
    try:
        run_setup("Golf", "WUTHERING_WAVES", paths["Golf"])
    finally:
        isolation_service.append_result = real_append
    found = report()
    check("S1-11 an append error makes the Setup Report FAILED", found["status"] == setup_report.FAILED,
          found["headline"])
    check("S1-11 ... naming the error", any(f["category"] == "append_error" and "could not be read" in f["name"]
                                            for f in found["findings"]), found["findings"][:2])
    check("S1-11 ... and the panel line is a failure, never 'completed successfully'",
          "error" in scene.gacha_setup_status.lower() and "successfully" not in scene.gacha_setup_status,
          scene.gacha_setup_status)
    run_setup("Untagged", "", paths["Untagged"])
    found = report()
    check("S1-11 a rig without gacha_game makes the report FAILED",
          found["status"] == setup_report.FAILED and ("unmarked_rig", "RIG-Untagged") in categories(found),
          found["headline"])
    check("S1-11 ... and the panel line says so", scene.gacha_setup_status == found["headline"]
          and scene.gacha_setup_status.startswith("Setup failed"), scene.gacha_setup_status)

    # ---- 4. a zero-byte texture
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        loaded = texture_utils.load_or_get_image(str(broken))
    printed = output.getvalue()
    check("S1-11 load_or_get_image refuses the zero-byte PNG and says so",
          loaded is None and "Texture unreadable: " in printed and broken.name in printed, printed.strip()[-160:])
    worker_report = setup_report.build_report({"state": "SUCCESS"}, printed)
    check("S1-11 that log line turns the worker's report into SUCCESS WITH WARNINGS naming the file",
          worker_report["status"] == setup_report.SUCCESS_WITH_WARNINGS
          and ("texture_unreadable", broken.name) in categories(worker_report, "warning"), worker_report["headline"])
    holder = bpy.data.materials.new("AuditHolder")
    node = holder.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(broken), check_existing=True)
    audit_mesh = bpy.data.objects.new("AuditMesh", bpy.data.meshes.new("AuditMesh"))
    audit_mesh.data.materials.append(holder)
    scene.collection.objects.link(audit_mesh)
    audit = setup_audit.collect_audit(str(nte), scene)
    check("S1-11 the worker audit lists the used image that cannot be read",
          [i["name"] for i in audit["unreadable_images"]] == [node.image.name] and "0 bytes"
          in audit["unreadable_images"][0]["reason"], audit["unreadable_images"])
    bpy.data.objects.remove(audit_mesh)
    bpy.data.materials.remove(holder)
    scene.ky_character_path = str(nte)
    run_setup("Nanally", "NEVERNESS_TO_EVERNESS", paths["Nanally"])
    found = report()
    check("S1-11 the second audit in the user's scene reports the unreadable texture: SUCCESS WITH WARNINGS",
          found["status"] == setup_report.SUCCESS_WITH_WARNINGS
          and any(c == "texture_unreadable" and broken.name in n for c, n in categories(found, "warning")),
          sorted(categories(found)))
    check("S1-11 the Fix Textures button counts it", scene.ky_broken_textures >= 1, scene.ky_broken_textures)
    bad = [image for image in texture_fix.broken_images(scene) if broken.name in image.name]
    check("S1-11 Fix Textures sees the unreadable file as broken", len(bad) == 1, [i.name for i in bad])
    result = bpy.ops.kyoushvi.fix_textures()
    image = bad[0] if bad else None
    check("S1-11 Fix Textures links the readable copy from the other outfit, not the broken file again",
          result == {"FINISHED"} and image is not None and Path(image.filepath).parent.name == "Nanally swimsuit"
          and tuple(image.size) == (4, 4), image and (image.filepath, tuple(image.size)))

    # ---- 5. archive setups pack only their own images
    mine = WORK / "user" / "T_user_poster.png"
    png(mine)
    poster = bpy.data.images.load(str(mine))
    poster.use_fake_user = True
    archive = make_result("Hotel", "WUTHERING_WAVES")
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    scene = bpy.context.scene
    poster = bpy.data.images.load(str(mine))
    poster.use_fake_user = True
    run_setup("Hotel", "WUTHERING_WAVES", archive, is_archive=True)
    hotel = [i for i in bpy.data.images if "T_Hotel_D" in i.name]
    check("S1-11 an archive setup packs its own textures", hotel and all(i.packed_file is not None for i in hotel),
          [(i.name, i.packed_file is not None) for i in hotel])
    check("S1-11 ... and never the user's other images", poster.packed_file is None)
    check("S1-11 ... and says how many it packed", hooks.last_run().get("packed") == len(hotel),
          hooks.last_run().get("packed"))

    failed = [name for name, ok in RESULTS if not ok]
    print("S1-11 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    if failed:
        raise SystemExit("FAILED: %s" % ", ".join(failed))


main()
