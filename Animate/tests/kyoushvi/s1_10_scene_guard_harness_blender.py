# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-10 acceptance on real characters: Yvonne and Nanally join a 30 fps Changli scene and change nothing in it.

Spec: docs/kyoushvi/specs/S1-10.md. Findings: SETUP-03, SETUP-07, RELIABILITY-V1, PRODUCT-V1, SETUP-V2, SETUP-16.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/s1_10_scene_guard_harness_blender.py

The harness results under E:/Keshii/Dev/test-runs (KYOUSHVI_TEST_RUNS names another folder) are what the isolated
worker saved for Changli (WuWa), Yvonne (Endfield) and Nanally (NTE). Each one is ended through
isolation_service._poll_job, as Set Up Character ends a setup, with the harness's own worker log and steps and a
finished stand-in process. The result files are only read; the scene is never saved.
Changli arrives first in a fresh scene (it must become 30 fps), then Kyoushvi's Shot settings go on (Alpha, Night,
light from the left, Fast preview), then Yvonne and Nanally: every scene setting, Changli's materials, modifiers
and light, must be as before, and each new character must get the tint and the Fast preview modifier.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import (ROOT, RESULTS, SHOT_FPS, activity_texts, character_facts, check, enable, scene_facts,  # noqa: E402
                         tint_of)

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
CHARACTERS = {   # name: (harness folder, result file, game)
    "Changli": (RUNS / "WUTHERING_WAVES", "Changli_result.blend", "WUTHERING_WAVES"),
    "Yvonne": (RUNS / "ARKNIGHTS_ENDFIELD", "Yvonne_result.blend", "ARKNIGHTS_ENDFIELD"),
    "Nanally": (RUNS / "NEVERNESS_TO_EVERNESS", "Nanally_result.blend", "NEVERNESS_TO_EVERNESS"),
}
JOBS = Path(tempfile.mkdtemp(prefix="s1_10_harness_jobs_"))


def setup(name):
    """Set Up Character's last part for a harness character; returns (new rigs, seconds of the host's work)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.services.isolation import isolation_service
    folder, result, game = CHARACTERS[name]
    job_file = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    report = json.loads((folder / "setup_report.json").read_text(encoding="utf-8"))
    job = JOBS / name
    job.mkdir()
    status = job / "status.json"
    status.write_text(json.dumps({"state": "SUCCESS", "message": "Setup completed successfully.", "game_type": game,
                                  "steps": report.get("steps", [])}), encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    scene = bpy.context.scene
    before = set(pm.find_characters(scene))
    isolation_service._ACTIVE_JOB = {
        "process": process, "status_path": str(status), "result_path": str(folder / result), "job_dir": str(job),
        "log_path": str(folder / "blender.log"), "log_handle": open(job / "host.log", "w"),
        "originating_scene_name": scene.name, "game_type": game, "is_archive": False,
        "character_directory": job_file.get("character_directory", "")}
    scene.gacha_setup_is_running = True
    started = time.perf_counter()
    isolation_service._poll_job()
    seconds = time.perf_counter() - started
    return [rig for rig in pm.find_characters(scene) if rig not in before], seconds


def main():
    missing = [str(folder / result) for folder, result, _g in CHARACTERS.values() if not (folder / result).is_file()]
    if missing:
        raise SystemExit("FAILED: harness results missing: %s" % ", ".join(missing))
    enable()
    import setup_wizard
    check("S1-10 harness: the add-on under test is this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
    from setup_wizard.kyoushvi import character, performance_mode_ui, scene_guard, setup_report_ui, timebase
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import shot_extras
    scene = bpy.context.scene

    rigs, seconds = setup("Changli")
    changli = rigs[0] if rigs else None
    print("NOTE Changli added in %.1f s" % seconds, flush=True)
    check("S1-10 harness: Changli arrives", changli is not None)
    check("S1-10 harness: a fresh WuWa setup is %d fps" % SHOT_FPS,
          abs(timebase.fps(scene) - SHOT_FPS) < 1e-6, timebase.fps(scene))
    report = setup_report_ui.load_report(scene)
    check("S1-10 harness: Changli's report is not FAILED", report["status"] != "FAILED", report["headline"])

    character.pick(bpy.context, changli)
    scene.ky_shot_background = "TRANSPARENT"
    scene.ky_look_preset = "NIGHT"
    scene.ky_shot_light = "LEFT"
    changed, messages = performance_mode_ui.switch(scene, True)
    check("S1-10 harness: Fast preview on for Changli", changed and pm.is_enabled(scene), messages)
    before = scene_facts(scene)
    changli_before = character_facts(changli)
    changli_tint = tint_of(changli)
    check("S1-10 harness: Changli wears the Night tint", changli_tint is not None and changli_tint != (1.0, 1.0, 1.0),
          changli_tint)

    for name in ("Yvonne", "Nanally"):
        rigs, seconds = setup(name)
        print("NOTE %s added in %.1f s" % (name, seconds), flush=True)
        rig = rigs[0] if rigs else None
        check("S1-10 harness: %s arrives" % name, rig is not None)
        if rig is None:
            continue
        after = scene_facts(scene)
        for key in before:
            check("S1-10 harness: adding %s keeps the scene's %s" % (name, key), after[key] == before[key],
                  "%s -> %s" % (before[key], after[key]))
        check("S1-10 harness: Changli is as before after %s arrives" % name, character_facts(changli) == changli_before)
        tint = tint_of(rig)
        check("S1-10 harness: %s gets the tint the Look panel shows" % name, tint == changli_tint, (tint, changli_tint))
        check("S1-10 harness: %s gets the Fast preview modifier" % name,
              any(m.name == pm.MODIFIER_NAME for o in pm.character_meshes(scene, [rig]) for m in o.modifiers))
        lights = shot_extras.light_objects(scene, rig)
        if lights:
            turned = all("ky_light_rest" in light for light in lights)
            check("S1-10 harness: %s's light is turned from where its setup left it" % name, turned,
                  [light.name for light in lights])
        else:
            print("NOTE %s's shader has no light direction empty to turn" % name, flush=True)
        report = setup_report_ui.load_report(scene)
        check("S1-10 harness: %s's report is not FAILED and notes what was kept" % name,
              report["status"] != "FAILED" and any(f["category"] == "scene_kept" for f in report["findings"]),
              report["headline"])
        record = scene_guard.kept(scene)
        print("NOTE kept for %s: %s" % (name, record and scene_guard.kept_text(record)), flush=True)
        print("NOTE %s report: %s; scene findings %s" % (name, report["headline"], [
            (f["level"], f["category"], f["name"]) for f in report["findings"]
            if f["category"] in ("scene_step", "outline_missing", "light_missing", "texture_unreadable",
                                 "unmarked_rig", "scene_colour")]), flush=True)
    print("NOTE activity: %s" % activity_texts()[-4:], flush=True)

    failed = [name for name, ok in RESULTS if not ok]
    print("S1-10 harness %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
          flush=True)
    if failed:
        raise SystemExit("FAILED: %s" % ", ".join(failed))


main()
