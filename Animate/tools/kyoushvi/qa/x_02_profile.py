# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-02 Full look profiler in a real Blender window (PERF-03).

Measures each Full look cost separately on the real harness characters (Changli, Yvonne, Nanally)
under the shared GPU lock (E:/Keshii/Dev/wt/.gpu.lock) and isolated Blender config:
  - Geometry Nodes outlines
  - Geometry Nodes light/face vectors
  - EEVEE shadows (off vs 0.25 resolution scale)
  - EEVEE ray tracing
  - Viewport compositor
  - Combinations, Material Preview, and Fast preview ceiling
  - Fast preview enable/disable switch time (for Auto mode < 0.3 s budget)

Run from repo root:
    python tools/kyoushvi/qa/x_02_profile.py
    python tools/kyoushvi/qa/x_02_profile.py --cases WUTHERING_WAVES
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

VARIANTS = (
    "full_rendered",
    "no_outlines",
    "no_gn_vectors",
    "no_all_gn",
    "no_shadows",
    "low_shadows",
    "no_raytracing",
    "no_compositor",
    "combo_eevee_comp",
    "combo_no_outlines_eevee_comp",
    "combo_no_gn_eevee_comp",
    "full_material",
    "material_no_gn",
    "fast_preview",
)


def _run_host(argv=None):
    from tools.kyoushvi.windowed import common as wc
    from tools.kyoushvi.windowed.lock import GpuLock

    parser = argparse.ArgumentParser(description="Profile Full look costs on real harness characters.")
    parser.add_argument("--cases", nargs="+", default=list(wc.CORE_CASES), choices=list(wc.ALL_CASES))
    parser.add_argument("--harness-dir", default=None)
    parser.add_argument("--blender", default=wc.DEFAULT_BLENDER)
    parser.add_argument("--out", default=str(REPO_ROOT / "tools" / "kyoushvi" / "out" / "x_02_profile.json"))
    parser.add_argument("--warmup", type=float, default=0.8)
    parser.add_argument("--seconds", type=float, default=2.0)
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
    with tempfile.TemporaryDirectory(prefix="x02_profile_") as tmp:
        tmp_path = Path(tmp)
        spec_path = tmp_path / "profile_spec.json"
        spec_path.write_text(
            json.dumps({
                "cases": cases_payload,
                "out": str(out_path),
                "warmup": args.warmup,
                "seconds": args.seconds,
            }, indent=2),
            encoding="utf-8",
        )
        env = wc.isolated_blender_env(tmp_path / "profile", REPO_ROOT)
        env["ANIMATE_WINDOWED_SCRIPT"] = str(Path(__file__).resolve())
        env["ANIMATE_X02_PROFILE_SPEC"] = str(spec_path)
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
            print("PROFILE FAILED (rc=%d):\n%s" % (proc.returncode, "\n".join(tail)), file=sys.stderr)
            return 1

    data = json.loads(out_path.read_text(encoding="utf-8"))
    print("X-02 PROFILE COMPLETE -> %s" % out_path)
    _print_table(data)
    return 0


def _print_table(data):
    chars = [c["character"] for c in data.get("results", [])]
    header = "| Variant | " + " | ".join("%s (fps / ms)" % c for c in chars) + " |"
    sep = "|---|" + "|".join("---:" for _ in chars) + "|"
    print(header)
    print(sep)
    for var in VARIANTS:
        cells = []
        for entry in data.get("results", []):
            m = entry.get("variants", {}).get(var)
            if m is None:
                cells.append("-")
            else:
                cells.append("%.2f / %.1f" % (m["fps"], m["ms"]))
        print("| %s | %s |" % (var, " | ".join(cells)))
    print("\nSwitch timings (ms):")
    for entry in data.get("results", []):
        sw = entry.get("switch_ms", {})
        print("  %s: enable=%.1f ms, disable=%.1f ms" % (
            entry["character"], sw.get("enable_ms", -1.0), sw.get("disable_ms", -1.0),
        ))


def _run_blender_worker():
    import addon_utils
    import bpy

    spec = json.loads(Path(os.environ["ANIMATE_X02_PROFILE_SPEC"]).read_text(encoding="utf-8"))
    out_path = Path(spec["out"])
    warmup = float(spec["warmup"])
    measure_s = float(spec["seconds"])

    def _reraise(err):
        raise err

    addon_utils.enable("setup_wizard", default_set=True, handle_error=_reraise)
    from setup_wizard.kyoushvi import animate_ui, look, shorts_ready
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import performance_mode_ui as pm_ui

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

    def _is_outline_mod(mod):
        if mod.type != "NODES":
            return False
        gname = mod.node_group.name.lower() if mod.node_group else ""
        mname = mod.name.lower()
        return any(w in gname or w in mname for w in ("outline", "描边"))

    class Profiler:
        def __init__(self):
            self.queue = list(spec["cases"])
            self.results = []
            self.cur = None
            self.entry = None
            self.base = None
            self.var_queue = []
            self.cur_var = None
            self.started_t = 0.0
            self.measure_t = None
            self.step = self.open_next

        def finish(self, code=0):
            if _count in bpy.app.handlers.frame_change_post:
                bpy.app.handlers.frame_change_post.remove(_count)
            payload = {
                "blender": bpy.app.version_string,
                "results": self.results,
            }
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
                self.finish(0)
            self.cur = self.queue.pop(0)
            self.entry = {
                "character": self.cur["character"],
                "game": self.cur["game"],
                "variants": {},
                "switch_ms": {},
            }
            self.results.append(self.entry)
            bpy.ops.wm.open_mainfile(filepath=self.cur["blend"])
            self.step = self.prepare_char
            return 0.4

        def prepare_char(self):
            scene = bpy.context.scene
            rigs = pm.find_characters(scene)
            if not rigs:
                self.entry["error"] = "no character rig"
                self.step = self.open_next
                return 0.2
            rig = rigs[0]
            animate_ui.pick_character(bpy.context, rig)

            # Put real deforming animation across 1..450 so Blender evaluates meshes every frame.
            scene.frame_start = 1
            scene.frame_end = 450
            scene.frame_current = 1
            scene.ky_walk_style = "CASUAL"
            scene.ky_walk_mode = "IN_PLACE"
            scene.ky_walk_cycles = 12
            bpy.ops.kyoushvi.make_walk_cycle()

            shorts_ready.make_shot_ready(scene, "9:16", "FULL", fps=30, fast=False)
            scene.render.fps = 240
            scene.sync_mode = "NONE"

            window, area, region = _view3d()
            space = area.spaces.active
            space.show_region_ui = False
            space.shading.type = "RENDERED"
            space.region_3d.view_perspective = "CAMERA"
            look.sync_viewport_compositor(scene)

            meshes = pm.character_meshes(scene, [rig])
            outline_mods = []
            vector_mods = []
            for obj in meshes:
                for mod in obj.modifiers:
                    if mod.type != "NODES":
                        continue
                    drv = self._viewport_driver(obj, mod.name)
                    orig_mute = bool(drv.mute) if drv is not None else False
                    if _is_outline_mod(mod):
                        outline_mods.append((obj.name, mod.name, mod.show_viewport, orig_mute))
                    else:
                        vector_mods.append((obj.name, mod.name, mod.show_viewport, orig_mute))

            self.base = {
                "use_shadows": scene.eevee.use_shadows,
                "shadow_resolution_scale": getattr(scene.eevee, "shadow_resolution_scale", 1.0),
                "use_raytracing": scene.eevee.use_raytracing,
                "use_compositor": space.shading.use_compositor,
                "outline_mods": outline_mods,
                "vector_mods": vector_mods,
            }
            self.entry["meta"] = {
                "meshes": len(meshes),
                "outline_mods": len(outline_mods),
                "vector_mods": len(vector_mods),
                "game_compositor": bool(look.game_compositor(scene)),
                "base_shadows": self.base["use_shadows"],
                "base_raytracing": self.base["use_raytracing"],
                "base_compositor": self.base["use_compositor"],
            }

            # Measure raw enable/disable switch timing before variant playback
            t0 = time.perf_counter()
            pm_ui.switch(scene, True)
            t_en = (time.perf_counter() - t0) * 1000.0
            t1 = time.perf_counter()
            pm_ui.switch(scene, False)
            t_dis = (time.perf_counter() - t1) * 1000.0
            self.entry["switch_ms"] = {"enable_ms": round(t_en, 2), "disable_ms": round(t_dis, 2)}

            self.var_queue = list(VARIANTS)
            self.step = self.start_variant
            return 0.4

        def _viewport_driver(self, obj, mod_name):
            if obj.animation_data is None:
                return None
            path = 'modifiers["%s"].show_viewport' % bpy.utils.escape_identifier(mod_name)
            return obj.animation_data.drivers.find(path)

        def _restore_base(self):
            scene = bpy.context.scene
            if pm.is_enabled(scene):
                pm_ui.switch(scene, False)
            _, area, _ = _view3d()
            space = area.spaces.active
            space.shading.type = "RENDERED"
            space.shading.use_compositor = self.base["use_compositor"]
            scene.eevee.use_shadows = self.base["use_shadows"]
            if hasattr(scene.eevee, "shadow_resolution_scale"):
                scene.eevee.shadow_resolution_scale = self.base["shadow_resolution_scale"]
            scene.eevee.use_raytracing = self.base["use_raytracing"]
            scene.sync_mode = "NONE"
            for oname, mname, orig, orig_mute in self.base["outline_mods"] + self.base["vector_mods"]:
                obj = bpy.data.objects.get(oname)
                mod = obj.modifiers.get(mname) if obj else None
                if obj is not None and mod is not None:
                    drv = self._viewport_driver(obj, mname)
                    if drv is not None:
                        drv.mute = orig_mute
                    mod.show_viewport = orig

        def _apply_variant(self, var):
            self._restore_base()
            scene = bpy.context.scene
            _, area, _ = _view3d()
            space = area.spaces.active

            def _set_mods(mod_list, val):
                for oname, mname, _orig, _orig_mute in mod_list:
                    obj = bpy.data.objects.get(oname)
                    mod = obj.modifiers.get(mname) if obj else None
                    if obj is not None and mod is not None:
                        drv = self._viewport_driver(obj, mname)
                        if drv is not None and not val:
                            drv.mute = True
                        mod.show_viewport = val

            if var == "full_rendered":
                pass
            elif var == "no_outlines":
                _set_mods(self.base["outline_mods"], False)
            elif var == "no_gn_vectors":
                _set_mods(self.base["vector_mods"], False)
            elif var == "no_all_gn":
                _set_mods(self.base["outline_mods"], False)
                _set_mods(self.base["vector_mods"], False)
            elif var == "no_shadows":
                scene.eevee.use_shadows = False
            elif var == "low_shadows":
                if hasattr(scene.eevee, "shadow_resolution_scale"):
                    scene.eevee.shadow_resolution_scale = 0.25
            elif var == "no_raytracing":
                scene.eevee.use_raytracing = False
            elif var == "no_compositor":
                space.shading.use_compositor = "DISABLED"
            elif var == "combo_eevee_comp":
                scene.eevee.use_shadows = False
                scene.eevee.use_raytracing = False
                space.shading.use_compositor = "DISABLED"
            elif var == "combo_no_outlines_eevee_comp":
                _set_mods(self.base["outline_mods"], False)
                scene.eevee.use_shadows = False
                scene.eevee.use_raytracing = False
                space.shading.use_compositor = "DISABLED"
            elif var == "combo_no_gn_eevee_comp":
                _set_mods(self.base["outline_mods"], False)
                _set_mods(self.base["vector_mods"], False)
                scene.eevee.use_shadows = False
                scene.eevee.use_raytracing = False
                space.shading.use_compositor = "DISABLED"
            elif var == "full_material":
                space.shading.type = "MATERIAL"
            elif var == "material_no_gn":
                space.shading.type = "MATERIAL"
                _set_mods(self.base["outline_mods"], False)
                _set_mods(self.base["vector_mods"], False)
            elif var == "fast_preview":
                pm_ui.switch(scene, True)
                scene.sync_mode = "NONE"

        def start_variant(self):
            if not self.var_queue:
                self._restore_base()
                self.step = self.open_next
                return 0.2
            self.cur_var = self.var_queue.pop(0)
            self._apply_variant(self.cur_var)
            scene = bpy.context.scene
            scene.frame_set(1)
            if _count not in bpy.app.handlers.frame_change_post:
                bpy.app.handlers.frame_change_post.append(_count)
            frames_seen["count"] = 0
            self.started_t = time.perf_counter()
            self.measure_t = None
            with _override():
                bpy.ops.screen.animation_play()
            self.step = self.wait_variant
            return 0.1

        def wait_variant(self):
            now = time.perf_counter()
            if self.measure_t is None:
                if now - self.started_t >= warmup:
                    self.measure_t = now
                    frames_seen["count"] = 0
                return 0.1
            elapsed = now - self.measure_t
            if elapsed < measure_s:
                return 0.1
            count = frames_seen["count"]
            self.stop_play()
            fps = count / elapsed if elapsed > 0 else 0.0
            ms = 1000.0 / fps if fps > 0 else 0.0
            self.entry["variants"][self.cur_var] = {
                "fps": round(fps, 2),
                "ms": round(ms, 2),
                "frames": count,
                "elapsed": round(elapsed, 3),
            }
            print("PROFILE %s %-30s %.2f fps (%.1f ms)" % (self.cur["character"], self.cur_var, fps, ms), flush=True)
            self.step = self.start_variant
            return 0.15

        def __call__(self):
            try:
                return self.step()
            except Exception as exc:  # noqa: BLE001 - report and abort cleanly
                self.entry["error"] = "%s: %s\n%s" % (type(exc).__name__, exc, traceback.format_exc())
                print("PROFILE ERROR:", self.entry["error"], flush=True)
                self.finish(1)
                return None

    profiler = Profiler()
    bpy.app.timers.register(profiler, first_interval=0.5, persistent=True)


if __name__ == "__main__":
    if os.environ.get("ANIMATE_X02_PROFILE_SPEC"):
        _run_blender_worker()
    else:
        raise SystemExit(_run_host())
