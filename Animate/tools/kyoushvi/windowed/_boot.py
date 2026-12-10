# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Blender-side bootstrap for windowed tier runs (ROADMAP-10 P0-06, ENG-V2, UX-15).

Reuses the isolation strategy of tools/kyoushvi/harness/_worker_boot.py and tools/kyoushvi/_blender_boot.py:
- Prepends ANIMATE_HARNESS_ROOT to sys.path and removes any foreign setup_wizard checkout path.
- Disables region overlap in memory (preferences.system.use_region_overlap = False), never saving userpref.blend.
- Prints RUN_ALL origin and HARNESS_ORIGIN as soon as setup_wizard is imported (so scripts that exit via
  os._exit to skip Blender's unsaved-file dialog still report their exact add-on origin).
"""
import os
import runpy
import sys

import bpy

_SEEN = {}


def _resolve_origin():
    module = sys.modules.get("setup_wizard")
    path = getattr(module, "__file__", None) if module is not None else None
    return os.path.dirname(os.path.realpath(path)) if path else None


def _emit_origin(origin):
    print("RUN_ALL origin: %s" % origin, flush=True)
    print("HARNESS_ORIGIN: %s" % origin, flush=True)
    print("HARNESS_BLENDER: %s" % bpy.app.version_string, flush=True)


def _audit(event, _args):
    if event == "import" and "origin" not in _SEEN:
        origin = _resolve_origin()
        if origin:
            _SEEN["origin"] = origin
            _emit_origin(origin)


def _prepare_sys_path(repo_root):
    real_root = os.path.realpath(repo_root)
    cleaned = []
    for entry in sys.path:
        if not entry:
            cleaned.append(entry)
            continue
        candidate = os.path.join(entry, "setup_wizard", "__init__.py")
        if os.path.isfile(candidate) and os.path.realpath(entry) != real_root:
            continue
        cleaned.append(entry)
    sys.path[:] = [real_root] + [p for p in cleaned if p != real_root]


def _main():
    repo_root = os.environ.get("ANIMATE_HARNESS_ROOT", "").strip()
    script = os.environ.get("ANIMATE_WINDOWED_SCRIPT", "").strip()
    if not repo_root or not os.path.isdir(repo_root):
        raise SystemExit("windowed boot: ANIMATE_HARNESS_ROOT is missing or invalid (%r)" % repo_root)
    if not script or not os.path.isfile(script):
        raise SystemExit("windowed boot: ANIMATE_WINDOWED_SCRIPT is missing or invalid (%r)" % script)

    _prepare_sys_path(repo_root)
    # Disable region overlap in memory only (never save userpref.blend) so sidebar snapshots are clean.
    bpy.context.preferences.system.use_region_overlap = False
    sys.addaudithook(_audit)
    try:
        runpy.run_path(script, run_name="__main__")
    finally:
        if "origin" not in _SEEN:
            origin = _resolve_origin() or "none"
            _SEEN["origin"] = origin
            _emit_origin(origin)


if __name__ == "__main__":
    _main()
