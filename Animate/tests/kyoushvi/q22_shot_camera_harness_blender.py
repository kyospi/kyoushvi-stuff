# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-22 acceptance on real characters: 100 % of frames in the 9:16 safe zone for Walk Forward, Dance and two characters.

Spec: docs/kyoushvi/specs/Q-22.md. Findings SETUP-05, PRODUCT-05, PRODUCT-V2; the check is their verify text.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/q22_shot_camera_harness_blender.py

Uses the harness results under E:/Keshii/Dev/test-runs (KYOUSHVI_TEST_RUNS names another folder): Changli and Jinhsi
are appended read-only with isolation_service.append_result into a scene that is never saved, at 30 fps for 5 s.
Scenarios (qa/q22_framing.run_scenarios, the same code that measured the BEFORE numbers on the old checkout):
Changli Walk Forward, Changli Dance (Hype, 120 BPM), then Jinhsi set up beside her (place_beside, what Set Up
Character does for a second character) and both dancing. Make Shot Ready runs with its defaults (Auto angle, Auto
move). A frame is inside when every corner of every rendering mesh's box is inside qa.metrics.SHORT_SAFE_ZONE.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q22_harness_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants, q22_framing  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
SHOT_SECONDS_MAX = 10.0     # F1.3: one click to a scene ready to render in 10 s or less


def main():
    missing = [str(path) for path in (q22_framing.CHANGLI, q22_framing.JINHSI) if not path.is_file()]
    if missing:
        raise SystemExit("FAILED: harness results missing: %s" % ", ".join(missing))
    invariants.enable_addon()
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    results = q22_framing.run_scenarios()
    for name, numbers in results.items():
        print("METRIC q22 %s %s" % (name, json.dumps(numbers, sort_keys=True)), flush=True)
    labels = {"walk_forward": "Changli Walk Forward", "dance": "Changli Dance", "two_characters":
              "Changli and Jinhsi dancing"}
    for name, label in labels.items():
        numbers = results[name]
        gate.check("Q22 %s: 100 %% of frames inside the 9:16 safe zone" % label, numbers["share"] == 1.0,
                   "%d/%d frames, worst frame %.2f of the corners, outside at %s" % (
                       numbers["inside"], numbers["frames"], numbers["worst"], numbers["outside"]))
        gate.check("Q22 %s: Make Shot Ready takes %g s or less" % (label, SHOT_SECONDS_MAX),
                   numbers["shot_seconds"] <= SHOT_SECONDS_MAX, "%.2f s" % numbers["shot_seconds"])
    two = results["two_characters"]
    gate.check("Q22 the second character stands beside the first after placing (the boxes do not intersect)",
               two["apart_after_placing"], two["placed"])
    gate.check("Q22 both characters are framed", len(two["characters"]) == 2, two["characters"])


main()
gate.finish()
