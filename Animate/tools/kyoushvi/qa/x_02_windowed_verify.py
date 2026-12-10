# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-02 real-window verification on Changli, Yvonne, Nanally (PERF-03, PRODUCT-14).

Verifies under the shared GPU lock (E:/Keshii/Dev/wt/.gpu.lock) and isolated Blender config:
1. Smooth Full Look (pm.apply_smooth_full_look) reaches >= 15 fps on Changli, Yvonne, Nanally.
2. Live Auto mode (ky_perf_auto = True) switches to Fast on play and back to Full on stop in < 0.3 s.
3. One-click Preview Video (50% viewport MP4 via render.opengl with a 450-frame Song) finishes
   450 frames in <= 90 s and writes a valid 540x960 H.264 + AAC MP4.

Run from repo root:
    python tools/kyoushvi/qa/x_02_windowed_verify.py
"""
import argparse
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _write_song_wav(path, seconds=15.0, rate=44100):
    import array
    n = int(round(seconds * rate))
    buf = array.array("h")
    two_pi_f = 2.0 * math.pi * 440.0 / rate
    for i in range(n):
        buf.append(int(0.35 * 32767 * math.sin(two_pi_f * i)))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(buf.tobytes())
    return path


def _probe_mp4_basic(path):
    data = Path(path).read_bytes()
    out = {"handlers": [], "entries": [], "size_bytes": len(data)}

    def walk(start, end):
        i = start
        while i + 8 <= end:
            size, kind = struct.unpack(">I4s", data[i:i + 8])
            hdr = 8
            if size == 1:
                size, hdr = struct.unpack(">Q", data[i + 8:i + 16])[0], 16
            elif size == 0:
                size = end - i
            if size < hdr:
                break
            k = kind.decode("latin-1")
            if k == "hdlr":
                out["handlers"].append(data[i + hdr + 8:i + hdr + 12].decode("latin-1"))
            elif k == "tkhd":
                ver = data[i + hdr]
                off = i + hdr + (88 if ver == 1 else 76)
                wf, hf = struct.unpack(">II", data[off:off + 8])
                w, h = wf >> 16, hf >> 16
                if w > 0 and h > 0:
                    out["width"], out["height"] = w, h
            elif k == "stsd":
                entry = i + hdr + 8
                out["entries"].append(data[entry + 4:entry + 8].decode("latin-1"))
            elif k in ("moov", "trak", "mdia", "minf", "stbl", "edts", "dinf"):
                walk(i + hdr, i + size)
            i += size

    walk(0, len(data))
    return out


def _run_host(argv=None):
    from tools.kyoushvi.windowed import common as wc
    from tools.kyoushvi.windowed.lock import GpuLock

    parser = argparse.ArgumentParser(description="Windowed real-character verification for X-02.")
    parser.add_argument("--cases", nargs="+", default=list(wc.CORE_CASES), choices=list(wc.ALL_CASES))
    parser.add_argument("--harness-dir", default=None)
    parser.add_argument("--blender", default=wc.DEFAULT_BLENDER)
    parser.add_argument("--out", default=str(REPO_ROOT / "tools" / "kyoushvi" / "out" / "x_02_windowed_verify.json"))
    parser.add_argument("--preview-frames", type=int, default=450)
    args = parser.parse_args(argv)

    hdir = wc.find_harness_dir(REPO_ROOT, explicit=args.harness_dir)
    if hdir is None:
        raise SystemExit("No P0-04 harness directory found.")
    cases_payload = []
    for key in args.cases:
        meta = wc.ALL_CASES[key]
        cdir = wc.case_output_dir(hdir, key)
        blends = sorted(cdir.glob("*.blend")) if cdir.is_dir() else []
        if not blends:
            raise SystemExit("Missing harness blend for %s in %s" % (key, cdir))
        cases_payload.append({
            "key": key,
            "character": meta["character"],
            "game": meta["game"],
            "blend": str(blends[0]),
        })

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x02_winver_") as tmp:
        tmp_path = Path(tmp)
        song_wav = _write_song_wav(tmp_path / "song_15s.wav", seconds=max(1.0, args.preview_frames / 30.0))
        spec_path = tmp_path / "spec.json"
        spec_path.write_text(
            json.dumps({
                "cases": cases_payload,
                "out": str(out_path),
                "preview_dir": str(tmp_path / "previews"),
                "song_wav": str(song_wav),
                "preview_frames": args.preview_frames,
            }, indent=2),
            encoding="utf-8",
        )
        env = wc.isolated_blender_env(tmp_path / "profile", REPO_ROOT)
        env["ANIMATE_WINDOWED_SCRIPT"] = str(Path(__file__).resolve())
        env["ANIMATE_X02_VERIFY_SPEC"] = str(spec_path)
        x, y, w, h = wc.DEFAULT_GEOMETRY
        cmd = [
            args.blender,
            "--factory-startup",
            "--enable-event-simulate",
            "--window-geometry", str(x), str(y), str(w), str(h),
            "--python", str(wc.BOOT_SCRIPT),
        ]
        log_path = out_path.with_suffix(".log")
        with GpuLock():
            with open(log_path, "w", encoding="utf-8") as log_handle:
                proc = subprocess.run(
                    cmd,
                    env=env,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    timeout=900,
                    check=False,
                )
        if not out_path.is_file():
            tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
            print("WINDOWED VERIFY FAILED (rc=%d):\n%s" % (proc.returncode, "\n".join(tail)), file=sys.stderr)
            return 1

    data = json.loads(out_path.read_text(encoding="utf-8"))
    failed = [c for c in data.get("checks", []) if not c["ok"]]
    for c in data.get("checks", []):
        print("%s %s%s" % ("PASS" if c["ok"] else "FAIL", c["name"], " - " + c["detail"] if c["detail"] else ""))
    print("X-02 WINDOWED %s: %d checks, %d failed" % (
        "FAILED" if failed else "PASSED", len(data.get("checks", [])), len(failed),
    ))
    return 1 if failed else 0


def _run_blender_worker():
    import addon_utils
    import bpy

    spec = json.loads(Path(os.environ["ANIMATE_X02_VERIFY_SPEC"]).read_text(encoding="utf-8"))
    out_path = Path(spec["out"])
    preview_dir = Path(spec["preview_dir"])
    preview_dir.mkdir(parents=True, exist_ok=True)
    song_wav = Path(spec["song_wav"])
    preview_frames = int(spec["preview_frames"])

    def _reraise(err):
        raise err

    addon_utils.enable("setup_wizard", default_set=True, handle_error=_reraise)
    from setup_wizard.kyoushvi import animate_ui, look, preview_video, shorts_ready, song
    from setup_wizard.kyoushvi import performance_mode as pm

    frames_seen = {"count": 0}

    @bpy.app.handlers.persistent
    def _count(*_args):
        frames_seen["count"] += 1

    def _view3d():
        window = bpy.context.window_manager.windows[0]
        area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == "WINDOW")
        return window, area, region

    def _override():
        window, area, region = _view3d()
        return bpy.context.temp_override(window=window, area=area, region=region, screen=window.screen)

    class Verifier:
        def __init__(self):
            self.queue = list(spec["cases"])
            self.checks = []
            self.summary = {}
            self.cur = None
            self.started_t = 0.0
            self.measure_t = None
            self.step = self.open_next

        def check(self, name, ok, detail=""):
            self.checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
            print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)

        def finish(self, code=0):
            if _count in bpy.app.handlers.frame_change_post:
                bpy.app.handlers.frame_change_post.remove(_count)
            payload = {"blender": bpy.app.version_string, "checks": self.checks, "summary": self.summary}
            out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            sys.stdout.flush()
            os._exit(code)

        def stop_play(self):
            screen = bpy.context.window_manager.windows[0].screen
            if screen.is_animation_playing:
                with _override():
                    bpy.ops.screen.animation_cancel(restore_frame=False)

        def open_next(self):
            if not self.queue:
                failed = any(not c["ok"] for c in self.checks)
                self.finish(1 if failed else 0)
            self.cur = self.queue.pop(0)
            self.summary[self.cur["character"]] = {}
            bpy.ops.wm.open_mainfile(filepath=self.cur["blend"])
            self.step = self.prepare_char
            return 0.4

        def prepare_char(self):
            scene = bpy.context.scene
            rigs = pm.find_characters(scene)
            char = self.cur["character"]
            if not rigs:
                self.check("X02W %s rig loaded" % char, False, "no rigs")
                self.step = self.open_next
                return 0.2
            rig = rigs[0]
            animate_ui.pick_character(bpy.context, rig)

            scene.frame_start = 1
            scene.frame_end = preview_frames
            scene.frame_current = 1
            scene.ky_walk_style = "CASUAL"
            scene.ky_walk_mode = "IN_PLACE"
            scene.ky_walk_cycles = 12
            bpy.ops.kyoushvi.make_walk_cycle()

            song.add(scene, str(song_wav))
            shorts_ready.make_shot_ready(scene, "9:16", "FULL", fps=30, fast=False)
            scene.frame_start = 1
            scene.frame_end = preview_frames

            _win, area, _reg = _view3d()
            space = area.spaces.active
            space.show_region_ui = False
            space.shading.type = "RENDERED"
            space.region_3d.view_perspective = "CAMERA"
            look.sync_viewport_compositor(scene)

            # 1. Apply Smooth Full Look (shipped preset!) and measure real FPS
            pm.apply_smooth_full_look(scene)
            scene.render.fps = 240
            scene.sync_mode = "NONE"
            scene.frame_set(1)
            if _count not in bpy.app.handlers.frame_change_post:
                bpy.app.handlers.frame_change_post.append(_count)
            frames_seen["count"] = 0
            self.started_t = time.perf_counter()
            self.measure_t = None
            with _override():
                bpy.ops.screen.animation_play()
            self.step = self.wait_smooth_fps
            return 0.1

        def wait_smooth_fps(self):
            now = time.perf_counter()
            if self.measure_t is None:
                if now - self.started_t >= 0.8:
                    self.measure_t = now
                    frames_seen["count"] = 0
                return 0.1
            elapsed = now - self.measure_t
            if elapsed < 2.5:
                return 0.1
            count = frames_seen["count"]
            self.stop_play()
            fps = count / elapsed if elapsed > 0 else 0.0
            char = self.cur["character"]
            self.summary[char]["smooth_full_look_fps"] = round(fps, 2)
            # ROADMAP X-02 fallback ceiling bar: >= 15 fps on RTX 3050 4 GB
            self.check("X02W %s Smooth Full Look >= 15 fps (ROADMAP X-02)" % char,
                       fps >= 15.0, "%.2f fps (%d frames in %.2fs)" % (fps, count, elapsed))

            # 2. Test live Auto mode in real window (< 0.3 s play switch, < 0.3 s stop switch)
            scene = bpy.context.scene
            scene.render.fps = 30
            scene.ky_perf_auto = True
            t0 = time.perf_counter()
            with _override():
                bpy.ops.screen.animation_play()
            dt_play = time.perf_counter() - t0
            fast_on = pm.is_enabled(scene)
            self._auto_info = {"dt_play": dt_play, "fast_on": fast_on, "t_start": time.perf_counter()}
            self.step = self.wait_auto_stop
            return 0.8

        def wait_auto_stop(self):
            scene = bpy.context.scene
            char = self.cur["character"]
            t1 = time.perf_counter()
            self.stop_play()
            dt_stop = time.perf_counter() - t1
            full_back = not pm.is_enabled(scene)
            smooth_kept = pm.has_full_viewport_overrides(scene)
            dt_play = self._auto_info["dt_play"]
            fast_on = self._auto_info["fast_on"]
            scene.ky_perf_auto = False
            self.summary[char]["auto_play_ms"] = round(dt_play * 1000.0, 1)
            self.summary[char]["auto_stop_ms"] = round(dt_stop * 1000.0, 1)
            self.check(
                "X02W %s Auto mode live play->Fast & stop->Full under 0.3 s (ROADMAP X-02)" % char,
                fast_on and full_back and smooth_kept and dt_play < 0.3 and dt_stop < 0.3,
                "play=%.1fms (fast=%s) stop=%.1fms (full=%s smooth=%s)"
                % (dt_play * 1000.0, fast_on, dt_stop * 1000.0, full_back, smooth_kept),
            )
            self.step = self.run_preview_video
            return 0.2

        def run_preview_video(self):
            scene = bpy.context.scene
            char = self.cur["character"]
            # Render 450-frame 50% viewport MP4 with Song on Smooth Full Look (real toon look!)
            scene.frame_start = 1
            scene.frame_end = preview_frames
            scene.render.fps = 30
            info = preview_video.render_preview(
                scene, context=bpy.context, scale_percent=50, out_dir=str(preview_dir / char),
            )
            mp4_path = Path(info["filepath"])
            facts = _probe_mp4_basic(mp4_path) if mp4_path.is_file() else {}
            self.summary[char]["preview_video"] = {
                "elapsed_s": info["elapsed_s"],
                "frames": info["frames"],
                "width": facts.get("width"),
                "height": facts.get("height"),
                "handlers": facts.get("handlers"),
                "entries": facts.get("entries"),
                "size_bytes": facts.get("size_bytes"),
            }
            # ROADMAP X-02: 450-frame 50% Preview MP4 in <= 90 s with H.264 + AAC
            self.check(
                "X02W %s %d-frame 50%% Preview MP4 <= 90 s with H.264 + AAC (ROADMAP X-02, PRODUCT-14)"
                % (char, preview_frames),
                mp4_path.is_file()
                and info["elapsed_s"] <= 90.0
                and facts.get("width") == 540 and facts.get("height") == 960
                and sorted(facts.get("handlers", [])) == ["soun", "vide"]
                and "avc1" in facts.get("entries", []) and "mp4a" in facts.get("entries", []),
                "%.2fs, %sx%s, handlers=%s, entries=%s, %d KB" % (
                    info["elapsed_s"], facts.get("width"), facts.get("height"),
                    facts.get("handlers"), facts.get("entries"), facts.get("size_bytes", 0) // 1024,
                ),
            )
            pm.reset_full_viewport_overrides(scene)
            self.step = self.open_next
            return 0.3

        def __call__(self):
            try:
                return self.step()
            except Exception as exc:  # noqa: BLE001 - report and exit cleanly
                detail = "%s: %s\n%s" % (type(exc).__name__, exc, traceback.format_exc())
                self.check("X02W unexpected error", False, detail)
                self.finish(1)
                return None

    bpy.app.timers.register(Verifier(), first_interval=0.5, persistent=True)


if __name__ == "__main__":
    if os.environ.get("ANIMATE_X02_VERIFY_SPEC"):
        _run_blender_worker()
    else:
        raise SystemExit(_run_host())
