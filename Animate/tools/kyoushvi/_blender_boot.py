# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Runs one test script inside Blender for run_all.py, then says where the add-on was loaded from.

    blender --background --factory-startup --python-exit-code 1 --python _blender_boot.py [-- script args]

The script to run comes from ANIMATE_RUN_TEST, so the script's own arguments after "--" stay exactly as they are
when it runs on its own. The last line "RUN_ALL origin: <real folder of setup_wizard>" lets run_all.py fail a test
that loaded the add-on from another checkout (a worktree that tested the main checkout by accident). The folder is
resolved while the script runs, at its first import after setup_wizard is loaded, because a test may load it
through a temporary junction that it removes before it ends (f0_1). Exit code and exceptions pass through unchanged.
"""
import os
import runpy
import sys

_seen = {}


def _resolve():
    module = sys.modules.get("setup_wizard")
    path = getattr(module, "__file__", None) if module is not None else None
    return os.path.dirname(os.path.realpath(path)) if path else None


def _audit(event, _args):
    if event == "import" and "origin" not in _seen:
        origin = _resolve()
        if origin:
            _seen["origin"] = origin


def _origin():
    origin = _seen.get("origin") or _resolve()
    print("RUN_ALL origin: %s" % (origin or "none"), flush=True)


_test = os.environ.get("ANIMATE_RUN_TEST", "")
if not _test or not os.path.isfile(_test):
    raise SystemExit("run_all boot: ANIMATE_RUN_TEST does not name a test script (%r)" % _test)
sys.addaudithook(_audit)
try:
    runpy.run_path(_test, run_name="__main__")
finally:
    _origin()
