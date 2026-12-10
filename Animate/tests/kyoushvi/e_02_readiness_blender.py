# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-02 (ROADMAP-10, audit ENG-03): the readiness report after setup, and a snapshot of every feature's picks.

Synthetic part (always): a small rig and face built here, with NTE pinyin hair in "Other", a bow, an eye bone filed
in Hair, breast bones, eyeballs and WuWa face keys. readiness.facts must pick exactly the pinned names, the readiness
list must flag what is missing (fingers) or wrong (an eye bone in Hair), and the Setup Report text and JSON must
carry it.
Harness part (R502_SKIP_HARNESS=1 skips it): the result .blend of each harness character (E:/Keshii/Dev/test-runs,
opened read-only, never saved) must give exactly the picks in tests/kyoushvi/e_02_snapshots/NAME.json: a changed
name table in character_profile.py (say liuhai taken out) changes the NTE picks and fails here.
Passing --write after -- rewrites the snapshots (only after a reviewed, intended change of picks).
"""
import json
import os
import sys
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []
SNAPSHOTS = ROOT / "tests" / "kyoushvi" / "e_02_snapshots"
WRITE = "--write" in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:600]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import character, readiness, setup_report  # noqa: E402

check("E-02 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)


def diff(want, got, path=""):
    """The first differences between two snapshots, as short lines."""
    if isinstance(want, dict) and isinstance(got, dict):
        out = []
        for key in sorted(set(want) | set(got)):
            out += diff(want.get(key), got.get(key), "%s.%s" % (path, key))
        return out
    return [] if want == got else ["%s: %r -> %r" % (path or ".", want, got)]


# ---------------------------------------------------------------- synthetic
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
arm = bpy.data.armatures.new("E02Rig")
rig = bpy.data.objects.new("E02Rig", arm)
scene.collection.objects.link(rig)
rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
rig["gacha_character"] = "Synthetic"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
BONES = (  # name, parent, collection
    ("root", None, "Other"), ("DEF-spine", "root", "Other"), ("DEF-spine.003", "DEF-spine", "Other"),
    ("head", "DEF-spine.003", "Other"), ("breast.L", "DEF-spine.003", "Other"),
    ("breast.R", "DEF-spine.003", "Other"), ("ORG-eye.L", "head", "Other"), ("ORG-eye.R", "head", "Other"),
    ("Bn_liuhai_l_E01", "head", "Other"), ("Bn_liuhai_l_E02", "Bn_liuhai_l_E01", "Other"),
    ("Bn_liuhai_l_E03", "Bn_liuhai_l_E02", "Other"), ("Bn_hudiejie_01", "head", "Other"),
    ("Bn_hudiejie_02", "Bn_hudiejie_01", "Other"), ("Bn_eye_socket_L", "head", "Hair"),
    ("Bn_fashi_01", "head", "Other"),
)
for index, (name, parent, _coll) in enumerate(BONES):
    bone = arm.edit_bones.new(name)
    bone.head = (0.01 * index, 0.0, 1.0 + 0.01 * index)
    bone.tail = (0.01 * index, 0.0, 1.05 + 0.01 * index)
    if parent:
        bone.parent = arm.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")
for name, _parent, coll in BONES:
    target = arm.collections.get(coll) or arm.collections.new(coll)
    target.assign(arm.bones[name])
mesh = bpy.data.meshes.new("E02Face")
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
face = bpy.data.objects.new("E02Face", mesh)
scene.collection.objects.link(face)
face.modifiers.new("Armature", "ARMATURE").object = rig
for key in ("Basis", "E_Close", "A", "I", "U", "jawOpen_ei", "M_Smile_L", "M_Smile_R", "B_Up_Add", "Pupil_L",
            "Pupil_R", "TD_Pout", "breathe_01", "liuhai_x"):
    face.shape_key_add(name=key)

got = readiness.facts(scene, rig)
WANT = {
    "game": "NEVERNESS_TO_EVERNESS", "face_keys": 11, "unsafe_keys": ["TD_Pout"],
    "categories": {"BROWS": 1, "EYES": 3, "MOUTH": 6, "OTHER": 1},
    "mouth": {"A": "A", "I": "I", "U": "U", "E": "jawOpen_ei", "O": None, "OPEN": "A"},
    "mouth_shapes": ["A", "I", "U", "jawOpen_ei"],
    "expressions": {"BLINK": ["E_Close"], "BROW_UP": ["B_Up_Add"], "LOOK_LEFT": ["Pupil_L"],
                    "LOOK_RIGHT": ["Pupil_R"], "SMILE": ["M_Smile_L", "M_Smile_R"],
                    "SMIRK": ["M_Smile_L"]},
    "blink": ["E_Close"], "chest": ["breast.L", "breast.R"],
    "hair": {"bones": ["Bn_eye_socket_L", "Bn_liuhai_l_E01", "Bn_liuhai_l_E02", "Bn_liuhai_l_E03"], "chains": 2,
             "not_swinging": ["Bn_eye_socket_L"]},
    "clothes": {"bones": ["Bn_hudiejie_01", "Bn_hudiejie_02"], "chains": 1, "not_swinging": []},
    "other_chained": 8, "body_colliders": ["DEF-spine", "DEF-spine.003"], "fingers": {},
    "eyeballs": ["ORG-eye.L", "ORG-eye.R"], "eye_control": "", "eye_points": ["ORG-eye.L", "ORG-eye.R"],
    "slider_holder": "head",
}
check("E-02 synthetic: every feature picks the pinned names", got == WANT, "; ".join(diff(WANT, got)) or "same")
entry = readiness.report_for(scene, rig)
levels = {item["id"]: item["level"] for item in entry["items"]}
check("E-02 synthetic: readiness lists face, mouth, blink, chest, hair, cloth, fingers and eyes",
      {"FACE", "MOUTH", "BLINK", "CHEST", "HAIR", "CLOTHES", "FINGERS", "EYES"} <= set(levels), levels)
check("E-02 synthetic: red flags for the missing fingers and the eye bone in Hair, none for what is there",
      sorted(k for k, v in levels.items() if v == "red") == ["FINGERS", "HAIR_EYES"], levels)
report = readiness.add_to_report(setup_report.build_report({"state": "SUCCESS"}, ""), scene, [rig, face])
text = setup_report.format_text(report)
check("E-02 synthetic: the Setup Report text has the readiness section with its red flags",
      "Readiness: Synthetic (2 red flags)" in text and "[!!] Fingers: none" in text
      and "[ok] Blink: E_Close" in text, text[-700:])
back = json.loads(json.dumps(report))
check("E-02 synthetic: the readiness survives the JSON of setup_report.json",
      back["readiness"][0]["facts"] == WANT and back["status"] == setup_report.SUCCESS, back.get("status"))


class Broken:
    type = "ARMATURE"
    name = "Broken"


report = readiness.add_to_report(setup_report.build_report({"state": "SUCCESS"}, ""), scene, [Broken()])
check("E-02 synthetic: a check that cannot run is a warning, never a silent pass",
      any(f["category"] == "readiness_error" for f in report["findings"])
      and report["status"] == setup_report.SUCCESS_WITH_WARNINGS, report["findings"])

# Set Up Character's last step (hooks.finish_setup) puts the readiness of the new rig in the stored Setup Report.
from setup_wizard.kyoushvi import hooks, setup_report_ui  # noqa: E402


class Guard:
    kept = []
    game = "NEVERNESS_TO_EVERNESS"
    first = False
    log = ""

    def new_objects(self, _scene):
        return [rig, face]

    def new_rigs(self, _scene):
        return [rig]


JOB = object()
real_job = hooks._job
hooks._job = lambda: JOB
try:
    hooks._run.clear()
    hooks._run.update(scene=scene.name, job=JOB, guard=Guard())
    hooks.finish_setup(bpy.context, scene, "Setup completed successfully.")
finally:
    hooks._job = real_job
    hooks._run.clear()
stored = setup_report_ui.load_report(scene) or {}
check("E-02 synthetic: Set Up Character stores the readiness of the new rig in the Setup Report",
      [entry["rig"] for entry in stored.get("readiness", [])] == ["E02Rig"]
      and stored["readiness"][0]["facts"] == WANT, [e.get("rig") for e in stored.get("readiness", [])])
text_block = bpy.data.texts.get("Animate Setup Report") or next(
    (t for t in bpy.data.texts if "Readiness: Synthetic" in t.as_string()), None)
check("E-02 synthetic: the Setup Report text in the Text Editor shows the readiness",
      text_block is not None and "Readiness: Synthetic" in text_block.as_string(), [t.name for t in bpy.data.texts])

# ---------------------------------------------------------------- harness characters (read-only)
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
CHARACTERS = (("Changli", "WUTHERING_WAVES/Changli_result.blend"),
              ("Yvonne", "ARKNIGHTS_ENDFIELD/Yvonne_result.blend"),
              ("Nanally", "NEVERNESS_TO_EVERNESS/Nanally_result.blend"),
              ("Mint", "runs2/NTE_MINT_SWIMSUIT/Mint_result.blend"),
              ("Laevatain", "runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend"),
              ("Elyms", "runs2/NTE_ELYMS/Elyms_result.blend"),
              ("Carlotta", "runs2/WUWA_CARLOTTA/Carlotta_result.blend"),
              ("Jinhsi", "runs2/WUWA_JINHSI/Jinhsi_result.blend"))
for name, relative in CHARACTERS:
    path = HARNESS / relative
    if os.environ.get("R502_SKIP_HARNESS") or not path.is_file():
        print("SKIP %s (R502_SKIP_HARNESS or no %s)" % (name, path))
        continue
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    rigs = character.all_rigs(scene)
    if not rigs:
        check("E-02 %s: the result has a character rig" % name, False, path)
        continue
    got = readiness.facts(scene, rigs[0])
    snapshot = SNAPSHOTS / ("%s.json" % name)
    if WRITE:
        SNAPSHOTS.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(json.dumps(got, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        print("WROTE %s" % snapshot)
    want = json.loads(snapshot.read_text(encoding="utf-8")) if snapshot.is_file() else None
    check("E-02 %s: the picks match the snapshot" % name, want == got,
          "no snapshot %s" % snapshot if want is None else "; ".join(diff(want, got)) or "same")
    items = readiness.report_for(scene, rigs[0])["items"]
    print("INFO %s readiness: %s" % (name, ", ".join("%s=%s" % (i["id"], i["level"]) for i in items)))

failed = [name for name, ok in RESULTS if not ok]
print("%d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)))
sys.exit(1 if failed else 0)
