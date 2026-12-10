# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-12 spring as an additive layer (ROADMAP-10 Q-12, audit SECONDARY-08). Spec: docs/kyoushvi/specs/Q-12.md.

Synthetic character (tools/kyoushvi/qa/q_10_spring_measure.py: the harness's Hero with more strands); no game assets
are needed: the row is about where the keys live, which a real character does not change.
- F: a hair flip keyed by hand at frames 20-30, then Make Spring, then Make Walk (Hair & cloth bakes again by itself):
  the user's hair keys are bit for bit what they were in the rig's own action, and the flip still shows (its bone
  turns more than half the flip's 70 degrees around those frames) with the spring's motion on top.
- B: Make Sway (Breeze) on the sprung hair composes: what shows equals spring ⊗ sway (within 0.05 degrees), unit
  quaternions.
- C: Clear Spring gives back exactly what was there (the invariants snapshot finds no difference), also when the
  spring had been keyed into the rig's own action by the bake before Q-12 (ledger feature "spring"), and for spring
  keys from before the ledger (S1-20 adopts them: none is left inside their frames, every key outside them stays).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_12_spring_layer_blender.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

from qa import invariants, q_12_layer_measure  # noqa: E402

FLIP_SHOWS = 0.5            # the flip's bone turns at least this share of the keyed flip (ROADMAP: the flip survives)
COMPOSED_DEG = 0.05         # spring ⊗ sway to within this (rounding of keys and of the layer's values)
UNIT = 1e-4                 # |q| - 1
SPRING_ON_TOP_DEG = 1.0     # the spring still moves the hair during the walk

failures = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" (%s)" % (detail,)) if detail != "" else ""), flush=True)
    if not ok:
        failures.append(name)


invariants.enable_addon()
numbers = q_12_layer_measure.measure_all(tempfile.mkdtemp(prefix="q12_test_"))
print("Q12 NUMBERS %s" % numbers, flush=True)

flip = numbers["flip"]
if "error" in flip:
    check("F flip measured", False, flip["error"])
else:
    check("F1 the user's hair keys are bit for bit the same after Make Spring", flip["user_keys_same_after_spring"])
    check("F2 ... and after Make Walk baked Hair & cloth again", flip["user_keys_same_after_walk"])
    check("F3 the flip still shows after Make Spring + Make Walk (its bone turns over %d %% of the flip)"
          % (FLIP_SHOWS * 100), flip["flip_peak_deg_after_walk"] >= FLIP_SHOWS * flip["flip_deg"],
          "%.1f of %.0f degrees, %.1f degrees from the flip at its peak frame" % (
              flip["flip_peak_deg_after_walk"], flip["flip_deg"], flip["flip_error_deg_after_walk"]))
    check("F4 the spring moves the hair on top of its keys during the walk (over %.0f degree)" % SPRING_ON_TOP_DEG,
          flip["spring_on_top_deg"] > SPRING_ON_TOP_DEG, "%.2f degrees" % flip["spring_on_top_deg"])

breeze = numbers["breeze"]
if "error" in breeze:
    check("B Make Sway on sprung hair", False, breeze["error"])
else:
    check("B1 Breeze on sprung hair shows spring ⊗ sway (within %.2f degrees)" % COMPOSED_DEG,
          breeze["composed_error_deg"] <= COMPOSED_DEG, "%.4f degrees (sway %.1f degrees)" % (
              breeze["composed_error_deg"], breeze["sway_amplitude_deg"]))
    check("B2 ... as unit quaternions", breeze["unit_error"] <= UNIT, "%.2e" % breeze["unit_error"])

for key, label in (("clear", "C1 Make Spring, Clear Spring: everything as before"),
                   ("legacy", "C2 a spring keyed into the rig's action before Q-12, then Make Spring, Clear Spring: "
                              "everything as before that bake")):
    found = numbers[key]
    check(label, "error" not in found and found["count"] == 0, found.get("error") or found["differences"])

old = numbers["preledger"]
check("C3 spring keys from before the ledger: none left in their frames, every key outside them stays",
      "error" not in old and old["keys_left_inside"] == 0 and old["keys_left_outside"] == old["keys_outside_before"],
      old)

print("%s: %d failed" % (Path(__file__).name, len(failures)), flush=True)
sys.exit(1 if failures else 0)
