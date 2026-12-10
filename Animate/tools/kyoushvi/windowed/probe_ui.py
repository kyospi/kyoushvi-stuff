# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-06 windowed Blender probe: 280 px sidebar snapshots, section visibility, Make click via event_simulate,
Easing curve card draw check, WuWa evaluated mesh check, and Playback FPS (ENG-V2, UX-15).

Runs inside a real windowed Blender launched by tools/kyoushvi/windowed/runner.py with:
    --factory-startup --enable-event-simulate --window-geometry 0 0 1280 900

Can also be imported in headless Blender tests (tests/kyoushvi/p0_06_windowed_blender.py) to unit-test its
pure helpers (measure_evaluated_meshes, evaluate_mesh_gate, apply_faults, SectionMonitor).
Never saves any .blend file and never writes userpref.blend.
"""
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.windowed import common as wcommon  # noqa: E402

MAJOR_MESH_MIN_VERTS = 1000
SIDEBAR_TARGET = wcommon.TARGET_SIDEBAR_WIDTH
SIDEBAR_TOL = wcommon.SIDEBAR_TOLERANCE_PX


# ---------------------------------------------------------------- reusable helpers (also tested headless)
def measure_evaluated_meshes(scene, rig):
    """Measure raw and depsgraph-evaluated vertex counts for every visible mesh of `rig`.

    Note: WuWa Geometry Nodes modifiers (Light Vectors, WW - Outlines) emit GN instances, so
    `eval_obj.to_mesh()` alone returns 0 while `depsgraph.object_instances` holds the real
    evaluated body and outline meshes. Both direct and instanced counts are recorded honestly.
    """
    from setup_wizard.kyoushvi import performance_mode as pm

    deps = bpy.context.evaluated_depsgraph_get()
    meshes = pm.character_meshes(scene, [rig]) if rig is not None else []
    if not meshes:
        meshes = [
            obj for obj in scene.objects
            if obj.type == "MESH" and not obj.hide_viewport and (rig is None or obj.parent == rig)
        ]

    eval_map = {}
    for obj in meshes:
        if obj.hide_viewport:
            continue
        ev = obj.evaluated_get(deps)
        eval_map[obj.name] = (obj, ev)

    # Sum instanced geometry emitted by Geometry Nodes modifiers keyed by parent evaluated object.
    inst_counts = {name: 0 for name in eval_map}
    ev_to_name = {ev.as_pointer(): name for name, (_obj, ev) in eval_map.items()}
    for inst in deps.object_instances:
        if not inst.is_instance:
            continue
        parent = inst.parent
        if parent is None:
            continue
        owner_name = ev_to_name.get(parent.as_pointer())
        if owner_name is None:
            continue
        mesh = inst.object.to_mesh()
        if mesh is not None:
            inst_counts[owner_name] += len(mesh.vertices)
            inst.object.to_mesh_clear()

    per_mesh = []
    total_raw = 0
    total_direct = 0
    total_inst = 0
    total_eval = 0
    empty_major = []
    for name, (obj, ev) in eval_map.items():
        raw_verts = len(obj.data.vertices)
        mesh = ev.to_mesh()
        direct_verts = len(mesh.vertices) if mesh is not None else 0
        if mesh is not None:
            ev.to_mesh_clear()
        inst_verts = inst_counts.get(name, 0)
        eval_verts = direct_verts + inst_verts
        total_raw += raw_verts
        total_direct += direct_verts
        total_inst += inst_verts
        total_eval += eval_verts
        if raw_verts >= MAJOR_MESH_MIN_VERTS and eval_verts == 0:
            empty_major.append(name)
        per_mesh.append({
            "name": name,
            "raw_verts": raw_verts,
            "direct_eval_verts": direct_verts,
            "instance_eval_verts": inst_verts,
            "eval_verts": eval_verts,
            "modifiers": [md.name for md in obj.modifiers],
        })

    return {
        "mesh_count": len(per_mesh),
        "total_raw_verts": total_raw,
        "total_direct_eval_verts": total_direct,
        "total_instance_eval_verts": total_inst,
        "total_eval_verts": total_eval,
        "empty_major_meshes": empty_major,
        "meshes": per_mesh,
    }


def evaluate_mesh_gate(mesh_report, is_wuwa=False):
    """Return (ok: bool, detail: str) for the P0-06 / ENG-V2 evaluated mesh acceptance check."""
    total_eval = mesh_report.get("total_eval_verts", 0)
    empty_major = mesh_report.get("empty_major_meshes") or []
    prefix = "WuWa" if is_wuwa else "character"
    if total_eval <= 0:
        return False, "%s evaluated meshes have 0 vertices (raw %d)" % (prefix, mesh_report.get("total_raw_verts", 0))
    if empty_major:
        return False, "%s major meshes evaluated to 0 vertices: %s" % (prefix, ", ".join(empty_major))
    return True, "%s evaluated %d vertices (direct %d, instances %d, raw %d)" % (
        prefix,
        total_eval,
        mesh_report.get("total_direct_eval_verts", 0),
        mesh_report.get("total_instance_eval_verts", 0),
        mesh_report.get("total_raw_verts", 0),
    )


def apply_faults(faults):
    """Inject seeded faults in memory and return a list of zero-arg restorer callables."""
    restorers = []
    for kind, target in faults:
        if kind == "hide-section":
            cls = getattr(bpy.types, target, None)
            if cls is None:
                raise ValueError("seeded fault hide-section: unknown panel %r" % target)
            orig_poll = cls.__dict__.get("poll")

            @classmethod
            def _hidden_poll(_cls, _context):
                return False

            cls.poll = _hidden_poll

            def _restore_poll(panel_cls=cls, saved=orig_poll):
                if saved is None:
                    if "poll" in panel_cls.__dict__:
                        delattr(panel_cls, "poll")
                else:
                    panel_cls.poll = saved

            restorers.append(_restore_poll)
        elif kind == "break-curve-card":
            from setup_wizard.kyoushvi import curve_editor

            orig_draw = curve_editor.draw_card

            def _broken_draw(_editor, _layout):
                raise RuntimeError("seeded fault: broken curve_editor.draw_card")

            curve_editor.draw_card = _broken_draw

            def _restore_draw(mod=curve_editor, saved=orig_draw):
                mod.draw_card = saved

            restorers.append(_restore_draw)
    return restorers


class SectionMonitor:
    """Instruments top-level Animate panels to record real draw calls and exceptions during redraws."""

    def __init__(self, panel_ids):
        self.panel_ids = list(panel_ids)
        self.drawn = set()
        self.errors = []
        self._originals = []

    def reset_seen(self):
        self.drawn.clear()
        self.errors.clear()

    def install(self):
        for panel_id in self.panel_ids:
            cls = getattr(bpy.types, panel_id, None)
            if cls is None:
                continue
            for method_name in ("draw_header", "draw"):
                orig = cls.__dict__.get(method_name)
                if orig is None:
                    continue
                self._originals.append((cls, method_name, orig))

                def _make_wrapper(pid, mname, fn):
                    def _wrapped(panel_self, context):
                        self.drawn.add(pid)
                        try:
                            return fn(panel_self, context)
                        except Exception as exc:  # noqa: BLE001 - captured as a tier failure
                            self.errors.append("%s.%s: %s: %s" % (pid, mname, type(exc).__name__, exc))
                            raise

                    return _wrapped

                setattr(cls, method_name, _make_wrapper(panel_id, method_name, orig))

    def uninstall(self):
        for cls, method_name, orig in reversed(self._originals):
            setattr(cls, method_name, orig)
        self._originals.clear()


# ---------------------------------------------------------------- windowed probe runtime
def _parse_probe_args(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    opts = {
        "cases": [],
        "blends": [],
        "synthetic": False,
        "out": "",
        "faults": [],
        "skip_fps": False,
    }
    i = 0
    while i < len(args):
        token = args[i]
        if token == "--synthetic":
            opts["synthetic"] = True
            i += 1
        elif token == "--skip-fps":
            opts["skip_fps"] = True
            i += 1
        elif token == "--out" and i + 1 < len(args):
            opts["out"] = args[i + 1]
            i += 2
        elif token == "--case" and i + 1 < len(args):
            # Format: CASE_KEY=path/to/result.blend
            opts["cases"].append(args[i + 1])
            i += 2
        elif token == "--fault" and i + 1 < len(args):
            opts["faults"].append(args[i + 1])
            i += 2
        else:
            opts["blends"].append(token)
            i += 1
    env_faults = os.environ.get(wcommon.FAULTS_ENV, "").strip()
    if env_faults:
        opts["faults"].append(env_faults)
    return opts


def _view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    win_region = next(r for r in area.regions if r.type == "WINDOW")
    ui_region = next(r for r in area.regions if r.type == "UI")
    return window, area, win_region, ui_region


def _load_rgba_bottom_up(path):
    """Load PNG via Blender as (h, w, 4) float32 array in Blender's bottom-up row order."""
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    buf = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(buf)
    bpy.data.images.remove(image)
    return buf.reshape(height, width, 4)


def _save_rgba_bottom_up(array, out_path):
    """Save (h, w, 4) float32 bottom-up RGBA array to PNG via Blender's image API."""
    height, width = array.shape[:2]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = bpy.data.images.new("_p0_06_crop", width=width, height=height, alpha=True)
    try:
        img.pixels.foreach_set(np.ascontiguousarray(array, dtype=np.float32).ravel())
        img.filepath_raw = str(out_path)
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def _find_tall_primary_button_y(sidebar_bottom_up, ui_region):
    """Fallback button locator: find the vertical centre of the Make Walk button in the sidebar crop.

    On the ANIMATE tab with Reference closed and Motion open at the top, Make Walk is the full-width
    scale_y=1.25 primary button in the Motion section. Returns screen Y coordinate (origin bottom-left).
    """
    h, w = sidebar_bottom_up.shape[:2]
    # Ignore the right-most 26 px category tab strip and outer margins.
    x0 = max(12, int(w * 0.12))
    x1 = max(x0 + 20, w - 40)
    rgb = sidebar_bottom_up[:, x0:x1, :3]
    # Button interiors are uniform grey bands brighter than the dark panel background.
    row_mean = rgb.mean(axis=(1, 2))
    row_std = rgb.std(axis=(1, 2))
    bg = float(np.percentile(row_mean, 25))
    # Scan top-to-bottom in screen coords (high y -> low y) in the upper 70% of the sidebar.
    in_button = (row_mean > bg + 0.04) & (row_std < 0.08)
    runs = []
    y = h - 1
    while y >= int(h * 0.25):
        if in_button[y]:
            end = y
            while y >= 0 and in_button[y]:
                y -= 1
            start = y + 1
            height = end - start + 1
            if 22 <= height <= 36:
                runs.append((start, end, height))
        else:
            y -= 1
    if not runs:
        return None
    # Make Walk is the first 1.25x-tall button below the Animate header (~230 px from top).
    for start, end, _height in runs:
        dist_from_top = h - ((start + end) // 2)
        if 260 <= dist_from_top <= 560:
            return ui_region.y + (start + end) // 2
    start, end, _height = runs[0]
    return ui_region.y + (start + end) // 2


class WindowedProbe:
    """Timer-driven state machine running the full P0-06 checks inside a real Blender window."""

    def __init__(self, opts):
        self.opts = opts
        self.out_dir = Path(opts["out"]).resolve() if opts["out"] else Path(tempfile.mkdtemp(prefix="p0_06_out_"))
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.results = []
        self.char_reports = []
        self.started = time.perf_counter()
        self.timeout_s = 600.0

        self.faults = wcommon.parse_faults(opts["faults"])
        self.fault_restorers = []
        all_panels = sorted({pid for tab in wcommon.EXPECTED_TABS for pid in wcommon.expected_panels_for_tab(tab)})
        self.monitor = SectionMonitor(all_panels)

        self.queue = []
        if opts["synthetic"]:
            self.queue.append({"key": "SYNTHETIC", "character": "Hero", "game": "SYNTHETIC", "path": None})
        else:
            for spec in opts["cases"]:
                key, path_str = spec.split("=", 1)
                info = wcommon.ALL_CASES.get(key, {"character": key, "game": key})
                self.queue.append({
                    "key": key,
                    "character": info["character"],
                    "game": info["game"],
                    "path": Path(path_str),
                })
            for path_str in opts["blends"]:
                p = Path(path_str)
                self.queue.append({"key": p.stem, "character": p.stem, "game": "UNKNOWN", "path": p})

        self.current = None
        self.char_data = {}
        self.tabs_left = []
        self.active_tab = None
        self.drag_attempts = 0
        self.cat_scan_ys = []
        self.hover_scan_ys = []
        self.make_click_xy = None
        self.make_walk_before = False
        self.curve_calls = 0
        self.curve_errors = []
        self._orig_curve_draw = None
        self.fps_stage = ""
        self.fps_started = 0.0
        self.step = self.init_checks

    def check(self, name, ok, detail=""):
        text = str(detail)[:400]
        self.results.append({"name": name, "ok": bool(ok), "detail": text})
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text != "" else ""), flush=True)

    def _cleanup_faults(self):
        self.monitor.uninstall()
        for restore in reversed(self.fault_restorers):
            try:
                restore()
            except Exception as exc:  # noqa: BLE001 - report cleanup problem without masking test results
                print("windowed probe: fault cleanup warning: %s" % exc, flush=True)
        self.fault_restorers.clear()

    def finish(self):
        self._cleanup_faults()
        # Verify userpref.blend was never created in the isolated BLENDER_USER_CONFIG
        user_cfg = os.environ.get("BLENDER_USER_CONFIG", "")
        pref_path = Path(user_cfg) / "userpref.blend" if user_cfg else None
        pref_exists = bool(pref_path and pref_path.exists())
        self.check(
            "P0-06 userpref.blend was never written",
            not pref_exists,
            str(pref_path) if pref_exists else "clean",
        )

        failed = [r["name"] for r in self.results if not r["ok"]]
        import setup_wizard
        stamp = wcommon.make_stamp(
            ROOT,
            bpy.app.version_string,
            addon_origin=Path(setup_wizard.__file__).resolve().parent,
        )
        report = {
            "harness": stamp,
            "ok": not failed and bool(self.results),
            "passed": len(self.results) - len(failed),
            "failed": len(failed),
            "faults": [list(f) for f in self.faults],
            "characters": self.char_reports,
            "results": self.results,
        }
        report_path = self.out_dir / "windowed_report.json"
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(
            "P0-06 windowed: %d passed, %d failed (report: %s)"
            % (report["passed"], report["failed"], report_path),
            flush=True,
        )
        sys.stdout.flush()
        os._exit(1 if failed or not self.results else 0)

    def __call__(self):
        if time.perf_counter() - self.started > self.timeout_s:
            self.check("P0-06 windowed run finished within timeout", False, "timeout at %s" % self.step.__name__)
            self.finish()
        try:
            return self.step()
        except Exception as exc:  # noqa: BLE001 - reported as FAIL and exited cleanly
            self.check(
                "P0-06 no unhandled exception in %s" % self.step.__name__,
                False,
                "%s: %s\n%s" % (type(exc).__name__, exc, traceback.format_exc()),
            )
            self.finish()

    def init_checks(self):
        import setup_wizard
        origin = Path(setup_wizard.__file__).resolve().parent
        ok_origin, origin_detail = wcommon.verify_addon_origin(origin, ROOT)
        self.check("P0-06 add-on loaded from this checkout", ok_origin, origin_detail)
        bpy.context.preferences.system.use_region_overlap = False
        self.check(
            "P0-06 region overlap disabled in memory",
            bpy.context.preferences.system.use_region_overlap is False,
            bpy.context.preferences.system.use_region_overlap,
        )
        self.step = self.open_next
        return 0.2

    def open_next(self):
        if not self.queue:
            self.finish()
        self.current = self.queue.pop(0)
        self.char_data = {
            "key": self.current["key"],
            "character": self.current["character"],
            "game": self.current["game"],
            "blend": str(self.current["path"]) if self.current["path"] else "synthetic",
            "tabs": {},
        }
        self.char_reports.append(self.char_data)
        self._cleanup_faults()

        if self.current["path"] is None:
            # Build synthetic Hero Rigify character via invariants helper
            from tools.kyoushvi.qa import invariants
            work = self.out_dir / "_synthetic_work"
            work.mkdir(parents=True, exist_ok=True)
            invariants.build_characters(work)
            blend = invariants.base_file(work, 30, seeded=False)
            bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False)
        else:
            bpy.ops.wm.open_mainfile(filepath=str(self.current["path"]), load_ui=False)

        self.step = self.prepare_scene
        return 1.5

    def prepare_scene(self):
        bpy.context.preferences.system.use_region_overlap = False
        window, area, win_region, _ui_region = _view3d()
        # Dismiss any "scripts disabled" popup over the 3D view (reused from q24/s1_90 windowed tests).
        for val in ("PRESS", "RELEASE"):
            window.event_simulate(type="ESC", value=val)

        space = area.spaces.active
        space.show_region_ui = True
        if self.current["game"] != "SYNTHETIC":
            space.shading.type = "RENDERED"

        from setup_wizard.kyoushvi import animate_ui
        from setup_wizard.kyoushvi import performance_mode as pm

        scene = bpy.context.scene
        rigs = pm.find_characters(scene)
        self.check(
            "%s character rig found" % self.current["character"],
            bool(rigs),
            [r.name for r in rigs],
        )
        if not rigs:
            self.step = self.open_next
            return 0.2
        self.rig = rigs[0]
        self.char_data["rig"] = self.rig.name
        animate_ui.pick_character(bpy.context, self.rig)

        # Frame the character cleanly in the 3D view
        meshes = pm.character_meshes(scene, [self.rig])
        if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
            with bpy.context.temp_override(window=window, area=area, region=win_region):
                bpy.ops.object.mode_set(mode="OBJECT")
        for obj in scene.objects:
            obj.select_set(obj in meshes or obj == self.rig)
        with bpy.context.temp_override(window=window, area=area, region=win_region):
            bpy.ops.view3d.view_selected()

        # Install section monitor and apply any requested seeded faults
        self.monitor.install()
        if self.faults:
            self.fault_restorers = apply_faults(self.faults)

        self.drag_attempts = 0
        self.step = self.size_sidebar
        return 0.5

    def size_sidebar(self):
        window, area, _win_region, ui_region = _view3d()
        width = ui_region.width
        if abs(width - SIDEBAR_TARGET) <= SIDEBAR_TOL or self.drag_attempts >= 4:
            self.char_data["sidebar_width"] = width
            self.check(
                "%s sidebar width set to ~%d px" % (self.current["character"], SIDEBAR_TARGET),
                abs(width - SIDEBAR_TARGET) <= SIDEBAR_TOL,
                "%d px" % width,
            )
            self.cat_scan_ys = list(range(ui_region.y + ui_region.height - 20, ui_region.y + 40, -18))
            self.step = self.select_animate_category
            return 0.2
        self.drag_attempts += 1
        start_x = ui_region.x + 1
        mid_y = ui_region.y + ui_region.height // 2
        target_x = area.x + area.width - SIDEBAR_TARGET
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=start_x, y=mid_y)
        window.event_simulate(type="LEFTMOUSE", value="PRESS", x=start_x, y=mid_y)
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=target_x, y=mid_y)
        window.event_simulate(type="LEFTMOUSE", value="RELEASE", x=target_x, y=mid_y)
        return 0.3

    def select_animate_category(self):
        window, _area, _win_region, ui_region = _view3d()
        if ui_region.active_panel_category == "Animate":
            self.check(
                "%s sidebar category 'Animate' opened via event_simulate" % self.current["character"],
                True,
                ui_region.active_panel_category,
            )
            self.tabs_left = list(wcommon.EXPECTED_TABS)
            self.step = self.open_next_tab
            return 0.2
        if not self.cat_scan_ys:
            self.check(
                "%s sidebar category 'Animate' opened via event_simulate" % self.current["character"],
                False,
                "active=%r" % ui_region.active_panel_category,
            )
            self.tabs_left = list(wcommon.EXPECTED_TABS)
            self.step = self.open_next_tab
            return 0.2
        tab_x = ui_region.x + ui_region.width - 10
        y = self.cat_scan_ys.pop(0)
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=tab_x, y=y)
        window.event_simulate(type="LEFTMOUSE", value="PRESS", x=tab_x, y=y)
        window.event_simulate(type="LEFTMOUSE", value="RELEASE", x=tab_x, y=y)
        return 0.08

    def open_next_tab(self):
        if not self.tabs_left:
            self.step = self.check_evaluated_meshes
            return 0.2
        from setup_wizard.kyoushvi import animate_ui

        self.active_tab = self.tabs_left.pop(0)
        self.monitor.reset_seen()
        animate_ui.show_tab(bpy.context, self.active_tab)
        _window, area, _win_region, ui_region = _view3d()
        ui_region.tag_redraw()
        area.tag_redraw()
        self.step = self.verify_and_snapshot_tab
        return 0.4

    def verify_and_snapshot_tab(self):
        window, area, _win_region, ui_region = _view3d()
        expected = wcommon.expected_panels_for_tab(self.active_tab, game=self.current["game"])
        poll_failed = []
        not_drawn = []
        with bpy.context.temp_override(window=window, area=area, region=ui_region):
            for panel_id in expected:
                cls = getattr(bpy.types, panel_id, None)
                if cls is None:
                    poll_failed.append(panel_id + " (unregistered)")
                    continue
                if hasattr(cls, "poll") and not cls.poll(bpy.context):
                    poll_failed.append(panel_id)
                if panel_id not in self.monitor.drawn:
                    not_drawn.append(panel_id)

        draw_errors = list(self.monitor.errors)
        sections_ok = not poll_failed and not not_drawn and not draw_errors
        detail_parts = []
        if poll_failed:
            detail_parts.append("hidden/poll=False: %s" % ", ".join(poll_failed))
        if not_drawn:
            detail_parts.append("not drawn: %s" % ", ".join(not_drawn))
        if draw_errors:
            detail_parts.append("errors: %s" % "; ".join(draw_errors[:3]))
        self.check(
            "%s tab %s shows all %d sections" % (self.current["character"], self.active_tab, len(expected)),
            sections_ok,
            "; ".join(detail_parts) if detail_parts else "all drawn cleanly",
        )

        # Capture clean 280 px sidebar snapshot cropped strictly to the UI region (region overlap is off)
        snap_dir = self.out_dir / "snapshots" / self.current["character"]
        snap_dir.mkdir(parents=True, exist_ok=True)
        area_tmp = snap_dir / ("_area_%s.png" % self.active_tab.lower())
        crop_path = snap_dir / ("sidebar_%s.png" % self.active_tab.lower())
        with bpy.context.temp_override(window=window, area=area, region=ui_region):
            bpy.ops.screen.screenshot_area(filepath=str(area_tmp))
        arr = _load_rgba_bottom_up(area_tmp)
        try:
            area_tmp.unlink()
        except OSError as exc:
            print("windowed probe: could not remove temp screenshot %s: %s" % (area_tmp, exc), flush=True)

        rx = max(0, ui_region.x - area.x)
        ry = max(0, ui_region.y - area.y)
        crop = arr[ry:ry + ui_region.height, rx:rx + ui_region.width, :]
        _save_rgba_bottom_up(crop, crop_path)
        std = float(crop[:, :, :3].std()) if crop.size else 0.0
        snap_ok = crop_path.is_file() and abs(crop.shape[1] - SIDEBAR_TARGET) <= SIDEBAR_TOL and std > 0.01
        self.check(
            "%s tab %s sidebar snapshot saved (%dx%d)"
            % (self.current["character"], self.active_tab, crop.shape[1], crop.shape[0]),
            snap_ok,
            "%s (std=%.3f)" % (crop_path.name, std),
        )
        self.char_data["tabs"][self.active_tab] = {
            "expected_panels": list(expected),
            "drawn_panels": sorted(self.monitor.drawn),
            "poll_failed": poll_failed,
            "not_drawn": not_drawn,
            "draw_errors": draw_errors,
            "snapshot": str(crop_path),
            "snapshot_size": [int(crop.shape[1]), int(crop.shape[0])],
            "snapshot_std": round(std, 4),
        }
        if self.active_tab == "BODY":
            self._animate_sidebar_crop = crop
        self.step = self.open_next_tab
        return 0.15

    def check_evaluated_meshes(self):
        mesh_report = measure_evaluated_meshes(bpy.context.scene, self.rig)
        is_wuwa = self.current["game"] == "WUTHERING_WAVES"
        ok, detail = evaluate_mesh_gate(mesh_report, is_wuwa=is_wuwa)
        self.char_data["evaluated_meshes"] = mesh_report
        self.check("%s evaluated meshes have > 0 vertices" % self.current["character"], ok, detail)

        # Prepare BODY tab with Walk mode for event_simulate Make click
        from setup_wizard.kyoushvi import animate_ui
        animate_ui.show_tab(bpy.context, "BODY")
        wm = animate_ui.window_manager(bpy.context)
        wm.ky_motion_kind = "WALK"
        window, area, _win_region, ui_region = _view3d()
        ui_region.tag_redraw()
        area.tag_redraw()
        self.make_walk_before = "ky_walk_record" in self.rig
        self.make_click_xy = None
        self.hover_scan_ys = list(range(ui_region.y + ui_region.height - 220, ui_region.y + 180, -14))
        self._saved_clipboard = bpy.context.window_manager.clipboard
        self.step = self.scan_make_button
        return 0.4

    def scan_make_button(self):
        """Hover down the open Motion section using event_simulate and probe Make Walk via clipboard."""
        window, area, _win_region, ui_region = _view3d()
        mid_x = ui_region.x + max(20, (ui_region.width - 28) // 2)

        # Check the button hovered on the previous tick
        if getattr(self, "_last_hover_y", None) is not None:
            bpy.context.window_manager.clipboard = ""
            with bpy.context.temp_override(window=window, area=area, region=ui_region):
                if bpy.ops.ui.copy_python_command_button.poll():
                    bpy.ops.ui.copy_python_command_button()
            copied = bpy.context.window_manager.clipboard or ""
            if "kyoushvi.make_walk" in copied:
                self.make_click_xy = (mid_x, self._last_hover_y)
                bpy.context.window_manager.clipboard = self._saved_clipboard
                self._last_hover_y = None
                self.step = self.click_make_button
                return 0.1

        if not self.hover_scan_ys:
            # Fallback: detect the 1.25x-tall Make Walk button row from the ANIMATE sidebar snapshot
            bpy.context.window_manager.clipboard = self._saved_clipboard
            self._last_hover_y = None
            crop = getattr(self, "_animate_sidebar_crop", None)
            y_guess = _find_tall_primary_button_y(crop, ui_region) if crop is not None else None
            if y_guess is not None:
                self.make_click_xy = (mid_x, y_guess)
            self.step = self.click_make_button
            return 0.1

        y = self.hover_scan_ys.pop(0)
        self._last_hover_y = y
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=mid_x, y=y)
        return 0.03

    def click_make_button(self):
        window, _area, _win_region, _ui_region = _view3d()
        if self.make_click_xy is None:
            self.check("%s Make Walk clicked via event_simulate" % self.current["character"], False, "button not found")
            self.step = self.check_curve_card
            return 0.2
        cx, cy = self.make_click_xy
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=cx, y=cy)
        window.event_simulate(type="LEFTMOUSE", value="PRESS", x=cx, y=cy)
        window.event_simulate(type="LEFTMOUSE", value="RELEASE", x=cx, y=cy)
        self.step = self.verify_make_walk
        return 0.8

    def verify_make_walk(self):
        from setup_wizard.kyoushvi import keyops
        has_record = "ky_walk_record" in self.rig
        fcurves = keyops.fcurves(self.rig)
        key_count = sum(len(fc.keyframe_points) for fc in fcurves)
        ok = has_record and key_count > 0
        self.char_data["make_walk"] = {
            "click_xy": list(self.make_click_xy) if self.make_click_xy else None,
            "has_record": has_record,
            "fcurves": len(fcurves),
            "keys": key_count,
        }
        self.check(
            "%s Make Walk clicked via event_simulate created animation keys" % self.current["character"],
            ok,
            "click=%s record=%s fcurves=%d keys=%d" % (self.make_click_xy, has_record, len(fcurves), key_count),
        )
        self.step = self.check_curve_card
        return 0.2

    def check_curve_card(self):
        """Invoke the Easing curve editor card in the real 3D View and verify draw_card runs without error."""
        from setup_wizard.kyoushvi import curve_editor, keyops

        window, area, win_region, _ui_region = _view3d()
        # Select the rig in Pose Mode and select a bone that has walk keyframes so edit_curve can open.
        with bpy.context.temp_override(window=window, area=area, region=win_region):
            bpy.ops.kyoushvi.pose_character()

        keyed_bones = []
        for fc in keyops.fcurves(self.rig):
            if fc.data_path.startswith('pose.bones["') and len(fc.keyframe_points) >= 2:
                bname = fc.data_path.split('"', 2)[1]
                if bname in self.rig.pose.bones:
                    keyed_bones.append(bname)
        for pbone in self.rig.pose.bones:
            pbone.select = False
        if keyed_bones:
            target_bone = self.rig.pose.bones[keyed_bones[0]]
            target_bone.select = True
            self.rig.data.bones.active = target_bone.bone

        self.curve_calls = 0
        self.curve_errors = []
        self._orig_curve_draw = curve_editor.draw_card

        def _wrapped_draw(editor, layout):
            self.curve_calls += 1
            try:
                return self._orig_curve_draw(editor, layout)
            except Exception as exc:  # noqa: BLE001 - captured so break-curve-card fault fails cleanly
                self.curve_errors.append("%s: %s" % (type(exc).__name__, exc))
                raise

        curve_editor.draw_card = _wrapped_draw
        with bpy.context.temp_override(window=window, area=area, region=win_region):
            outcome = bpy.ops.kyoushvi.edit_curve("INVOKE_DEFAULT")
        self._curve_outcome = str(outcome)
        area.tag_redraw()
        self.step = self.verify_curve_card
        return 0.4

    def verify_curve_card(self):
        from setup_wizard.kyoushvi import curve_editor

        window, area, win_region, _ui_region = _view3d()
        for val in ("PRESS", "RELEASE"):
            window.event_simulate(type="ESC", value=val, x=win_region.x + 20, y=win_region.y + 20)
        if self._orig_curve_draw is not None:
            curve_editor.draw_card = self._orig_curve_draw
            self._orig_curve_draw = None
        with bpy.context.temp_override(window=window, area=area, region=win_region):
            if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")

        ok = self.curve_calls >= 1 and not self.curve_errors
        self.char_data["curve_card"] = {
            "outcome": self._curve_outcome,
            "draw_calls": self.curve_calls,
            "errors": list(self.curve_errors),
        }
        self.check(
            "%s Easing curve card drew cleanly in windowed 3D View" % self.current["character"],
            ok,
            "calls=%d errors=%s outcome=%s" % (self.curve_calls, self.curve_errors, self._curve_outcome),
        )
        if self.opts["skip_fps"]:
            self.step = self.open_next
            return 0.2
        self.fps_stage = "full"
        self.step = self.start_fps_measure
        return 0.3

    def start_fps_measure(self):
        from setup_wizard.kyoushvi import performance_mode_ui as pm_ui

        scene = bpy.context.scene
        window, area, win_region, _ui_region = _view3d()
        fast = self.fps_stage == "fast"
        pm_ui.switch(scene, fast)
        scene.ky_perf_last_fps = 0.0
        self.fps_started = time.perf_counter()
        with bpy.context.temp_override(window=window, area=area, region=win_region, screen=window.screen):
            bpy.ops.kyoushvi.measure_playback_fps("INVOKE_DEFAULT")
        self.step = self.wait_fps_measure
        return 0.5

    def wait_fps_measure(self):
        scene = bpy.context.scene
        window = bpy.context.window_manager.windows[0]
        elapsed = time.perf_counter() - self.fps_started
        if (window.screen.is_animation_playing or scene.ky_perf_last_fps <= 0.0) and elapsed < 20.0:
            return 0.3
        fps = round(float(scene.ky_perf_last_fps), 2)
        self.char_data.setdefault("playback_fps", {})[self.fps_stage] = fps
        self.check(
            "%s Playback FPS (%s look) read via Measure Playback FPS"
            % (self.current["character"], self.fps_stage),
            fps > 0.0,
            "%.2f fps" % fps,
        )
        if self.fps_stage == "full":
            self.fps_stage = "fast"
            self.step = self.start_fps_measure
            return 0.3
        # Restore Full look before moving to the next character
        from setup_wizard.kyoushvi import performance_mode_ui as pm_ui
        pm_ui.switch(scene, False)
        self.step = self.open_next
        return 0.3


def _run_main():
    import addon_utils

    def _reraise(error):
        raise error

    addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)
    opts = _parse_probe_args(sys.argv)
    bpy.app.timers.register(WindowedProbe(opts), first_interval=0.5, persistent=True)


if __name__ == "__main__":
    _run_main()
