# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-03 measurement helpers: headless Animate sidebar redraw timing and drawn-layout snapshots.

Measures a full Animate sidebar redraw on a synthetic 1800-frame spring rig (600 F-curves x 1800 keys =
1,080,000 keys, matching Changli's scale) or on a read-only .blend file, and captures every label,
operator, prop, prop_enum, popover and fold drawn so before/after output can be diffed exactly.

Run standalone inside Blender 5.2:
    blender --background --factory-startup --python tools/kyoushvi/qa/x_03_sidebar.py [-- --blend path.blend]
"""
import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np


class RecordingLayout:
    """Stand-in for bpy.types.UILayout that records every widget drawn in exact call order."""

    def __init__(self, events=None, open_folds=None, alert=False, scale_y=1.0, active=True, enabled=True):
        self.events = [] if events is None else events
        self.open_folds = set() if open_folds is None else open_folds
        self.alert = alert
        self.scale_y = scale_y
        self.scale_x = 1.0
        self.active = active
        self.enabled = enabled
        self.alignment = "EXPAND"
        self.ui_units_x = 0.0
        self.ui_units_y = 0.0
        self.use_property_split = False
        self.use_property_decorate = True

    def _child(self):
        return RecordingLayout(
            self.events, self.open_folds,
            alert=self.alert, scale_y=self.scale_y, active=self.active, enabled=self.enabled,
        )

    def label(self, text="", icon="NONE", **_kwargs):
        self.events.append(("label", text, icon, self.alert))

    def operator(self, idname, text="", icon="NONE", depress=False, emboss=True, **_kwargs):
        self.events.append((
            "operator", idname, text, icon,
            self.alert, self.scale_y, self.enabled, depress, emboss,
        ))
        return SimpleNamespace()

    def prop(self, _data, name, text=None, icon="NONE", toggle=False, expand=False, slider=False, **_kwargs):
        self.events.append(("prop", name, text, icon, toggle, expand, slider, self.active))

    def prop_enum(self, _data, name, value, text=None, icon="NONE", **_kwargs):
        self.events.append(("prop_enum", name, value, text, icon))

    def popover(self, panel="", text="", icon="NONE", **_kwargs):
        self.events.append(("popover", panel, text, icon))

    def template_list(self, listtype_name, _list_id, _dataptr, propname, _active_dataptr, active_propname, **_kwargs):
        self.events.append(("template_list", listtype_name, propname, active_propname))

    def template_icon_view(self, _data, propname, **_kwargs):
        self.events.append(("template_icon_view", propname))

    def separator(self, factor=1.0, **_kwargs):
        self.events.append(("separator", factor))

    def panel(self, idname, default_closed=False):
        self.events.append(("panel", idname, default_closed))
        closed = default_closed and idname not in self.open_folds
        return self._child(), (None if closed else self._child())

    def panel_prop(self, data, name):
        opened = bool(getattr(data, name, False))
        self.events.append(("panel_prop", name, opened))
        return self._child(), (self._child() if opened else None)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: self._child()


def build_synthetic_spring_rig(scene, view_layer, *, spring_bones=150, frames=1800, select_all_keys=True):
    """Build a synthetic character rig with `spring_bones` hair/cloth chains, body/chest controls,
    and an `frames`-frame spring action (4 * spring_bones F-curves x `frames` keys)."""
    import bpy
    from setup_wizard.kyoushvi import results

    rig = bpy.data.objects.new("SidebarHeroRig", bpy.data.armatures.new("SidebarHeroRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "SidebarHero"
    view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones

    core = [
        ("root", (0, 0, 0), (0, 0.3, 0), None),
        ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
        ("hips", (0, 0, 0.95), (0, 0.1, 0.95), "torso"),
        ("chest", (0, 0, 1.25), (0, 0, 1.45), "torso"),
        ("neck", (0, 0, 1.45), (0, 0, 1.55), "chest"),
        ("head", (0, 0, 1.55), (0, 0, 1.75), "neck"),
        ("foot_ik.L", (0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
        ("foot_ik.R", (-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
        ("breast.L", (0.08, -0.08, 1.25), (0.09, -0.15, 1.23), "chest"),
        ("breast.R", (-0.08, -0.08, 1.25), (-0.09, -0.15, 1.23), "chest"),
        ("thigh_fk.L", (0.1, 0, 0.9), (0.1, 0, 0.5), "hips"),
        ("thigh_fk.R", (-0.1, 0, 0.9), (-0.1, 0, 0.5), "hips"),
    ]
    for name, head_at, tail_at, parent in core:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None

    hair_names = []
    cloth_names = []
    hair_chains = max(1, (spring_bones * 2) // 3 // 5)
    cloth_chains = max(1, (spring_bones - hair_chains * 5) // 5)
    for chain_idx in range(hair_chains):
        parent_name = "head"
        x_off = -0.15 + 0.30 * (chain_idx / max(1, hair_chains - 1))
        for seg in range(5):
            bname = "hair_%02d.%d" % (chain_idx, seg)
            bone = edit.new(bname)
            bone.head = (x_off, 0.1, 1.65 - 0.12 * seg)
            bone.tail = (x_off, 0.1, 1.53 - 0.12 * seg)
            bone.parent = edit[parent_name]
            parent_name = bname
            hair_names.append(bname)
    for chain_idx in range(cloth_chains):
        parent_name = "torso"
        x_off = -0.18 + 0.36 * (chain_idx / max(1, cloth_chains - 1))
        for seg in range(5):
            bname = "skirt_%02d.%d" % (chain_idx, seg)
            bone = edit.new(bname)
            bone.head = (x_off, 0.05, 0.95 - 0.12 * seg)
            bone.tail = (x_off, 0.05, 0.83 - 0.12 * seg)
            bone.parent = edit[parent_name]
            parent_name = bname
            cloth_names.append(bname)

    bpy.ops.object.mode_set(mode="OBJECT")
    hair_col = rig.data.collections.new("Hair")
    cloth_col = rig.data.collections.new("Clothes")
    for bname in hair_names:
        hair_col.assign(rig.data.bones[bname])
    for bname in cloth_names:
        cloth_col.assign(rig.data.bones[bname])

    all_spring = [rig.pose.bones[n] for n in hair_names + cloth_names]
    populate_spring_action(rig, all_spring, frames=frames, select_all_keys=select_all_keys)
    results.remember(rig, results.SPRING, {
        "HAIR": {"settings": {"preset": "HAIR", "collide": True}, "start": 1, "end": frames},
        "CLOTHES": {"settings": {"preset": "CLOTHES", "collide": True}, "start": 1, "end": frames},
    })
    return rig, len(all_spring) * 4


def populate_spring_action(rig, bones, *, frames=1800, select_all_keys=True):
    """Populate a layered Blender 5.2 action with `frames` quaternion keyframes per bone in `bones`."""
    import bpy

    act = bpy.data.actions.new(rig.name + "_Spring1800")
    rig.animation_data_create()
    rig.animation_data.action = act
    slot = act.slots.new(id_type="OBJECT", name=rig.name)
    rig.animation_data.action_slot = slot
    layer = act.layers.new("Layer")
    strip = layer.strips.new(type="KEYFRAME")
    bag = strip.channelbag(slot, ensure=True)

    frame_axis = np.arange(1, frames + 1, dtype=np.float32)
    co = np.empty(frames * 2, dtype=np.float32)
    co[0::2] = frame_axis
    co[1::2] = 0.0
    sel = np.ones(frames, dtype=bool) if select_all_keys else np.zeros(frames, dtype=bool)

    for bone in bones:
        dp = bone.path_from_id("rotation_quaternion")
        for idx in range(4):
            fc = bag.fcurves.new(dp, index=idx)
            fc.keyframe_points.add(frames)
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("select_control_point", sel)
            fc.update()
    return len(bag.fcurves)


def animate_panels(include_activity=False):
    """All panels drawn on the Animate sidebar tab, in top-to-bottom bl_order."""
    from setup_wizard.kyoushvi import ae_curve, animate_sections, animate_ui

    panels = [animate_ui.KYOUSHVI_PT_Animate] + list(animate_sections.SECTIONS) + [ae_curve.KYOUSHVI_PT_Easing]
    if include_activity:
        panels.append(animate_ui.KYOUSHVI_PT_AnimateActivity)
    return panels


def draw_one_pass(context, *, open_all=False, open_panels=None, open_folds=None, include_activity=False):
    """Run one headless sidebar redraw across all Animate panels (Body, Face and Polish tabs).

    Returns (snapshots: {panel_name: {"header": [...], "preset": [...], "body": [...]}},
             timings_ms: {panel_name: float},
             total_ms: float).
    """
    from setup_wizard.kyoushvi import animate_ui

    panels = animate_panels(include_activity=include_activity)
    open_set = set(open_panels or ())
    snapshots = {}
    timings = {}
    total = 0.0
    saved_tab = animate_ui.open_tab(context)
    try:
        for cls in panels:
            panel_tab = getattr(cls, "tab", "") or ("POLISH" if cls.bl_idname == "KYOUSHVI_PT_Easing" else "")
            if panel_tab and animate_ui.open_tab(context) != panel_tab:
                animate_ui.show_tab(context, panel_tab)
            is_open = (
                open_all or (cls.bl_idname in open_set) or ("DEFAULT_CLOSED" not in getattr(cls, "bl_options", set()))
            )
            h_layout = RecordingLayout(open_folds=open_folds)
            p_layout = RecordingLayout(open_folds=open_folds)
            b_layout = RecordingLayout(open_folds=open_folds)
            t0 = time.perf_counter()
            visible = True if not hasattr(cls, "poll") else bool(cls.poll(context))
            if visible:
                if "draw_header" in vars(cls):
                    cls.draw_header(SimpleNamespace(layout=h_layout), context)
                if "draw_header_preset" in vars(cls):
                    cls.draw_header_preset(SimpleNamespace(layout=p_layout), context)
                if is_open:
                    cls.draw(SimpleNamespace(layout=b_layout), context)
            dt = (time.perf_counter() - t0) * 1000.0
            timings[cls.bl_idname] = dt
            total += dt
            snapshots[cls.bl_idname] = {
                "visible": visible,
                "header": h_layout.events,
                "preset": p_layout.events,
                "body": b_layout.events,
            }
    finally:
        if animate_ui.open_tab(context) != saved_tab:
            animate_ui.show_tab(context, saved_tab)
    return snapshots, timings, total


def measure_redraw(context, *, runs=5, open_all=False, open_panels=None, clear_ae_each=False,
                   include_activity=False, warmup=1):
    """Measure median full Animate sidebar redraw time in ms over `runs` passes."""
    from setup_wizard.kyoushvi import ae_curve

    for _ in range(warmup):
        if clear_ae_each:
            ae_curve._summary_cache.clear()
        draw_one_pass(context, open_all=open_all, open_panels=open_panels, include_activity=include_activity)

    totals = []
    per_panel = {}
    last_snap = None
    for _ in range(runs):
        if clear_ae_each:
            ae_curve._summary_cache.clear()
        snap, timings, total = draw_one_pass(
            context, open_all=open_all, open_panels=open_panels, include_activity=include_activity,
        )
        totals.append(total)
        last_snap = snap
        for name, dt in timings.items():
            per_panel.setdefault(name, []).append(dt)
    return {
        "median_ms": statistics.median(totals),
        "min_ms": min(totals),
        "max_ms": max(totals),
        "runs_ms": totals,
        "per_panel_median_ms": {name: statistics.median(vals) for name, vals in per_panel.items()},
        "snapshot": last_snap,
    }


def _main(argv):
    parser = argparse.ArgumentParser(description="Measure X-03 Animate sidebar redraw time.")
    parser.add_argument("--blend", default="", help="Optional read-only .blend file (e.g. Changli_result.blend).")
    parser.add_argument("--frames", type=int, default=1800)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--root", default="", help="Repo checkout root to load setup_wizard from.")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root))
    work = Path(tempfile.mkdtemp(prefix="x03_meas_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))

    import addon_utils
    import bpy

    addon_utils.enable("setup_wizard", default_set=True, handle_error=lambda e: (_ for _ in ()).throw(e))
    from setup_wizard.kyoushvi import character, rig_panels, sway_spring
    from setup_wizard.kyoushvi import performance_mode as pm

    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=args.blend)
        scene = bpy.context.scene
        rig = pm.current_rig(bpy.context)
        chains = sway_spring.chains(rig, "BOTH")
        bones = [b for c in chains for b in c]
        fcurves = populate_spring_action(rig, bones, frames=args.frames, select_all_keys=True)
        label = "%s (%d fcurves x %d frames)" % (Path(args.blend).name, fcurves, args.frames)
    else:
        scene = bpy.context.scene
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        rig, fcurves = build_synthetic_spring_rig(scene, bpy.context.view_layer, frames=args.frames)
        label = "synthetic (%d fcurves x %d frames)" % (fcurves, args.frames)

    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    scene.ky_character = rig
    scene.ky_tab = "BODY"
    character.set_memo(True)

    print("X-03 measurement on %s" % label, flush=True)
    for title, kw in (
        ("default (Easing folded, cold ae_curve)", {"open_all": False, "clear_ae_each": True}),
        ("all 9 open (steady-state)", {"open_all": True, "clear_ae_each": False}),
        ("default + Activity", {"open_all": False, "clear_ae_each": True, "include_activity": True}),
    ):
        res = measure_redraw(bpy.context, runs=args.runs, **kw)
        print("  %-42s median=%7.3f ms (min=%.3f max=%.3f)" % (
            title, res["median_ms"], res["min_ms"], res["max_ms"]), flush=True)
        for pname, pms in res["per_panel_median_ms"].items():
            if pms >= 0.15:
                print("    %-38s %7.3f ms" % (pname, pms), flush=True)

    rig_panels.tidy_rig_panels()
    t0 = time.perf_counter()
    for _ in range(20):
        rig_panels.tidy_rig_panels()
    rp_ms = (time.perf_counter() - t0) * 1000.0 / 20.0
    print("  %-42s avg=%7.4f ms" % ("rig_panels.tidy_rig_panels() (no change)", rp_ms), flush=True)


if __name__ == "__main__":
    extra = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    _main(extra)
