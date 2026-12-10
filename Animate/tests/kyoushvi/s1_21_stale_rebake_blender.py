# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-21: the hair and clothes never go stale after a motion changes, and Sway never lands on a baked spring (ROADMAP-10;
audit SECONDARY-V2, SECONDARY-08 interim). Spec: docs/kyoushvi/specs/S1-21.md.

Synthetic character with walk controls, hair and a skirt (no game assets):
- R1: Spring on frames 1-100, then a walk ending past frame 100: the spring is baked again by itself and reaches the
  walk's last frame.
- R2: Clear Walk: the spring is baked again over its frames, so the hair and skirt hang still (under 1 degree) instead
  of swinging on with the walk that is gone.
- R3: a motion that starts after the spring's last frame leaves the spring exactly as it is (and one that starts right
  after it does not).
- W: Make Sway on bones with a baked spring puts the sway on top of the spring (Q-12; before, S1-21 refused it);
  asked to clear the spring (clear_spring=True) it clears it first, so the rotation is a pure sway with no baked
  quaternion mixed in.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_21_stale_rebake_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity, character, keyops, results, secondary  # noqa: E402
from setup_wizard.kyoushvi import sway_spring as ss  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("the add-on under test is this checkout's", origin == (ROOT / "setup_wizard").resolve(), origin)

scene = bpy.context.scene
view_layer = bpy.context.view_layer
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def make_dancer():
    """A character with the controls a walk needs, a lock of hair on the head and a skirt on the torso."""
    rig = bpy.data.objects.new("DancerRig", bpy.data.armatures.new("DancerRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Dancer"
    view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
              ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"), ("head", (0, 0, 1.5), (0, 0, 1.7), "chest"),
              ("foot_ik.L", (0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
              ("foot_ik.R", (-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root")]
    layout += [("hair.%d" % n, (0, 0.1, 1.6 - 0.15 * n), (0, 0.1, 1.45 - 0.15 * n), "head" if n == 0 else "hair.%d" % (n - 1))
               for n in range(4)]
    layout += [("skirt.%d" % n, (0.12, 0, 0.95 - 0.15 * n), (0.12, 0, 0.8 - 0.15 * n), "torso" if n == 0 else "skirt.0")
               for n in range(2)]
    for name, head_at, tail_at, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    hair, clothes = rig.data.collections.new("Hair"), rig.data.collections.new("Clothes")
    for number in range(4):
        hair.assign(rig.data.bones["hair.%d" % number])
    for number in range(2):
        clothes.assign(rig.data.bones["skirt.%d" % number])
    return rig


rig = make_dancer()
character.pick(bpy.context, rig)
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end, scene.frame_current = 1, 100, 1
scene.ky_motion_target = "BOTH"
scene.ky_spring_collide = False
scene.ky_spring_preset_hair = "HAIR"   # lively: the walk swings it clearly
scene.ky_chest_bounce = False
STRANDS = ["hair.%d" % n for n in range(4)] + ["skirt.%d" % n for n in range(2)]
PATHS = {ss._rotation_path(rig.pose.bones[name]) for name in STRANDS}
_UP = Vector((0.0, 1.0, 0.0))


def layer_curves():
    """Q-12: Make Spring keys a layer of its own over the rig's action (sway_spring.LAYER_TRACK)."""
    strip = ss._layer_strip(rig)
    if strip is None:
        return []
    return [curve for layer in strip.action.layers for piece in layer.strips
            for curve in piece.channelbag(strip.action_slot).fcurves if curve.data_path in PATHS]


def spring_frames():
    """(first, last) frame the strands' spring covers (its layer's keys, without the edge key one frame outside each
    end that hands back to the hair's own animation), or None."""
    frames = sorted({round(point.co.x) for curve in layer_curves() for point in curve.keyframe_points})
    return (int(frames[1]), int(frames[-2])) if len(frames) > 2 else None


def layer_print():
    return [keyops.curve_fingerprint(curve) for curve in sorted(layer_curves(),
                                                                 key=lambda c: (c.data_path, c.array_index))]


def deviation(first, last):
    """Largest angle (degrees) between a strand bone and its rest direction, over the frames. With the body at rest
    this is how far the hair and skirt swing (they hang straight down, so gravity bends nothing)."""
    worst = 0.0
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        for name in STRANDS:
            bone = rig.pose.bones[name]
            posed = (bone.matrix.to_3x3() @ _UP).normalized()
            rest = (bone.bone.matrix_local.to_3x3() @ _UP).normalized()
            worst = max(worst, math.degrees(posed.angle(rest)))
    return worst


def body_moves(first, last):
    scene.frame_set(first)
    start = rig.pose.bones["head"].matrix.translation.copy()
    travel = 0.0
    for frame in range(first, last + 1, 5):
        scene.frame_set(frame)
        travel = max(travel, (rig.pose.bones["head"].matrix.translation - start).length)
    return travel


def lines(count=6):
    return [entry["text"] for entry in activity.entries()][:count]


# ---------------------------------------------------------------- R1: the spring grows with a longer walk
check("R1 Make Spring on frames 1-100", bpy.ops.kyoushvi.bake_spring() == {"FINISHED"} and spring_frames() == (1, 100),
      spring_frames())
scene.frame_current = 4
scene.ky_walk_style = "CASUAL"
scene.ky_walk_mode = "FORWARD"
scene.ky_walk_cycles = 6
activity.clear()
check("R1 Make Walk works", bpy.ops.kyoushvi.make_walk_cycle() == {"FINISHED"})
walk = results.frame_range(rig, results.WALK)
check("R1 the walk ends after the spring's last frame", walk is not None and walk[1] > 100, walk)
check("R1 the spring is baked again by itself over the spring's frames and the walk's: frames 1-%d" % walk[1],
      spring_frames() == (1, walk[1]), spring_frames())
recorded = {part: (entry["start"], entry["end"]) for part, entry in results.spring_parts(rig).items()}
check("R1 the spring's record covers the new frames too", recorded == {"HAIR": (1, walk[1]), "CLOTHES": (1, walk[1])},
      recorded)
check("R1 Activity says so", any("Hair & cloth updated for the new walk" in text for text in lines()), lines())
swing = deviation(walk[0], walk[1])
check("R1 during the walk the hair and skirt swing (so the next check means something)",
      body_moves(*walk) > 0.2 and swing > 2.0, "%.1f degrees" % swing)

# ---------------------------------------------------------------- R2: Clear Walk leaves still hair
baked = layer_print()
activity.clear()
check("R2 Clear Walk works", bpy.ops.kyoushvi.clear_walk() == {"FINISHED"} and body_moves(1, walk[1]) < 1e-6)
wired = layer_print() != baked
check("R2 Clear Walk itself bakes the spring again (results.cleared() calls secondary.refresh_after_clear())",
      wired, "spring keys changed by Clear Walk: %s" % wired)
still = deviation(1, walk[1])
check("R2 after Clear Walk the spring is baked again: the hair and skirt hang still (under 1 degree)",
      still < 1.0 and spring_frames() == (1, walk[1]), "%.3f degrees, keys %s" % (still, spring_frames()))
check("R2 Activity says so", any("Hair & cloth updated now the walk is cleared" in text for text in lines()), lines())

# ---------------------------------------------------------------- R3: a motion after the spring changes nothing
check("R3 a spring on frames 1-100 again", bpy.ops.kyoushvi.clear_spring() == {"FINISHED"}
      and setattr(scene, "frame_end", 100) is None and bpy.ops.kyoushvi.bake_spring() == {"FINISHED"}
      and spring_frames() == (1, 100), spring_frames())
torso = rig.pose.bones["torso"]
for frame, x in ((102, 0.0), (130, 0.3), (160, 0.0)):   # the body moves only after the spring's frames
    torso.location = (x, 0.0, 0.0)
    torso.keyframe_insert("location", frame=frame)
kept = layer_print()
activity.clear()
updated = secondary.refresh_after_motion(bpy.context, rig, results.WALK, (102, 160))
check("R3 a motion that starts after frame 101 leaves the spring exactly as it is",
      not updated and layer_print() == kept, updated)
check("R3 Activity says why nothing changed", any("kept their spring" in text for text in lines()), lines())
updated = secondary.refresh_after_motion(bpy.context, rig, results.WALK, (101, 160))
check("R3 one that starts right after the spring is followed: the spring now reaches frame 160",
      "hair & cloth" in updated and spring_frames() == (1, 160), (updated, spring_frames()))

# ---------------------------------------------------------------- W: Make Sway on a baked spring
# Q-12 replaced S1-21's interim rule (Make Sway refused on sprung bones): the sway now goes on top of the spring, inside
# the spring layer (q_12_spring_layer_blender.py measures spring ⊗ sway), and no driver overwrites the sprung rotation.
spring_keys = layer_print()
drivers = len(rig.animation_data.drivers) if rig.animation_data else 0
activity.clear()
result = bpy.ops.kyoushvi.add_sway()
check("W1 Make Sway on sprung bones keeps the spring and sways on top of it, without a driver on them",
      result == {"FINISHED"} and layer_print() != spring_keys and spring_frames() is not None
      and len(rig.animation_data.drivers) == drivers and all(rig.pose.bones[n].get("ky_sway") for n in STRANDS),
      result)
check("W1 it says the sway is on top of the spring", any("on top of the spring" in text for text in lines()), lines())
result = bpy.ops.kyoushvi.add_sway(clear_spring=True)
keyed = [curve.data_path for curve in keyops.fcurves(rig) if curve.data_path in PATHS and len(curve.keyframe_points)]
check("W2 asked to, Make Sway clears the spring first and sways every strand",
      result == {"FINISHED"} and not keyed and not layer_curves() and not results.spring_parts(rig)
      and all(rig.pose.bones[n].get("ky_sway") for n in STRANDS), (result, keyed[:2], results.spring_parts(rig)))
mixed = 0.0
for frame in (7, 19, 33):
    scene.frame_set(frame)
    for name in STRANDS:
        rotation = rig.pose.bones[name].rotation_quaternion
        mixed = max(mixed, abs(rotation.w - 1.0), abs(rotation.y), abs(rotation.z))
check("W2 the rotation is the sway alone: no baked quaternion is mixed in (W 1, Y and Z 0)", mixed < 1e-9,
      "largest W/Y/Z off rest: %.2e" % mixed)

failed = [name for name, ok in RESULTS if not ok]
print("S1-21 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed[:5]))
