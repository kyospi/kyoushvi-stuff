# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-05: every character keeps its own panel settings, and older files are upgraded when they open.

Synthetic rigs only (no game assets). Spec: docs/kyoushvi/specs/S1-05.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/s1_05_rig_settings_blender.py

A: two characters in one scene. Real Make Walk on each with other settings; picking one shows its own values and
   no Update lights that nothing earned; a panel change is stored at once; loading a character never runs a
   property's own update (no side effects on the other character); get/set/view; the active object and a deleted
   rig.
B: an old file built here, with three characters in the layouts of v0.6, v0.7.5 and v0.7.8 (sliders on the rig
   object, a Magic backup and an unassigned take whose slider curves point at the object, an old chest tag, a
   vocal strip from before strips were tracked, results recorded with settings, a pending change in the panel).
   Opening it upgrades it: 0 broken paths in every action, the same keys, the drivers still drive, no Update
   button, one Activity line; opening it again changes nothing.
C: a broken upgrade step is logged and the rest still runs; disable/enable keeps every character's values.
"""
import json
import math
import os
import struct
import sys
import tempfile
import time
import wave
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
WORK = Path(tempfile.mkdtemp(prefix="s1_05_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))   # never the user's own log files
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:600] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard import kyoushvi  # noqa: E402
from setup_wizard.kyoushvi import (activity, character, face_sliders, hand_sliders, keyops, lipsync,  # noqa: E402
                                   magic, migrate, results, rig_settings, walk_generator, chest_bounce)

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1]
      == Path(__file__).resolve().parents[2], setup_wizard.__file__)
check("S0 every part loaded", kyoushvi.failed_parts() == [], kyoushvi.failed_parts())


def scene():
    return bpy.context.scene


def view_layer():
    return bpy.context.view_layer


def wipe():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)
    view_layer().update()


wipe()
scene().render.fps, scene().render.fps_base = 30, 1.0
scene().frame_start, scene().frame_end, scene().frame_current = 1, 120, 1

LAYOUT = {"root": ((0, 0, 0), (0, 0.3, 0), None), "torso": ((0, 0, 1.0), (0, 0.2, 1.0), "root"),
          "upper_arm_parent.L": ((0.2, 0, 1.4), (0.2, 0, 1.5), "torso"),
          "upper_arm_parent.R": ((-0.2, 0, 1.4), (-0.2, 0, 1.5), "torso"),
          "upper_arm_fk.L": ((0.2, 0, 1.4), (0.5, 0.05, 1.1), "torso"),
          "upper_arm_fk.R": ((-0.2, 0, 1.4), (-0.5, 0.05, 1.1), "torso"),
          "foot_ik.L": ((0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
          "foot_ik.R": ((-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
          "head": ((0, 0, 1.6), (0, 0, 1.8), "torso")}
EXTRA = {"hand_fk.L": ((0.5, 0.05, 1.1), (0.55, 0.05, 1.0), "torso"),
         "hand_fk.R": ((-0.5, 0.05, 1.1), (-0.55, 0.05, 1.0), "torso"),
         "breast.L": ((0.08, -0.1, 1.3), (0.08, -0.2, 1.3), "torso"),
         "breast.R": ((-0.08, -0.1, 1.3), (-0.08, -0.2, 1.3), "torso"),
         "drv_probe": ((0, 0.3, 1.0), (0, 0.4, 1.0), "torso")}


def make_rig(name, extra=False):
    """A minimal Rigify-like rig a walk can be written on; `extra` adds hands, chest and a driven probe bone."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene().collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = name
    for obj in scene().objects:
        obj.select_set(False)
    view_layer().objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    layout = dict(LAYOUT, **(EXTRA if extra else {}))
    for bone_name, (head, tail, parent) in layout.items():
        bone = bones.new(bone_name)
        bone.head, bone.tail = head, tail
        bone.parent = bones[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    for side in ("L", "R"):
        parent = rig.pose.bones["upper_arm_parent." + side]
        parent["IK_FK"] = 0.0
        parent.id_properties_ui("IK_FK").update(min=0.0, max=1.0, description="IK/FK switch")
    return rig


def pick(rig):
    reason = character.pick(bpy.context, rig)
    if reason:
        raise RuntimeError("could not pick %s: %s" % (rig.name, reason))


def make_walk():
    return bpy.ops.kyoushvi.make_walk_cycle()


def close(a, b, tolerance=1e-5):
    return abs(float(a) - float(b)) <= tolerance


# ============================================================== A: two characters, each with its own settings
hooked = [spec.name for spec in rig_settings.proxies() if hasattr(bpy.types.Scene, spec.name)]
check("A0 every per-character setting of the panel is a wrapped proxy, and so is the picker",
      len(hooked) >= 40 and all(rig_settings.is_hooked(name) for name in hooked)
      and rig_settings.is_hooked(character.CHARACTER_PROP),
      [name for name in hooked if not rig_settings.is_hooked(name)])

hero, twin = make_rig("Hero"), make_rig("Twin")
pick(hero)
check("A1 picking shows that character in the panel", rig_settings.shown(scene()) == hero, rig_settings.shown(scene()))
scene().ky_walk_style = "HAPPY"            # its update writes the style's sliders
scene().ky_walk_stride = 0.55
scene().ky_magic_strength = 0.6
check("A1 a panel change is stored on the shown character at once",
      rig_settings.values(hero).get("walk_style") == "HAPPY" and close(rig_settings.values(hero)["walk_stride"], 0.55)
      and close(rig_settings.get(hero, "magic_strength"), 0.6), rig_settings.values(hero))
happy = dict(walk_generator.STYLES["HAPPY"])
check("A1 the style's own update still wrote its sliders", close(scene().ky_walk_bounce, happy["bounce"])
      and close(rig_settings.values(hero)["walk_bounce"], happy["bounce"]), scene().ky_walk_bounce)
scene().frame_current = 1
result = make_walk()
hero_made = (results.record(hero, results.WALK) or {}).get("settings") or {}
check("A2 Make Walk on Hero records Hero's settings", result == {"FINISHED"} and hero_made.get("style") == "HAPPY"
      and close(hero_made.get("stride", 0), 0.55, 1e-4), (result, hero_made))
hero_keys = keyops.fingerprint(hero)

third = make_rig("Third")   # made while Hero is picked: the panel stays on Hero
check("A3 a new character does not take the panel from the picked one", rig_settings.shown(scene()) == hero
      and not rig_settings.values(third))
pick(third)
check("A3 a character with nothing stored keeps what the panel showed (as before S1-05)",
      scene().ky_walk_style == "HAPPY" and close(scene().ky_walk_stride, 0.55), scene().ky_walk_style)
check("A3 ... and stores it as its own from then on", rig_settings.values(third).get("walk_style") == "HAPPY")
bpy.data.objects.remove(third, do_unlink=True)
pick(twin)
check("A3 Twin, shown once when it was made (panel at its defaults), shows its own values",
      scene().ky_walk_style == "CASUAL"
      and close(scene().ky_walk_stride, bpy.types.Scene.bl_rna.properties["ky_walk_stride"].default),
      (scene().ky_walk_style, scene().ky_walk_stride))
scene().ky_walk_style = "CASUAL"
scene().ky_walk_stride = 0.35
scene().ky_magic_strength = 0.9
check("A3 changing the panel on Twin leaves Hero's stored values alone",
      rig_settings.values(hero)["walk_style"] == "HAPPY" and close(rig_settings.values(hero)["walk_stride"], 0.55)
      and close(rig_settings.values(hero)["magic_strength"], 0.6), rig_settings.values(hero))
result = make_walk()
twin_made = (results.record(twin, results.WALK) or {}).get("settings") or {}
check("A4 Make on Twin records Twin's settings, not Hero's", result == {"FINISHED"} and twin_made.get("style") == "CASUAL"
      and close(twin_made.get("stride", 0), 0.35, 1e-4), twin_made)

pick(hero)
check("A5 picking Hero shows Hero's values (style row and sliders)",
      scene().ky_walk_style == "HAPPY" and close(scene().ky_walk_stride, 0.55) and close(scene().ky_magic_strength, 0.6)
      and close(scene().ky_walk_bounce, happy["bounce"]),
      (scene().ky_walk_style, scene().ky_walk_stride, scene().ky_magic_strength))
check("A5 ... and no Update lights on Hero or on Twin", not results.changed(scene(), hero, results.WALK)
      and not results.changed(scene(), twin, results.WALK))
pick(twin)
check("A6 picking Twin shows Twin's values, no Update", scene().ky_walk_style == "CASUAL"
      and close(scene().ky_walk_stride, 0.35) and close(scene().ky_magic_strength, 0.9)
      and not results.changed(scene(), twin, results.WALK) and not results.changed(scene(), hero, results.WALK))
for _round in range(3):
    pick(hero)
    pick(twin)
check("A6 picking back and forth changes no key of Hero", keyops.fingerprint(hero) == hero_keys)

scene().ky_walk_stride = 0.4
check("A7 a real change on Twin lights Twin's Update only", results.changed(scene(), twin, results.WALK)
      and not results.changed(scene(), hero, results.WALK) and close(rig_settings.get(twin, "walk_stride"), 0.4))
scene().ky_walk_stride = 0.35
check("A7 ... and setting it back puts it out", not results.changed(scene(), twin, results.WALK))

# A duet's vocals (RELIABILITY-06): each character remembers its own file
for rig, path in ((hero, "//a_vocal.wav"), (twin, "//b_vocal.wav")):
    pick(rig)
    scene().ky_lipsync_path = path
    rig[lipsync._RECORD] = json.dumps({"start": 1, "end": 10, "props": [], "curves": []})
    results.made(bpy.context, results.LIPSYNC)
pick(hero)
check("A8 duet: picking A shows A's vocal and A's Lipsync is not lit",
      scene().ky_lipsync_path == "//a_vocal.wav" and not results.changed(scene(), hero, results.LIPSYNC)
      and not results.changed(scene(), twin, results.LIPSYNC), scene().ky_lipsync_path)

# Loading a character never runs a property's own update (S1-31's Strength would re-solve every chest)
calls = []
rig_settings.scene_property("ky_s105_probe", bpy.props.FloatProperty(
    default=0.0, update=lambda owner, _context: calls.append(round(owner.ky_s105_probe, 3))), "test")
scene().ky_s105_probe = 1.0
pick(twin)
scene().ky_s105_probe = 2.0
pick(hero)
check("A9 loading a value does not run the property's update", close(scene().ky_s105_probe, 1.0) and calls == [1.0, 2.0],
      calls)
rig_settings.proxy("ky_s105_probe", "test", load_update=True)
pick(twin)
check("A9 ... unless the proxy asks for it (load_update, like the walk style)", close(scene().ky_s105_probe, 2.0)
      and calls == [1.0, 2.0, 2.0], calls)
rig_settings.drop("ky_s105_probe")
del bpy.types.Scene.ky_s105_probe
with rig_settings.paused():
    scene().ky_walk_stride = 0.31
check("A9 paused(): a panel change is not stored", close(rig_settings.values(twin)["walk_stride"], 0.35))
scene().ky_walk_stride = 0.35

# get / set / view
cycles = rig_settings.get(hero, "walk_cycles")
rig_settings.set(hero, "walk_cycles", cycles + 3)
check("A10 set() on a character the panel does not show leaves the panel alone",
      scene().ky_walk_cycles == rig_settings.get(twin, "walk_cycles") and rig_settings.get(hero, "walk_cycles") == cycles + 3)
check("A10 view() reads Hero's values while the panel shows Twin; other attributes are the scene's",
      rig_settings.view(scene(), hero).ky_walk_style == "HAPPY"
      and rig_settings.view(scene(), hero).ky_walk_cycles == cycles + 3
      and rig_settings.view(scene(), hero).frame_end == scene().frame_end)
check("A10 results reads a character's own values: Hero's changed cycles light Hero's Update, not Twin's",
      results.changed(scene(), hero, results.WALK) and not results.changed(scene(), twin, results.WALK))
pick(hero)
rig_settings.set(hero, "walk_cycles", cycles)
check("A10 set() on the shown character shows it in the panel", scene().ky_walk_cycles == cycles
      and not results.changed(scene(), hero, results.WALK))
try:
    rig_settings.set(hero, "walk_note", {"not": "storable"})
    refused = False
except ValueError:
    refused = True
check("A10 a value that cannot be stored is refused", refused)

# The panel follows the character the buttons work on, also without the picker
scene().ky_character = None
for obj in scene().objects:
    obj.select_set(False)
view_layer().objects.active = twin
twin.select_set(True)
view_layer().update()
check("A11 without a pick, the active character is shown (depsgraph update)", rig_settings.shown(scene()) == twin
      and scene().ky_walk_style == "CASUAL", (rig_settings.shown(scene()), scene().ky_walk_style))
scene().ky_character = hero   # what selecting the rig in the viewport does (animate_ui, through the message bus)
check("A11 setting the picked character directly shows it too", rig_settings.shown(scene()) == hero
      and scene().ky_walk_style == "HAPPY" and not results.changed(scene(), hero, results.WALK))
temp = make_rig("Temp")
pick(temp)
scene().ky_walk_stride = 0.77
lines = len(activity.history())
bpy.data.objects.remove(temp, do_unlink=True)
pick(hero)
check("A12 a deleted character: the panel moves on, no error", rig_settings.shown(scene()) == hero
      and close(scene().ky_walk_stride, 0.55)
      and not [r for r in activity.history()[lines:] if r["level"] in (activity.ERROR, activity.WARNING)])
character.set_memo(False)
began = time.perf_counter()
for _turn in range(500):
    rig_settings.sync(scene())
per_call = (time.perf_counter() - began) / 500 * 1000.0
character.set_memo(None)
check("A13 sync() when nothing changed costs under 1 ms (it runs on every depsgraph update)", per_call < 1.0,
      "%.3f ms" % per_call)


# ============================================================== B: an old file, upgraded when it opens
def write_wav(path, seconds=0.5, rate=22050):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        frames = b"".join(struct.pack("<h", int(8000 * math.sin(i * 0.05))) for i in range(int(seconds * rate)))
        handle.writeframes(frames)
    return str(path)


def key_list(curve):
    return [(round(p.co.x, 4), round(p.co.y, 5)) for p in curve.keyframe_points]


def bags(action):
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                yield bag


def target_of(bag):
    slot = bag.slot
    if slot is None or not slot.identifier.startswith("OB"):
        return None
    return bpy.data.objects.get(slot.identifier[2:])


def all_broken():
    """Curves of every action in the file that do not resolve on the object their slot is named after."""
    broken = []
    for action in bpy.data.actions:
        for bag in bags(action):
            target = target_of(bag)
            for curve in (bag.fcurves if target is not None else ()):
                try:
                    target.path_resolve(curve.data_path)
                except ValueError:
                    broken.append("%s: %s" % (action.name, curve.data_path))
    return broken


def slider_of(path):
    """'kyf_smile' for ["kyf_smile"] and pose.bones["head"]["kyf_smile"], else None."""
    marker = path.rfind('["ky')
    if marker < 0 or not path.endswith('"]'):
        return None
    name = path[marker + 2:-2]
    return name if name.startswith(("kyf_", "kyh_")) else None


def slider_keys():
    """{(action, slider): keys} wherever the slider's curve points."""
    found = {}
    for action in bpy.data.actions:
        for bag in bags(action):
            for curve in bag.fcurves:
                prop = slider_of(curve.data_path)
                if prop:
                    found[(action.name, prop)] = key_list(curve)
    return found


def foreign_hashes():
    """{(action, path, index): fingerprint} of every curve that is not a slider's: the upgrade must not touch them."""
    found = {}
    for action in bpy.data.actions:
        for bag in bags(action):
            for curve in bag.fcurves:
                if not slider_of(curve.data_path):
                    found[(action.name, curve.data_path, curve.array_index)] = keyops.curve_fingerprint(curve)
    return found


def key_slider(owner, prop, points, rig=None):
    for frame, value in points:
        owner[prop] = value
        (rig or owner).keyframe_insert(slider_path(owner, prop, rig), frame=frame)


def slider_path(owner, prop, rig):
    if rig is None or owner == rig:
        return '["%s"]' % prop
    return 'pose.bones["%s"]["%s"]' % (owner.name, prop)


def ui(owner, prop, description):
    owner.id_properties_ui(prop).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, default=0.0,
                                        description=description)


def face_mesh(rig, path):
    """A mesh whose 'smile' shape key is driven by the rig's smile slider at `path`."""
    mesh = bpy.data.meshes.new(rig.name + " Body")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    obj = bpy.data.objects.new(rig.name + " Body", mesh)
    scene().collection.objects.link(obj)
    obj.shape_key_add(name="Basis")
    smile = obj.shape_key_add(name="smile")
    smile.value = 0.0
    driver = smile.driver_add("value").driver
    driver.type = "SCRIPTED"
    variable = driver.variables.new()
    variable.name = "s"
    variable.targets[0].id = rig
    variable.targets[0].data_path = path
    driver.expression = "s"
    return obj


def probe_driver(rig, path):
    rig.pose.bones["drv_probe"].rotation_mode = "XYZ"
    curve = rig.pose.bones["drv_probe"].driver_add("rotation_euler", 0)
    curve.driver.type = "SCRIPTED"
    variable = curve.driver.variables.new()
    variable.name = "f"
    variable.targets[0].id = rig
    variable.targets[0].data_path = path
    curve.driver.expression = "f"


def key_transforms(rig):
    for frame, z in ((1, 0.0), (30, 0.05), (60, 0.0)):
        rig.pose.bones["torso"].location = (0.0, 0.0, z)
        rig.pose.bones["torso"].keyframe_insert("location", frame=frame)


def key_chest(rig, frames=(10, 25, 40)):
    for bone in chest_bounce.chest_bones(rig):
        bone.rotation_mode = "QUATERNION"
        for frame in frames:
            bone.rotation_quaternion = (1.0, 0.02 * (frame % 7), 0.0, 0.0)
            bone.keyframe_insert("rotation_quaternion", frame=frame)


def made_record(rig, feature):
    """What the panel's settings would record now (rig_settings.paused: nothing is stored)."""
    results.remember(rig, feature, {"settings": results.settings(scene(), rig, feature), "start": 1, "end": 60})


def magic_backup(rig):
    action = rig.animation_data.action
    backup = action.copy()
    backup.name = "Animate Magic backup " + rig.name
    backup.use_fake_user = True
    rig[magic._RECORD] = json.dumps({"backup": backup.name, "action": action.name, "blend": "REPLACE",
                                     "start": 1, "end": 60})
    return backup


wipe()
scene().ky_character = None
scene().sequence_editor_clear() if scene().sequence_editor else None
vocal_a = write_wav(WORK / "vocal.wav")
vocal_b = write_wav(WORK / "duet_b.wav")
FIXTURE = WORK / "s1_05_old_layouts.blend"
with rig_settings.paused():
    scene().property_unset(rig_settings.SHOWN_PROP)
    # ---- v0.6: face sliders on the rig object, an old chest tag, a vocal strip from before tracking, no records
    era06 = make_rig("Era06", extra=True)
    for prop in ("kyf_smile", "kyf_blink"):
        era06[prop] = 0.0
        ui(era06, prop, "Face expression '%s'" % prop[4:])
    key_slider(era06, "kyf_smile", ((1, 0.0), (20, 0.8), (40, 0.1)))
    key_slider(era06, "kyf_blink", ((10, 0.0), (12, 1.0), (14, 0.0)))
    era06[face_sliders._NAMES] = json.dumps(["smile", "blink"])
    face_mesh(era06, '["kyf_smile"]')
    key_transforms(era06)
    key_chest(era06)
    for bone in chest_bounce.chest_bones(era06):
        bone[chest_bounce._TAG] = True
    era06[lipsync._RECORD] = json.dumps({"start": 5, "end": 50, "props": ["kyf_smile"], "curves": []})
    editor = scene().sequence_editor_create()
    editor.strips.new_sound("vocal", vocal_a, 3, 5)
    # ---- v0.7.5: face and hand sliders on the object (hands version 2), results with settings, a Magic backup
    era075 = make_rig("Era075", extra=True)
    for prop in ("kyf_smile", "kyh_fist_L", "kyh_fist_R"):
        era075[prop] = 0.0
        ui(era075, prop, "slider " + prop)
    key_slider(era075, "kyf_smile", ((1, 0.0), (15, 0.6), (45, 0.2)))
    key_slider(era075, "kyh_fist_L", ((1, 0.0), (30, 1.0)))
    era075[face_sliders._NAMES] = json.dumps(["smile"])
    era075[hand_sliders._RECORD] = "{}"
    era075[hand_sliders._VERSION] = 2
    probe_driver(era075, '["kyh_fist_L"]')
    key_transforms(era075)
    key_chest(era075, (5, 50))
    for bone in chest_bounce.chest_bones(era075):
        bone[chest_bounce._TAG] = json.dumps([[5.0, 50.0]])   # ranges already known: must stay as they are
    scene().ky_walk_style = "HAPPY"
    scene().ky_walk_stride = 0.5
    scene().ky_magic_strength = 0.7
    scene().ky_lipsync_path = vocal_b
    era075[walk_generator._TAG_START], era075[walk_generator._TAG_END] = 1, 60
    made_record(era075, results.WALK)
    era075_backup = magic_backup(era075)
    made_record(era075, results.MAGIC)
    era075[lipsync._RECORD] = json.dumps({"start": 60, "end": 90, "props": ["kyf_smile"], "curves": []})
    made_record(era075, results.LIPSYNC)
    editor.strips.new_sound("duet_b", vocal_b, 4, 60)
    # ---- v0.7.8: sliders on bones, but the Magic backup and an older take still point at the object
    era078 = make_rig("Era078", extra=True)
    head, hand = era078.pose.bones["head"], era078.pose.bones["hand_fk.L"]
    head["kyf_smile"] = 0.0
    ui(head, "kyf_smile", "Face expression 'smile'")
    hand["kyh_fist_L"] = 0.0
    ui(hand, "kyh_fist_L", "fist")
    key_slider(head, "kyf_smile", ((1, 0.0), (25, 0.9), (50, 0.0)), rig=era078)
    key_slider(hand, "kyh_fist_L", ((1, 0.0), (20, 0.5)), rig=era078)
    era078[face_sliders._NAMES] = json.dumps(["smile"])
    era078[hand_sliders._RECORD] = "{}"
    era078[hand_sliders._VERSION] = 3
    key_transforms(era078)
    key_chest(era078, (8, 30))
    for bone in chest_bounce.chest_bones(era078):
        bone[chest_bounce._TAG] = json.dumps([[8.0, 30.0]])
    scene().ky_walk_style = "CASUAL"
    scene().ky_walk_stride = 0.35
    scene().ky_magic_strength = 0.4
    era078[walk_generator._TAG_START], era078[walk_generator._TAG_END] = 1, 60
    made_record(era078, results.WALK)
    era078_backup = magic_backup(era078)
    made_record(era078, results.MAGIC)
    for bag in bags(era078_backup):   # made before Update Face Sliders moved the keys: object paths
        for curve in bag.fcurves:
            prop = slider_of(curve.data_path)
            if prop:
                curve.data_path = '["%s"]' % prop
        slot = bag.slot
    ledger = {"schema": keyops.SCHEMA, "slots": {str(slot.handle): {"slot": slot.identifier, "curves": [
        {"path": '["kyf_smile"]', "index": 0, "owners": {"lipsync": {
            "runs": [[1.0, 50.0, 49.0]], "created": True, "displaced": []}}}]}}}
    era078_backup[keyops.LEDGER_KEY] = json.dumps(ledger)
    take = bpy.data.actions.new("Era078 old take")
    take.use_fake_user = True
    take_slot = take.slots.new(id_type="OBJECT", name="Era078")
    take_bag = take.layers.new("Layer").strips.new(type="KEYFRAME").channelbags.new(take_slot)
    take_curve = take_bag.fcurves.new('["kyf_smile"]', index=0)
    for frame, value in ((1, 0.0), (10, 0.4)):
        take_curve.keyframe_points.insert(frame, value)
    # ---- the panel: Era075 is picked, with a change not made yet (a lit Update that the user earned)
    scene().ky_character = era075
    scene().ky_walk_style = "HAPPY"
    scene().ky_walk_stride = 0.52
    scene().ky_magic_strength = 0.7
    scene().ky_lipsync_path = vocal_b
    for rig in (era06, era075, era078):
        rig.property_unset(rig_settings.GROUP)
    scene().property_unset(rig_settings.SHOWN_PROP)
    view_layer().update()
    before = {
        "broken": all_broken(), "sliders": slider_keys(), "foreign": foreign_hashes(),
        "panel": {spec.name: rig_settings._plain(getattr(scene(), spec.name)) for spec in rig_settings.proxies()},
        "needs": {rig.name: (face_sliders.needs_update(rig), hand_sliders.needs_update(rig))
                  for rig in (era06, era075, era078)},
        "chest": {rig.name: results.chest_span(rig) for rig in (era06, era075, era078)},
        "strips": sorted(strip.name for strip in lipsync.sound_strips(scene())),
        "changed": results.changed(scene(), era075, results.WALK),
        "schema": [rig_settings.schema(rig) for rig in (era06, era075, era078)],
    }
    scene().frame_set(20)
    smile_before = bpy.data.objects["Era06 Body"].data.shape_keys.evaluated_get(
        bpy.context.evaluated_depsgraph_get()).key_blocks["smile"].value
    scene().frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(FIXTURE), copy=True, check_existing=False)

check("B0 the old layouts are what the test means: broken slider paths in Era078's backup and take",
      sorted(before["broken"]) == ["Animate Magic backup Era078: [\"kyf_smile\"]",
                                   "Animate Magic backup Era078: [\"kyh_fist_L\"]",
                                   "Era078 old take: [\"kyf_smile\"]"], before["broken"])
check("B0 ... Update buttons on the v0.6 and v0.7.5 characters, none stored, schema 0",
      before["needs"] == {"Era06": (True, False), "Era075": (True, True), "Era078": (False, False)}
      and before["schema"] == [0, 0, 0], before["needs"])
check("B0 ... the pending change lights Era075's Update in the old file too", before["changed"])
check("B0 ... a face slider drives its shape key", close(smile_before, 0.8, 1e-4), smile_before)

opened_at = len(activity.history())
began = time.perf_counter()
bpy.ops.wm.open_mainfile(filepath=str(FIXTURE))
open_seconds = time.perf_counter() - began
era06, era075, era078 = (bpy.data.objects[name] for name in ("Era06", "Era075", "Era078"))
rigs = (era06, era075, era078)
since = activity.history()[opened_at:]
upgraded = [r for r in since if r["text"].startswith("Upgraded this file")]
check("B1 one Activity line says what the upgrade did", len(upgraded) == 1 and upgraded[0]["level"] == activity.INFO
      and all(word in upgraded[0]["text"] for word in ("5 sliders moved", "5 slider key paths", "2 chest bakes",
                                                       "2 vocal strips", "2 characters keep their own settings")),
      [r["text"] for r in since])
check("B1 ... and no warning or error", not [r for r in since if r["level"] in (activity.WARNING, activity.ERROR)],
      [r["text"] for r in since if r["level"] in (activity.WARNING, activity.ERROR)])
check("B2 0 broken paths in every action of the file (Magic backups and the unassigned take included)",
      all_broken() == [] and all(migrate.broken_paths(rig) == [] for rig in rigs), all_broken())
after_sliders = slider_keys()
check("B3 every slider key is kept, now on the bone's path", after_sliders == before["sliders"],
      sorted(key for key in set(before["sliders"]) | set(after_sliders)
             if before["sliders"].get(key) != after_sliders.get(key))[:6])
check("B3 ... the sliders live on their bones with their values and settings",
      "kyf_smile" not in era06.keys() and "kyf_smile" in era06.pose.bones["head"].keys()
      and "kyh_fist_L" in era075.pose.bones["hand_fk.L"].keys() and "kyh_fist_R" in era075.pose.bones["hand_fk.R"].keys()
      and era06.pose.bones["head"].id_properties_ui("kyf_smile").as_dict().get("description") == "Face expression 'smile'")
check("B4 no Update button is left: face and hand sliders are up to date",
      not any(face_sliders.needs_update(rig) or hand_sliders.needs_update(rig) for rig in rigs)
      and era075[hand_sliders._VERSION] == 3)
depsgraph = bpy.context.evaluated_depsgraph_get()
scene().frame_set(20)
smile_after = bpy.data.objects["Era06 Body"].data.shape_keys.evaluated_get(depsgraph).key_blocks["smile"].value
scene().frame_set(30)
fist_after = era075.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones["drv_probe"].rotation_euler[0]
scene().frame_set(1)
check("B4 ... and the drivers still drive: smile shape key 0.8 at frame 20, fist probe 1.0 at frame 30",
      close(smile_after, 0.8, 1e-4) and close(fist_after, 1.0, 1e-4), (smile_after, fist_after))
check("B5 no curve that is not a slider's changed in any action", foreign_hashes() == before["foreign"])
check("B6 the old chest tag now holds its keys' frame range; the chest span is the same",
      chest_bounce._baked_ranges(era06.pose.bones["breast.L"]) == [[10.0, 40.0]]
      and chest_bounce._baked_ranges(era075.pose.bones["breast.L"]) == [[5.0, 50.0]]
      and {rig.name: results.chest_span(rig) for rig in rigs} == before["chest"],
      {rig.name: results.chest_span(rig) for rig in rigs})
tracked = json.loads(scene().get(lipsync._STRIPS, "[]"))
check("B7 the vocal from before tracking is tracked now; the strips lipsync sees are the same",
      "vocal" in tracked and sorted(strip.name for strip in lipsync.sound_strips(scene())) == before["strips"],
      (tracked, before["strips"]))
check("B7 ... and each character's lipsync record notes its own strips",
      json.loads(era06[lipsync._RECORD]).get("strips") == ["vocal"]
      and json.loads(era075[lipsync._RECORD]).get("strips") == ["duet_b"],
      (era06[lipsync._RECORD], era075[lipsync._RECORD]))
panel = {spec.name: rig_settings._plain(getattr(scene(), spec.name)) for spec in rig_settings.proxies()}
check("B8 the picked character keeps what the panel showed, pending change and lit Update included",
      panel == before["panel"] and rig_settings.shown(scene()) == era075
      and results.changed(scene(), era075, results.WALK)
      and close(rig_settings.values(era075)["walk_stride"], 0.52),
      sorted(k for k in panel if panel[k] != before["panel"].get(k)))
check("B8 the other character got the settings its results were made with",
      rig_settings.values(era078).get("walk_style") == "CASUAL" and close(rig_settings.values(era078)["walk_stride"], 0.35)
      and close(rig_settings.values(era078)["magic_strength"], 0.4), rig_settings.values(era078))
check("B8 every character has data version %d" % rig_settings.SCHEMA,
      [rig_settings.schema(rig) for rig in rigs] == [rig_settings.SCHEMA] * 3)
pick(era078)
check("B9 picking Era078 shows its own settings and lights no Update (it would have before S1-05)",
      scene().ky_walk_style == "CASUAL" and close(scene().ky_walk_stride, 0.35)
      and not results.changed(scene(), era078, results.WALK) and not results.changed(scene(), era078, results.MAGIC))
pick(era06)
check("B9 picking Era06 (nothing recorded) lights nothing",
      not any(results.changed(scene(), era06, feature) for feature in results.MAKERS.values()))
pick(era075)
check("B9 back on Era075: its pending change is still there", close(scene().ky_walk_stride, 0.52)
      and results.changed(scene(), era075, results.WALK) and not results.changed(scene(), era075, results.MAGIC))

magic.undo_magic(bpy.context, era078)
curves = {curve.data_path: key_list(curve) for curve in era078.animation_data.action.layers[0].strips[0]
          .channelbag(era078.animation_data.action_slot).fcurves}
owned = keyops.owned(era078, "lipsync")
check("B10 Undo Magic brings back a backup whose slider keys point at the bones",
      migrate.broken_paths(era078) == [] and curves.get('pose.bones["head"]["kyf_smile"]') == [
          (1.0, 0.0), (25.0, 0.9), (50.0, 0.0)], sorted(curves))
check("B10 ... and the key ledger followed the curve to its new path",
      [(o.data_path, o.first, o.last) for o in owned] == [('pose.bones["head"]["kyf_smile"]', 1.0, 50.0)],
      [(o.data_path, o.first, o.last) for o in owned])

migrated = WORK / "s1_05_upgraded.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(migrated), copy=True, check_existing=False)
first = {"sliders": slider_keys(), "foreign": foreign_hashes(), "values": {
    rig.name: rig_settings.values(rig) for rig in (bpy.data.objects[n] for n in ("Era06", "Era075", "Era078"))}}
again_at = len(activity.history())
bpy.ops.wm.open_mainfile(filepath=str(migrated))
check("B11 opening the upgraded file again changes nothing and logs no upgrade",
      not [r for r in activity.history()[again_at:] if r["text"].startswith("Upgraded")]
      and slider_keys() == first["sliders"] and foreign_hashes() == first["foreign"]
      and {name: rig_settings.values(bpy.data.objects[name]) for name in first["values"]} == first["values"])
check("B12 opening the old file took under 2 s, upgrade included", open_seconds < 2.0, "%.2f s" % open_seconds)

# ============================================================== C: a broken step, and disable / enable
migrate.add_step("s105 boom", lambda rig: 1 / 0, lambda n: "boom")
lines = len(activity.history())
report = migrate.upgrade()
warnings = [r for r in activity.history()[lines:] if r["level"] == activity.WARNING]
check("C1 a step that breaks: one WARNING line naming it and the characters, with the traceback",
      len(warnings) == 1 and "s105 boom" in warnings[0]["text"] and "Era075" in warnings[0]["text"]
      and "ZeroDivisionError" in (warnings[0].get("details") or "") and report["failed"] == ["s105 boom"],
      [r["text"] for r in activity.history()[lines:]])
migrate.remove_step("s105 boom")
lines = len(activity.history())
report = migrate.upgrade()
check("C1 ... the other steps still ran and nothing was left to do", report["failed"] == [] and not report["line"]
      and not activity.history()[lines:], report)

era075 = bpy.data.objects["Era075"]
kept = rig_settings.values(era075)
kyoushvi.unregister()
check("C2 disabled: the per-character data is unregistered", not hasattr(bpy.types.Object, rig_settings.GROUP)
      and not hasattr(bpy.types.Scene, rig_settings.SHOWN_PROP))
kyoushvi.register()
era075 = bpy.data.objects["Era075"]
check("C2 enabled again: every value is still on the character, the proxies are wrapped again",
      kyoushvi.failed_parts() == [] and rig_settings.values(era075) == kept
      and rig_settings.is_hooked("ky_walk_stride") and rig_settings.schema(era075) == rig_settings.SCHEMA,
      kyoushvi.failed_parts())

failed = [name for name, ok in RESULTS if not ok]
print("S1-05: %d checks, %d failed" % (len(RESULTS), len(failed)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
