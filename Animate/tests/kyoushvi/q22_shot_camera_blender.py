# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-22 Shot camera v2 on the invariants harness's synthetic characters (Rigify Hero and Twin, no game assets).

Spec: docs/kyoushvi/specs/Q-22.md. Findings SETUP-05, PRODUCT-05, PRODUCT-V2. The real-character acceptance
(Changli Walk Forward and Dance, Changli + Jinhsi) is q22_shot_camera_harness_blender.py.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q22_shot_camera_blender.py

Every framing number is what the viewer sees: the evaluated mesh bounding boxes of the characters in the render,
projected through the scene camera of each frame (qa.q22_framing with qa.metrics.camera_view), against
qa.metrics.SHORT_SAFE_ZONE, the platforms' safe zone (not the add-on's own margins).
"""
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q22_shot_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants, q22_framing  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
ALL_FPS = (24, 30, 60)
SECONDS_SAME = 1.0 / 24.0   # seconds: the same time at every fps, within one frame at the slowest rate
SHOT_SECONDS_MAX = 10.0     # F1.3: one click to a scene ready to render in 10 s or less
BPM = 120.0                 # Dance's tempo here: a beat every 0.5 s


def fresh(fps):
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=False))
    scene = ctx.scene
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = BPM
    # This test measures the camera, not the dance: the dance it frames is the plain one from before Q-02c, with
    # no Blend In / Out (Q-02 defaults are 0.5 s each, which shrink both dancers' swing over this 6 s scene and so
    # change the D3 framing ratio). The camera's margins below stay as Q-22 set them.
    scene.ky_bounce_blend_in = scene.ky_bounce_blend_out = 0.0
    scene.ky_shot_format, scene.ky_shot_framing = "9:16", "FULL"
    return ctx


def press(idname, **props):
    ok, text = invariants.press(idname, **props)
    if not ok:
        print("NOTE %s" % text, flush=True)
    return ok, text


def shot(scene, **settings):
    for name, value in settings.items():
        setattr(scene, "ky_shot_" + name, value)
    started = time.perf_counter()
    ok, text = press("kyoushvi.make_shot_ready")
    return ok, time.perf_counter() - started, text


def inside(scene, label, rigs=None):
    numbers = q22_framing.frames_inside(scene, rigs=rigs)
    gate.check("%s: every frame inside the 9:16 safe zone" % label, numbers["share"] == 1.0,
               "%d/%d frames, worst frame %.2f of the corners, outside at %s" % (
                   numbers["inside"], numbers["frames"], numbers["worst"], numbers["outside"]))
    print("METRIC q22 %s %s" % (label.replace(" ", "_"), json.dumps(numbers, sort_keys=True)), flush=True)
    return numbers


def move_record(scene):
    from setup_wizard.kyoushvi import camera_moves
    return camera_moves.current(scene.camera) or {}


def curve_keys(owner, path, index=0):
    from setup_wizard.kyoushvi import keyops
    curve = keyops.find_fcurve(owner, path, index)
    return [] if curve is None else [tuple(point.co) for point in curve.keyframe_points]


def main():
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    from setup_wizard.kyoushvi import camera_moves, keyops, shot_extras
    from setup_wizard.kyoushvi import shorts_ready as shot_module

    # ---- A. one character walking forward (Twin out of the render)
    ctx = fresh(30)
    scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
    twin_meshes = q22_framing.render_meshes(scene, twin)
    before_flags = {mesh.name: mesh.hide_render for mesh in bpy.data.objects if mesh.type == "MESH"}
    scene.ky_shot_cast = "THIS"
    gate.check("A0 In render: This character hides only the other character's meshes from the render",
               all(mesh.hide_render for mesh in twin_meshes)
               and not any(mesh.hide_render for mesh in q22_framing.render_meshes(scene, hero))
               and q22_framing.in_render(scene) == [hero], [m.name for m in twin_meshes])
    scene.ky_walk_mode = "FORWARD"
    ok, _text = press("kyoushvi.make_walk_cycle")
    gate.check("A1 Make Walk (Forward) runs", ok)
    ok, seconds, text = shot(scene, angle="AUTO", move="AUTO", handheld=False, beat_zoom=False)
    gate.check("A2 Make Shot Ready runs in %g s or less" % SHOT_SECONDS_MAX, ok and seconds <= SHOT_SECONDS_MAX,
               "%.2f s: %s" % (seconds, text))
    gate.check("A2 Auto follows a character that walks somewhere", move_record(scene).get("move") == "FOLLOW",
               move_record(scene))
    followed = inside(scene, "A3 walk forward, follow")
    follow_size = q22_framing.subject_height_share(scene)
    shot(scene, move="STILL")
    inside(scene, "A4 walk forward, still camera")
    still_size = q22_framing.subject_height_share(scene)
    gate.check("A5 following keeps the walker bigger in the frame than a still camera that fits the whole path",
               follow_size > still_size * 1.2, "follow %.2f, still %.2f of the frame height" % (follow_size,
                                                                                               still_size))
    gate.check("A5 and the camera has no keys when still", not camera_moves.owns(scene.camera)
               and not keyops.fcurves(scene.camera), keyops.fcurves(scene.camera))
    press("kyoushvi.clear_walk")
    del followed

    # ---- B. dancing, every move
    ok, _text = press("kyoushvi.make_bounce")
    gate.check("B0 Make Dance runs", ok)
    for move, handheld, zoom in (("STILL", False, False), ("PUSH_IN", False, False), ("ORBIT", False, False),
                                 ("FOLLOW", False, False), ("STILL", True, False), ("STILL", False, True),
                                 ("ORBIT", True, True)):
        label = "B1 dance, %s%s%s" % (move.lower().replace("_", "-"), " + handheld" if handheld else "",
                                      " + beat zoom" if zoom else "")
        ok, seconds, text = shot(scene, move=move, handheld=handheld, beat_zoom=zoom)
        gate.check("%s: Make Shot Ready runs" % label, ok, text)
        inside(scene, label)
        if move != "STILL" or handheld or zoom:
            gate.check("%s: the camera's keys are Animate's" % label,
                       shot_module.camera_state(scene) == shot_module.AUTO and camera_moves.owns(scene.camera))
    first, last = scene.frame_start, scene.frame_end
    shot(scene, move="PUSH_IN", handheld=False, beat_zoom=False)
    keys = curve_keys(scene.camera, "location", 1)
    gate.check("B2 push-in: two editable keys per axis, at the first and last frame",
               len(keys) == 2 and keys[0][0] == first and keys[1][0] == last, keys)
    forward = scene.camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    start_pos = Vector([curve_keys(scene.camera, "location", i)[0][1] for i in range(3)])
    end_pos = Vector([curve_keys(scene.camera, "location", i)[-1][1] for i in range(3)])
    gate.check("B2 push-in: the camera comes closer along its view", (end_pos - start_pos).dot(forward) > 0.05,
               "%.3f m" % (end_pos - start_pos).dot(forward))
    shot(scene, move="ORBIT")
    turn = [math.degrees(v) for _f, v in curve_keys(scene.camera, "rotation_euler", 2)]
    gate.check("B3 orbit: the camera turns around the characters (15 degrees or more over the shot)",
               turn and max(turn) - min(turn) >= 15.0, "%.1f degrees" % ((max(turn) - min(turn)) if turn else 0.0))
    seconds_per_key = (last - first) / max(1, len(turn) - 1) / scene.render.fps
    gate.check("B3 orbit: sparse keys (at most about two a second)", 0.4 <= seconds_per_key, "%.2f s per key"
               % seconds_per_key)

    # ownership: a key the user moves makes the camera theirs, and Animate leaves its keys alone
    location_curve = keyops.find_fcurve(scene.camera, "location", 0)
    location_curve.keyframe_points[1].co.y += 0.2
    location_curve.update()
    edited = keyops.fingerprint(scene.camera)
    gate.check("B4 a key the user moved makes the camera theirs (Keyed)",
               shot_module.camera_state(scene) == shot_module.KEYED and not camera_moves.owns(scene.camera))
    shot(scene, move="FOLLOW")
    gate.check("B4 Make Shot Ready then leaves the user's camera keys exactly as they are",
               keyops.fingerprint(scene.camera) == edited)
    scene.camera.animation_data.action = None
    scene.ky_shot_move = "STILL"
    gate.check("B4 once its keys are gone, Reframe gives the camera back to Animate",
               bpy.ops.kyoushvi.reframe_shot() == {"FINISHED"} and shot_module.camera_state(scene) == shot_module.AUTO,
               shot_module.camera_state(scene))

    # ---- C. angles
    shot(scene, move="STILL", angle="HERO")
    matrix = scene.camera.matrix_world
    low, high = q22_framing_box(scene)
    gate.check("C1 Hero: the camera stands below the characters' middle and looks up",
               matrix.translation.z < (low.z + high.z) / 2.0
               and (matrix.to_3x3() @ Vector((0.0, 0.0, -1.0))).z > 0.05, tuple(matrix.translation))
    shot(scene, angle="LOW34")
    forward = scene.camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    side = math.degrees(math.atan2(-forward.x, forward.y))
    gate.check("C2 Low 3/4: the camera is turned 30 degrees or more from the front", abs(side) >= 30.0,
               "%.1f degrees" % side)
    inside(scene, "C2 dance, Low 3/4")
    shot(scene, angle="FLAT")
    forward = scene.camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    gate.check("C3 Flat: the level front view", (forward - Vector((0.0, 1.0, 0.0))).length < 1e-5, tuple(forward))
    for framing in ("HALF", "FACE"):
        scene.ky_shot_angle = "AUTO"
        ok, _s, text = shot(scene, framing=framing)
        gate.check("C4 %s with its Auto angle: Make Shot Ready runs" % framing, ok, text)
    scene.ky_shot_framing = "FULL"

    # ---- D. two characters
    scene.ky_shot_cast = "ALL"
    after_flags = {mesh.name: mesh.hide_render for mesh in bpy.data.objects if mesh.type == "MESH"}
    gate.check("D0 In render: All shows exactly the meshes This character hid (the render flags are as before)",
               after_flags == before_flags, {k: v for k, v in after_flags.items() if before_flags.get(k) != v})
    for obj in [twin] + [m for m in twin_meshes if m.parent is None]:
        obj.location.x = hero.location.x
    bpy.context.view_layer.update()
    gate.check("D1 precondition: the two characters stand inside each other",
               q22_framing.boxes_intersect(scene, hero, twin))
    message = shot_extras.place_beside(scene, twin)
    gate.check("D1 place_beside moves the new character next to the other one",
               bool(message) and not q22_framing.boxes_intersect(scene, hero, twin), message)
    gate.check("D1 and a second call leaves it where it is", shot_extras.place_beside(scene, twin) == "")
    scene.ky_character = twin
    press("kyoushvi.make_bounce")
    scene.ky_character = hero
    ok, seconds, text = shot(scene, angle="AUTO", move="AUTO", handheld=False, beat_zoom=False)
    gate.check("D2 two characters: Make Shot Ready frames both", ok and "2 characters" in text, text)
    inside(scene, "D2 two characters dancing", rigs=[hero, twin])
    solo_size = None
    scene.ky_shot_cast = "THIS"
    inside(scene, "D3 In render This character: the picked one", rigs=[hero])
    solo_size = q22_framing.subject_height_share(scene, rigs=[hero])
    scene.ky_shot_cast = "ALL"
    both_size = q22_framing.subject_height_share(scene, rigs=[hero])
    gate.check("D3 This character: the shot is framed on it alone (it is bigger than with both)",
               solo_size > both_size * 1.1, "%.2f alone, %.2f with both" % (solo_size, both_size))

    # ---- E. the same move in seconds at 24, 30 and 60 fps (D-6)
    timings = {}
    for fps in ALL_FPS:
        ctx = fresh(fps)
        scene = ctx.scene
        scene.ky_shot_cast = "THIS"
        press("kyoushvi.make_bounce")
        shot(scene, move="ORBIT", handheld=True, beat_zoom=True, angle="AUTO")
        inside(scene, "E1 dance at %d fps, orbit + handheld + beat zoom" % fps)
        orbit = [(f - scene.frame_start) / fps for f, _v in curve_keys(scene.camera, "rotation_euler", 2)]
        lens = curve_keys(scene.camera.data, "lens")
        base = min(v for _f, v in lens)
        peaks = [(f - scene.frame_start) / fps for f, v in lens if v > base * 1.01]
        noise = [m.scale / fps for c in keyops.fcurves(scene.camera) for m in c.modifiers if m.type == "NOISE"]
        timings[fps] = (orbit, peaks, noise)
    reference = timings[30]
    for fps in (24, 60):
        orbit, peaks, noise = timings[fps]
        gate.check("E2 orbit keys at the same seconds at %d fps as at 30" % fps,
                   len(orbit) == len(reference[0]) and all(abs(a - b) <= SECONDS_SAME + 1e-6
                                                           for a, b in zip(orbit, reference[0])),
                   (orbit[:4], reference[0][:4]))
        gate.check("E2 beat zoom peaks at the same seconds at %d fps as at 30" % fps,
                   len(peaks) == len(reference[1]) and all(abs(a - b) <= SECONDS_SAME + 1e-6
                                                           for a, b in zip(peaks, reference[1])),
                   (peaks[:4], reference[1][:4]))
        gate.check("E2 handheld wobble as slow in seconds at %d fps as at 30" % fps,
                   noise and all(abs(a - reference[2][0]) < 1e-6 for a in noise), (noise[:2], reference[2][:1]))
    beat = 60.0 / BPM
    gaps = [b - a for a, b in zip(reference[1], reference[1][1:])]
    gate.check("E3 beat zoom punches on the beat (one every %.2f s at %g BPM)" % (beat, BPM),
               gaps and all(abs(gap - beat) <= 1.0 / 30 + 1e-6 for gap in gaps), gaps[:6])


def q22_framing_box(scene):
    corners = q22_framing.mesh_corners(scene, q22_framing.in_render(scene))
    low = Vector([min(c[i] for c in corners) for i in range(3)])
    high = Vector([max(c[i] for c in corners) for i in range(3)])
    return low, high


invariants.enable_addon()
main()
gate.finish()
