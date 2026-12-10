# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-03: Automatic eyeball glances in Magic, separate from Blinks, using eye_gaze's per-game controls.

Spec: docs/kyoushvi/specs/W-03.md.
Supports W_03_ROOT env var (before/after measurement across checkouts) and W03_SKIP_HARNESS=1.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w_03_eye_glance_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(os.environ.get("W_03_ROOT") or Path(__file__).resolve().parents[2]).resolve()
THIS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(THIS / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="w03_eye_glance_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:320]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import eye_gaze, face_sliders, keyops, magic, rig_settings  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

check("S0 add-on loaded from expected root", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)

# ================================================================ G0: API & scene properties
has_part = "eyes" in magic.PARTS and "eyes" in magic.FEATURES
has_props = all(hasattr(bpy.types.Scene, name) for name in (
    "ky_magic_eyes", "ky_magic_eyes_gap", "ky_magic_eyes_reach", "ky_magic_eyes_center_blink"))
has_op = hasattr(bpy.ops.kyoushvi, "clear_magic_eyes") and hasattr(magic, "clear_eyes")
has_draw = hasattr(magic, "draw_eyes_options")
check("G0 Magic registers 'eyes' part, scene properties, clear_magic_eyes operator and draw_eyes_options",
      has_part and has_props and has_op and has_draw, (has_part, has_props, has_op, has_draw))

if not (has_part and has_props and has_op):
    for label in (
        "G1a Endfield synthetic: Eyes writes Eye-Track-Master keys, both eyeballs match, 2-4f saccades, 0.8-3s holds",
        "G1b NTE synthetic: Eyes drives CTRL-Eye-Aim and moves look_* shape keys",
        "G1c WuWa synthetic: Eyes drives EyeTracker (X/Y) and moves Pupil_* shape keys",
        "G1d Look-keys fallback: Eyes keys look face sliders when no control bone exists",
        "G2a Independence: Blinks=False + Eyes=True writes gaze only; Blinks=True + Eyes=False writes blinks only",
        "G2b Clear Eyes and toggle Eyes=False remove only magic.eyes and keep Blinks bit-identical",
        "G3a Frequency: Glance Every setting accurate within +-10 % at 1.2 s and 2.8 s",
        "G3b Reach: Glance Reach setting accurate within +-10 % at 0.12 and 0.35 with linear scaling",
        "G3c Center on Blink: on -> centered (<0.015) at blink peaks; off -> glances hold across blinks",
        "G4 FPS consistency: same glance count, timestamps and hold poses at 24 / 30 / 60 fps",
        "G5 Data safety: user eye animation skipped, unkeyed pose restored, idempotent, Undo exact, rig_settings",
        "G6 Harness characters (Kay, Yvonne, Nanally, Changli): Eyes works and Undo/Clear are clean",
    ):
        check(label, False, "W-03 'eyes' part not implemented yet")
    failed = [name for name, ok in RESULTS if not ok]
    print("W-03 FAILED: %d checks, %d failed" % (len(RESULTS), len(failed)), flush=True)
    sys.exit(1)


# ================================================================ synthetic rig builders
def _wipe():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in (bpy.data.actions, bpy.data.armatures, bpy.data.meshes):
        for block in list(collection):
            collection.remove(block)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.ky_magic_eyes = True
    scene.ky_magic_eyes_gap = 1.8
    scene.ky_magic_eyes_reach = 0.18
    scene.ky_magic_eyes_center_blink = True
    return scene


def _armature(scene, name, game, bones):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = game
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone_name, head, tail, parent in bones:
        bone = rig.data.edit_bones.new(bone_name)
        bone.head, bone.tail = head, tail
        bone.parent = rig.data.edit_bones[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    return rig


def _face_mesh(scene, rig, name, blink_name, look_moves=None):
    mesh = bpy.data.meshes.new(name)
    shape = bmesh.new()
    for x in (0.03, -0.03):
        bmesh.ops.create_circle(shape, cap_ends=True, radius=0.006, segments=8,
                                matrix=Matrix.Translation((x, -0.08, 1.51)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    shape.to_mesh(mesh)
    shape.free()
    face = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    head_name = "head" if "head" in rig.data.bones else "ORG-spine.006"
    face.vertex_groups.new(name=head_name).add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    if blink_name:
        face.shape_key_add(name=blink_name, from_mix=False).value = 0.0
    for key_name, move in (look_moves or {}).items():
        block = face.shape_key_add(name=key_name, from_mix=False)
        block.value = 0.0
        for vertex in block.data:
            vertex.co += move
    return face


def _add_driver(block, rig, bone_name, axis_index, expression):
    drv = block.driver_add("value").driver
    drv.type = "SCRIPTED"
    drv.expression = expression
    var = drv.variables.new()
    var.name = "v"
    var.type = "TRANSFORMS"
    target = var.targets[0]
    target.id = rig
    target.bone_target = bone_name
    target.transform_space = "LOCAL_SPACE"
    target.transform_type = ("LOC_X", "LOC_Y", "LOC_Z")[axis_index]


def build_endfield(scene, name="EndfieldRig"):
    rig = _armature(scene, name, "ARKNIGHTS_ENDFIELD", [
        ("head", (0, 0, 1.40), (0, 0, 1.60), None),
        ("ORG-eye.L", (0.03, -0.07, 1.51), (0.03, -0.09, 1.51), "head"),
        ("ORG-eye.R", (-0.03, -0.07, 1.51), (-0.03, -0.09, 1.51), "head"),
        ("Eye-Track-Master", (0, -0.12, 1.51), (0, -0.14, 1.51), "head"),
        ("Eye-Track-L", (0.03, -0.12, 1.51), (0.03, -0.14, 1.51), "Eye-Track-Master"),
        ("Eye-Track-R", (-0.03, -0.12, 1.51), (-0.03, -0.14, 1.51), "Eye-Track-Master"),
    ])
    for side in ("L", "R"):
        c = rig.pose.bones["ORG-eye." + side].constraints.new("DAMPED_TRACK")
        c.target = rig
        c.subtarget = "Eye-Track-" + side
        c.track_axis = "TRACK_Y"
    _face_mesh(scene, rig, name + "Face", "Blink")
    bpy.context.view_layer.update()
    return rig


def build_nte(scene, name="NteRig"):
    rig = _armature(scene, name, "NEVERNESS_TO_EVERNESS", [
        ("head", (0, 0, 1.40), (0, 0, 1.60), None),
        ("CTRL-Eye-Aim", (0, -0.093, 1.555), (0, -0.093, 1.565), "head"),
    ])
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    rig.data.edit_bones["CTRL-Eye-Aim"].align_roll(Vector((0.0, 1.0, 0.0)))
    bpy.ops.object.mode_set(mode="OBJECT")
    lim = rig.pose.bones["CTRL-Eye-Aim"].constraints.new("LIMIT_LOCATION")
    lim.owner_space = "LOCAL"
    for axis in "xz":
        setattr(lim, "use_min_" + axis, True)
        setattr(lim, "use_max_" + axis, True)
        setattr(lim, "min_" + axis, -0.0101)
        setattr(lim, "max_" + axis, 0.0101)
    moves = {
        "look_R": Vector((-0.004, 0, 0)), "look_L": Vector((0.004, 0, 0)),
        "look_U": Vector((0, 0, 0.003)), "look_D": Vector((0, 0, -0.003)),
    }
    face = _face_mesh(scene, rig, name + "Face", "biyan", moves)
    exprs = {
        "look_R": ("v", 0, "max(0.0, v / 0.0101)"),
        "look_L": ("v", 0, "max(0.0, -v / 0.0101)"),
        "look_U": ("v", 2, "max(0.0, v / 0.0101)"),
        "look_D": ("v", 2, "max(0.0, -v / 0.0101)"),
    }
    for kname, (_vn, idx, expr) in exprs.items():
        _add_driver(face.data.shape_keys.key_blocks[kname], rig, "CTRL-Eye-Aim", idx, expr)
    bpy.context.view_layer.update()
    return rig


def build_wuwa(scene, name="WuwaRig"):
    rig = _armature(scene, name, "WUTHERING_WAVES", [
        ("head", (0, 0, 1.40), (0, 0, 1.60), None),
        ("EyeTracker", (0, -0.10, 1.51), (0, -0.10, 1.53), "head"),
    ])
    lim = rig.pose.bones["EyeTracker"].constraints.new("LIMIT_LOCATION")
    lim.owner_space = "LOCAL"
    for axis in "xy":
        setattr(lim, "use_min_" + axis, True)
        setattr(lim, "use_max_" + axis, True)
        setattr(lim, "min_" + axis, -0.12)
        setattr(lim, "max_" + axis, 0.12)
    moves = {
        "Pupil_L": Vector((0.004, 0, 0)), "Pupil_R": Vector((-0.004, 0, 0)),
        "Pupil_U": Vector((0, 0, 0.003)), "Pupil_D": Vector((0, 0, -0.003)),
    }
    face = _face_mesh(scene, rig, name + "Face", "E_Close", moves)
    exprs = {
        "Pupil_L": (0, "max(0.0, v / 0.12)"),
        "Pupil_R": (0, "max(0.0, -v / 0.12)"),
        "Pupil_U": (1, "max(0.0, v / 0.12)"),
        "Pupil_D": (1, "max(0.0, -v / 0.12)"),
    }
    for kname, (idx, expr) in exprs.items():
        _add_driver(face.data.shape_keys.key_blocks[kname], rig, "EyeTracker", idx, expr)
    bpy.context.view_layer.update()
    return rig


def build_keys_only(scene, name="KeysRig"):
    rig = _armature(scene, name, "OTHER", [("head", (0, 0, 1.40), (0, 0, 1.60), None)])
    moves = {
        "look_L": Vector((0.004, 0, 0)), "look_R": Vector((-0.004, 0, 0)),
        "look_U": Vector((0, 0, 0.003)), "look_D": Vector((0, 0, -0.003)),
    }
    _face_mesh(scene, rig, name + "Face", "Blink", moves)
    face_sliders.set_up(scene, rig)
    bpy.context.view_layer.update()
    return rig


def set_parts(scene, *enabled):
    for part in magic.PARTS:
        setattr(scene, "ky_magic_" + part, part in enabled)


def press(op_id):
    mod, name = op_id.split(".", 1)
    result = getattr(getattr(bpy.ops, mod), name)()
    return "FINISHED" in result


def sample_gaze_endfield(scene, rig, start, end, frames=None):
    eyes = eye_gaze.eyeballs(rig)
    out = []
    for f in (frames if frames is not None else range(start, end + 1)):
        scene.frame_set(f)
        out.append(eye_gaze.eyeball_gaze(eyes))
    return out


def sample_gaze_keys(scene, rig, start, end, frames=None):
    names = [b.name for o in pm.character_meshes(scene, [rig]) if o.data.shape_keys
             for b in o.data.shape_keys.key_blocks]
    dirs = eye_gaze.look_directions(scene, rig, names)
    keys = [o.data.shape_keys for o in pm.character_meshes(scene, [rig]) if o.data.shape_keys]
    out = []
    for f in (frames if frames is not None else range(start, end + 1)):
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        vals = {}
        for kb in keys:
            ev = kb.evaluated_get(dg)
            for kname in dirs:
                if kname in ev.key_blocks:
                    vals[kname] = ev.key_blocks[kname].value
        out.append(eye_gaze.keys_gaze(dirs, vals))
    return out


def extract_glances(gazes, start, eps=0.01):
    """Find saccade transitions (f_begin, f_done, target_gaze) from per-frame gaze samples."""
    glances = []
    n = len(gazes)
    i = 0
    while i < n - 1:
        step = math.hypot(gazes[i + 1][0] - gazes[i][0], gazes[i + 1][1] - gazes[i][1])
        if step > eps:
            begin = i
            while i < n - 1 and math.hypot(gazes[i + 1][0] - gazes[i][0], gazes[i + 1][1] - gazes[i][1]) > eps * 0.5:
                i += 1
            done = i
            glances.append((start + begin, start + done, gazes[done]))
        else:
            i += 1
    return glances


# ================================================================ G1: per-game controls & motion quality
scene = _wipe()
rig = build_endfield(scene)
scene.frame_start, scene.frame_end = 1, 450   # 15 s @ 30 fps
set_parts(scene, "eyes")
ok = press("kyoushvi.magic")
owned_eyes = keyops.owned(rig, magic.FEATURES["eyes"])
owned_blinks = keyops.owned(rig, magic.FEATURES["blinks"])
gazes = sample_gaze_endfield(scene, rig, 1, 450)
glances = extract_glances(gazes, 1)
saccade_frames = [done - begin for begin, done, _g in glances]
hold_secs = [(glances[i + 1][0] - glances[i][1]) / 30.0 for i in range(len(glances) - 1)]
returns_center = any(math.hypot(*g) < 0.01 for _b, _d, g in glances)
# check both eyeballs match closely on every sampled peak frame
eyes_pair = eye_gaze.eyeballs(rig)
lr_diff = 0.0
for _b, d, _g in glances:
    scene.frame_set(d)
    gl = eye_gaze.eyeball_gaze([eyes_pair[0]])
    gr = eye_gaze.eyeball_gaze([eyes_pair[1]])
    lr_diff = max(lr_diff, math.hypot(gl[0] - gr[0], gl[1] - gr[1]))
peak_mag = max(math.hypot(*g) for g in gazes)
check("G1a Endfield synthetic: Eyes writes Eye-Track-Master keys, both eyeballs match, 2-4f saccades, 0.8-3s holds",
      ok and owned_eyes and not owned_blinks
      and all("Eye-Track-Master" in item.data_path for item in owned_eyes)
      and len(glances) >= 5 and all(2 <= d <= 4 for d in saccade_frames)
      and all(0.75 <= h <= 3.1 for h in hold_secs) and returns_center
      and lr_diff < 0.02 and 0.14 <= peak_mag <= 0.20,
      dict(glances=len(glances), saccades=saccade_frames, holds=[round(h, 2) for h in hold_secs],
           center=returns_center, lr_diff=round(lr_diff, 4), peak=round(peak_mag, 3)))

# G1b: NTE
scene = _wipe()
rig = build_nte(scene)
scene.frame_start, scene.frame_end = 1, 300
set_parts(scene, "eyes")
ok = press("kyoushvi.magic")
owned_nte = keyops.owned(rig, magic.FEATURES["eyes"])
gazes_nte = sample_gaze_keys(scene, rig, 1, 300)
peak_nte = max(math.hypot(*g) for g in gazes_nte)
check("G1b NTE synthetic: Eyes drives CTRL-Eye-Aim and moves look_* shape keys",
      ok and owned_nte and all("CTRL-Eye-Aim" in item.data_path for item in owned_nte)
      and 0.14 <= peak_nte <= 0.21, dict(owned=len(owned_nte), peak=round(peak_nte, 3)))

# G1c: WuWa
scene = _wipe()
rig = build_wuwa(scene)
scene.frame_start, scene.frame_end = 1, 300
set_parts(scene, "eyes")
ok = press("kyoushvi.magic")
owned_wuwa = keyops.owned(rig, magic.FEATURES["eyes"])
gazes_wuwa = sample_gaze_keys(scene, rig, 1, 300)
peak_wuwa = max(math.hypot(*g) for g in gazes_wuwa)
check("G1c WuWa synthetic: Eyes drives EyeTracker (X/Y) and moves Pupil_* shape keys",
      ok and owned_wuwa and all("EyeTracker" in item.data_path for item in owned_wuwa)
      and 0.14 <= peak_wuwa <= 0.21, dict(owned=len(owned_wuwa), peak=round(peak_wuwa, 3)))

# G1d: Look-keys fallback (no eye control bone)
scene = _wipe()
rig = build_keys_only(scene)
scene.frame_start, scene.frame_end = 1, 300
set_parts(scene, "eyes")
ok = press("kyoushvi.magic")
owned_keys = keyops.owned(rig, magic.FEATURES["eyes"])
gazes_keys = sample_gaze_keys(scene, rig, 1, 300)
peak_keys = max(math.hypot(*g) for g in gazes_keys)
check("G1d Look-keys fallback: Eyes keys look face sliders when no control bone exists",
      ok and owned_keys and all("kyf_look_" in item.data_path for item in owned_keys)
      and 0.14 <= peak_keys <= 0.21, dict(owned=len(owned_keys), peak=round(peak_keys, 3)))


# ================================================================ G2: Independence from Blinks & Clear Eyes
scene = _wipe()
rig = build_endfield(scene)
scene.frame_start, scene.frame_end = 1, 300
set_parts(scene, "blinks")
ok_b = press("kyoushvi.magic")
blink_only_ok = ok_b and bool(keyops.owned(rig, magic.FEATURES["blinks"])) and not keyops.owned(rig, magic.FEATURES["eyes"])
press("kyoushvi.undo_magic")
set_parts(scene, "eyes")
ok_e = press("kyoushvi.magic")
eyes_only_ok = ok_e and bool(keyops.owned(rig, magic.FEATURES["eyes"])) and not keyops.owned(rig, magic.FEATURES["blinks"])
check("G2a Independence: Blinks=False + Eyes=True writes gaze only; Blinks=True + Eyes=False writes blinks only",
      blink_only_ok and eyes_only_ok, (blink_only_ok, eyes_only_ok))

# Both on -> toggle Eyes off -> Blinks bit-identical; re-enable Eyes -> Clear Eyes -> Blinks bit-identical
press("kyoushvi.undo_magic")
set_parts(scene, "blinks", "eyes")
ok_both = press("kyoushvi.magic")
blink_path = face_sliders.slider_path(rig, face_sliders.prop_name(magic.blink_key(rig)))
blink_curve_before = keyops.curve_fingerprint(keyops.find_fcurve(rig, blink_path, 0))
set_parts(scene, "blinks")
ok_off = press("kyoushvi.magic")
blink_after_toggle = keyops.curve_fingerprint(keyops.find_fcurve(rig, blink_path, 0))
eyes_gone_toggle = not keyops.owned(rig, magic.FEATURES["eyes"])
set_parts(scene, "blinks", "eyes")
ok_on = press("kyoushvi.magic")
has_eyes_again = bool(keyops.owned(rig, magic.FEATURES["eyes"]))
ok_clear = press("kyoushvi.clear_magic_eyes")
blink_after_clear = keyops.curve_fingerprint(keyops.find_fcurve(rig, blink_path, 0))
eyes_gone_clear = not keyops.owned(rig, magic.FEATURES["eyes"])
check("G2b Clear Eyes and toggle Eyes=False remove only magic.eyes and keep Blinks bit-identical",
      ok_both and ok_off and ok_on and ok_clear and has_eyes_again
      and eyes_gone_toggle and eyes_gone_clear
      and blink_after_toggle == blink_curve_before and blink_after_clear == blink_curve_before,
      dict(toggle_gone=eyes_gone_toggle, clear_gone=eyes_gone_clear,
           blink_same_toggle=blink_after_toggle == blink_curve_before,
           blink_same_clear=blink_after_clear == blink_curve_before))


# ================================================================ G3: Settings accuracy (+-10 %) & Center on Blink
scene = _wipe()
rig = build_endfield(scene)
scene.frame_start, scene.frame_end = 1, 721   # 24 s @ 30 fps
set_parts(scene, "eyes")
scene.ky_magic_eyes_center_blink = False
freq_results = {}
for target_gap in (1.2, 2.8):
    scene.ky_magic_eyes_gap = target_gap
    press("kyoushvi.magic")
    gs = sample_gaze_endfield(scene, rig, 1, 721)
    gls = extract_glances(gs, 1)
    intervals = [(gls[i + 1][0] - gls[i][0]) / 30.0 for i in range(len(gls) - 1)]
    mean_gap = sum(intervals) / len(intervals) if intervals else 0.0
    freq_results[target_gap] = (len(gls), round(mean_gap, 3))
ok_freq = all(abs(mean_gap - target) <= 0.10 * target for target, (_cnt, mean_gap) in freq_results.items())
check("G3a Frequency: Glance Every setting accurate within +-10 % at 1.2 s and 2.8 s", ok_freq, freq_results)

# G3b: Reach
scene.ky_magic_eyes_gap = 1.6
reach_results = {}
for target_reach in (0.12, 0.35):
    scene.ky_magic_eyes_reach = target_reach
    press("kyoushvi.magic")
    gs = sample_gaze_endfield(scene, rig, 1, 450)
    peak = max(math.hypot(*g) for g in gs)
    reach_results[target_reach] = round(peak, 4)
ratio = reach_results[0.35] / max(reach_results[0.12], 1e-9)
expected_ratio = 0.35 / 0.12
ok_reach = (all(abs(peak - target) <= 0.10 * target and peak <= target * 1.05
                for target, peak in reach_results.items())
            and abs(ratio - expected_ratio) <= 0.05 * expected_ratio)
check("G3b Reach: Glance Reach setting accurate within +-10 % at 0.12 and 0.35 with linear scaling",
      ok_reach, dict(peaks=reach_results, ratio=round(ratio, 3), expected=round(expected_ratio, 3)))

# G3c: Center on Blink on vs off
scene = _wipe()
rig = build_endfield(scene)
scene.frame_start, scene.frame_end = 1, 600   # 20 s @ 30 fps
set_parts(scene, "blinks", "eyes")
scene.ky_magic_eyes_gap = 1.4
scene.ky_magic_eyes_reach = 0.25
scene.ky_magic_eyes_center_blink = True
press("kyoushvi.magic")
blink_path = face_sliders.slider_path(rig, face_sliders.prop_name(magic.blink_key(rig)))
bcurve = keyops.find_fcurve(rig, blink_path, 0)
blink_peaks = sorted({int(round(p.co.x)) for p in bcurve.keyframe_points if p.co.y > 0.9})
eyes_pair = eye_gaze.eyeballs(rig)
mags_on = []
for f in blink_peaks:
    scene.frame_set(f)
    mags_on.append(math.hypot(*eye_gaze.eyeball_gaze(eyes_pair)))
scene.ky_magic_eyes_center_blink = False
press("kyoushvi.magic")
mags_off = []
for f in blink_peaks:
    scene.frame_set(f)
    mags_off.append(math.hypot(*eye_gaze.eyeball_gaze(eyes_pair)))
check("G3c Center on Blink: on -> centered (<0.015) at blink peaks; off -> glances hold across blinks",
      bool(blink_peaks) and max(mags_on) < 0.015 and max(mags_off) >= 0.05,
      dict(peaks=len(blink_peaks), max_on=round(max(mags_on) if mags_on else -1, 4),
           max_off=round(max(mags_off) if mags_off else -1, 4)))


# ================================================================ G4: FPS consistency (24 / 30 / 60 fps)
fps_data = {}
for fps in (24, 30, 60):
    scene = _wipe()
    scene.render.fps, scene.render.fps_base = fps, 1.0
    rig = build_endfield(scene, "FpsRig")
    end = 1 + 12 * fps
    scene.frame_start, scene.frame_end = 1, end
    set_parts(scene, "eyes")
    scene.ky_magic_eyes_gap = 1.8
    scene.ky_magic_eyes_reach = 0.20
    scene.ky_magic_eyes_center_blink = False
    press("kyoushvi.magic")
    gs = sample_gaze_endfield(scene, rig, 1, end)
    gls = extract_glances(gs, 1)
    times = [(b - 1) / fps for b, _d, _g in gls]
    durs = [(d - b) / fps for b, d, _g in gls]
    # sample hold poses midway between consecutive glances
    mids = []
    for i in range(len(gls) - 1):
        t_mid = 0.5 * ((gls[i][1] - 1) / fps + (gls[i + 1][0] - 1) / fps)
        f_mid = max(1, min(end, int(round(1 + t_mid * fps))))
        mids.append(gs[f_mid - 1])
    fps_data[fps] = dict(count=len(gls), times=times, durs=durs, mids=mids)

counts_same = len({d["count"] for d in fps_data.values()}) == 1 and fps_data[30]["count"] >= 4
max_time_diff = max(abs(a - b) for a, b in zip(fps_data[24]["times"], fps_data[60]["times"])) if counts_same else 9.9
max_pose_diff = max(math.hypot(a[0] - b[0], a[1] - b[1])
                    for a, b in zip(fps_data[24]["mids"], fps_data[60]["mids"])) if counts_same else 9.9
durs_ok = all(0.05 <= dur <= 0.15 for d in fps_data.values() for dur in d["durs"])
check("G4 FPS consistency: same glance count, timestamps and hold poses at 24 / 30 / 60 fps",
      counts_same and max_time_diff <= 0.025 and max_pose_diff <= 0.015 and durs_ok,
      dict(counts={k: v["count"] for k, v in fps_data.items()}, max_time_diff=round(max_time_diff, 4),
           max_pose_diff=round(max_pose_diff, 4), durs_ok=durs_ok))


# ================================================================ G5: Data safety, user anim, Undo, rig_settings, UI
scene = _wipe()
rig = build_endfield(scene, "SafeRig")
scene.frame_start, scene.frame_end = 1, 240
# Pre-existing unkeyed pose on Eye-Track-Master
ctrl = rig.pose.bones["Eye-Track-Master"]
ctrl.location = Vector((0.005, 0.0, 0.003))
bpy.context.view_layer.update()
before_print = keyops.fingerprint(rig)
set_parts(scene, "eyes")
press("kyoushvi.magic")
after_first = keyops.fingerprint(rig)
# Idempotent second press
outcome2 = magic.apply(bpy.context, rig, 1, 240, ["eyes"])
idempotent = not outcome2.made and not outcome2.removed and keyops.fingerprint(rig) == after_first
# Clear Eyes restores unkeyed pose
press("kyoushvi.clear_magic_eyes")
restored_clear = (ctrl.location - Vector((0.005, 0.0, 0.003))).length < 1e-6
# Make again then Undo Magic
press("kyoushvi.magic")
press("kyoushvi.undo_magic")
restored_undo = (keyops.fingerprint(rig) == before_print
                 and (ctrl.location - Vector((0.005, 0.0, 0.003))).length < 1e-6
                 and not keyops.owned(rig, magic.FEATURES["eyes"]))
# User gaze animation in [start, end] is skipped and untouched
ctrl.location = Vector((0.01, 0.0, 0.0))
ctrl.keyframe_insert("location", index=0, frame=40)
ctrl.location = Vector((-0.01, 0.0, 0.0))
ctrl.keyframe_insert("location", index=0, frame=80)
user_print = keyops.fingerprint(rig)
done_u, skipped_u = magic.make_magic(bpy.context, rig, 1, 240, ["eyes"])
user_kept = done_u.get("eyes", 0) == 0 and "already" in skipped_u.get("eyes", "") and keyops.fingerprint(rig) == user_print
press("kyoushvi.undo_magic")
# rig_settings per character
rig2 = build_endfield(scene, "SecondRig")
rig_settings.load(scene, rig)
scene.ky_magic_eyes = False
scene.ky_magic_eyes_gap = 3.2
scene.ky_magic_eyes_reach = 0.30
scene.ky_magic_eyes_center_blink = False
rig_settings.load(scene, rig2)
scene.ky_magic_eyes = True
scene.ky_magic_eyes_gap = 1.1
scene.ky_magic_eyes_reach = 0.10
scene.ky_magic_eyes_center_blink = True
rig_settings.load(scene, rig)
settings_ok = (scene.ky_magic_eyes is False and abs(scene.ky_magic_eyes_gap - 3.2) < 1e-4
               and abs(scene.ky_magic_eyes_reach - 0.30) < 1e-4 and scene.ky_magic_eyes_center_blink is False)
# draw_eyes_options draws cleanly with dummy layout
drawn = []


class _Layout:
    active = True
    enabled = True

    def box(self):
        return self

    def row(self, **_kw):
        return self

    def column(self, **_kw):
        return self

    def label(self, **kw):
        drawn.append(("label", kw.get("text", "")))

    def prop(self, _data, name, **_kw):
        drawn.append(("prop", name))

    def operator(self, op_id, **_kw):
        drawn.append(("op", op_id))
        return self


magic.draw_eyes_options(_Layout(), bpy.context)
drawn_props = {item[1] for item in drawn if item[0] == "prop"}
draw_ok = {"ky_magic_eyes_gap", "ky_magic_eyes_reach", "ky_magic_eyes_center_blink"} <= drawn_props
check("G5 Data safety: user eye animation skipped, unkeyed pose restored, idempotent, Undo exact, rig_settings",
      idempotent and restored_clear and restored_undo and user_kept and settings_ok and draw_ok,
      dict(idempotent=idempotent, clear=restored_clear, undo=restored_undo,
           user_kept=user_kept, settings_ok=settings_ok, draw_ok=draw_ok))


# ================================================================ G6: Real harness characters (read-only)
HARNESS = [
    ("Kay", Path(r"E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Kay_result.blend"), "Eye-Track-Master", True),
    ("Yvonne", Path(r"E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Yvonne_result.blend"), "Eye-Track-Master", True),
    ("Nanally", Path(r"E:\Keshii\Dev\test-runs\NEVERNESS_TO_EVERNESS\Nanally_result.blend"), "CTRL-Eye-Aim", False),
    ("Changli", Path(r"E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend"), "EyeTracker", False),
]
if os.environ.get("W03_SKIP_HARNESS") or os.environ.get("R5_SKIP_HARNESS"):
    print("SKIP G6 harness characters (W03_SKIP_HARNESS/R5_SKIP_HARNESS)", flush=True)
else:
    harness_report = {}
    all_h_ok = True
    tested = 0
    for label, path, expected_ctrl, has_eyeballs in HARNESS:
        if not path.is_file():
            print("SKIP G6 %s (missing %s)" % (label, path), flush=True)
            continue
        tested += 1
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        scene.render.fps, scene.render.fps_base = 30, 1.0
        scene.frame_start, scene.frame_end = 1, 240
        rig = pm.current_rig(bpy.context) or next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
        bpy.context.view_layer.objects.active = rig
        set_parts(scene, "blinks", "eyes")
        scene.ky_magic_eyes_gap = 1.6
        scene.ky_magic_eyes_reach = 0.20
        scene.ky_magic_eyes_center_blink = True
        ok_m = press("kyoushvi.magic")
        owned_e = keyops.owned(rig, magic.FEATURES["eyes"])
        owned_b = keyops.owned(rig, magic.FEATURES["blinks"])
        ctrl_ok = bool(owned_e) and all(expected_ctrl in item.data_path for item in owned_e)
        key_fs = sorted({int(round(p.co.x)) for item in owned_e
                         for c in (keyops.find_fcurve(rig, item.data_path, item.index),) if c is not None
                         for p in c.keyframe_points})
        sample_fs = key_fs or [1, 60, 120, 180, 240]
        from setup_wizard.kyoushvi import bake
        if has_eyeballs:
            with bake.stepping(scene, [rig]):
                gs = sample_gaze_endfield(scene, rig, 1, 240, frames=sample_fs)
        else:
            gs = sample_gaze_keys(scene, rig, 1, 240, frames=sample_fs)
        peak = max(math.hypot(*g) for g in gs)
        blink_p = face_sliders.slider_path(rig, face_sliders.prop_name(magic.blink_key(rig)))
        b_before = keyops.curve_fingerprint(keyops.find_fcurve(rig, blink_p, 0))
        ok_ce = press("kyoushvi.clear_magic_eyes")
        b_after = keyops.curve_fingerprint(keyops.find_fcurve(rig, blink_p, 0))
        ok_um = press("kyoushvi.undo_magic")
        char_ok = (ok_m and ctrl_ok and bool(owned_b) and 0.14 <= peak <= 0.24
                   and ok_ce and not keyops.owned(rig, magic.FEATURES["eyes"])
                   and b_after == b_before and ok_um and not keyops.owned(rig, magic.FEATURES["blinks"]))
        harness_report[label] = dict(ok=char_ok, ctrl=expected_ctrl, peak=round(peak, 3), keys=len(owned_e))
        if not char_ok:
            all_h_ok = False
    check("G6 Harness characters (Kay, Yvonne, Nanally, Changli): Eyes works and Undo/Clear are clean",
          tested > 0 and all_h_ok, harness_report)

failed = [name for name, ok in RESULTS if not ok]
print("W-03 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
