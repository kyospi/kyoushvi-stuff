# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-04: which character the buttons work on, the failure transaction, the shared poll, the safe register.

Synthetic rigs only (no game assets). Spec: docs/kyoushvi/specs/S1-04.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/s1_04_character_blender.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
WORK = Path(tempfile.mkdtemp(prefix="s1_04_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))   # never the user's own log files
RESULTS = []
MARK = "S1-04 injected failure 5c1e"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard import kyoushvi  # noqa: E402
from setup_wizard.kyoushvi import (activity, animate_ui, bounce, branding, character, chest_bounce,  # noqa: E402
                                   diagnostics, jobs, keyops, look, results, walk_generator)

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1]
      == Path(__file__).resolve().parents[2], setup_wizard.__file__)

scene = bpy.context.scene
view_layer = bpy.context.view_layer
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end, scene.frame_current = 1, 120, 1


def make_rig(name, collection=None):
    """A minimal Rigify-like rig a walk can be written on (the controls walk_generator.missing_controls asks for)."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    (collection or scene.collection).objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = name
    view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    layout = {"root": ((0, 0, 0), (0, 0.3, 0), None), "torso": ((0, 0, 1.0), (0, 0.2, 1.0), "root"),
              "upper_arm_parent.L": ((0.2, 0, 1.4), (0.2, 0, 1.5), "torso"),
              "upper_arm_parent.R": ((-0.2, 0, 1.4), (-0.2, 0, 1.5), "torso"),
              "upper_arm_fk.L": ((0.2, 0, 1.4), (0.5, 0.05, 1.1), "torso"),
              "upper_arm_fk.R": ((-0.2, 0, 1.4), (-0.5, 0.05, 1.1), "torso"),
              "foot_ik.L": ((0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
              "foot_ik.R": ((-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
              "head": ((0, 0, 1.6), (0, 0, 1.8), "torso")}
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


def seed_user_keys(rig):
    """Keys of the user's own on the controls the walk replaces, plus a face slider and an Euler control."""
    bones = rig.pose.bones
    for frame, z in ((1, 0.0), (20, 0.05), (45, -0.03), (90, 0.02)):
        bones["torso"].location = (0.0, 0.0, z)
        bones["torso"].keyframe_insert("location", frame=frame)
        bones["foot_ik.L"].location = (0.0, z, 0.0)
        bones["foot_ik.L"].keyframe_insert("location", frame=frame)
    bones["head"]["kyf_smile"] = 0.0
    for frame, value in ((1, 0.0), (30, 0.8), (60, 0.2)):
        bones["head"]["kyf_smile"] = value
        bones["head"].keyframe_insert('["kyf_smile"]', frame=frame)
    bones["head"].rotation_mode = "XYZ"
    for frame, angle in ((1, 0.0), (40, 0.3)):
        bones["head"].rotation_euler = (angle, 0.0, 0.0)
        bones["head"].keyframe_insert("rotation_euler", frame=frame)
    rig["ky_user_note"] = "keep me"
    scene.frame_set(1)


def props_state(rig):
    """Every custom property and transform of the rig and its pose bones, as plain values."""
    def plain(value):
        return value.to_dict() if hasattr(value, "to_dict") else value.to_list() if hasattr(value, "to_list") else value
    state = {"rig": {key: plain(rig[key]) for key in rig.keys()},
             "rig_loc": tuple(rig.location), "rig_mode": rig.rotation_mode}
    for bone in rig.pose.bones:
        state[bone.name] = ({key: plain(bone[key]) for key in bone.keys()}, bone.rotation_mode, tuple(bone.location),
                            tuple(bone.rotation_quaternion), tuple(bone.rotation_euler), tuple(bone.scale))
    return state


def history_since(count):
    return activity.history()[count:]


def press(idname):
    """Run an Animate operator as a script does: (result, error text). An ERROR report raises RuntimeError."""
    module, name = idname.split(".")
    try:
        return getattr(getattr(bpy.ops, module), name)(), ""
    except RuntimeError as error:
        return None, str(error)


hero = make_rig("Hero")
seed_user_keys(hero)
view_layer.objects.active = hero
hero.select_set(True)

# ============================================================== T: a failing Make Walk puts everything back
scene.ky_walk_cycles = 6   # the walk then ends after frame_end, so Make Walk also moves the frame range


def own_execute(cls):
    """The class's own execute under the Activity and results wrappers."""
    function = cls.execute
    for attribute in ("ky_original", "ky_activity_original"):
        function = getattr(function, attribute, function)
    return function


makers = [cls for cls in activity.operator_classes("setup_wizard.kyoushvi")
          if getattr(cls, "bl_idname", "") in set(results.MAKERS) | set(results.CLEARERS)]
check("T0 every Make and Clear button of the section headers (16) has the transaction",
      len(makers) == 16 and all(character.is_transaction(own_execute(cls)) for cls in makers),
      [cls.bl_idname for cls in makers if not character.is_transaction(own_execute(cls))])

INJECTIONS = {}


def inject(module, name, after_calls=1):
    """Make module.name raise MARK on its `after_calls`-th call, after the real function ran."""
    original = getattr(module, name)
    calls = [0]

    def broken(*args, **kwargs):
        value = original(*args, **kwargs)
        calls[0] += 1
        if calls[0] >= after_calls:
            raise RuntimeError(MARK)
        return value

    broken.__name__ = "injected_" + name
    setattr(module, name, broken)
    INJECTIONS[(module, name)] = original
    return calls


def heal():
    for (module, name), original in INJECTIONS.items():
        setattr(module, name, original)
    INJECTIONS.clear()


cases = [
    ("T1 raised right after the old keys were cleared", walk_generator, "_clear_range", 1),
    ("T2 raised after the IK/FK switch, rotation modes and 25 keys were written", walk_generator, "_key", 25),
    ("T3 raised after the walk was complete (tags, frame range), in the chest step", chest_bounce, "after", 1),
]
for label, module, name, after in cases:
    before_hash = keyops.fingerprint(hero)
    before_props = props_state(hero)
    before_curves = len(keyops.fcurves(hero))
    before_frames = (scene.frame_start, scene.frame_end, scene.frame_current)
    before_made = hero.get(results.RECORD)
    count = len(activity.history())
    calls = inject(module, name, after)
    started = time.perf_counter()
    result, raised = press("kyoushvi.make_walk_cycle")
    took = time.perf_counter() - started
    heal()
    new = history_since(count)
    failure = character.last_failure() or {}
    check(label + ": the injected code ran", calls[0] >= after, calls[0])
    check(label + ": Blender gets the plain report (an ERROR report raises in a script)",
          result is None and "Make Walk stopped with an error: RuntimeError: " + MARK in raised
          and "Nothing was changed" in raised, raised[-300:])
    check(label + ": exactly one new Activity line, red ERROR level",
          len(new) == 1 and new[0]["level"] == activity.ERROR and activity.ICONS[activity.ERROR] == "CANCEL",
          [(line["level"], line["text"][:80]) for line in new])
    details = new[0].get("details", "") if new else ""
    check(label + ": its traceback (with the failing function) is in the history, not the panel",
          "Traceback (most recent call last)" in details and "in broken" in details and MARK in details
          and "Traceback" not in activity.entries()[0]["text"], details[-300:])
    check(label + ": the action hash equals the hash before the click",
          keyops.fingerprint(hero) == before_hash and len(keyops.fcurves(hero)) == before_curves,
          (len(keyops.fcurves(hero)), before_curves))
    check(label + ": custom properties, rotation modes and transforms are as before", props_state(hero) == before_props,
          [key for key in before_props if props_state(hero).get(key) != before_props[key]][:5])
    check(label + ": the frame range is as before", (scene.frame_start, scene.frame_end, scene.frame_current)
          == before_frames, (scene.frame_start, scene.frame_end, scene.frame_current))
    check(label + ": returned CANCELLED and results.made() did not run",
          failure.get("result") == {"CANCELLED"} and failure.get("restored") is True
          and hero.get(results.RECORD) == before_made and not results.has_result(hero, results.WALK), failure)
    check(label + ": the transaction took under 0.5 s to hold and put back", took < 0.5, "%.3f s" % took)

ik_ui = hero.pose.bones["upper_arm_parent.L"].id_properties_ui("IK_FK").as_dict()
check("T4 the IK/FK switch keeps its UI data (min 0, max 1, description)",
      ik_ui.get("min") == 0.0 and ik_ui.get("max") == 1.0 and ik_ui.get("description") == "IK/FK switch", ik_ui)

log = diagnostics.session()
log_text = Path(log.path).read_text(encoding="utf-8") if log is not None and log.path else ""
logged = [line for line in log_text.splitlines() if len(line.split()) > 2 and line.split()[1] == "ERROR"
          and "Make Walk stopped with an error: RuntimeError: " + MARK in line]
check("T5 the diagnostics log file has the ERROR line with its traceback (one per failed click)",
      len(logged) == 3 and "in broken" in log_text and "Traceback (most recent call last)" in log_text,
      (log.path if log else None, len(logged)))

# A normal click still works and is recorded
count = len(activity.history())
result, raised = press("kyoushvi.make_walk_cycle")
new = history_since(count)
check("T6 without a failure Make Walk finishes and is recorded",
      result == {"FINISHED"} and not raised and results.has_result(hero, results.WALK)
      and results.record(hero, results.WALK) is not None, (result, raised))
check("T6 ... with its usual line and undo hint (no error line)",
      [line["level"] for line in new] == [activity.SUCCESS]
      and activity.entries()[0]["undo"] == "Ctrl+Z", [(line["level"], line["text"][:60]) for line in new])

walked_hash = keyops.fingerprint(hero)
walked_props = props_state(hero)
walked_record = hero.get(results.RECORD)
count = len(activity.history())
inject(walk_generator, "clear_walk", 1)
result, raised = press("kyoushvi.clear_walk")
heal()
new = history_since(count)
check("T7 a failing Clear leaves the walk, its record and its tags as they were",
      result is None and "Clear Walk stopped with an error" in raised and keyops.fingerprint(hero) == walked_hash
      and props_state(hero) == walked_props and hero.get(results.RECORD) == walked_record
      and [line["level"] for line in new] == [activity.ERROR], (raised[-200:], [line["text"][:60] for line in new]))

# the after-Make hook (registry.after_make, E-03): a FINISHED that the transaction flagged is not recorded
from setup_wizard.kyoushvi import registry  # noqa: E402

noted = []


class _Fake:
    bl_idname = "kyoushvi.s1_04_fake"
    bl_label = "Fake"
    fail = True

    @registry.after_make(registry.WALK)
    def execute(self, context):
        if self.fail:
            self.ky_failed = True
        return {"FINISHED"}


real_made = results.made
results.made = lambda context, feature: noted.append(feature)
try:
    flagged = _Fake.execute(_Fake(), bpy.context)
    noted_flagged = list(noted)
    _Fake.fail = False
    fine = _Fake.execute(_Fake(), bpy.context)
finally:
    results.made = real_made
check("T8 results.made() is skipped for a button that failed but returned FINISHED (for Ctrl+Z)",
      flagged == {"FINISHED"} and noted_flagged == [] and fine == {"FINISHED"} and noted == ["walk"],
      (flagged, noted_flagged, fine, noted))

# ============================================================== R: what a transaction puts back besides keys
# (the test operators below are plain ones, outside the Animate package: no Activity hook of their own)
class S104_OT_Mess(bpy.types.Operator):
    """Makes a mess on the current rig and in the file, then fails."""
    bl_idname = "s104.mess"
    bl_label = "Mess"
    bl_options = {"REGISTER", "UNDO"}
    remove_track: bpy.props.BoolProperty(default=False)

    @character.transaction
    def execute(self, context):
        rig = character.current(context)
        animation = rig.animation_data
        track = animation.nla_tracks.new()
        track.name = "S104 layer"
        track.strips.new("S104", 1, bpy.data.actions.new("S104 Layer Action"))
        if self.remove_track:
            animation.nla_tracks.remove(animation.nla_tracks["User layer"])
        animation.action = bpy.data.actions.new("S104 Other Action")
        animation.action_blend_type = "ADD"
        scene_ = context.scene
        scene_.frame_end = 999
        scene_.render.fps = 24
        scene_.frame_set(57)
        editor = scene_.sequence_editor_create()
        editor.strips.new_effect("S104 Color", "COLOR", 1, frame_start=1, length=20)
        bpy.data.scenes.new("S104 Lab")
        thing = bpy.data.objects.new("S104 Thing", None)
        scene_.collection.objects.link(thing)
        rig["ky_user_note"] = 12
        del rig.pose.bones["upper_arm_parent.L"]["IK_FK"]
        rig.pose.bones["head"].rotation_mode = "QUATERNION"
        rig.pose.bones["torso"].location = (1.0, 2.0, 3.0)
        rig["s104_new"] = [1, 2, 3]
        raise ValueError(MARK)


bpy.utils.register_class(S104_OT_Mess)
user_layer = hero.animation_data.nla_tracks.new()
user_layer.name = "User layer"
user_layer.strips.new("User strip", 200, bpy.data.actions.new("User Layer Action"))
scene.frame_set(10)
state = {
    "hash": keyops.fingerprint(hero), "props": props_state(hero), "action": hero.animation_data.action,
    "blend": hero.animation_data.action_blend_type,
    "tracks": [(track.name, [strip.name for strip in track.strips]) for track in hero.animation_data.nla_tracks],
    "objects": sorted(obj.name for obj in bpy.data.objects), "actions": sorted(a.name for a in bpy.data.actions),
    "scenes": sorted(s.name for s in bpy.data.scenes), "frames": (scene.frame_end, scene.frame_current),
    "fps": scene.render.fps, "editor": scene.sequence_editor is not None,
}
count = len(activity.history())
result, raised = press("s104.mess")
new = history_since(count)
check("R1 a failing button: one ERROR line, nothing left of its mess",
      [line["level"] for line in new] == [activity.ERROR] and "Mess stopped with an error: ValueError: " + MARK
      in new[0]["text"] and "Nothing was changed" in new[0]["text"], [line["text"][:80] for line in new])
now = {
    "hash": keyops.fingerprint(hero), "props": props_state(hero), "action": hero.animation_data.action,
    "blend": hero.animation_data.action_blend_type,
    "tracks": [(track.name, [strip.name for strip in track.strips]) for track in hero.animation_data.nla_tracks],
    "objects": sorted(obj.name for obj in bpy.data.objects), "actions": sorted(a.name for a in bpy.data.actions),
    "scenes": sorted(s.name for s in bpy.data.scenes), "frames": (scene.frame_end, scene.frame_current),
    "fps": scene.render.fps, "editor": scene.sequence_editor is not None,
}
for key in state:
    check("R2 put back: %s" % key, now[key] == state[key], (state[key], now[key]) if key != "props" else
          [name for name in state["props"] if state["props"][name] != now["props"].get(name)][:5])
ik_ui = hero.pose.bones["upper_arm_parent.L"].id_properties_ui("IK_FK").as_dict()
check("R3 a deleted property comes back with its UI data", ik_ui.get("max") == 1.0
      and ik_ui.get("description") == "IK/FK switch", ik_ui)

count = len(activity.history())
try:
    bpy.ops.s104.mess(remove_track=True)
except RuntimeError as error:
    raised = str(error)
new = history_since(count)
failure = character.last_failure() or {}
check("R4 what cannot be put back (a deleted NLA track) is said, and the button returns FINISHED so Ctrl+Z "
      "takes the rest back", failure.get("result") == {"FINISHED"} and failure.get("restored") is False
      and any("User layer" in problem for problem in failure.get("problems", []))
      and "press Ctrl+Z" in new[-1]["text"] and new[-1]["level"] == activity.ERROR, (failure, new[-1]["text"]))

# Nested: a button that runs another button; the inner one fails
class S104_OT_Inner(bpy.types.Operator):
    bl_idname = "s104.inner"
    bl_label = "Inner"

    @character.transaction
    def execute(self, context):
        character.current(context)["s104_inner"] = 1
        raise KeyError(MARK)


class S104_OT_Outer(bpy.types.Operator):
    bl_idname = "s104.outer"
    bl_label = "Outer"

    @character.transaction
    def execute(self, context):
        character.current(context)["s104_outer"] = 1
        bpy.ops.s104.inner()
        return {"FINISHED"}


bpy.utils.register_class(S104_OT_Inner)
bpy.utils.register_class(S104_OT_Outer)
before_props = props_state(hero)
count = len(activity.history())
result, raised = press("s104.outer")
new = history_since(count)
check("N1 a failure inside a button run by another button: one ERROR line (from the outer one), both put back",
      [line["level"] for line in new] == [activity.ERROR] and new[0]["text"].startswith("Outer stopped with an error")
      and props_state(hero) == before_props and not character.in_transaction(), [line["text"][:80] for line in new])

# ============================================================== B: big actions
big = make_rig("Big")
started = time.perf_counter()
paths = 0
for bone in big.pose.bones:
    for prop, size in (("location", 3), ("rotation_quaternion", 4), ("scale", 3)):
        for index in range(size):
            curve = keyops.channelbag(big, ensure=True).fcurves.new(bone.path_from_id(prop), index=index)
            keyops.write_curve(curve, list(range(1, 1801)), [0.001 * (f % 97) for f in range(1, 1801)])
            paths += 1
bag = keyops.channelbag(big)
extra = 0
while paths < 584:
    curve = bag.fcurves.new('pose.bones["root"]["ky_extra_%d"]' % extra)
    keyops.write_curve(curve, list(range(1, 1801)), [0.0] * 1800)
    paths += 1
    extra += 1
built = time.perf_counter() - started
big_hash = keyops.fingerprint(big, selection=True)
actions_before = sorted(action.name for action in bpy.data.actions)
started = time.perf_counter()
tx = character.Transaction(bpy.context, [big], "Big").begin()
held = time.perf_counter() - started
started = time.perf_counter()
tx.close()
closed = time.perf_counter() - started
check("B1 a click on a rig with 584 curves x 1800 keys pays under 0.1 s for the transaction (hold + close)",
      held + closed < 0.1 and sorted(action.name for action in bpy.data.actions) == actions_before,
      "hold %.1f ms, close %.1f ms (built in %.1f s)" % (held * 1000, closed * 1000, built))
# A failure that rewrote a tenth of the curves and added one: every key field comes back
tx = character.Transaction(bpy.context, [big], "Big").begin()
for curve in list(keyops.fcurves(big))[::10]:
    keyops.write_curve(curve, [5.0, 900.0], [9.0, -9.0], interpolation="CONSTANT")
    curve.keyframe_points[0].select_control_point = not curve.keyframe_points[0].select_control_point
keyops.channelbag(big).fcurves.new('pose.bones["root"]["ky_added"]')
keyops.fcurves(big)[3].mute = True
started = time.perf_counter()
problems = tx.rollback()
rolled = time.perf_counter() - started
check("B2 putting back 59 rewritten curves of 584 restores every key field and setting (hash with selection)",
      not problems and keyops.fingerprint(big, selection=True) == big_hash and len(keyops.fcurves(big)) == 584
      and sorted(action.name for action in bpy.data.actions) == actions_before,
      "rollback %.3f s, %s" % (rolled, problems))
bpy.data.objects.remove(big, do_unlink=True)

# ============================================================== C: which character
side_collection = bpy.data.collections.new("Side stuff")
scene.collection.children.link(side_collection)
side = make_rig("Side", side_collection)
view_layer.update()
check("C1 both visible, editable rigs are listed in scene order",
      [rig.name for rig in character.rigs(bpy.context)] == ["Hero", "Side"], character.rigs(bpy.context))

view_layer.layer_collection.children["Side stuff"].exclude = True
check("C2 a rig in an excluded collection is not listed, and the reason says so",
      [rig.name for rig in character.rigs(bpy.context)] == ["Hero"]
      and "unticked in the Outliner" in character.problem(side, view_layer), character.problem(side, view_layer))
scene.ky_character = side
check("C2 ... and picking it earlier does not make the buttons write to it", character.current(bpy.context) == hero)
view_layer.layer_collection.children["Side stuff"].exclude = False

hero.hide_set(True)
scene.ky_character = hero
check("C3 a hidden rig is not worked on; the picked one falls back to the visible one",
      character.current(bpy.context) == side and "is hidden" in character.problem(hero, view_layer),
      character.problem(hero, view_layer))
side.hide_set(True)
reason = character.why_none(bpy.context)
check("C3 with every rig hidden there is no character, and why_none says why",
      character.current(bpy.context) is None and "None of the 2 characters" in reason and "hidden" in reason, reason)
press_result, press_error = press("kyoushvi.make_walk_cycle")
check("C3 ... the Make button is greyed with that reason as its tooltip (poll_message_set)",
      press_result is None and "poll()" in press_error and "hidden" in press_error, press_error)
hero.hide_set(False)
side.hide_set(False)

# linked rig
library_path = WORK / "s1_04_library.blend"
libby = make_rig("Libby")
bpy.data.libraries.write(str(library_path), {libby}, fake_user=True)
bpy.data.objects.remove(libby, do_unlink=True)
with bpy.data.libraries.load(str(library_path), link=True) as (source, target):
    target.objects = ["Libby"]
linked = target.objects[0]
scene.collection.objects.link(linked)
check("C4 a linked rig is in the scene but not listed; the reason says it is linked",
      linked.library is not None and linked in character.all_rigs(scene)
      and linked not in character.rigs(bpy.context) and "linked from another file" in character.problem(linked),
      character.problem(linked))
scene.collection.objects.unlink(linked)

# shared poll: modes, a pose on another rig, a running job
scene.ky_character = hero
view_layer.objects.active = hero
bpy.ops.object.mode_set(mode="EDIT")
press_result, press_error = press("kyoushvi.make_walk_cycle")
check("P1 in Edit Mode Make Walk is greyed: 'Leave Edit Mode first'", press_result is None
      and "Leave Edit Mode first" in press_error and "Object Mode or Pose Mode" in press_error, press_error)
bpy.ops.object.mode_set(mode="POSE")
scene.ky_character = side
character.invalidate()
rig, reason = character.blocker(bpy.context)
check("P2 Pose Mode on Hero while Side is picked: the buttons say so instead of writing to Side",
      rig == side and "Pose Mode is on Hero" in reason, reason)

# pick in Pose Mode moves the pose to the picked rig (RELIABILITY-09)
side.select_set(True)
scene.ky_character_choice = "Side"
check("P3 picking Side in Pose Mode on Hero moves Pose Mode to Side",
      view_layer.objects.active == side and side.mode == "POSE" and hero.mode == "OBJECT"
      and scene.ky_character == side and character.blocker(bpy.context)[1] == "",
      (view_layer.objects.active.name, side.mode, hero.mode))
bpy.ops.object.mode_set(mode="OBJECT")
hero.hide_set(True)
count = len(activity.history())
animate_ui.pick_character(bpy.context, hero)
check("P4 a hidden rig cannot be picked: Activity says why and the pick stays",
      scene.ky_character == side and history_since(count) and "hidden" in history_since(count)[-1]["text"],
      [line["text"] for line in history_since(count)])
hero.hide_set(False)
items = [item[0] for item in animate_ui._character_items(scene, bpy.context)]
check("P5 the Character list holds the usable rigs only", items == ["Hero", "Side"], items)


def dummy_steps():
    for _number in range(3):
        yield


runner = jobs.begin(jobs.Job("Dummy Bake", dummy_steps()), undo=False, log=False)
press_result, press_error = press("kyoushvi.make_walk_cycle")
while runner.tick():
    pass
check("P6 while a long job runs the buttons are greyed with the job's name",
      press_result is None and "still busy with Dummy Bake" in press_error and not jobs.busy(), press_error)

# ============================================================== M: the memo
filler = bpy.data.collections.new("Filler")
scene.collection.children.link(filler)
for number in range(300):
    filler.objects.link(bpy.data.objects.new("Filler %03d" % number, None))
view_layer.update()
character.set_memo(False)
started = time.perf_counter()
for _number in range(300):
    plain = character.current(bpy.context)
unmemoized = (time.perf_counter() - started) / 300
character.set_memo(True)
character.reset_stats()
started = time.perf_counter()
for _number in range(300):
    memo = character.current(bpy.context)
memoized = (time.perf_counter() - started) / 300
stats = character.memo_stats()
check("M1 in a window the rig list is worked out once and then reused (one sidebar redraw asks often)",
      stats["misses"] <= 2 and stats["hits"] >= 298 and memo == plain, stats)
check("M1 ... which makes a lookup at least 3x cheaper with 300 objects in the scene", memoized * 3 < unmemoized,
      "%.1f us memoized, %.1f us not" % (memoized * 1e6, unmemoized * 1e6))
gone_name = side.name
character.current(bpy.context)   # memoized with Side in the list
bpy.data.objects.remove(side, do_unlink=True)
filler.objects.link(bpy.data.objects.new("Filler extra", None))   # same object count, no depsgraph update
try:
    after_delete = [rig.name for rig in character.rigs(bpy.context)]
    stale_error = ""
except ReferenceError as error:
    after_delete, stale_error = None, str(error)
check("M2 a deleted rig never comes back from the memo (no stale pointer)",
      after_delete == ["Hero"] and gone_name not in (after_delete or []), (after_delete, stale_error))
hero.hide_set(True)
view_layer.update()   # a depsgraph update moves the counter: the memo is dropped at once
check("M3 hiding a rig shows at once after the depsgraph update", character.current(bpy.context) is None)
hero.hide_set(False)
view_layer.update()
hero.name = "Hero Renamed"
check("M3 a renamed rig is found again under its new name", [rig.name for rig in character.rigs(bpy.context)]
      == ["Hero Renamed"])
hero.name = "Hero"
character.set_memo(None)

# ============================================================== U: Activity draws errors red
class FakeLayout:
    """Records what a draw function puts in a layout: labels with their alert state, operators."""

    def __init__(self, parent=None):
        self.parent, self.alert, self.children, self.items = parent, False, [], []

    def _child(self, *_args, **_kwargs):
        child = FakeLayout(self)
        self.children.append(child)
        return child

    column = row = box = split = grid_flow = _child

    def red(self):
        return self.alert or (self.parent is not None and self.parent.red())

    def label(self, text="", icon="NONE", **_kwargs):
        self.items.append(("label", text, icon, self.red()))

    def operator(self, idname, **_kwargs):
        self.items.append(("operator", idname, "", self.red()))
        return type("Props", (), {})()

    def __getattr__(self, name):
        return lambda *args, **kwargs: FakeLayout(self)

    def labels(self):
        found = [item for item in self.items if item[0] == "label"]
        for child in self.children:
            found.extend(child.labels())
        return found


activity.clear()
activity.log(bpy.context, activity.WARNING, "A plain warning")
activity.log(bpy.context, activity.ERROR, "Make Walk stopped with an error: test")
layout = FakeLayout()
activity.draw(layout, bpy.context)
drawn = layout.labels()
check("U1 the ERROR line is drawn red with its own icon, the warning is not red",
      any(text.startswith("Make Walk") and icon == "CANCEL" and red for _kind, text, icon, red in drawn)
      and any(text.startswith("A plain") and icon == "ERROR" and not red for _kind, text, icon, red in drawn), drawn)
check("U2 an operator's ERROR report lands at the ERROR level, a WARNING report at WARNING",
      activity.level_for_report({"ERROR"}) == activity.ERROR
      and activity.level_for_report({"WARNING"}) == activity.WARNING)

# ============================================================== S: one broken part does not stop the others
original_register = bounce.register


def broken_register():
    original_register()           # half of it registered: the cleanup must take it back out
    raise RuntimeError("S1-04 broken register")


bounce.register = broken_register
addon_utils.disable("setup_wizard", default_set=False)
enabled_error = ""
try:
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
except Exception as error:  # noqa: BLE001 - the check below reports it
    enabled_error = "%s: %s" % (type(error).__name__, error)
failures = kyoushvi.failed_parts()
check("S1 the add-on still enables with a part whose register() raises", not enabled_error
      and addon_utils.check("setup_wizard")[1], enabled_error)
check("S1 ... that part is listed as not loaded", [(f["part"], f["stage"]) for f in failures] == [("bounce", "register")]
      and "S1-04 broken register" in failures[0]["details"], failures)
check("S2 its half-registered buttons were taken out again", not bounce.KYOUSHVI_OT_MakeBounce.is_registered
      and not hasattr(bpy.types.Scene, "ky_bounce_style"))
others = (walk_generator.KYOUSHVI_OT_MakeWalkCycle, animate_ui.KYOUSHVI_OT_SetupCharacter,
          animate_ui.KYOUSHVI_PT_Animate, look.KYOUSHVI_OT_ResetLook, chest_bounce.KYOUSHVI_OT_BakeChest)
check("S3 setup and the other sections are registered", all(cls.is_registered for cls in others)
      and hasattr(bpy.types.Scene, "game_type_dropdown") and "walk_generator" in kyoushvi.loaded_parts(),
      [cls.__name__ for cls in others if not cls.is_registered])
_result, setup_error = press("kyoushvi.setup_character")
check("S3 Set Up Character runs (it asks for a folder)", "Choose the character's folder" in setup_error, setup_error)
scene.ky_character = hero
result, raised = press("kyoushvi.make_walk_cycle")
check("S3 Make Walk still works", result == {"FINISHED"}, raised)
lines = [line for line in activity.history() if "could not load Dance (bounce.py)" in line["text"]]
check("S4 Activity got a red ERROR line naming the part, with the traceback",
      lines and lines[-1]["level"] == activity.ERROR and "broken_register" in lines[-1].get("details", ""),
      [line["text"] for line in activity.history()[-3:]])
about = FakeLayout()
branding.draw_about(about, with_credit=True)
red_lines = [text for _kind, text, _icon, red in about.labels() if red]
check("S5 About (Preferences) shows a red line naming the part", any("Not loaded: Dance" in text for text in red_lines),
      red_lines)
sidebar = FakeLayout()
branding.draw_about(sidebar, context=bpy.context)
red_lines = [text for _kind, text, _icon, red in sidebar.labels() if red]
check("S5 About (sidebar) shows it too, wrapped", red_lines and "Not loaded: Dance" in " ".join(red_lines), red_lines)
check("S6 Copy Debug Info lists it", [f["part"] for f in diagnostics.debug_info(bpy.context)["failed_parts"]]
      == ["bounce"])

bounce.register = original_register
kyoushvi.unregister()
kyoushvi.register(kyoushvi._REGISTER + (("s1_04_missing_part", "register"),))
failures = kyoushvi.failed_parts()
check("S7 a part that cannot even be imported is listed; every real part loads",
      [(f["part"], f["stage"]) for f in failures] == [("s1_04_missing_part", "import")]
      and bounce.KYOUSHVI_OT_MakeBounce.is_registered
      and all(part in kyoushvi.loaded_parts() for part, _function in kyoushvi._REGISTER), failures)

original_unregister = look.unregister


def broken_unregister():
    raise RuntimeError("S1-04 broken unregister")


look.unregister = broken_unregister
kyoushvi.unregister()
check("S8 a part whose unregister() raises does not stop the others switching off",
      not walk_generator.KYOUSHVI_OT_MakeWalkCycle.is_registered and not animate_ui.KYOUSHVI_PT_Animate.is_registered
      and any(f["part"] == "look" and f["stage"] == "unregister" for f in kyoushvi.failed_parts()))
look.unregister = original_unregister
kyoushvi.register()
check("S9 registered again: nothing listed, every part loaded", kyoushvi.failed_parts() == []
      and bounce.KYOUSHVI_OT_MakeBounce.is_registered and walk_generator.KYOUSHVI_OT_MakeWalkCycle.is_registered,
      kyoushvi.failed_parts())
about = FakeLayout()
branding.draw_about(about, with_credit=True)
check("S9 ... and About has no red line", not [text for _kind, text, _icon, red in about.labels() if red])

for cls in (S104_OT_Mess, S104_OT_Inner, S104_OT_Outer):
    bpy.utils.unregister_class(cls)
failed = [name for name, ok in RESULTS if not ok]
print("S1-04: %d checks, %d failed" % (len(RESULTS), len(failed)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
