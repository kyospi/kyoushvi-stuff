# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-71 face slider safety (audit SETUP-V4, RELIABILITY-08).

A synthetic NTE face (vowels, TD_Pout, jawOpen_*_CLO / _OP keys, Smile) and checks on outcomes:
- Make Face Sliders gives no slider (property, driver, panel row) to a key known to break the mesh, says how many
  it left out, and the unsafe shape keys keep their value 0 and no driver. A WuWa character with the same names is
  not affected (the list is per game); a character without a game stamp uses every game's list.
- The mouth buttons never use an unsafe key, even when a slider for it exists.
- A character set up before S1-71 (unsafe sliders already there): the panel shows Update; Update removes the unsafe
  sliders without keys (their shape key back to 0, the driver gone) and keeps the one that has the user's keys,
  marked, with those keys unchanged (hash); every other slider curve and driver stays exactly as it was (hash).
- Clear Face Sliders asks first, with the number of keys it deletes counted from the curves themselves; without
  keys and with every slider at 0 it clears at once; after Clear the face has 0 slider keys.
With the harness results (E:/Keshii/Dev/test-runs, opened read-only, never saved): Nanally and Mint get no
kyf_TD_Pout and no kyf_jawOpen_*_CLO, and every left-out mouth key folds more of the mesh (triangles whose normal
turns over at 1.0) than any mouth key that keeps its slider. R71_SKIP_HARNESS=1 skips that part.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_71_face_safety_blender.py
"""
import os
import re
import statistics
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity, character, character_profile, face_sliders, keyops  # noqa: E402
from setup_wizard.kyoushvi import mouth_shapes  # noqa: E402

check("S1-71 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)

NTE = "NEVERNESS_TO_EVERNESS"
UNSAFE = ("TD_Pout", "jawOpen_Angry_01_CLO", "jawOpen_CatMouth_CLO", "jawOpen_Happy_01_CLO")
SAFE = ("jawOpen_a", "jawOpen_yi", "jawOpen_wu", "jawOpen_ei", "jawOpen_o", "jawOpen_Happy_01_OP",
        "jawOpen_Angry_01_OP", "daxiao_zui", "Blink")
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def face_character(name, x, game):
    """A head bone and a face strip with the given shape keys (each moves the lips a little)."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    if game is not None:
        rig["gacha_game"] = game
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    head = rig.data.edit_bones.new("head")
    head.head, head.tail = (x, 0.0, 1.40), (x, 0.0, 1.60)
    bpy.ops.object.mode_set(mode="OBJECT")
    verts = [(x + dx, -0.07, z) for z in (1.452, 1.448) for dx in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    faces = [(i, i + 1, i + 6, i + 5) for i in range(4)]
    mesh = bpy.data.meshes.new(name + "Face")
    mesh.from_pydata(verts, [], faces)
    face = bpy.data.objects.new(name + "Face", mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    face.vertex_groups.new(name="head").add(list(range(len(verts))), 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    for number, key in enumerate(SAFE + UNSAFE):
        block = face.shape_key_add(name=key, from_mix=False)
        block.value = 0.0   # a shape key made from Python starts at 1.0 in Blender 5.2
        for index in range(5, 10):
            block.data[index].co.z -= 0.0005 * (1 + number % 4)
    bpy.context.view_layer.update()
    return rig, face


def pick(rig):
    reason = character.pick(bpy.context, rig)
    if reason:
        raise RuntimeError(reason)


def press(idname, **props):
    before = len(activity.history())
    try:
        result = getattr(bpy.ops.kyoushvi, idname.split(".")[1])(**props)
    except RuntimeError as error:
        return {"ERROR"}, str(error)
    return result, " | ".join(r["text"] for r in activity.history()[before:])


def driven(face, key):
    """True when the shape key's value has a driver."""
    drivers = face.data.shape_keys.animation_data.drivers if face.data.shape_keys.animation_data else None
    return drivers is not None and drivers.find('key_blocks["%s"].value' % key) is not None


def slider_curve_keys(rig):
    """Key count on every face slider curve, read off the curves (not through face_sliders)."""
    return sum(len(c.keyframe_points) for c in keyops.fcurves(rig) if '["kyf_' in c.data_path)


def driver_state(face, keys):
    """(type, expression, variables) of the drivers of `keys`, for a hash of what must not change."""
    out = {}
    data = face.data.shape_keys.animation_data
    for key in keys:
        curve = data.drivers.find('key_blocks["%s"].value' % key) if data else None
        out[key] = None if curve is None else (curve.driver.type, curve.driver.expression,
                                               tuple(sorted(v.name for v in curve.driver.variables)))
    return out


# ---------------------------------------------------------------- 1. Make Face Sliders on an NTE face
HERO, HERO_FACE = face_character("Hero", 0.0, NTE)
pick(HERO)
result, text = press("kyoushvi.face_set_up")
home = face_sliders.owner(HERO)
made = set(face_sliders.names(HERO))
check("S1-71 Make Face Sliders gives every safe key a slider", result == {"FINISHED"} and made == set(SAFE)
      and all(face_sliders.prop_name(k) in home for k in SAFE), (result, sorted(made)))
check("S1-71 no slider property, panel row or driver for a key that breaks the mesh",
      not any(face_sliders.prop_name(k) in home or face_sliders.prop_name(k) in HERO for k in UNSAFE)
      and not {item.name for item in HERO.ky_face_items} & set(UNSAFE)
      and not any(driven(HERO_FACE, k) for k in UNSAFE)
      and all(abs(HERO_FACE.data.shape_keys.key_blocks[k].value) < 1e-9 for k in UNSAFE),
      [k for k in UNSAFE if face_sliders.prop_name(k) in home])
check("S1-71 the Activity line says how many keys were left out", "4 shape keys that break the face left out" in
      text and "TD_Pout" in text, text)
check("S1-71 the panel shows no Update after a fresh Make", not face_sliders.needs_update(HERO))
again_before = (keyops.fingerprint(HERO), driver_state(HERO_FACE, SAFE + UNSAFE))
press("kyoushvi.face_set_up")
check("S1-71 Make Face Sliders again changes nothing (keys and drivers hash)",
      (keyops.fingerprint(HERO), driver_state(HERO_FACE, SAFE + UNSAFE)) == again_before)

# the same names on a WuWa character, and on one without a game stamp
WUWA_RIG, _ = face_character("Wuwa", 1.0, "WUTHERING_WAVES")
face_sliders.set_up(scene, WUWA_RIG)
check("S1-71 the list is per game: a WuWa character with these names keeps them",
      set(face_sliders.names(WUWA_RIG)) == set(SAFE + UNSAFE))
PLAIN, _ = face_character("Plain", 2.0, None)
face_sliders.set_up(scene, PLAIN)
check("S1-71 a character without a game stamp uses every game's list",
      set(face_sliders.names(PLAIN)) == set(SAFE))

# ---------------------------------------------------------------- 2. the mouth buttons never use them
# The candidate lists hold no unsafe key today; put two first in line to see the filter itself at work.
everything = SAFE + UNSAFE + ("buman_zui",)
lists = mouth_shapes.EXPRESSIONS
patched = {"POUT": (("TD_Pout",), ("buman_zui",)), "GRIN": (("jawOpen_Happy_01_CLO",), ("jawOpen_Happy_01_OP",))}
mouth_shapes.EXPRESSIONS = tuple((e[0], e[1], e[2], patched.get(e[0], e[3])) for e in lists)
try:
    palette = mouth_shapes.palette_for(everything, NTE)
    copied = mouth_shapes.expressions_for(everything, NTE)
    wuwa = mouth_shapes.palette_for(everything, "WUTHERING_WAVES")
finally:
    mouth_shapes.EXPRESSIONS = lists
used = set(palette["shape_keys"]) | {k for keys in palette["expressions"].values() for k in keys}
check("S1-71 the mouth buttons skip an unsafe key that is first in line and take the next one",
      not used & set(UNSAFE) and palette["expressions"]["POUT"] == ("buman_zui",)
      and palette["expressions"]["GRIN"] == ("jawOpen_Happy_01_OP",), sorted(palette["expressions"].items()))
check("S1-71 ... so does Copy Motion's expression match", not {k for keys in copied.values() for k in keys}
      & set(UNSAFE) and copied["POUT"] == ("buman_zui",), sorted(copied.items()))
check("S1-71 ... and on a WuWa character the NTE list does not apply",
      wuwa["expressions"]["POUT"] == ("TD_Pout",), wuwa["expressions"].get("POUT"))

# ---------------------------------------------------------------- 3. a character set up before S1-71
OLD, OLD_FACE = face_character("Old", 3.0, NTE)
rules = character_profile.UNSAFE_FACE_KEYS
character_profile.UNSAFE_FACE_KEYS = ()   # the add-on before S1-71: every key got a slider
try:
    face_sliders.set_up(scene, OLD)
finally:
    character_profile.UNSAFE_FACE_KEYS = rules
old_home = face_sliders.owner(OLD)
check("S1-71 (setup) the old character has sliders for the unsafe keys",
      all(face_sliders.prop_name(k) in old_home for k in UNSAFE) and all(driven(OLD_FACE, k) for k in UNSAFE))
# the user keyed TD_Pout and two safe sliders; the CLO sliders were moved but never keyed
user = keyops.Writer(OLD, None)
user.keys(face_sliders.slider_path(OLD, face_sliders.prop_name("TD_Pout")), 0, [10, 30], [0.4, 0.0], group="Face")
user.keys(face_sliders.slider_path(OLD, face_sliders.prop_name("jawOpen_a")), 0, [5, 25], [0.9, 0.1], group="Face")
user.keys(face_sliders.slider_path(OLD, face_sliders.prop_name("Blink")), 0, [1, 12, 14], [0.0, 1.0, 0.0],
          group="Face")
user.commit()
old_home[face_sliders.prop_name("jawOpen_Angry_01_CLO")] = 0.6   # set but not keyed
pout_path = face_sliders.slider_path(OLD, face_sliders.prop_name("TD_Pout"))
POUT_KEYS = keyops.fingerprint(OLD, paths={pout_path})
SAFE_KEYS = keyops.fingerprint(OLD, paths=lambda p: '["kyf_' in p and p != pout_path)
SAFE_DRIVERS = driver_state(OLD_FACE, SAFE)
check("S1-71 the panel shows Update on a character with unsafe sliders", face_sliders.needs_update(OLD))
pick(OLD)
result, text = press("kyoushvi.face_set_up")
check("S1-71 Update removes the unsafe sliders without keys: property, driver and value",
      result == {"FINISHED"}
      and not any(face_sliders.prop_name(k) in old_home for k in UNSAFE if k != "TD_Pout")
      and not any(driven(OLD_FACE, k) for k in UNSAFE if k != "TD_Pout")
      and all(abs(OLD_FACE.data.shape_keys.key_blocks[k].value) < 1e-9 for k in UNSAFE if k != "TD_Pout"),
      (result, text))
check("S1-71 Update keeps the unsafe slider that has the user's keys, keys unchanged (hash), marked in the panel",
      face_sliders.prop_name("TD_Pout") in old_home and driven(OLD_FACE, "TD_Pout")
      and keyops.fingerprint(OLD, paths={pout_path}) == POUT_KEYS
      and [item.name for item in OLD.ky_face_items if item.unsafe] == ["TD_Pout"]
      and "kept because they have keys" in text, text)
check("S1-71 Update leaves every other slider curve and driver exactly as before (hash)",
      keyops.fingerprint(OLD, paths=lambda p: '["kyf_' in p and p != pout_path) == SAFE_KEYS
      and driver_state(OLD_FACE, SAFE) == SAFE_DRIVERS)
check("S1-71 after Update the panel no longer shows Update", not face_sliders.needs_update(OLD))
mouth_shapes.EXPRESSIONS = tuple((e[0], e[1], e[2], patched.get(e[0], e[3])) for e in lists)
try:
    old_palette = mouth_shapes.palette_for(face_sliders.names(OLD), character_profile.game_of(OLD))
finally:
    mouth_shapes.EXPRESSIONS = lists
check("S1-71 the mouth buttons do not use the kept TD_Pout slider, even first in line",
      "TD_Pout" in face_sliders.names(OLD) and "POUT" not in old_palette["expressions"],
      old_palette["expressions"])


# ---------------------------------------------------------------- 4. Clear Face Sliders asks first
class Manager:
    def __init__(self):
        self.asked = None

    def invoke_confirm(self, operator, event, **words):
        self.asked = words
        return {"RUNNING_MODAL"}


class Context:
    """bpy.context with a window manager that records the confirmation instead of showing it."""
    def __init__(self, manager):
        self.window_manager = manager

    def __getattr__(self, name):
        return getattr(bpy.context, name)


def ask_clear(rig):
    pick(rig)
    manager = Manager()
    executed = []
    stub = SimpleNamespace(execute=lambda context: executed.append(True) or {"FINISHED"})
    answer = face_sliders.KYOUSHVI_OT_FaceRemove.invoke(stub, Context(manager), None)
    return answer, manager.asked, bool(executed)


counted = slider_curve_keys(OLD)
answer, asked, executed = ask_clear(OLD)
check("S1-71 Clear Face Sliders asks first, with the key count of the curves themselves",
      answer == {"RUNNING_MODAL"} and not executed and asked is not None
      and ("%d face keys" % counted) in asked["message"] and "Old" in asked["message"], (counted, asked))
result, text = press("kyoushvi.face_remove")
check("S1-71 confirmed, Clear deletes exactly that many keys and says so; 0 slider keys left",
      result == {"FINISHED"} and slider_curve_keys(OLD) == 0 and ("%d keys deleted" % counted) in text
      and not any(k.startswith("kyf_") for k in face_sliders.owner(OLD).keys()), (counted, text))
answer, asked, executed = ask_clear(HERO)
check("S1-71 without keys and with every slider at 0, Clear runs at once (no question)",
      executed and asked is None, asked)
face_sliders.owner(WUWA_RIG)[face_sliders.prop_name("Blink")] = 0.5
answer, asked, executed = ask_clear(WUWA_RIG)
check("S1-71 a set expression without keys is also asked about",
      not executed and asked is not None and "1 slider not at 0" in asked["message"], asked)

# ---------------------------------------------------------------- 5. the harness characters (read-only)
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
MOUTH = re.compile(r"^jawOpen_|^TD_Pout$")


def flipped(obj, name):
    """Triangles the shape key moves whose normal turns over against the basis, at 1.0 (the mesh folds there)."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", tris)
    tris = tris.reshape(-1, 3)
    base = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.shape_keys.reference_key.data.foreach_get("co", base)
    shaped = np.empty_like(base)
    mesh.shape_keys.key_blocks[name].data.foreach_get("co", shaped)
    base, shaped = base.reshape(-1, 3), shaped.reshape(-1, 3)
    moved = np.linalg.norm(shaped - base, axis=1) > 1e-5

    def normals(co):
        return np.cross(co[tris[:, 1]] - co[tris[:, 0]], co[tris[:, 2]] - co[tris[:, 0]])

    before, after = normals(base), normals(shaped)
    hit = moved[tris].any(axis=1) & (np.linalg.norm(before, axis=1) > 1e-14)
    return int((hit & (np.einsum("ij,ij->i", before, after) < 0)).sum())


for name, relative in (("Nanally", "NEVERNESS_TO_EVERNESS/Nanally_result.blend"),
                       ("Mint", "runs2/NTE_MINT_SWIMSUIT/Mint_result.blend")):
    path = HARNESS / relative
    if os.environ.get("R71_SKIP_HARNESS") or not path.is_file():
        print("SKIP %s (R71_SKIP_HARNESS or no %s)" % (name, path))
        continue
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    rig = character.all_rigs(scene)[0]
    face_sliders.set_up(scene, rig)
    home = face_sliders.owner(rig)
    props = [key for key in home.keys() if key.startswith("kyf_")]
    bad = [p for p in props if p == "kyf_TD_Pout" or re.match(r"^kyf_jawOpen_.+_CLO$", p)]
    check("S1-71 %s: no kyf_TD_Pout and no kyf_jawOpen_*_CLO after Make Face Sliders" % name,
          not bad and len(props) == len(face_sliders.names(rig)) > 100, (bad, len(props)))
    meshes = [obj for obj in face_sliders.pm.character_meshes(scene, [rig]) if obj.data.shape_keys]
    face = max(meshes, key=lambda obj: len(obj.data.shape_keys.key_blocks))
    blocks = [block.name for block in face.data.shape_keys.key_blocks if MOUTH.search(block.name)]
    kept = {key: flipped(face, key) for key in blocks if key in face_sliders.names(rig)}
    left = {key: flipped(face, key) for key in blocks if key not in face_sliders.names(rig)}
    check("S1-71 %s: the left-out mouth keys fold the mesh far more than any kept one (median > 3x the worst kept)"
          % name, left and kept and statistics.median(left.values()) > 3 * max(kept.values()),
          ("kept worst %r" % (max(kept.items(), key=lambda item: item[1]),),
           "left median %.0f" % statistics.median(left.values()), sorted(left.items(), key=lambda i: i[1])[:3]))

failed = [name for name, ok in RESULTS if not ok]
print("S1-71 face safety: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
