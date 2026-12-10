# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-01 headless Blender test: verifies Mockup A (4 fixed tabs) and Mockup B (5 task tabs)
against ROADMAP-10 U-01, U-02, D-4, D-7, UX-04, UX-05, and PRODUCT-08.

Run:
    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_01_mockups_blender.py
"""
import os
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="u_01_mockups_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(TMP / "animate_cfg"))

RESULTS = []


def check(name, ok, detail=""):
    text = str(detail)[:400]
    RESULTS.append((name, bool(ok), text))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text != "" else ""), flush=True)


def _reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)

import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity, animate_ui  # noqa: E402

check(
    "U-01 addon loaded from this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)

# 1. D-7 / U-02 guard: real add-on has the 5 B3 task tabs (after U-02) and never registers mockup panels.
real_tabs = tuple(item[0] for item in animate_ui.TABS)
check(
    "U-01 D-7 real add-on uses the decided 5 B3 task tabs (U-02)",
    real_tabs == ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT"),
    real_tabs,
)
registered_mockups = [name for name in dir(bpy.types) if name.startswith("KYOUSHVI_PT_Mockup")]
check(
    "U-01 real add-on never registers mockup panels",
    not registered_mockups,
    registered_mockups,
)


# 2. Import throwaway mockup module (fails before implementation = TDD red).
try:
    from tools.kyoushvi.mockups import u01_panels
except Exception as exc:  # noqa: BLE001
    check("U-01 tools.kyoushvi.mockups.u01_panels importable", False, "%s: %s" % (type(exc).__name__, exc))
    print("U-01 mockups: %d passed, %d failed" % (sum(1 for _, ok, _ in RESULTS if ok),
                                                  sum(1 for _, ok, _ in RESULTS if not ok)), flush=True)
    sys.exit(1)

check("U-01 tools.kyoushvi.mockups.u01_panels importable", True, u01_panels.__file__)


class RecordingLayout:
    """Fake Blender UILayout that tracks controls, labels, main buttons, and More folds."""

    def __init__(self, log=None, scale_y=1.0, in_more=False):
        self.log = log if log is not None else {
            "labels": [],
            "button_labels": [],
            "operators": [],
            "props": [],
            "prop_records": [],
            "main_buttons": [],
            "more_props": [],
            "controls_before_more": 0,
            "controls_total": 0,
        }
        self.scale_y = scale_y
        self.scale_x = 1.0
        self.enabled = True
        self.alert = False
        self.alignment = "EXPAND"
        self.ui_units_x = 0.0
        self._in_more = in_more

    def _child(self, in_more=None):
        return RecordingLayout(
            self.log,
            scale_y=self.scale_y,
            in_more=self._in_more if in_more is None else in_more,
        )

    def label(self, text="", icon="NONE", **_kwargs):
        if text:
            self.log["labels"].append(str(text))

    def operator(self, idname, text="", **_kwargs):
        self.log["operators"].append((idname, text, self._in_more))
        if text:
            self.log["button_labels"].append(str(text))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1
            if self.scale_y >= 1.2:
                self.log["main_buttons"].append((idname, text))
        return SimpleNamespace()

    def prop(self, _data, name, text=None, expand=False, **_kwargs):
        self.log["props"].append((name, self._in_more))
        self.log["prop_records"].append((name, text, expand, self._in_more))
        if text:
            self.log["button_labels"].append(str(text))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def prop_enum(self, _data, name, value, text=None, **_kwargs):
        self.log["props"].append((name, self._in_more))
        if text:
            self.log["button_labels"].append(str(text))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def panel_prop(self, data, name):
        self.log["more_props"].append(name)
        header = self._child(in_more=False)
        is_open = bool(getattr(data, name, False))
        body = self._child(in_more=True) if is_open else None
        return header, body

    def separator(self, **_kwargs):
        pass

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: self._child()


def _narrow_ctx(scene):
    return SimpleNamespace(
        scene=scene,
        window_manager=bpy.context.window_manager,
        region=SimpleNamespace(width=280),
        preferences=bpy.context.preferences,
        mode="OBJECT",
        selected_pose_bones=[],
    )


def _draw_section(panel_cls, ctx):
    layout = RecordingLayout()
    panel_cls.draw(SimpleNamespace(layout=layout), ctx)
    return layout.log


def _inspect_variant(variant, expected_tabs):
    u01_panels.register_mockup(variant)
    try:
        spec = u01_panels.variant_spec(variant)
        tabs = tuple(t["id"] for t in spec["tabs"])
        check(
            "U-01 Mockup %s tab list matches specification" % variant,
            tabs == expected_tabs,
            tabs,
        )

        ctx = _narrow_ctx(bpy.context.scene)
        state = u01_panels.mockup_state(ctx)
        # Reset all More folds to closed first to measure default controls before More.
        u01_panels.reset_more_folds(state, open_all=False)
        # Ensure clean character state (0 broken textures) for D-4 Fix Textures check.
        state.broken_textures = 0

        over_section_limit = []
        over_main_button_limit = []
        truncated_labels = []
        prop_homes = {}  # prop_name -> set of section ids
        tab_default_controls = {}
        tab_section_counts = {}

        # Usable text width inside a 280 px sidebar (280 - 26 tab strip - 28 margins/icon = 226 px).
        max_label_px = 226.0

        for tab_info in spec["tabs"]:
            tab_id = tab_info["id"]
            state.active_tab = tab_id
            sections = u01_panels.sections_for_tab(variant, tab_id)
            tab_section_counts[tab_id] = len(sections)
            default_controls = 0

            for sec_cls in sections:
                sec_id = sec_cls.bl_idname
                # Closed More: measure before-More controls and main buttons.
                u01_panels.reset_more_folds(state, open_all=False)
                log_closed = _draw_section(sec_cls, ctx)
                before_more = log_closed["controls_before_more"]
                if before_more > 12:
                    over_section_limit.append("%s (%d)" % (sec_id, before_more))
                if len(log_closed["main_buttons"]) > 1:
                    over_main_button_limit.append("%s (%d)" % (sec_id, len(log_closed["main_buttons"])))
                if not getattr(sec_cls, "mockup_default_closed", True):
                    default_controls += before_more

                # Check section header title + button labels + expanded enum rows fit 280 px.
                for text in [sec_cls.bl_label] + log_closed["button_labels"]:
                    width = activity.text_width(ctx, text)
                    if width > max_label_px:
                        truncated_labels.append("%s: %r (%.1f px)" % (sec_id, text, width))
                for prop_name, _txt, is_expand, in_more in log_closed["prop_records"]:
                    if not is_expand or in_more:
                        continue
                    rna_prop = state.bl_rna.properties.get(prop_name)
                    if rna_prop is None or rna_prop.type != "ENUM":
                        continue
                    items = [it.name for it in rna_prop.enum_items]
                    if not items:
                        continue
                    # Blender divides a full-width row equally across expanded enum buttons (~224 px usable).
                    per_btn = (max_label_px / len(items)) - 6.0
                    for item_name in items:
                        w = activity.text_width(ctx, item_name)
                        if w > per_btn:
                            truncated_labels.append(
                                "%s.%s: %r (%.1f > %.1f px)" % (sec_id, prop_name, item_name, w, per_btn)
                            )

                # Open More too, to verify single home per property across ALL controls.
                u01_panels.reset_more_folds(state, open_all=True)
                log_open = _draw_section(sec_cls, ctx)
                seen_in_sec = set()
                for prop_name, _in_more in log_open["props"]:
                    if prop_name.startswith("more_") or prop_name == "active_tab":
                        continue
                    seen_in_sec.add(prop_name)
                for prop_name in seen_in_sec:
                    prop_homes.setdefault(prop_name, set()).add(sec_id)

            tab_default_controls[tab_id] = default_controls

        # ROADMAP U-02 / UX-04 literal threshold: 12 controls or fewer per section before More.
        check(
            "U-01 Mockup %s every section has <= 12 controls before More (UX-04/U-02)" % variant,
            not over_section_limit,
            over_section_limit or "all <= 12",
        )
        # ROADMAP U-02 / D-4: one main button + More per section.
        check(
            "U-01 Mockup %s every section has at most 1 main button before More" % variant,
            not over_main_button_limit,
            over_main_button_limit or "all <= 1",
        )
        # ROADMAP U-02 / UX-05: each concept/property drawn in exactly 1 section.
        duplicates = {k: sorted(v) for k, v in prop_homes.items() if len(v) > 1}
        check(
            "U-01 Mockup %s each property drawn in exactly 1 section (UX-05)" % variant,
            not duplicates,
            duplicates or "%d unique props" % len(prop_homes),
        )
        # ROADMAP U-02: 0 truncated labels at 280 px.
        check(
            "U-01 Mockup %s has 0 truncated labels at 280 px (U-02)" % variant,
            not truncated_labels,
            truncated_labels or "0 truncated",
        )

        # D-4 checks on drawn sections (with More open so hidden items like Breeze/Overlap are verified).
        u01_panels.reset_more_folds(state, open_all=True)
        all_sec_map = {cls.bl_idname: cls for t in spec["tabs"] for cls in u01_panels.sections_for_tab(variant, t["id"])}
        sec_by_key = {cls.mockup_key: _draw_section(cls, ctx) for cls in all_sec_map.values()}
        sec_labels = {cls.mockup_key: cls.bl_label for cls in all_sec_map.values()}

        # D-4.1: Overlap inside Make it alive > More, no standalone Overlap section.
        alive_ops = [op for op in sec_by_key["alive"]["operators"] if "overlap" in op[0].lower() or "overlap" in op[1].lower()]
        check(
            "U-01 Mockup %s D-4 Overlap merged inside Make it alive > More" % variant,
            "overlap" not in sec_by_key and any(in_more for _, _, in_more in alive_ops),
            alive_ops,
        )
        # D-4.2: Make Chest inside Hair & cloth, NOT in Motion.
        motion_props = {p for p, _ in sec_by_key["motion"]["props"]}
        hair_props = {p for p, _ in sec_by_key["hair"]["props"]}
        hair_ops_text = " ".join(lbl for _, lbl, _ in sec_by_key["hair"]["operators"])
        check(
            "U-01 Mockup %s D-4 Make Chest inside Hair & cloth, removed from Motion" % variant,
            not any("chest" in p for p in motion_props)
            and any("chest" in p for p in hair_props)
            and "Chest" in hair_ops_text,
            "motion_chest=%s hair_chest=%s" % (
                [p for p in motion_props if "chest" in p],
                [p for p in hair_props if "chest" in p],
            ),
        )
        # D-4.3: Idle absorbs Magic breathing (no breathing prop in Magic; Idle in Motion).
        alive_props = {p for p, _ in sec_by_key["alive"]["props"]}
        check(
            "U-01 Mockup %s D-4 Idle absorbs Magic breathing (no separate breathing in Magic)" % variant,
            not any("breath" in p for p in alive_props),
            sorted(alive_props),
        )
        # D-4.4: Hair Sway renamed to Breeze under Hair & cloth > More.
        breeze_ops = [op for op in sec_by_key["hair"]["operators"] if "Breeze" in op[1]]
        sway_ops = [op for op in sec_by_key["hair"]["operators"] if "Sway" in op[1]]
        check(
            "U-01 Mockup %s D-4 Sway renamed to Breeze under Hair & cloth > More" % variant,
            len(breeze_ops) >= 2 and all(in_more for _, _, in_more in breeze_ops) and not sway_ops,
            breeze_ops,
        )
        # D-4.5: Ragdoll labelled Beta.
        check(
            "U-01 Mockup %s D-4 Ragdoll labelled Beta" % variant,
            "Beta" in sec_labels.get("ragdoll", ""),
            sec_labels.get("ragdoll", ""),
        )
        # D-4.6: Fix Textures hidden when broken_textures == 0, shown when > 0.
        char_cls = next(cls for cls in all_sec_map.values() if cls.mockup_key == "character")
        state.broken_textures = 0
        log_clean = _draw_section(char_cls, ctx)
        state.broken_textures = 3
        log_broken = _draw_section(char_cls, ctx)
        state.broken_textures = 0
        has_fix_clean = any("Fix Textures" in lbl for _, lbl, _ in log_clean["operators"])
        has_fix_broken = any("Fix Textures" in lbl for _, lbl, _ in log_broken["operators"])
        check(
            "U-01 Mockup %s D-4 Fix Textures shown only when broken count > 0" % variant,
            (not has_fix_clean) and has_fix_broken,
            "clean=%s broken=%s" % (has_fix_clean, has_fix_broken),
        )
        # D-4.7: Jonn shader labelled Experimental.
        shader_enum = u01_panels.SHADER_ITEMS
        jonn_item = next((it for it in shader_enum if it[0] == "JONN"), None)
        check(
            "U-01 Mockup %s D-4 Jonn shader labelled Experimental" % variant,
            jonn_item is not None and "Experimental" in jonn_item[1],
            jonn_item,
        )

        return tab_section_counts, tab_default_controls
    finally:
        u01_panels.unregister_mockup()


a_secs, a_ctrls = _inspect_variant("A", ("CHARACTER", "ANIMATE", "SHOT", "RENDER"))
b_secs, b_ctrls = _inspect_variant("B", ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT"))

# Clean unregister leaves zero mockup panels registered.
leftover = [name for name in dir(bpy.types) if name.startswith("KYOUSHVI_PT_Mockup")]
check("U-01 unregister_mockup removes every mockup panel cleanly", not leftover, leftover)

# B meets AUDIT-10 / U-02 tab density targets: <= 4 sections per tab and <= 12 default controls per tab.
check(
    "U-01 Mockup B has <= 4 sections on every tab (AUDIT-10 target)",
    max(b_secs.values()) <= 4,
    b_secs,
)
check(
    "U-01 Mockup B has <= 12 default controls on every tab (UX-04/U-02 target)",
    max(b_ctrls.values()) <= 12,
    b_ctrls,
)
check(
    "U-01 Mockup A Animate tab section count honestly exceeds 5 (structural trade-off vs B)",
    a_secs["ANIMATE"] > 5 and max(b_secs.values()) <= 4,
    "A=%s B=%s" % (a_secs, b_secs),
)

# 3. Click-path table covers all 5 common jobs with consistent totals.
required_jobs = ("setup", "walk", "alive", "short_15s", "render")
click_paths = u01_panels.CLICK_PATHS
check(
    "U-01 click-path table covers all 5 common jobs",
    tuple(j["id"] for j in click_paths) == required_jobs,
    [j["id"] for j in click_paths],
)
bad_counts = []
for job in click_paths:
    for key in ("today", "A", "B"):
        entry = job[key]
        if entry["clicks"] != len(entry["steps"]) or entry["clicks"] <= 0:
            bad_counts.append("%s.%s: clicks=%s steps=%d" % (job["id"], key, entry["clicks"], len(entry["steps"])))
check(
    "U-01 click-path click counts match step lists exactly",
    not bad_counts,
    bad_counts or "all 15 paths consistent",
)

# 4. Windowed 280 px screenshot artifacts exist under docs/kyoushvi/ui/U-01/.
ui_dir = ROOT / "docs" / "kyoushvi" / "ui" / "U-01"
expected_single = [
    "mockup_a_character.png",
    "mockup_a_animate.png",
    "mockup_a_shot.png",
    "mockup_a_render.png",
    "mockup_b_character.png",
    "mockup_b_body.png",
    "mockup_b_face.png",
    "mockup_b_polish.png",
    "mockup_b_shot.png",
]
expected_composite = [
    "mockup_a_overview.png",
    "mockup_b_overview.png",
    "compare_a_vs_b_main.png",
]


def _png_size(path):
    raw = path.read_bytes()
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", raw[16:24])


missing_pngs = []
bad_widths = []
for fname in expected_single:
    p = ui_dir / fname
    if not p.is_file():
        missing_pngs.append(fname)
        continue
    sz = _png_size(p)
    if sz is None or not (272 <= sz[0] <= 288) or sz[1] < 200:
        bad_widths.append("%s=%s" % (fname, sz))

for fname in expected_composite:
    p = ui_dir / fname
    if not p.is_file():
        missing_pngs.append(fname)
        continue
    sz = _png_size(p)
    if sz is None or sz[0] < 560 or sz[1] < 200:
        bad_widths.append("%s=%s" % (fname, sz))

check(
    "U-01 all 12 windowed mockup PNGs exist under docs/kyoushvi/ui/U-01/",
    not missing_pngs,
    missing_pngs or "12/12 present",
)
check(
    "U-01 single-tab screenshots are 280 +/- 8 px wide and composites are valid PNGs",
    not missing_pngs and not bad_widths,
    bad_widths or "all widths valid",
)

passed = sum(1 for _, ok, _ in RESULTS if ok)
failed = sum(1 for _, ok, _ in RESULTS if not ok)
print("U-01 mockups: %d passed, %d failed" % (passed, failed), flush=True)
sys.exit(1 if failed else 0)
