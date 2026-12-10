# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-95: keyops.preview_clear says what clear_owned will do, and changes nothing.

The asking Clears (animate_sections.ASKS) count a ledger Clear with preview_clear. Here every case of the key ledger
that changes the numbers is built on a small synthetic rig and the preview is compared with the real clear_owned
run right after it: user keys under a displacing write (holes), a feature buried under another, frame ranges, path
filters, a curve the feature created alone (removed by the Clear), a curve deleted by hand, and a rig without an
action. No game assets. Spec: docs/kyoushvi/specs/S1-95.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_95_preview_clear_blender.py
"""
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="s1_95_preview_"))

from qa import invariants  # noqa: E402

RESULTS = []
STARTED = time.perf_counter()


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:500] if detail else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import keyops  # noqa: E402

check("P0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)

BONES = ("hips", "head", "hand.L")


def make_rig(name):
    data = bpy.data.armatures.new(name + "Data")
    rig = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for number, bone_name in enumerate(BONES):
        bone = data.edit_bones.new(bone_name)
        bone.head = (number * 0.1, 0.0, 0.0)
        bone.tail = (number * 0.1, 0.0, 0.1)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    return rig


def build(name):
    """User keys on hips and head; a walk over 10-40 that displaces them (holes on the user frames it does not
    key); an idle over 30-60 on head only (it buries the walk on 30-40); a walk-only curve on hand.L."""
    rig = make_rig(name)
    pose = rig.pose.bones
    for frame in (1, 12, 20, 25, 35, 50, 70):
        for bone_name in ("hips", "head"):
            pose[bone_name].location = (math.sin(frame), math.cos(frame), 0.01 * frame)
            pose[bone_name].keyframe_insert("location", frame=frame)
    for bone_name in ("hips", "head"):
        path = pose[bone_name].path_from_id("location")
        for index in range(3):
            frames = list(range(10, 41, 3))   # 10, 13, ..., 40: misses 12, 20, 25, 35 (holes)
            keyops.write(rig, "walk", path, index, frames, [0.1 * index + 0.001 * f for f in frames],
                         displace=(10, 40))
    hand = pose["hand.L"].path_from_id("location")
    keyops.write(rig, "walk", hand, 0, [10, 20, 30, 40], [0.0, 0.5, 0.0, -0.5])
    head = pose["head"].path_from_id("location")
    keyops.write(rig, "idle", head, 1, list(range(30, 61, 2)), [0.02 * f for f in range(30, 61, 2)])
    return rig


def state(rig):
    action = rig.animation_data.action if rig.animation_data else None
    return keyops.fingerprint(rig), (action.get(keyops.LEDGER_KEY) if action is not None else None)


def compare(tag, rig, feature, frame_range=None, paths=None):
    """Preview, then the real clear: the same three numbers, and the preview changed no key and no ledger byte."""
    before = state(rig)
    preview = keyops.preview_clear(rig, feature, frame_range=frame_range, paths=paths)
    unchanged = state(rig) == before
    real = keyops.clear_owned(rig, feature, frame_range=frame_range, paths=paths)
    check("P1 %s: preview == clear_owned %s" % (tag, tuple(real)), tuple(preview) == tuple(real),
          (preview, real))
    check("P2 %s: the preview changed nothing (keys and ledger)" % tag, unchanged)
    return preview, real


# whole walk: its keys go, the user keys it displaced come back (holes give back keys too), the idle stays
rig = build("Whole")
preview, real = compare("whole walk", rig, "walk")
check("P3 whole walk: something removed, user keys back, the walk-only curve removed",
      real.removed > 0 and real.restored > 0 and real.curves_removed == 1, real)

# the idle first: it lies on top of the walk on 30-40, so what comes back there is the walk's key
rig = build("IdleFirst")
compare("idle over a walk", rig, "idle")
compare("walk after the idle", rig, "walk")

# the walk while the idle is still on top of part of it (buried layers move up, nothing of the idle is removed)
rig = build("Buried")
compare("walk under an idle", rig, "walk")
compare("the idle that was on top of it", rig, "idle")

# a frame range and a path filter
rig = build("Range")
compare("walk frames 15-30", rig, "walk", frame_range=(15, 30))
compare("the rest of the walk", rig, "walk")
rig = build("Paths")
head_only = {rig.pose.bones["head"].path_from_id("location")}
compare("walk on head only", rig, "walk", paths=head_only)
compare("walk on a callable filter", rig, "walk", paths=lambda path: "hips" in path)

# a curve the walk wrote on, deleted by hand: preview and Clear both skip it
rig = build("Deleted")
bag = keyops.channelbag(rig)
bag.fcurves.remove(keyops.find_fcurve(rig, rig.pose.bones["hips"].path_from_id("location"), 0))
compare("walk with a curve deleted by hand", rig, "walk")

# nothing to clear: a feature that never wrote, and a rig without an action
rig = build("Nothing")
compare("a feature that never wrote", rig, "dance")
empty = make_rig("Empty")
check("P4 a rig without an action previews as nothing", tuple(keyops.preview_clear(empty, "walk")) == (0, 0, 0))
try:
    keyops.preview_clear(rig, "")
    check("P5 an empty feature name is refused", False)
except ValueError:
    check("P5 an empty feature name is refused", True)

failed = [name for name, ok in RESULTS if not ok]
print("S1-95 preview_clear %s: %d checks, %d failed, %.1f s" % (
    "PASSED" if not failed else "FAILED", len(RESULTS), len(failed), time.perf_counter() - STARTED), flush=True)
if failed:
    print("FAILED: " + "; ".join(failed), flush=True)
    sys.exit(1)
