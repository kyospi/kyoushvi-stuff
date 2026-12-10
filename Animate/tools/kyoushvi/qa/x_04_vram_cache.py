# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-04 cache measurement helper: Activity redraw timing with VRAM estimate shown.

Measures `KYOUSHVI_PT_AnimateActivity.draw` and `vram.draw_activity` on a synthetic textured scene
or on a read-only `.blend` file (e.g. `Changli_result.blend`), never saving the file.

Run standalone inside Blender 5.2:
    blender --background --factory-startup --python tools/kyoushvi/qa/x_04_vram_cache.py \
        -- --blend E:\\Keshii\\Dev\\test-runs\\WUTHERING_WAVES\\Changli_result.blend
"""
import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace


def measure_activity_redraw(context, *, runs=9, warmup=2):
    """Return median/min/max ms for Activity.draw and vram.draw_activity over `runs` passes."""
    from setup_wizard.kyoushvi import animate_ui, vram
    from tools.kyoushvi.qa import x_03_sidebar as qa

    for _ in range(warmup):
        animate_ui.KYOUSHVI_PT_AnimateActivity.draw(SimpleNamespace(layout=qa.RecordingLayout()), context)

    activity_ms = []
    vram_ms = []
    last_events = []
    for _ in range(runs):
        layout = qa.RecordingLayout()
        t0 = time.perf_counter()
        animate_ui.KYOUSHVI_PT_AnimateActivity.draw(SimpleNamespace(layout=layout), context)
        activity_ms.append((time.perf_counter() - t0) * 1000.0)
        last_events = layout.events

        v_layout = qa.RecordingLayout()
        t0 = time.perf_counter()
        vram.draw_activity(v_layout, context)
        vram_ms.append((time.perf_counter() - t0) * 1000.0)

    return {
        "activity_median_ms": statistics.median(activity_ms),
        "activity_min_ms": min(activity_ms),
        "activity_max_ms": max(activity_ms),
        "vram_median_ms": statistics.median(vram_ms),
        "vram_min_ms": min(vram_ms),
        "vram_max_ms": max(vram_ms),
        "events": last_events,
    }


def _main(argv):
    parser = argparse.ArgumentParser(description="Measure X-04 Activity redraw time with VRAM estimate.")
    parser.add_argument("--blend", default="", help="Optional read-only .blend file (e.g. Changli_result.blend).")
    parser.add_argument("--runs", type=int, default=9)
    parser.add_argument("--root", default="", help="Repo checkout root to load setup_wizard from.")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root))
    work = Path(tempfile.mkdtemp(prefix="x04_cache_meas_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))

    import addon_utils
    import bpy

    addon_utils.enable("setup_wizard", default_set=True, handle_error=lambda e: (_ for _ in ()).throw(e))
    from setup_wizard.kyoushvi import vram

    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=args.blend)
        label = Path(args.blend).name
    else:
        scene = bpy.context.scene
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        mesh = bpy.data.meshes.new("VramProbe")
        mesh.from_pydata([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 0, 1), (-0.5, 0, 1)], [], [(0, 1, 2, 3)])
        mat = bpy.data.materials.new("VramProbe_Mat")
        mat.use_nodes = True
        for idx in range(20):
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.new("Probe_%02d" % idx, 1024, 1024, alpha=True)
        mesh.materials.append(mat)
        obj = bpy.data.objects.new("VramProbe", mesh)
        scene.collection.objects.link(obj)
        label = "synthetic (20 x 1K)"

    est = vram.estimate_scene(bpy.context.scene)
    res = measure_activity_redraw(bpy.context, runs=args.runs)
    has_line = any(ev[0] == "label" and ("VRAM" in ev[1] or "GB" in ev[1]) for ev in res["events"])
    print("X-04 Activity measurement on %s (%d images, %.3f GB)" % (
        label, est["image_count"], est["texture_gb"]), flush=True)
    print("  Activity.draw:      median=%7.3f ms (min=%.3f max=%.3f) shown=%s" % (
        res["activity_median_ms"], res["activity_min_ms"], res["activity_max_ms"], has_line), flush=True)
    print("  vram.draw_activity: median=%7.3f ms (min=%.3f max=%.3f)" % (
        res["vram_median_ms"], res["vram_min_ms"], res["vram_max_ms"]), flush=True)


if __name__ == "__main__":
    extra = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    _main(extra)
