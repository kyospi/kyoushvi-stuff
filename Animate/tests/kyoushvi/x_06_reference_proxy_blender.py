# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-06 Reference video proxy: 50 % background proxy and PROXY_50 render size (PERF-15).

Spec: docs/kyoushvi/specs/X-06.md. Finding: PERF-15 (docs/kyoushvi/AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/x_06_reference_proxy_blender.py
"""
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x06_proxy_"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import reference  # noqa: E402

check("X06-0 the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)

# ---- build a tiny 6-frame MP4 video and a PNG picture ----
maker = bpy.data.scenes.new("MakerX06")
maker.render.resolution_x, maker.render.resolution_y, maker.render.resolution_percentage = 128, 224, 100
maker.render.fps, maker.render.fps_base = 30, 1.0
maker.frame_start, maker.frame_end = 1, 6
maker.render.engine = "BLENDER_WORKBENCH"
maker.render.image_settings.media_type = "VIDEO"
maker.render.image_settings.file_format = "FFMPEG"
maker.render.ffmpeg.format = "MPEG4"
maker.render.ffmpeg.codec = "H264"
maker.render.filepath = str(WORK / "ref_phone_")
maker.camera = bpy.data.objects.new("MakerCam", bpy.data.cameras.new("MakerCam"))
maker.collection.objects.link(maker.camera)
with bpy.context.temp_override(scene=maker):
    bpy.ops.render.render(animation=True, scene=maker.name)
video = next(WORK.glob("ref_phone_*.mp4"))

picture = WORK / "pose.png"
image = bpy.data.images.new("pose_x06", 16, 16)
image.filepath_raw, image.file_format = str(picture), "PNG"
image.save()
bpy.data.images.remove(image)

scene = bpy.context.scene
scene.camera = bpy.data.objects.new("ShotCam", bpy.data.cameras.new("ShotCam"))
scene.collection.objects.link(scene.camera)

# ---- 1. Loading a video configures 50% proxy (PERF-15) ----
bpy.ops.kyoushvi.add_reference(filepath=str(video))
clip = reference.reference_clip(scene)
check("X06-1 loading a reference video enables use_proxy and build_50 only (PERF-15)",
      clip is not None and clip.use_proxy and clip.proxy.build_50
      and not clip.proxy.build_25 and not clip.proxy.build_75 and not clip.proxy.build_100,
      clip and (clip.use_proxy, clip.proxy.build_25, clip.proxy.build_50, clip.proxy.build_75, clip.proxy.build_100))

# ---- 2. Camera background stays FULL before proxy exists (B-34; switches to PROXY_50 once ready, X06-7b) ----
scene.ky_ref_in_camera = True
backgrounds = [b for b in scene.camera.data.background_images if b.clip == clip]
bg_size = backgrounds[0].clip_user.proxy_render_size if backgrounds else ""
check("X06-2 Show in Camera View stays FULL while 50% proxy is missing (B-34)",
      bg_size == "FULL", bg_size)
scene.ky_ref_in_camera = False

# ---- 3. Proxy helper API exists ----
has_api = all(hasattr(reference, name) for name in (
    "configure_proxy", "proxy_dir", "proxy_ready", "apply_proxy_size", "build_proxy",
    "KYOUSHVI_OT_RebuildReferenceProxy",
))
check("X06-3 proxy helper API and Rebuild Proxy operator exist (PERF-15)", has_api)
if not has_api:
    print("X-06 FAILED: proxy API missing (red baseline before implementation)", flush=True)
    sys.exit(1)

# ---- 4. Clip editor area setup applies PROXY_50 and invokes background rebuild ----
class DummyClipUser:
    proxy_render_size = "FULL"


class DummySpace:
    clip = None
    view = ""
    mode = ""
    show_region_toolbar = True
    show_region_ui = True
    clip_user = None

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


area = DummyArea()
reference._setup_clip_area(bpy.context, None, area, clip)
check("X06-4 _setup_clip_area stays FULL while 50% proxy is missing (B-34)",
      area.spaces.active.clip_user.proxy_render_size == "FULL",
      area.spaces.active.clip_user.proxy_render_size)

# ---- 5. proxy_dir points to BL_proxy/<video>/proxy_50 next to the video ----
pdir = Path(reference.proxy_dir(clip))
check("X06-5 proxy_dir is BL_proxy/<video>/proxy_50 next to the video file (PERF-15)",
      pdir.parent.parent == video.parent / "BL_proxy" and pdir.name == "proxy_50",
      str(pdir))
check("X06-6 proxy_ready is False before proxy files exist", not reference.proxy_ready(clip), str(pdir))

# ---- 6. build_proxy invokes rebuild_call with background=True (INVOKE_DEFAULT) and skips once ready ----
calls = []


def fake_rebuild(invoke_mode):
    calls.append(invoke_mode)
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "0001.jpg").write_bytes(b"JPEG")
    return {"RUNNING_MODAL"}


status1 = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=fake_rebuild)
check("X06-7 build_proxy starts background INVOKE_DEFAULT rebuild when proxy is missing (PERF-15)",
      status1 == "STARTED" and calls == ["INVOKE_DEFAULT"] and reference.proxy_ready(clip),
      (status1, calls, reference.proxy_ready(clip)))

# Once the 50% proxy exists on disk, both Clip Editor and Camera Background use PROXY_50 (PERF-15, B-34).
area_ready = DummyArea()
reference._setup_clip_area(bpy.context, None, area_ready, clip)
scene.ky_ref_in_camera = True
bg_ready = [b for b in scene.camera.data.background_images if b.clip == clip]
bg_ready_size = bg_ready[0].clip_user.proxy_render_size if bg_ready else ""
scene.ky_ref_in_camera = False
check("X06-7b once 50% proxy exists, _setup_clip_area and Camera View use PROXY_50 (PERF-15, B-34)",
      area_ready.spaces.active.clip_user.proxy_render_size == "PROXY_50" and bg_ready_size == "PROXY_50",
      (area_ready.spaces.active.clip_user.proxy_render_size, bg_ready_size))

status2 = reference.build_proxy(clip, bpy.context, background=True, rebuild_call=fake_rebuild)
check("X06-8 build_proxy skips rebuild when 50% proxy is already ready on disk",
      status2 == "READY" and len(calls) == 1, (status2, calls))

status3 = reference.build_proxy(clip, bpy.context, background=False, force=True, rebuild_call=fake_rebuild)
check("X06-9 build_proxy(force=True, background=False) runs EXEC_DEFAULT rebuild",
      status3 == "BUILT" and calls == ["INVOKE_DEFAULT", "EXEC_DEFAULT"], (status3, calls))

# ---- 7. Headless build_proxy without UI or rebuild_call returns NO_UI safely (never crashes) ----
(pdir / "0001.jpg").unlink()
status_noui = reference.build_proxy(clip, bpy.context, background=True)
check("X06-10 build_proxy without a CLIP_EDITOR area returns NO_UI cleanly", status_noui == "NO_UI", status_noui)

# ---- 8. Still images do NOT get proxy enabled ----
bpy.ops.kyoushvi.add_reference(filepath=str(picture))
pic_clip = reference.reference_clip(scene)
check("X06-11 still picture reference does not enable proxy",
      pic_clip is not None and not pic_clip.use_proxy
      and reference.build_proxy(pic_clip, bpy.context) == "SKIPPED_NOT_MOVIE",
      pic_clip and pic_clip.use_proxy)
area_pic = DummyArea()
reference._setup_clip_area(bpy.context, None, area_pic, pic_clip)
check("X06-12 still picture uses FULL render size in clip editor",
      area_pic.spaces.active.clip_user.proxy_render_size == "FULL",
      area_pic.spaces.active.clip_user.proxy_render_size)

bpy.ops.kyoushvi.remove_reference()

failed = [name for name, ok in RESULTS if not ok]
print("X-06 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
