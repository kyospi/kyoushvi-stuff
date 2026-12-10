# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.1: the fork never runs upstream's updater and activates through a junction install.

Spec: docs/kyoushvi/specs/F0.1.md (criteria K1-K7). Windows only.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f0_1_fork_safety_blender.py [-- --installed]

Default mode makes a temporary junction to setup_wizard/ and enables the add-on through it.
--installed enables the add-on from the junction in Blender's user add-ons folder instead,
which is the exact situation recorded in docs/kyoushvi/KICKOFF.md.
"""
import os
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import _winapi
import addon_utils
import bpy

REPO = Path(__file__).resolve().parents[2]
ADDON_SRC = REPO / "setup_wizard"
STAGING = ADDON_SRC / "addon_updater" / "setup_wizard_updater_staging"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
USE_INSTALLED = "--installed" in ARGS
USER_ADDONS = Path(bpy.utils.user_resource("SCRIPTS", path="addons"))

RESULTS = []


def check(criterion, ok, detail=""):
    RESULTS.append((criterion, bool(ok), detail))
    print("%s %s%s" % ("PASS" if ok else "FAIL", criterion, " - " + detail if detail else ""),
          flush=True)


def same_path(left, right):
    return os.path.normcase(os.path.abspath(left)) == os.path.normcase(os.path.abspath(right))


def is_inside(path, folder):
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder + os.sep)


def reraise(error):
    raise error


class FakeLayout:
    """Records what a draw() function puts on screen."""

    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": []} if log is None else log

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def __getattr__(self, _name):  # box, row, column, split, separator, template_icon, ...
        return lambda *_args, **_kwargs: FakeLayout(self.log)


work = Path(tempfile.mkdtemp(prefix="f01_fork_safety_"))
temp_addon_link = work / "setup_wizard"
helper_target = work / "real_target"
helper_link = work / "via_link"

created_folders = []
network_calls = []
real_makedirs, real_mkdir, real_urlopen = os.makedirs, os.mkdir, urllib.request.urlopen


def spy_makedirs(name, *args, **kwargs):
    created_folders.append(os.fspath(name))
    return real_makedirs(name, *args, **kwargs)


def spy_mkdir(path, *args, **kwargs):
    created_folders.append(os.fspath(path))
    return real_mkdir(path, *args, **kwargs)


def blocked_urlopen(*args, **_kwargs):
    network_calls.append(str(getattr(args[0], "full_url", args[0])) if args else "?")
    raise OSError("network access is blocked in this test")


try:
    # ---- Enable the add-on through a junction, with every folder creation recorded. ----
    if USE_INSTALLED:
        addon_dir = USER_ADDONS / "setup_wizard"
        if not (os.path.isjunction(addon_dir) and same_path(os.path.realpath(addon_dir), ADDON_SRC)):
            print("SKIP: %s is not a junction to this repository" % addon_dir, flush=True)
            sys.exit(0)
    else:
        addon_dir = temp_addon_link
        _winapi.CreateJunction(str(ADDON_SRC), str(temp_addon_link))
        sys.path.insert(0, str(work))

    staging_existed = STAGING.exists()
    os.makedirs, os.mkdir = spy_makedirs, spy_mkdir
    urllib.request.urlopen = blocked_urlopen
    enable_error = None
    try:
        addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    except Exception as error:  # reported as a K4 failure below
        enable_error = error
    finally:
        os.makedirs, os.mkdir = real_makedirs, real_mkdir

    check("K4 add-on enables through the junction", enable_error is None, repr(enable_error or ""))
    if enable_error is not None:
        raise RuntimeError("add-on did not enable; remaining checks cannot run") from enable_error

    import setup_wizard
    from setup_wizard import preferences as addon_preferences
    from setup_wizard.addon_updater import addon_updater_ops as ops
    from setup_wizard.ui import unified_ui_setup_wizard_menu as unified_ui

    check("K4 add-on was imported through the junction",
          same_path(Path(setup_wizard.__file__).parent, addon_dir), setup_wizard.__file__)
    inside = sorted({p for p in created_folders if is_inside(p, ADDON_SRC)})
    check("K4 register creates no folder inside the add-on", not inside, "; ".join(inside))
    check("K4 register leaves the updater staging folder alone",
          STAGING.exists() == staging_existed, "existed before: %s" % staging_existed)

    # ---- K1 / K3: the updater is not wired up. ----
    registered = [cls.__name__ for cls in ops.classes if cls.is_registered]
    check("K1 no updater operator is registered", not registered, ", ".join(registered))
    check("K3 updater engine is not pointed at any repository",
          ops.updater.user is None and ops.updater.repo is None,
          "user=%r repo=%r" % (ops.updater.user, ops.updater.repo))

    # ---- K2 / K7: panel + preferences draw the fork notice and trigger no update check. ----
    prefs = bpy.context.preferences.addons["setup_wizard"].preferences
    prefs.auto_check_update = True  # worst case: the user had auto-check switched on
    prefs.updater_interval_days = 0
    prefs.updater_interval_minutes = 1

    try:
        from setup_wizard.kyoushvi import fork, paths
    except ImportError as error:
        fork = paths = None
        check("setup_wizard.kyoushvi is importable", False, repr(error))

    prefix = ops.updater.addon + "."
    updater_props = ("auto_check_update", "include_beta_updates", "updater_interval_months",
                     "updater_interval_days", "updater_interval_hours", "updater_interval_minutes")
    draws = (
        ("sidebar panel", unified_ui.CSW_PT_Updater_UI_Layout.draw),
        ("preferences", addon_preferences.CharacterSetupWizardAddonPreferences.draw),
    )
    for label, draw in draws:
        layout = FakeLayout()
        draw(SimpleNamespace(layout=layout), bpy.context)
        drawn_ops = [i for i in layout.log["operators"] if i.startswith(prefix)]
        drawn_props = [p for p in layout.log["props"] if p in updater_props]
        check("K7 %s draws no updater widget" % label, not drawn_ops and not drawn_props,
              ", ".join(drawn_ops + drawn_props))
        notice = fork.UPDATER_DISABLED_NOTICE[0] if fork else None
        if label == "preferences":  # the sidebar panel no longer carries the note (F0.6)
            check("K7 %s shows the fork notice" % label, notice in layout.log["labels"],
                  "labels: %s" % layout.log["labels"])

    ops.check_for_update_background()
    thread = getattr(ops.updater, "_check_thread", None)
    if thread is not None:
        thread.join(10)
    check("K2 no background update check is started", thread is None)
    check("K2 no network call from the updater", not network_calls, "; ".join(network_calls))

    # ---- K5: folders are created on the real path. ----
    for name, value in (("stage_path", ops.updater.stage_path), ("addon_root", ops.updater.addon_root)):
        check("K5 updater %s is a real path inside the add-on" % name,
              same_path(os.path.realpath(value), value) and is_inside(value, ADDON_SRC), value)

    if paths:
        helper_target.mkdir()
        _winapi.CreateJunction(str(helper_target), str(helper_link))
        made = paths.ensure_dir(str(helper_link / "a" / "b"))
        check("K5 ensure_dir creates the folder on the real path",
              same_path(made, helper_target / "a" / "b") and (helper_target / "a" / "b").is_dir(), made)
        check("K5 ensure_dir is repeatable",
              same_path(paths.ensure_dir(str(helper_link / "a" / "b")), made))
        (helper_target / "blocker.txt").write_text("x", encoding="utf-8")
        try:
            paths.ensure_dir(str(helper_link / "blocker.txt" / "child"))
            raised = "no error raised"
        except OSError as error:
            raised = type(error).__name__
        check("K5 ensure_dir reports a folder it cannot create", raised != "no error raised", raised)

        installed = USER_ADDONS / "setup_wizard"
        if os.path.isjunction(installed) and same_path(os.path.realpath(installed), ADDON_SRC):
            probe = installed / "addon_updater" / "zz_f01_probe"
            real_probe = ADDON_SRC / "addon_updater" / "zz_f01_probe"
            try:
                try:
                    os.mkdir(probe)
                    os.rmdir(probe)
                    print("NOTE plain mkdir through the installed junction works here", flush=True)
                except OSError as error:
                    print("NOTE plain mkdir through the installed junction fails here: %r" % error,
                          flush=True)
                made = paths.ensure_dir(str(probe))
                check("K5 ensure_dir works through the installed junction",
                      real_probe.is_dir() and same_path(made, real_probe), made)
            finally:
                if real_probe.is_dir():
                    os.rmdir(real_probe)
        else:
            print("SKIP installed-junction probe: %s is not a junction to this repository" % installed,
                  flush=True)

    # ---- K6: the add-on unregisters cleanly. ----
    try:
        addon_utils.disable("setup_wizard", default_set=True, handle_error=reraise)
        disable_error = ""
    except Exception as error:
        disable_error = repr(error)
    check("K6 add-on unregisters without an exception", not disable_error, disable_error)
finally:
    os.makedirs, os.mkdir, urllib.request.urlopen = real_makedirs, real_mkdir, real_urlopen
    # Junctions are removed with rmdir (link only) before anything recursive touches `work`.
    for link in (helper_link, temp_addon_link):
        if os.path.lexists(link):
            os.rmdir(link)
    if not any(entry.is_junction() or entry.is_symlink() for entry in os.scandir(work)):
        shutil.rmtree(work)

failed = [criterion for criterion, ok, _detail in RESULTS if not ok]
print("F0.1 %s: %d checks, %d failed (%s mode)" % (
    "FAILED" if failed else "PASSED", len(RESULTS), len(failed),
    "installed junction" if USE_INSTALLED else "temporary junction"), flush=True)
sys.exit(1 if failed else 0)
