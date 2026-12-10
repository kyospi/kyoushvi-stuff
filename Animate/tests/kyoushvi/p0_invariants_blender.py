# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-09 scene-invariants harness and P0-10 outcome metrics on the real buttons (synthetic characters only).

Spec: docs/kyoushvi/specs/P0-09.md (invariants), docs/kyoushvi/specs/P0-10.md (metrics). Library:
tools/kyoushvi/qa/invariants.py. Checks known to be red today are listed with their finding id in
tools/kyoushvi/qa/expected_red.json and printed as XFAIL; a new failure is FAIL, and an expected-red check that
passes is XPASS (red until its entry is removed).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_invariants_blender.py
    ... -- --fps 30 --features walk,idle --no-variants --no-outcomes      # a part of it

Per fps (24, 30, 60) and per feature (Walk, Dance, Idle, Magic, Spring, Chest, Ragdoll, Lipsync, Copy Motion, Hand
and Face sliders, Shot Ready, Fast preview): Make, Update, Clear on a scene seeded like a user's file, and the
snapshot domains compared (see the library's docstring). At 30 fps also: Clear after a save and reload, Clear
after the add-on was disabled and enabled, two characters lipsyncing, Update Magic with its backup action gone,
and a second Set Up Character (isolation_service.append_result of a finished setup file). Outcomes per
fps on an unkeyed character: Walk steps per minute, foot skate, foot jumps at contacts, double support; Idle
breaths per minute; the hair's step response and jitter; m/b/p holds of a lipsync with lyrics.
"""
import argparse
import os
import sys
import tempfile
import time
import wave
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
WORK = Path(tempfile.mkdtemp(prefix="p0_invariants_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))   # never the user's own log files

from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
ALL_FPS = (24, 30, 60)
VARIANT_FPS = 30
# Reference numbers of the outcomes: where they come from is in docs/kyoushvi/specs/P0-10.md.
WALK_STEPS = (105.0, 115.0)        # Casual walk, steps per minute (ROADMAP S1-30, MOTION-03)
IDLE_BREATHS = (12.0, 18.0)        # breaths per minute at rest (ROADMAP S1-30)
FPS_SAME = 0.02                    # the same in seconds at every fps: within 2 % (ROADMAP Phase 1 exit)
SPRING_SAME = 0.10                 # spring frequency and settling within 10 % across fps (SECONDARY-03)
SKATE_MM = 2.0                     # planted DEF-foot skate (MOTION-04)
CONTACT_JUMP = 0.5                 # cm/frame between 0.25-frame samples at toe-off and heel strike (MOTION-04)
DOUBLE_SUPPORT = (0.08, 0.12)      # share of the cycle with both feet down (MOTION-04)
MBP_HOLD = 2                       # frames the lips stay closed on m, b and p (SECONDARY-04)


def options():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog=SCOPE)
    parser.add_argument("--fps", default=",".join(str(f) for f in ALL_FPS))
    parser.add_argument("--features", default="all")
    parser.add_argument("--variant-fps", default=str(VARIANT_FPS),
                        help="fps at which Clear also runs after a reload and after disable/enable (run_all's full "
                             "tier: 24,30,60)")
    parser.add_argument("--no-variants", action="store_true", help="skip reload and re-enable variants")
    parser.add_argument("--no-scenarios", action="store_true", help="skip two-character lipsync, second setup")
    parser.add_argument("--no-outcomes", action="store_true", help="skip the P0-10 outcome measurements")
    return parser.parse_args(argv)


def vocal_files():
    """A sung phrase with m/b/p (vowel_synth, known closures) and its lyrics, plus a second, different vocal."""
    import vowel_synth
    from setup_wizard.kyoushvi import lyrics
    text = "mabo pami bomu"
    tokens, _skipped = lyrics.syllables(text)
    signal, _truth, closures = vowel_synth.phrase("female", tokens, seed=3)
    paths = {}
    for name, data in (("vocal_a.wav", signal), ("vocal_b.wav", vowel_synth.song("male", seed=2, repeats=1)[0])):
        path = WORK / name
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(vowel_synth.RATE)
            handle.writeframes((data * 32767).astype("<i2").tobytes())
        paths[name] = path
    words = WORK / "lyrics.txt"
    words.write_text(text, encoding="utf-8")
    return paths["vocal_a.wav"], paths["vocal_b.wav"], words, closures


def within(value, low, high):
    return low <= value <= high


def spread(values):
    values = [v for v in values if v]
    return (max(values) / min(values) - 1.0) if len(values) > 1 and min(values) > 0 else float("inf")


def outcomes(gate, fps, vocal, lyrics, closures, numbers):
    tag = "outcome@%d" % fps
    walk = invariants.measure_walk(invariants.open_file(invariants.base_file(WORK, fps, seeded=False)))
    numbers.setdefault("walk", {})[fps] = walk
    if "error" in walk:
        gate.check("%s walk: made" % tag, False, walk["error"])
    else:
        print("INFO %s walk %s" % (tag, {k: round(v, 3) if isinstance(v, float) else v for k, v in walk.items()}))
        gate.check("%s walk: %d-%d steps per minute (Casual)" % ((tag,) + tuple(int(v) for v in WALK_STEPS)),
                   within(walk["steps_per_minute"], *WALK_STEPS), "%.1f steps/min" % walk["steps_per_minute"])
        gate.check("%s walk: a planted foot skates under %.0f mm" % (tag, SKATE_MM), walk["skate_mm"] < SKATE_MM,
                   "%.2f mm" % walk["skate_mm"])
        gate.check("%s walk: no foot jump over %.1f cm/frame at toe-off or heel strike" % (tag, CONTACT_JUMP),
                   walk["contact_jump_cm_per_frame"] <= CONTACT_JUMP,
                   "%.2f cm/frame, pop score %.2f" % (walk["contact_jump_cm_per_frame"], walk["pop_score"]))
        gate.check("%s walk: both feet down %d-%d %% of the time" % (tag, DOUBLE_SUPPORT[0] * 100,
                                                                      DOUBLE_SUPPORT[1] * 100),
                   within(walk["double_support"], *DOUBLE_SUPPORT), "%.1f %%" % (walk["double_support"] * 100))
    idle = invariants.measure_idle(invariants.open_file(invariants.base_file(WORK, fps, seeded=False)))
    numbers.setdefault("idle", {})[fps] = idle
    if "error" in idle:
        gate.check("%s idle: made" % tag, False, idle["error"])
    else:
        gate.check("%s idle: %d-%d breaths per minute" % ((tag,) + tuple(int(v) for v in IDLE_BREATHS)),
                   within(idle["breaths_per_minute"], *IDLE_BREATHS), "%.1f/min" % idle["breaths_per_minute"])
    step = invariants.measure_spring_step(invariants.open_file(invariants.base_file(WORK, fps, seeded=False)))
    numbers.setdefault("spring", {})[fps] = step
    if "error" in step:
        gate.check("%s spring: step response measured" % tag, False, step["error"])
    else:
        print("INFO %s spring step %s" % (tag, {k: round(v, 3) for k, v in step.items()}))
    jitter = invariants.measure_spring_jitter(invariants.open_file(invariants.base_file(WORK, fps, seeded=False)))
    if "error" in jitter:
        gate.check("%s spring: jitter measured" % tag, False, jitter["error"])
    else:
        gate.check("%s spring: the hair tip shakes no faster than a 0.25 s sway" % tag,
                   jitter["jitter"] <= jitter["limit"], "jitter %.2f, limit %.2f" % (jitter["jitter"], jitter["limit"]))
    mouth = invariants.measure_lipsync(invariants.open_file(invariants.base_file(WORK, fps, seeded=False)), vocal,
                                       lyrics, closures)
    if "error" in mouth:
        gate.check("%s lipsync: made with lyrics" % tag, False, mouth["error"])
    else:
        gate.check("%s lipsync: lips closed %d frames or more on every m/b/p" % (tag, MBP_HOLD),
                   mouth["events"] > 0 and mouth["shortest"] >= MBP_HOLD, "holds %s" % mouth["holds"])


def fps_invariance(gate, numbers):
    walk = [numbers.get("walk", {}).get(fps, {}).get("steps_per_minute") for fps in ALL_FPS]
    if all(walk):
        gate.check("outcome walk: the same steps per minute at 24, 30 and 60 fps (within 2 %)",
                   spread(walk) <= FPS_SAME, "%s steps/min" % [round(v, 1) for v in walk])
    idle = [numbers.get("idle", {}).get(fps, {}).get("breaths_per_minute") for fps in ALL_FPS]
    if all(idle):
        gate.check("outcome idle: the same breaths per minute at 24, 30 and 60 fps (within 2 %)",
                   spread(idle) <= FPS_SAME, "%s/min" % [round(v, 1) for v in idle])
    springs = [numbers.get("spring", {}).get(fps, {}) for fps in ALL_FPS]
    if all(s and "error" not in s for s in springs):
        for key in ("frequency", "settle"):
            values = [s[key] for s in springs]
            gate.check("outcome spring: the same %s at 24, 30 and 60 fps (within 10 %%)" % key,
                       spread(values) <= SPRING_SAME, [round(v, 3) for v in values])


def main():
    started = time.perf_counter()
    args = options()
    invariants.enable_addon()
    import setup_wizard
    gate = expected_red.Gate(SCOPE)
    gate.check("I0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    fps_list = [int(f) for f in args.fps.split(",") if f.strip()]
    variant_fps = {int(f) for f in args.variant_fps.split(",") if f.strip()}
    names = (list(invariants.FEATURES) if args.features == "all" else
             [] if args.features == "none" else args.features.split(","))
    unknown = [name for name in names if name not in invariants.FEATURES]
    if unknown:
        raise SystemExit("FAILED: unknown features %s (known: %s)" % (unknown, ", ".join(invariants.FEATURES)))
    vocal_a, vocal_b, lyrics, closures = vocal_files()
    invariants.gate_notes["vocal"] = str(vocal_a)
    build = time.perf_counter()
    invariants.build_characters(WORK)
    gate.check("I0 the synthetic characters are built (Rigify rig, sliders, a second character)",
               "Hero" in bpy.data.objects and "Twin" in bpy.data.objects, "%.1f s" % (time.perf_counter() - build))
    numbers = {}
    invariants.self_check(gate, invariants.base_file(WORK, fps_list[0]))
    for fps in fps_list:
        path = invariants.base_file(WORK, fps)
        for name in names:
            feature_started = time.perf_counter()
            invariants.run_feature(gate, invariants.FEATURES[name], fps, path)
            print("INFO %s@%d took %.1f s" % (name, fps, time.perf_counter() - feature_started), flush=True)
        if fps in variant_fps and not args.no_variants:
            for name in names:
                feature = invariants.FEATURES[name]
                if feature.clears and feature.reload:
                    for variant in ("reload", "re-enable"):
                        invariants.run_feature(gate, feature, fps, path, variant)
        if fps == VARIANT_FPS and not args.no_scenarios:
            invariants.lipsync_two(gate, fps, path, vocal_a, vocal_b)
            invariants.magic_backup_gone(gate, fps, path)
            invariants.second_setup(gate, fps, path, WORK)
        if not args.no_outcomes:
            outcomes(gate, fps, vocal_a, lyrics, closures, numbers)
    if not args.no_outcomes and set(ALL_FPS) <= set(fps_list):
        fps_invariance(gate, numbers)
    print("INFO harness took %.0f s" % (time.perf_counter() - started), flush=True)
    complete = (args.features == "all" and set(ALL_FPS) <= set(fps_list) and not args.no_variants
                and not args.no_scenarios and not args.no_outcomes)
    gate.finish(complete=complete)


main()
