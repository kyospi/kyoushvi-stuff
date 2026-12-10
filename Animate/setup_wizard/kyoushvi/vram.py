# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""VRAM budget estimate and Memory Saver render preset (ROADMAP-10 X-04, renamed W-06).

Findings PERF-10 and SETUP-14 (docs/kyoushvi/AUDIT-10.json):
- Estimates GPU texture memory from the images actually used by scene materials
  (texture_fix.used_images): width * height * 4 bytes * 1.33 for mipmaps.
- Shows the estimate in Activity (draw_activity / log_estimate). Above 2.5 GB, warns and
  offers one-click mitigation: 1K viewport texture limit (safe for F12 renders via S1-90)
  plus a 256 MB EEVEE shadow pool.
- Provides a toggleable 'Memory Saver Render' preset (shadow pool 256 MB, ray tracing off
  for toon shaders, 32 render samples, film filter 1.0 px) that snapshots and restores the
  scene's previous values cleanly.

Spec: docs/kyoushvi/specs/X-04.md, W-06.md.
"""
import json
import os
import re
import struct
import subprocess

import bpy
from bpy.app.handlers import persistent
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, texture_fix
from setup_wizard.kyoushvi import performance_mode as pm

GIB = 1024 ** 3
MIB = 1024 ** 2
BYTES_PER_PIXEL = 4
MIPMAP_FACTOR = 1.33
CAP_1K = 1024
WARN_THRESHOLD_GB = 2.5
BUDGET_GB = 3.2

LAPTOP_SAFE_SHADOW_POOL = "256"
LAPTOP_SAFE_SAMPLES = 32
LAPTOP_SAFE_FILTER_SIZE = 1.0
LAPTOP_SAFE_KEY = "ky_laptop_safe_saved"

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_MIB_NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?")

# ---------------------------------------------------------------- per-scene estimate cache (X-04 / L-drawcost)
_CACHE_MAX = 32
_WRAP_CACHE_MAX = 64
_estimate_cache = {}   # {scene_ptr: (signature, est_dict)}
_wrap_cache = {}       # {(text, region_width, ui_scale, max_lines): [line, ...]}
_cache_epoch = 0
_cache_enabled = True
_cache_stats = {"hits": 0, "misses": 0}
_last_counts = None    # (len(objects), len(materials), len(images))
_HARD_CACHE_HANDLERS = ("load_pre", "load_post", "undo_pre", "undo_post", "redo_pre", "redo_post")


def invalidate_cache(scene=None):
    """Forget cached VRAM estimates (for one scene, or all scenes when `scene` is None)."""
    global _cache_epoch
    if scene is not None:
        _estimate_cache.pop(scene.as_pointer(), None)
        return
    _cache_epoch += 1
    _estimate_cache.clear()
    _wrap_cache.clear()


@persistent
def _on_cache_invalidate(*_args):
    global _last_counts
    _last_counts = None
    invalidate_cache()


@persistent
def _on_depsgraph_update(_scene, depsgraph=None):
    """Invalidate on image/material/geometry/scene changes; keep cache warm on transform-only posing/scrubbing."""
    global _last_counts
    counts = (len(bpy.data.objects), len(bpy.data.materials), len(bpy.data.images))
    if counts != _last_counts or depsgraph is None:
        _last_counts = counts
        invalidate_cache()
        return
    updates = depsgraph.updates
    if not updates:
        return
    for update in updates:
        if (
            update.is_updated_geometry
            or getattr(update, "is_updated_shading", False)
            or not isinstance(update.id, bpy.types.Object)
            or not update.is_updated_transform
        ):
            invalidate_cache()
            return


def set_cache(enabled):
    """Turn the per-scene VRAM estimate cache on or off (for tests)."""
    global _cache_enabled
    _cache_enabled = bool(enabled)
    invalidate_cache()


def cache_stats():
    """{"hits", "misses"} since the last reset_cache_stats()."""
    return dict(_cache_stats)


def reset_cache_stats():
    _cache_stats.update(hits=0, misses=0)


def _gl_texture_limit():
    prefs = getattr(bpy.context, "preferences", None)
    system = getattr(prefs, "system", None) if prefs is not None else None
    return str(getattr(system, "gl_texture_limit", ""))


def _images_signature():
    """Lightweight metadata fingerprint of bpy.data.images (O(N_images) C reads, no disk I/O or pixel decode)."""
    return tuple(
        (img.as_pointer(), img.size[0], img.size[1], img.filepath, img.packed_file is not None)
        for img in bpy.data.images
    )


def _scene_signature(scene):
    """Signature for `scene` that changes whenever images, sizes, materials, shadows, 1K cap or Laptop Safe change."""
    return (
        _cache_epoch,
        len(scene.objects),
        len(bpy.data.materials),
        len(bpy.data.images),
        _shadow_pool_mb(scene),
        bool(getattr(scene, "ky_perf_limit_textures", False)),
        pm.is_enabled(scene),
        _gl_texture_limit(),
        is_laptop_safe(scene),
        _images_signature(),
    )


# ---------------------------------------------------------------- texture dimensions & VRAM estimate
def _header_dimensions(data):
    """Parse (width, height) from PNG, BMP, TGA or DDS header bytes, or (0, 0) if unknown."""
    if len(data) >= 24 and data[:8] == _PNG_SIG:
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    if len(data) >= 20 and data[:4] == b"DDS ":
        h, w = struct.unpack("<II", data[12:20])
        return int(w), int(h)
    if len(data) >= 26 and data[:2] == b"BM":
        w, h = struct.unpack("<ii", data[18:26])
        return abs(int(w)), abs(int(h))
    return 0, 0


def image_dimensions(image):
    """Return (width, height) of a Blender Image without forcing a full pixel decode when unloaded."""
    size = getattr(image, "size", (0, 0))
    w, h = int(size[0]), int(size[1])
    if w > 0 and h > 0:
        return w, h
    packed = getattr(image, "packed_file", None)
    if packed is not None and packed.data:
        return _header_dimensions(bytes(packed.data[:32]))
    raw_path = getattr(image, "filepath", "")
    if raw_path:
        path = bpy.path.abspath(raw_path, library=getattr(image, "library", None))
        if path and os.path.isfile(path):
            try:
                with open(path, "rb") as handle:
                    return _header_dimensions(handle.read(32))
            except OSError as error:
                activity.log_exception(bpy.context, "VRAM estimate could not read %s" % os.path.basename(path), error)
    return 0, 0


def image_bytes(image, texture_limit=None):
    """Estimated uncompressed RGBA GPU bytes with mipmaps: width * height * 4 * 1.33."""
    w, h = image_dimensions(image)
    if w <= 0 or h <= 0:
        return 0
    if texture_limit:
        w = min(w, int(texture_limit))
        h = min(h, int(texture_limit))
    return int(round(w * h * BYTES_PER_PIXEL * MIPMAP_FACTOR))


def _shadow_pool_mb(scene):
    eevee = getattr(scene, "eevee", None)
    if eevee is None or not getattr(eevee, "use_shadows", True):
        return 0
    raw = str(getattr(eevee, "shadow_pool_size", "0"))
    return int(raw) if raw.isdigit() else 0


def _compute_estimate(scene):
    """Compute texture VRAM estimate for `scene` from texture_fix.used_images(scene) without reading cache."""
    images = texture_fix.used_images(scene)
    tex_bytes = 0
    capped_bytes = 0
    counted = 0
    skipped = 0
    for image in images:
        w, h = image_dimensions(image)
        if w <= 0 or h <= 0:
            skipped += 1
            continue
        counted += 1
        tex_bytes += int(round(w * h * BYTES_PER_PIXEL * MIPMAP_FACTOR))
        cw = min(w, CAP_1K)
        ch = min(h, CAP_1K)
        capped_bytes += int(round(cw * ch * BYTES_PER_PIXEL * MIPMAP_FACTOR))
    shadow_mb = _shadow_pool_mb(scene)
    tex_gb = tex_bytes / GIB
    capped_gb = capped_bytes / GIB
    total_bytes = tex_bytes + shadow_mb * MIB
    total_gb = total_bytes / GIB
    return {
        "image_count": counted,
        "skipped_count": skipped,
        "texture_bytes": tex_bytes,
        "texture_gb": tex_gb,
        "capped_1k_bytes": capped_bytes,
        "capped_1k_gb": capped_gb,
        "shadow_pool_mb": shadow_mb,
        "total_bytes": total_bytes,
        "total_gb": total_gb,
        "over_threshold": tex_gb >= WARN_THRESHOLD_GB,
        "over_budget": total_gb >= BUDGET_GB,
    }


def estimate_scene(scene):
    """Estimate texture VRAM for `scene` from texture_fix.used_images(scene), cached per scene."""
    if not _cache_enabled:
        return _compute_estimate(scene)
    scene_ptr = scene.as_pointer()
    sig = _scene_signature(scene)
    entry = _estimate_cache.get(scene_ptr)
    if entry is not None and entry[0] == sig:
        _cache_stats["hits"] += 1
        return dict(entry[1])
    _cache_stats["misses"] += 1
    est = _compute_estimate(scene)
    if len(_estimate_cache) >= _CACHE_MAX and scene_ptr not in _estimate_cache:
        _estimate_cache.clear()
    _estimate_cache[scene_ptr] = (sig, est)
    return dict(est)


def _format_status_line(est):
    if est["image_count"] == 0:
        return ""
    if est["over_threshold"]:
        return (
            "High VRAM: ~%.2f GB textures (%d images; ~%.2f GB at 1K) · "
            "use 1K viewport cap & 256 MB shadows to stay under 4 GB"
            % (est["texture_gb"], est["image_count"], est["capped_1k_gb"])
        )
    return "Textures VRAM: ~%.2f GB (%d image%s)" % (
        est["texture_gb"], est["image_count"], "" if est["image_count"] == 1 else "s")


def status_line(scene):
    """One-line VRAM summary for Activity, or '' when no mesh textures are in use."""
    return _format_status_line(estimate_scene(scene))


def log_estimate(context=None, scene=None, reason=""):
    """Compute the scene's VRAM estimate and record it in Activity. Returns the estimate dict."""
    context = context or bpy.context
    scene = scene or context.scene
    invalidate_cache(scene)
    est = estimate_scene(scene)
    line = _format_status_line(est)
    if line:
        prefix = ("%s: " % reason) if reason else ""
        level = activity.WARNING if est["over_threshold"] else activity.INFO
        activity.log(context, level, prefix + line)
    return est


# ---------------------------------------------------------------- Laptop-safe render preset & VRAM mitigation
def is_laptop_safe(scene):
    """True when the Laptop-safe render preset is currently active on `scene`."""
    return LAPTOP_SAFE_KEY in scene


def enforce_render_settings(scene):
    """Apply Laptop-safe render settings without overwriting the saved snapshot."""
    eevee = scene.eevee
    eevee.shadow_pool_size = LAPTOP_SAFE_SHADOW_POOL
    eevee.use_raytracing = False
    eevee.taa_render_samples = LAPTOP_SAFE_SAMPLES
    scene.render.filter_size = LAPTOP_SAFE_FILTER_SIZE
    invalidate_cache(scene)


def apply_laptop_safe(scene):
    """Enable the Laptop-safe render preset (256 MB shadow pool, ray tracing off, 32 samples, 1.0 px filter)."""
    if LAPTOP_SAFE_KEY not in scene:
        snapshot = {
            "shadow_pool_size": str(scene.eevee.shadow_pool_size),
            "use_raytracing": bool(scene.eevee.use_raytracing),
            "taa_render_samples": int(scene.eevee.taa_render_samples),
            "filter_size": float(scene.render.filter_size),
        }
        scene[LAPTOP_SAFE_KEY] = json.dumps(snapshot)
    enforce_render_settings(scene)
    return {
        "shadow_pool_size": str(scene.eevee.shadow_pool_size),
        "use_raytracing": bool(scene.eevee.use_raytracing),
        "taa_render_samples": int(scene.eevee.taa_render_samples),
        "filter_size": float(scene.render.filter_size),
    }


def restore_laptop_safe(scene):
    """Turn off the Laptop-safe render preset and restore the scene's previous settings. Returns True if restored."""
    raw = scene.get(LAPTOP_SAFE_KEY)
    if not raw:
        return False
    try:
        saved = json.loads(raw)
    except (TypeError, ValueError) as error:
        activity.log_exception(bpy.context, "Memory Saver snapshot could not be read; keeping current settings", error)
        del scene[LAPTOP_SAFE_KEY]
        invalidate_cache(scene)
        return False
    if "shadow_pool_size" in saved:
        scene.eevee.shadow_pool_size = str(saved["shadow_pool_size"])
    if "use_raytracing" in saved:
        scene.eevee.use_raytracing = bool(saved["use_raytracing"])
    if "taa_render_samples" in saved:
        scene.eevee.taa_render_samples = int(saved["taa_render_samples"])
    if "filter_size" in saved:
        scene.render.filter_size = float(saved["filter_size"])
    del scene[LAPTOP_SAFE_KEY]
    invalidate_cache(scene)
    return True


def apply_vram_mitigation(scene):
    """Enable the 1K viewport texture limit (via Fast preview) and set the EEVEE shadow pool to 256 MB."""
    before = estimate_scene(scene)
    scene.ky_perf_limit_textures = True
    if pm.find_characters(scene):
        pm.enable(scene, limit_textures=True)
    else:
        pm.sync_texture_limit()
    scene.eevee.shadow_pool_size = LAPTOP_SAFE_SHADOW_POOL
    invalidate_cache(scene)
    return {
        "before_gb": before["texture_gb"],
        "after_1k_gb": before["capped_1k_gb"],
        "shadow_pool_size": str(scene.eevee.shadow_pool_size),
        "limit_1k": bpy.context.preferences.system.gl_texture_limit == pm.TEXTURE_LIMIT,
    }


# ---------------------------------------------------------------- nvidia-smi helper (for measurements)
def parse_nvidia_smi_mb(text):
    """Parse a single MiB float from nvidia-smi --query-gpu=memory.used output, or None."""
    if not text:
        return None
    for line in str(text).splitlines():
        stripped = line.strip()
        if not stripped or stripped.upper() == "N/A":
            continue
        match = _MIB_NUMBER.search(stripped)
        if match:
            return float(match.group(0))
    return None


def query_nvidia_smi_mb(timeout=5.0):
    """Return current GPU memory used in MiB via nvidia-smi, or None if unavailable."""
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_nvidia_smi_mb(output)


# ---------------------------------------------------------------- Blender operators & UI
class KYOUSHVI_OT_CheckVram(Operator):
    bl_idname = "kyoushvi.check_vram"
    bl_label = "Check VRAM"
    bl_description = (
        "Estimate GPU texture memory from the images used by this scene's materials and log it in Activity. "
        "Nothing in the scene changes"
    )
    bl_options = {"REGISTER"}

    def execute(self, context):
        invalidate_cache(context.scene)
        est = estimate_scene(context.scene)
        if est["image_count"] == 0:
            self.report({"INFO"}, "No mesh textures found in this scene")
            return {"FINISHED"}
        line = _format_status_line(est)
        kind = {"WARNING"} if est["over_threshold"] else {"INFO"}
        self.report(kind, line)
        return {"FINISHED"}


class KYOUSHVI_OT_ApplyVramCap(Operator):
    bl_idname = "kyoushvi.apply_vram_cap"
    bl_label = "Cap 1K & 256 MB Shadows"
    bl_description = (
        "Limit viewport textures to 1K (through Fast preview; F12 renders still use full-size textures) "
        "and lower the EEVEE shadow pool to 256 MB to stay under 4 GB VRAM"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        info = apply_vram_mitigation(context.scene)
        self.report(
            {"INFO"},
            "VRAM cap active: 1K viewport textures (~%.2f GB -> ~%.2f GB) and %s MB shadow pool"
            % (info["before_gb"], info["after_1k_gb"], info["shadow_pool_size"]),
        )
        return {"FINISHED"}


class KYOUSHVI_OT_ToggleLaptopSafe(Operator):
    bl_idname = "kyoushvi.toggle_laptop_safe"
    bl_label = "Memory Saver Render"
    bl_description = (
        "Lower GPU memory use during render (256 MB shadow pool, ray tracing off "
        "for toon shaders, 32 samples, 1.0 px filter). Click again to restore your previous render settings"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        if is_laptop_safe(scene):
            restore_laptop_safe(scene)
            self.report({"INFO"}, "Memory Saver off: previous EEVEE render settings restored")
        else:
            apply_laptop_safe(scene)
            self.report(
                {"INFO"},
                "Memory Saver on: 256 MB shadows, ray tracing off, 32 samples, 1.0 px filter",
            )
        return {"FINISHED"}


def _draw_wrapped(layout, context, icon, text, alert=False):
    """Draw wrapped Activity text using a memoized line split keyed on region width and UI scale."""
    if not _cache_enabled:
        return activity.draw_wrapped(layout, context, icon, text, alert=alert)
    region = getattr(context, "region", None)
    width = region.width if region is not None else 0
    scale = round(float(activity.ui_scale(context)), 4)
    key = (text, width, scale, activity.MAX_LINES)
    lines = _wrap_cache.get(key)
    if lines is None:
        lines = activity.wrap(text, context, activity.MAX_LINES)
        if len(_wrap_cache) >= _WRAP_CACHE_MAX:
            _wrap_cache.clear()
        _wrap_cache[key] = lines
    column = layout.column(align=True)
    column.alert = alert
    follow = "BLANK1" if icon != "NONE" else "NONE"
    for number, line in enumerate(lines):
        column.label(text=line, icon=icon if number == 0 else follow)
    return column


def draw_activity(layout, context):
    """VRAM estimate line for Activity; offers the 1K + 256 MB cap button above 2.5 GB."""
    scene = context.scene
    est = estimate_scene(scene)
    if est["image_count"] == 0:
        return
    line = _format_status_line(est)
    if est["over_threshold"]:
        _draw_wrapped(layout, context, "ERROR", line, alert=est["over_budget"])
        layout.operator(KYOUSHVI_OT_ApplyVramCap.bl_idname, icon="MOD_DECIM")
    else:
        _draw_wrapped(layout, context, "MEMORY", line)


def draw_laptop_safe(layout, context):
    """Memory Saver render toggle and VRAM check button (for Fast Preview Options and Render tab)."""
    scene = context.scene
    active = is_laptop_safe(scene)
    row = layout.row(align=True)
    row.operator(
        KYOUSHVI_OT_ToggleLaptopSafe.bl_idname,
        text="Memory Saver: On" if active else "Memory Saver",
        icon="CHECKMARK" if active else "SHADING_RENDERED",
        depress=active,
    )
    layout.operator(KYOUSHVI_OT_CheckVram.bl_idname, icon="MEMORY")
    est = estimate_scene(scene)
    if est["over_threshold"]:
        layout.operator(KYOUSHVI_OT_ApplyVramCap.bl_idname, icon="ERROR")


_CLASSES = (KYOUSHVI_OT_CheckVram, KYOUSHVI_OT_ApplyVramCap, KYOUSHVI_OT_ToggleLaptopSafe)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name in _HARD_CACHE_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_cache_invalidate not in handlers:
            handlers.append(_on_cache_invalidate)
    if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
    invalidate_cache()


def unregister():
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
    for name in _HARD_CACHE_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_cache_invalidate in handlers:
            handlers.remove(_on_cache_invalidate)
    invalidate_cache()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
