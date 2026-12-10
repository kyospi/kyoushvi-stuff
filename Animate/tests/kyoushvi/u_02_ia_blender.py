# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-02 headless Blender acceptance test: verifies the real Animate sidebar matches D-7 = B3
and ROADMAP-10 U-02 (UX-04, UX-05, PRODUCT-08, D-4).

Run:
    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_02_ia_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="u_02_ia_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(TMP / "animate_cfg")

RESULTS = []


def check(name, ok, detail=""):
    text = str(detail)[:400]
    RESULTS.append((name, bool(ok), text))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text != "" else ""), flush=True)


def _reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)

import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    activity,
    animate_sections,
    animate_ui,
    face_sliders,
    hand_sliders,
    migrate,
    shader_choice,
)

check(
    "U-02 addon loaded from this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)


class _OpProps:
    """Stand-in for Blender OperatorProperties so callers can assign op.animation = True."""

    def __init__(self, record):
        object.__setattr__(self, "_record", record)

    def __setattr__(self, name, value):
        self._record["op_props"][name] = value


class RecordingLayout:
    """Fake Blender UILayout that tracks controls, row grouping, More folds, main buttons, and labels."""

    def __init__(self, log=None, scale_y=1.0, in_more=False, open_more=False, row_id=0, next_row=None):
        self.log = log if log is not None else {
            "labels": [],
            "button_labels": [],
            "operators": [],
            "props": [],
            "prop_records": [],
            "popovers": [],
            "main_buttons": [],
            "more_folds": [],
            "controls_before_more": 0,
            "controls_total": 0,
            "tabs": [],
            "row_items": [],  # (kind, text, icon, row_id, in_more, data, prop_name, expand) for the row-fit check
        }
        self.scale_y = scale_y
        self.scale_x = 1.0
        self.enabled = True
        self.active = True
        self.alert = False
        self.alignment = "EXPAND"
        self.ui_units_x = 0.0
        self._in_more = in_more
        self._open_more = open_more
        self._row_id = row_id
        self._next_row = next_row if next_row is not None else [1]

    def _alloc_row(self):
        rid = self._next_row[0]
        self._next_row[0] += 1
        return rid

    def _child(self, in_more=None, new_row=False):
        # Nested rows inside an outer horizontal row share the outer row_id (e.g. pair = layout.row(); pair.row()...)
        if new_row and self._row_id == 0:
            rid = self._alloc_row()
        elif new_row:
            rid = self._row_id
        else:
            rid = self._row_id
        return RecordingLayout(
            self.log,
            scale_y=self.scale_y,
            in_more=self._in_more if in_more is None else in_more,
            open_more=self._open_more,
            row_id=rid,
            next_row=self._next_row,
        )

    def column(self, **_kwargs):
        return RecordingLayout(
            self.log,
            scale_y=self.scale_y,
            in_more=self._in_more,
            open_more=self._open_more,
            row_id=0,
            next_row=self._next_row,
        )

    def box(self, **_kwargs):
        return self.column()

    def row(self, **_kwargs):
        return self._child(new_row=True)

    def split(self, **_kwargs):
        return self._child(new_row=True)

    def grid_flow(self, columns=0, **_kwargs):
        child = self._child(new_row=True)
        if columns and child._row_id:
            self.log.setdefault("grid_columns", {})[child._row_id] = int(columns)  # N buttons per visual row
        return child

    def label(self, text="", icon="NONE", **_kwargs):
        if text:
            self.log["labels"].append((str(text), icon, self._row_id, self._in_more))
        self.log["row_items"].append(("label", text or "", icon, self._row_id, self._in_more, None, None, False))

    def operator(self, idname, text=None, icon="NONE", **_kwargs):
        rec = {
            "idname": idname,
            "text": text,
            "icon": icon,
            "in_more": self._in_more,
            "scale_y": self.scale_y,
            "row_id": self._row_id,
            "op_props": {},
        }
        self.log["operators"].append(rec)
        self.log["row_items"].append(("op", "" if text is None else text, icon, self._row_id, self._in_more,
                                      None, None, False))
        if text:
            self.log["button_labels"].append((str(text), self._row_id, self._in_more))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1
            if self.scale_y >= 1.2:
                self.log["main_buttons"].append((idname, text))
        return _OpProps(rec)

    def prop(self, data, name, text=None, expand=False, toggle=False, icon="NONE", **_kwargs):
        self.log["props"].append((name, self._in_more))
        self.log["prop_records"].append({
            "data": data,
            "name": name,
            "text": text,
            "expand": expand,
            "toggle": toggle,
            "icon": icon,
            "in_more": self._in_more,
            "row_id": self._row_id,
        })
        self.log["row_items"].append(("prop", text, icon, self._row_id, self._in_more, data, name, expand))
        if text:
            self.log["button_labels"].append((str(text), self._row_id, self._in_more))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def prop_enum(self, data, name, value, text=None, icon="NONE", **_kwargs):
        self.log["props"].append((name, self._in_more))
        self.log["tabs"].append((name, value, text, icon))
        self.log["row_items"].append(("op", text or "", icon, self._row_id, self._in_more, None, None, False))
        if text:
            self.log["button_labels"].append((str(text), self._row_id, self._in_more))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def popover(self, panel="", text="", icon="NONE", **_kwargs):
        self.log["popovers"].append((panel, text, icon, self._in_more))
        self.log["row_items"].append(("op", text or "", icon, self._row_id, self._in_more, None, None, False))
        if text:
            self.log["button_labels"].append((str(text), self._row_id, self._in_more))
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def panel(self, idname, default_closed=False):
        self.log["more_folds"].append((idname, default_closed))
        header = self._child(in_more=False, new_row=True)
        opened = self._open_more or not default_closed
        body = self._child(in_more=True) if opened else None
        return header, body

    def panel_prop(self, data, name):
        self.log["more_folds"].append((name, True))
        header = self._child(in_more=False, new_row=True)
        opened = self._open_more or bool(getattr(data, name, False))
        body = self._child(in_more=True) if opened else None
        return header, body

    def template_list(self, *_args, **_kwargs):
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def template_icon_view(self, *_args, **_kwargs):
        self.log["controls_total"] += 1
        if not self._in_more:
            self.log["controls_before_more"] += 1

    def separator(self, **_kwargs):
        pass

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: self._child()


def _all_registered_panels():
    out = []

    def _walk(cls):
        for sub in cls.__subclasses__():
            if getattr(sub, "is_registered", False):
                out.append(sub)
            _walk(sub)

    _walk(bpy.types.Panel)
    return out


def _sidebar_panels():
    return sorted(
        {
            cls for cls in _all_registered_panels()
            if cls.__module__.startswith("setup_wizard.kyoushvi.")
            and cls.bl_space_type == "VIEW_3D"
            and cls.bl_region_type == "UI"
            and getattr(cls, "bl_category", "") == "Animate"
        },
        key=lambda cls: cls.bl_order,
    )


def _narrow_ctx():
    return SimpleNamespace(
        scene=bpy.context.scene,
        view_layer=bpy.context.view_layer,
        window_manager=bpy.context.window_manager,
        screen=bpy.context.screen,
        workspace=bpy.context.workspace,   # W-11: Poses & library's Rotate button reads which tool it turned on
        region=SimpleNamespace(width=280),
        preferences=bpy.context.preferences,
        mode="OBJECT",
        selected_pose_bones=[],
        selected_objects=list(bpy.context.selected_objects),
        active_object=bpy.context.view_layer.objects.active,
        area=None,
    )


def _draw(panel_cls, ctx=None, open_more=False, method="draw"):
    layout = RecordingLayout(open_more=open_more)
    getattr(panel_cls, method)(SimpleNamespace(layout=layout), ctx or _narrow_ctx())
    return layout.log


# ================================================================ 1. Build a rich synthetic character
scene = bpy.context.scene
view_layer = bpy.context.view_layer
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end, scene.frame_current = 1, 120, 1


def _build_full_hero():
    rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Changli"
    view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    bones = [
        ("root", (0, 0, 0), (0, 0.3, 0), None),
        ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
        ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"),
        ("head", (0, 0, 1.5), (0, 0, 1.7), "chest"),
        ("foot_ik.L", (0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
        ("foot_ik.R", (-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
        ("breast.L", (0.08, -0.08, 1.25), (0.09, -0.15, 1.23), "chest"),
        ("breast.R", (-0.08, -0.08, 1.25), (-0.09, -0.15, 1.23), "chest"),
        ("hand_fk.L", (0.4, 0, 1.2), (0.48, 0, 1.2), "chest"),
        ("hand_fk.R", (-0.4, 0, 1.2), (-0.48, 0, 1.2), "chest"),
    ]
    for side, sx in (("L", 1.0), ("R", -1.0)):
        for f_idx, finger in enumerate(("thumb", "f_index", "f_middle", "f_ring", "f_pinky")):
            y = -0.04 + 0.02 * f_idx
            parent = "hand_fk.%s" % side
            for seg in range(1, 4):
                x0 = sx * (0.48 + 0.025 * (seg - 1))
                x1 = sx * (0.48 + 0.025 * seg)
                mch = "MCH-%s.0%d_drv.%s" % (finger, seg, side)
                bones.append((mch, (x0, y, 1.2), (x1, y, 1.2), parent))
                if seg == 3:
                    bones.append(("DEF-%s.03.%s" % (finger, side), (x0, y, 1.2), (x1, y, 1.2), mch))
                parent = mch
    for n in range(4):
        bones.append(("hair.%d" % n, (0, 0.1, 1.6 - 0.12 * n), (0, 0.1, 1.48 - 0.12 * n),
                      "head" if n == 0 else "hair.%d" % (n - 1)))
    for n in range(2):
        bones.append(("skirt.%d" % n, (0.12, 0, 0.95 - 0.12 * n), (0.12, 0, 0.83 - 0.12 * n),
                      "torso" if n == 0 else "skirt.%d" % (n - 1)))
    for name, head_at, tail_at, parent in bones:
        b = edit.new(name)
        b.head, b.tail = head_at, tail_at
        b.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    for side in ("L", "R"):
        for finger in ("thumb", "f_index", "f_middle", "f_ring", "f_pinky"):
            pb = rig.pose.bones["MCH-%s.02_drv.%s" % (finger, side)]
            pb.rotation_mode = "XYZ"
            drv = pb.driver_add("rotation_euler", 0).driver
            drv.expression = "0.0"
    hair_col = rig.data.collections.new("Hair")
    cloth_col = rig.data.collections.new("Clothes")
    for n in range(4):
        hair_col.assign(rig.data.bones["hair.%d" % n])
    for n in range(2):
        cloth_col.assign(rig.data.bones["skirt.%d" % n])

    # Face mesh with standard WuWa-like shape keys
    face_mesh = bpy.data.meshes.new("Face")
    face_mesh.from_pydata([(-0.1, -0.1, 1.5), (0.1, -0.1, 1.5), (0.1, -0.1, 1.7), (-0.1, -0.1, 1.7)], [], [(0, 1, 2, 3)])
    face_obj = bpy.data.objects.new("Face", face_mesh)
    scene.collection.objects.link(face_obj)
    face_obj.parent = rig
    face_obj.modifiers.new("Armature", "ARMATURE").object = rig
    face_obj.shape_key_add(name="Basis")
    for key_name in (
        "Mouth_A", "Mouth_I", "Mouth_U", "Mouth_E", "Mouth_O",
        "LPSmouthSmile", "Eye_Blink_L", "Eye_Blink_R", "Eye_Wink_L", "Brow_Up_L", "Brow_Up_R",
    ):
        face_obj.shape_key_add(name=key_name)

    body_mesh = bpy.data.meshes.new("Body")
    body_mesh.from_pydata([(x, y, z) for x in (-0.2, 0.2) for y in (-0.1, 0.1) for z in (0.0, 1.7)], [],
                          [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
    body_obj = bpy.data.objects.new("Body", body_mesh)
    scene.collection.objects.link(body_obj)
    body_obj.parent = rig
    body_obj.modifiers.new("Armature", "ARMATURE").object = rig

    scene.ky_character = rig
    face_sliders.set_up(scene, rig)
    hand_sliders.set_up(rig)
    return rig


# ================================================================ 2. Empty-scene tab & top chrome checks
EXPECTED_TABS = ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT")
actual_tabs = tuple(item[0] for item in animate_ui.TABS)
check("U02-1 real add-on has the 5 B3 task tabs (D-7 = B3)", actual_tabs == EXPECTED_TABS, actual_tabs)

tab_icons = [item[3] for item in animate_ui.TABS]
check(
    "U02-2 all 5 tabs have distinct valid icons",
    len(set(tab_icons)) == 5 and "NONE" not in tab_icons,
    tab_icons,
)

top_log = _draw(animate_ui.KYOUSHVI_PT_Animate)
top_props = {r["name"]: r for r in top_log["prop_records"]}
top_popovers = {p[0]: p for p in top_log["popovers"]}
check(
    "U02-3 top bar has Full look | Fast preview, Auto play toggle (B3), Reference popover, and Gear options",
    "ky_view_mode" in top_props
    and "ky_perf_auto" in top_props and top_props["ky_perf_auto"]["icon"] == "PLAY"
    and "KYOUSHVI_PT_ReferencePopover" in top_popovers and top_popovers["KYOUSHVI_PT_ReferencePopover"][2] == "WINDOW"
    and "KYOUSHVI_PT_FastPreviewOptions" in top_popovers
    and hasattr(bpy.types, "KYOUSHVI_PT_ReferencePopover")
    and bpy.types.KYOUSHVI_PT_ReferencePopover.bl_region_type == "HEADER",
    (list(top_props.keys()), list(top_popovers.keys())),
)

def _try_show_tab(tab):
    try:
        animate_ui.show_tab(bpy.context, tab)
        return True
    except (TypeError, ValueError):
        return False


# Without a character, Body/Face/Polish/Shot show empty card
empty_card_tabs = {}
for tab in EXPECTED_TABS:
    if _try_show_tab(tab):
        visible = [cls.bl_idname for cls in _sidebar_panels() if not hasattr(cls, "poll") or cls.poll(bpy.context)]
        empty_card_tabs[tab] = visible
    else:
        empty_card_tabs[tab] = ["UNAVAILABLE_TAB"]
_try_show_tab("CHARACTER")
check(
    "U02-4 without a character, Body/Face/Polish/Shot show the empty-state card",
    all(
        empty_card_tabs[t] == ["KYOUSHVI_PT_Animate", "KYOUSHVI_PT_AnimateEmpty", "KYOUSHVI_PT_AnimateActivity"]
        for t in ("BODY", "FACE", "POLISH", "SHOT")
    ),
    empty_card_tabs,
)

# ================================================================ 3. Full hero: structure, budgets, single home, D-4, B3
rig = _build_full_hero()
bpy.ops.kyoushvi.make_shot_ready()
scene.ky_broken_textures = 0

EXPECTED_SECTIONS_BY_TAB = {
    "CHARACTER": ["KYOUSHVI_PT_AnimateCharacter", "KYOUSHVI_PT_AnimateLook", "KYOUSHVI_PT_AnimateShader"],
    "BODY": [
        "KYOUSHVI_PT_AnimateMotion",
        "KYOUSHVI_PT_AnimateLibrary",
        "KYOUSHVI_PT_AnimateHands",
        "KYOUSHVI_PT_AnimateRagdoll",
    ],
    "FACE": ["KYOUSHVI_PT_AnimateFace", "KYOUSHVI_PT_AnimateLipsync"],
    "POLISH": ["KYOUSHVI_PT_AnimateAlive", "KYOUSHVI_PT_AnimateHairCloth", "KYOUSHVI_PT_Easing"],
    "SHOT": ["KYOUSHVI_PT_AnimateShot", "KYOUSHVI_PT_AnimateRender", "KYOUSHVI_PT_AnimateRenderFormats"],
}

panels_by_tab = {}
for tab in EXPECTED_TABS:
    if _try_show_tab(tab):
        visible = [cls for cls in _sidebar_panels() if not hasattr(cls, "poll") or cls.poll(bpy.context)]
        panels_by_tab[tab] = [
            cls for cls in visible
            if cls.bl_idname not in ("KYOUSHVI_PT_Animate", "KYOUSHVI_PT_AnimateEmpty", "KYOUSHVI_PT_AnimateActivity")
        ]
    else:
        panels_by_tab[tab] = []
_try_show_tab("CHARACTER")

tab_names_check = {t: [c.bl_idname for c in panels_by_tab[t]] for t in EXPECTED_TABS}
check(
    "U02-5 each of the 5 tabs shows the exact B3 sections in order (<= 5 sections/tab, PRODUCT-08)",
    all(tab_names_check[t] == EXPECTED_SECTIONS_BY_TAB[t] for t in EXPECTED_TABS)
    and all(len(panels_by_tab[t]) <= 5 for t in EXPECTED_TABS)
    and not hasattr(bpy.types, "KYOUSHVI_PT_AnimateReference")
    and not hasattr(bpy.types, "KYOUSHVI_PT_AnimateCharacterAdvanced")
    and not hasattr(bpy.types, "KYOUSHVI_PT_AnimateShotAdvanced"),
    tab_names_check,
)

check(
    "U02-6 Activity panel is DEFAULT_CLOSED (matches B3 screenshots)",
    "DEFAULT_CLOSED" in getattr(animate_ui.KYOUSHVI_PT_AnimateActivity, "bl_options", set()),
    getattr(animate_ui.KYOUSHVI_PT_AnimateActivity, "bl_options", set()),
)

# Control budgets (UX-04, U-02: literal <= 12 per section before More, <= 12 per tab default open, <= 1 main button)
# W-09 (Kyoushvi, 4 Dec 2026: "ditambahkan opsi limit distance", "buat 2 tombol ... physics dan damped tracking"): his
# own request adds the Limit Distance switch and a second main button to Hair & cloth, so the Polish tab may have 14
# and that section 2 main buttons.
TAB_BUDGET = {"POLISH": 14}
MAIN_BUTTONS = {"KYOUSHVI_PT_AnimateHairCloth": 2}
over_section = []
over_main = []
over_tab = {}
truncated = []
prop_homes = {}  # prop_name -> set of panel bl_idnames

MAX_LABEL_PX = 226.0  # usable width inside a 280 px Blender sidebar (same as U-01)
ctx280 = _narrow_ctx()

ROW_ICON_PX = 20.0  # one icon (or a checkbox square) at UI scale 1
ROW_PAD_PX = 16.0   # what Blender adds to a button's text when it estimates the row (ui_text_icon_width)
row_slack = []  # (px to spare, panel, row, text): the tightest rows go in the U02-11 detail
ROW_MIN_PAD_PX = 6.0  # under this much room around its text a button clips the text with an ellipsis


def _row_fit(owner, log, ctx=None):
    """Truncated texts in each horizontal row before More: Blender shrinks a full row in proportion to each item's
    estimated width (text + icon + padding); a text whose share is narrower than the text itself gets cut."""
    ctx = ctx or ctx280
    rows = {}
    for kind, text, icon, rid, in_more, data, name, expand in log["row_items"]:
        if rid == 0 or in_more:
            continue
        items = rows.setdefault(rid, [])
        icon_px = 0.0 if icon in (None, "NONE", "") else ROW_ICON_PX
        if kind == "prop":
            rna = data.bl_rna.properties.get(name) if data is not None and hasattr(data, "bl_rna") else None
            if rna is not None and rna.type == "ENUM" and expand:
                for item in rna.enum_items:
                    items.append((item.name, icon_px, True))
                continue
            label = rna.name if (text is None and rna is not None) else (text or "")
            if rna is not None and rna.type == "BOOLEAN" and icon_px == 0.0:
                icon_px = ROW_ICON_PX  # the checkbox square
            # Sliders, menus and number fields fill the room left; only their label must fit.
            items.append((label, icon_px, True))
        else:
            items.append((text, icon_px, kind != "label"))
    visual_rows = []
    for rid, items in rows.items():
        step = log.get("grid_columns", {}).get(rid) or len(items)
        visual_rows.extend(("%d.%d" % (rid, start // step), items[start:start + step])
                           for start in range(0, len(items), step))
    out = []
    for rid, items in visual_rows:
        widths = [(t, activity.text_width(ctx, t) if t else 0.0, ipx, is_button) for t, ipx, is_button in items]
        estimate = [tw + ipx + (ROW_PAD_PX if t else 4.0) for t, tw, ipx, _b in widths]
        total = sum(estimate)
        factor = min(1.0, MAX_LABEL_PX / total) if total else 1.0
        for (t, tw, ipx, _b), est in zip(widths, estimate):
            if t:
                row_slack.append((round(est * factor - (tw + ipx + ROW_MIN_PAD_PX), 1), owner, rid, t))
            if t and est * factor < tw + ipx + ROW_MIN_PAD_PX:
                out.append("%s row %s: %r (%.0f px of %.0f)" % (owner, rid, t, est * factor, tw + ipx + ROW_MIN_PAD_PX))
    return out


# The row model must catch a row that clearly cannot fit (guards against a check that never fires).
_overfull = RecordingLayout()
_row = _overfull.row()
for _text in ("Make Everything Now", "Clear Everything Now", "Keep Everything"):
    _row.operator("wm.dummy", text=_text)
check("U02-11a row-fit model flags an overfull 280 px row (self-test)", len(_row_fit("selftest", _overfull.log)) >= 2,
      _row_fit("selftest", _overfull.log))

# Include Top panel props in single-home audit (exclude panel-state tab switcher ky_tab / ky_tab_switch)
top_open = _draw(animate_ui.KYOUSHVI_PT_Animate, ctx=ctx280, open_more=True)
for pname, _in_more in top_open["props"]:
    if pname.startswith("ky_") and pname not in ("ky_tab", "ky_tab_switch", "ky_character_choice"):
        prop_homes.setdefault(pname, set()).add("KYOUSHVI_PT_Animate")

# Include Reference popover props in single-home audit
if hasattr(bpy.types, "KYOUSHVI_PT_ReferencePopover"):
    ref_open = _draw(bpy.types.KYOUSHVI_PT_ReferencePopover, ctx=ctx280, open_more=True)
    for pname, _in_more in ref_open["props"]:
        if pname.startswith("ky_"):
            prop_homes.setdefault(pname, set()).add("KYOUSHVI_PT_ReferencePopover")

for tab in EXPECTED_TABS:  # the top bar draws the open tab's name, the other tabs as icons
    _try_show_tab(tab)
    truncated.extend(_row_fit("KYOUSHVI_PT_Animate[%s]" % tab,
                              _draw(animate_ui.KYOUSHVI_PT_Animate, ctx=ctx280, open_more=False)))

tab_default_counts = {}
section_before_counts = {}

for tab in EXPECTED_TABS:
    _try_show_tab(tab)
    tab_default = 0
    for cls in panels_by_tab[tab]:
        is_open_default = "DEFAULT_CLOSED" not in getattr(cls, "bl_options", set())
        # Default mode check
        log_closed = _draw(cls, ctx=ctx280, open_more=False)
        before_more = log_closed["controls_before_more"]
        section_before_counts[cls.bl_idname] = before_more
        if before_more > 12:
            over_section.append("%s=%d" % (cls.bl_idname, before_more))
        if len(log_closed["main_buttons"]) > MAIN_BUTTONS.get(cls.bl_idname, 1):
            over_main.append("%s=%d (%s)" % (cls.bl_idname, len(log_closed["main_buttons"]), log_closed["main_buttons"]))
        if is_open_default:
            tab_default += before_more

        # Truncation check at 280 px (section title, button labels, expanded enum rows)
        for text in [cls.bl_label] + [lbl for lbl, _rid, in_m in log_closed["button_labels"] if not in_m]:
            w = activity.text_width(ctx280, text)
            if w > MAX_LABEL_PX:
                truncated.append("%s: %r (%.1f px)" % (cls.bl_idname, text, w))

        truncated.extend(_row_fit(cls.bl_idname, log_closed))
        # Check expanded enum rows (accounting for multiple expanded enums on the same row, e.g. Walk Female|Male + In Place|Forward)
        row_items = {}
        row_label_px = {}
        for lbl, _icon, rid, in_m in log_closed["labels"]:
            if not in_m:
                row_label_px[rid] = row_label_px.get(rid, 0.0) + activity.text_width(ctx280, lbl) + 8.0
        for rec in log_closed["prop_records"]:
            if not rec["expand"] or rec["in_more"]:
                continue
            rna = rec["data"].bl_rna.properties.get(rec["name"])
            if rna is None or rna.type != "ENUM":
                continue
            items = [it.name for it in rna.enum_items]
            row_items.setdefault(rec["row_id"], []).extend((rec["name"], it) for it in items)
        for rid, pairs in row_items.items():
            usable = MAX_LABEL_PX - row_label_px.get(rid, 0.0)
            per_btn = (usable / max(1, len(pairs))) - 4.0
            for pname, item_name in pairs:
                w = activity.text_width(ctx280, item_name)
                if w > per_btn:
                    truncated.append("%s.%s: %r (%.1f > %.1f px)" % (cls.bl_idname, pname, item_name, w, per_btn))

        # Open More (and alternate modes for Motion & Ragdoll) to audit every ky_* property home
        mode_runs = [None]
        if cls.bl_idname == "KYOUSHVI_PT_AnimateMotion":
            mode_runs = [("ky_motion_kind", "WALK"), ("ky_motion_kind", "DANCE"), ("ky_motion_kind", "IDLE")]
        elif cls.bl_idname == "KYOUSHVI_PT_AnimateRagdoll":
            mode_runs = [("ky_ragdoll_mode", "LIMP"), ("ky_ragdoll_mode", "POWERED")]
        for mode in mode_runs:
            if mode is not None:
                prop_m, val_m = mode
                if prop_m == "ky_motion_kind":
                    bpy.context.window_manager.ky_motion_kind = val_m
                else:
                    setattr(scene, prop_m, val_m)
                # Also check per-mode before-More budget <= 12
                m_closed = _draw(cls, ctx=ctx280, open_more=False)
                if m_closed["controls_before_more"] > 12:
                    over_section.append("%s[%s]=%d" % (cls.bl_idname, val_m, m_closed["controls_before_more"]))
            log_open = _draw(cls, ctx=ctx280, open_more=True)
            for pname, _in_more in log_open["props"]:
                if pname.startswith("ky_") and not pname.startswith("ky_more_"):
                    prop_homes.setdefault(pname, set()).add(cls.bl_idname)
        if cls.bl_idname == "KYOUSHVI_PT_AnimateMotion":
            bpy.context.window_manager.ky_motion_kind = "WALK"
        elif cls.bl_idname == "KYOUSHVI_PT_AnimateRagdoll":
            scene.ky_ragdoll_mode = "LIMP"

    tab_default_counts[tab] = tab_default
    if tab_default > TAB_BUDGET.get(tab, 12):
        over_tab[tab] = tab_default

animate_ui.show_tab(bpy.context, "CHARACTER")

# ROADMAP U-02 / UX-04 literal threshold: <= 12 controls per section before More
check(
    "U02-7 every section has <= 12 controls before More (UX-04, U-02)",
    not over_section,
    over_section or section_before_counts,
)
# ROADMAP U-02 / UX-04 literal threshold: <= 12 default controls per tab
check(
    "U02-8 every tab has <= 12 default open controls before More (UX-04, U-02; Polish 14, W-09)",
    not over_tab,
    over_tab or tab_default_counts,
)
# ROADMAP U-02 / D-4: <= 1 main button per section
check(
    "U02-9 every section has <= 1 main button before More (D-4; Hair & cloth 2, W-09)",
    not over_main,
    over_main or "all <= 1",
)
# ROADMAP U-02 / UX-05: each ky_* property drawn in exactly 1 panel
dupes = {k: sorted(v) for k, v in prop_homes.items() if len(v) > 1}
check(
    "U02-10 every ky_* property is drawn in exactly 1 panel (UX-05, U-02)",
    not dupes and len(prop_homes) >= 25,
    dupes or "%d unique ky_* properties" % len(prop_homes),
)
# ROADMAP U-02: 0 truncated labels at 280 px
check(
    "U02-11 0 truncated labels at 280 px (U-02)",
    not truncated,
    truncated or "0 truncated; tightest rows: %s" % sorted(s for s in row_slack if s[1] != "selftest")[:3],
)

# ================================================================ 4. D-4 merges/hides & B3 refinements
# D-4.1 Overlap inside Make it alive > More
alive_closed = _draw(animate_sections.KYOUSHVI_PT_AnimateAlive, open_more=False)
alive_open = _draw(animate_sections.KYOUSHVI_PT_AnimateAlive, open_more=True)
alive_closed_props = {r["name"] for r in alive_closed["prop_records"] if not r["in_more"]}
check(
    "U02-12 D-4 Make it alive has only Overlap/Easing/Blinks before More (no Breathing/Hair/Chest), Overlap Selected in More",
    alive_closed_props == {"ky_magic_overlap", "ky_magic_easing", "ky_magic_blinks"}
    and not any(o["idname"] == "kyoushvi.overlap_selected" and not o["in_more"] for o in alive_closed["operators"])
    and any(o["idname"] == "kyoushvi.overlap_selected" and o["in_more"] for o in alive_open["operators"]),
    (sorted(alive_closed_props), [(o["idname"], o["in_more"]) for o in alive_open["operators"]]),
)

# D-4.2 Chest in Hair & cloth (not Motion), Feel on 1 row, Chest Softness, Breeze in More
motion_closed = _draw(animate_sections.KYOUSHVI_PT_AnimateMotion, open_more=False)
motion_props_before = {r["name"]: r for r in motion_closed["prop_records"] if not r["in_more"]}
hair_closed = _draw(animate_sections.KYOUSHVI_PT_AnimateHairCloth, open_more=False)
hair_open = _draw(animate_sections.KYOUSHVI_PT_AnimateHairCloth, open_more=True)
hair_props_before = {r["name"]: r for r in hair_closed["prop_records"] if not r["in_more"]}
feel_before = [p for p in hair_props_before if p.startswith("ky_spring_preset")]
breeze_ops = [(o["idname"], o["text"], o["in_more"]) for o in hair_open["operators"]
              if o["idname"] in ("kyoushvi.add_sway", "kyoushvi.remove_sway")]
check(
    "U02-13 D-4/B3 Chest in Hair & cloth (not Motion), Feel 1 row, Chest Softness, Breeze under More",
    "ky_chest_bounce" not in motion_props_before
    and "ky_chest_bounce" in hair_props_before
    and "ky_chest_softness" in hair_props_before
    and len(feel_before) == 1
    and ("kyoushvi.add_sway", "Make Breeze", True) in breeze_ops
    and ("kyoushvi.remove_sway", "Clear Breeze", True) in breeze_ops,
    (sorted(hair_props_before), feel_before, breeze_ops),
)

# B3 Walk: Female|Male and In Place|Forward on one row
check(
    "U02-14 B3 Motion Walk puts Female|Male and In Place|Forward on one row",
    "ky_walk_body" in motion_props_before and "ky_walk_mode" in motion_props_before
    and motion_props_before["ky_walk_body"]["row_id"] == motion_props_before["ky_walk_mode"]["row_id"],
    {k: motion_props_before[k]["row_id"] for k in ("ky_walk_body", "ky_walk_mode") if k in motion_props_before},
)

# D-4.5 Ragdoll labelled Beta
check(
    "U02-15 D-4 Ragdoll section is labelled 'Ragdoll (Beta)'",
    animate_sections.KYOUSHVI_PT_AnimateRagdoll.bl_label == "Ragdoll (Beta)",
    animate_sections.KYOUSHVI_PT_AnimateRagdoll.bl_label,
)

# D-4.6 Fix Textures conditional & B3 Apply shader conditional & Jonn experimental
scene.ky_broken_textures = 0
rig[shader_choice.APPLIED] = "BUILT_IN"
scene.ky_shader_wuwa = "BUILT_IN"
char_clean = _draw(animate_ui.KYOUSHVI_PT_AnimateCharacter, open_more=False)
scene.ky_broken_textures = 2
scene.ky_shader_wuwa = "JONN"
char_diff = _draw(animate_ui.KYOUSHVI_PT_AnimateCharacter, open_more=False)
scene.ky_broken_textures = 0
scene.ky_shader_wuwa = "BUILT_IN"
jonn_item = next(it for it in bpy.types.Scene.bl_rna.properties["ky_shader_wuwa"].enum_items if it.identifier == "JONN")
check(
    "U02-16 D-4/B3 Fix Textures only when broken; Apply shader only when choice differs; Jonn experimental",
    not any(o["idname"] == "kyoushvi.fix_textures" for o in char_clean["operators"])
    and any(o["idname"] == "kyoushvi.fix_textures" for o in char_diff["operators"])
    and not any(o["idname"] == "kyoushvi.switch_shader" for o in char_clean["operators"])
    and any(o["idname"] == "kyoushvi.switch_shader" for o in char_diff["operators"])
    and "experimental" in jonn_item.name.lower(),
    (
        [o["idname"] for o in char_clean["operators"]],
        [o["idname"] for o in char_diff["operators"]],
        jonn_item.name,
    ),
)

# B3 Lipsync: Strength under More, Lyrics with FILE_PATH folder button before More
lip_cls = getattr(animate_sections, "KYOUSHVI_PT_AnimateLipsync", None)
if lip_cls is not None:
    lip_closed = _draw(lip_cls, open_more=False)
    lip_open = _draw(lip_cls, open_more=True)
    lip_before = {r["name"] for r in lip_closed["prop_records"] if not r["in_more"]}
    lip_more = {r["name"] for r in lip_open["prop_records"] if r["in_more"]}
    lyrics_rna = bpy.types.Scene.bl_rna.properties["ky_lipsync_lyrics"]
    check(
        "U02-17 B3 Lipsync has Lyrics (FILE_PATH) before More and Strength under More",
        "ky_lipsync_lyrics" in lip_before and lyrics_rna.subtype == "FILE_PATH"
        and "ky_lipsync_strength" not in lip_before and "ky_lipsync_strength" in lip_more,
        (sorted(lip_before), sorted(lip_more), lyrics_rna.subtype),
    )
else:
    check("U02-17 B3 Lipsync has Lyrics (FILE_PATH) before More and Strength under More", False, "no KYOUSHVI_PT_AnimateLipsync")

# B3 Render: Preview Video (50%) before More, Render Image under More, Render Video main button
ren_closed = _draw(animate_ui.KYOUSHVI_PT_AnimateRender, open_more=False)
ren_open = _draw(animate_ui.KYOUSHVI_PT_AnimateRender, open_more=True)
has_video_main = any(
    o["idname"] == "render.render" and o["op_props"].get("animation") is True and o["scale_y"] >= 1.2 and not o["in_more"]
    for o in ren_closed["operators"]
)
has_preview_before = any(
    o["idname"] == "kyoushvi.render_preview_video" and not o["in_more"]
    for o in ren_closed["operators"]
)
# U-08: Render Image is kyoushvi.render_image (renders and saves the still next to the video), still under More
has_img_before = any(
    (o["idname"] == "kyoushvi.render_image"
     or (o["idname"] == "render.render" and not o["op_props"].get("animation"))) and not o["in_more"]
    for o in ren_closed["operators"]
)
has_img_more = any(
    o["idname"] == "kyoushvi.render_image" and o["text"] == "Render Image" and o["in_more"]
    for o in ren_open["operators"]
)
check(
    "U02-18 B3 Render has Render Video (main) + Preview Video (50%) before More, Render Image under More",
    has_video_main and has_preview_before and not has_img_before and has_img_more,
    [(o["idname"], o["text"], o["in_more"], o["op_props"]) for o in ren_open["operators"]],
)

# ================================================================ 5. Click count across 5 common jobs (<= 21, U-02)
def _count_clicks_for_jobs():
    # Compute clicks directly from live panel layout (open/closed state + which tab holds each panel)
    def _panel_open(cls):
        return "DEFAULT_CLOSED" not in getattr(cls, "bl_options", set())

    def _clicks_to_op(current_tab, target_tab, cls, op_idname, extra_clicks=0):
        clicks = 0
        if current_tab != target_tab:
            clicks += 1  # click tab
        if not _panel_open(cls):
            clicks += 1  # expand section
        log = _draw(cls, open_more=False)
        if not any(o["idname"] == op_idname and not o["in_more"] for o in log["operators"]):
            clicks += 1  # expand More
        clicks += 1 + extra_clicks  # click operator + any option/confirm
        return clicks, target_tab

    # 1. Set up character (from Character tab): click Set Up Character... + confirm file = 2
    c1, _ = _clicks_to_op("CHARACTER", "CHARACTER", animate_ui.KYOUSHVI_PT_AnimateCharacter, "kyoushvi.setup_character", 1)
    # 2. Make Walk (from Character tab): click Body tab + Make Walk = 2
    c2, _ = _clicks_to_op("CHARACTER", "BODY", animate_sections.KYOUSHVI_PT_AnimateMotion, "kyoushvi.make_walk_cycle", 0)
    # 3. Make alive (from Body tab): Polish tab + Make Magic + Physics (Hair & cloth) = 3
    c3a, t = _clicks_to_op("BODY", "POLISH", animate_sections.KYOUSHVI_PT_AnimateAlive, "kyoushvi.magic", 0)
    hc_op = "kyoushvi.make_hair_cloth" if hasattr(bpy.ops.kyoushvi, "make_hair_cloth") else "kyoushvi.bake_spring"
    c3b, _ = _clicks_to_op(t, "POLISH", animate_sections.KYOUSHVI_PT_AnimateHairCloth, hc_op, 0)
    c3 = c3a + c3b
    # 4. 15s short (from Character): Shot(Song+confirm) -> Body(Dance+Make Dance) -> Face(Lipsync+confirm) -> Polish(Hair&Cloth) -> Shot(ShotReady) = 13
    t = "CHARACTER"
    c4a, t = _clicks_to_op(t, "SHOT", animate_ui.KYOUSHVI_PT_AnimateShot, "kyoushvi.add_song", 1)
    bpy.context.window_manager.ky_motion_kind = "DANCE"
    c4b, t = _clicks_to_op(t, "BODY", animate_sections.KYOUSHVI_PT_AnimateMotion, "kyoushvi.make_bounce", 1)
    bpy.context.window_manager.ky_motion_kind = "WALK"
    if lip_cls is not None:
        c4c, t = _clicks_to_op(t, "FACE", lip_cls, "kyoushvi.lipsync", 1)
    else:
        c4c = 99
    c4d, t = _clicks_to_op(t, "POLISH", animate_sections.KYOUSHVI_PT_AnimateHairCloth, hc_op, 0)
    c4e, t = _clicks_to_op(t, "SHOT", animate_ui.KYOUSHVI_PT_AnimateShot, "kyoushvi.make_shot_ready", 0)
    c4 = c4a + c4b + c4c + c4d + c4e
    # 5. Render video (from Shot tab right after Make Shot Ready): click Render Video = 1
    c5, _ = _clicks_to_op("SHOT", "SHOT", animate_ui.KYOUSHVI_PT_AnimateRender, "render.render", 0)
    return {"setup": c1, "walk": c2, "alive": c3, "short_15s": c4, "render": c5, "total": c1 + c2 + c3 + c4 + c5}


clicks = _count_clicks_for_jobs()
check(
    "U02-19 the 5 common jobs take <= 21 clicks total (ROADMAP U-02 / U-01 B3)",
    clicks["total"] <= 21,
    clicks,
)

# ================================================================ 6. Old .blend 4-tab migration (migrate.py)
# Verify show_tab maps legacy names
from_animate = animate_ui.open_tab(bpy.context) if _try_show_tab("ANIMATE") else "ERR"
from_render = animate_ui.open_tab(bpy.context) if _try_show_tab("RENDER") else "ERR"
# Scripts and older tests that still set Scene.ky_tab to an old name (p0_08 bench, measure.py users).
scene_alias = []
for old_name in ("ANIMATE", "RENDER"):
    try:
        bpy.context.scene.ky_tab = old_name
        scene_alias.append((animate_ui.open_tab(bpy.context), bpy.context.scene.ky_tab))
    except TypeError as error:
        scene_alias.append(("ERR", str(error)[:80]))
check(
    "U02-20 show_tab and Scene.ky_tab map legacy tab names (ANIMATE->BODY, RENDER->SHOT)",
    from_animate == "BODY" and from_render == "SHOT" and scene_alias == [("BODY", "BODY"), ("SHOT", "SHOT")],
    (from_animate, from_render, scene_alias),
)

# Simulate .blend files saved by the 4-tab Animate before S1-95: Scene.ky_tab was a stored enum (0=CHARACTER,
# 1=ANIMATE, 2=SHOT, 3=RENDER). Blender 5 saves bpy.props values in the ID's system properties (probed 30 Nov 2026:
# the window manager's properties are not saved at all, so after S1-95 no tab is stored in a file). Save, reload
# (load_post runs migrate.upgrade), then check the open tab, that the stored value is gone, and that a second
# upgrade changes nothing. Old scripts that wrote scene["ky_tab"] as a custom property are covered too.
def _legacy_reload(old_idx, system):
    scene = bpy.context.scene
    group = scene.bl_system_properties_get(do_create=True) if system else scene
    group["ky_tab"] = old_idx
    animate_ui.show_tab(bpy.context, "POLISH")  # the tab open before loading must not leak into the loaded file
    blend = TMP / ("legacy_scene_tab_%d_%s.blend" % (old_idx, "sys" if system else "custom"))
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    scene = bpy.context.scene
    left = [g for g in (scene.bl_system_properties_get(), scene) if g is not None and "ky_tab" in g]
    got = animate_ui.open_tab(bpy.context)
    second = migrate.upgrade()
    return got, not left, second["counts"].get("tabs", 0)


LEGACY = ((0, "CHARACTER"), (1, "BODY"), (2, "SHOT"), (3, "SHOT"))
scene_mig_results = {old_idx: _legacy_reload(old_idx, True) for old_idx, _new in LEGACY}
custom_mig_results = {old_idx: _legacy_reload(old_idx, False) for old_idx, _new in ((1, "BODY"), (3, "SHOT"))}

# A file saved with no stored tab (every file since S1-95) and the new tabs FACE / POLISH: upgrade leaves them alone.
new_keep = {}
for new_tab in ("FACE", "POLISH"):
    if _try_show_tab(new_tab):
        res = migrate.upgrade()
        new_keep[new_tab] = (animate_ui.open_tab(bpy.context), res["counts"].get("tabs", 0))
    else:
        new_keep[new_tab] = ("UNAVAILABLE", -1)

check(
    "U02-21 old .blend files (0/1/2/3 -> CHARACTER/BODY/SHOT/SHOT) migrate cleanly & idempotently; FACE/POLISH preserved",
    all(scene_mig_results[i] == (exp, True, 0) for i, exp in LEGACY)
    and custom_mig_results == {1: ("BODY", True, 0), 3: ("SHOT", True, 0)}
    and new_keep == {"FACE": ("FACE", 0), "POLISH": ("POLISH", 0)},
    (scene_mig_results, custom_mig_results, new_keep),
)

failed = [name for name, ok, _detail in RESULTS if not ok]
print(
    "U-02 IA %s: %d/%d passed (%d failed)" % ("FAILED" if failed else "PASSED", len(RESULTS) - len(failed), len(RESULTS), len(failed)),
    flush=True,
)
sys.exit(1 if failed else 0)
