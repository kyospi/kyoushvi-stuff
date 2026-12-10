# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-02 Full look viewport-only toggles and Auto mode (PERF-03).

Spec: docs/kyoushvi/specs/X-02.md. Findings: PERF-03 (docs/kyoushvi/AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/x_02_fulllook_blender.py
"""
import hashlib
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x02_fulllook_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": []} if log is None else log

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402

check("X02-0 add-on loaded from this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)

# ---- build synthetic scene with outline GN (with driver), vector GN, shadows, raytracing ----
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

tex_path = WORK / "body_d.png"
img_w = bpy.data.images.new("writer", 8, 8)
img_w.generated_color = (0.85, 0.2, 0.25, 1.0)
img_w.save(filepath=str(tex_path))
texture = bpy.data.images.load(str(tex_path))

body_mat = bpy.data.materials.new("ToonBody")
body_mat.use_nodes = True
tex_node = body_mat.node_tree.nodes.new("ShaderNodeTexImage")
tex_node.image = texture
bsdf = next(n for n in body_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
body_mat.node_tree.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

mirror_mat = bpy.data.materials.new("MirrorFloor")
mirror_mat.use_nodes = True
m_bsdf = next(n for n in mirror_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
m_bsdf.inputs["Metallic"].default_value = 1.0
m_bsdf.inputs["Roughness"].default_value = 0.0


def _pass_gn_group(name):
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    g.links.new(g.nodes.new("NodeGroupInput").outputs[0], g.nodes.new("NodeGroupOutput").inputs[0])
    return g


def make_char(name, stamped):
    rig = bpy.data.objects.new(name + "Rig", bpy.data.armatures.new(name + "Rig"))
    scene.collection.objects.link(rig)
    if stamped:
        rig["gacha_game"] = "WUTHERING_WAVES"
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-0.6, 0, 0), (0.6, 0, 0), (0.6, 0, 1.8), (-0.6, 0, 1.8)], [], [(0, 1, 2, 3)])
    mesh.materials.append(body_mat)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    m_vec = obj.modifiers.new("Light Vectors " + name, "NODES")
    m_vec.node_group = _pass_gn_group("Light Vectors")
    m_out = obj.modifiers.new("WW - Outlines " + name, "NODES")
    m_out.node_group = _pass_gn_group("WW - Outlines")
    return rig, obj, m_out, m_vec


rig, body, mod_outline, mod_vector = make_char("Hero", stamped=True)
other_rig, other_body, other_out, other_vec = make_char("Stranger", stamped=False)

outline_driver = body.driver_add('modifiers["%s"].show_viewport' % bpy.utils.escape_identifier(mod_outline.name))
outline_driver.driver.expression = "1.0"

# Shadow-catching back wall and reflective floor so shadows and raytracing change rendered pixels.
wall_m = bpy.data.meshes.new("Wall")
wall_m.from_pydata([(-4, 0.5, -1), (4, 0.5, -1), (4, 0.5, 4), (-4, 0.5, 4)], [], [(0, 1, 2, 3)])
scene.collection.objects.link(bpy.data.objects.new("Wall", wall_m))

floor_m = bpy.data.meshes.new("Floor")
floor_m.from_pydata([(-4, -4, 0), (4, -4, 0), (4, 4, 0), (-4, 4, 0)], [], [(0, 1, 2, 3)])
floor_m.materials.append(mirror_mat)
scene.collection.objects.link(bpy.data.objects.new("Floor", floor_m))

cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
cam.location = (0.0, -4.5, 0.9)
cam.rotation_euler = (1.52, 0.0, 0.0)
scene.collection.objects.link(cam)
scene.camera = cam

sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.rotation_euler = (0.9, 0.0, 0.4)
scene.collection.objects.link(sun)

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = 64
scene.render.resolution_percentage = 100
scene.render.image_settings.media_type = "IMAGE"
scene.render.image_settings.file_format = "PNG"
scene.eevee.taa_render_samples = 4
scene.eevee.use_shadows = True
scene.eevee.use_raytracing = True
bpy.context.view_layer.update()


def render_hash_and_pixels(filename):
    path = WORK / filename
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(path))
    arr = np.empty(len(img.pixels), dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    # 8-bit PNG byte hash
    u8 = np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)
    return hashlib.sha256(u8.tobytes()).hexdigest(), arr


base_hash, base_px = render_hash_and_pixels("base.png")
again_hash, again_px = render_hash_and_pixels("base_again.png")
base_noise = float(np.abs(base_px - again_px).max())

scene.eevee.use_shadows = False
_, no_shad_px = render_hash_and_pixels("no_shad.png")
scene.eevee.use_shadows = True
check("X02-1 test scene sensitive to EEVEE shadows",
      float(np.abs(base_px - no_shad_px).max()) > 10 * max(base_noise, 1 / 255),
      round(float(np.abs(base_px - no_shad_px).max()), 4))

# ---- 1. Full look viewport-only properties exist with safe defaults ----
REQ_PROPS = (
    "ky_perf_auto",
    "ky_full_vp_outlines",
    "ky_full_vp_vectors",
    "ky_full_vp_shadows",
    "ky_full_vp_raytracing",
    "ky_full_vp_compositor",
)
missing_props = [p for p in REQ_PROPS if not hasattr(scene, p)]
check("X02-2 Full look viewport toggle & Auto properties registered (ROADMAP X-02)",
      not missing_props, missing_props)
if missing_props:
    print("X-02 FAILED: missing properties (red baseline before implementation)", flush=True)
    sys.exit(1)

check("X02-3 safe defaults preserve standard Full look & Auto off",
      scene.ky_perf_auto is False
      and scene.ky_full_vp_outlines is True
      and scene.ky_full_vp_vectors is True
      and scene.ky_full_vp_shadows is True
      and scene.ky_full_vp_raytracing is True
      and scene.ky_full_vp_compositor is True)

# ---- 2. Individual viewport-only toggles ----
scene.ky_full_vp_outlines = False
bpy.context.view_layer.update()
check("X02-4 viewport outlines toggle hides character outline GN, mutes driver, keeps show_render and stranger",
      mod_outline.show_viewport is False
      and mod_outline.show_render is True
      and outline_driver.mute is True
      and mod_vector.show_viewport is True
      and other_out.show_viewport is True,
      (mod_outline.show_viewport, mod_outline.show_render, outline_driver.mute, mod_vector.show_viewport))

scene.ky_full_vp_vectors = False
scene.ky_full_vp_shadows = False
scene.ky_full_vp_raytracing = False
scene.ky_full_vp_compositor = False
bpy.context.view_layer.update()
check("X02-5 all viewport toggles apply without enabling Fast preview",
      not pm.is_enabled(scene)
      and mod_vector.show_viewport is False
      and mod_vector.show_render is True
      and scene.eevee.use_shadows is False
      and scene.eevee.use_raytracing is False,
      (pm.is_enabled(scene), mod_vector.show_viewport, scene.eevee.use_shadows, scene.eevee.use_raytracing))

# ---- 3. Render unchanged proof (render hash before == after) & save safety ----
during_render = []
bpy.app.handlers.render_pre.append(
    lambda *_a: during_render.append((scene.eevee.use_shadows, scene.eevee.use_raytracing))
)
toggled_hash, toggled_px = render_hash_and_pixels("toggled.png")
max_diff = float(np.abs(base_px - toggled_px).max())
check("X02-6 F12 render restores shadows & raytracing and produces identical render hash (ROADMAP X-02)",
      during_render == [(True, True)]
      and (toggled_hash == base_hash or max_diff <= base_noise + 1e-6)
      and scene.eevee.use_shadows is False
      and scene.eevee.use_raytracing is False,
      (during_render, base_hash[:12], toggled_hash[:12], max_diff, scene.eevee.use_shadows, scene.eevee.use_raytracing))

saved_copy = WORK / "saved_full_toggles.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(saved_copy), copy=True)
with bpy.data.libraries.load(str(saved_copy)) as (src, dst):
    dst.scenes = list(src.scenes)
saved_vals = [(s.eevee.use_shadows, s.eevee.use_raytracing) for s in dst.scenes]
for s in dst.scenes:
    bpy.data.scenes.remove(s)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
check("X02-7 saving .blend while Full look viewport toggles are off preserves original EEVEE settings in file",
      saved_vals == [(True, True)] and scene.eevee.use_shadows is False and scene.eevee.use_raytracing is False,
      (saved_vals, scene.eevee.use_shadows, scene.eevee.use_raytracing))

# ---- 4. Preset operator (SMOOTH / ALL_ON) & Fast preview round-trip ----
res_all = bpy.ops.kyoushvi.full_look_preset(mode="ALL_ON")
check("X02-8 full_look_preset(ALL_ON) restores every modifier, driver, and EEVEE setting cleanly",
      res_all == {"FINISHED"}
      and mod_outline.show_viewport is True
      and outline_driver.mute is False
      and mod_vector.show_viewport is True
      and scene.eevee.use_shadows is True
      and scene.eevee.use_raytracing is True
      and not pm.has_full_viewport_overrides(scene),
      (res_all, mod_outline.show_viewport, outline_driver.mute, scene.eevee.use_shadows))

res_smooth = bpy.ops.kyoushvi.full_look_preset(mode="SMOOTH")
check("X02-9 full_look_preset(SMOOTH) hides outlines/shadows/RT/compositor in viewport, keeps light vectors",
      res_smooth == {"FINISHED"}
      and scene.ky_full_vp_outlines is False
      and scene.ky_full_vp_vectors is True
      and scene.ky_full_vp_shadows is False
      and scene.ky_full_vp_raytracing is False
      and scene.ky_full_vp_compositor is False
      and mod_outline.show_viewport is False
      and mod_vector.show_viewport is True,
      (res_smooth, mod_outline.show_viewport, mod_vector.show_viewport))

# Round-trip through Fast preview and back to Full look, then ALL_ON must restore true originals.
pm_ui.switch(scene, True)
fast_on_ok = pm.is_enabled(scene) and mod_vector.show_viewport is False
pm_ui.switch(scene, False)
back_smooth_ok = (
    not pm.is_enabled(scene)
    and mod_outline.show_viewport is False
    and mod_vector.show_viewport is True
    and scene.eevee.use_shadows is False
)
bpy.ops.kyoushvi.full_look_preset(mode="ALL_ON")
after_reset_ok = (
    mod_outline.show_viewport is True
    and outline_driver.mute is False
    and mod_vector.show_viewport is True
    and scene.eevee.use_shadows is True
    and scene.eevee.use_raytracing is True
)
check("X02-10 Smooth Full Look -> Fast preview -> Full look -> All On restores true original values",
      fast_on_ok and back_smooth_ok and after_reset_ok,
      (fast_on_ok, back_smooth_ok, after_reset_ok))

# ---- 5. Auto mode (ROADMAP X-02: < 0.3 s switch, never during render, respects user when off) ----
play_pre = [h for h in bpy.app.handlers.animation_playback_pre if getattr(h, "__module__", "") == pm_ui.__name__]
play_post = [h for h in bpy.app.handlers.animation_playback_post if getattr(h, "__module__", "") == pm_ui.__name__]
check("X02-11 Auto mode handlers registered on animation_playback_pre and animation_playback_post",
      bool(play_pre) and bool(play_post), (play_pre, play_post))

# Auto OFF respects user's choice (both Full and manual Fast)
scene.ky_perf_auto = False
for h in play_pre:
    h(scene, None)
off_stays_full = not pm.is_enabled(scene)
for h in play_post:
    h(scene, None)
pm_ui.switch(scene, True)
for h in play_pre:
    h(scene, None)
for h in play_post:
    h(scene, None)
off_stays_fast = pm.is_enabled(scene)
pm_ui.switch(scene, False)
check("X02-12 Auto OFF respects user choice (stays Full on play, stays manual Fast on stop)",
      off_stays_full and off_stays_fast, (off_stays_full, off_stays_fast))

# Auto ON switches to Fast on play and back to Full on stop, each < 0.3 s (ROADMAP X-02)
scene.ky_perf_auto = True
t0 = time.perf_counter()
for h in play_pre:
    h(scene, None)
dt_play = time.perf_counter() - t0
switched_fast = pm.is_enabled(scene)

t1 = time.perf_counter()
for h in play_post:
    h(scene, None)
dt_stop = time.perf_counter() - t1
switched_full = not pm.is_enabled(scene)
check("X02-13 Auto ON switches to Fast on play and back to Full on stop under 0.3 s (ROADMAP X-02)",
      switched_fast and switched_full and dt_play < 0.3 and dt_stop < 0.3,
      "fast=%s (%.4fs) full=%s (%.4fs)" % (switched_fast, dt_play, switched_full, dt_stop))

# Auto ON respects manual Fast preview (does not turn off what user turned on)
pm_ui.switch(scene, True)
for h in play_pre:
    h(scene, None)
for h in play_post:
    h(scene, None)
kept_manual_fast = pm.is_enabled(scene)
pm_ui.switch(scene, False)
check("X02-14 Auto ON does not turn off Fast preview that user enabled manually",
      kept_manual_fast, kept_manual_fast)

# Auto ON never switches during render
render_inits = [h for h in bpy.app.handlers.render_init if getattr(h, "__module__", "") == pm_ui.__name__]
render_dones = [h for h in bpy.app.handlers.render_complete if getattr(h, "__module__", "") == pm_ui.__name__]
for h in render_inits:
    h(scene)
for h in play_pre:
    h(scene, None)
blocked_during_render = not pm.is_enabled(scene)
for h in render_dones:
    h(scene)
check("X02-15 Auto ON never switches while a render is running (ROADMAP X-02)",
      blocked_during_render, blocked_during_render)

# Auto ON preserves Smooth Full Look on stop
bpy.ops.kyoushvi.full_look_preset(mode="SMOOTH")
for h in play_pre:
    h(scene, None)
auto_fast_ok = pm.is_enabled(scene)
for h in play_post:
    h(scene, None)
auto_back_smooth = (not pm.is_enabled(scene)) and mod_outline.show_viewport is False and scene.eevee.use_shadows is False
bpy.ops.kyoushvi.full_look_preset(mode="ALL_ON")
scene.ky_perf_auto = False
check("X02-16 Auto ON preserves Smooth Full Look toggles after stop",
      auto_fast_ok and auto_back_smooth, (auto_fast_ok, auto_back_smooth))

# ---- 6. UI draw ----
layout = FakeLayout()
pm_ui.draw_toggle(layout, bpy.context)
pm_ui.draw_options(layout, bpy.context)
check("X02-17 draw_options exposes Auto, Full look viewport toggles, preset, and Preview video",
      "ky_perf_auto" in layout.log["props"]
      and "ky_full_vp_outlines" in layout.log["props"]
      and "ky_full_vp_shadows" in layout.log["props"]
      and "kyoushvi.full_look_preset" in layout.log["operators"]
      and "kyoushvi.render_preview_video" in layout.log["operators"],
      layout.log)

failed = [name for name, ok in RESULTS if not ok]
print("X-02 FULLLOOK %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
      flush=True)
sys.exit(1 if failed else 0)
