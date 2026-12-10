# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-04 secondary parts of Magic: hair that already has its own spring layer (Make Spring, Q-12) is left out, and
the blink key is the character's semantic Blink control (Q-16), not the first name of an old list.

Spec: docs/kyoushvi/specs/Q-04.md (section "Hair & cloth and blinks").

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_04_secondary_blender.py

H1  Make Spring on the hair, then Magic (Hair & Cloth only): Magic bakes the clothes and leaves the hair out (the
    record and the Activity line say why), the hair's spring layer is untouched, Magic owns no hair key; Undo Magic
    leaves the layer as it was and takes out only Magic's clothes keys.
H2  Make Spring on hair and clothes, then Magic: Hair & Cloth is skipped with a reason that names the spring.
B1  A PMX face with both Eye_WinkB (smiling closed eyes) and Eye_Ha (the blink): Magic blinks with Eye_Ha.
B2  An ARKit-style face with eyeBlinkLeft and eyeBlinkRight: Magic keys both eyes, and taking the blinks out gives
    both sliders back exactly.
B3  Laevatain (PMX, harness, read-only, never saved): Magic's blinks (which set up the face sliders first) key Eye_Ha
    and no other slider. Skipped with R2_SKIP_HARNESS=1 or without the file.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import bpy

THIS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(THIS))
sys.path.insert(0, str(THIS / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q04_secondary_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
LAEVATAIN = Path(r"E:\Keshii\Dev\test-runs\runs2\AKE_LAEVATAIN_PMX\Laevatain_result.blend")

from qa import invariants  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail != "" else ""), flush=True)


invariants.enable_addon()
from setup_wizard.kyoushvi import face_sliders, keyops, magic, sway_spring  # noqa: E402

invariants.build_characters(WORK)
PATH30 = invariants.base_file(WORK, 30, seeded=True)


def only(scene, *parts):
    for part in magic.PARTS:
        setattr(scene, "ky_magic_" + part, part in parts)


def spring_layer_print(rig):
    """Fingerprint of every curve in the rig's spring layer ("" when there is none)."""
    animation = rig.animation_data
    track = animation.nla_tracks.get(sway_spring.LAYER_TRACK) if animation is not None else None
    if track is None:
        return ""
    texts = []
    for strip in track.strips:
        for layer in strip.action.layers:
            for action_strip in layer.strips:
                bag = action_strip.channelbag(strip.action_slot)
                for curve in (bag.fcurves if bag is not None else ()):
                    texts.append("%s[%d] %s" % (curve.data_path, curve.array_index, keyops.curve_fingerprint(curve)))
    return "\n".join(sorted(texts))


def magic_bones(rig):
    return {keyops.split_bone_path(item.data_path)[0] for item in keyops.owned(rig, magic.FEATURES["hair"])}


# ================================================================ H1: hair sprung, clothes free
ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 60
scene.ky_motion_target = "HAIR"
ok_s, text_s = invariants.press("kyoushvi.bake_spring")
layered = set(sway_spring.layer_bones(hero))
hair = {bone.name for chain in sway_spring.chains(hero, "HAIR") for bone in chain}
skirt = {bone.name for chain in sway_spring.chains(hero, "CLOTHES") for bone in chain}
before = spring_layer_print(hero)
only(scene, "hair")
ok_m, text_m = invariants.press("kyoushvi.magic")
record = json.loads(hero.get(magic._RECORD, "{}"))
entry = record.get("parts", {}).get("hair", {})
owned = magic_bones(hero)
check("H1 setup: Make Spring put the hair (not the clothes) in its spring layer",
      ok_s and hair and skirt and hair <= layered and not (skirt & layered), (text_s, sorted(layered)))
check("H1 Magic baked the clothes and left the sprung hair out (record: sprung HAIR)",
      ok_m and entry.get("sprung") == ["HAIR"] and owned and owned <= skirt and not (owned & hair),
      (text_m, entry.get("sprung"), sorted(owned)))
check("H1 ... and Activity says the hair has its own spring and was left out",
      "hair already has a spring of its own" in text_m, text_m)
check("H1 ... the hair's spring layer is exactly as Make Spring left it", before and spring_layer_print(hero) == before)
ok_u, text_u = invariants.press("kyoushvi.undo_magic")
check("H1 Undo Magic: the spring layer stays exactly, Magic's clothes keys are gone",
      ok_u and spring_layer_print(hero) == before and not keyops.owned(hero, magic.FEATURES["hair"]), text_u)

# ================================================================ H2: hair and clothes sprung
ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 60
scene.ky_motion_target = "BOTH"
ok_s, text_s = invariants.press("kyoushvi.bake_spring")
before = spring_layer_print(hero)
only(scene, "hair", "blinks")
ok_m, text_m = invariants.press("kyoushvi.magic")
record = json.loads(hero.get(magic._RECORD, "{}"))
why = record.get("skipped", {}).get("hair", "")
check("H2 hair and clothes both sprung: Magic skips Hair & Cloth and says they have a spring of their own",
      ok_s and ok_m and "hair" not in record.get("parts", {}) and "spring of its own" in why
      and "hair" in why and "clothes" in why and not keyops.owned(hero, magic.FEATURES["hair"])
      and spring_layer_print(hero) == before, (text_m, why))


# ================================================================ B: the blink key
def face_rig(name, keys, game=""):
    for obj in list(bpy.data.objects):
        if obj.name.startswith(name):
            bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(rig)
    if game:
        rig["gacha_game"] = game
    mesh = bpy.data.meshes.new(name + "Face")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    face = bpy.data.objects.new(name + "Face", mesh)
    bpy.context.scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    face.shape_key_add(name="Basis")
    for index, key_name in enumerate(keys):
        block = face.shape_key_add(name=key_name, from_mix=False)
        block.data[0].co.x += 1.0 + index
        block.value = 0.0
    bpy.context.view_layer.update()
    face_sliders.set_up(bpy.context.scene, rig)
    return rig


bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
pmx = face_rig("PmxBlink", ["Eye_WinkB", "Eye_Ha", "Mouth_A01", "Eye_WinkB_L", "Eye_WinkB_R"])
check("B1 PMX face: Magic blinks with Eye_Ha (the blink), not Eye_WinkB (smiling closed eyes)",
      magic.blink_keys(pmx) == ("Eye_Ha",) and magic.blink_key(pmx) == "Eye_Ha",
      (magic.blink_keys(pmx), face_sliders.names(pmx)))

arkit = face_rig("ArkitBlink", ["eyeBlinkLeft", "eyeBlinkRight", "jawOpen"])
holder = face_sliders.owner(arkit)
props = [face_sliders.prop_name(name) for name in ("eyeBlinkLeft", "eyeBlinkRight")]
for prop in props:
    holder[prop] = 0.0
start_values = [float(holder[prop]) for prop in props]
entry = {}
count, why = magic._blinks_make(scene, arkit, 1, 300, 1.0, entry)
curves = {prop: keyops.find_fcurve(arkit, face_sliders.slider_path(arkit, prop), 0) for prop in props}
keyed = {prop: len(curve.keyframe_points) if curve is not None else 0 for prop, curve in curves.items()}
same = curves[props[0]] is not None and curves[props[1]] is not None and [
    tuple(p.co) for p in curves[props[0]].keyframe_points] == [tuple(p.co) for p in curves[props[1]].keyframe_points]
check("B2 ARKit face: Magic keys both eyeBlinkLeft and eyeBlinkRight, on the same frames",
      magic.blink_keys(arkit) == ("eyeBlinkLeft", "eyeBlinkRight") and count >= 2 and not why and same
      and all(keyed[prop] == 4 * count for prop in props), (magic.blink_keys(arkit), count, why, keyed))
magic._blinks_remove(bpy.context, arkit, entry)
left = [keyops.find_fcurve(arkit, face_sliders.slider_path(arkit, prop), 0) for prop in props]
check("B2 ... taking the blinks out leaves no blink key and both sliders as they were",
      all(curve is None or not len(curve.keyframe_points) for curve in left)
      and [float(holder[prop]) for prop in props] == start_values and not keyops.owned(arkit, magic.FEATURES["blinks"]),
      [float(holder[prop]) for prop in props])

# ================================================================ B3: Laevatain (harness)
if os.environ.get("R2_SKIP_HARNESS") == "1" or not LAEVATAIN.exists():
    print("SKIP B3 Laevatain harness file (R2_SKIP_HARNESS=1 or missing)", flush=True)
else:
    bpy.ops.wm.open_mainfile(filepath=str(LAEVATAIN), load_ui=False)   # read-only: never saved
    from setup_wizard.kyoushvi import character  # noqa: E402
    rig = character.current(bpy.context)
    # The harness file has no face sliders yet: Magic's blinks set them up first (_blinks_make), so the blink key
    # is checked on what Magic really keys, not on blink_keys() before that set-up (it is () there).
    scene = bpy.context.scene
    end = 1 + int(round(6.0 * scene.render.fps / scene.render.fps_base))
    entry = {}
    count, why = magic._blinks_make(scene, rig, 1, end, 1.0, entry) if rig is not None else (0, "no character")
    names = face_sliders.names(rig) if rig is not None else []
    keyed = []
    for name in names:
        curve = keyops.find_fcurve(rig, face_sliders.slider_path(rig, face_sliders.prop_name(name)), 0)
        if curve is not None and len(curve.keyframe_points):
            keyed.append(name)
    check("B3 Laevatain (PMX): Magic's blinks key Eye_Ha and only Eye_Ha%s" % (" (Eye_WinkB is there too)"
                                                                            if "Eye_WinkB" in names else ""),
          rig is not None and count >= 1 and not why and sorted(keyed) == ["Eye_Ha"]
          and magic.blink_keys(rig) == ("Eye_Ha",), (count, why, keyed, magic.blink_keys(rig) if rig else None))

failed = [name for name, ok in RESULTS if not ok]
print("Q-04 secondary: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
sys.exit(1 if failed else 0)
