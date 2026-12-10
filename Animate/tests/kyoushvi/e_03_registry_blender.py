# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-03 explicit feature registry (ROADMAP-10 E-03, audit ENG-15). Spec: docs/kyoushvi/specs/E-03.md.

A  no class is patched at runtime: grep finds no `__getattribute__` assignment in setup_wizard/kyoushvi (ENG-15
   verify), the registry table names every Make and Clear button, and the wiring is declared in the source: with
   the add-on switched off (nothing registered, no hook attached) every Make and Clear operator still carries its
   after-Make / after-Clear hook and every Animate operator still sends its reports to Activity.
B  the order of the re-bake (secondary.refresh_after_motion / refresh_after_clear), the result notes
   (results.remember / forget) is the same as before E-03, for Make and Clear
   of Walk, Dance, Idle, Ragdoll, Magic, Spring, Chest, Lipsync and for Copy Motion (no Clear: Ctrl+Z), and of Walk
   and Dance on a character whose hair & cloth is already baked (the re-bake then really bakes). The
   expected lists below were recorded with --record on cb48875 (before E-03).

E03_ROOT=<checkout> runs it against another checkout's add-on (the numbers before E-03).
`-- --record` prints the call lists instead of checking them.
"""
import os
import re
import sys
import tempfile
import wave
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(os.environ.get("E03_ROOT") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
WORK = Path(tempfile.mkdtemp(prefix="e_03_registry_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))   # never the user's own log files

from qa import invariants  # noqa: E402

RECORD = "--record" in sys.argv
RESULTS = []
FPS = 30


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:600]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


# The Make and Clear buttons of the Animate tab's sections (ROADMAP-10 E-03: "Make/Clear operators call the re-bake
# and results.made()/cleared()"); Copy Motion has no Clear button.
BUTTONS = {
    "walk": ("kyoushvi.make_walk_cycle", "kyoushvi.clear_walk"),
    "dance": ("kyoushvi.make_bounce", "kyoushvi.clear_bounce"),
    "idle": ("kyoushvi.make_idle", "kyoushvi.clear_idle"),
    "ragdoll": ("kyoushvi.make_ragdoll", "kyoushvi.clear_ragdoll"),
    "magic": ("kyoushvi.magic", "kyoushvi.undo_magic"),
    "spring": ("kyoushvi.bake_spring", "kyoushvi.clear_spring"),
    "chest": ("kyoushvi.bake_chest", "kyoushvi.clear_chest"),
    "lipsync": ("kyoushvi.lipsync", "kyoushvi.clear_lipsync"),
}

# Recorded on cb48875 (before E-03) with `-- --record`: what each button called, in order.
EXPECTED = {
    "walk": {
        "make": [("remember", "walk"), ("remember", "chest"), ("rebake", "walk", (1, 131), True)],
        "clear": [("forget", "walk"), ("rebake after clear", "walk")],
    },
    "dance": {
        "make": [("remember", "dance"), ("rebake", "dance", (1, 180), None)],
        "clear": [("forget", "dance"), ("rebake after clear", "dance")],
    },
    "idle": {
        "make": [("remember", "idle"), ("remember", "chest"), ("rebake", "idle", (1, 180), True)],
        "clear": [("forget", "idle"), ("rebake after clear", "idle")],
    },
    "ragdoll": {
        "make": [("remember", "ragdoll"), ("rebake", "ragdoll", (1, 73), None)],
        "clear": [("forget", "ragdoll"), ("rebake after clear", "ragdoll")],
    },
    "magic": {
        "make": [("remember", "spring"), ("remember", "magic")],
        "clear": [("forget", "spring"), ("forget", "magic")],
    },
    "spring": {
        "make": [("remember", "spring")],
        "clear": [("forget", "spring")],
    },
    "chest": {
        "make": [("remember", "chest")],
        "clear": [("forget", "chest")],
    },
    "lipsync": {
        "make": [("remember", "lipsync")],
        "clear": [("forget", "lipsync")],
    },
    "copy": {
        "make": [],
        "clear": [],
    },
    "walk after spring": {
        "make": [("remember", "walk"), ("remember", "chest"), ("rebake", "walk", (1, 131), True), ("remember", "spring")],
        "clear": [("forget", "walk"), ("rebake after clear", "walk"), ("remember", "spring")],
    },
    "dance after spring": {
        "make": [("remember", "dance"), ("rebake", "dance", (1, 180), None), ("remember", "spring")],
        "clear": [("forget", "dance"), ("rebake after clear", "dance"), ("remember", "spring")],
    },
}

ASSIGNMENT = re.compile(r"__getattribute__\s*=(?!=)|setattr\([^)]*[\"']__getattribute__[\"']")


# ---------------------------------------------------------------- A: nothing patched at runtime
def static_checks():
    package = ROOT / "setup_wizard" / "kyoushvi"
    found = []
    for path in sorted(package.rglob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ASSIGNMENT.search(line):
                found.append("%s:%d" % (path.relative_to(ROOT).as_posix(), number))
    check("A1 grep finds no __getattribute__ assignment in setup_wizard/kyoushvi (ENG-15 verify)", not found, found)

    try:
        from setup_wizard.kyoushvi import registry
    except ImportError as error:
        check("A2 the registry table names every Make and Clear button", False, error)
        return
    table = {feature.name: (feature.make, feature.clear) for feature in registry.FEATURES}
    missing = {name: pair for name, pair in BUTTONS.items() if table.get(name) != pair}
    unknown = [idname for pair in table.values() for idname in pair
               if idname and not hasattr(getattr(bpy.ops, idname.split(".")[0]), idname.split(".")[1])]
    check("A2 the registry table names every Make and Clear button", not missing and not unknown and
          table.get("copy") == ("kyoushvi.copy_motion", ""), (missing, unknown))


def declared_checks():
    """Switch the add-on off: what is left on the classes is what their source declares."""
    from setup_wizard.kyoushvi import activity, results
    operators = {cls.bl_idname: cls for cls in activity.operator_classes("setup_wizard.kyoushvi")
                 if getattr(cls, "bl_idname", "")}
    makers = [operators[idname] for pair in BUTTONS.values() for idname in pair if idname in operators]
    addon_utils.disable(invariants.ADDON, default_set=False)
    try:
        bare = [cls.bl_idname for cls in makers if not results.is_tracked(cls)]
        check("A3 with the add-on off, each of the 16 Make and Clear buttons still declares its after hook",
              len(makers) == 16 and not bare, bare or len(makers))
        quiet = [cls.__name__ for cls in activity.operator_classes("setup_wizard.kyoushvi")
                 if not activity.is_captured(cls)]
        check("A4 with the add-on off, every Animate operator still sends its reports to Activity (declared base "
              "class)", not quiet, quiet[:8])
    finally:
        invariants.enable_addon()


# ---------------------------------------------------------------- B: the order of the calls
def vocal():
    import vowel_synth
    signal = vowel_synth.song("female", seed=3, repeats=1)[0]
    path = WORK / "vocal.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(vowel_synth.RATE)
        handle.writeframes((signal * 32767).astype("<i2").tobytes())
    return str(path)


class Recorder:
    """Wraps the module functions a Make or Clear reaches, notes each call, and calls through."""

    def __init__(self):
        from setup_wizard.kyoushvi import results, secondary
        self.calls = []
        self.saved = []
        self.wrap(results, "remember", lambda rig, feature, entry: ("remember", feature))
        self.wrap(results, "forget", lambda rig, feature, parts=None: ("forget", feature))
        self.wrap(secondary, "refresh_after_motion", lambda context, rig, motion, motion_range, chest_done=None: (
            "rebake", motion, tuple(int(f) for f in motion_range), chest_done))
        self.wrap(secondary, "refresh_after_clear", lambda context, rig, motion: ("rebake after clear", motion))

    def wrap(self, module, name, describe):
        real = getattr(module, name)

        def recorded(*args, **kwargs):
            self.calls.append(describe(*args, **kwargs))
            return real(*args, **kwargs)

        self.saved.append((module, name, real))
        setattr(module, name, recorded)

    def take(self):
        calls, self.calls = self.calls, []
        return calls

    def close(self):
        for module, name, real in reversed(self.saved):
            setattr(module, name, real)


def order_checks(path, vocal_path):
    from setup_wizard.kyoushvi import results
    cases = dict(BUTTONS)
    cases["copy"] = ("kyoushvi.copy_motion", "")
    # With hair & cloth already baked, the re-bake after Walk and Dance really bakes again (and notes the spring)
    cases["walk after spring"] = BUTTONS["walk"]
    cases["dance after spring"] = BUTTONS["dance"]
    recorded = {}
    for name, (make, clear) in cases.items():
        ctx = invariants.open_file(path)
        feature = name.split()[0]
        if name.endswith("after spring"):
            ok, text = invariants.press("kyoushvi.bake_spring")
            check("B0 %s: Make Spring first" % name, ok, text)
        if feature == "dance":
            ctx.scene.ky_bounce_follow, ctx.scene.ky_bounce_bpm = False, 120.0
        if name == "copy":
            ctx.scene.ky_copy_source = ctx.twin
        props = {"filepath": vocal_path} if feature == "lipsync" else {}
        recorder = Recorder()
        try:
            ok, text = invariants.press(make, **props)
            made = recorder.take()
            noted = results.record(ctx.hero, feature) is not None if feature != "copy" else None
            cleared, text_clear, ok_clear = [], "", True
            if clear:
                ok_clear, text_clear = invariants.press(clear)
                cleared = recorder.take()
        finally:
            recorder.close()
        recorded[name] = {"make": made, "clear": cleared}
        check("B0 %s: Make%s finished" % (name, " and Clear" if clear else ""), ok and ok_clear,
              "%s | %s" % (text, text_clear))
        if feature != "copy":
            check("B1 %s: the result is noted on the rig after Make" % name, noted)
    if RECORD:
        print("EXPECTED = {")
        for name, calls in recorded.items():
            print("    %r: %r," % (name, calls))
        print("}")
        return
    for name, calls in recorded.items():
        expected = EXPECTED.get(name)
        for step in ("make", "clear"):
            check("B2 %s %s: re-bake and notes in the same order as before E-03" % (name, step),
                  expected is not None and calls[step] == expected[step],
                  "got %r, expected %r" % (calls[step], None if expected is None else expected[step]))


def main():
    invariants.enable_addon()
    import setup_wizard
    check("I0 the add-on under test is the checkout asked for", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
          setup_wizard.__file__)
    static_checks()
    declared_checks()
    path = invariants.base_file(WORK, FPS)
    order_checks(path, vocal())
    failed = [name for name, ok in RESULTS if not ok]
    print("e_03_registry: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    if failed and not RECORD:
        raise SystemExit(1)


main()
