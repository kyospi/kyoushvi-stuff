# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-03 measurement on the harness characters: what bake.stepping keeps, and what a frame costs.

Spec: docs/kyoushvi/specs/S1-03.md (section 2). Not part of run_all: a manual measurement that opens the harness
result files read-only (they are never saved) and keys the rig's root bone in memory so every frame changes.

    blender --background --factory-startup --python tests/kyoushvi/s1_03_measure_characters.py -- [result.blend ...]
    blender ... --python tests/kyoushvi/s1_03_measure_characters.py -- --pair A_result.blend B_result.blend

Without arguments it measures every *_result.blend under KYOUSHVI_TEST_RUNS (default E:/Keshii/Dev/test-runs).
Per character it prints the geometry stepping kept visible, ms per frame with every mesh shown, with only the
character's own meshes hidden (what the features did before), and inside bake.stepping, and whether the rig's bones
are bit-identical with and without stepping. --pair appends B's visible objects into A's scene (in memory) and keys
both rigs: Copy Motion's case, where hiding only A's meshes still evaluated B every frame (audit PERF-V1).
"""
import glob
import json
import os
import sys
import time
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
addon_utils.enable("setup_wizard", default_set=True)
from setup_wizard.kyoushvi import bake  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

FRAMES = 48


ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def files():
    if ARGS:
        return ARGS
    root = os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs")
    return sorted(glob.glob(os.path.join(root, "**", "*_result.blend"), recursive=True))


def animate(rig):
    """Key the first root bone in memory, so each frame moves the whole character."""
    root = next(bone for bone in rig.pose.bones if bone.parent is None)
    for frame, offset in ((1, (0.0, 0.0, 0.0)), (FRAMES, (0.3, 0.2, 0.1))):
        root.location = offset
        root.keyframe_insert("location", frame=frame)
    return root.name


def per_frame(scene, rig, frames):
    started = time.perf_counter()
    poses = []
    for frame in frames:
        scene.frame_set(frame)
        poses.append(tuple(tuple(v for column in bone.matrix for v in column) for bone in rig.pose.bones))
    return (time.perf_counter() - started) / len(frames) * 1000.0, poses


def own_meshes_hidden(scene, rig):
    hidden = [obj for obj in pm.character_meshes(scene, [rig]) if not obj.hide_viewport]
    for obj in hidden:
        obj.hide_viewport = True
    return hidden


def append_visible(path):
    """B's objects that B's own view layer shows, appended and linked into this scene (WGTs and excluded
    collections of B stay out, as in B)."""
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    return [obj.name for obj in bpy.context.scene.objects if obj.visible_get()]


def measure(path, pair=None):
    names = append_visible(pair) if pair else []
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    scene = bpy.context.scene
    rigs = pm.find_characters(scene)
    if not rigs:
        return {"file": path, "error": "no character rig"}
    rig = rigs[0]
    if names:
        with bpy.data.libraries.load(pair, link=False) as (_found, loaded):
            loaded.objects = names
        holder = bpy.data.collections.new("S1-03 pair")
        scene.collection.children.link(holder)
        for obj in loaded.objects:
            holder.objects.link(obj)
        others = [r for r in pm.find_characters(scene) if r != rig]
        for other in others:
            animate(other)
    animate(rig)
    frames = list(range(1, FRAMES + 1))
    per_frame(scene, rig, frames[:4])   # warm up
    shown, poses_shown = per_frame(scene, rig, frames)
    hidden = own_meshes_hidden(scene, rig)
    old, _poses = per_frame(scene, rig, frames)
    for obj in hidden:
        obj.hide_viewport = False
    with bake.stepping(scene, [rig]) as state:
        stepped, poses_stepped = per_frame(scene, rig, frames)
    geometry = [o for o in scene.objects if o.type in bake.GEOMETRY_TYPES]
    return {"file": os.path.basename(path), "pair": os.path.basename(pair) if pair else None,
            "rig": rig.name, "bones": len(rig.pose.bones),
            "geometry": len(geometry), "hidden": len(state.hidden), "kept": sorted(o.name for o in state.kept),
            "locked": sorted(o.name for o in state.locked), "ms_all_shown": round(shown, 2),
            "ms_own_meshes_hidden": round(old, 2), "ms_stepping": round(stepped, 2),
            "bones_identical": poses_shown == poses_stepped}


results = []
jobs_to_run = [(ARGS[1], ARGS[2])] if ARGS[:1] == ["--pair"] else [(blend, None) for blend in files()]
for blend, pair in jobs_to_run:
    try:
        results.append(measure(blend, pair))
    except Exception as error:  # noqa: BLE001 - one broken file must not hide the others' numbers
        results.append({"file": blend, "error": "%s: %s" % (type(error).__name__, error)})
    print("MEASURE " + json.dumps(results[-1]), flush=True)
