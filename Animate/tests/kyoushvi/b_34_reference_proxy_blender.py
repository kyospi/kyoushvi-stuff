# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-34 Reference video proxy: show FULL until 50% proxy exists, switch when ready, report failures.

Bug: B-34 (docs/kyoushvi/BUGS.md). Spec: docs/kyoushvi/specs/B-34.md.
Related: X-06 (docs/kyoushvi/specs/X-06.md, PERF-15).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/b_34_reference_proxy_blender.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="b34_ref_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")

import addon_utils  # noqa: E402
import bpy  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity, reference  # noqa: E402

check("B34-0 the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)

# ---- generate a tiny MP4 video with audio in a temp folder whose path & filename have spaces ----
video_dir = WORK / "ref folder with spaces"
video_dir.mkdir(parents=True, exist_ok=True)
video = video_dir / "jalan jalan.mp4"
subprocess.run(
    [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=size=128x224:rate=25:duration=0.48",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.48",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(video),
    ],
    check=True,
)

scene = bpy.context.scene
scene.camera = bpy.data.objects.new("ShotCam", bpy.data.cameras.new("ShotCam"))
scene.collection.objects.link(scene.camera)


class DummyClipUser:
    proxy_render_size = "PROXY_50"


class DummySpace:
    clip = None
    view = ""
    mode = ""
    show_region_toolbar = True
    show_region_ui = True

    def __init__(self):
        self.clip_user = DummyClipUser()


class DummySpaces:
    def __init__(self):
        self.active = DummySpace()


class DummyArea:
    type = "VIEW_3D"
    regions = []

    def __init__(self):
        self.spaces = DummySpaces()


# ---- 1-3. Missing proxy -> FULL everywhere (B-34: never blank with PROXY_50 when BL_proxy is absent) ----
bpy.ops.kyoushvi.add_reference(filepath=str(video))
clip = reference.reference_clip(scene)

user_probe = DummyClipUser()
user_probe.proxy_render_size = "PROXY_50"
reference.apply_proxy_size(user_probe, clip)
check("B34-1 apply_proxy_size uses FULL when no 50% proxy exists on disk (B-34)",
      user_probe.proxy_render_size == "FULL", user_probe.proxy_render_size)

area_stub = DummyArea()
reference._setup_clip_area(bpy.context, None, area_stub, clip)
check("B34-2 _setup_clip_area uses FULL when no 50% proxy exists on disk (B-34)",
      area_stub.spaces.active.clip_user.proxy_render_size == "FULL",
      area_stub.spaces.active.clip_user.proxy_render_size)

scene.ky_ref_in_camera = True
bgs = [b for b in scene.camera.data.background_images if b.clip == clip]
bg_size_missing = bgs[0].clip_user.proxy_render_size if bgs else ""
check("B34-3 Show in Camera View uses FULL when no 50% proxy exists on disk (B-34)",
      bg_size_missing == "FULL", bg_size_missing)

# ---- 4. Partial proxy_50_part.avi (in-progress build) must NOT count as ready ----
pdir = Path(reference.proxy_dir(clip))
proxy_parent = pdir.parent
proxy_parent.mkdir(parents=True, exist_ok=True)
part_file = proxy_parent / "proxy_50_part.avi"
part_file.write_bytes(b"\x00" * 48)
user_partial = DummyClipUser()
user_partial.proxy_render_size = "PROXY_50"
reference.apply_proxy_size(user_partial, clip)
check("B34-4 partial proxy_50_part.avi is not ready and keeps FULL (B-34)",
      (not reference.proxy_ready(clip)) and user_partial.proxy_render_size == "FULL",
      (reference.proxy_ready(clip), user_partial.proxy_render_size))

# ---- 5. Finalized proxy_50.avi -> proxy_ready is True and apply_proxy_size switches to PROXY_50 ----
final_file = proxy_parent / "proxy_50.avi"
final_file.write_bytes(b"RIFF_PROXY_50_OK")
part_file.unlink()
user_ready = DummyClipUser()
user_ready.proxy_render_size = "FULL"
reference.apply_proxy_size(user_ready, clip)
check("B34-5 finalized proxy_50.avi makes proxy_ready True and applies PROXY_50 (B-34, X-06)",
      reference.proxy_ready(clip) and user_ready.proxy_render_size == "PROXY_50",
      (reference.proxy_ready(clip), user_ready.proxy_render_size))

# ---- 6. Light watch timer switches Clip Editor & Camera Background from FULL to PROXY_50 once ready ----
final_file.unlink()
win = bpy.context.window
real_area = win.screen.areas[0]
real_area.type = "CLIP_EDITOR"
real_area.spaces.active.clip = clip
reference.apply_proxy_size(real_area.spaces.active.clip_user, clip)
reference.set_in_camera(scene, True)
bg = next(b for b in scene.camera.data.background_images if b.clip == clip)
before_watch = (real_area.spaces.active.clip_user.proxy_render_size, bg.clip_user.proxy_render_size)

has_poll = hasattr(reference, "poll_proxies") and hasattr(reference, "sync_proxy_size")
if has_poll:
    activity.clear()
    t_start = time.monotonic()
    st_start = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=lambda _m: {"RUNNING_MODAL"})
    # While still missing, polling keeps FULL and keeps watching (returns float interval)
    next_wait_missing = reference.poll_proxies(now=t_start + 1.0)
    still_full = (real_area.spaces.active.clip_user.proxy_render_size == "FULL"
                  and bg.clip_user.proxy_render_size == "FULL")
    # Now proxy finishes on disk -> poll switches both to PROXY_50, logs to Activity, and stops timer (returns None)
    final_file.write_bytes(b"RIFF_PROXY_50_READY")
    next_wait_done = reference.poll_proxies(now=t_start + 2.0)
    switched = (real_area.spaces.active.clip_user.proxy_render_size == "PROXY_50"
                and bg.clip_user.proxy_render_size == "PROXY_50")
    timer_stopped = not bpy.app.timers.is_registered(reference._on_proxy_timer)
    logged_ready = any("50%" in e["text"] and "ready" in e["text"].lower() for e in activity.entries())
    check("B34-6 watch timer switches Clip Editor and Camera from FULL to PROXY_50 when ready and stops (B-34)",
          before_watch == ("FULL", "FULL") and st_start == "STARTED" and still_full
          and isinstance(next_wait_missing, (int, float)) and next_wait_missing > 0
          and switched and next_wait_done is None and timer_stopped and logged_ready,
          (before_watch, st_start, still_full, next_wait_missing, switched, next_wait_done, timer_stopped,
           logged_ready))
else:
    check("B34-6 watch timer switches Clip Editor and Camera from FULL to PROXY_50 when ready and stops (B-34)",
          False, "poll_proxies / sync_proxy_size missing")

# ---- 7. Failed build (CANCELLED) reports WARNING in Activity and keeps FULL ----
if final_file.exists():
    final_file.unlink()
reference.apply_proxy_size(real_area.spaces.active.clip_user, clip)
activity.clear()
st_cancel = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=lambda _m: {"CANCELLED"})
warn_cancel = [e for e in activity.entries() if e["level"] == "WARNING"]
check("B34-7 build_proxy logs WARNING in Activity and returns FAILED when rebuild_proxy returns CANCELLED (B-34)",
      st_cancel == "FAILED" and bool(warn_cancel)
      and real_area.spaces.active.clip_user.proxy_render_size == "FULL",
      (st_cancel, warn_cancel, real_area.spaces.active.clip_user.proxy_render_size))

# ---- 8. Failed build (RuntimeError) reports WARNING + traceback in Activity and keeps FULL ----
activity.clear()


def boom(_mode):
    raise RuntimeError("simulated ffmpeg proxy error")


try:
    st_err = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=boom)
except RuntimeError as exc:
    st_err = "UNCAUGHT:%s" % exc
warn_err = [e for e in activity.entries() if e["level"] == "WARNING"]
hist_err = [h for h in activity.history() if h["level"] == "WARNING" and h.get("details")]
check("B34-8 build_proxy catches RuntimeError, logs WARNING with traceback, and returns FAILED (B-34)",
      st_err == "FAILED" and bool(warn_err) and bool(hist_err)
      and real_area.spaces.active.clip_user.proxy_render_size == "FULL",
      (st_err, len(warn_err), len(hist_err)))

# ---- 9. Watch timer reports WARNING when build produces nothing (timeout) or aborts (partial vanishes) ----
if has_poll:
    # 9a. Start timeout: nothing ever written
    activity.clear()
    t_timeout = time.monotonic()
    st_silent = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=lambda _m: {"FINISHED"})
    reference.poll_proxies(now=t_timeout + 1.0)
    after_timeout = reference.poll_proxies(now=t_timeout + 30.0)
    warn_timeout = [e for e in activity.entries() if e["level"] == "WARNING"]

    # 9b. Aborted build: partial appears then disappears without final proxy_50.avi
    activity.clear()
    t_abort = time.monotonic()
    st_abort = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=lambda _m: {"RUNNING_MODAL"})
    part_file.write_bytes(b"\x00" * 48)
    reference.poll_proxies(now=t_abort + 1.0)
    part_file.unlink()
    after_abort = reference.poll_proxies(now=t_abort + 2.0)
    warn_abort = [e for e in activity.entries() if e["level"] == "WARNING"]

    check("B34-9 watch timer logs WARNING on silent timeout and on aborted partial build, then stops (B-34)",
          st_silent == "STARTED" and after_timeout is None and bool(warn_timeout)
          and st_abort == "STARTED" and after_abort is None and bool(warn_abort)
          and real_area.spaces.active.clip_user.proxy_render_size == "FULL",
          (st_silent, after_timeout, len(warn_timeout), st_abort, after_abort, len(warn_abort)))
else:
    check("B34-9 watch timer logs WARNING on silent timeout and on aborted partial build, then stops (B-34)",
          False, "poll_proxies missing")

# ---- 10. Missing source video file on disk returns FAILED and logs WARNING ----
activity.clear()
missing_dir = WORK / "gone folder"
missing_dir.mkdir(parents=True, exist_ok=True)
gone_vid = missing_dir / "gone clip.mp4"
shutil.copy2(video, gone_vid)
gone_clip = bpy.data.movieclips.load(str(gone_vid), check_existing=True)
gone_clip.filepath = str(missing_dir / "moved away clip.mp4")
st_missing = reference.build_proxy(gone_clip, bpy.context, background=True, rebuild_call=lambda _m: {"FINISHED"})
warn_missing = [e for e in activity.entries() if e["level"] == "WARNING"]
bpy.data.movieclips.remove(gone_clip)
check("B34-10 build_proxy on missing source video returns FAILED and logs WARNING (B-34)",
      st_missing == "FAILED" and bool(warn_missing), (st_missing, warn_missing))

# ---- 11. load_post repairs an old .blend stuck on PROXY_50 without BL_proxy, and uses PROXY_50 when present ----
has_load_post = hasattr(reference, "_on_load_post") and reference._on_load_post in bpy.app.handlers.load_post
if has_load_post:
    real_area.spaces.active.clip = clip
    real_area.spaces.active.clip_user.proxy_render_size = "PROXY_50"
    bg.clip_user.proxy_render_size = "PROXY_50"
    reference._on_load_post(None)
    repaired_full = (real_area.spaces.active.clip_user.proxy_render_size == "FULL"
                     and bg.clip_user.proxy_render_size == "FULL")
    final_file.write_bytes(b"RIFF_PROXY_50_LOADED")
    reference._on_load_post(None)
    restored_proxy = (real_area.spaces.active.clip_user.proxy_render_size == "PROXY_50"
                      and bg.clip_user.proxy_render_size == "PROXY_50")
    final_file.unlink()
    check("B34-11 load_post fixes stuck PROXY_50 without BL_proxy to FULL, and uses PROXY_50 once ready (B-34)",
          repaired_full and restored_proxy, (repaired_full, restored_proxy))
else:
    check("B34-11 load_post fixes stuck PROXY_50 without BL_proxy to FULL, and uses PROXY_50 once ready (B-34)",
          False, "_on_load_post not registered in load_post")

# ---- 12. Duplicate build_proxy call does not double-invoke rebuild_proxy while a watch is active ----
if has_poll:
    dup_calls = []
    st_first = reference.build_proxy(clip, bpy.context, background=True,
                                     rebuild_call=lambda m: (dup_calls.append(m), {"RUNNING_MODAL"})[1])
    st_second = reference.build_proxy(clip, bpy.context, background=True,
                                      rebuild_call=lambda m: (dup_calls.append(m), {"RUNNING_MODAL"})[1])
    # Clear watch cleanly
    final_file.write_bytes(b"RIFF_DONE")
    reference.poll_proxies(now=time.monotonic() + 1.0)
    final_file.unlink()
    check("B34-12 duplicate build_proxy call while already building does not restart rebuild_proxy (B-34)",
          st_first == "STARTED" and st_second == "STARTED" and len(dup_calls) == 1,
          (st_first, st_second, dup_calls))
else:
    check("B34-12 duplicate build_proxy call while already building does not restart rebuild_proxy (B-34)",
          False, "poll_proxies missing")

# ---- 13. Real Blender clip.rebuild_proxy on a path with spaces (fresh clip, no caller fps touch) ----
child_dir = WORK / "real build space"
child_dir.mkdir(parents=True, exist_ok=True)
child_video = child_dir / "jalan jalan.mp4"
shutil.copy2(video, child_video)
child_script = WORK / "run_real_rebuild.py"
child_script.write_text(
    "import os, sys, time\n"
    "from pathlib import Path\n"
    "os.environ['ANIMATE_CONFIG_DIR'] = %r\n"
    "sys.path.insert(0, %r)\n"
    "import addon_utils, bpy\n"
    "addon_utils.enable('setup_wizard', default_set=True)\n"
    "from setup_wizard.kyoushvi import reference\n"
    "vid = %r\n"
    "clip = reference.load(bpy.context.scene, vid)\n"
    "win = bpy.context.window\n"
    "area = win.screen.areas[0]\n"
    "area.type = 'CLIP_EDITOR'\n"
    "area.spaces.active.clip = clip\n"
    "st = reference.build_proxy(clip, bpy.context, background=False)\n"
    "print('CHILD_STATUS', st, flush=True)\n"
    "time.sleep(1.5)\n"
    % (str(WORK / "child_config"), str(ROOT), str(child_video)),
    encoding="utf-8",
)
proc = subprocess.run(
    [
        bpy.app.binary_path, "--background", "--factory-startup",
        "--python-exit-code", "1", "--python", str(child_script),
    ],
    capture_output=True, text=True, timeout=60,
)
real_proxy = child_dir / "BL_proxy" / "jalan jalan.mp4" / "proxy_50.avi"
child_status = next((line.split("CHILD_STATUS ", 1)[1].strip()
                     for line in proc.stdout.splitlines() if "CHILD_STATUS " in line), "")
real_size = real_proxy.stat().st_size if real_proxy.is_file() else 0
real_clip = bpy.data.movieclips.load(str(child_video), check_existing=True)
real_ready = reference.proxy_ready(real_clip)
bpy.data.movieclips.remove(real_clip)
check("B34-13 real Blender rebuild_proxy writes BL_proxy/jalan jalan.mp4/proxy_50.avi on path with spaces (B-34)",
      proc.returncode == 0 and child_status == "BUILT" and real_size > 500 and real_ready,
      (proc.returncode, child_status, real_size, real_ready))

bpy.ops.kyoushvi.remove_reference()

failed = [name for name, ok in RESULTS if not ok]
print("B-34 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
