# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-05 Batch render queue: INVOKE chain via render_complete / render_cancel, status text, one-Esc cancel.

Spec: docs/kyoushvi/specs/X-05.md. Findings: PERF-V3, SETUP-14 (docs/kyoushvi/AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/x_05_batch_render_blender.py
"""
import math
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x05_batch_"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity  # noqa: E402
from setup_wizard.kyoushvi import shot_extras as extras  # noqa: E402
from setup_wizard.kyoushvi import shorts_ready as shot  # noqa: E402

check("X05-0 the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)

# ---- synthetic character + 450-frame scene (15 s @ 30 fps) ----
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
mesh = bpy.data.meshes.new("Hero")
corners = [(x, y, z) for x in (-0.3, 0.3) for y in (-0.15, 0.15) for z in (0.0, 1.6)]
mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
body = bpy.data.objects.new("Hero", mesh)
scene.collection.objects.link(body)
body.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()

scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end = 1, 450
scene.ky_shot_format = "16:9"
scene.ky_shot_fast = True
shot.make_shot_ready(scene, "16:9", "FULL", fast=True)
# Move camera by hand so S1-81 user-camera preservation is tested across the queued batch too.
scene.camera.location.x += 0.25
scene.camera.rotation_euler.z += math.radians(7.0)
bpy.context.view_layer.update()
user_cam_matrix = scene.camera.matrix_world.copy()
blend_path = WORK / "x05_test.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))


def handlers_of(name):
    return [h for h in getattr(bpy.app.handlers, name) if getattr(h, "__module__", "") == extras.__name__]


# ---- 1. API & handlers exist (PERF-V3, SETUP-14) ----
has_api = all(hasattr(extras, attr) for attr in (
    "start_batch_render", "batch_active", "batch_status", "batch_status_text",
    "cancel_batch", "KYOUSHVI_OT_CancelBatchRender",
))
check("X05-1 queue API and Cancel Batch operator exist (PERF-V3, SETUP-14)", has_api)
if not has_api:
    print("X-05 FAILED: queue API missing (red baseline before implementation)", flush=True)
    sys.exit(1)

check("X05-2 render_complete, render_cancel and load_post handlers are registered (PERF-V3)",
      bool(handlers_of("render_complete")) and bool(handlers_of("render_cancel")) and bool(handlers_of("load_post")),
      (len(handlers_of("render_complete")), len(handlers_of("render_cancel")), len(handlers_of("load_post"))))
check("X05-2b BatchRender operator defines invoke() for non-blocking GUI renders (PERF-V3)",
      callable(getattr(extras.KYOUSHVI_OT_BatchRender, "invoke", None))
      and "busy until all" not in extras.KYOUSHVI_OT_BatchRender.bl_description.lower(),
      extras.KYOUSHVI_OT_BatchRender.bl_description)
check("X05-2c status text shows 'Format 2 of 4' wording (PERF-V3)",
      "Format 2 of 4" in extras.batch_status_text(1, 4, "4:5"),
      extras.batch_status_text(1, 4, "4:5"))


def run_queued(formats, cancel_on_index=None, return_cancelled_on=None, cancel_via_button_on=None):
    """Drive the real handler chain synchronously in headless mode with a deterministic scheduler."""
    scheduled = []
    statuses = []
    started = []

    def schedule(cb):
        scheduled.append(cb)

    def set_status(text):
        statuses.append(text)

    def render_call():
        st = extras.batch_status()
        idx = st["index"]
        ratio = st["format"]
        out_path = Path(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start)))
        started.append((idx, ratio, scene.render.resolution_x, scene.render.resolution_y, out_path))
        if return_cancelled_on == idx:
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    activity.clear()
    extras.start_batch_render(scene, formats, render_call=render_call, schedule_next=schedule, status_setter=set_status)

    guard = 0
    while extras.batch_active() and guard < 20:
        guard += 1
        st = extras.batch_status()
        idx = st["index"]
        out_path = Path(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start)))
        if cancel_on_index == idx:
            # Simulate user pressing Esc in the render window during this format.
            for h in handlers_of("render_cancel"):
                h(scene)
        else:
            # Simulate Blender finishing the render and writing the output file.
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"FAKE_MP4_%d_%s" % (idx, st["format"].encode()))
            if cancel_via_button_on == idx:
                extras.cancel_batch()
            for h in handlers_of("render_complete"):
                h(scene)
        while scheduled:
            cb = scheduled.pop(0)
            cb()

    return started, statuses, [e["text"] for e in activity.history()]


# ---- 2. Happy path: 3 formats x 450 frames (PERF-V3) ----
started, statuses, log_lines = run_queued({"1:1", "9:16", "4:5"})
check("X05-3 all 3 formats run in panel order (9:16, 4:5, 1:1) for 450 frames (PERF-V3)",
      [s[1] for s in started] == ["9:16", "4:5", "1:1"]
      and [s[2:4] for s in started] == [(540, 960), (540, 674), (540, 540)]
      and scene.frame_end == 450, started)
check("X05-4 status bar shows Format 1/2/3 of 3 then clears to None (PERF-V3)",
      any(s and "Format 1 of 3" in s for s in statuses)
      and any(s and "Format 2 of 3" in s for s in statuses)
      and any(s and "Format 3 of 3" in s for s in statuses)
      and statuses[-1] is None, statuses)
check("X05-5 all 3 output files exist on disk and queue is idle afterwards",
      not extras.batch_active() and all(s[4].is_file() for s in started), [str(s[4]) for s in started])
check("X05-6 original format (16:9) and user's moved camera are restored within 1 mm (S1-81)",
      scene.ky_shot_format == "16:9"
      and (scene.camera.matrix_world.translation - user_cam_matrix.translation).length < 1e-3,
      (scene.ky_shot_format, (scene.camera.matrix_world.translation - user_cam_matrix.translation).length))
check("X05-7 Activity records progress and completion (SETUP-14)",
      any("Format 1 of 3" in t for t in log_lines) and any("Format 3 of 3" in t for t in log_lines),
      log_lines[-6:])

# Clean fake files before cancel test
for s in started:
    if s[4].is_file():
        s[4].unlink()

# ---- 3. One Esc during format 2 of 3 stops the whole batch, keeps format 1 file (PERF-V3) ----
started_c, statuses_c, log_c = run_queued({"9:16", "4:5", "1:1"}, cancel_on_index=1)
check("X05-8 one Esc on Format 2 stops the whole batch (Format 3 never starts) (PERF-V3)",
      [s[1] for s in started_c] == ["9:16", "4:5"] and not extras.batch_active(), started_c)
check("X05-9 finished Format 1 file remains on disk after Esc on Format 2 (PERF-V3)",
      started_c[0][4].is_file() and not started_c[1][4].is_file(),
      (started_c[0][4].is_file(), started_c[1][4].is_file()))
check("X05-10 status bar cleared, original format (16:9) and user camera restored after Esc",
      statuses_c[-1] is None and scene.ky_shot_format == "16:9"
      and (scene.camera.matrix_world.translation - user_cam_matrix.translation).length < 1e-3,
      (statuses_c[-1], scene.ky_shot_format))
check("X05-11 Activity logs that batch stopped and finished file was kept (SETUP-14)",
      any("stopped" in t.lower() and "1" in t for t in log_c), log_c[-4:])

for s in started_c:
    if s[4].is_file():
        s[4].unlink()

# ---- 4. Cancel Batch button while running + draw_batch UI (SETUP-14) ----
ui_ops = []
ui_labels = []


class DummyLayout:
    scale_y = 1.0

    def row(self, **_kw):
        return self

    def column(self, **_kw):
        return self

    def box(self):
        return self

    def prop(self, *_a, **_kw):
        return None

    def label(self, text="", **_kw):
        ui_labels.append(text)

    def operator(self, idname, **_kw):
        ui_ops.append(idname)
        return None


# Start a batch and inspect draw_batch while active
scheduled_b = []
extras.start_batch_render(
    scene, {"9:16", "4:5", "1:1"},
    render_call=lambda: {"RUNNING_MODAL"},
    schedule_next=lambda cb: scheduled_b.append(cb),
    status_setter=lambda _t: None,
)
try:
    extras.start_batch_render(scene, {"9:16"})
    second_refused = False
except RuntimeError:
    second_refused = True
check("X05-12 starting a second batch while one is running is refused", second_refused)
extras.draw_batch(DummyLayout(), bpy.context)
check("X05-13 draw_batch shows progress and Cancel Batch button while active (SETUP-14)",
      extras.KYOUSHVI_OT_CancelBatchRender.bl_idname in ui_ops
      and any("Format 1 of 3" in t for t in ui_labels), (ui_ops, ui_labels))
check("X05-14 Cancel Batch operator poll is True while active and stops before Format 2",
      bpy.ops.kyoushvi.cancel_batch_render.poll()
      and bpy.ops.kyoushvi.cancel_batch_render() == {"FINISHED"})
# Format 1 completes -> cancel_requested stops queue before Format 2 starts
for h in handlers_of("render_complete"):
    h(scene)
while scheduled_b:
    scheduled_b.pop(0)()
check("X05-15 after Cancel Batch, Format 2 does not start and queue finishes cleanly",
      not extras.batch_active() and scene.ky_shot_format == "16:9"
      and not bpy.ops.kyoushvi.cancel_batch_render.poll())

# ---- 5. render_call returning CANCELLED cleans up cleanly ----
started_fail, statuses_fail, _ = run_queued({"9:16", "4:5"}, return_cancelled_on=0)
check("X05-16 if Blender refuses to start render (CANCELLED), batch cleans up and restores format",
      not extras.batch_active() and statuses_fail[-1] is None and scene.ky_shot_format == "16:9",
      (extras.batch_active(), statuses_fail))

# ---- 6. load_post clears orphaned batch state ----
extras.start_batch_render(
    scene, {"9:16", "4:5"},
    render_call=lambda: {"RUNNING_MODAL"},
    schedule_next=lambda _cb: None,
    status_setter=lambda _t: None,
)
for h in handlers_of("load_post"):
    h(None)
check("X05-17 load_post clears an active batch queue without error", not extras.batch_active())

# ---- 7. Real 2-format headless animation render through synchronous execute() still works ----
scene.frame_start, scene.frame_end = 1, 2
scene.render.engine = "BLENDER_WORKBENCH"
scene.ky_batch_formats = {"9:16", "1:1"}
res = bpy.ops.kyoushvi.batch_render()
real_videos = sorted(p.name for p in (WORK / "renders").glob("*.mp4"))
check("X05-18 real headless execute() batch render still produces both MP4s",
      res == {"FINISHED"} and real_videos == ["shot_1x1_0001-0002.mp4", "shot_9x16_0001-0002.mp4"],
      (res, real_videos))

failed = [name for name, ok in RESULTS if not ok]
print("X-05 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
