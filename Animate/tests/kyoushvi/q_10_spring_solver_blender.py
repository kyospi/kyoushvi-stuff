# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-10 spring solver v2 (ROADMAP-10 Q-10; audit SECONDARY-01, -03, -06, -12, -V3). Spec: docs/kyoushvi/specs/Q-10.md.

Synthetic character (tools/kyoushvi/qa/q_10_spring_measure.py: the harness's Hero with bangs, side locks, a long back
strand, an ahoge and two locks on the head). Every number comes from the evaluated pose after the real Make Spring
button, measured the same way on the add-on before Q-10 (docs/kyoushvi/specs/Q-10.md has both). The thresholds are
the ROADMAP's and the audit's verify lines, not the solver's own constants. Real characters (Changli 146 strand
bones, Elyms' dance) are a "cek lokal".
- S step response of a 25 cm lock (the body steps 10 cm sideways): frequency and settle within 10 % at 24, 30 and
  60 fps; the 30 and 60 fps paths overlay within 1 cm.
- W forward walk, Casual and Happy: mean strand deviation 10 degrees or less, no bone at the 50 degree clamp.
- H head turn on a still body: every strand's tip lags the head by 2 frames or more (30 fps), with one overshoot.
- R still pose: no strand bone deviates 1 degree or more on any frame (also with the head held turned).
- J a 30 cm jump keyed on the rig object and on the torso: the tip's paths agree within 10 %, the 20 cm lock lags
  1.5 cm or more at the landing.
- C chain classes: bang tips within 8 degrees of the head at p99 in a dance, no bone at a clamp, a per-chain Feel
  changes that chain.
- P simulation 8 ms per frame or less on a rig with a comparable number of strand bones (163; Changli has 146),
  without collisions. With Collide the number is printed as INFO (not met yet: see docs/kyoushvi/specs/Q-10.md);
  Changli's is tools/kyoushvi/qa/q_10_harness_cost.py.
- A walk starting at frame 1: in frames 1-10 every tip moves within the audit's 2 mm/frame of how it moves when the
  body stands in the walk's first pose before frame 1 (W-10, below; until W-10: when the same walk starts after a
  second of standing, baked from frame 1): the bake starts as if the motion before its first frame had been going on,
  here standing (SECONDARY-12). Until
  L-spring2 this compared frames 1-10 with ten frames two seconds in; since the Q-01 walk starts from standing that
  compared the walk's own start with its steady gait (Casual: the same walk after standing moves the 48 cm back strand
  11.2 mm/frame beyond the body in its first frames, 6.0 two seconds in), so it is printed as INFO now. W-10: Make
  Walk keys the pose it started from on the frame before the walk and the body jumps into the walk's first pose within
  that frame (no cut). A bake whose first frame follows such a held pose now starts settled on the first frame with the
  body's speed there (sway_spring.Spring.begin_steps), as a walk whose keys start at frame 1. A compares with that: the
  same walk with the body standing in its first pose before frame 1. The comparison with the walk after a second of
  standing in Make Walk's start pose is printed as INFO: that bake whips the hair on its own jump into the walk and
  starts the hair still, not with the body's speed (Happy 2.76 mm/frame; 3.04 standing in the walk's first pose).
  A2: a bake of the preview range from frame 31 of that walk goes on with the hair's motion (the pre-roll simulates
  the second before it): within the same 2 mm/frame of the whole bake (SECONDARY-12: "continue ... when re-baking part of a
  range"). A3: a body cut into frame 1 (standing in the walk's first pose, the rig object half a metre away up to
  frame 0: another shot) starts the hair as the same body standing there would: within 2 mm/frame.

Checks that are red on today's code are listed in tools/kyoushvi/qa/expected_red.json and print XFAIL (none since
L-spring2).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_10_spring_solver_blender.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

from qa import expected_red, invariants, q_10_spring_measure  # noqa: E402

SAME = 0.10            # ROADMAP Q-10: response within +-10 % at 24/30/60 fps (SECONDARY-03)
OVERLAY_M = 0.01       # SECONDARY-03 verify: 30 and 60 fps overlay within 1 cm
WALK_MEAN_DEG = 10.0   # ROADMAP Q-10: Forward walk mean 10 degrees or less, 0 bones at a clamp (SECONDARY-01)
LAG_FRAMES = 2.0       # ROADMAP Q-10: head-turn lag 2 frames or more with one overshoot
STILL_DEG = 1.0        # ROADMAP Q-10: still pose under 1 degree (SECONDARY-12)
START_MM = 2.0         # SECONDARY-12 verify: frames 1-10, 2 mm/frame beyond the body at most
JUMP_SHARE = 0.10      # SECONDARY-06 verify: object and torso jump tip paths within +-10 %
LANDING_M = 0.015      # SECONDARY-06 verify: landing lag 1.5 cm or more on a 20 cm lock
BANGS_DEG = 8.0        # SECONDARY-V3 verify: bang tips within 8 degrees of the head at p99
MS_PER_FRAME = 8.0     # ROADMAP Q-10: simulation 8 ms/frame or less

GATE = expected_red.Gate(Path(__file__).name, out=lambda text: print(text, flush=True))


def check(name, ok, detail=""):
    GATE.check(name, ok, detail)


def spread(values):
    return max(values) / min(values) - 1.0 if min(values) > 0 else float("inf")


invariants.enable_addon()
WORK = tempfile.mkdtemp(prefix="q10_test_")
numbers = q_10_spring_measure.measure_all(WORK)
print("Q10 NUMBERS %s" % numbers, flush=True)

step = numbers["step"]
for key in ("frequency", "settle"):
    values = [step[fps][key] for fps in (24, 30, 60)]
    check("S1 step response: the same %s at 24, 30 and 60 fps (within %d %%)" % (key, SAME * 100),
          spread(values) <= SAME, [round(v, 3) for v in values])
check("S2 the 30 and 60 fps tip paths overlay within %.0f cm" % (OVERLAY_M * 100),
      numbers["step_overlay_m"] <= OVERLAY_M, "%.4f m" % numbers["step_overlay_m"])

for style, walk in numbers["walk"].items():
    check("W1 %s forward walk: mean strand deviation %.0f degrees or less" % (style.title(), WALK_MEAN_DEG),
          walk["mean_deg"] <= WALK_MEAN_DEG, "%.2f degrees (p99 %.1f, max %.1f)" % (
              walk["mean_deg"], walk["p99_deg"], walk["max_deg"]))
    check("W2 %s forward walk: no bone at the clamp" % style.title(), walk["at_clamp"] == 0,
          "%d bone-frames" % walk["at_clamp"])

for strand, turn in numbers["head_turn"].items():
    check("H %s: the tip lags the head turn by %.0f frames or more with one overshoot" % (strand, LAG_FRAMES),
          turn["lag_frames"] >= LAG_FRAMES and turn["overshoots"] == 1,
          "%.2f frames (%.3f s), %d overshoot(s)" % (turn["lag_frames"], turn["lag_seconds"], turn["overshoots"]))

for case, still in numbers["still"].items():
    check("R still pose (%s): no strand bone deviates %.0f degree or more" % (case, STILL_DEG),
          still["max_deg"] < STILL_DEG, "%.4f degrees" % still["max_deg"])

jump = numbers["jump"]
check("J1 a jump keyed on the rig object moves the hair like one keyed on the torso (within %d %%)"
      % (JUMP_SHARE * 100), jump["path_gap_share"] <= JUMP_SHARE, "%.3f" % jump["path_gap_share"])
check("J2 the 20 cm lock lags %.1f cm or more at the landing" % (LANDING_M * 100),
      jump["landing_lag_m"] >= LANDING_M, "%.3f m" % jump["landing_lag_m"])

dance = numbers["dance"]
for bang in ("bang.L", "bang.R"):
    check("C1 dance: %s stays within %.0f degrees of the head at p99" % (bang, BANGS_DEG),
          dance[bang]["chain_p99_deg"] <= BANGS_DEG, "%.2f degrees" % dance[bang]["chain_p99_deg"])
check("C2 dance: no bone at a clamp", all(v["at_clamp"] == 0 for v in dance.values()),
      {k: v["at_clamp"] for k, v in dance.items() if v["at_clamp"]})
check("C3 a per-chain Feel (STIFF on the long back strand) changes that chain",
      numbers["dance_override"]["chain_p99_deg"] < 0.9 * dance["back_long"]["chain_p99_deg"],
      "%.2f -> %.2f degrees" % (dance["back_long"]["chain_p99_deg"], numbers["dance_override"]["chain_p99_deg"]))

cost = numbers["cost"]
check("P %d strand bones: simulation %.0f ms per frame or less" % (cost["bones"], MS_PER_FRAME),
      cost["solver_ms_per_frame"] <= MS_PER_FRAME, "%.2f ms/frame (%.2f after the pre-roll), whole bake %.2f" % (
          cost["solver_ms_per_frame"], cost["solver_ms_per_frame_steady"], cost["bake_ms_per_frame"]))
cost = numbers["cost_collide"]
print("INFO P %d strand bones, Collide: %.2f ms/frame (%.2f after the pre-roll), whole bake %.2f; ROADMAP target %.0f "
      "not met yet (partial, docs/kyoushvi/specs/Q-10.md)" % (cost["bones"], cost["solver_ms_per_frame"],
                                                             cost["solver_ms_per_frame_steady"],
                                                             cost["bake_ms_per_frame"], MS_PER_FRAME), flush=True)



def lead_in_start(style, fps=30):
    """Frames 1-10 of the forward walk made and baked from frame 1 (Make Walk's lead-in key on frame 0), against the
    same walk with the body standing in the walk's first pose before frame 1: the largest gap in how far a tip moves
    per frame beyond the body (mm/frame), where, and how far the bodies' paths differ over frames 1-10 (mm)."""
    measure = q_10_spring_measure
    names, frames, rigid, sprung = measure._walk_bake(WORK, style, fps, 1)
    _names, _frames, still_rigid, still_sprung = measure._walk_bake(WORK, style, fps, 1, stand=True)
    body = max((rigid[name][i][1] - still_rigid[name][i][1]).length for name in names for i in range(10))
    gap, where = 0.0, None
    for name in names:
        for i in range(1, 10):
            here = measure._beyond(sprung, rigid, name, i)
            there = measure._beyond(still_sprung, still_rigid, name, i)
            if (here - there).length > gap:
                gap, where = (here - there).length, (name, frames[i])
    return gap * 1000.0, where, body * 1000.0


for style, walk in numbers["walk"].items():
    gap, where, body = lead_in_start(style)
    check("A %s walk from frame 1 after Make Walk's lead-in key: in frames 1-10 the hair moves as when the body stands "
          "in the walk's first pose before frame 1 (within %.0f mm/frame)" % (style.title(), START_MM),
          gap <= START_MM and body < 0.01,
          "%.2f mm/frame at %s (the body's paths differ by %.3f mm)" % (gap, where, body))
    print("INFO A %s: %.2f mm/frame at %s against the walk after %.0f s of standing in Make Walk's start pose (that "
          "bake whips the hair on its own jump into the walk and starts it still)" % (
              style.title(), walk["start_gap_mm_per_frame"], walk["start_gap_at"], walk["lead_seconds"]), flush=True)
    print("INFO A %s: in frames 1-10 a tip moves up to %.2f mm/frame beyond the body (at %s), %.2f when the walk "
          "starts after standing, %.2f two seconds in: the walk's own start, not the bake's" % (
              style.title(), walk["start_excess_mm_per_frame"], walk["start_excess_at"],
              walk["after_standing_excess_mm_per_frame"], walk["steady_excess_mm_per_frame"]), flush=True)

late = numbers["walk_start"]
check("A2 a bake of the preview range from frame %d of a walk goes on with the hair's motion: within %.0f mm/frame of "
      "the whole bake over its first frames" % (late["from_frame"], START_MM),
      late["excess_mm_per_frame"] <= START_MM, "%.2f mm/frame" % late["excess_mm_per_frame"])
cut = numbers["cut_start"]
check("A3 a body that jumps into frame 1 (%.1f m, as from another shot) moves the hair in frames 1-10 as one standing "
      "there before (within %.0f mm/frame)" % (cut["cut_m"], START_MM),
      cut["gap_mm_per_frame"] <= START_MM and cut["body_gap_mm"] < 0.01,
      "%.2f mm/frame at %s (the body's paths from frame 1 differ by %.3f mm)" % (
          cut["gap_mm_per_frame"], cut["gap_at"], cut["body_gap_mm"]))

print("%s: %d failed" % (Path(__file__).name, len(GATE.red())), flush=True)
GATE.finish()
