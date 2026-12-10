# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Install a release zip the way a user does, inside a throwaway Blender profile (E-01, release.py --verify).

    blender --background --factory-startup --python-exit-code 1 --python release_verify_install.py -- \
        <zip> <expected build id> <temporary profile folder>

release.py starts this with BLENDER_USER_* pointing into the temporary profile folder. It checks that Blender
really uses that folder (not Kyoushvi's own profile), installs the zip with Install from Disk
(preferences.addon_install), enables the add-on and compares its build id with the zip's. Preferences are never
saved. Prints PASS/FAIL lines; exits 1 when one is red. Spec: docs/kyoushvi/specs/E-01.md.
"""
import os
import sys
from pathlib import Path

import addon_utils
import bpy

ADDON = "setup_wizard"
red = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""), flush=True)
    if not ok:
        red.append(name)


def inside(path, folder):
    path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder + os.sep)


def reraise(error):
    raise error


def main():
    zip_path, expected_id, profile = sys.argv[sys.argv.index("--") + 1:][:3]
    bpy.context.preferences.use_preferences_save = False          # never write a userpref.blend
    addons = Path(bpy.utils.user_resource("SCRIPTS", path="addons", create=True))
    config = bpy.utils.user_resource("CONFIG")
    check("I1 user scripts and config are the temporary profile", inside(addons, profile) and inside(config, profile),
          "%s | %s" % (addons, config))
    if red:
        return
    result = bpy.ops.preferences.addon_install(filepath=zip_path, overwrite=True)
    target = addons / ADDON
    check("I2 Install from Disk finished", result == {"FINISHED"} and (target / "__init__.py").is_file(),
          "%s -> %s" % (result, target))
    check("I3 installed as a plain folder, not a junction to a checkout",
          os.path.normcase(os.path.realpath(target)) == os.path.normcase(os.path.abspath(target)),
          os.path.realpath(target))
    addon_utils.enable(ADDON, default_set=True, handle_error=reraise)
    import setup_wizard
    from setup_wizard.kyoushvi import build_info
    check("I4 the enabled add-on is the installed copy", inside(setup_wizard.__file__, target), setup_wizard.__file__)
    check("I5 build id is the zip's", build_info.build_id() == expected_id,
          "%s vs %s" % (build_info.build_id(), expected_id))
    check("I6 the installed copy is a release build", build_info.current().get("channel") == build_info.RELEASE,
          build_info.current().get("channel"))
    addon_utils.disable(ADDON, default_set=False)


main()
print("SUMMARY install: %d red" % len(red), flush=True)
if red:
    raise SystemExit(1)
