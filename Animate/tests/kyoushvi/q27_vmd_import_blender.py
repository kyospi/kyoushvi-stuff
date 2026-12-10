# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-27: Import VMD Motion and Import VMD Camera on characters set up by Animate (Beta).

Spec: docs/kyoushvi/specs/Q-27.md. ROADMAP-10 row Q-27 and audit PRODUCT-06 (AUDIT-10.json); Kyoushvi's decision of
26 Nov 2026 (PLAN-FASE2-FINISH.md section 8): VMD only, plus the VMD camera with the S1-81 rule. Thresholds below
are literals from the ROADMAP row / audit verify text, or this test's own tolerances with their reason; none is
imported from the code under test.

Part 1 (synthetic, always runs): a real Rigify human rig with a face mesh (WuWa key names) and a VMD written here
byte by byte (center dip and side step, upper body and arm turns, a planted right foot and a stepping left foot on
IK, eight morphs of which one has no meaning), at 24, 30 and 60 fps:
  - keys owned by keyops feature "vmd"; the motion lasts as many seconds at every frame rate (end frame within one
    frame of 30 fps -> scene fps); the legs end in IK with the feet planted from the source, the arms in FK;
  - the arm's world direction follows MMD's arm (rest pose matched: MMD arms hang 36.7 deg, Rigify's differ);
  - sole slide where the source plants a foot <= 2 cm; the face: 7 of 8 animated morphs mapped, the blink slider
    reaches the VMD's weight;
  - Clear VMD Motion gives back the rig bit for bit (keyops.fingerprint: the user's keys inside the motion's frames
    and another feature's keys); Esc in the middle changes nothing;
  - Import VMD Camera: a new camera, the scene films through it, the user's camera untouched; its world matrix is
    MMD's camera worked out here independently (target, YXZ turn, distance, 90 deg), the view angle exact, a cut
    does not blend; Make Shot Ready keeps it bit for bit (S1-81) and counts the safe-zone frames; the MP4 render
    goes through it; Clear VMD Camera gives the user's camera back.
  - The panel box draws; every operator has a description and a label of its own.
Part 1b (Kyoushvi's files, skipped cleanly when absent): NO BATIDÃO's Camera.vmd gives the same camera as MMD Tools'
  own import (the upstream path) within 0.1 mm, 0.01 deg and 0.001 mm of lens, when MMD Tools is installed.
Part 2 (real characters, R27_SKIP_HARNESS=1 or missing files skip it): Changli (WuWa), Yvonne (Endfield), Elyms
  (NTE) and Laevatain (PMX) from E:/Keshii/Dev/test-runs, read-only, with NO BATIDÃO's Motion.vmd and Camera.vmd
  (tools/kyoushvi/qa/q27_vmd.py): sole slide <= 2 cm on 3 characters or more, >= 80 % of the face morphs on 3 or
  more, Clear exact on every one, the VMD camera kept by Make Shot Ready on the first one (Changli).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q27_vmd_import_blender.py
"""
import json
import math
import os
import struct
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="animate_q27_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")
STARTED = time.perf_counter()

SLIDE_MAX_M = 0.02          # ROADMAP-10 Q-27, PRODUCT-06 verify: feet sliding <= 2 cm
FACE_MIN_SHARE = 0.80       # ROADMAP-10 Q-27, PRODUCT-06 verify: >= 80 % of the VMD face morphs mapped
CHARACTERS_MIN = 3          # ROADMAP-10 Q-27: "on 3 characters"
ARM_MAX_DEG = 2.0           # this test: the arm points where MMD's does (rest pose matched), within 2 deg
CAMERA_M = 1e-4             # this test: camera place against the independent formula / MMD Tools, 0.1 mm
CAMERA_DEG = 0.01           # this test: camera turn, 0.01 deg
LENS_MM = 1e-3              # this test: focal length, 0.001 mm
FRAME_TOLERANCE = 1         # this test: the motion's end frame within one frame of its length in seconds

from qa import expected_red  # noqa: E402

GATE = expected_red.Gate(Path(__file__).name, out=lambda text: print(text, flush=True))


def check(name, ok, detail=""):
    GATE.check(name, ok, str(detail)[:400] if detail != "" else "")


def note(text):
    print("INFO " + text, flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
addon_utils.enable("rigify", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

check("Q-27: add-on loaded from this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT),
      setup_wizard.__file__)

from qa import q27_vmd as q27  # noqa: E402
from setup_wizard.kyoushvi import (character, face_sliders, jobs, keyops, motion_import, pose_library,  # noqa: E402
                                   shorts_ready, vmd_format)

# ---------------------------------------------------------------- a VMD written here
LINEAR = (20, 20, 107, 107)


def _name(text, size):
    raw = text.encode("cp932")
    return raw + b"\x00" * (size - len(raw))


def _quat_xyzw(axis, degrees):
    half = math.radians(degrees) / 2.0
    x, y, z = axis
    return (x * math.sin(half), y * math.sin(half), z * math.sin(half), math.cos(half))


def _bone(name, frame, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0, 1.0)):
    row = [0] * 16
    for c in range(4):
        row[c], row[4 + c], row[8 + c], row[12 + c] = LINEAR
    return _name(name, 15) + struct.pack("<I3f4f64b", frame, *location, *rotation, *(row * 4))


def _camera(frame, distance, location, rotation, fov):
    interp = []
    for _c in range(6):
        interp += [LINEAR[0], LINEAR[2], LINEAR[1], LINEAR[3]]
    return struct.pack("<If3f3f24bIB", frame, distance, *location, *rotation, *interp, fov, 0)


def write_vmd(path, bones=(), morphs=(), cameras=(), ik=True):
    data = b"Vocaloid Motion Data 0002\x00\x00\x00\x00\x00" + _name("テスト", 20)
    data += struct.pack("<I", len(bones)) + b"".join(bones)
    data += struct.pack("<I", len(morphs)) + b"".join(_name(n, 15) + struct.pack("<If", f, w) for n, f, w in morphs)
    data += struct.pack("<I", len(cameras)) + b"".join(cameras)
    data += struct.pack("<I", 0) + struct.pack("<I", 0)
    states = [("左足ＩＫ", ik), ("右足ＩＫ", ik), ("左つま先ＩＫ", ik), ("右つま先ＩＫ", ik)]
    data += struct.pack("<I", 1) + struct.pack("<IBI", 0, 1, len(states))
    for ik_name, on in states:
        data += _name(ik_name, 20) + struct.pack("<B", 1 if on else 0)
    path.write_bytes(data)
    return path


DANCE_FRAMES = 90   # VMD frames (3 s)
MOTION = write_vmd(
    WORK / "Motion.vmd",
    bones=[_bone("センター", 0), _bone("センター", 30, (0.0, -1.2, 0.0)), _bone("センター", 60),
           _bone("センター", 90, (1.0, 0.0, 0.0)),
           _bone("上半身", 0), _bone("上半身", 30, rotation=_quat_xyzw((0, 1, 0), 20)), _bone("上半身", 90),
           _bone("左腕", 0), _bone("左腕", 40, rotation=_quat_xyzw((0, 0, 1), 30)), _bone("左腕", 90),
           _bone("右足ＩＫ", 0), _bone("右足ＩＫ", 90),
           _bone("左足ＩＫ", 0), _bone("左足ＩＫ", 60), _bone("左足ＩＫ", 72, (1.0, 1.5, 0.0)),
           _bone("左足ＩＫ", 84, (2.0, 0.0, 0.0)), _bone("左足ＩＫ", 90, (2.0, 0.0, 0.0)),
           _bone("髪A", 0), _bone("髪A", 30, rotation=_quat_xyzw((1, 0, 0), 10))],
    morphs=[("まばたき", 0, 0.0), ("まばたき", 10, 1.0), ("まばたき", 20, 0.0), ("あ", 0, 0.0), ("あ", 15, 0.8),
            ("あ", 30, 0.0), ("笑い", 40, 0.5), ("口角上げ", 50, 1.0), ("ウィンク", 60, 1.0), ("い1", 70, 0.6),
            ("口角上げ左", 80, 0.4), ("謎の顔", 0, 0.0), ("謎の顔", 10, 0.5), ("真っ白", 0, 0.0)])
CAMERA_KEYS = [(0, -45.0, (0.0, 10.0, 0.0), (0.0, 0.0, 0.0), 30), (30, -30.0, (1.0, 12.0, -2.0), (0.2, 0.5, 0.1), 40),
               (31, -60.0, (0.0, 8.0, 0.0), (-0.1, -0.4, 0.0), 25), (60, -50.0, (0.0, 9.0, 0.0), (0.0, 0.0, 0.0), 30)]
CAMERA = write_vmd(WORK / "Camera.vmd", cameras=[_camera(*key) for key in CAMERA_KEYS])
FACE_KEYS = ("A", "I", "U", "E", "O", "E_Close", "E_Close.L", "E_Close.R", "E_Smile_L", "E_Smile_R", "M_Smile_L",
             "M_Smile_R", "B_Up_Add")


# ---------------------------------------------------------------- a Rigify character
def _mesh(name, vertices, faces, rig, groups):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = rig
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    for bone_name, indices in groups.items():
        obj.vertex_groups.new(name=bone_name).add(indices, 1.0, "REPLACE")
    return obj


def build_character():
    path = WORK / "dancer.blend"
    if path.is_file():
        return path
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.active_object
    bpy.ops.pose.rigify_generate()
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not meta)
    bpy.data.objects.remove(meta, do_unlink=True)
    rig.name = "Dancer"
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Dancer"
    bones = rig.data.bones
    head = bones["DEF-spine.006"]
    centre = (head.head_local + head.tail_local) / 2.0
    face = _mesh("DancerFace", [tuple(centre + Vector(v)) for v in ((-0.05, -0.08, 0), (0.05, -0.08, 0),
                                                                    (0.05, -0.08, 0.06), (-0.05, -0.08, 0.06))],
                 [(0, 1, 2, 3)], rig, {"DEF-spine.006": [0, 1, 2, 3]})
    face.shape_key_add(name="Basis")
    for name in FACE_KEYS:
        block = face.shape_key_add(name=name)
        block.value = 0.0
        for point in block.data:
            point.co.y -= 0.005
    soles = []
    for side in (".L", ".R"):
        foot = bones["DEF-foot" + side]
        soles.append(_mesh("DancerSole" + side, [(foot.head_local.x + dx, foot.head_local.y + dy, 0.0)
                                                  for dx, dy in ((-0.03, 0.05), (0.03, 0.05), (0.03, -0.1),
                                                                 (-0.03, -0.1))],
                           [(0, 1, 2, 3)], rig, {"DEF-foot" + side: [0, 1, 2, 3]}))
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


def open_character(fps):
    bpy.ops.wm.open_mainfile(filepath=str(build_character()), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1.0
    scene.frame_start, scene.frame_end = 1, 40
    rig = bpy.data.objects["Dancer"]
    _rid, body = pose_library.rig_script(rig)
    if body:
        exec(compile(body, "Dancer_ui.py", "exec"), {"__name__": "__main__"})
    character.pick(bpy.context, rig)
    return rig


def _world_direction(rig, bone_name):
    bone = rig.pose.bones[bone_name]
    return (rig.matrix_world.to_3x3() @ (bone.matrix.to_3x3() @ Vector((0.0, 1.0, 0.0)))).normalized()


# ---------------------------------------------------------------- Part 1: synthetic
def synthetic(fps):
    rig = open_character(fps)
    scene = bpy.context.scene
    tag = "%d fps" % fps
    # The user's keys inside the motion's frames, and another feature's: both must come back exactly.
    arm = rig.pose.bones["upper_arm_fk.L"]
    arm.rotation_quaternion = Quaternion((1, 0, 0), 0.3)
    arm.keyframe_insert("rotation_quaternion", frame=10)
    arm.rotation_quaternion = Quaternion((0, 0, 1), 0.2)
    arm.keyframe_insert("rotation_quaternion", frame=35)
    arm.rotation_quaternion = Quaternion()
    keyops.write(rig, "other", 'pose.bones["neck"].rotation_quaternion', 1, [5.0, 25.0], [0.05, -0.05])
    keyops.write(rig, "other", 'pose.bones["neck"].rotation_quaternion', 0, [5.0, 25.0], [1.0, 1.0])
    before = keyops.fingerprint(rig)
    frame_end = scene.frame_end

    # Esc in the middle: the job's generator is closed after a few steps
    job = motion_import.import_job(bpy.context, rig, str(MOTION), start=1)
    steps = iter(job.steps)
    for _ in range(12):
        next(steps)
    steps.close()
    check("E1 %s: Esc in the middle leaves the rig bit for bit, no record, the frame range as it was" % tag,
          keyops.fingerprint(rig) == before and motion_import.record(rig) is None and scene.frame_end == frame_end
          and not any(o.feature == motion_import.FEATURE for o in keyops.owned(rig)))

    motion = vmd_format.read(str(MOTION))
    source = q27.source_points(motion_import, motion, rig, fps, 1)
    facts = jobs.run_sync(motion_import.import_job(bpy.context, rig, str(MOTION), start=1))
    data = motion_import.record(rig)
    entry = data["imports"][-1] if data else {}
    owned = [o for o in keyops.owned(rig) if o.feature == motion_import.FEATURE]
    check("A1 %s: keys owned by keyops feature 'vmd', a record on the rig" % tag, bool(owned) and bool(entry),
          (len(owned), entry.get("file")))
    seconds = DANCE_FRAMES / vmd_format.VMD_FPS
    want_end = 1 + seconds * fps
    check("A2 %s: the dance lasts %.1f s at this frame rate (end frame %d, scene frame rate kept)" % (
        tag, seconds, round(want_end)),
        abs(entry.get("end", 0) - want_end) <= FRAME_TOLERANCE and scene.render.fps == fps
        and scene.frame_end >= entry.get("end", 0), (entry.get("end"), want_end, scene.render.fps))
    check("A3 %s: the legs end in IK with the feet planted from the source; MMD's arms stay in FK" % tag,
          set(facts.get("ik") or []) == {"leg.L", "leg.R"} and facts.get("contacts") == "source", facts.get("ik"))
    # The arm points where MMD's arm points (MMD's rest pose against Rigify's): worked out from MMD's skeleton
    pose = motion_import.MMDPose(motion)
    worst = 0.0
    for frame in range(1, entry.get("end", 1) + 1, 5):
        turns, heads = pose.at((frame - 1) * vmd_format.VMD_FPS / fps)   # MMD's pose at this scene frame's time
        mmd_dir = (heads["左ひじ"] - heads["左腕"]).normalized()
        scene.frame_set(frame)
        worst = max(worst, math.degrees(mmd_dir.angle(_world_direction(rig, "ORG-upper_arm.L"))))
    check("A4 %s: the upper arm points where MMD's does (rest pose matched) within %.0f deg" % (tag, ARM_MAX_DEG),
          worst <= ARM_MAX_DEG, "%.2f deg" % worst)
    feet = q27.feet_report(source, q27.target_points(rig, 1, entry.get("end", 1)), fps)
    check("A5 %s: soles slide <= %.0f cm where the source plants them" % (tag, SLIDE_MAX_M * 100),
          feet["planted_runs"] > 0 and feet["slide_m"] <= SLIDE_MAX_M, feet)
    face = entry.get("face") or {}
    check("A6 %s: 7 of 8 animated morphs reach the face (謎の顔 has no meaning; 真っ白 never moves)" % tag,
          face.get("animated") == 8 and face.get("mapped") == 7 and face.get("unmapped") == ["謎の顔"], face)
    if face_sliders.is_set_up(rig):
        scene.frame_set(1 + round(10 * fps / vmd_format.VMD_FPS))
        home = face_sliders.owner(rig)
        blink = float(home.get(face_sliders.prop_name("E_Close"), -1.0))
        check("A7 %s: the blink slider follows まばたき (1.0 at VMD frame 10)" % tag, abs(blink - 1.0) < 0.02, blink)
    else:
        check("A7 %s: the face sliders were set up for the face" % tag, False)

    # Camera: the user's own camera stays as it is
    user = bpy.data.objects.new("MyCam", bpy.data.cameras.new("MyCam"))
    scene.collection.objects.link(user)
    user.location = (0.3, -4.0, 1.2)
    user.data.lens = 35.0
    scene.camera = user
    bpy.context.view_layer.update()   # matrix_world follows location only once the view layer is updated
    user_before = (user.matrix_world.copy(), user.data.lens)
    camera, message = motion_import.import_camera(bpy.context, str(CAMERA), rig)
    check("C1 %s: Import VMD Camera makes its own camera and films through it; the user's camera untouched" % tag,
          scene.camera == camera and camera != user and (user.matrix_world.copy(), user.data.lens) == user_before
          and camera.name.startswith(motion_import.CAMERA_NAME), message)
    scale = entry.get("scale")
    place = pose_library._placement(rig)
    worst_m = worst_deg = worst_lens = 0.0
    for vmd_frame, distance, location, rotation, fov in CAMERA_KEYS:
        frame = 1 + vmd_frame * fps / vmd_format.VMD_FPS
        if abs(frame - round(frame)) > 1e-6:
            continue
        scene.frame_set(int(round(frame)))
        x, y, z = location
        target = Vector((x, z, y)) * scale
        turn = Euler((rotation[0], rotation[2], rotation[1]), "YXZ").to_matrix().to_4x4()
        expected = (place @ Matrix.Translation(target) @ turn @ Matrix.Translation((0.0, distance * scale, 0.0))
                    @ Euler((math.radians(90.0), 0.0, 0.0)).to_matrix().to_4x4())
        got = camera.matrix_world
        worst_m = max(worst_m, (got.translation - expected.translation).length)
        worst_deg = max(worst_deg, math.degrees(got.to_quaternion().rotation_difference(
            expected.to_quaternion()).angle))
        worst_lens = max(worst_lens, abs(camera.data.lens - 12.0 / math.tan(math.radians(fov) / 2.0)))
    check("C2 %s: the camera is MMD's (target, YXZ turn, distance, vertical view angle) at the character's scale"
          % tag, worst_m <= CAMERA_M and worst_deg <= CAMERA_DEG and worst_lens <= LENS_MM
          and camera.data.sensor_fit == "VERTICAL", (worst_m, worst_deg, worst_lens))
    cut = 1 + 30.5 * fps / vmd_format.VMD_FPS
    if abs(cut - round(cut)) < 1e-6:
        scene.frame_set(int(round(cut)))
        check("C3 %s: a cut (keys one VMD frame apart) holds, it does not blend" % tag,
              abs(camera.data.lens - 12.0 / math.tan(math.radians(40) / 2.0)) <= LENS_MM, camera.data.lens)
    sampled = list(range(1, entry.get("end", 40) + 1, 7))

    def camera_state():
        out = []
        for frame in sampled:
            scene.frame_set(frame)
            out.append((tuple(round(v, 7) for row in camera.matrix_world for v in row), round(camera.data.lens, 7)))
        return out, camera.data.sensor_fit, camera.data.sensor_height, keyops.fingerprint(camera), \
            keyops.fingerprint(camera.data)
    kept = camera_state()
    note_text = shorts_ready.make_shot_ready(scene, "9:16", "FULL")
    safe = (motion_import.camera_record(camera) or {}).get("safe") or {}
    check("C4 %s: Make Shot Ready films through the VMD camera and never moves it (S1-81), bit for bit" % tag,
          scene.camera == camera and camera_state() == kept and "VMD camera kept" in note_text, note_text)
    check("C5 %s: the safe zone is counted, not fixed (faces and the framing, per sampled frame)" % tag,
          safe.get("sampled", 0) > 0 and safe.get("ratio") == "9:16" and "face_outside" in safe, safe)
    check("C6 %s: the Shot panel calls it the VMD camera; Reframe does not offer to move it" % tag,
          shorts_ready.camera_state(scene) == shorts_ready.VMD
          and not shorts_ready.KYOUSHVI_OT_Reframe.poll(bpy.context))
    if fps == 30:
        render = scene.render
        render.engine = "BLENDER_WORKBENCH"
        render.resolution_x, render.resolution_y, render.resolution_percentage = 54, 96, 100
        render.filepath = str(WORK / "vmd_shot_")
        scene.frame_start, scene.frame_end = 1, 3
        bpy.ops.render.render(animation=True)
        videos = list(WORK.glob("vmd_shot_*.mp4"))
        check("C7 the MP4 render goes through the VMD camera (H.264 video written)",
              scene.camera == camera and render.image_settings.file_format == "FFMPEG" and videos
              and videos[0].stat().st_size > 0, [v.name for v in videos])
        scene.frame_end = entry.get("end", 40)
    removed = motion_import.clear_camera(bpy.context)
    check("C8 %s: Clear VMD Camera removes it and gives the scene the user's camera back, untouched" % tag,
          removed == 1 and scene.camera == user and (user.matrix_world.copy(), user.data.lens) == user_before
          and not any(motion_import.is_vmd_camera(o) for o in bpy.data.objects))

    removed, back = motion_import.what_clear_does(rig)
    cleared = motion_import.clear_motion(bpy.context, rig)
    check("A8 %s: Clear VMD Motion gives the rig back bit for bit (your keys and another feature's)" % tag,
          keyops.fingerprint(rig) == before and motion_import.record(rig) is None
          and cleared.removed == removed and cleared.restored == back and back > 0,
          (cleared, removed, back))
    check("A9 %s: Clear VMD Motion gives back the frame range it lengthened" % tag, scene.frame_end == frame_end,
          (scene.frame_end, frame_end))


class _Layout:
    """Records what a draw function asks for (operators and labels)."""

    def __init__(self, log=None):
        self.log = log if log is not None else []

    def operator(self, idname, **_kw):
        self.log.append(("operator", idname))
        return type("Props", (), {})()

    def label(self, **kw):
        self.log.append(("label", kw.get("text", "")))

    def prop(self, *_args, **_kw):
        self.log.append(("prop", _args[1] if len(_args) > 1 else ""))

    def __getattr__(self, _name):
        return lambda *a, **k: _Layout(self.log)


for fps in (30, 24, 60):
    synthetic(fps)

rig = open_character(30)
jobs.run_sync(motion_import.import_job(bpy.context, rig, str(MOTION), start=1, hair=False))
motion_import.import_camera(bpy.context, str(CAMERA), rig)
layout = _Layout()
motion_import.draw_motion_import(layout, bpy.context)
drawn = {name for kind, name in layout.log if kind == "operator"}
check("P1 the VMD box draws Import / Clear for the motion and the camera",
      drawn >= {"kyoushvi.import_vmd", "kyoushvi.clear_vmd", "kyoushvi.import_vmd_camera",
                "kyoushvi.clear_vmd_camera"}, sorted(drawn))
classes = motion_import._CLASSES
check("P2 every VMD operator is registered, says what happens, and has a label of its own",
      all(cls.is_registered and len(cls.bl_description) > 40 for cls in classes)
      and len({cls.bl_label for cls in classes}) == len(classes), [cls.bl_label for cls in classes])

# ---------------------------------------------------------------- Part 1b: Kyoushvi's camera against MMD Tools
from setup_wizard.utils.optional_addons import find_addon, temporary_addon  # noqa: E402

if q27.DANCE_CAMERA.is_file() and find_addon("mmd_tools"):
    import importlib
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end = 1, 450
    scene.frame_set(1)
    with temporary_addon("mmd_tools") as module:
        importer = importlib.import_module(module + ".core.vmd.importer")
        theirs = bpy.data.objects.new("mmd", bpy.data.cameras.new("mmd"))
        scene.collection.objects.link(theirs)
        importer.VMDImporter(str(q27.DANCE_CAMERA), scale=motion_import.METRES_PER_UNIT, frame_margin=0).assign(theirs)
        frames = list(range(1, 440, 3))
        expected = {}
        for frame in frames:
            scene.frame_set(frame)
            expected[frame] = (theirs.matrix_world.copy(), theirs.data.lens)
    ours, _message = motion_import.import_camera(bpy.context, str(q27.DANCE_CAMERA), None, start=1)
    worst_m = worst_deg = worst_lens = 0.0
    for frame in frames:
        scene.frame_set(frame)
        world, lens = expected[frame]
        worst_m = max(worst_m, (ours.matrix_world.translation - world.translation).length)
        worst_deg = max(worst_deg, math.degrees(ours.matrix_world.to_quaternion().rotation_difference(
            world.to_quaternion()).angle))
        worst_lens = max(worst_lens, abs(ours.data.lens - lens))
    check("R1 NO BATIDÃO Camera.vmd: the same camera as MMD Tools' own import (the upstream path)",
          worst_m <= CAMERA_M and worst_deg <= CAMERA_DEG and worst_lens <= LENS_MM,
          "%.6f m, %.5f deg, %.5f mm over %d frames" % (worst_m, worst_deg, worst_lens, len(frames)))
else:
    note("R1 skipped: NO BATIDÃO's Camera.vmd or MMD Tools is not on this machine")

# ---------------------------------------------------------------- Part 2: real characters
NAMES = ("Changli", "Yvonne", "Elyms", "Laevatain")
if os.environ.get("R27_SKIP_HARNESS") == "1":
    note("Part 2 skipped (R27_SKIP_HARNESS=1)")
elif not (q27.DANCE.is_file() and q27.DANCE_CAMERA.is_file()):
    note("Part 2 skipped: Kyoushvi's NO BATIDÃO files are not on this machine")
elif len(q27.available(NAMES)) < CHARACTERS_MIN:
    note("Part 2 skipped: fewer than %d harness characters under %s" % (CHARACTERS_MIN, q27.RUNS))
else:
    results = []
    for index, name in enumerate(q27.available(NAMES)):
        # The camera on the first character only: Make Shot Ready samples 400 frames twice (about 90 s each), and
        # what it must not do (move the VMD camera) does not depend on the character.
        result = q27.measure_animate(name, q27.DANCE, q27.DANCE_CAMERA if index == 0 else None)
        results.append(result)
        print("METRIC %s" % json.dumps(result, ensure_ascii=False), flush=True)
    slid = [r["character"] for r in results if r["slide_m"] <= SLIDE_MAX_M]
    faced = [r["character"] for r in results if r["face_share"] is not None and r["face_share"] >= FACE_MIN_SHARE]
    check("H1 soles slide <= %.0f cm where NO BATIDÃO plants them on %d characters or more" % (
        SLIDE_MAX_M * 100, CHARACTERS_MIN), len(slid) >= CHARACTERS_MIN,
        {r["character"]: r["slide_m"] for r in results})
    check("H2 >= %.0f %% of NO BATIDÃO's face morphs reach the face on %d characters or more" % (
        FACE_MIN_SHARE * 100, CHARACTERS_MIN), len(faced) >= CHARACTERS_MIN,
        {r["character"]: r["face_share"] for r in results})
    check("H3 Clear VMD Motion gives every character back bit for bit", all(r["clear_exact"] for r in results),
          {r["character"]: r["clear_exact"] for r in results})
    filmed = [r for r in results if "camera" in r]
    check("H4 Make Shot Ready films %s through NO BATIDÃO's VMD camera and leaves it as it is" % (
        filmed[0]["character"] if filmed else "the first character"),
        bool(filmed) and all(r["camera"]["kept"] for r in filmed), {r["character"]: r["camera"]["safe"] for r in filmed})
    for r in results:
        if r["slide_m"] > SLIDE_MAX_M:
            note("%s: soles slide %.1f cm (over %.0f cm; counted, not a failure while %d others meet it)" % (
                r["character"], r["slide_m"] * 100, SLIDE_MAX_M * 100, len(slid)))

print("Q-27 VMD import: %d red of %d checks, %.1f s" % (len(GATE.red()), len(GATE.results),
                                                         time.perf_counter() - STARTED), flush=True)
GATE.finish()
