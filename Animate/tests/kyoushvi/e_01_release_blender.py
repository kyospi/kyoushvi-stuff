# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-01: the release zip of HEAD installs into a clean Blender profile and passes the P0-14 journey test there.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/e_01_release_blender.py

What `python tools/kyoushvi/release.py --verify` does, as a test: build the zip of HEAD (P0-01) in a temp folder,
install it with Install from Disk into a fresh temporary profile (BLENDER_USER_* in a temp folder, never
Kyoushvi's own profile), run the journey test against the installed copy, and check that no userpref.blend was
written. A second, wrong build id must turn the verify red (the check is not a rubber stamp).
Runs serially in run_all: the journey it starts renders (bpy.ops.render.render( is the text run_all looks for).
Spec: docs/kyoushvi/specs/E-01.md.
"""
import importlib.util
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("animate_release", ROOT / "tools" / "kyoushvi" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

red = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""), flush=True)
    if not ok:
        red.append(name)


def main():
    out = Path(tempfile.mkdtemp(prefix="e_01_zip_"))
    try:
        ok, message = release.check_version("HEAD")
        check("V1 STATUS.md version = bl_info at HEAD", ok, message)
        stamp = release.stamp_for("HEAD")
        path = out / release.zip_name(stamp)
        release.write_zip(path, release.archive_entries(stamp["commit"]), stamp, release._build_info())
        build_id = "%s-%s" % (stamp["version"], stamp["short"])
        check("Z1 release zip of HEAD written", path.is_file(), "%s, %.1f MB" % (path.name, path.stat().st_size / 1e6))

        report = release.verify(path, build_id)
        install, journey = report["install"], report.get("journey") or {}
        check("R1 clean-profile install green", install["exit"] == 0 and all(
            line.startswith("PASS") for line in install["checks"]) and len(install["checks"]) >= 6,
            "%d checks, %.1f s" % (len(install["checks"]), install["seconds"]))
        check("R2 journey test green against the installed copy", journey.get("exit") == 0 and not journey.get("red"),
              "%s, %.1f s" % (journey.get("summary"), journey.get("seconds", 0.0)))
        check("R3 the journey's add-on is the copy in the temporary profile",
              journey.get("j0", "").startswith("PASS") and report["profile"] in journey.get("j0", ""),
              journey.get("j0"))
        check("R4 no userpref.blend written (temporary or daily profile)",
              not report["userpref_written"] and not report["daily_userpref_changed"])
        check("R5 verify verdict green, temporary profile removed", report["ok"] and not report["logs"], report["logs"])

        wrong = release.verify(path, "0.0.0-0000000")
        check("N1 a wrong build id turns verify red before the journey runs",
              not wrong["ok"] and "journey" not in wrong and any(
                  line.startswith("FAIL I5") for line in wrong["install"]["checks"]),
              wrong["install"]["checks"][-2:] if wrong["install"]["checks"] else wrong["install"]["exit"])
        if wrong["logs"]:
            shutil.rmtree(wrong["logs"], ignore_errors=True)   # a red run keeps its temp profile; this one is expected
    finally:
        shutil.rmtree(out, ignore_errors=True)


main()
print("SUMMARY e_01_release: %d red" % len(red), flush=True)
if red:
    raise SystemExit(1)
