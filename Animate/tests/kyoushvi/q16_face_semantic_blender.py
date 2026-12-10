# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-16 semantic face layer on the real buttons: face controls, the 8 face expressions, Make Eyes (Auto blink, eye
darts, Look at), honest consonant tooltips, and Copy Motion WuWa -> NTE by meaning.

Spec: docs/kyoushvi/specs/Q-16.md. Findings SECONDARY-05, SECONDARY-16, PRODUCT-09. Every threshold is from the
spec (the audit's acceptance, or the physiology it cites), never a constant of the code under test.

1. A synthetic NTE-style character (Bon_eyeball_* bones, a CTRL-Eye-Aim control that drives look_* keys, NTE face
   key names): its controls and expressions, and Make Eyes at 24, 30 and 60 fps measured on what the face shows
   (evaluated shape keys): blinks per minute and their timing, eye darts, the gaze following a moving camera while
   the character turns, sparse keys, the user's own eye keys covered and given back exactly by Clear (hash), and
   the rules that leave the user's or Magic's blinks alone.
2. The invariants harness (tools/kyoushvi/qa/invariants.py) runs Make Eyes / Update / Clear on its Hero at 24, 30
   and 60 fps (and Clear after a save and reload at 30).
3. With the harness results (E:/Keshii/Dev/test-runs, opened read-only, never saved; R16_SKIP_HARNESS=1 skips it):
   every control and expression on Changli (WuWa), Yvonne (Endfield), Nanally and Mint (NTE) and Laevatain (PMX)
   moves the face the way its name says (measured on the evaluated mesh); Copy Motion Changli -> Nanally leaves at
   most 1 control unmatched (ROADMAP Q-16 acceptance); Look at the camera on Yvonne, Changli and Nanally; Auto blink
   and eye darts over 60 s on Changli (tools/kyoushvi/qa/q16_face.py measures all of it).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q16_face_semantic_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q16_face_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants  # noqa: E402
from qa import q16_face as measure  # noqa: E402

GATE = expected_red.Gate(Path(__file__).name)
check = GATE.check
# The spec's numbers (docs/kyoushvi/specs/Q-16.md: where each comes from)
BLINKS_PER_MINUTE = (10.0, 30.0)   # spontaneous blinking at rest and in talk (Bentivoglio et al. 1997: 17 and 26)
BLINK_SECONDS = (0.1, 0.4)         # one blink, lid down and up again (100-400 ms)
RATE_SAYS = 0.25                   # the Blinks per minute slider is kept within 25 % over a minute
DART_DEGREES = (1.0, 6.0)          # conversational eye darts: small saccades
DART_DONE = 0.05                   # seconds a dart may take (main sequence: 2-6 degrees in about 30-40 ms) ...
DARTS_PER_MINUTE = (20.0, 75.0)    # one every 0.8-3 s
LOOK_MEAN, LOOK_MAX = 1.5, 3.0     # degrees off the camera (gaze direction is read to about 1-3 degrees)
UNMATCHED = 1                      # ROADMAP Q-16: WuWa -> NTE Copy Motion leaves 1 unmatched control or fewer
SPARSE = 0.25                      # gaze keys on at most a quarter of the frames (D-5 sparse, editable keys)

invariants.enable_addon()
from setup_wizard.kyoushvi import (character_profile, eye_gaze, face_semantic, face_sliders, keyops,  # noqa: E402
                                   mouth_shapes)
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

REGISTERED_HERE = not hasattr(bpy.types.Scene, "ky_eyes_look")
if REGISTERED_HERE:   # until __init__ lists face_semantic (ui wiring)
    face_semantic.register()


def ok_finished(result):
    return result == {"FINISHED"}


# ---------------------------------------------------------------- 0. pure parts
fps_starts = {}
for fps in (24, 30, 60):
    times = face_semantic.blink_times(17.0, 0.0, 60.0, "blink:test")
    frames, values = face_semantic.blink_keys(times, 1, fps, 1 + 60 * fps)
    starts = [(f - 1) / fps for f, v, nxt in zip(frames, values, values[1:] + [0]) if v == 0 and nxt > 0]
    fps_starts[fps] = starts
check("Q16 blink starts are at the same seconds at 24, 30 and 60 fps (within a frame at 24)",
      len({len(s) for s in fps_starts.values()}) == 1 and all(
          abs(a - b) <= 1.0 / 24 + 1e-9 for a, b in zip(fps_starts[24], fps_starts[60])),
      {fps: len(s) for fps, s in fps_starts.items()})
offsets = face_semantic.dart_offsets(0.0, 60.0, "darts:test")
gaps = [b[0] - a[0] for a, b in zip(offsets[1:], offsets[2:])]
check("Q16 eye darts: one every 0.5-3 s", gaps and 0.5 <= min(gaps) and max(gaps) <= 3.0,
      (round(min(gaps), 2), round(max(gaps), 2)))
line = np.column_stack([np.linspace(0, 1, 50), np.zeros(50)])
line[25] = (0.5, 0.2)
picked = face_semantic.sparse(line, 0.005)
check("Q16 sparse keys: a straight line needs its ends only, a bump keeps its corner",
      face_semantic.sparse(np.linspace(0, 1, 50), 0.005) == [0, 49] and 25 in picked, picked)
recipe = face_semantic.recipes_for({"BLINK": ("b",), "MOUTH_SMIRK": ("s",)})
check("Q16 a missing control is made with a near one: Smug's half-closed eyes are a half blink",
      recipe.get("SMUG") == {"s": 1.0, "b": 0.25}, recipe)

# ---------------------------------------------------------------- 1. a synthetic NTE-style character
NTE_KEYS = ("biyan", "biyan_L", "biyan_R", "EL_Happy_l_CLO", "EL_Happy_r_CLO", "EL_Surprised_01", "EL_Down",
            "EL_Angry_01_OP", "EL_Sad_01_OP", "taimei", "jiangmei", "EB_Angry_01", "EB_Sad_01", "EB_happy_01",
            "LPSmouthSmile", "daxiao", "beishang", "fennu_zui", "buman_zui", "jawOpen_Surprised_01_OP", "jawOpen",
            "jawOpen_a", "jawOpen_yi", "jawOpen_wu", "jawOpen_ei", "jawOpen_o", "TD_LickMouth_R", "mouthPucker",
            "mouthFunnel")
LOOKS = {"look_R": Vector((-0.004, 0, 0)), "look_L": Vector((0.004, 0, 0)), "look_U": Vector((0, 0, 0.003)),
         "look_D": Vector((0, 0, -0.003))}
LIMIT = 0.0101


def build(fps):
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1.0
    scene.frame_start, scene.frame_end = 1, int(12 * fps)
    rig = bpy.data.objects.new("Looker", bpy.data.armatures.new("Looker"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = character_profile.NTE
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = (("head", (0, 0, 1.40), (0, 0, 1.60), None),
             ("CTRL-Eye-Aim", (0, -0.093, 1.555), (0, -0.093, 1.565), "head"),
             ("Bon_eyeball_L", (0.03, -0.07, 1.51), (0.03, -0.09, 1.51), "head"),
             ("Bon_eyeball_R", (-0.03, -0.07, 1.51), (-0.03, -0.09, 1.51), "head"))
    for name, head, tail, parent in bones:
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        bone.parent = rig.data.edit_bones[parent] if parent else None
    rig.data.edit_bones["CTRL-Eye-Aim"].align_roll(Vector((0.0, 1.0, 0.0)))
    bpy.ops.object.mode_set(mode="OBJECT")
    limit = rig.pose.bones["CTRL-Eye-Aim"].constraints.new("LIMIT_LOCATION")
    limit.owner_space = "LOCAL"
    for axis in "xz":
        setattr(limit, "use_min_" + axis, True)
        setattr(limit, "use_max_" + axis, True)
        setattr(limit, "min_" + axis, -LIMIT)
        setattr(limit, "max_" + axis, LIMIT)
    mesh = bpy.data.meshes.new("LookerFace")
    shape = bmesh.new()
    for x in (0.03, -0.03):
        bmesh.ops.create_circle(shape, cap_ends=True, radius=0.006, segments=8,
                                matrix=Matrix.Translation((x, -0.08, 1.51)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    for index in range(len(NTE_KEYS)):
        shape.verts.new((0.05 * (index % 5) - 0.1, -0.085, 1.45 + 0.01 * (index // 5)))
    shape.to_mesh(mesh)
    shape.free()
    face = bpy.data.objects.new("LookerFace", mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    face.vertex_groups.new(name="head").add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    irises = len(mesh.vertices) - len(NTE_KEYS)   # the two iris circles come first
    for name, move in LOOKS.items():
        block = face.shape_key_add(name=name, from_mix=False)
        block.value = 0.0
        for vertex in block.data[:irises]:
            vertex.co += move
    for index, name in enumerate(NTE_KEYS):
        block = face.shape_key_add(name=name, from_mix=False)
        block.value = 0.0   # a new key starts at 1.0: the face at rest has every key at 0
        block.data[irises + index].co.z += 0.004
    expressions = {"look_R": "max(0.0, v0 / %r)" % LIMIT, "look_L": "max(0.0, -v0 / %r)" % LIMIT,
                   "look_U": "max(0.0, v1 / %r)" % LIMIT, "look_D": "max(0.0, -v1 / %r)" % LIMIT}
    for name, expression in expressions.items():
        driver = face.data.shape_keys.key_blocks[name].driver_add("value").driver
        driver.type = "SCRIPTED"
        for var_name, channel in (("v0", "LOC_X"), ("v1", "LOC_Z")):
            var = driver.variables.new()
            var.name, var.type = var_name, "TRANSFORMS"
            var.targets[0].id, var.targets[0].bone_target = rig, "CTRL-Eye-Aim"
            var.targets[0].transform_type, var.targets[0].transform_space = channel, "LOCAL_SPACE"
        driver.expression = expression
    face_sliders.set_up(scene, rig)
    scene.ky_character = rig
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = (0.0, -1.6, 1.51)
    bpy.context.view_layer.update()
    return scene, rig, face, camera


def slider_values(rig, names):
    home = face_sliders.owner(rig)
    return {name: round(float(home.get(face_sliders.prop_name(name), 0.0)), 4) for name in names}


def seed_user_keys(scene, rig, fps):
    """The user's own keys: a gaze on the eye control at 2 s and 7 s, and the jaw slider at 3 s."""
    control = rig.pose.bones["CTRL-Eye-Aim"]
    for seconds, x in ((2.0, 0.004), (7.0, -0.003)):
        control.location.x = x
        control.keyframe_insert("location", index=0, frame=1 + round(seconds * fps), group="Face")
    control.location.x = 0.0
    home = face_sliders.owner(rig)
    prop = face_sliders.prop_name("jawOpen")
    home[prop] = 0.3
    home.keyframe_insert('["%s"]' % prop, frame=1 + round(3.0 * fps), group="Face")
    home[prop] = 0.0


def evaluated_series(scene, rig, face, names):
    """Per frame: {key: evaluated value} of the face's shape keys `names`."""
    out = []
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        blocks = face.data.shape_keys.evaluated_get(depsgraph).key_blocks
        out.append({name: blocks[name].value for name in names})
    return out


scene, rig, face, camera = build(30)
found = face_semantic.controls(rig)
eye_brow_look = [c for c in character_profile.CONTROL_IDS if character_profile.CONTROL[c][2] != "MOUTH"]
check("Q16 synthetic NTE: every eye, brow and look control is found under its NTE name",
      set(eye_brow_look) <= set(found), sorted(set(eye_brow_look) - set(found)))
check("Q16 synthetic NTE: the mouth controls come from the mouth buttons' lists (Smile = LPSmouthSmile)",
      found.get("MOUTH_SMILE") == ("LPSmouthSmile",) and found.get("MOUTH_SURPRISED") == ("jawOpen_Surprised_01_OP",),
      {k: v for k, v in found.items() if k.startswith("MOUTH")})
recipes = face_semantic.recipes_for(found)
check("Q16 synthetic NTE: all 8 face expressions can be made", sorted(recipes) == sorted(
    e[0] for e in face_semantic.EXPRESSIONS), sorted(recipes))
every = face_semantic.expression_keys(found)
for expression_id, _text, _tip, _recipe in face_semantic.EXPRESSIONS:
    scene.frame_set(10)
    on = face_semantic.apply_expression(bpy.context, rig, expression_id, 1.0, True)
    values = slider_values(rig, every)
    wanted = {name: round(recipes[expression_id].get(name, 0.0), 4) for name in every}
    check("Q16 %s: one click sets every expression slider (the others at 0) and lights the button" % expression_id,
          on and values == wanted and face_semantic.active_expression(rig) == expression_id,
          {k: v for k, v in values.items() if v})
keyed = [c for c in keyops.fcurves(rig) if c.data_path.endswith('"]') and "kyf_" in c.data_path
         and any(abs(p.co.x - 10) < 1e-4 for p in c.keyframe_points)]
check("Q16 expressions are keyed at the frame as the user's own keys (no feature owns them)",
      len(keyed) == len(every) and not any(o.data_path in {c.data_path for c in keyed}
                                            for o in keyops.owned(rig)), len(keyed))
off = face_semantic.apply_expression(bpy.context, rig, "SLEEPY", 1.0, True)
check("Q16 clicking the lit expression again takes it off (every expression slider at 0)",
      not off and not any(slider_values(rig, every).values()) and face_semantic.active_expression(rig) == "")
face_semantic.apply_expression(bpy.context, rig, "HAPPY", 0.5, False)
check("Q16 Amount 0.5 makes the expression half way, and the button still lights",
      face_semantic.active_expression(rig) == "HAPPY" and slider_values(rig, ["LPSmouthSmile"])["LPSmouthSmile"] == 0.5)
face_semantic.apply_expression(bpy.context, rig, "HAPPY", 0.5, False)

# honest consonant tooltips, real lip keys where they exist (SECONDARY-16)
palette = mouth_shapes.palette(rig)
check("Q16 W Q uses NTE's real mouthPucker, CH SH its mouthFunnel (the lips push forward)",
      palette["real"].get("WQ") == ("mouthPucker",) and palette["real"].get("CH") == ("mouthFunnel",),
      palette["real"])
tips = {s: mouth_shapes.KYOUSHVI_OT_MouthShape.description(bpy.context, SimpleNamespace(shape=s))
        for s in ("FV", "CH", "L", "S", "WQ")}
check("Q16 tooltips: L TH, S T K and F V say they are approximations and never promise a tongue or lip on teeth",
      all("approximation" in tips[s].lower() for s in ("L", "S", "FV")) and "tongue up" not in tips["L"]
      and "no lip key" in tips["FV"], tips["L"][:160])
check("Q16 tooltips: a shape that uses a real key says which", "real lip key: mouthPucker" in tips["WQ"], tips["WQ"])

# ---------------------------------------------------------------- Make Eyes at 24, 30 and 60 fps
blink_minute = {}
for fps in (24, 30, 60):
    scene, rig, face, camera = build(fps)
    seed_user_keys(scene, rig, fps)
    before = keyops.fingerprint(rig)
    scene.ky_eyes_blink, scene.ky_eyes_darts, scene.ky_eyes_look = True, True, "OFF"
    scene.ky_eyes_blink_rate = 17.0
    tag = "Q16 eyes@%d" % fps
    check(tag + " Make Eyes finishes", ok_finished(bpy.ops.kyoushvi.make_eyes()))
    series = evaluated_series(scene, rig, face, ["biyan"] + list(LOOKS))
    times = [(f - scene.frame_start) / fps for f in range(scene.frame_start, scene.frame_end + 1)]
    seconds = times[-1]
    found_blinks = measure.blinks([s["biyan"] for s in series], times)
    rate = measure.per_minute(len(found_blinks), seconds)
    blink_minute[fps] = [round(b.start, 3) for b in found_blinks]
    check(tag + " blinks %.0f-%.0f a minute and within %d %% of the slider (17)" % (
        BLINKS_PER_MINUTE + (RATE_SAYS * 100,)),
        BLINKS_PER_MINUTE[0] <= rate <= BLINKS_PER_MINUTE[1] and abs(rate - 17.0) <= RATE_SAYS * 17.0,
        "%.1f / min" % rate)
    check(tag + " every blink takes %.1f-%.1f s and closes faster than it opens" % BLINK_SECONDS,
          found_blinks and all(BLINK_SECONDS[0] <= b.end - b.start <= BLINK_SECONDS[1] and b.closing < b.opening
                               for b in found_blinks),
          [(round(b.end - b.start, 3), round(b.closing, 3), round(b.opening, 3)) for b in found_blinks[:3]])
    directions = {name: ((move.x / move.length, move.z / move.length), 1.0) for name, move in LOOKS.items()}
    gazes = [eye_gaze.keys_gaze(directions, s) for s in series]
    jumps = measure.darts(gazes, times)
    frame_time = 1.0 / fps
    check(tag + " eye darts: %.0f-%.0f a minute, each done within %.2f s (or one frame), %.0f-%.0f degrees" % (
        DARTS_PER_MINUTE + (DART_DONE,) + DART_DEGREES),
        jumps and DARTS_PER_MINUTE[0] <= measure.per_minute(len(jumps), seconds) <= DARTS_PER_MINUTE[1]
        and all(d.end - d.start <= max(DART_DONE, frame_time) + 1e-6 for d in jumps)
        and all(DART_DEGREES[0] <= d.size * measure.FULL_LOOK_DEG <= DART_DEGREES[1] for d in jumps),
        "%d darts, %s" % (len(jumps), [(round(d.end - d.start, 3), round(d.size * 25, 1)) for d in jumps[:4]]))
    user_frames = [1 + round(2.0 * fps), 1 + round(7.0 * fps)]
    shown = [gazes[f - scene.frame_start][0] for f in user_frames]
    wanted = [-0.004 / LIMIT, 0.003 / LIMIT]   # the control's X points along the rig's -X
    check(tag + " the darts ride on the user's own gaze keys (2 s left, 7 s right, within a dart)",
          all(abs(s - w) <= DART_DEGREES[1] / measure.FULL_LOOK_DEG + 0.01 for s, w in zip(shown, wanted)),
          (shown, wanted))
    gaze_keys = sum(o.count for o in keyops.owned(rig, face_semantic.GAZE_FEATURE))
    channels = len({(o.data_path, o.index) for o in keyops.owned(rig, face_semantic.GAZE_FEATURE)})
    span = scene.frame_end - scene.frame_start + 1
    check(tag + " gaze keys are sparse: on at most %d %% of the frames" % (SPARSE * 100),
          channels and gaze_keys / channels <= SPARSE * span, "%d keys on %d channels, %d frames" % (
              gaze_keys, channels, span))
    scene.ky_eyes_blink_rate = 25.0
    check(tag + " Update (another blink rate) finishes", ok_finished(bpy.ops.kyoushvi.make_eyes()))
    check(tag + " Clear Eyes finishes", ok_finished(bpy.ops.kyoushvi.clear_eyes()))
    check(tag + " after Clear every curve is exactly as before Make (the user's gaze and jaw keys back, hash)",
          keyops.fingerprint(rig) == before and not keyops.owned(rig, face_semantic.BLINK_FEATURE)
          and not keyops.owned(rig, face_semantic.GAZE_FEATURE) and face_semantic.RECORD not in rig)

    # Look at the camera while it sweeps and the character turns
    camera.animation_data_clear()
    for frame, (x, z) in ((1, (-0.35, 1.30)), (scene.frame_end // 2, (0.0, 1.51)), (scene.frame_end, (0.4, 1.7))):
        camera.location = (x, -1.6, z)
        camera.keyframe_insert("location", frame=frame)
    for frame, turn in ((1, 8.0), (scene.frame_end, -8.0)):
        rig.rotation_euler.z = math.radians(turn)
        rig.keyframe_insert("rotation_euler", index=2, frame=frame)
    scene.ky_eyes_blink, scene.ky_eyes_darts, scene.ky_eyes_look = False, False, "CAMERA"
    check(tag + " Make Eyes with Look at Camera finishes", ok_finished(bpy.ops.kyoushvi.make_eyes()))
    pair = [rig.pose.bones["Bon_eyeball_L"], rig.pose.bones["Bon_eyeball_R"]]
    errors = []
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        blocks = face.data.shape_keys.evaluated_get(depsgraph).key_blocks
        got = eye_gaze.keys_gaze(directions, {name: blocks[name].value for name in LOOKS})
        errors += measure.gaze_error([measure._wanted_gaze(rig, pair, camera)], [got])
    check(tag + " Look at: the eyes are on the camera within %.1f degrees on average, %.0f at most" % (
        LOOK_MEAN, LOOK_MAX), sum(errors) / len(errors) <= LOOK_MEAN and max(errors) <= LOOK_MAX,
        "mean %.2f, max %.2f" % (sum(errors) / len(errors), max(errors)))
    camera_keys = sum(o.count for o in keyops.owned(rig, face_semantic.GAZE_FEATURE))
    check(tag + " Look at keys are sparse too", camera_keys <= SPARSE * span * 2, camera_keys)
check("Q16 the same blinks at 24, 30 and 60 fps (same seconds, within a frame at 24)",
      len({len(v) for v in blink_minute.values()}) == 1 and all(
          abs(a - b) <= 1.0 / 24 + 1e-6 for a, b in zip(blink_minute[24], blink_minute[60])),
      {fps: v[:3] for fps, v in blink_minute.items()})

# the user's own blinks and Magic's are never covered
scene, rig, face, camera = build(30)
home = face_sliders.owner(rig)
prop = face_sliders.prop_name("biyan")
home[prop] = 1.0
home.keyframe_insert('["%s"]' % prop, frame=40)
home[prop] = 0.0
scene.ky_eyes_blink, scene.ky_eyes_darts, scene.ky_eyes_look = True, False, "OFF"
bpy.ops.kyoushvi.make_eyes()
check("Q16 the blink slider has the user's own keys: Auto blink writes no blink key",
      not keyops.owned(rig, face_semantic.BLINK_FEATURE))
scene, rig, face, camera = build(30)
keyops.write(rig, face_semantic.MAGIC_BLINKS, face_sliders.slider_path(rig, face_sliders.prop_name("biyan")), 0,
             [20, 22, 23, 26], [0.0, 1.0, 1.0, 0.0], group="Face")
bpy.ops.kyoushvi.make_eyes()
check("Q16 Magic already blinks: Auto blink writes no blink key of its own",
      not keyops.owned(rig, face_semantic.BLINK_FEATURE) and keyops.owned(rig, face_semantic.MAGIC_BLINKS))

# panel wiring (animate_sections.draw_face), operator, Update probe, unkeyed restore and per-character settings
from setup_wizard.kyoushvi import animate_sections, rig_settings  # noqa: E402


class _FakeLayout:
    def __init__(self, log=None, alert=False):
        self.log = log if log is not None else {"operators": [], "props": []}
        self.alert = alert

    def operator(self, idname, text="", depress=False, **_kwargs):
        self.log["operators"].append((idname, text, depress, self.alert))
        return SimpleNamespace()

    def prop(self, data, name, text="", **_kwargs):
        self.log["props"].append((name, text))
        self.log.setdefault("owners", []).append((data, name))

    def panel(self, *_args, **_kwargs):   # open "More" fold (full expressions, Eyes & Face controls live in More per U-02 B3)
        return _FakeLayout(self.log), _FakeLayout(self.log)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: _FakeLayout(self.log, self.alert)


scene, rig, face, camera = build(30)
camera.location = (-0.35, -1.6, 1.70)
bpy.context.view_layer.update()
check("Q16 face_expression operator sets and keys the expression",
      ok_finished(bpy.ops.kyoushvi.face_expression(expression="HAPPY"))
      and face_semantic.active_expression(rig) == "HAPPY"
      and "LPSmouthSmile" in face_semantic.KYOUSHVI_OT_FaceExpression.description(
          bpy.context, SimpleNamespace(expression="HAPPY")))
bpy.ops.kyoushvi.face_expression(expression="HAPPY")
scene.ky_eyes_blink, scene.ky_eyes_darts, scene.ky_eyes_look = True, False, "CAMERA"
bpy.ops.kyoushvi.make_eyes()
# Immediate Update Eyes without an intervening view_layer.update(): _probe must flush rig.update_tag() first.
scene.ky_eyes_blink = False
bpy.ops.kyoushvi.make_eyes()
scene.frame_set(1)
depsgraph = bpy.context.evaluated_depsgraph_get()
blocks = face.data.shape_keys.evaluated_get(depsgraph).key_blocks
pair = [rig.pose.bones["Bon_eyeball_L"], rig.pose.bones["Bon_eyeball_R"]]
directions = {name: ((move.x / move.length, move.z / move.length), 1.0) for name, move in LOOKS.items()}
update_err = measure.gaze_error([measure._wanted_gaze(rig, pair, camera)],
                                [eye_gaze.keys_gaze(directions, {name: blocks[name].value for name in LOOKS})])[0]
check("Q16 Update Eyes right after Make Eyes keeps the eyes on the camera (probe flushes pending update_tag)",
      update_err <= LOOK_MAX and abs(rig.pose.bones["CTRL-Eye-Aim"].location.z) > 1e-4, round(update_err, 3))
bpy.context.window_manager.ky_face_controls_open = True
panel_log = _FakeLayout()
animate_sections.draw_face(panel_log, bpy.context)
scene.ky_eyes_blink = True
changed_log = _FakeLayout()
animate_sections.draw_face(changed_log, bpy.context)
bpy.context.window_manager.ky_face_controls_open = False
check("Q16 Expressions & eyes (with More) draws all 8 expressions, Face controls fold, Make/Update Eyes and Clear Eyes",
      len({t for op, t, _d, _a in panel_log.log["operators"] if op == "kyoushvi.face_expression"}) == 8
      and ("kyoushvi.make_eyes", "Make Eyes", False, False) in panel_log.log["operators"]
      and ("kyoushvi.make_eyes", "Update Eyes", True, False) in changed_log.log["operators"]  # U-09: pressed, not red
      and any(op == "kyoushvi.clear_eyes" for op, _t, _d, _a in panel_log.log["operators"])
      and any(text == "Brows up" for _n, text in panel_log.log["props"]))
asked_popup = []
fake_ctx = SimpleNamespace(
    scene=scene, view_layer=bpy.context.view_layer,
    window_manager=SimpleNamespace(invoke_confirm=lambda _s, _e, **kw: (asked_popup.append(kw), {"RUNNING_MODAL"})[1]))
face_semantic.KYOUSHVI_OT_ClearEyes.invoke(SimpleNamespace(execute=lambda _c: {"FINISHED"}), fake_ctx, None)
bpy.ops.kyoushvi.clear_eyes()
check("Q16 Clear Eyes asks with the key count and restores unkeyed eye channels to rest (0, 0)",
      asked_popup and "eye keyframes go" in asked_popup[0].get("message", "")
      and rig.pose.bones["CTRL-Eye-Aim"].location.length < 1e-6,
      (asked_popup, tuple(rig.pose.bones["CTRL-Eye-Aim"].location)))
# Two characters: Make Eyes with default settings stores them on the first character so the second does not leak.
bpy.ops.kyoushvi.make_eyes()
other = bpy.data.objects.new("OtherRig", bpy.data.armatures.new("OtherRig"))
scene.collection.objects.link(other)
other["gacha_game"] = character_profile.NTE
scene.ky_character = other
rig_settings.sync(scene, bpy.context.view_layer)
scene.ky_eyes_blink_rate = 30.0
scene.ky_character = rig
rig_settings.sync(scene, bpy.context.view_layer)
check("Q16 per-character settings: changing Eyes on another character does not light Update Eyes on this one",
      abs(scene.ky_eyes_blink_rate - 17.0) < 1e-4 and not face_semantic.changed(scene, rig),
      (scene.ky_eyes_blink_rate, face_semantic.changed(scene, rig)))


# Look at Object is per character too (merged review #3): the object picked for another character neither lights
# Update Eyes here nor moves this character's eyes. The pick goes through the property the panel draws.
def pick_target(shown, obj):
    scene.ky_character = shown
    rig_settings.sync(scene, bpy.context.view_layer)
    scene.ky_eyes_look = "OBJECT"
    drawn = _FakeLayout()
    face_semantic.draw_eyes(drawn, bpy.context, shown)
    owner = next(data for data, name in drawn.log.get("owners", []) if name == "ky_eyes_target")
    setattr(owner, "ky_eyes_target", obj)


targets = []
for name, place in (("LookA", (0.45, -1.2, 1.75)), ("LookB", (-0.7, -1.0, 1.2))):
    empty = bpy.data.objects.new(name, None)
    empty.location = place
    scene.collection.objects.link(empty)
    targets.append(empty)
bpy.context.view_layer.update()
pick_target(rig, targets[0])
bpy.ops.kyoushvi.make_eyes()
made_with = (face_semantic.record(rig) or {}).get("target")
pick_target(other, targets[1])
scene.ky_character = rig
rig_settings.sync(scene, bpy.context.view_layer)
check("Q16 two characters: Look at Object picked for the other character keeps this one's pick, no Update Eyes",
      made_with == "LookA" and face_semantic.settings(scene, rig)["target"] == "LookA"
      and face_semantic.settings(scene, other)["target"] == "LookB" and not face_semantic.changed(scene, rig),
      (made_with, face_semantic.settings(scene, rig)["target"], face_semantic.settings(scene, other)["target"],
       face_semantic.changed(scene, rig)))
bpy.ops.kyoushvi.make_eyes()
scene.frame_set(scene.frame_start)
depsgraph = bpy.context.evaluated_depsgraph_get()
blocks = face.data.shape_keys.evaluated_get(depsgraph).key_blocks
target_err = measure.gaze_error([measure._wanted_gaze(rig, pair, targets[0])],
                                [eye_gaze.keys_gaze(directions, {name: blocks[name].value for name in LOOKS})])[0]
check("Q16 two characters: Make Eyes again on this one still looks at its own pick (LookA, not LookB)",
      (face_semantic.record(rig) or {}).get("target") == "LookA" and target_err <= LOOK_MAX,
      ((face_semantic.record(rig) or {}).get("target"), round(target_err, 3)))
# A file from before: one scene pick for every character. The upgrade step gives it to the rig made with it only.
rig.ky_eyes_target, other.ky_eyes_target, scene.ky_eyes_target = None, None, targets[0]
upgraded = face_semantic._own_targets(scene)
check("Q16 older file: the scene's one Look at pick becomes the own pick of the character whose Eyes used it, only",
      upgraded == 1 and rig.ky_eyes_target == targets[0] and other.ky_eyes_target is None
      and face_semantic._own_targets(scene) == 0 and not face_semantic.changed(scene, rig),
      (upgraded, rig.ky_eyes_target, other.ky_eyes_target))
# Emptying Look at after that upgrade stays empty, now and after the next load (the step runs on every load), and the
# scene's old pick is not read again (merged review 26 Nov 2026, LOW 6)
rig.ky_eyes_target = None
again = face_semantic._own_targets(scene)
check("Q16 older file: emptying a character's Look at after the upgrade stays empty, also after the next load",
      scene.ky_eyes_target is None and face_semantic.eyes_target(scene, rig) is None and again == 0
      and rig.ky_eyes_target is None,
      (scene.ky_eyes_target, face_semantic.eyes_target(scene, rig), again, rig.ky_eyes_target))
scene.ky_eyes_target = targets[0]   # a scene that still holds the old pick (no upgrade ran): not read for a local rig
check("Q16 a character without its own Look at never reads the scene's old pick",
      face_semantic.eyes_target(scene, rig) is None and face_semantic.eyes_target(scene, other) is None,
      (face_semantic.eyes_target(scene, rig), face_semantic.eyes_target(scene, other)))
scene.ky_eyes_target = None

# ---------------------------------------------------------------- 2. invariants harness (Hero, 24 / 30 / 60 fps)
def eyes_policy(ctx):
    made = face_semantic.record(ctx.hero) or {}
    window = (made.get("start", ctx.scene.frame_start), made.get("end", ctx.scene.frame_end))
    return invariants.Policy(props=("kyf_Blink",), window=window)


def eyes_prepare(ctx):
    """A Hero whose blink slider has no keys of the user's (the seeded file keys every slider): Auto blink then
    blinks; leaving the user's own blink keys alone is checked on the synthetic character above."""
    keyops.remove_fcurves(ctx.hero, lambda curve: "kyf_Blink" in curve.data_path)
    ctx.scene.ky_eyes_blink, ctx.scene.ky_eyes_darts, ctx.scene.ky_eyes_look = True, True, "CAMERA"


EYES = invariants.Feature("eyes", ("kyoushvi.make_eyes", {}), ("kyoushvi.clear_eyes",),
                          invariants._set("ky_eyes_blink_rate", lambda value, _scene: value + 8.0), eyes_policy,
                          prepare=eyes_prepare, note="Make Eyes: Auto blink (Hero has no eye control: no darts)")
invariants.build_characters(WORK)
for fps in (24, 30, 60):
    path = invariants.base_file(WORK, fps)
    invariants.run_feature(GATE, EYES, fps, path)
    if fps == 30:
        invariants.run_feature(GATE, EYES, fps, path, "reload")

# ---------------------------------------------------------------- 3. the harness characters
HARNESS = measure.HARNESS
REAL = {"Changli": "WUTHERING_WAVES/Changli_result.blend", "Yvonne": "ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
        "Nanally": "NEVERNESS_TO_EVERNESS/Nanally_result.blend", "Mint": "runs2/NTE_MINT_SWIMSUIT/Mint_result.blend",
        "Laevatain": "runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend"}
# What each control must do to the face, read from the evaluated mesh: (axis, sign) of the moved vertices' mean
# movement in rig axes (x: the character's left, z: up), and where they are ("brow": above the eyes, "+x"/"-x": one
# side only, "low": below the eyes)
MOVES = {"BLINK": ("z", -1, ""), "WINK_L": ("z", -1, "+x"), "WINK_R": ("z", -1, "-x"), "EYES_WIDE": ("z", 1, ""),
         "BROW_UP": ("z", 1, "brow"), "BROW_DOWN": ("z", -1, "brow"), "BROW_ANGRY": ("z", -1, "brow"),
         "LOOK_LEFT": ("x", 1, ""), "LOOK_RIGHT": ("x", -1, ""), "LOOK_UP": ("z", 1, ""), "LOOK_DOWN": ("z", -1, ""),
         "MOUTH_SURPRISED": ("z", -1, "low")}


def face_moves(scene, rig, values):
    """(mean movement [x, y, z] in rig axes of the vertices that move most, their mean rest position, the biggest
    movement, their rest positions) when the face sliders are set to `values` ({key: value}), against all of them
    at 0. What moves is read from the face itself: every shape key's evaluated value (the slider goes through the
    character's own drivers and face rig, so a key the face rig also drives counts) times that key's own vertex
    offsets, on every mesh of the character that has one of the keys. (The evaluated mesh itself cannot be read in
    background mode: the game meshes end in Geometry Nodes that leave the evaluated object without vertices.)"""
    home = face_sliders.owner(rig)
    meshes = [o for o in pm.character_meshes(scene, [rig]) if o.data.shape_keys
              and any(k in o.data.shape_keys.key_blocks for k in values)]

    def read():
        rig.update_tag()   # a custom property set from Python reaches the drivers only once the rig is tagged
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        return [{b.name: b.value for b in o.data.shape_keys.evaluated_get(depsgraph).key_blocks} for o in meshes]
    try:
        for name in values:
            home[face_sliders.prop_name(name)] = 0.0
        rest_values = read()
        for name, value in values.items():
            home[face_sliders.prop_name(name)] = value
        moved_values = read()
    finally:
        for name in values:
            home[face_sliders.prop_name(name)] = 0.0
        rig.update_tag()
    to_rig = np.array(rig.matrix_world.inverted())
    deltas, rests = [], []
    for obj, before, after in zip(meshes, rest_values, moved_values):
        keys = obj.data.shape_keys
        count = len(obj.data.vertices)
        base = np.empty(count * 3)
        keys.reference_key.data.foreach_get("co", base)
        base = base.reshape(-1, 3)
        delta = np.zeros_like(base)
        for block in keys.key_blocks:
            change = after.get(block.name, 0.0) - before.get(block.name, 0.0)
            if block == keys.reference_key or abs(change) < 1e-6:
                continue
            co = np.empty(count * 3)
            block.data.foreach_get("co", co)
            relative = np.empty(count * 3)
            block.relative_key.data.foreach_get("co", relative)
            delta += change * (co - relative).reshape(-1, 3)
        whole = to_rig @ np.array(obj.matrix_world)
        deltas.append(delta @ whole[:3, :3].T)
        rests.append(base @ whole[:3, :3].T + whole[:3, 3])
    if not deltas:
        return None, None, 0.0, None
    delta, rest = np.concatenate(deltas), np.concatenate(rests)
    size = np.linalg.norm(delta, axis=1)
    if not len(size) or size.max() < 1e-5:
        return None, None, 0.0, None
    chosen = size > 0.3 * size.max()
    return delta[chosen].mean(axis=0), rest[chosen].mean(axis=0), float(size.max()), rest[chosen]


if os.environ.get("R16_SKIP_HARNESS") or not all((HARNESS / rel).is_file() for rel in REAL.values()):
    print("SKIP harness characters (R16_SKIP_HARNESS or no %s)" % HARNESS)
else:
    for name, rel in REAL.items():
        bpy.ops.wm.open_mainfile(filepath=str(HARNESS / rel), load_ui=False)
        scene = bpy.context.scene
        rig = pm.find_characters(scene)[0]
        face_sliders.set_up(scene, rig)
        found = face_semantic.controls(rig)
        wanted = 12 if name == "Laevatain" else len(eye_brow_look)   # PMX: no sad eyes, eyes moved by bones
        have = [c for c in eye_brow_look if c in found]
        check("Q16 %s: %d or more eye, brow and look controls by meaning (%d with the mouth)" % (
            name, wanted, len(found)), len(have) >= wanted, sorted(set(eye_brow_look) - set(found)))
        eye_level = face_moves(scene, rig, {k: 1.0 for k in found["BLINK"]})[1][2]
        wrong = []
        for control, (axis, sign, where) in MOVES.items():
            if control not in found:
                continue
            mean, middle, size, spots = face_moves(scene, rig, {k: 1.0 for k in found[control]})
            if mean is None:
                wrong.append((control, "does not move"))
                continue
            value = mean["xyz".index(axis)]
            good = value * sign > 0
            if where == "brow":
                good = good and middle[2] > eye_level + 0.003
            elif where == "low":
                good = good and middle[2] < eye_level - 0.02
            elif where == "+x":
                good = good and (spots[:, 0] > 0).mean() > 0.9
            elif where == "-x":
                good = good and (spots[:, 0] < 0).mean() > 0.9
            if not good:
                wrong.append((control, axis, round(float(value) * 1000, 2), round(float(middle[2]), 3)))
        check("Q16 %s: every control moves the face the way its name says (measured on the mesh)" % name,
              not wrong, wrong)
        recipes = face_semantic.recipes_for(found)
        wanted = 7 if name == "Laevatain" else 8
        check("Q16 %s: %d or more of the 8 face expressions" % (name, wanted), len(recipes) >= wanted,
              sorted(set(e[0] for e in face_semantic.EXPRESSIONS) - set(recipes)))
        brows = {}
        still = []
        for expression_id, values in recipes.items():
            mean, middle, size, spots = face_moves(scene, rig, values)
            if size < 0.0005:
                still.append(expression_id)
            brow_keys = [k for c in ("BROW_UP", "BROW_ANGRY") for k in found.get(c, ())]
            if expression_id in ("SURPRISED", "ANGRY"):
                part = {k: v for k, v in values.items() if k in brow_keys}
                if part:
                    brows[expression_id] = face_moves(scene, rig, part)[0][2]
        check("Q16 %s: every expression shows on the face (moves it 0.5 mm or more)" % name, not still, still)
        check("Q16 %s: Surprised raises the brows, Angry lowers them" % name,
              brows.get("SURPRISED", 1) > 0 and brows.get("ANGRY", -1) < 0,
              {k: round(v * 1000, 2) for k, v in brows.items()})
    copied = measure.copy_unmatched()
    check("Q16 Copy Motion Changli (WuWa) -> Nanally (NTE): %d unmatched control or fewer" % UNMATCHED,
          len(copied["unmatched"]) <= UNMATCHED, copied)
    for name in ("Yvonne", "Changli", "Nanally"):
        looked = measure.look_error(name)
        check("Q16 %s: Look at Camera keeps the eyes on the camera (mean %.1f, max %.0f degrees)" % (
            name, LOOK_MEAN, LOOK_MAX), looked["made"] and looked["mean"] <= LOOK_MEAN and looked["max"] <= LOOK_MAX,
            looked)
    alive = measure.eyes_alive("Changli", 60.0)
    check("Q16 Changli: %.0f-%.0f blinks a minute over 60 s, each %.1f-%.1f s, closing faster than opening" % (
        BLINKS_PER_MINUTE + BLINK_SECONDS), alive["made"]
        and BLINKS_PER_MINUTE[0] <= alive["blinks_per_minute"] <= BLINKS_PER_MINUTE[1]
        and BLINK_SECONDS[0] <= alive["blink_seconds"][0] and alive["blink_seconds"][1] <= BLINK_SECONDS[1]
        and alive["closing_faster"], alive)
    check("Q16 Changli: eye darts %.0f-%.0f a minute, %.0f-%.0f degrees, each within %.2f s" % (
        DARTS_PER_MINUTE + DART_DEGREES + (DART_DONE,)),
        DARTS_PER_MINUTE[0] <= alive["darts_per_minute"] <= DARTS_PER_MINUTE[1]
        and DART_DEGREES[0] <= alive["dart_degrees"][0] and alive["dart_degrees"][1] <= DART_DEGREES[1]
        and alive["dart_seconds_max"] <= DART_DONE + 1e-6, alive)

if REGISTERED_HERE:
    face_semantic.unregister()
red = GATE.red()
print("Q16 face: %d checks, %d red" % (len(GATE.results), len(red)))
if red:
    raise SystemExit("FAILED: " + "; ".join(name for _kind, name in red))
