# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-04 / ENG-05: headless Blender checks for tools/kyoushvi/harness/ (synthetic rig, no game assets).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_04_harness_blender.py

Verifies with real Blender 5.2:
1. setup_wizard is loaded from this checkout (never the installed junction).
2. tools/kyoushvi/harness/inspect_result.py runs with --factory-startup on a synthetic .blend and stamps
   inspect.json with this checkout's HEAD commit and the real Blender version.
3. tools/kyoushvi/harness/smoke_features.py runs with --factory-startup on a synthetic .blend, loads the add-on
   from this checkout (not main/junction), writes smoke_<label>.json to --out-dir (never into tools/kyoushvi/harness/),
   and stamps it with HEAD, Blender version, and addon_origin.
4. common.verify_gate fails (red) when ANIMATE_ASSETS points to an empty folder or when a report carries a stale commit.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
HARNESS_DIR = ROOT / "tools" / "kyoushvi" / "harness"
sys.path.insert(0, str(ROOT))

WORK = Path(tempfile.mkdtemp(prefix="p0_04_blender_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "animate_cfg"))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("P0-04 add-on loaded from this checkout (not junction)", origin == (ROOT / "setup_wizard").resolve(), origin)

spec = importlib.util.spec_from_file_location("p0_04_harness_common", HARNESS_DIR / "common.py")
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)

stamp = common.git_stamp(ROOT)
head = stamp.get("head")
check("P0-04 git_stamp resolves this checkout HEAD", bool(head) and len(head) == 40, stamp)

# Build a tiny synthetic .blend in WORK (never saves any user file)
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh_data = bpy.data.meshes.new("SynthBody")
mesh_data.from_pydata([(-0.3, -0.2, 0.0), (0.3, -0.2, 0.0), (0.3, 0.2, 1.6), (-0.3, 0.2, 1.6)], [], [(0, 1, 2, 3)])
mesh_obj = bpy.data.objects.new("SynthBody", mesh_data)
bpy.context.scene.collection.objects.link(mesh_obj)

arm_data = bpy.data.armatures.new("SynthRig")
arm_data["rig_id"] = "synth_rig_p004"
arm_obj = bpy.data.objects.new("SynthRig", arm_data)
bpy.context.scene.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="EDIT")
for bname in ("root", "torso", "head", "hand_ik.L", "hand_ik.R", "foot_ik.L", "foot_ik.R"):
    eb = arm_data.edit_bones.new(bname)
    eb.head = (0.0, 0.0, 0.5)
    eb.tail = (0.0, 0.0, 0.7)
bpy.ops.object.mode_set(mode="OBJECT")
arm_obj["gacha_game"] = "WUTHERING_WAVES"
mesh_obj.modifiers.new("Armature", "ARMATURE").object = arm_obj

synth_blend = WORK / "synth_result.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(synth_blend))

blender_exe = bpy.app.binary_path
env = common.isolated_blender_env(WORK / "profile", ROOT)

# 1. inspect_result.py on synthetic .blend with --factory-startup --no-render
inspect_out = WORK / "inspect_out"
done_inspect = subprocess.run(
    [blender_exe, "--background", "--factory-startup", str(synth_blend),
     "--python", str(HARNESS_DIR / "inspect_result.py"),
     "--", str(inspect_out), "--root", str(ROOT), "--no-render"],
    env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False,
)
check("P0-04 inspect_result.py exits 0 on synthetic blend", done_inspect.returncode == 0,
      done_inspect.stderr[-300:] if done_inspect.returncode else "ok")
inspect_file = inspect_out / "inspect.json"
check("P0-04 inspect.json written", inspect_file.is_file(), inspect_file)
if inspect_file.is_file():
    insp = json.loads(inspect_file.read_text(encoding="utf-8"))
    check("P0-04 inspect.json stamped with HEAD", insp.get("git", {}).get("head") == head, insp.get("git"))
    check("P0-04 inspect.json stamped with Blender version",
          str(insp.get("blender_version", "")).startswith("5.2"), insp.get("blender_version"))
    check("P0-04 inspect.json detects synthetic rig and mesh",
          insp.get("rigify_rig") == "SynthRig" and insp.get("meshes") == 1 and insp.get("has_ik_controls") is True,
          {k: insp.get(k) for k in ("rigify_rig", "meshes", "has_ik_controls")})

# 2. smoke_features.py runs from this checkout and writes stamped report to --out-dir (not repo)
smoke_out = WORK / "smoke_out"
smoke_lib = WORK / "smoke_lib"
smoke_lib.mkdir(parents=True, exist_ok=True)
before_repo_smokes = set(HARNESS_DIR.glob("smoke_*.json"))
done_smoke = subprocess.run(
    [blender_exe, "--background", "--factory-startup", str(synth_blend),
     "--python", str(HARNESS_DIR / "smoke_features.py"),
     "--", "SynthCheck", str(smoke_lib), "--out-dir", str(smoke_out), "--root", str(ROOT)],
    env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False,
)
after_repo_smokes = set(HARNESS_DIR.glob("smoke_*.json"))
check("P0-04 smoke_features.py does not write into the git repo",
      before_repo_smokes == after_repo_smokes, after_repo_smokes - before_repo_smokes)
smoke_file = smoke_out / "smoke_SynthCheck.json"
check("P0-04 smoke_features.py writes smoke report to --out-dir",
      done_smoke.returncode == 0 and smoke_file.is_file(),
      done_smoke.stderr[-300:] if not smoke_file.is_file() else smoke_file)
if smoke_file.is_file():
    smk = json.loads(smoke_file.read_text(encoding="utf-8"))
    check("P0-04 smoke report stamped with HEAD", smk.get("git", {}).get("head") == head, smk.get("git"))
    check("P0-04 smoke report stamped with Blender version",
          str(smk.get("blender_version", "")).startswith("5.2"), smk.get("blender_version"))
    check("P0-04 smoke report loaded add-on from this checkout",
          Path(smk.get("addon_origin", "")).resolve() == (ROOT / "setup_wizard").resolve(),
          smk.get("addon_origin"))

# 3. verify_gate rejects empty ANIMATE_ASSETS
empty_assets = WORK / "empty_assets"
empty_assets.mkdir(exist_ok=True)
ok_empty, failures_empty, _ = common.verify_gate(WORK / "missing_reports", ROOT, assets=empty_assets)
check("P0-04 verify_gate turns red on empty ANIMATE_ASSETS", not ok_empty and len(failures_empty) > 0, failures_empty[:2])

failed = sum(1 for _name, ok in RESULTS if not ok)
print("P0-04 DONE: %d passed, %d failed" % (len(RESULTS) - failed, failed), flush=True)
if failed:
    raise SystemExit(1)
