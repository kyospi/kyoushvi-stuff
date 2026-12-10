# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-08 windowed Blender benchmark worker (PERF-08, ENG-13, PERF-10, SETUP-14).

Runs inside a real windowed Blender 5.2 launched via tools/kyoushvi/windowed/_boot.py under the
shared GPU lock and isolated temporary BLENDER_USER_CONFIG. Never saves any .blend file and never
writes userpref.blend.

Can also be imported in headless Blender tests (tests/kyoushvi/p0_08_bench_blender.py) to test
apply_faults() and measure_sidebar_draw_ms() directly on synthetic rigs.
"""
import array
import json
import math
import os
import statistics
import sys
import tempfile
import time
import traceback
import wave
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.bench import common as bcommon  # noqa: E402
from tools.kyoushvi.windowed import common as wcommon  # noqa: E402

_EXTRA_SLEEP_MS = {"render": 0.0, "setup": 0.0, "auto": 0.0}


def _write_song_wav(path, seconds=15.0, rate=44100):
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


# ---------------------------------------------------------------- reusable helpers (also tested headless)
def apply_faults(faults):
    """Inject seeded benchmark sleep faults in memory and return a list of zero-arg restorer callables."""
    restorers = []
    for kind, val in faults:
        if kind == "budget":
            continue
        delay_s = float(val) / 1000.0
        if kind == "sleep-spring":
            from setup_wizard.kyoushvi import sway_spring

            orig = sway_spring.spring_steps

            def _make_spring_wrapper(fn, sleep_s):
                def _wrapped(*args, **kwargs):
                    gen = fn(*args, **kwargs)
                    try:
                        step = next(gen)
                        while True:
                            time.sleep(sleep_s)
                            sent = yield step
                            step = gen.send(sent)
                    except StopIteration as stop:
                        return stop.value
                    finally:
                        gen.close()

                return _wrapped

            sway_spring.spring_steps = _make_spring_wrapper(orig, delay_s)

            def _restore_spring(mod=sway_spring, saved=orig):
                mod.spring_steps = saved

            restorers.append(_restore_spring)
        elif kind == "sleep-rebake":
            from setup_wizard.kyoushvi import secondary

            orig = secondary._steps

            def _make_rebake_wrapper(fn, sleep_s):
                def _wrapped(*args, **kwargs):
                    gen = fn(*args, **kwargs)
                    try:
                        step = next(gen)
                        while True:
                            time.sleep(sleep_s)
                            sent = yield step
                            step = gen.send(sent)
                    except StopIteration as stop:
                        return stop.value
                    finally:
                        gen.close()

                return _wrapped

            secondary._steps = _make_rebake_wrapper(orig, delay_s)

            def _restore_rebake(mod=secondary, saved=orig):
                mod._steps = saved

            restorers.append(_restore_rebake)
        elif kind == "sleep-walk":
            from setup_wizard.kyoushvi import walk_generator

            orig = walk_generator.make_walk

            def _make_walk_wrapper(fn, sleep_s):
                def _wrapped(*args, **kwargs):
                    time.sleep(sleep_s)
                    return fn(*args, **kwargs)

                return _wrapped

            walk_generator.make_walk = _make_walk_wrapper(orig, delay_s)

            def _restore_walk(mod=walk_generator, saved=orig):
                mod.make_walk = saved

            restorers.append(_restore_walk)
        elif kind == "sleep-copy":
            from setup_wizard.kyoushvi import copy_motion

            orig = copy_motion._copy_steps

            def _make_copy_wrapper(fn, sleep_s):
                def _wrapped(*args, **kwargs):
                    gen = fn(*args, **kwargs)
                    try:
                        step = next(gen)
                        while True:
                            time.sleep(sleep_s)
                            sent = yield step
                            step = gen.send(sent)
                    except StopIteration as stop:
                        return stop.value
                    finally:
                        gen.close()

                return _wrapped

            copy_motion._copy_steps = _make_copy_wrapper(orig, delay_s)

            def _restore_copy(mod=copy_motion, saved=orig):
                mod._copy_steps = saved

            restorers.append(_restore_copy)
        elif kind == "sleep-sidebar":
            from setup_wizard.kyoushvi import animate_ui

            cls = animate_ui.KYOUSHVI_PT_Animate
            orig = cls.__dict__.get("draw")
            if orig is not None:

                def _make_sb_wrapper(fn, sleep_s):
                    def _wrapped(panel_self, context):
                        time.sleep(sleep_s)
                        return fn(panel_self, context)

                    return _wrapped

                cls.draw = _make_sb_wrapper(orig, delay_s)

                def _restore_sb(panel_cls=cls, saved=orig):
                    panel_cls.draw = saved

                restorers.append(_restore_sb)
        elif kind == "sleep-activity":
            from setup_wizard.kyoushvi import animate_ui

            cls = animate_ui.KYOUSHVI_PT_AnimateActivity
            orig = cls.__dict__.get("draw")
            if orig is not None:

                def _make_act_wrapper(fn, sleep_s):
                    def _wrapped(panel_self, context):
                        time.sleep(sleep_s)
                        return fn(panel_self, context)

                    return _wrapped

                cls.draw = _make_act_wrapper(orig, delay_s)

                def _restore_act(panel_cls=cls, saved=orig):
                    panel_cls.draw = saved

                restorers.append(_restore_act)
        elif kind == "sleep-auto":
            prev = _EXTRA_SLEEP_MS["auto"]
            _EXTRA_SLEEP_MS["auto"] = prev + float(val)

            def _restore_auto(saved=prev):
                _EXTRA_SLEEP_MS["auto"] = saved

            restorers.append(_restore_auto)
        elif kind == "sleep-render":
            prev = _EXTRA_SLEEP_MS["render"]
            _EXTRA_SLEEP_MS["render"] = prev + float(val)

            def _restore_render(saved=prev):
                _EXTRA_SLEEP_MS["render"] = saved

            restorers.append(_restore_render)
        elif kind == "sleep-setup":
            prev = _EXTRA_SLEEP_MS["setup"]
            _EXTRA_SLEEP_MS["setup"] = prev + float(val)

            def _restore_setup(saved=prev):
                _EXTRA_SLEEP_MS["setup"] = saved

            restorers.append(_restore_setup)
    return restorers


def measure_sidebar_draw_ms(context, *, runs=7, open_all=True, include_activity=False, warmup=2):
    """Measure median full Animate sidebar redraw time in ms (all sections, separate from Activity)."""
    from tools.kyoushvi.qa import x_03_sidebar as qa

    res = qa.measure_redraw(
        context,
        runs=runs,
        open_all=open_all,
        include_activity=include_activity,
        warmup=warmup,
    )
    return round(float(res["median_ms"]), 3)


def measure_activity_draw_ms(context, *, runs=7, warmup=2):
    """Measure median Activity panel redraw time in ms (X-04 cached VRAM estimate)."""
    from tools.kyoushvi.qa import x_04_vram_cache as qa_act

    res = qa_act.measure_activity_redraw(context, runs=runs, warmup=warmup)
    return round(float(res["activity_median_ms"]), 3)


def query_vram_median_mb(samples=3):
    """Median nvidia-smi GPU memory used in MiB, or None if unavailable."""
    from setup_wizard.kyoushvi import vram

    vals = []
    for _ in range(max(1, samples)):
        reading = vram.query_nvidia_smi_mb()
        if reading is not None:
            vals.append(float(reading))
    return round(statistics.median(vals), 1) if vals else None


# ---------------------------------------------------------------- windowed runtime helpers
def _parse_args(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    opts = {
        "cases": [],       # CASE_KEY=path/to/result.blend
        "partners": {},    # CASE_KEY=path/to/partner_result.blend
        "bg_setup": {},    # CASE_KEY=seconds_float
        "frames": [],
        "synthetic": False,
        "out": "",
        "faults": [],
        "render_frames": 2,
        "skip_preview": False,
    }
    i = 0
    while i < len(args):
        tok = args[i]
        if tok == "--synthetic":
            opts["synthetic"] = True
            i += 1
        elif tok == "--skip-preview":
            opts["skip_preview"] = True
            i += 1
        elif tok == "--out" and i + 1 < len(args):
            opts["out"] = args[i + 1]
            i += 2
        elif tok == "--frames" and i + 1 < len(args):
            opts["frames"].extend(int(x) for x in args[i + 1].split(",") if x.strip())
            i += 2
        elif tok == "--render-frames" and i + 1 < len(args):
            opts["render_frames"] = max(1, int(args[i + 1]))
            i += 2
        elif tok == "--case" and i + 1 < len(args):
            opts["cases"].append(args[i + 1])
            i += 2
        elif tok == "--partner" and i + 1 < len(args):
            k, p = args[i + 1].split("=", 1)
            opts["partners"][k] = p
            i += 2
        elif tok == "--bg-setup" and i + 1 < len(args):
            k, sec = args[i + 1].split("=", 1)
            opts["bg_setup"][k] = float(sec)
            i += 2
        elif tok == "--fault" and i + 1 < len(args):
            opts["faults"].append(args[i + 1])
            i += 2
        else:
            i += 1
    env_faults = os.environ.get(bcommon.FAULTS_ENV, "").strip()
    if env_faults:
        opts["faults"].append(env_faults)
    if not opts["frames"]:
        opts["frames"] = list(bcommon.QUICK_FRAMES)
    return opts


def _view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    win_region = next(r for r in area.regions if r.type == "WINDOW")
    ui_region = next(r for r in area.regions if r.type == "UI")
    return window, area, win_region, ui_region


def _clear_rig_animation(scene, rig):
    """Remove walk, spring, chest, and residual actions/NLA tracks from `rig` so each frame count is clean."""
    from setup_wizard.kyoushvi import chest_bounce, keyops, results, sway_spring, walk_generator

    try:
        sway_spring.remove_sway(rig, "BOTH", scene)
    except Exception as exc:  # noqa: BLE001 - report cleanup issue without hiding bench results
        print("bench cleanup warning (sway): %s" % exc, flush=True)
    try:
        sway_spring.clear_spring(rig, "BOTH")
    except Exception as exc:  # noqa: BLE001
        print("bench cleanup warning (spring): %s" % exc, flush=True)
    try:
        if chest_bounce.chest_bones(rig):
            chest_bounce.clear(rig)
    except Exception as exc:  # noqa: BLE001
        print("bench cleanup warning (chest): %s" % exc, flush=True)
    try:
        walk_generator.clear_walk(rig, scene)
    except Exception as exc:  # noqa: BLE001
        print("bench cleanup warning (walk): %s" % exc, flush=True)

    for key in (results.WALK, results.SPRING, results.CHEST, results.DANCE, results.IDLE):
        results.forget(rig, key)
    if rig.animation_data is not None:
        for track in list(rig.animation_data.nla_tracks):
            rig.animation_data.nla_tracks.remove(track)
        if rig.animation_data.action is not None:
            rig.animation_data.action = None
    for prop in list(rig.keys()):
        if prop.startswith("ky_ledger") or prop.endswith("_record"):
            del rig[prop]
    # Reset pose bone transforms to rest
    for pb in rig.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    keyops.fcurves(rig)
    scene.frame_set(1)


def _load_partner_rig(scene, partner_blend, target_rig):
    """Load only the partner character's armature object (read-only, 0 textures) for Copy Motion benchmarking."""
    if partner_blend is None or not Path(partner_blend).is_file():
        # Synthetic fallback: duplicate the target armature cleanly
        dup_data = target_rig.data.copy()
        dup = bpy.data.objects.new(target_rig.name + "_BenchSource", dup_data)
        scene.collection.objects.link(dup)
        dup["gacha_game"] = target_rig.get("gacha_game", "WUTHERING_WAVES")
        dup["gacha_character"] = str(target_rig.get("gacha_character", "Hero")) + "_Src"
        dup.location = (1.5, 0.0, 0.0)
        return dup, [dup]

    existing_objs = set(bpy.data.objects)
    with bpy.data.libraries.load(str(partner_blend), link=False) as (data_from, data_to):
        rig_names = [n for n in data_from.objects if n.startswith("RIG-") or "Rig" in n or "Armature" in n]
        if not rig_names:
            arm_set = set(data_from.armatures)
            rig_names = [n for n in data_from.objects if n in arm_set]
        data_to.objects = rig_names[:2]

    loaded = [obj for obj in (data_to.objects or []) if obj is not None]
    armatures = [obj for obj in loaded if obj.type == "ARMATURE"]
    extras = [obj for obj in bpy.data.objects if obj not in existing_objs and obj not in armatures]
    for obj in extras:
        bpy.data.objects.remove(obj, do_unlink=True)
    if not armatures:
        # Fallback to duplicate if partner naming differed
        return _load_partner_rig(scene, None, target_rig)

    source = armatures[0]
    for extra_arm in armatures[1:]:
        bpy.data.objects.remove(extra_arm, do_unlink=True)
    if source.name not in scene.collection.objects:
        scene.collection.objects.link(source)
    source.location = (1.5, 0.0, 0.0)
    source.hide_viewport = False
    source.hide_set(False)
    return source, [source]


def _remove_partner_objects(objs):
    for obj in objs:
        if obj is not None and obj.name in bpy.data.objects:
            arm_data = obj.data if obj.type == "ARMATURE" else None
            bpy.data.objects.remove(obj, do_unlink=True)
            if arm_data is not None and arm_data.users == 0 and arm_data.name in bpy.data.armatures:
                bpy.data.armatures.remove(arm_data)


class WindowedBenchmark:
    """Timer-driven state machine running the full P0-08 benchmark matrix in windowed Blender 5.2."""

    def __init__(self, opts):
        self.opts = opts
        self.out_dir = Path(opts["out"]).resolve() if opts["out"] else Path(tempfile.mkdtemp(prefix="p0_08_out_"))
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.render_dir = Path(tempfile.mkdtemp(prefix="p0_08_render_"))
        self.results = []
        self.rows = []
        self.started = time.perf_counter()
        self.timeout_s = 3000.0

        self.faults = bcommon.parse_faults(opts["faults"])
        self.fault_restorers = []

        self.char_queue = []
        if opts["synthetic"]:
            self.char_queue.append({
                "key": "SYNTHETIC",
                "character": "Hero",
                "game": "SYNTHETIC",
                "path": None,
                "partner": None,
                "bg_setup_s": 0.0,
            })
        else:
            for spec in opts["cases"]:
                key, path_str = spec.split("=", 1)
                info = bcommon.ALL_CASES.get(key, {"character": key, "game": key})
                partner_path = opts["partners"].get(key)
                self.char_queue.append({
                    "key": key,
                    "character": info["character"],
                    "game": info["game"],
                    "path": Path(path_str),
                    "partner": Path(partner_path) if partner_path else None,
                    "bg_setup_s": float(opts["bg_setup"].get(key, 0.0)),
                })

        self.current = None
        self.rig = None
        self.frames_left = []
        self.cur_frames = 0
        self.cur_row = {}
        self.char_shared = {}
        self.vram_baseline_mb = None
        self.vram_peak_mb = None

        self._rebake_t0 = 0.0
        self._rebake_done_t = None
        self._rebake_orig_start = None
        self._fps_stage = ""
        self._fps_started = 0.0
        self._smooth_frames = 0
        self._smooth_started = 0.0
        self._smooth_measure_t = None
        self._smooth_handler = None
        self._auto_info = {}
        self.step = self.init_checks

    def check(self, name, ok, detail=""):
        text = str(detail)[:400]
        self.results.append({"name": name, "ok": bool(ok), "detail": text})
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text != "" else ""), flush=True)

    def _cleanup_faults(self):
        for restore in reversed(self.fault_restorers):
            try:
                restore()
            except Exception as exc:  # noqa: BLE001
                print("bench: fault cleanup warning: %s" % exc, flush=True)
        self.fault_restorers.clear()

    def _uninstall_rebake_hook(self):
        if self._rebake_orig_start is not None:
            from setup_wizard.kyoushvi import jobs

            jobs.start = self._rebake_orig_start
            self._rebake_orig_start = None

    def _uninstall_smooth_handler(self):
        if self._smooth_handler is not None:
            if self._smooth_handler in bpy.app.handlers.frame_change_post:
                bpy.app.handlers.frame_change_post.remove(self._smooth_handler)
            self._smooth_handler = None

    def finish(self):
        self._uninstall_smooth_handler()
        self._uninstall_rebake_hook()
        self._cleanup_faults()
        import shutil
        shutil.rmtree(self.render_dir, ignore_errors=True)

        user_cfg = os.environ.get("BLENDER_USER_CONFIG", "")
        pref_path = Path(user_cfg) / "userpref.blend" if user_cfg else None
        pref_exists = bool(pref_path and pref_path.exists())
        self.check(
            "P0-08 userpref.blend was never written",
            not pref_exists,
            str(pref_path) if pref_exists else "clean",
        )

        import setup_wizard
        origin = str(Path(setup_wizard.__file__).resolve().parent)
        raw_path = self.out_dir / "bench_raw.json"
        raw_payload = {
            "blender_version": bpy.app.version_string,
            "addon_origin": origin,
            "faults": [list(f) for f in self.faults],
            "rows": self.rows,
            "checks": self.results,
        }
        raw_path.write_text(json.dumps(raw_payload, indent=2), encoding="utf-8")

        failed = [r["name"] for r in self.results if not r["ok"]]
        print(
            "P0-08 measure: %d rows, %d passed, %d failed (raw: %s)"
            % (len(self.rows), len(self.results) - len(failed), len(failed), raw_path),
            flush=True,
        )
        sys.stdout.flush()
        os._exit(1 if failed or not self.rows else 0)

    def __call__(self):
        if time.perf_counter() - self.started > self.timeout_s:
            self.check("P0-08 benchmark finished within timeout", False, "timeout at %s" % self.step.__name__)
            self.finish()
        try:
            return self.step()
        except Exception as exc:  # noqa: BLE001
            self.check(
                "P0-08 no unhandled exception in %s" % self.step.__name__,
                False,
                "%s: %s\n%s" % (type(exc).__name__, exc, traceback.format_exc()),
            )
            self.finish()

    def init_checks(self):
        import setup_wizard
        origin = Path(setup_wizard.__file__).resolve().parent
        ok_origin, origin_detail = wcommon.verify_addon_origin(origin, ROOT)
        self.check("P0-08 add-on loaded from this checkout", ok_origin, origin_detail)
        bpy.context.preferences.system.use_region_overlap = False
        self.step = self.next_character
        return 0.2

    def next_character(self):
        self._uninstall_rebake_hook()
        self._cleanup_faults()
        if not self.char_queue:
            self.finish()
        self.current = self.char_queue.pop(0)
        self.char_shared = {}
        self.rig = None

        # Start from a clean empty scene so VRAM baseline and setup append are realistic.
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.context.preferences.system.use_region_overlap = False
        self.vram_baseline_mb = query_vram_median_mb(samples=3)
        self.vram_peak_mb = self.vram_baseline_mb

        # Install seeded faults now (after homefile reset) so setup/walk/spring/sidebar/render hooks are active.
        if self.faults:
            self.fault_restorers = apply_faults(self.faults)

        self.step = self.load_and_measure_setup
        return 0.3

    def load_and_measure_setup(self):
        """Load the character via real setup main-thread append/hooks to measure setup_s + setup_longest_stall_s."""
        scene = bpy.context.scene
        path = self.current["path"]

        if path is None:
            from tools.kyoushvi.qa import invariants

            work = self.out_dir / "_synthetic_work"
            work.mkdir(parents=True, exist_ok=True)
            t0 = time.perf_counter()
            invariants.build_characters(work)
            blend = invariants.base_file(work, 30, seeded=False)
            bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False)
            if _EXTRA_SLEEP_MS["setup"] > 0:
                time.sleep(_EXTRA_SLEEP_MS["setup"] / 1000.0)
            stall = time.perf_counter() - t0
            self.char_shared["setup_s"] = round(stall, 3)
            self.char_shared["setup_longest_stall_s"] = round(stall, 3)
        else:
            from setup_wizard.kyoushvi import hooks
            from setup_wizard.services.isolation import isolation_service

            status_path = path.parent / "status.json"
            job_path = path.parent / "job.json"
            status_data = {}
            job_data = {}
            if status_path.is_file():
                try:
                    status_data = json.loads(status_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    status_data = {}
            if job_path.is_file():
                try:
                    job_data = json.loads(job_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    job_data = {}

            t0 = time.perf_counter()
            rig_stats = isolation_service.append_result(
                str(path),
                manifest_collections=status_data.get("collections") or None,
                manifest_loose_objects=status_data.get("loose_objects") or None,
                target_scene=scene,
                game_type=self.current["game"],
                character_directory=job_data.get("character_directory", ""),
            )
            t_append = time.perf_counter() - t0

            t1 = time.perf_counter()
            hooks.after_append(bpy.context, scene, rig_stats)
            t_after = time.perf_counter() - t1

            t2 = time.perf_counter()
            hooks.finish_setup(bpy.context, scene, "Setup completed successfully.")
            if _EXTRA_SLEEP_MS["setup"] > 0:
                time.sleep(_EXTRA_SLEEP_MS["setup"] / 1000.0)
            t_finish = time.perf_counter() - t2

            main_total = t_append + t_after + t_finish
            longest_stall = max(t_append, t_after, t_finish)
            bg_s = float(self.current.get("bg_setup_s") or 0.0)
            self.char_shared["setup_s"] = round(bg_s + main_total, 2)
            self.char_shared["setup_longest_stall_s"] = round(longest_stall, 3)
            self.char_shared["setup_detail"] = {
                "bg_s": round(bg_s, 2),
                "append_s": round(t_append, 3),
                "after_append_s": round(t_after, 3),
                "finish_setup_s": round(t_finish, 3),
            }

        self.step = self.prepare_viewport
        return 0.6

    def prepare_viewport(self):
        from setup_wizard.kyoushvi import animate_ui, shorts_ready, vram
        from setup_wizard.kyoushvi import performance_mode as pm

        bpy.context.preferences.system.use_region_overlap = False
        window, area, win_region, _ui_region = _view3d()
        for val in ("PRESS", "RELEASE"):
            window.event_simulate(type="ESC", value=val)

        space = area.spaces.active
        space.show_region_ui = True
        space.shading.type = "RENDERED" if self.current["game"] != "SYNTHETIC" else "MATERIAL"

        scene = bpy.context.scene
        rigs = pm.find_characters(scene)
        self.check(
            "P0-08 %s character rig loaded" % self.current["character"],
            bool(rigs),
            [r.name for r in rigs],
        )
        if not rigs:
            self.step = self.next_character
            return 0.2
        self.rig = rigs[0]
        animate_ui.pick_character(bpy.context, self.rig)
        animate_ui.show_tab(bpy.context, "BODY")

        # Frame character in 3D view & configure 9:16 shot for render benchmark
        meshes = pm.character_meshes(scene, [self.rig])
        if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
            with bpy.context.temp_override(window=window, area=area, region=win_region):
                bpy.ops.object.mode_set(mode="OBJECT")
        for obj in scene.objects:
            obj.select_set(obj in meshes or obj == self.rig)
        with bpy.context.temp_override(window=window, area=area, region=win_region):
            bpy.ops.view3d.view_selected()

        shorts_ready.make_shot_ready(scene, "9:16", "FULL", fps=30, fast=False)
        est = vram.estimate_scene(scene)
        self.char_shared["vram_est_mb"] = round(est["texture_bytes"] / (1024 * 1024), 1)
        area.tag_redraw()

        self.step = self.measure_render_and_vram
        return 1.2

    def measure_render_and_vram(self):
        """Measure 9:16 EEVEE render s/frame and peak nvidia-smi VRAM delta under the GPU lock."""
        scene = bpy.context.scene
        char = self.current["character"]
        n_frames = int(self.opts["render_frames"])

        # Sample viewport Full look VRAM after initial draw
        cur_vp = query_vram_median_mb(samples=1)
        if cur_vp is not None:
            self.vram_peak_mb = max(self.vram_peak_mb or cur_vp, cur_vp)

        scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_percentage = 100
        scene.render.image_settings.media_type = "IMAGE"
        scene.render.image_settings.file_format = "PNG"

        t0 = time.perf_counter()
        for f in range(1, n_frames + 1):
            scene.frame_set(f)
            scene.render.filepath = str(self.render_dir / ("%s_r%02d.png" % (char, f)))
            bpy.ops.render.render(write_still=True)
            if _EXTRA_SLEEP_MS["render"] > 0:
                time.sleep(_EXTRA_SLEEP_MS["render"] / 1000.0)
            cur = query_vram_median_mb(samples=1)
            if cur is not None:
                self.vram_peak_mb = max(self.vram_peak_mb or cur, cur)
        render_s_per_frame = (time.perf_counter() - t0) / max(1, n_frames)

        vram_delta = None
        if self.vram_baseline_mb is not None and self.vram_peak_mb is not None:
            vram_delta = round(max(0.0, self.vram_peak_mb - self.vram_baseline_mb), 1)

        self.char_shared["render_s_per_frame"] = round(render_s_per_frame, 3)
        self.char_shared["vram_delta_mb"] = vram_delta
        self.char_shared["vram_baseline_mb"] = self.vram_baseline_mb
        self.char_shared["vram_peak_mb"] = self.vram_peak_mb
        self.char_shared["smooth_full_look_fps"] = None
        self.char_shared["auto_switch_s"] = None
        self.char_shared["preview_450_s"] = None

        self.step = self.start_x02_checks
        return 0.3

    def _stop_playback(self):
        window, area, win_region, _ui_region = _view3d()
        if window.screen.is_animation_playing:
            with bpy.context.temp_override(window=window, area=area, region=win_region, screen=window.screen):
                bpy.ops.screen.animation_cancel(restore_frame=False)

    def start_x02_checks(self):
        """Measure X-02 Smooth Full Look FPS, Auto switch time, and 450-frame Preview Video once per character."""
        from setup_wizard.kyoushvi import animate_ui, look, song
        from setup_wizard.kyoushvi import performance_mode as pm

        scene = bpy.context.scene
        window, area, win_region, _ui_region = _view3d()
        animate_ui.pick_character(bpy.context, self.rig)
        scene.frame_start = 1
        scene.frame_end = 450
        scene.frame_current = 1
        scene.render.fps, scene.render.fps_base = 30, 1.0
        scene.ky_walk_style = "CASUAL"
        scene.ky_walk_mode = "IN_PLACE"
        scene.ky_walk_cycles = 12
        bpy.ops.kyoushvi.make_walk_cycle()

        if self.current["game"] != "SYNTHETIC" and not self.opts["skip_preview"]:
            wav_path = _write_song_wav(self.render_dir / ("%s_song_15s.wav" % self.current["character"]), seconds=15.0)
            song.add(scene, str(wav_path))

        space = area.spaces.active
        space.show_region_ui = False
        space.shading.type = "RENDERED" if self.current["game"] != "SYNTHETIC" else "MATERIAL"
        space.region_3d.view_perspective = "CAMERA"
        look.sync_viewport_compositor(scene)

        # 1. Smooth Full Look viewport playback FPS (X-02 ceiling fallback bar: >= 15 fps)
        pm.apply_smooth_full_look(scene)
        scene.render.fps = 240
        scene.sync_mode = "NONE"
        scene.frame_set(1)

        self._uninstall_smooth_handler()
        self._smooth_frames = 0

        @bpy.app.handlers.persistent
        def _count_smooth(*_args):
            self._smooth_frames += 1

        self._smooth_handler = _count_smooth
        bpy.app.handlers.frame_change_post.append(self._smooth_handler)
        self._smooth_started = time.perf_counter()
        self._smooth_measure_t = None
        with bpy.context.temp_override(window=window, area=area, region=win_region, screen=window.screen):
            bpy.ops.screen.animation_play()
        self.step = self.wait_smooth_fps
        return 0.1

    def wait_smooth_fps(self):
        from setup_wizard.kyoushvi import performance_mode as pm

        now = time.perf_counter()
        if self._smooth_measure_t is None:
            if now - self._smooth_started >= 0.8:
                self._smooth_measure_t = now
                self._smooth_frames = 0
            return 0.1
        elapsed = now - self._smooth_measure_t
        if elapsed < 2.5:
            return 0.1

        count = self._smooth_frames
        self._stop_playback()
        self._uninstall_smooth_handler()
        fps = round(count / elapsed, 2) if elapsed > 0 else 0.0
        self.char_shared["smooth_full_look_fps"] = fps

        # 2. Live Auto mode switch time (< 0.3 s play->Fast and stop->Full)
        scene = bpy.context.scene
        scene.render.fps = 30
        scene.sync_mode = "NONE"
        scene.ky_perf_auto = True
        window, area, win_region, _ui_region = _view3d()
        t0 = time.perf_counter()
        with bpy.context.temp_override(window=window, area=area, region=win_region, screen=window.screen):
            bpy.ops.screen.animation_play()
        dt_play = time.perf_counter() - t0
        self._auto_info = {"dt_play": dt_play, "fast_on": pm.is_enabled(scene)}
        self.step = self.wait_auto_stop
        return 0.6

    def wait_auto_stop(self):
        from setup_wizard.kyoushvi import performance_mode as pm

        scene = bpy.context.scene
        t1 = time.perf_counter()
        self._stop_playback()
        dt_stop = time.perf_counter() - t1
        full_back = not pm.is_enabled(scene)
        scene.ky_perf_auto = False

        extra_s = float(_EXTRA_SLEEP_MS.get("auto", 0.0)) / 1000.0
        if self._auto_info.get("fast_on") and full_back:
            self.char_shared["auto_switch_s"] = round(max(self._auto_info["dt_play"], dt_stop) + extra_s, 4)
        else:
            self.char_shared["auto_switch_s"] = 99.0

        self.step = self.run_preview_video
        return 0.2

    def run_preview_video(self):
        from setup_wizard.kyoushvi import preview_video, song
        from setup_wizard.kyoushvi import performance_mode as pm

        scene = bpy.context.scene
        char = self.current["character"]
        if self.current["game"] != "SYNTHETIC" and not self.opts["skip_preview"]:
            scene.frame_start = 1
            scene.frame_end = 450
            scene.render.fps = 30
            info = preview_video.render_preview(
                scene, context=bpy.context, scale_percent=50, out_dir=str(self.render_dir / char),
            )
            self.char_shared["preview_450_s"] = round(float(info["elapsed_s"]), 2)
            song.remove(scene)

        pm.reset_full_viewport_overrides(scene)
        _win, area, _win_reg, _ui_reg = _view3d()
        area.spaces.active.show_region_ui = True

        self.frames_left = list(self.opts["frames"])
        self.step = self.next_frame_count
        return 0.3

    def next_frame_count(self):
        if not self.frames_left:
            self.step = self.next_character
            return 0.2
        self.cur_frames = int(self.frames_left.pop(0))
        scene = bpy.context.scene
        from setup_wizard.kyoushvi import activity
        activity.clear()
        _clear_rig_animation(scene, self.rig)
        scene.render.fps, scene.render.fps_base = 30, 1.0
        scene.frame_start = 1
        scene.frame_end = self.cur_frames
        scene.frame_current = 1

        self.cur_row = {
            "character": self.current["character"],
            "game": self.current["game"],
            "frames": self.cur_frames,
            "setup_s": self.char_shared["setup_s"],
            "setup_longest_stall_s": self.char_shared["setup_longest_stall_s"],
            "vram_delta_mb": self.char_shared["vram_delta_mb"],
            "render_s_per_frame": self.char_shared["render_s_per_frame"],
            "smooth_full_look_fps": self.char_shared["smooth_full_look_fps"],
            "auto_switch_s": self.char_shared["auto_switch_s"],
            "preview_450_s": self.char_shared["preview_450_s"],
        }
        self.step = self.measure_walk_and_spring
        return 0.2

    def measure_walk_and_spring(self):
        """Measure Make Walk click-to-done and Make Spring ms/frame over 1..N, then kick off auto re-bake."""
        from setup_wizard.kyoushvi import animate_ui, jobs, sway_spring

        scene = bpy.context.scene
        window, area, _win_region, ui_region = _view3d()
        animate_ui.pick_character(bpy.context, self.rig)
        animate_ui.show_tab(bpy.context, "BODY")

        # 1. Make Walk click-to-done (fresh rig, no spring yet)
        scene.frame_current = 1
        scene.ky_walk_style = "CASUAL"
        scene.ky_walk_mode = "IN_PLACE"
        scene.ky_walk_cycles = 3
        with bpy.context.temp_override(window=window, area=area, region=ui_region):
            t0 = time.perf_counter()
            walk_res = bpy.ops.kyoushvi.make_walk_cycle("INVOKE_DEFAULT")
            walk_s = time.perf_counter() - t0
        self.cur_row["make_walk_s"] = round(walk_s, 4)
        self.check(
            "P0-08 %s %df Make Walk succeeded" % (self.current["character"], self.cur_frames),
            walk_res == {"FINISHED"},
            "%.4fs" % walk_s,
        )

        # 2. Make Spring ms/frame over 1..N (Both, Collide=True on real chars, False on synthetic with no meshes)
        scene.ky_motion_target = "BOTH"
        scene.ky_spring_collide = self.current["game"] != "SYNTHETIC"
        t0 = time.perf_counter()
        job = sway_spring.make_spring_job(bpy.context, self.rig, "BOTH", record=True, frame_range=(1, self.cur_frames))
        jobs.run_sync(job, context=bpy.context)
        spring_ms_per_f = ((time.perf_counter() - t0) * 1000.0) / max(1, self.cur_frames)
        self.cur_row["make_spring_ms_per_frame"] = round(spring_ms_per_f, 3)

        # 3. Auto re-bake after a Motion change (Make Walk ~104 frames mid-shot, runs as modal job in window)
        self._rebake_done_t = None
        orig_start = jobs.start
        self._rebake_orig_start = orig_start

        def _hooked_start(ctx, pending_job, *args, **kwargs):
            self._rebake_t0 = time.perf_counter()
            orig_commit = pending_job.commit

            def _timed_commit(c_ctx, val):
                out = orig_commit(c_ctx, val) if orig_commit is not None else val
                self._rebake_done_t = time.perf_counter()
                return out

            pending_job.commit = _timed_commit
            res = orig_start(ctx, pending_job, *args, **kwargs)
            if not jobs.busy() and self._rebake_done_t is None:
                self._rebake_done_t = time.perf_counter()
            return res

        jobs.start = _hooked_start
        scene.frame_current = min(300, max(1, self.cur_frames // 3))
        scene.ky_walk_style = "CASUAL"
        scene.ky_walk_mode = "FORWARD"
        scene.ky_walk_cycles = 3
        self._rebake_t0 = time.perf_counter()
        with bpy.context.temp_override(window=window, area=area, region=ui_region):
            bpy.ops.kyoushvi.make_walk_cycle("INVOKE_DEFAULT")

        self.step = self.wait_auto_rebake
        return 0.05

    def wait_auto_rebake(self):
        from setup_wizard.kyoushvi import jobs

        if jobs.busy() and (time.perf_counter() - self._rebake_t0) < 300.0:
            return 0.05
        done_t = self._rebake_done_t if self._rebake_done_t is not None else time.perf_counter()
        rebake_s = max(0.0, done_t - self._rebake_t0)
        self._uninstall_rebake_hook()
        self.cur_row["auto_rebake_s"] = round(rebake_s, 3)

        # 4. Sidebar draw ms (Animate tab, separate from Activity) and Activity draw ms
        window, area, _win_region, ui_region = _view3d()
        bpy.context.scene.ky_tab = "BODY"
        with bpy.context.temp_override(window=window, area=area, region=ui_region):
            sb_ms = measure_sidebar_draw_ms(bpy.context, runs=7, open_all=True, include_activity=False, warmup=2)
            act_ms = measure_activity_draw_ms(bpy.context, runs=7, warmup=2)
        self.cur_row["sidebar_draw_ms"] = sb_ms
        self.cur_row["activity_draw_ms"] = act_ms

        # 5. Start Playback FPS measurement (Full look first, then Fast preview)
        self._fps_stage = "full"
        self.step = self.start_fps
        return 0.2

    def start_fps(self):
        from setup_wizard.kyoushvi import performance_mode_ui as pm_ui

        scene = bpy.context.scene
        window, area, win_region, _ui_region = _view3d()
        fast = self._fps_stage == "fast"
        pm_ui.switch(scene, fast)
        scene.ky_perf_last_fps = 0.0
        self._fps_started = time.perf_counter()
        with bpy.context.temp_override(window=window, area=area, region=win_region, screen=window.screen):
            bpy.ops.kyoushvi.measure_playback_fps("INVOKE_DEFAULT")
        self.step = self.wait_fps
        return 0.5

    def wait_fps(self):
        from setup_wizard.kyoushvi import performance_mode_ui as pm_ui

        scene = bpy.context.scene
        window = bpy.context.window_manager.windows[0]
        elapsed = time.perf_counter() - self._fps_started
        if (window.screen.is_animation_playing or scene.ky_perf_last_fps <= 0.0) and elapsed < 25.0:
            return 0.3
        fps = round(float(scene.ky_perf_last_fps), 2)
        if self._fps_stage == "full":
            self.cur_row["full_look_fps"] = fps
            self._fps_stage = "fast"
            self.step = self.start_fps
            return 0.3
        self.cur_row["fast_preview_fps"] = fps
        pm_ui.switch(scene, False)
        self.step = self.measure_copy_motion
        return 0.2

    def measure_copy_motion(self):
        """Measure Copy Motion ms/frame (IK, hair=False) from real partner rig over 1..N."""
        from setup_wizard.kyoushvi import animate_ui, copy_motion, jobs

        scene = bpy.context.scene
        source_rig, temp_objs = _load_partner_rig(scene, self.current["partner"], self.rig)
        try:
            # Give source rig walking animation across 1..N so Copy Motion solves real moving frames.
            animate_ui.pick_character(bpy.context, source_rig)
            scene.frame_current = 1
            scene.ky_walk_style = "CASUAL"
            scene.ky_walk_mode = "IN_PLACE"
            scene.ky_walk_cycles = max(3, min(60, int(round(self.cur_frames / 34.0))))
            bpy.ops.kyoushvi.make_walk_cycle()

            animate_ui.pick_character(bpy.context, self.rig)
            t0 = time.perf_counter()
            job = copy_motion.copy_job(
                bpy.context,
                source_rig,
                self.rig,
                1,
                self.cur_frames,
                body=True,
                face=False,
                move=True,
                hair=False,
                limbs="IK",
            )
            jobs.run_sync(job, context=bpy.context)
            copy_ms_per_f = ((time.perf_counter() - t0) * 1000.0) / max(1, self.cur_frames)
            self.cur_row["copy_motion_ms_per_frame"] = round(copy_ms_per_f, 3)
        finally:
            _remove_partner_objects(temp_objs)
            animate_ui.pick_character(bpy.context, self.rig)

        self.rows.append(dict(self.cur_row))
        self.check(
            "P0-08 %s %df benchmark measured" % (self.current["character"], self.cur_frames),
            True,
            "spring=%.2fms/f rebake=%.2fs walk=%.3fs copy=%.2fms/f sb=%.2fms act=%.2fms "
            "fps=%.1f/smooth=%s/fast=%.1f auto=%ss prev450=%ss "
            "setup=%.1fs(stall=%.2fs) vram=%sMB render=%.2fs/f" % (
                self.cur_row["make_spring_ms_per_frame"],
                self.cur_row["auto_rebake_s"],
                self.cur_row["make_walk_s"],
                self.cur_row["copy_motion_ms_per_frame"],
                self.cur_row["sidebar_draw_ms"],
                self.cur_row.get("activity_draw_ms") or 0.0,
                self.cur_row["full_look_fps"],
                self.cur_row.get("smooth_full_look_fps"),
                self.cur_row["fast_preview_fps"],
                self.cur_row.get("auto_switch_s"),
                self.cur_row.get("preview_450_s"),
                self.cur_row["setup_s"],
                self.cur_row["setup_longest_stall_s"],
                self.cur_row["vram_delta_mb"],
                self.cur_row["render_s_per_frame"],
            ),
        )
        self.step = self.next_frame_count
        return 0.2


def _run_main():
    import addon_utils

    def _reraise(error):
        raise error

    addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)
    opts = _parse_args(sys.argv)
    bpy.app.timers.register(WindowedBenchmark(opts), first_interval=0.5, persistent=True)


if __name__ == "__main__":
    _run_main()
