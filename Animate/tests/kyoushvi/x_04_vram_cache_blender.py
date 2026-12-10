# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-04 follow-up: per-scene VRAM estimate cache and invalidation (L-drawcost).

Spec: docs/kyoushvi/specs/X-04.md.

Checks:
- C1: Cache control API exists; repeated Activity / draw_activity redraws hit cache with 0 extra
      texture_fix.used_images scans and stay <= 1.0 ms.
- C2: Shown estimate updates immediately after every required event:
      (a) file load (open_mainfile / load_post)
      (b) setup (new character mesh + material + texture added / log_estimate)
      (c) Fix Textures (texture_fix.fix repairs a broken image on disk -> size changes from 0x0)
      (d) 1K cap (apply_vram_cap / apply_vram_mitigation + return to Full look)
      (e) Laptop Safe (toggle_laptop_safe on and off)
      (f) image added or removed (new used image linked; image removed from bpy.data.images)
- C3: Transform-only Object depsgraph updates (posing/scrubbing) keep the cache warm, while
      geometry / material / image / scene depsgraph updates invalidate it.
- C4: Cache is isolated per scene (two scenes return their own independent estimates), and drawn
      Activity output cached vs uncached is identical.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_04_vram_cache_blender.py
"""
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x04_vram_cache_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:350] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402
from setup_wizard.kyoushvi import texture_fix, vram  # noqa: E402
from tools.kyoushvi.qa import x_03_sidebar as qa  # noqa: E402
from tools.kyoushvi.qa import x_04_vram_cache as qa_vram  # noqa: E402

check(
    "X04C-0 the add-on under test is this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)


def write_minimal_png(path, width, height):
    """Write a valid uncompressed-header RGBA PNG of `width` x `height` (solid 1-row repeat)."""
    def chunk(tag, data):
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = (b"\x00" + b"\x80\x80\x80\xff" * width) * height
    idat = zlib.compress(raw, level=1)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    Path(path).write_bytes(data)


def make_textured_mesh(scene, name, images, rig=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 0, 1), (-0.5, 0, 1)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    for idx, img in enumerate(images):
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        if idx == 0:
            tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    if rig is not None:
        obj.modifiers.new("Armature", "ARMATURE").object = rig
    return obj, mat


def drawn_labels(context):
    lay = qa.RecordingLayout()
    vram.draw_activity(lay, context)
    return [ev[1] for ev in lay.events if ev[0] == "label"], lay.events


def clean_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)
    bpy.context.preferences.system.gl_texture_limit = "CLAMP_OFF"


clean_scene()
scene = bpy.context.scene
rig = bpy.data.objects.new("CacheHeroRig", bpy.data.armatures.new("CacheHeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
rig["gacha_character"] = "CacheHero"

# Build 24 PNG files on disk so uncached redraws show real header/node cost too
tex_dir = WORK / "textures"
tex_dir.mkdir(parents=True, exist_ok=True)
base_imgs = []
for i in range(24):
    img = bpy.data.images.new("BaseTex_%02d" % i, 1024, 1024, alpha=True)
    base_imgs.append(img)
body_obj, body_mat = make_textured_mesh(scene, "Body", base_imgs, rig=rig)

# ---------------------------------------------------------------- C1: cache API, 0 repeat scans, <= 1.0 ms
has_api = all(hasattr(vram, fn) for fn in ("invalidate_cache", "cache_stats", "reset_cache_stats", "set_cache"))
check("X04C-1 vram exposes per-scene cache control and stats API", has_api)

# Count real calls to texture_fix.used_images across repeated draw_activity calls
if has_api:
    vram.invalidate_cache()
    vram.reset_cache_stats()
scan_calls = []
real_used = texture_fix.used_images


def spy_used(scn):
    scan_calls.append(scn.name)
    return real_used(scn)


texture_fix.used_images = spy_used
try:
    vram.draw_activity(qa.RecordingLayout(), bpy.context)
    first_scans = len(scan_calls)
    for _ in range(10):
        vram.draw_activity(qa.RecordingLayout(), bpy.context)
    repeat_scans = len(scan_calls) - first_scans
finally:
    texture_fix.used_images = real_used

stats_after = vram.cache_stats() if has_api else {}
check(
    "X04C-2 repeated draw_activity hits cache with 0 extra used_images scans (1 cold scan, 0 on 10 repeats)",
    first_scans == 1 and repeat_scans == 0 and (not has_api or stats_after.get("hits", 0) >= 10),
    "first_scans=%d repeat_scans=%d stats=%s" % (first_scans, repeat_scans, stats_after),
)

# Literal budget from L-drawcost acceptance: Activity redraw with estimate shown <= 1.0 ms
BUDGET_MS = 1.0
meas = qa_vram.measure_activity_redraw(bpy.context, runs=9, warmup=2)
shown_in_activity = any(ev[0] == "label" and "Textures VRAM" in ev[1] for ev in meas["events"])
check(
    "X04C-3 Activity redraw with VRAM estimate shown <= 1.0 ms on synthetic scene",
    shown_in_activity and meas["activity_median_ms"] <= BUDGET_MS,
    "activity=%.3f ms vram=%.3f ms shown=%s" % (
        meas["activity_median_ms"], meas["vram_median_ms"], shown_in_activity),
)

# ---------------------------------------------------------------- C2a: file load invalidates cache
blend_a = WORK / "scene_a.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(blend_a))

# Add a big extra mesh and save as scene_b.blend, then open scene_a.blend -> estimate must revert
big_imgs = [bpy.data.images.new("Extra2K_%02d" % i, 2048, 2048, alpha=True) for i in range(12)]
make_textured_mesh(scene, "ExtraCostume", big_imgs, rig=rig)
labels_b, _ = drawn_labels(bpy.context)
est_b = vram.estimate_scene(bpy.context.scene)

bpy.ops.wm.open_mainfile(filepath=str(blend_a))
scene = bpy.context.scene
labels_a, _ = drawn_labels(bpy.context)
est_a = vram.estimate_scene(scene)
check(
    "X04C-4 file load invalidates cache and updates shown estimate immediately",
    est_a["image_count"] == 24 and est_b["image_count"] == 36
    and labels_a != labels_b and any("(24 images)" in t for t in labels_a),
    "est_a=%d est_b=%d labels_a=%s labels_b=%s" % (est_a["image_count"], est_b["image_count"], labels_a, labels_b),
)

# ---------------------------------------------------------------- C2b: setup (new character added + log_estimate)
rig = bpy.data.objects["CacheHeroRig"]
labels_before_setup, _ = drawn_labels(bpy.context)
rig2 = bpy.data.objects.new("SetupChar2Rig", bpy.data.armatures.new("SetupChar2Rig"))
scene.collection.objects.link(rig2)
rig2["gacha_game"] = "WUTHERING_WAVES"
rig2["gacha_character"] = "SetupChar2"
setup_imgs = [bpy.data.images.new("Char2_2K_%02d" % i, 2048, 2048, alpha=True) for i in range(8)]
char2_obj, _ = make_textured_mesh(scene, "Char2Body", setup_imgs, rig=rig2)
vram.log_estimate(bpy.context, scene, reason="Set Up Character")
labels_after_setup, _ = drawn_labels(bpy.context)
est_after_setup = vram.estimate_scene(scene)
check(
    "X04C-5 setup (adding a character mesh/textures) updates shown estimate immediately",
    est_after_setup["image_count"] == 32 and labels_after_setup != labels_before_setup
    and any("(32 images)" in t for t in labels_after_setup),
    "count=%d before=%s after=%s" % (est_after_setup["image_count"], labels_before_setup, labels_after_setup),
)
bpy.data.objects.remove(char2_obj, do_unlink=True)
bpy.data.objects.remove(rig2, do_unlink=True)
for img in setup_imgs:
    bpy.data.images.remove(img)

# ---------------------------------------------------------------- C2c: Fix Textures repairs broken image (0x0 -> 512x512)
fix_dir = WORK / "fix_src"
fix_dir.mkdir(parents=True, exist_ok=True)
real_png = fix_dir / "repaired_face.png"
write_minimal_png(real_png, 512, 512)

broken_img = bpy.data.images.new("repaired_face.png", 1, 1)
broken_img.source = "FILE"
broken_img.filepath = str(WORK / "missing_folder" / "repaired_face.png")
broken_img.reload()  # now unloaded/missing -> size == (0, 0)
body_mat = bpy.data.materials["Body_Mat"]
broken_node = body_mat.node_tree.nodes.new("ShaderNodeTexImage")
broken_node.image = broken_img

labels_broken, _ = drawn_labels(bpy.context)
est_broken = vram.estimate_scene(scene)
fixed_map, still_broken = texture_fix.fix(scene, extra=str(fix_dir))
labels_fixed, _ = drawn_labels(bpy.context)
est_fixed = vram.estimate_scene(scene)
check(
    "X04C-6 Fix Textures updates shown estimate immediately (count/bytes reflect repaired image)",
    bool(fixed_map) and not still_broken
    and est_broken["image_count"] == 24 and est_fixed["image_count"] == 25
    and est_fixed["texture_bytes"] > est_broken["texture_bytes"]
    and any("(25 images)" in t for t in labels_fixed),
    "fixed=%s before=%d after=%d labels_fixed=%s" % (
        list(fixed_map.keys()), est_broken["image_count"], est_fixed["image_count"], labels_fixed),
)
body_mat.node_tree.nodes.remove(broken_node)
bpy.data.images.remove(broken_img)

# ---------------------------------------------------------------- C2d: 1K cap (apply_vram_cap + Full look)
# Build a scene right around 2.80 GB textures so 512 MB shadow pool crosses 3.2 GB budget (alert=True),
# while 256 MB shadow pool from apply_vram_cap drops total_gb below 3.2 GB (alert=False)!
# 34 x 4096x4096 * 4 * 1.33 = 2.826 GB; +24 x 1K (~0.125 GB) = 2.951 GB.
# With 512 MB shadows: 2.951 + 0.500 = 3.451 GB (>= 3.2 -> over_budget=True, alert=True).
# With 256 MB shadows: 2.951 + 0.250 = 3.201 GB -> use 33 x 4K: 2.743 + 0.125 = 2.868 GB:
#   + 512 MB = 3.368 GB (over_budget=True)
#   + 256 MB = 3.118 GB (over_budget=False)!
heavy_imgs = [bpy.data.images.new("Heavy4K_%02d" % i, 4096, 4096, alpha=True) for i in range(33)]
heavy_obj, _ = make_textured_mesh(scene, "HeavyOutfit", heavy_imgs, rig=rig)
scene.eevee.shadow_pool_size = "512"
scene.ky_perf_limit_textures = False
_, ev_before_cap = drawn_labels(bpy.context)
est_before_cap = vram.estimate_scene(scene)
alert_before_cap = any(ev[0] == "label" and ev[3] is True for ev in ev_before_cap)

bpy.ops.kyoushvi.apply_vram_cap()
_, ev_after_cap = drawn_labels(bpy.context)
est_after_cap = vram.estimate_scene(scene)
alert_after_cap = any(ev[0] == "label" and ev[3] is True for ev in ev_after_cap)
pm_ui.switch(scene, False)
_, ev_after_full = drawn_labels(bpy.context)
est_after_full = vram.estimate_scene(scene)
alert_after_full = any(ev[0] == "label" and ev[3] is True for ev in ev_after_full)
check(
    "X04C-7 1K cap (apply_vram_cap) invalidates cache and updates shadow_pool_mb/over_budget/alert immediately",
    est_before_cap["shadow_pool_mb"] == 512 and est_before_cap["over_budget"] is True and alert_before_cap is True
    and est_after_cap["shadow_pool_mb"] == 0 and est_after_cap["over_budget"] is False and alert_after_cap is False
    and est_after_full["shadow_pool_mb"] == 256 and est_after_full["over_budget"] is False
    and alert_after_full is False,
    "before=(%d, %s, alert=%s) cap=(%d, %s, alert=%s) full=(%d, %s, alert=%s)" % (
        est_before_cap["shadow_pool_mb"], est_before_cap["over_budget"], alert_before_cap,
        est_after_cap["shadow_pool_mb"], est_after_cap["over_budget"], alert_after_cap,
        est_after_full["shadow_pool_mb"], est_after_full["over_budget"], alert_after_full),
)

# ---------------------------------------------------------------- C2e: Memory Saver (toggle_laptop_safe) on & off
scene.eevee.shadow_pool_size = "512"
est_ls_before = vram.estimate_scene(scene)
_, ev_ls_before = drawn_labels(bpy.context)
bpy.ops.kyoushvi.toggle_laptop_safe()
est_ls_on = vram.estimate_scene(scene)
_, ev_ls_on = drawn_labels(bpy.context)
bpy.ops.kyoushvi.toggle_laptop_safe()
est_ls_off = vram.estimate_scene(scene)
_, ev_ls_off = drawn_labels(bpy.context)
check(
    "X04C-8 Memory Saver toggle on/off invalidates cache and updates shadow_pool_mb & alert immediately",
    est_ls_before["shadow_pool_mb"] == 512 and est_ls_before["over_budget"] is True
    and est_ls_on["shadow_pool_mb"] == 256 and est_ls_on["over_budget"] is False
    and est_ls_off["shadow_pool_mb"] == 512 and est_ls_off["over_budget"] is True
    and any(ev[0] == "label" and ev[3] is True for ev in ev_ls_before)
    and not any(ev[0] == "label" and ev[3] is True for ev in ev_ls_on)
    and any(ev[0] == "label" and ev[3] is True for ev in ev_ls_off),
    "before=%d on=%d off=%d" % (
        est_ls_before["shadow_pool_mb"], est_ls_on["shadow_pool_mb"], est_ls_off["shadow_pool_mb"]),
)
bpy.data.objects.remove(heavy_obj, do_unlink=True)
for img in heavy_imgs:
    bpy.data.images.remove(img)

# ---------------------------------------------------------------- C2f: image added or removed
labels_base, _ = drawn_labels(bpy.context)
est_base = vram.estimate_scene(scene)
added_img = bpy.data.images.new("Added4K", 4096, 4096, alpha=True)
added_node = body_mat.node_tree.nodes.new("ShaderNodeTexImage")
added_node.image = added_img
labels_added, _ = drawn_labels(bpy.context)
est_added = vram.estimate_scene(scene)

bpy.data.images.remove(added_img)
body_mat.node_tree.nodes.remove(added_node)
labels_removed, _ = drawn_labels(bpy.context)
est_removed = vram.estimate_scene(scene)
check(
    "X04C-9 adding and removing an image updates shown estimate immediately",
    est_base["image_count"] == 24 and est_added["image_count"] == 25 and est_removed["image_count"] == 24
    and est_added["texture_bytes"] > est_base["texture_bytes"]
    and est_removed["texture_bytes"] == est_base["texture_bytes"]
    and any("(25 images)" in t for t in labels_added) and any("(24 images)" in t for t in labels_removed),
    "base=%d added=%d removed=%d" % (est_base["image_count"], est_added["image_count"], est_removed["image_count"]),
)

# ---------------------------------------------------------------- C3: depsgraph transform-only stays warm; shading/geom clears
if has_api and hasattr(vram, "_on_depsgraph_update"):
    vram._on_depsgraph_update(scene, SimpleNamespace(updates=[]))  # sync counts
    vram.draw_activity(qa.RecordingLayout(), bpy.context)
    before_dg = vram.cache_stats()
    xform_only = SimpleNamespace(updates=[
        SimpleNamespace(id=rig, is_updated_transform=True, is_updated_geometry=False, is_updated_shading=False),
    ])
    vram._on_depsgraph_update(scene, xform_only)
    vram.draw_activity(qa.RecordingLayout(), bpy.context)
    after_xform = vram.cache_stats()

    mat_upd = SimpleNamespace(updates=[
        SimpleNamespace(id=body_mat, is_updated_transform=False, is_updated_geometry=False, is_updated_shading=True),
    ])
    vram._on_depsgraph_update(scene, mat_upd)
    vram.draw_activity(qa.RecordingLayout(), bpy.context)
    after_mat = vram.cache_stats()
    check(
        "X04C-10 transform-only depsgraph update keeps VRAM cache warm while material/shading update invalidates it",
        after_xform["misses"] == before_dg["misses"] and after_xform["hits"] > before_dg["hits"]
        and after_mat["misses"] > after_xform["misses"],
        "before=%s after_xform=%s after_mat=%s" % (before_dg, after_xform, after_mat),
    )
else:
    check("X04C-10 depsgraph handler keeps transform-only warm and invalidates shading/geometry", False, "missing handler")

# ---------------------------------------------------------------- C4: per-scene isolation & cached vs uncached parity
scene2 = bpy.data.scenes.new("SecondScene")
s2_img = bpy.data.images.new("Scene2_2K", 2048, 2048, alpha=True)
make_textured_mesh(scene2, "Scene2Plane", [s2_img])
est_s1 = vram.estimate_scene(scene)
est_s2 = vram.estimate_scene(scene2)
est_s1_again = vram.estimate_scene(scene)
check(
    "X04C-11 cache isolates estimates per scene cleanly",
    est_s1["image_count"] == 24 and est_s2["image_count"] == 1 and est_s1_again == est_s1,
    "s1=%d s2=%d s1_again=%d" % (est_s1["image_count"], est_s2["image_count"], est_s1_again["image_count"]),
)
bpy.data.scenes.remove(scene2)

if has_api:
    vram.set_cache(False)
    _, ev_uncached = drawn_labels(bpy.context)
    vram.set_cache(True)
    vram.invalidate_cache()
    vram.draw_activity(qa.RecordingLayout(), bpy.context)
    _, ev_cached = drawn_labels(bpy.context)
    check(
        "X04C-12 cached draw_activity output matches uncached output identically",
        ev_cached == ev_uncached,
        "uncached=%s cached=%s" % (ev_uncached, ev_cached),
    )
else:
    check("X04C-12 cached draw_activity output matches uncached output identically", False, "no cache API")

failed = [name for name, ok in RESULTS if not ok]
print("X-04 CACHE %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
