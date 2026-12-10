# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-06 / PERF-12 verify in a real Blender window: how long the Graph Editor takes to redraw a rig's keys, every-frame
keys against thinned keys.

Spec: docs/kyoushvi/specs/Q-06.md (section 2 and 7). Finding PERF-12 ("Compare Graph Editor redraw time and .blend
size before and after"). Not part of run_all: it needs a window (and the GPU lock of the parallel lanes). The files
are the two that q_06_thin.measure_baked saves (q06_baked_<name>.blend = dense, ..._after.blend = thinned), e.g.
from tests/kyoushvi/q_06_thin_blender.py with Q06_WORK set. By hand, from the checkout (a temporary
BLENDER_USER_CONFIG, so Kyoushvi's preferences are never written):

    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup --window-geometry 0 0 1280 720 `
        --python tools/kyoushvi/qa/q_06_redraw_windowed.py -- <dense.blend> <thinned.blend> [--rig NAME] `
        [--rounds 3] [--samples 30] [--out result.json]

Per file and round (the files alternate so a warming machine favours neither): open it (never saved), turn the
largest 3D view into a Graph Editor that shows every F-curve of the file (not only selected, hidden data included;
the run stops when fewer keys than the rig holds are visible), frame all keys, let it draw a few times (warm-up),
then tag only the Graph Editor for a redraw from a timer, once per pass of Blender's event loop, and time each real
redraw with draw callbacks of the Graph Editor's main region:
  curves_ms  from its PRE_VIEW to its POST_VIEW callback: the keys and curves (Blender draws them in between)
  region_ms  from its PRE_VIEW to its POST_PIXEL callback: the whole region, overlays and text included
  loop_ms    between two POST_PIXEL callbacks: one pass of the event loop with that redraw (what the user feels)
bpy.ops.wm.redraw_timer is not used: run from a timer it measured about 1 microsecond per redraw (it did not draw).
Prints 'MEASURE {json}' per file and round with medians, 'RESULT {json}' with dense/thinned medians and ratios,
'PASS measured <file>' per file, and exits 0 (1 when a file could not be measured).
"""
import json
import os
import statistics
import sys
import time
import traceback

import bpy

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def _option(name, default, kind=str):
    if name in ARGS:
        spot = ARGS.index(name)
        value = ARGS[spot + 1]
        del ARGS[spot:spot + 2]
        return kind(value)
    return default


RIG = _option("--rig", None)
ROUNDS = _option("--rounds", 3, int)
SAMPLES = _option("--samples", 30, int)
OUT = _option("--out", None)
FILES = [os.path.abspath(path) for path in ARGS]
SETTLE = 1.0          # seconds after a file opens or the editor changes before anything is timed
WARM_UP = 5           # redraws not counted (shader compile, first upload of the curve batches)
GIVE_UP = 120.0       # seconds one measurement may take before the file counts as not measured
KINDS = ("curves_ms", "region_ms", "loop_ms")
TIMINGS = {path: {kind: [] for kind in KINDS} for path in FILES}
FACTS = {}
FAILED = []


def _graph():
    window = bpy.context.window_manager.windows[0]
    areas = [a for a in window.screen.areas if a.type == "GRAPH_EDITOR"]
    if not areas:
        areas = [max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)]
        areas[0].type = "GRAPH_EDITOR"
    area = areas[0]
    region = next(r for r in area.regions if r.type == "WINDOW")
    return window, area, region


def _override():
    window, area, region = _graph()
    return bpy.context.temp_override(window=window, area=area, region=region, screen=window.screen)


def _curves(rig):
    data = rig.animation_data
    action, slot = data.action, data.action_slot
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot) if slot is not None else None
            if bag is not None:
                out.extend(bag.fcurves)
    return out


def _rig():
    rigs = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE" and obj.animation_data
            and obj.animation_data.action]
    if RIG:
        rigs = [obj for obj in rigs if obj.name == RIG]
    if not rigs:
        raise RuntimeError("no armature with an action%s" % (" named %r" % RIG if RIG else ""))
    return max(rigs, key=lambda obj: len(_curves(obj)))


class Clock:
    """Timestamps from the Graph Editor's draw callbacks, one record per redraw of its main region."""

    def __init__(self):
        self.frames = []
        self.current = None
        self.handles = []

    def start(self):
        space = bpy.types.SpaceGraphEditor
        self.handles = [space.draw_handler_add(self._mark, (stage,), "WINDOW", stage)
                        for stage in ("PRE_VIEW", "POST_VIEW", "POST_PIXEL")]

    def stop(self):
        for handle in self.handles:
            bpy.types.SpaceGraphEditor.draw_handler_remove(handle, "WINDOW")
        self.handles = []

    def _mark(self, stage):
        now = time.perf_counter()
        if stage == "PRE_VIEW":
            self.current = {"PRE_VIEW": now}
        elif self.current is not None:
            self.current[stage] = now
            if stage == "POST_PIXEL":
                self.frames.append(self.current)
                self.current = None


def _finish():
    result = {}
    measured = [path for path in FILES if TIMINGS[path]["region_ms"]]
    if len(FILES) == 2 and len(measured) == 2:
        dense, thin = FILES
        for kind in KINDS:
            if not (TIMINGS[dense][kind] and TIMINGS[thin][kind]):
                continue
            a, b = statistics.median(TIMINGS[dense][kind]), statistics.median(TIMINGS[thin][kind])
            result[kind] = {"dense": round(a, 3), "thinned": round(b, 3), "ratio": round(a / b, 3) if b else None}
        result["keys"] = {"dense": FACTS[dense]["keys"], "thinned": FACTS[thin]["keys"]}
        print("RESULT %s" % json.dumps(result, sort_keys=True), flush=True)
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump({"files": FACTS, "timings": TIMINGS, "result": result, "failed": FAILED}, handle, indent=1)
    print("Q-06 redraw: %d measured, %d failed" % (len(measured), len(FAILED)), flush=True)
    sys.stdout.flush()
    os._exit(1 if FAILED or not measured else 0)   # no quit dialog for the unsaved file


class Script:
    def __init__(self):
        self.queue = []
        for number in range(ROUNDS):
            self.queue.extend(FILES if number % 2 == 0 else list(reversed(FILES)))
        self.path = None
        self.clock = None
        self.began = 0.0
        self.step = self.open_next

    def __call__(self):
        try:
            return self.step()
        except Exception:
            traceback.print_exc()
            if self.clock is not None:
                self.clock.stop()
            FAILED.append(self.path)
            print("FAIL measured %s" % self.path, flush=True)
            _finish()

    def open_next(self):
        if not self.queue:
            _finish()
        self.path = self.queue.pop(0)
        bpy.ops.wm.open_mainfile(filepath=self.path, load_ui=False)
        self.step = self.prepare
        return SETTLE

    def prepare(self):
        rig = _rig()
        view_layer = bpy.context.view_layer
        for obj in view_layer.objects:
            obj.select_set(False)
        rig.select_set(True)
        view_layer.objects.active = rig
        curves = _curves(rig)
        for curve in curves:
            curve.hide = False
        window, area, region = _graph()
        space = area.spaces.active
        # "Only Show Selected" also hides the curves of unselected bones, and hidden bone collections hide theirs:
        # show everything, then check below that every key of the rig is on screen
        space.dopesheet.show_only_selected = False
        space.dopesheet.show_hidden = True
        with _override():
            bpy.ops.graph.reveal(select=False)
            bpy.ops.graph.view_all()
            visible = list(bpy.context.visible_fcurves)
        keys = sum(len(curve.keyframe_points) for curve in curves)
        shown = sum(len(curve.keyframe_points) for curve in visible)
        if shown < keys:
            raise RuntimeError("the Graph Editor shows %d of the rig's %d keys" % (shown, keys))
        FACTS[self.path] = {"file": os.path.basename(self.path), "rig": rig.name, "curves": len(curves),
                            "keys": keys, "visible_curves": len(visible), "visible_keys": shown,
                            "region": [region.width, region.height]}
        self.clock = Clock()
        self.clock.start()
        self.began = time.perf_counter()
        self.step = self.sample
        return SETTLE

    def sample(self):
        frames = self.clock.frames
        if len(frames) < WARM_UP + SAMPLES:
            if time.perf_counter() - self.began > GIVE_UP:
                raise RuntimeError("the Graph Editor drew %d times in %g s" % (len(frames), GIVE_UP))
            _graph()[1].tag_redraw()
            return 0.0
        self.clock.stop()
        counted = frames[WARM_UP:WARM_UP + SAMPLES]
        timing = TIMINGS[self.path]
        curves = [(f["POST_VIEW"] - f["PRE_VIEW"]) * 1000.0 for f in counted if "POST_VIEW" in f]
        region = [(f["POST_PIXEL"] - f["PRE_VIEW"]) * 1000.0 for f in counted]
        loop = [(b["POST_PIXEL"] - a["POST_PIXEL"]) * 1000.0 for a, b in zip(counted, counted[1:])]
        timing["curves_ms"].append(statistics.median(curves) if curves else 0.0)
        timing["region_ms"].append(statistics.median(region))
        timing["loop_ms"].append(statistics.median(loop))
        facts = dict(FACTS[self.path])
        facts.update({kind: round(timing[kind][-1], 3) for kind in KINDS})
        print("MEASURE %s" % json.dumps(facts, sort_keys=True), flush=True)
        if self.path not in self.queue:
            print("PASS measured %s" % os.path.basename(self.path), flush=True)
        self.clock = None
        self.step = self.open_next
        return 0.1


if not FILES or not all(os.path.isfile(path) for path in FILES):
    print("FAIL q_06_redraw_windowed needs existing .blend files, got %r" % (FILES,), flush=True)
    os._exit(1)
bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)
