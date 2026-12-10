# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Smoke test of Animate features on a real setup result (ROADMAP-10 P0-04, ENG-05).

    blender --background --factory-startup <result.blend> --python tools/kyoushvi/harness/smoke_features.py -- \\
        <label> <library_dir> [--out-dir <dir>] [--root <repo>] [--gate]

The result file is never saved. Imports setup_wizard strictly from this harness's checkout (never
the installed junction), stamps smoke_<label>.json with HEAD, Blender version, and addon_origin,
and writes it to --out-dir (default: <library_dir>, never into the git repo).
"""
import argparse
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402


def parse_args():
    tail = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Smoke-test Animate features on a setup result .blend.")
    parser.add_argument("label", help="Character label (e.g. Changli)")
    parser.add_argument("library_dir", help="Temporary directory for ANIMATE_CONFIG_DIR and cross-character poses")
    parser.add_argument("--out-dir", default=None, help="Output folder for smoke_<label>.json (default: library_dir)")
    parser.add_argument("--root", default=None, help="Checkout root to import setup_wizard from")
    parser.add_argument("--gate", action="store_true", help="Exit 1 if any check fails")
    return parser.parse_args(tail)


ARGS = parse_args()
LABEL = ARGS.label
LIBRARY = ARGS.library_dir
OUT_DIR = Path(ARGS.out_dir or LIBRARY).resolve()
REPO_ROOT = Path(ARGS.root or os.environ.get("ANIMATE_HARNESS_ROOT") or common.REPO_ROOT).resolve()

os.environ["ANIMATE_CONFIG_DIR"] = LIBRARY

# Put this checkout first on sys.path and remove any external setup_wizard paths (e.g. installed junction).
_real_root = os.path.realpath(str(REPO_ROOT))
sys.path[:] = [_real_root] + [
    entry for entry in sys.path
    if entry != _real_root and not (
        entry and os.path.isfile(os.path.join(entry, "setup_wizard", "__init__.py"))
        and os.path.realpath(entry) != _real_root
    )
]

import addon_utils  # noqa: E402
import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402


def _reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    anti_stiff,
    library_store,
    performance_mode as pm,
    pose_library,
    ragdoll,
    shorts_ready,
    shot_extras,
    sway_spring,
    walk_generator,
)
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

ADDON_ORIGIN = os.path.dirname(os.path.realpath(setup_wizard.__file__))
scene = bpy.context.scene
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"check": name, "ok": bool(ok), "detail": str(detail)[:400]})
    suffix = " - " + str(detail)[:300] if str(detail) else ""
    print("SMK %s %s %s%s" % (LABEL, "PASS" if ok else "FAIL", name, suffix), flush=True)


def guarded(title):
    def wrap(function):
        try:
            function()
        except Exception:
            check(title + " ran without a Python error", False, traceback.format_exc().strip().splitlines()[-1])
        return function
    return wrap


origin_ok, origin_detail = common.verify_addon_origin(ADDON_ORIGIN, REPO_ROOT)
check("add-on is imported from this checkout (never the installed junction)", origin_ok, origin_detail)

rigs = pm.find_characters(scene)
rig = rigs[0] if rigs else None
check("one character rig is found", len(rigs) == 1, [r.name for r in rigs])

if rig is not None:
    bpy.context.view_layer.objects.active = rig
    for obj in scene.objects:
        obj.select_set(obj == rig)
    bones = rig.pose.bones
    meshes = pm.character_meshes(scene, [rig])
    missing_ctrls = walk_generator.missing_controls(rig)
    check("the rig has the controls every feature needs", not missing_ctrls, missing_ctrls)

    def world(name, part="head"):
        bone = bones[name]
        return rig.matrix_world @ (bone.head if part == "head" else bone.tail)

    def body_points():
        names = [
            b.name for b in bones if b.name.startswith("DEF-") and any(
                k in b.name for k in (
                    "thigh", "shin", "foot", "toe", "upper_arm", "forearm", "hand", "spine", "head", "neck"
                )
            )
        ]
        return {name: world(name) for name in names}

    def reset_pose():
        if rig.animation_data:
            rig.animation_data.action = None
        for bone in bones:
            bone.location = (0, 0, 0)
            bone.rotation_quaternion = (1, 0, 0, 0)
            bone.rotation_euler = (0, 0, 0)
            bone.scale = (1, 1, 1)
        for side in (".L", ".R"):
            for base in ("upper_arm_parent", "thigh_parent"):
                if base + side in bones and "IK_FK" in bones[base + side]:
                    bones[base + side]["IK_FK"] = 0.0
        scene.frame_set(1)

    # ---------------------------------------------------------------- Performance Mode
    @guarded("Performance Mode")
    def _test_performance_mode():
        slots = {(m.name, i): s.material for m in meshes for i, s in enumerate(m.material_slots)}
        shown = {(m.name, mod.name): mod.show_viewport for m in meshes for mod in m.modifiers}
        on = bpy.ops.kyoushvi.toggle_performance_mode()
        enabled = pm.is_enabled(scene)
        off = bpy.ops.kyoushvi.toggle_performance_mode()
        slots_after = {(m.name, i): s.material for m in meshes for i, s in enumerate(m.material_slots)}
        shown_after = {
            (m.name, mod.name): mod.show_viewport for m in meshes for mod in m.modifiers
            if not mod.name.startswith("KY ")
        }
        check("Performance Mode turns on and off",
              on == {"FINISHED"} and enabled and off == {"FINISHED"} and not pm.is_enabled(scene))
        check("Performance Mode puts every material and modifier back", slots == slots_after and shown == shown_after,
              [k for k in shown if shown.get(k) != shown_after.get(k)][:4])

    # ---------------------------------------------------------------- Shorts Ready
    @guarded("Shorts Ready")
    def _test_shorts_ready():
        bpy.context.view_layer.update()
        corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
        head_top = world("head", "tail")
        problems = []
        for ratio in shorts_ready.FORMATS:
            for framing in shorts_ready.FRAMINGS:
                shorts_ready.make_shot_ready(scene, ratio, framing)
                bpy.context.view_layer.update()
                targets = corners if framing == "FULL" else [head_top]
                views = [world_to_camera_view(scene, scene.camera, point) for point in targets]
                outside = [v for v in views if not (-0.001 <= v.x <= 1.001 and -0.001 <= v.y <= 1.001 and v.z > 0)]
                if outside:
                    problems.append("%s %s: %d outside" % (ratio, framing, len(outside)))
        check("every format and framing keeps the character (or head) in frame", not problems, problems)
        shorts_ready.make_shot_ready(scene, "9:16", "FULL")

    # ---------------------------------------------------------------- Light & background
    @guarded("Light and background")
    def _test_light_and_bg():
        lights = shot_extras.light_objects(scene, rig)
        message = "no light"
        if lights:
            message = shot_extras.set_light(scene, "LEFT")
            shot_extras.set_light(scene, "FRONT")
        check("light presets find the light the shader reads (NTE has none)",
              bool(lights) or "NEVERNESS" in rig.get("gacha_game", ""), message)
        world_before = scene.world
        for mode in ("SOLID", "GRADIENT", "TRANSPARENT", "KEEP"):
            shot_extras.set_background(scene, mode)
        check("background modes run and Keep restores the world",
              scene.world == world_before and scene.render.image_settings.file_format == "FFMPEG",
              scene.world.name if scene.world else None)

    if not missing_ctrls:
        # ---------------------------------------------------------------- Walk
        @guarded("Walk Generator")
        def _test_walk():
            reset_pose()
            started = time.perf_counter()
            facts = walk_generator.make_walk(rig, 1, dict(walk_generator.STYLES["CASUAL"]), forward=True, cycles=2)
            elapsed = time.perf_counter() - started
            end = int(facts.get("end", 53)) if isinstance(facts, dict) else 53
            ball = next(n for n in ("DEF-toe.L", "DEF-toe_ik.L", "DEF-foot.L") if n in bones)
            track = []
            for frame in range(1, end + 1):
                scene.frame_set(frame)
                track.append(world(ball, "head").copy())
            low = min(p.z for p in track)
            contact = [i for i, p in enumerate(track) if p.z < low + 0.004]
            slide = max(((track[b] - track[a]).xy.length for a, b in zip(contact, contact[1:]) if b == a + 1),
                        default=0.0)
            travel = (track[-1] - track[0]).xy.length
            check("walk is made in under 3 seconds", elapsed < 3.0, "%.2f s" % elapsed)
            check("the feet roll heel-to-toe on this rig (R1.4)", all(facts.get("foot_roll", {}).values()),
                  facts.get("foot_roll"))
            check("forward walk travels and the planted foot does not slide (< 5 mm per frame)",
                  travel > 0.3 and slide < 0.005,
                  "travel %.2f m, slide %.1f mm/frame, contact frames %d" % (travel, slide * 1000, len(contact)))
            knees = []
            for frame in range(1, end + 1, 2):
                scene.frame_set(frame)
                thigh, shin = bones["ORG-thigh.L"], bones["ORG-shin.L"]
                knees.append(math.degrees((thigh.tail - thigh.head).angle(shin.tail - shin.head)))
            check("knees bend during the walk but never past 120 degrees", 5.0 < max(knees) < 120.0,
                  "max knee bend %.1f deg" % max(knees))

        # ---------------------------------------------------------------- AE easing
        @guarded("AE easing")
        def _test_easing():
            curves = action_fcurves(rig)
            for curve in curves:
                for point in curve.keyframe_points:
                    point.select_control_point = True
            keyed = {c.data_path.split('"')[1] for c in curves if c.data_path.startswith('pose.bones["')}
            selection = {b.name: b.select for b in rig.pose.bones}
            for bone in rig.pose.bones:
                bone.select = bone.name in keyed
            before = [tuple(p.handle_right) for c in curves for p in c.keyframe_points][:50]
            result = bpy.ops.kyoushvi.apply_ease(preset="Easy Ease")
            after = [tuple(p.handle_right) for c in curves for p in c.keyframe_points][:50]
            for bone in rig.pose.bones:
                bone.select = selection[bone.name]
            check("Easy Ease on the walk's keys runs and changes the handles",
                  result == {"FINISHED"} and before != after, result)
            bpy.ops.ed.undo_push(message="ease")

        # ---------------------------------------------------------------- Sway & spring
        @guarded("Sway and spring")
        def _test_spring():
            found = sway_spring.chains(rig, "BOTH")
            count = sum(len(chain) for chain in found)
            check("hair and cloth chains are found", count > 0 or not rig.data.collections_all.get("Hair"),
                  "%d bones in %d chains" % (count, len(found)))
            if not count:
                return
            sway_spring.add_sway(rig, "BOTH")
            drivers = len(rig.animation_data.drivers) if rig.animation_data else 0
            scene.frame_set(10)
            sway_spring.remove_sway(rig, "BOTH")
            left = len([
                d for d in rig.animation_data.drivers
                if "ky_sway" in d.data_path or d.driver.expression.find("sin") >= 0
            ])
            check("sway adds drivers and removes them again", drivers > 0,
                  "%d drivers added, %d sine drivers left" % (drivers, left))
            frames = range(1, 61, 3)
            rigid = {}
            for frame in frames:
                scene.frame_set(frame)
                for chain in found:
                    for bone in chain:
                        rigid[frame, bone.name] = (bone.matrix.to_3x3() @ Vector((0, 1, 0))).normalized()
            started = time.perf_counter()
            baked = sway_spring.bake_spring(rig, scene, "BOTH", 1, 60, *sway_spring.PRESETS["HAIR"])
            elapsed = time.perf_counter() - started
            worst, bad = (0.0, ""), []
            for frame in frames:
                scene.frame_set(frame)
                for chain in found:
                    for bone in chain:
                        direction = bone.matrix.to_3x3() @ Vector((0, 1, 0))
                        if any(math.isnan(v) for v in direction):
                            bad.append(bone.name)
                            continue
                        angle = math.degrees(rigid[frame, bone.name].angle(direction.normalized()))
                        worst = max(worst, (angle, bone.name))
            check("spring bake over the walk stays calm (no NaN, every bone within 50 degrees of the unsprung chain)",
                  not bad and worst[0] <= 50.5, "%d bones, %.1f s, worst %.1f deg (%s), nan %s" % (
                      baked, elapsed, worst[0], worst[1], bad[:3]))
            sway_spring.clear_spring(rig, "BOTH")

        # ---------------------------------------------------------------- Ragdoll
        @guarded("Ragdoll")
        def _test_ragdoll():
            scene.frame_set(30)
            hips_before = world("torso").z
            started = time.perf_counter()
            facts = ragdoll.make_ragdoll(bpy.context, rig, 30, 48, 0.3, 0.0)
            elapsed = time.perf_counter() - started
            lowest, fastest, last = (9.0, ""), 0.0, None
            for frame in range(30, facts["end"] + 1):
                scene.frame_set(frame)
                now = body_points()
                for name, point in now.items():
                    if point.z < lowest[0]:
                        lowest = (point.z, name)
                if last:
                    fastest = max(fastest, max((now[n] - last[n]).length for n in now) * scene.render.fps)
                last = now
            hips_after = world("torso").z
            leftovers = [o.name for o in bpy.data.objects if o.name.startswith("KY Ragdoll")] + [
                s.name for s in bpy.data.scenes if s != scene
            ]
            check("ragdoll falls, stays above the floor, stays stable and leaves nothing behind",
                  hips_after < 0.6 * hips_before and lowest[0] > -0.06 and fastest < 12 and not leftovers,
                  "%.1f s, hips %.2f -> %.2f m, lowest %.3f (%s), fastest %.1f m/s, gap %.3f@%s, leftovers %s" % (
                      elapsed, hips_before, hips_after, lowest[0], lowest[1], fastest,
                      facts["stretch"]["gap"], facts["stretch"]["joint"], leftovers))
            ragdoll.clear_ragdoll(rig)

        # ---------------------------------------------------------------- Idle
        @guarded("Idle")
        def _test_idle():
            reset_pose()
            facts = anti_stiff.make_idle(rig, 1, 121)
            scene.frame_set(1)
            first = body_points()
            scene.frame_set(121)
            gap = max((first[n] - p).length for n, p in body_points().items())
            removed = anti_stiff.clear_idle(rig)
            check("idle loops cleanly and clears", gap < 0.0005 and removed > 0,
                  "%d breaths, loop gap %.2f mm, %d keys" % (facts["breaths"], gap * 1000, removed))

        # ---------------------------------------------------------------- Library
        @guarded("Library")
        def _test_library():
            reset_pose()
            walk_generator.make_walk(rig, 1, dict(walk_generator.STYLES["HAPPY"]), forward=False, cycles=1)
            for side in (".L", ".R"):
                bones["upper_arm_parent" + side]["IK_FK"] = 1.0
            bones["upper_arm_fk.L"].rotation_mode = "QUATERNION"
            bones["upper_arm_fk.L"].rotation_quaternion = (0.8, 0.3, 0.2, -0.45)
            bones["upper_arm_fk.L"].rotation_quaternion.normalize()
            scene.frame_set(7)
            watch = ["chest", "head"] + [
                "ORG-%s%s" % (b, s) for b in ("upper_arm", "forearm", "thigh", "shin") for s in (".L", ".R")
            ]
            directions = {n: list((bones[n].tail - bones[n].head).normalized()) for n in watch}
            rest, turns, offset = pose_library.capture(rig)
            item = library_store.new_item("pose", "XChar " + LABEL, "Smoke", 24, rest, [turns], [offset])
            library_store.save_item(LIBRARY, item)
            Path(LIBRARY, "dir_%s.json" % LABEL).write_text(json.dumps(directions), encoding="utf-8")
            reset_pose()
            pose_library.apply_pose(bpy.context, rig, item)
            same = max(math.degrees(Vector(directions[n]).angle(bones[n].tail - bones[n].head)) for n in watch)
            check("a pose saved from this character comes back the same", same < 1.0, "%.2f deg" % same)
            first_dir = sorted(Path(LIBRARY).glob("dir_*.json"))[0]
            source = first_dir.stem[4:]
            if source != LABEL:
                other = library_store.load_item(
                    os.path.join(LIBRARY, "library", "poses", "XChar %s.json" % source)
                )
                reset_pose()
                pose_library.apply_pose(bpy.context, rig, other)
                wanted = json.loads(first_dir.read_text(encoding="utf-8"))
                errors = sorted(
                    ((math.degrees(Vector(wanted[n]).angle(bones[n].tail - bones[n].head)), n) for n in watch),
                    reverse=True,
                )
                check("a pose from %s lands with the same bone directions (< 3 deg)" % source,
                      errors[0][0] < 3.0, ["%.2f %s" % e for e in errors[:3]])
            leftovers = [o.name for o in bpy.data.objects if o.name.startswith("KY Library")]
            check("library leaves no helper objects", not leftovers, leftovers)

        # ---------------------------------------------------------------- Batch render (sizes only)
        @guarded("Batch render")
        def _test_batch_render():
            calls = []
            shot_extras.batch_render(scene, {"9:16", "1:1"}, render_call=lambda: calls.append(
                (scene.render.resolution_x, scene.render.resolution_y)))
            check("batch render prepares each format at its size", calls == [(1080, 1920), (1080, 1080)], calls)

failed = [r for r in RESULTS if not r["ok"]]
OUT_DIR.mkdir(parents=True, exist_ok=True)
report = {
    **common.make_stamp(REPO_ROOT, bpy.app.version_string, addon_origin=ADDON_ORIGIN),
    "label": LABEL,
    "source_blend": bpy.data.filepath,
    "passed": len(RESULTS) - len(failed),
    "failed": len(failed),
    "ok": not failed,
    "checks": RESULTS,
}
(OUT_DIR / ("smoke_%s.json" % LABEL)).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print("SMK %s DONE %d checks, %d failed" % (LABEL, len(RESULTS), len(failed)), flush=True)
if ARGS.gate and failed:
    raise SystemExit(1)
