# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-21 outcome measure: what the Setup Report and its button tell the user about a harness character.

Spec: docs/kyoushvi/specs/Q-21.md. Findings SETUP-09 and RELIABILITY-15 (AUDIT-10.json); their verify texts give the
checks: "The Changli/Carlotta harness reports become SUCCESS with no red button. Nanally shows a 'Looks broken' item
naming the body and hair meshes."

How: the harness result (E:/Keshii/Dev/test-runs, read only) is appended into a fresh scene the way Set Up
Character's last step does, then the report is made the way a setup makes it: the worker's report from the harness's
own status.json and log, with the worker audit (setup_audit.collect_audit) run again on the appended character (the
result file is what the worker saved right after its audit, so a new checkout's audit sees what its worker would
have seen), then the second audit in the user's scene merged in and the report stored on the scene. Nothing here
reads the add-on's tier rules: the numbers are the report's own status, warning count, the Fix button's count and
the text of the findings, so an older checkout is measured the same way (BEFORE).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q21_report.py -- \
        --root <checkout> [--character CHANGLI|CARLOTTA|JINHSI|NANALLY|MINT|YVONNE|LAEVATAIN] [--out result.json]

prints one METRIC line per character. No rendering: no GPU lock needed.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
# name -> harness folder (each holds <Name>_result.blend, job.json, status.json and blender.log)
HARNESS = {
    "CHANGLI": RUNS / "WUTHERING_WAVES", "CARLOTTA": RUNS / "runs2" / "WUWA_CARLOTTA",
    "JINHSI": RUNS / "runs2" / "WUWA_JINHSI", "NANALLY": RUNS / "NEVERNESS_TO_EVERNESS",
    "MINT": RUNS / "runs2" / "NTE_MINT_SWIMSUIT", "YVONNE": RUNS / "ARKNIGHTS_ENDFIELD",
    "LAEVATAIN": RUNS / "runs2" / "AKE_LAEVATAIN_PMX",
}


class Run:
    """One harness character: its result file, the folder it was set up from, its game, status and log."""

    def __init__(self, name):
        self.name = name.upper()
        self.folder = HARNESS[self.name]
        job = json.loads((self.folder / "job.json").read_text(encoding="utf-8"))
        self.character_dir = job.get("character_directory", "")
        self.game = job.get("game_type", "")
        self.blend = next(self.folder.glob("*_result.blend"))
        status = self.folder / "status.json"
        self.status = json.loads(status.read_text(encoding="utf-8")) if status.is_file() else {"state": "SUCCESS"}
        self.log = (self.folder / "blender.log").read_text(encoding="utf-8", errors="replace")


def fresh_scene():
    """The current scene emptied of meshes and of any character a previous run appended (with their orphaned
    data), so each character is measured alone. The startup cube would also stand in front of a camera."""
    import bpy
    scene = bpy.context.scene
    for obj in [obj for obj in scene.objects if obj.type in ("MESH", "ARMATURE", "EMPTY", "CURVE")]:
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    return scene


def append(run):
    """Append the run's result into the current scene like Set Up Character. Returns (rig, the new objects)."""
    import bpy
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.services.isolation import isolation_service
    scene = bpy.context.scene
    before_rigs = set(pm.find_characters(scene))
    before = set(scene.objects)
    isolation_service.append_result(str(run.blend), target_scene=scene, game_type=run.game)
    added = [rig for rig in pm.find_characters(scene) if rig not in before_rigs]
    if not added:
        raise RuntimeError("appending %s added no character" % run.blend.name)
    if hasattr(scene, "ky_character_path"):
        scene.ky_character_path = run.character_dir
    return added[0], [obj for obj in scene.objects if obj not in before]


def make_report(scene, run, objects):
    """The Setup Report as a setup of this character makes it (worker report, then the second audit), stored."""
    from setup_wizard.kyoushvi import setup_audit, setup_report, setup_report_ui
    status = dict(run.status)
    status["audit"] = setup_audit.collect_audit(run.character_dir, scene)
    report = setup_report.build_report(status, run.log)
    steps = report.get("steps", [])
    findings = setup_audit.audit_scene(
        scene, objects, run.character_dir, run.game,
        expect_outlines=any("outlines" in s["name"] and s["state"] == "done" for s in steps), first=True)
    report = setup_report.merge_scene_audit(report, findings, "")
    return setup_report_ui.store_report(scene, report)


def numbers(scene, report):
    """What the user sees: status, warnings, the Fix/Repair button's count and the report's lines."""
    from setup_wizard.kyoushvi import setup_report, texture_fix
    text = setup_report.format_text(report)
    result = {
        "status": report["status"], "headline": report["headline"],
        "warnings": report["counts"].get("warning", 0), "notes": report["counts"].get("note", 0),
        "button_count": int(getattr(scene, "ky_broken_textures", -1)),
        "broken_images": len(texture_fix.broken_images(scene)),
        "warning_lines": sorted("%s | %s" % (f["category"], f["name"]) for f in report["findings"]
                                if f["level"] in (setup_report.WARNING, setup_report.ERROR)),
        "looks_broken_section": "Looks broken" in text,
        "text": text,
    }
    if hasattr(scene, "ky_broken_parts"):
        result["broken_parts"] = int(scene.ky_broken_parts)
    return result


def section(report_text, title):
    """The lines of the report's section whose heading starts with `title` ('Looks broken (2)'), [] without one."""
    lines, inside = [], False
    for line in report_text.splitlines():
        if not line.startswith(" ") and line.strip():
            inside = line.startswith(title)
            continue
        if inside and line.strip():
            lines.append(line.strip())
    return lines


def mentions(lines, words):
    """{word: whether any of the lines names it} (mesh names, part names)."""
    return {word: any(word in line for line in lines) for word in words}


def run_character(name):
    from setup_wizard.kyoushvi import performance_mode as pm
    run = Run(name)
    scene = fresh_scene()
    rig, objects = append(run)
    report = make_report(scene, run, objects)
    result = numbers(scene, report)
    result["meshes"] = sorted(obj.name for obj in pm.character_meshes(scene, [rig]))
    result["looks_broken_lines"] = section(result["text"], "Looks broken")
    result["mesh_named"] = mentions(result["looks_broken_lines"], result["meshes"])
    return result


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root = Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path(__file__).resolve().parents[3]
    target = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    names = [argv[argv.index("--character") + 1]] if "--character" in argv else ["CHANGLI", "CARLOTTA", "NANALLY"]
    sys.path.insert(0, str(root))
    work = Path(tempfile.mkdtemp(prefix="q21_report_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    import addon_utils

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    print("INFO add-on from %s" % Path(setup_wizard.__file__).resolve().parent, flush=True)
    results = {}
    for name in names:
        results[name.upper()] = found = run_character(name)
        shown = {key: value for key, value in found.items() if key != "text"}
        print("METRIC q21 %s %s" % (name.upper(), json.dumps(shown, sort_keys=True)), flush=True)
    if target is not None:
        target.write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
