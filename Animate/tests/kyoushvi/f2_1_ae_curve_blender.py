# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.1: After Effects style easing applied to Blender F-curves.

Spec: docs/kyoushvi/specs/F2.1.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_1_ae_curve_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

work = Path(tempfile.mkdtemp(prefix="f21_ease_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(work / "config")  # keep the user's real presets untouched

import addon_utils  # noqa: E402
import bpy  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import ae_curve, ease_math  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

cube = bpy.data.objects.new("Mover", None)
scene.collection.objects.link(cube)
for frame, value in ((1, 0.0), (21, 10.0), (41, 4.0)):
    cube.location.x = value
    cube.keyframe_insert("location", index=0, frame=frame)
bpy.context.view_layer.objects.active = cube
cube.select_set(True)
curve = action_fcurves(cube)[0]
keys = curve.keyframe_points


def select(indices):
    for index, key in enumerate(keys):
        key.select_control_point = index in indices


def handles():
    return [(tuple(round(v, 4) for v in key.handle_left), tuple(round(v, 4) for v in key.handle_right))
            for key in keys]


def worst_error(preset):
    """Largest gap between Blender's curve and the reference Bezier, as a share of the value range."""
    k0, k1 = (1.0, 0.0), (21.0, 10.0)
    right, left = ease_math.handles_from_bezier(k0, k1, preset)
    gaps = [abs(curve.evaluate(frame) - ease_math.bezier_value(k0, right, left, k1, frame))
            for frame in [1 + 20 * step / 50 for step in range(51)]]
    return max(gaps) / 10.0


# ---- K1: every preset gives the reference curve ----
select({0, 1})
for name, preset in ease_math.PRESETS.items():
    result = bpy.ops.kyoushvi.apply_ease(preset=name)
    error = worst_error(preset)
    check("K1 %s matches the After Effects curve within 1%%" % name,
          result == {"FINISHED"} and error < 0.01, "worst %.4f%%" % (error * 100))

# ---- K2: influence values ----
scene.ky_ease_out_influence = 100 / 3
scene.ky_ease_in_influence = 100 / 3
bpy.ops.kyoushvi.apply_ease_influence()
check("K2 33.3% influence on both sides equals Easy Ease", worst_error(ease_math.PRESETS["Easy Ease"]) < 0.01)
scene.ky_ease_out_influence = 75.0
scene.ky_ease_in_influence = 10.0
bpy.ops.kyoushvi.apply_ease_influence()
right, left = ease_math.handles_from_influence((1.0, 0.0), (21.0, 10.0), 75.0, 0.0, 10.0, 0.0)
check("K2 other influence values set the matching handles",
      abs(keys[0].handle_right[0] - right[0]) < 1e-3 and abs(keys[1].handle_left[0] - left[0]) < 1e-3,
      (tuple(keys[0].handle_right), tuple(keys[1].handle_left)))

# ---- K3: only the selected segment changes ----
bpy.ops.kyoushvi.apply_ease(preset="Linear")
before = handles()
bpy.ops.kyoushvi.apply_ease(preset="Strong")
after = handles()
check("K3 the selected segment changed", before[0][1] != after[0][1] and before[1][0] != after[1][0])
check("K3 the unselected segment is untouched", before[1][1] == after[1][1] and before[2] == after[2],
      (before[1][1], after[1][1]))

# ---- K5: nothing selected ----
select(set())
before = handles()
try:
    result = bpy.ops.kyoushvi.apply_ease(preset="Easy Ease")
except RuntimeError:
    result = {"CANCELLED"}
check("K5 with no keyframes selected nothing changes", result == {"CANCELLED"} and handles() == before)

# ---- K4: pose bones ----
rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
scene.collection.objects.link(rig)
cube.select_set(False)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
rig.data.edit_bones.new("arm").tail = (0, 0, 1)
bpy.ops.object.mode_set(mode="POSE")
bone = rig.pose.bones["arm"]
bone.rotation_mode = "XYZ"
for frame, angle in ((1, 0.0), (11, 1.0)):
    bone.rotation_euler.x = angle
    bone.keyframe_insert("rotation_euler", index=0, frame=frame)
bone_curve = action_fcurves(rig)[0]
for key in bone_curve.keyframe_points:
    key.select_control_point = True
bone.select = False
before = [tuple(key.handle_right) for key in bone_curve.keyframe_points]
try:
    result = bpy.ops.kyoushvi.apply_ease(preset="Strong")
except RuntimeError:
    result = {"CANCELLED"}
check("K4 in Pose Mode the keys of a bone that is not selected are left alone",
      result == {"CANCELLED"} and [tuple(key.handle_right) for key in bone_curve.keyframe_points] == before)
bone.select = True
result = bpy.ops.kyoushvi.apply_ease(preset="Easy Ease")
middle = bone_curve.evaluate(6)
quarter = bone_curve.evaluate(3)
check("K4 easing applies to a pose bone's keyframes",
      result == {"FINISHED"} and abs(middle - 0.5) < 0.01 and quarter < 0.2 - 0.02, (quarter, middle))

# ---- K6: importing presets ----
preset_file = work / "my_presets.json"
preset_file.write_text(json.dumps({"Snap": [0.9, 0, 0.1, 1], "Broken": [1, 2]}), encoding="utf-8")
result = bpy.ops.kyoushvi.import_ease_presets(filepath=str(preset_file))
check("K6 importing a preset file adds the valid presets", result == {"FINISHED"} and "Snap" in ae_curve.all_presets()
      and "Broken" not in ae_curve.all_presets(), sorted(ae_curve.all_presets()))
check("K6 imported presets are kept for the next session", "Snap" in json.loads(
    Path(ae_curve.presets_file()).read_text(encoding="utf-8")))
check("K6 an imported preset can be applied", bpy.ops.kyoushvi.apply_ease(preset="Snap") == {"FINISHED"})
broken = work / "broken.json"
broken.write_text("{nope", encoding="utf-8")
try:
    result = bpy.ops.kyoushvi.import_ease_presets(filepath=str(broken))
except RuntimeError:
    result = {"CANCELLED"}
check("K6 a broken preset file is refused", result == {"CANCELLED"})

# ---- K7 and UI ----
check("K7 the easing operators can be undone",
      "UNDO" in ae_curve.KYOUSHVI_OT_ApplyEase.bl_options and "UNDO" in ae_curve.KYOUSHVI_OT_ApplyEaseInfluence.bl_options)
check("the easing panel exists in the 3D View, Graph Editor and Dope Sheet",
      {cls.bl_space_type for cls in ae_curve.PANELS if cls.is_registered} == {"VIEW_3D", "GRAPH_EDITOR", "DOPESHEET_EDITOR"})

failed = [name for name, ok in RESULTS if not ok]
print("F2.1 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
