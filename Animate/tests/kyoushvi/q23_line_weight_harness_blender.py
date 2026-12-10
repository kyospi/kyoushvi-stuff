# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-23 acceptance on real characters: the cheek line is 1.5-2.5 px at 1080 x 1920 in Full, Half and Face, for
Changli, Jinhsi and Carlotta (WuWa), and stays there when the outline is made thicker.

Spec: docs/kyoushvi/specs/Q-23.md. Finding SETUP-11; the range is its verify text.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/q23_line_weight_harness_blender.py

Uses the harness results E:/Keshii/Dev/test-runs/WUTHERING_WAVES/Changli_result.blend and runs2/WUWA_JINHSI,
runs2/WUWA_CARLOTTA (KYOUSHVI_TEST_RUNS names another folder), appended read-only one at a time into a scene that is
never saved. qa/q23_line_weight.py flattens the materials (face green, the face's own outline red, other outlines
magenta), renders the head through the shot camera after Make Shot Ready (9:16, each framing) and counts the red pixels
right outside the cheek on every row of the cheek band; the line width is the median. The three characters have
different outline weights painted on the cheek (vertex green 0.32-0.65), so one calibration per character would not
pass. It renders with EEVEE: hold the GPU lock (E:/Keshii/Dev/wt/.gpu.lock) when running it by hand.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q23_harness_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants, q23_line_weight  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
LINE_RANGE = (1.5, 2.5)     # px at 1080 x 1920 (SETUP-11 verify)
MIN_RUNS = 6                # cheek rows that must border the outline for a width to count as measured
THICKER = 0.4               # Outline Thickness a user might set (the setup gives 0.2): the line keeps its width


def check(name, framing, numbers, note=""):
    from setup_wizard.kyoushvi import shorts_ready
    print("METRIC q23 %s %s%s %s" % (name, framing, note, json.dumps(numbers, sort_keys=True)), flush=True)
    px = numbers["px"]
    if px:   # how far the line weight Animate read is from what renders (documentation, not a check)
        print("INFO %s %s rendered / intended width %.3f" % (name, framing, px / shorts_ready.LINE_PX), flush=True)
    gate.check("Q23 %s %s%s: the cheek line is measured on %d rows or more" % (name, framing, note, MIN_RUNS),
               numbers["runs"] >= MIN_RUNS, "%d runs on %d rows" % (numbers["runs"], numbers["rows"]))
    gate.check("Q23 %s %s%s: the cheek line is %.1f-%.1f px at %d x %d" % ((name, framing, note) + LINE_RANGE
                                                                          + tuple(numbers["resolution"])),
               px is not None and LINE_RANGE[0] <= px <= LINE_RANGE[1],
               "%s px (lens %s mm; left %s, right %s; every outline counted %s px)" % (
                   px, numbers["lens"], numbers["left"][:8], numbers["right"][:8], numbers["px_all"]))


def bound_to_camera(name):
    from setup_wizard.kyoushvi import shorts_ready
    bound = [m for _mesh, m, _ids in shorts_ready.outline_inputs(bpy.context.scene)]
    gate.check("Q23 %s: every outline reads the shot camera" % name, bound and all(
        shorts_ready._input_ids(m) and _camera_of(m) == bpy.context.scene.camera for m in bound),
        [m.name for m in bound])


def main():
    invariants.enable_addon()
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    for name, path in q23_line_weight.CHARACTERS.items():
        present = path.is_file()
        gate.check("S1 harness result %s is there" % name, present, str(path))
        if not present:
            continue
        for framing, numbers in q23_line_weight.run(WORK, path).items():
            check(name, framing, numbers)
        bound_to_camera(name)
    path = q23_line_weight.CHANGLI
    if path.is_file():
        for framing, numbers in q23_line_weight.run(WORK, path, THICKER, ("HALF", "FACE")).items():
            check("CHANGLI", framing, numbers, " thickness %.1f" % THICKER)


def _camera_of(modifier):
    from setup_wizard.kyoushvi import shorts_ready
    from setup_wizard.utils.modifier_utils import get_modifier_property
    return get_modifier_property(modifier, shorts_ready._input_ids(modifier)["Camera"])


main()
gate.finish()
