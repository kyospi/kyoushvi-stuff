# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-04 VRAM budget estimate and Laptop-safe render preset (PERF-10, SETUP-14).

Spec: docs/kyoushvi/specs/X-04.md. Findings: PERF-10, SETUP-14 (docs/kyoushvi/AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/x_04_vram_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x04_vram_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402

check("X04-0 the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)

try:
    from setup_wizard.kyoushvi import vram
    has_vram = True
except ImportError:
    vram = None
    has_vram = False

check("X04-1 setup_wizard.kyoushvi.vram module exists (PERF-10, SETUP-14)", has_vram)
if not has_vram:
    print("X-04 FAILED: vram module missing (red baseline before implementation)", flush=True)
    sys.exit(1)

# ---- build synthetic scene with character + used images + one unused image ----
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
for img in list(bpy.data.images):
    bpy.data.images.remove(img)

system = bpy.context.preferences.system
system.gl_texture_limit = "CLAMP_OFF"

rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"


def make_plane(name, images):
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
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    return obj


img_2k = bpy.data.images.new("Used_2K", 2048, 2048, alpha=True)
img_1k = bpy.data.images.new("Used_1K", 1024, 1024, alpha=True)
img_unused = bpy.data.images.new("Unused_4K", 4096, 4096, alpha=True)
body = make_plane("Body", [img_2k, img_1k])

# ---- 1. Exact formula width * height * 4 * 1.33 over used_images only (ROADMAP X-04, PERF-10) ----
est = vram.estimate_scene(scene)
expected_bytes = int(round(2048 * 2048 * 4 * 1.33)) + int(round(1024 * 1024 * 4 * 1.33))
expected_1k_bytes = 2 * int(round(1024 * 1024 * 4 * 1.33))
check("X04-2 estimate_scene matches width * height * 4 * 1.33 on used_images only (PERF-10)",
      est["image_count"] == 2 and abs(est["texture_bytes"] - expected_bytes) <= 4
      and abs(est["capped_1k_bytes"] - expected_1k_bytes) <= 4,
      (est, expected_bytes, expected_1k_bytes))
check("X04-3 under 2.5 GB threshold: over_threshold is False and Activity line is INFO",
      not est["over_threshold"] and "Textures VRAM" in vram.status_line(scene),
      (est["texture_gb"], vram.status_line(scene)))

# ---- 2. Cross 2.5 GB threshold (PERF-10): 32 x 4096x4096 = ~2.66 GiB ----
heavy_imgs = [bpy.data.images.new("Heavy4K_%02d" % i, 4096, 4096, alpha=True) for i in range(32)]
heavy_plane = make_plane("HeavyOutfit", heavy_imgs)
est_hi = vram.estimate_scene(scene)
# 32 * 4096*4096 * 4 * 1.33 / 1024**3 = 2.660 GiB
check("X04-4 heavy scene crosses 2.5 GB threshold (ROADMAP X-04, PERF-10)",
      est_hi["texture_gb"] > 2.5 and est_hi["over_threshold"] and est_hi["capped_1k_gb"] < 0.3,
      (round(est_hi["texture_gb"], 3), round(est_hi["capped_1k_gb"], 3), est_hi["over_threshold"]))

activity.clear()
vram.log_estimate(bpy.context, scene)
last_entry = activity.history()[-1]
check("X04-5 log_estimate logs WARNING in Activity when above 2.5 GB (PERF-10)",
      last_entry["level"] == activity.WARNING and "2." in last_entry["text"], last_entry)

# ---- 3. draw_activity offers 1K cap + 256 MB shadow pool above 2.5 GB ----
ops_hi, labels_hi = [], []


class DummyLayout:
    def __init__(self, ops_out, labels_out, texts_out=None):
        self._ops = ops_out
        self._labels = labels_out
        self._texts = texts_out if texts_out is not None else []

    def row(self, **_kw):
        return self

    def column(self, **_kw):
        return self

    def box(self):
        return self

    def prop(self, *_a, **_kw):
        return None

    def label(self, text="", **_kw):
        self._labels.append(text)

    def operator(self, idname, **kw):
        self._ops.append(idname)
        if "text" in kw:
            self._texts.append((idname, kw["text"]))
        return None


vram.draw_activity(DummyLayout(ops_hi, labels_hi), bpy.context)
check("X04-6 draw_activity offers apply_vram_cap button above 2.5 GB (ROADMAP X-04)",
      vram.KYOUSHVI_OT_ApplyVramCap.bl_idname in ops_hi and bool(labels_hi), (ops_hi, labels_hi))

# ---- 4. One-click mitigation enables 1K cap + 256 MB shadow pool, and Full look restores preference ----
scene.eevee.shadow_pool_size = "512"
scene.ky_perf_limit_textures = False
res_cap = bpy.ops.kyoushvi.apply_vram_cap()
check("X04-7 apply_vram_cap turns on 1K viewport limit and 256 MB shadow pool (ROADMAP X-04, PERF-10)",
      res_cap == {"FINISHED"} and scene.ky_perf_limit_textures
      and system.gl_texture_limit == "CLAMP_1024" and scene.eevee.shadow_pool_size == "256",
      (res_cap, scene.ky_perf_limit_textures, system.gl_texture_limit, scene.eevee.shadow_pool_size))
pm_ui.switch(scene, False)
check("X04-8 returning to Full look restores gl_texture_limit to CLAMP_OFF (S1-90 preserved)",
      system.gl_texture_limit == "CLAMP_OFF", system.gl_texture_limit)

# Remove heavy meshes so below 2.5 GB does NOT show mitigation button
bpy.data.objects.remove(heavy_plane, do_unlink=True)
ops_lo, labels_lo = [], []
vram.draw_activity(DummyLayout(ops_lo, labels_lo), bpy.context)
check("X04-9 draw_activity hides apply_vram_cap button when below 2.5 GB",
      vram.KYOUSHVI_OT_ApplyVramCap.bl_idname not in ops_lo and bool(labels_lo), (ops_lo, labels_lo))

# ---- 5. Laptop-safe render preset (SETUP-14) ----
scene.eevee.shadow_pool_size = "512"
scene.eevee.use_raytracing = True
scene.eevee.taa_render_samples = 64
scene.render.filter_size = 1.5
res_ls = bpy.ops.kyoushvi.toggle_laptop_safe()
check("X04-10 Laptop-safe preset sets 256 MB shadow pool, raytracing off, 32 samples, filter 1.0 px (SETUP-14)",
      res_ls == {"FINISHED"} and vram.is_laptop_safe(scene)
      and scene.eevee.shadow_pool_size == "256" and scene.eevee.use_raytracing is False
      and scene.eevee.taa_render_samples == 32 and abs(scene.render.filter_size - 1.0) < 1e-6,
      (scene.eevee.shadow_pool_size, scene.eevee.use_raytracing,
       scene.eevee.taa_render_samples, scene.render.filter_size))

# Interop with Fast preview render_init: while Laptop safe is ON, render keeps raytracing=False & 256 MB pool
pm_ui.switch(scene, True)
pm_ui._use_render_look(scene)
check("X04-11 render_init keeps Laptop-safe settings active even when Fast preview is on",
      scene.eevee.use_raytracing is False and scene.eevee.shadow_pool_size == "256"
      and scene.eevee.taa_render_samples == 32 and system.gl_texture_limit == "CLAMP_OFF",
      (scene.eevee.use_raytracing, scene.eevee.shadow_pool_size, scene.eevee.taa_render_samples))
pm_ui._use_viewport_look(scene)
pm_ui.switch(scene, False)

# Toggling Laptop safe off restores exact previous settings
res_ls_off = bpy.ops.kyoushvi.toggle_laptop_safe()
check("X04-12 toggling Laptop-safe off restores original shadow pool, raytracing, samples and filter",
      res_ls_off == {"FINISHED"} and not vram.is_laptop_safe(scene)
      and scene.eevee.shadow_pool_size == "512" and scene.eevee.use_raytracing is True
      and scene.eevee.taa_render_samples == 64 and abs(scene.render.filter_size - 1.5) < 1e-6,
      (scene.eevee.shadow_pool_size, scene.eevee.use_raytracing,
       scene.eevee.taa_render_samples, scene.render.filter_size))

# ---- 6. performance_mode_ui.draw_options draws cleanly with Memory Saver & Check VRAM ----
ops_opt, labels_opt, texts_opt = [], [], []
pm_ui.draw_options(DummyLayout(ops_opt, labels_opt, texts_opt), bpy.context)
check("X04-13 Fast Preview Options popover draws Memory Saver and Check VRAM operators",
      vram.KYOUSHVI_OT_ToggleLaptopSafe.bl_idname in ops_opt
      and vram.KYOUSHVI_OT_CheckVram.bl_idname in ops_opt, (ops_opt, labels_opt))

# ---- 6b. W-06: visible UI strings say "Memory Saver" (never "Laptop Safe") ----
op_cls = vram.KYOUSHVI_OT_ToggleLaptopSafe
bpy.ops.kyoushvi.toggle_laptop_safe()
ops_on, labels_on, texts_on = [], [], []
vram.draw_laptop_safe(DummyLayout(ops_on, labels_on, texts_on), bpy.context)
bpy.ops.kyoushvi.toggle_laptop_safe()
btn_off = dict(texts_opt).get(op_cls.bl_idname, "")
btn_on = dict(texts_on).get(op_cls.bl_idname, "")
check("X04-15 W-06 Memory Saver label & button text (no 'Laptop Safe' or '4 GB')",
      op_cls.bl_label == "Memory Saver Render"
      and "laptop safe" not in op_cls.bl_description.lower()
      and "4 gb" not in op_cls.bl_description.lower()
      and btn_off == "Memory Saver" and btn_on == "Memory Saver: On",
      (op_cls.bl_label, btn_off, btn_on))
# Check no user-visible string literal in setup_wizard/kyoushvi contains "Laptop Safe" (ast scan, skips docstrings)
import ast as _ast  # noqa: E402
_leftovers = []
for _py in sorted((ROOT / "setup_wizard" / "kyoushvi").rglob("*.py")):
    _tree = _ast.parse(_py.read_text(encoding="utf-8"))
    _docs = set()
    for _node in _ast.walk(_tree):
        if isinstance(_node, _ast.Expr) and isinstance(_node.value, _ast.Constant):
            _docs.add(id(_node.value))
    for _node in _ast.walk(_tree):
        if (isinstance(_node, _ast.Constant) and isinstance(_node.value, str)
                and id(_node) not in _docs and "laptop safe" in _node.value.lower()):
            _leftovers.append("%s:%d %r" % (_py.name, _node.lineno, _node.value[:60]))
check("X04-16 W-06 no user-visible 'Laptop Safe' string left in setup_wizard/kyoushvi",
      not _leftovers, _leftovers)

# ---- 7. nvidia-smi output parser ----
check("X04-14 parse_nvidia_smi_mb parses MiB values cleanly and rejects garbage",
      vram.parse_nvidia_smi_mb("1423\n") == 1423.0 and vram.parse_nvidia_smi_mb("  850 MiB \n") == 850.0
      and vram.parse_nvidia_smi_mb("N/A") is None and vram.parse_nvidia_smi_mb("") is None)

# Clean up synthetic images
for img in [img_unused, *heavy_imgs]:
    if img.name in bpy.data.images:
        bpy.data.images.remove(img)

failed = [name for name, ok in RESULTS if not ok]
print("X-04 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
