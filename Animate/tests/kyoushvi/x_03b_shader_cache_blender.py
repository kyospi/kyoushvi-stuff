# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-03b: shader-file search cache for find_jonn and find_xiyag (ROADMAP-10 X-03b; audit PERF-07).

Spec: docs/kyoushvi/specs/X-03b.md.

Synthetic folders and characters (no game assets):
- C1: Jonn lookup is cached per (character path, preference folder); 20 sidebar redraws (card_lines) do 0 disk globs.
- C2: XIYAG lookup is cached per (character path, preference folder, character name); 20 redraws do 0 disk globs/listdirs.
- C3: Negative lookups (no shader files on disk) are cached too: 0 disk globs on redraw.
- C4: Changing ky_character_path, the preference folder, or the picked Endfield rig invalidates/misses the cache.
- C5: invalidate_cache() and SwitchShader refresh the cache so newly dropped files are picked up.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_03b_shader_cache_blender.py
"""
import glob
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x03b_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import shader_choice  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("X-03b the add-on under test is this checkout", origin == (ROOT / "setup_wizard").resolve(), origin)


def make_rig(name, game, char_name, mat_name):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = game
    rig["gacha_character"] = char_name
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.materials.append(bpy.data.materials.new(mat_name))
    obj = bpy.data.objects.new(name + "_Body", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    return rig


class DiskSpy:
    """Count filesystem glob / listdir calls made by shader_choice."""

    def __init__(self):
        self.globs = 0
        self.listdirs = 0
        self._real_glob = glob.glob
        self._real_listdir = os.listdir

    def reset(self):
        self.globs = 0
        self.listdirs = 0

    def __enter__(self):
        spy = self

        def counted_glob(*args, **kwargs):
            spy.globs += 1
            return spy._real_glob(*args, **kwargs)

        def counted_listdir(*args, **kwargs):
            spy.listdirs += 1
            return spy._real_listdir(*args, **kwargs)

        glob.glob = counted_glob
        os.listdir = counted_listdir
        return self

    def __exit__(self, *_exc):
        glob.glob = self._real_glob
        os.listdir = self._real_listdir


# Build synthetic asset trees (no real game files)
wuwa_a = WORK / "WUWA_A"
(wuwa_a / "SHADER").mkdir(parents=True)
(wuwa_a / "CHARACTER" / "Alpha").mkdir(parents=True)
jonn_14 = wuwa_a / "SHADER" / "JONN_WW_SHADER_1.4.blend"
jonn_14.write_bytes(b"")

wuwa_b = WORK / "WUWA_B"
(wuwa_b / "SHADER").mkdir(parents=True)
(wuwa_b / "CHARACTER" / "Beta").mkdir(parents=True)
jonn_15 = wuwa_b / "SHADER" / "JONN_WW_SHADER_1.5.blend"
jonn_15.write_bytes(b"")

pref_dir = WORK / "PREF_SHADER"
pref_dir.mkdir(parents=True)
jonn_20 = pref_dir / "JONN_WW_SHADER_2.0.blend"
jonn_20.write_bytes(b"")

ef_root = WORK / "ENDFIELD"
ef_preset = ef_root / "CHARACTER" / "Endfield Preset" / "Lae Vatain"
ef_preset.mkdir(parents=True)
(ef_root / "CHARACTER" / "Laevatain").mkdir(parents=True)
xiyag_pkg = ef_preset / "pack1.0.blend"
xiyag_pkg.write_bytes(b"")
xiyag_map = ef_preset / "pack1.0.blend.mapping.json"
xiyag_map.write_text(json.dumps({"by_material": {}}), encoding="utf-8")

empty_dir = Path(tempfile.mkdtemp(prefix="x03b_empty_"))

bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
wuwa_rig = make_rig("AlphaRig", "WUTHERING_WAVES", "Alpha", "WW - Main Alpha")
ef_rig = make_rig("LaevatainRig", "ARKNIGHTS_ENDFIELD", "Laevatain", "Avatar_PMX_Hair")
ef_other = make_rig("YvonneRig", "ARKNIGHTS_ENDFIELD", "Yvonne", "Avatar_PMX_Hair")

addon = bpy.context.preferences.addons.get("setup_wizard")
orig_pref = getattr(addon.preferences, "asset_folder", "") if addon else ""
if addon and hasattr(addon.preferences, "asset_folder"):
    addon.preferences.asset_folder = ""

orig_bridge = shader_choice.bridge_available
shader_choice.bridge_available = lambda: True

try:
    with DiskSpy() as spy:
        # ---- C1: Jonn cached across 20 redraws (ROADMAP X-03b, PERF-07)
        scene.ky_character_path = str(wuwa_a / "CHARACTER" / "Alpha")
        scene.ky_shader_wuwa = "JONN"
        first_jonn = shader_choice.find_jonn(scene)
        check("C1 find_jonn finds Jonn shader on first lookup",
              first_jonn is not None and Path(first_jonn) == jonn_14, first_jonn)
        spy.reset()
        t0 = time.perf_counter()
        for _ in range(20):
            lines = shader_choice.card_lines(scene, wuwa_rig)
            again = shader_choice.find_jonn(scene)
        jonn_ms = (time.perf_counter() - t0) * 1000.0
        check("C1 20 Jonn redraws do 0 disk globs (ROADMAP X-03b, PERF-07)",
              spy.globs == 0 and again == first_jonn and bool(lines),
              "globs=%d listdirs=%d time=%.2fms" % (spy.globs, spy.listdirs, jonn_ms))

        # ---- C2: XIYAG cached across 20 redraws (ROADMAP X-03b, PERF-07)
        scene.ky_character_path = str(ef_root / "CHARACTER" / "Laevatain")
        scene.ky_shader_endfield = "XIYAG"
        first_xiyag = shader_choice.find_xiyag(scene, ef_rig)
        check("C2 find_xiyag finds XIYAG preset on first lookup",
              first_xiyag is not None and Path(first_xiyag[0]) == xiyag_pkg and Path(first_xiyag[1]) == xiyag_map,
              first_xiyag)
        spy.reset()
        t0 = time.perf_counter()
        for _ in range(20):
            lines_ef = shader_choice.card_lines(scene, ef_rig)
            again_ef = shader_choice.find_xiyag(scene, ef_rig)
        xiyag_ms = (time.perf_counter() - t0) * 1000.0
        check("C2 20 XIYAG redraws do 0 disk globs and 0 listdirs (ROADMAP X-03b, PERF-07)",
              spy.globs == 0 and spy.listdirs == 0 and again_ef == first_xiyag and bool(lines_ef),
              "globs=%d listdirs=%d time=%.2fms" % (spy.globs, spy.listdirs, xiyag_ms))

        # ---- C3: Negative lookups cached too
        # C2 remembered Laevatain's preset folder (remembered_folders, xiyag_donor_blender); forget it here
        if os.path.isfile(shader_choice._remembered_path()):
            os.remove(shader_choice._remembered_path())
        shader_choice.invalidate_cache()
        scene.ky_character_path = str(empty_dir)
        check("C3 missing Jonn and XIYAG return None",
              shader_choice.find_jonn(scene) is None and shader_choice.find_xiyag(scene, ef_rig) is None)
        spy.reset()
        for _ in range(20):
            shader_choice.card_lines(scene, wuwa_rig)
            shader_choice.card_lines(scene, ef_rig)
        check("C3 20 negative-lookup redraws do 0 disk globs and 0 listdirs",
              spy.globs == 0 and spy.listdirs == 0, "globs=%d listdirs=%d" % (spy.globs, spy.listdirs))

        # ---- C4: Cache key includes character path, preference folder, and character identity
        scene.ky_character_path = str(wuwa_b / "CHARACTER" / "Beta")
        found_b = shader_choice.find_jonn(scene)
        check("C4 changing ky_character_path finds the new folder's Jonn file",
              found_b is not None and Path(found_b) == jonn_15, found_b)

        if addon and hasattr(addon.preferences, "asset_folder"):
            addon.preferences.asset_folder = str(pref_dir)
            found_pref = shader_choice.find_jonn(scene)
            check("C4 changing preference asset_folder finds the preference folder's Jonn file",
                  found_pref is not None and Path(found_pref) == jonn_20, found_pref)
            addon.preferences.asset_folder = ""

        scene.ky_character_path = str(ef_root / "CHARACTER" / "Laevatain")
        check("C4 different Endfield rig (Yvonne) does not get Laevatain's cached preset",
              shader_choice.find_xiyag(scene, ef_other) is None
              and shader_choice.find_xiyag(scene, ef_rig) == first_xiyag)

        # ---- C5: invalidate_cache() picks up a newly added shader file in the same folder
        scene.ky_character_path = str(empty_dir)
        check("C5 empty folder cached as None first", shader_choice.find_jonn(scene) is None)
        dropped = empty_dir / "JONN_WW_SHADER_9.9.blend"
        dropped.write_bytes(b"")
        has_inv = hasattr(shader_choice, "invalidate_cache")
        if has_inv:
            shader_choice.invalidate_cache()
        found_after = shader_choice.find_jonn(scene)
        check("C5 invalidate_cache() exposes a newly dropped shader file in the same folder",
              has_inv and found_after is not None and Path(found_after) == dropped, (has_inv, found_after))
finally:
    shader_choice.bridge_available = orig_bridge
    if addon and hasattr(addon.preferences, "asset_folder"):
        addon.preferences.asset_folder = orig_pref

failed = [name for name, ok in RESULTS if not ok]
print("X-03b %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed[:5]))
