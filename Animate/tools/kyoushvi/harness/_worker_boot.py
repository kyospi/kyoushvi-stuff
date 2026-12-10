# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Blender worker bootstrap for tools/kyoushvi/harness/ (ROADMAP-10 P0-04, ENG-05).

Ensures `setup_wizard` is always imported from ANIMATE_HARNESS_ROOT (never the installed junction),
runs the target script from ANIMATE_HARNESS_SCRIPT, and prints HARNESS_ORIGIN and HARNESS_BLENDER
so the runner can stamp and verify every report without touching upstream isolated_runner.py.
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


def _audit(event, _args):
    if event == "import" and "origin" not in _SEEN:
        origin = _resolve_origin()
        if origin:
            _SEEN["origin"] = origin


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
    script = os.environ.get("ANIMATE_HARNESS_SCRIPT", "").strip()
    if not repo_root or not os.path.isdir(repo_root):
        raise SystemExit("harness boot: ANIMATE_HARNESS_ROOT is missing or invalid (%r)" % repo_root)
    if not script or not os.path.isfile(script):
        raise SystemExit("harness boot: ANIMATE_HARNESS_SCRIPT is missing or invalid (%r)" % script)
    _prepare_sys_path(repo_root)
    sys.addaudithook(_audit)
    try:
        runpy.run_path(script, run_name="__main__")
    finally:
        origin = _SEEN.get("origin") or _resolve_origin() or "none"
        print("HARNESS_ORIGIN: %s" % origin, flush=True)
        print("HARNESS_BLENDER: %s" % bpy.app.version_string, flush=True)


_main()
