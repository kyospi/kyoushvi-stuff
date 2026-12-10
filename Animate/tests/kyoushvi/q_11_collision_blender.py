# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-11 collision v2 (ROADMAP-10 Q-11; audit SECONDARY-02, -07, -13, PERF-V2). Spec: docs/kyoushvi/specs/Q-11.md.

Synthetic character (tools/kyoushvi/qa/q_11_collision_measure.py): a round face, a two-curve bust whose breasts
bounce 3 cm twice a second (a Chest Strength 3 peak; the breasts are keyed directly, since Chest Bounce needs Rigify's
breast controls and the spring only sees the bones move), a chest and waist, two thighs, bangs on the face, side locks
over the inner edge of the bust, a ring skirt of eight chains. The strands' meshes are ribbons skinned by hand and the
bodies are spheres and capsules, so how deep a vertex is inside is exact. The windowed real-character check is a
"cek lokal".
- J jitter ratio (metrics.jitter_ratio of the tip against its path without the spring) under 0.85 for 99 % of the
  contact bones in a dance, without the old 1-2-1 smoothing (SECONDARY-02).
- D no ribbon vertex more than 3 mm inside the face, the bust (bouncing) or the chest, no skirt vertex more than 3 mm
  inside the thighs (SECONDARY-07, -13).
- S the skirt's neighbouring joints stay within 25 % of their rest spacing in a walk and a dance (SECONDARY-07).
- R the depth-map shells against the ray-cast reference (PERF-V2): tips within 2 mm, and the cost of both, printed
  as INFO (see the spec for where they are now).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_11_collision_blender.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

from qa import invariants, q_11_collision_measure  # noqa: E402

JITTER = 0.85         # ROADMAP Q-11: jitter ratio under 0.85 ...
JITTER_SHARE = 0.99   # ... for 99 % of contact bones
INSIDE_MM = 3.0       # ROADMAP Q-11: 0 vertices more than 3 mm inside face, torso or thighs
SPACING = 0.25        # ROADMAP Q-11: skirt neighbour spacing within +-25 %
TIP_GAP_MM = 2.0      # PERF-V2 verify: tips within 2 mm of the ray-cast version

failures = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" (%s)" % (detail,)) if detail != "" else ""), flush=True)
    if not ok:
        failures.append(name)


invariants.enable_addon()
numbers = q_11_collision_measure.measure_all(tempfile.mkdtemp(prefix="q11_test_"))
print("Q11 NUMBERS %s" % numbers, flush=True)

for key in ("dance", "walk"):
    found = numbers[key]
    if "error" in found:
        check("%s measured" % key, False, found["error"])
        continue
    check("J %s: jitter ratio under %.2f for %d %% of the contact bones" % (key, JITTER, JITTER_SHARE * 100),
          found["jitter_under_0_85"] >= JITTER_SHARE and found["contact_bones"] > 5,
          "%.1f %% of %d (largest %.3f)" % (found["jitter_under_0_85"] * 100, len(found["jitter"]),
                                            max(found["jitter"].values() or [0.0])))
    for part, depth in sorted(found["hair_inside_mm"].items()):
        check("D %s: no hair vertex more than %.0f mm inside the %s" % (key, INSIDE_MM, part), depth <= INSIDE_MM,
              "%.2f mm (without the spring's collisions the strands' rigid path goes %.1f mm in)" % (
                  depth, found["rigid_hair_inside_mm"][part]))
    for part, depth in sorted(found["skirt_inside_mm"].items()):
        check("D %s: no skirt vertex more than %.0f mm inside the %s" % (key, INSIDE_MM, part), depth <= INSIDE_MM,
              "%.2f mm (rigid path %.1f mm)" % (depth, found["rigid_skirt_inside_mm"][part]))
    check("S %s: the skirt's neighbouring joints stay within %d %% of their rest spacing" % (key, SPACING * 100),
          found["skirt_spacing_share"] <= SPACING, "%.1f %%" % (found["skirt_spacing_share"] * 100))
check("S the dance is a real test of the bust: the rigid strands go deep into it", numbers["dance"]
      ["rigid_hair_inside_mm"]["bust"] > 10.0, numbers["dance"]["rigid_hair_inside_mm"])

reference = numbers["reference"]
if "error" in reference:
    check("R the ray-cast reference ran", False, reference["error"])
else:
    print("INFO R depth map against ray casts: tips within %.0f mm for %.1f %% of the strand bones, largest gap "
          "%.2f mm (%s); simulation %.2f ms/frame with the depth map, %.2f with ray casts" % (
              TIP_GAP_MM, numbers["reference_under_2mm_share"] * 100, numbers["reference_tip_gap_mm"],
              numbers["reference_gap_by_bone_mm"], numbers["dance"]["solver_ms_per_frame"],
              reference["solver_ms_per_frame"]), flush=True)

print("%s: %d failed" % (Path(__file__).name, len(failures)), flush=True)
sys.exit(1 if failures else 0)
