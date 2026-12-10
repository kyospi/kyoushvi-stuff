# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Windowed Blender script to capture 280 px sidebar screenshots for U-01 Mockup A and Mockup B on a real character.

Launched via tools/kyoushvi/windowed/runner.py (acquires E:/Keshii/Dev/wt/.gpu.lock, isolated BLENDER_USER_CONFIG,
--factory-startup --enable-event-simulate, region overlap off). Never saves any .blend or userpref.blend.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.mockups import u01_panels  # noqa: E402
from tools.kyoushvi.windowed import common as wcommon  # noqa: E402

SIDEBAR_TARGET = wcommon.TARGET_SIDEBAR_WIDTH
SIDEBAR_TOL = wcommon.SIDEBAR_TOLERANCE_PX


def _parse_args(argv):
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    opts = {
        "blend": "",
        "out": str(ROOT / "docs" / "kyoushvi" / "ui" / "U-01"),
        "meta_dir": "",
    }
    i = 0
    while i < len(args):
        tok = args[i]
        if tok == "--blend" and i + 1 < len(args):
            opts["blend"] = args[i + 1]
            i += 2
        elif tok == "--out" and i + 1 < len(args):
            opts["out"] = args[i + 1]
            i += 2
        elif tok == "--meta-dir" and i + 1 < len(args):
            opts["meta_dir"] = args[i + 1]
            i += 2
        else:
            i += 1
    return opts


def _view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    win_region = next(r for r in area.regions if r.type == "WINDOW")
    ui_region = next(r for r in area.regions if r.type == "UI")
    return window, area, win_region, ui_region


def _load_rgba_bottom_up(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    w, h = image.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(buf)
    bpy.data.images.remove(image)
    return buf.reshape(h, w, 4)


def _save_rgba_bottom_up(arr, out_path):
    h, w = arr.shape[:2]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = bpy.data.images.new("_u01_crop", width=w, height=h, alpha=True)
    try:
        img.pixels.foreach_set(np.ascontiguousarray(arr, dtype=np.float32).ravel())
        img.filepath_raw = str(out_path)
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def _trim_bottom_margin(crop_bottom_up, pad_px=16):
    """Trim uniform empty sidebar background below the last drawn panel (bottom-up rows: 0 is bottom)."""
    h, w = crop_bottom_up.shape[:2]
    if h < 140:
        return crop_bottom_up
    # Ignore the bottom 18 px scroll chevron strip and right-most 36 px category tab strip.
    bottom_skip = 18
    content = crop_bottom_up[bottom_skip:, 4: max(44, w - 36), :3]
    bg = np.median(content[:8, :, :], axis=(0, 1))
    diff = np.abs(content - bg).max(axis=(1, 2))
    non_empty = np.where(diff > 0.025)[0]
    if non_empty.size == 0:
        return crop_bottom_up
    lowest_content_y = int(non_empty[0]) + bottom_skip
    cut_y = max(bottom_skip, lowest_content_y - pad_px)
    return crop_bottom_up[cut_y:, :, :]


def _compose_horizontal(arrays_bottom_up, gap_px=14, divider_after=None):
    """Place bottom-up RGBA crops side-by-side, top-aligned, on a clean dark slate background."""
    bg = np.array([0.09, 0.095, 0.105, 1.0], dtype=np.float32)
    accent = np.array([0.36, 0.56, 0.92, 1.0], dtype=np.float32)
    pad = 12
    max_h = max(a.shape[0] for a in arrays_bottom_up)
    extra_div = 14 if divider_after is not None else 0
    total_w = pad * 2 + sum(a.shape[1] for a in arrays_bottom_up) + gap_px * (len(arrays_bottom_up) - 1) + extra_div
    total_h = max_h + pad * 2
    canvas = np.empty((total_h, total_w, 4), dtype=np.float32)
    canvas[:, :] = bg

    x = pad
    for idx, arr in enumerate(arrays_bottom_up):
        ah, aw = arr.shape[:2]
        # Top-align in bottom-up coordinates: top of canvas is total_h - pad.
        y1 = total_h - pad
        y0 = y1 - ah
        canvas[y0:y1, x:x + aw, :] = arr
        x += aw
        if idx < len(arrays_bottom_up) - 1:
            if divider_after is not None and idx == divider_after:
                mid = x + (gap_px + extra_div) // 2
                canvas[pad:total_h - pad, mid - 2:mid + 2, :] = accent
                x += gap_px + extra_div
            else:
                x += gap_px
    return canvas


def _hide_real_animate_panels():
    """Temporarily unregister real setup_wizard Animate panels in memory so mockup captures have no duplicates."""
    hidden = []
    all_real = sorted({pid for tab in wcommon.EXPECTED_TABS for pid in wcommon.expected_panels_for_tab(tab)})
    all_real.append("KYOUSHVI_PT_AnimateEmpty")
    for pid in all_real:
        cls = getattr(bpy.types, pid, None)
        if cls is None:
            continue
        bpy.utils.unregister_class(cls)
        hidden.append(cls)

    def _restore_all():
        for panel_cls in hidden:
            if not getattr(panel_cls, "is_registered", False):
                bpy.utils.register_class(panel_cls)

    return [_restore_all]


class MockupCapture:
    def __init__(self, opts):
        self.opts = opts
        self.out_dir = Path(opts["out"]).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.results = []
        self.started = time.perf_counter()
        self.timeout_s = 300.0
        self.restorers = []
        self.drag_attempts = 0
        self.cat_scan_ys = []
        self.tasks = []
        self.current_variant = None
        self.current_task = None
        self.crops = {}
        self.meta = {}
        self.step = self.init_addon

    def check(self, name, ok, detail=""):
        text = str(detail)[:400]
        self.results.append({"name": name, "ok": bool(ok), "detail": text})
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)

    def _cleanup(self):
        u01_panels.unregister_mockup()
        for restore in reversed(self.restorers):
            restore()
        self.restorers.clear()

    def finish(self):
        self._cleanup()
        user_cfg = os.environ.get("BLENDER_USER_CONFIG", "")
        pref_path = Path(user_cfg) / "userpref.blend" if user_cfg else None
        pref_exists = bool(pref_path and pref_path.exists())
        self.check(
            "U-01 capture never wrote userpref.blend",
            not pref_exists,
            "clean" if not pref_exists else pref_path,
        )

        failed = [r["name"] for r in self.results if not r["ok"]]
        passed = len(self.results) - len(failed)
        meta_dir = Path(self.opts["meta_dir"]).resolve() if self.opts.get("meta_dir") else self.out_dir
        meta_dir.mkdir(parents=True, exist_ok=True)
        meta_path = meta_dir / "capture_meta.json"
        meta_path.write_text(
            json.dumps({"passed": passed, "failed": len(failed), "captures": self.meta}, indent=2),
            encoding="utf-8",
        )
        print("U-01 capture: %d passed, %d failed (out: %s)" % (passed, len(failed), self.out_dir), flush=True)
        sys.stdout.flush()
        os._exit(1 if failed or not self.results else 0)

    def __call__(self):
        if time.perf_counter() - self.started > self.timeout_s:
            self.check("U-01 capture finished within timeout", False, "timeout at %s" % self.step.__name__)
            self.finish()
        try:
            return self.step()
        except Exception as exc:  # noqa: BLE001
            self.check(
                "U-01 capture no unhandled exception in %s" % self.step.__name__,
                False,
                "%s: %s\n%s" % (type(exc).__name__, exc, traceback.format_exc()),
            )
            self.finish()

    def init_addon(self):
        import setup_wizard
        origin = Path(setup_wizard.__file__).resolve().parent
        ok, detail = wcommon.verify_addon_origin(origin, ROOT)
        self.check("U-01 capture add-on loaded from this checkout", ok, detail)

        blend = Path(self.opts["blend"])
        self.check("U-01 capture target character .blend exists", blend.is_file(), blend)
        if not blend.is_file():
            self.finish()
        bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False)
        self.step = self.prepare_view
        return 1.2

    def prepare_view(self):
        bpy.context.preferences.system.use_region_overlap = False
        window, area, win_region, _ui_region = _view3d()
        for val in ("PRESS", "RELEASE"):
            window.event_simulate(type="ESC", value=val)
        area.spaces.active.show_region_ui = True

        from setup_wizard.kyoushvi import animate_ui
        from setup_wizard.kyoushvi import performance_mode as pm

        rigs = pm.find_characters(bpy.context.scene)
        self.check("U-01 capture real character rig found", bool(rigs), [r.name for r in rigs])
        if rigs:
            animate_ui.pick_character(bpy.context, rigs[0])

        # Hide real Animate panels in memory and queue Mockup A (4 tabs) + Mockup B (5 tabs).
        self.restorers = _hide_real_animate_panels()
        for tab in u01_panels.MOCKUP_A_TABS:
            self.tasks.append(("A", tab["id"], "mockup_a_%s.png" % tab["id"].lower()))
        for tab in u01_panels.MOCKUP_B_TABS:
            self.tasks.append(("B", tab["id"], "mockup_b_%s.png" % tab["id"].lower()))

        # Register Mockup A now so the "Animate" category tab is visible before selecting it.
        u01_panels.register_mockup("A")
        self.current_variant = "A"
        self.drag_attempts = 0
        self.step = self.size_sidebar
        return 0.5

    def size_sidebar(self):
        window, area, _win_region, ui_region = _view3d()
        width = ui_region.width
        if abs(width - SIDEBAR_TARGET) <= SIDEBAR_TOL or self.drag_attempts >= 5:
            self.check(
                "U-01 capture sidebar width set to ~%d px" % SIDEBAR_TARGET,
                abs(width - SIDEBAR_TARGET) <= SIDEBAR_TOL,
                "%d px" % width,
            )
            self.cat_scan_ys = list(range(ui_region.y + ui_region.height - 20, ui_region.y + 40, -18))
            self.step = self.select_category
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

    def select_category(self):
        window, _area, _win_region, ui_region = _view3d()
        if ui_region.active_panel_category == u01_panels.MOCKUP_CATEGORY:
            self.check("U-01 capture Animate sidebar category selected", True, ui_region.active_panel_category)
            self.step = self.prepare_next_task
            return 0.2
        if not self.cat_scan_ys:
            self.check(
                "U-01 capture Animate sidebar category selected",
                False,
                "active=%r" % ui_region.active_panel_category,
            )
            self.finish()
        tab_x = ui_region.x + ui_region.width - 10
        y = self.cat_scan_ys.pop(0)
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=tab_x, y=y)
        window.event_simulate(type="LEFTMOUSE", value="PRESS", x=tab_x, y=y)
        window.event_simulate(type="LEFTMOUSE", value="RELEASE", x=tab_x, y=y)
        return 0.08

    def prepare_next_task(self):
        if not self.tasks:
            self.step = self.compose_comparisons
            return 0.1
        variant, tab_id, filename = self.tasks.pop(0)
        self.current_task = (variant, tab_id, filename)
        if variant != self.current_variant:
            u01_panels.register_mockup(variant)
            self.current_variant = variant
        state = u01_panels.mockup_state(bpy.context)
        u01_panels.reset_more_folds(state, open_all=False)
        state.broken_textures = 0
        state.active_tab = tab_id
        _window, area, _win_region, ui_region = _view3d()
        ui_region.tag_redraw()
        area.tag_redraw()
        self.step = self.snap_current_task
        return 0.45

    def snap_current_task(self):
        variant, tab_id, filename = self.current_task
        window, area, _win_region, ui_region = _view3d()
        tmp_area = self.out_dir / ("_tmp_%s" % filename)
        with bpy.context.temp_override(window=window, area=area, region=ui_region):
            bpy.ops.screen.screenshot_area(filepath=str(tmp_area))
        arr = _load_rgba_bottom_up(tmp_area)
        if tmp_area.is_file():
            tmp_area.unlink()

        rx = max(0, ui_region.x - area.x)
        ry = max(0, ui_region.y - area.y)
        raw_crop = arr[ry:ry + ui_region.height, rx:rx + ui_region.width, :]
        crop = _trim_bottom_margin(raw_crop, pad_px=14)
        out_path = self.out_dir / filename
        _save_rgba_bottom_up(crop, out_path)

        std = float(crop[:, :, :3].std()) if crop.size else 0.0
        ok = out_path.is_file() and abs(crop.shape[1] - SIDEBAR_TARGET) <= SIDEBAR_TOL and std > 0.01
        self.check(
            "U-01 captured Mockup %s %s (%dx%d)" % (variant, tab_id, crop.shape[1], crop.shape[0]),
            ok,
            "%s (std=%.3f)" % (filename, std),
        )
        self.crops[(variant, tab_id)] = crop
        self.meta[filename] = {
            "variant": variant,
            "tab": tab_id,
            "width": int(crop.shape[1]),
            "height": int(crop.shape[0]),
        }
        self.step = self.prepare_next_task
        return 0.15

    def compose_comparisons(self):
        a_strip = _compose_horizontal([self.crops[("A", t["id"])] for t in u01_panels.MOCKUP_A_TABS])
        _save_rgba_bottom_up(a_strip, self.out_dir / "mockup_a_overview.png")
        self.meta["mockup_a_overview.png"] = {"width": int(a_strip.shape[1]), "height": int(a_strip.shape[0])}

        b_strip = _compose_horizontal([self.crops[("B", t["id"])] for t in u01_panels.MOCKUP_B_TABS])
        _save_rgba_bottom_up(b_strip, self.out_dir / "mockup_b_overview.png")
        self.meta["mockup_b_overview.png"] = {"width": int(b_strip.shape[1]), "height": int(b_strip.shape[0])}

        # Side-by-side main workflow contrast: A's Animate tab vs B's Body + Face + Polish tabs.
        compare = _compose_horizontal(
            [
                self.crops[("A", "ANIMATE")],
                self.crops[("B", "BODY")],
                self.crops[("B", "FACE")],
                self.crops[("B", "POLISH")],
            ],
            divider_after=0,
        )
        _save_rgba_bottom_up(compare, self.out_dir / "compare_a_vs_b_main.png")
        self.meta["compare_a_vs_b_main.png"] = {"width": int(compare.shape[1]), "height": int(compare.shape[0])}

        self.check(
            "U-01 composite overview & side-by-side PNGs saved",
            all((self.out_dir / n).is_file() for n in (
                "mockup_a_overview.png", "mockup_b_overview.png", "compare_a_vs_b_main.png"
            )),
            "A=%dx%d B=%dx%d cmp=%dx%d" % (
                a_strip.shape[1], a_strip.shape[0],
                b_strip.shape[1], b_strip.shape[0],
                compare.shape[1], compare.shape[0],
            ),
        )
        self.finish()


def main():
    def _reraise(err):
        raise err

    addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)
    opts = _parse_args(sys.argv)
    capture = MockupCapture(opts)
    bpy.app.timers.register(capture, first_interval=0.5, persistent=True)


if __name__ == "__main__":
    main()
