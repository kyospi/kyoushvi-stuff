# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-95: destructive clicks ask first, with counts; panel clicks make no undo step; one undo step per Clear.

Synthetic characters of the invariants harness (tools/kyoushvi/qa/invariants.py: a Rigify "Hero" with hair, a skirt,
a face with shape keys, face and hand sliders, keys on every control). No game assets. Spec:
docs/kyoushvi/specs/S1-95.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_95_guards_blender.py

A  The open tab, the Walk | Dance | Idle row and the character picker are window-manager properties: every button the
   panel draws for them belongs to the window manager (Blender makes no undo step for those), and clicking through
   the tabs writes nothing into the scene.
B  Every header X (and Clear Face / Clear Hand Sliders under More) draws its asking operator. For each Clear, after
   the real Make: the question's numbers are exactly the keys the real Clear then removes (measured from the rig's
   keys before and after, not from the count's own code); asking changes nothing; the tooltip carries the same
   numbers; the asking button is greyed out exactly when the Clear is.
C  Undo hygiene: the Clear the question runs is the operator Blender registers (its name is the Undo History entry,
   the asking operator is not), and one Ctrl+Z brings the keys back exactly. A failed Clear is said once.
D  Every Animate operator this lane owns, and every asking operator, has a label of its own; ERROR lines are red.
"""
import os
import re
import sys
import tempfile
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
WORK = Path(tempfile.mkdtemp(prefix="s1_95_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))   # never the user's own log files

from qa import invariants  # noqa: E402

RESULTS = []
STARTED = time.perf_counter()


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:600] if detail else ""), flush=True)


def note(text):
    print("NOTE " + text, flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard import kyoushvi  # noqa: E402
from setup_wizard.kyoushvi import (activity, animate_sections, animate_ui, keyops, walk_generator)  # noqa: E402

check("S0 the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
check("S0 every part loaded", kyoushvi.failed_parts() == [], kyoushvi.failed_parts())

PANEL_STATE = ("ky_tab", "ky_tab_switch", "ky_character_choice", "ky_motion_kind")
ASKED = {cls.ky_target: cls for cls in animate_sections.ASK_CLASSES}


# ---------------------------------------------------------------- a fake layout that remembers what it was given
class Node:
    """Every operator, prop and prop_enum call with the data it was drawn on; folds open on request."""
    open_folds = set()

    def __init__(self, log, parent=None):
        self.__dict__.update(_log=log, _parent=parent)

    @staticmethod
    def new_log():
        return {"operators": [], "props": [], "labels": []}

    def _alert(self):
        node = self
        while node is not None:
            if node.__dict__.get("alert"):
                return True
            node = node.__dict__["_parent"]
        return False

    def operator(self, idname, text=None, icon="NONE", **_kwargs):
        self._log["operators"].append({"idname": idname, "text": text, "icon": icon})
        return SimpleNamespace()

    def prop(self, data, name, *_args, **_kwargs):
        self._log["props"].append((data, name))

    def prop_enum(self, data, name, *_args, **_kwargs):
        self._log["props"].append((data, name))

    def label(self, text="", icon="NONE", **_kwargs):
        self._log["labels"].append((text, icon, self._alert()))

    def panel(self, idname, default_closed=False):
        closed = default_closed and idname not in Node.open_folds
        return Node(self._log, self), (None if closed else Node(self._log, self))

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Node(self._log, self)


def draw(cls, method="draw"):
    log = Node.new_log()
    getattr(cls, method)(SimpleNamespace(layout=Node(log)), bpy.context)
    return log


# ---------------------------------------------------------------- the rig's keys, measured on their own
def all_keys(rig, values=False):
    """{(owner, path, index, frame)} of every key on the rig: its own action slot and every NLA strip's action.
    values=True adds each key's value, so a key the Clear gives back on a frame where it removed one (key ledger:
    the user's key under the walk's) counts as one removed and one back, not as unchanged."""
    def point_key(owner, curve, point):
        key = (owner, curve.data_path, curve.array_index, round(point.co.x, 3))
        return key + (point.co.y,) if values else key

    found = set()
    for curve in keyops.fcurves(rig):
        for point in curve.keyframe_points:
            found.add(point_key("", curve, point))
    animation = rig.animation_data
    for track in (animation.nla_tracks if animation else ()):
        for strip in track.strips:
            if strip.action is None:
                continue
            for layer in strip.action.layers:
                for action_strip in layer.strips:
                    for bag in action_strip.channelbags:
                        for curve in bag.fcurves:
                            for point in curve.keyframe_points:
                                found.add(point_key(strip.action.name, curve, point))
    return found


def said_keys(text):
    """The sum of the "<n> ... keyframes" numbers of the question's "Removes ..." sentence (what goes; a tooltip
    starts with the Clear's own description)."""
    first = (re.search(r"Removes [^.]*", text) or re.search(r"[^.]*", text)).group(0)
    return sum(int(number.replace(",", "")) for number in re.findall(r"\b([\d,]+) (?:[a-z]+ )?keyframes?\b", first))


def said_back(text):
    """The "<n> keyframes it covered come back" number of a question, 0 when it says none."""
    found = re.search(r"The ([\d,]+) keyframes? it covered comes? back", text)
    return int(found.group(1).replace(",", "")) if found else 0


def hero():
    return bpy.data.objects[invariants.HERO]


def press(idname, **props):
    ok, text = invariants.press(idname, **props)
    if not ok:
        note("could not make: %s" % text)
    return ok


class FakeWindowManager:
    def __init__(self):
        self.asked = []

    def invoke_confirm(self, operator, event, **kwargs):
        self.asked.append(kwargs)
        return {"RUNNING_MODAL"}


class FakeContext:
    """bpy.context with a window manager that records the confirm popup instead of opening it."""

    def __init__(self, window_manager):
        self.window_manager = window_manager

    def __getattr__(self, name):
        return getattr(bpy.context, name)


def asking_poll(target):
    module, name = ASKED[target].bl_idname.split(".")
    return getattr(getattr(bpy.ops, module), name).poll(), getattr(bpy.ops.kyoushvi, target.split(".")[1]).poll()


def guard(tag, target, section=None, more=None):
    """B for one Clear: header draws the asking operator, the question's numbers are what the Clear removes, the
    tooltip says them, asking changes nothing, and the button greys out with the Clear's own poll."""
    cls = ASKED[target]
    rig = hero()
    if section is not None:
        header = draw(section, "draw_header_preset")
        check("B1 %s: the header X runs the asking operator" % tag,
              [op["idname"] for op in header["operators"]] == [cls.bl_idname], header["operators"])
    if more is not None:
        Node.open_folds.add(more[1])
        body = draw(more[0])
        Node.open_folds.discard(more[1])
        check("B1 %s: the Clear under More runs the asking operator" % tag,
              cls.bl_idname in [op["idname"] for op in body["operators"]]
              and target not in [op["idname"] for op in body["operators"]], body["operators"])
    check("B2 %s: with something to clear, the asking button and the Clear can both be pressed" % tag,
          asking_poll(target) == (True, True), asking_poll(target))
    before = all_keys(rig)
    window_manager = FakeWindowManager()
    result = cls.invoke(SimpleNamespace(ky_target=cls.ky_target, ky_title=cls.ky_title), FakeContext(window_manager),
                        None)
    asked = window_manager.asked[0] if window_manager.asked else {}
    check("B3 %s: a click opens the confirm popup and changes nothing" % tag,
          result == {"RUNNING_MODAL"} and asked.get("icon") == "WARNING" and asked.get("title") == cls.ky_title
          and all_keys(hero()) == before, (result, asked))
    tooltip = cls.description(bpy.context, None)
    message = asked.get("message", "")
    asked_now = animate_sections.question(bpy.context, target)
    valued = all_keys(rig, values=True)
    started = time.perf_counter()
    done = getattr(bpy.ops.kyoushvi, cls.bl_idname.split(".")[1])()
    seconds = time.perf_counter() - started
    after = all_keys(hero())
    valued_after = all_keys(hero(), values=True)
    removed, added = valued - valued_after, valued_after - valued
    return SimpleNamespace(cls=cls, message=message, tooltip=tooltip, count=asked_now.keys, back=asked_now.back,
                           done=done, removed=removed, added=added, seconds=seconds, before=before, after=after)


def counted(tag, outcome, minimum=1):
    """B4/B5: the question and the tooltip say the number of keys the Clear really removed, and the number of keys
    it gave back (a Clear through the key ledger puts back the keys its feature covered)."""
    real, back = len(outcome.removed), len(outcome.added)
    check("B4 %s: OK clears, and the question said how many keys go (%d) and how many come back (%d)"
          % (tag, real, back),
          outcome.done == {"FINISHED"} and real >= minimum and said_keys(outcome.message) == real == outcome.count
          and said_back(outcome.message) == back == outcome.back,
          (outcome.done, outcome.message, real, back))
    check("B5 %s: the tooltip says the same numbers" % tag,
          said_keys(outcome.tooltip) == real and said_back(outcome.tooltip) == back
          and outcome.message in outcome.tooltip, outcome.tooltip)
    polls = asking_poll(outcome.cls.ky_target)
    check("B6 %s: after the Clear the asking button is greyed out exactly when the Clear is" % tag,
          polls[0] == polls[1], polls)


# ================================================================ A: panel state on the window manager
path = invariants.base_file(WORK, 30, seeded=True)
ctx = invariants.open_file(path)
scene = bpy.context.scene
wm = bpy.context.window_manager
for name in PANEL_STATE:
    scene_prop = bpy.types.Scene.bl_rna.properties.get(name)
    check("A1 %s is a window-manager property; the scene's copy, if any, is a hidden pass-through" % name,
          name in bpy.types.WindowManager.bl_rna.properties and (scene_prop is None or scene_prop.is_hidden),
          name)

drawn = []
for tab in ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT"):
    wm.ky_tab = tab
    panels = [animate_ui.KYOUSHVI_PT_Animate] + list(animate_ui.TAB_PANELS.get(tab, ()))
    for panel in panels:
        drawn += [(data, name, panel.__name__) for data, name in draw(panel)["props"] if name in PANEL_STATE]
owners = sorted({(name, type(getattr(data, "id_data", data)).__name__) for data, name, _panel in drawn})
check("A2 every tab, picker and Walk | Dance | Idle button is drawn on the window manager (no undo step)",
      {name for name, _owner in owners} >= {"ky_tab", "ky_tab_switch", "ky_character_choice", "ky_motion_kind"}
      and all(owner == "WindowManager" for _name, owner in owners), owners)

scene_props = {key: repr(scene.get(key)) for key in scene.keys()}
for tab in ("SHOT", "POLISH", "FACE", "BODY", "CHARACTER"):
    animate_ui.show_tab(bpy.context, tab)
for kind in ("DANCE", "IDLE", "WALK"):
    wm.ky_motion_kind = kind
check("A3 clicking through the 5 tabs and the 3 motions writes nothing into the scene",
      {key: repr(scene.get(key)) for key in scene.keys()} == scene_props and wm.ky_tab == "CHARACTER",
      set(scene.keys()) ^ set(scene_props))
scene.ky_tab = "SHOT"
scene.ky_motion_kind = "DANCE"
check("A4 scripts that set the old scene properties still switch the panel",
      wm.ky_tab == "SHOT" and animate_ui.open_tab(bpy.context) == "SHOT" and scene.ky_tab == "SHOT"
      and wm.ky_motion_kind == "DANCE" and animate_sections.motion_kind(bpy.context) == "DANCE",
      (wm.ky_tab, wm.ky_motion_kind))
wm.ky_character_choice = invariants.TWIN
check("A5 the picker on the window manager picks the character for every button",
      scene.ky_character == bpy.data.objects[invariants.TWIN] and wm.ky_character_choice == invariants.TWIN,
      scene.ky_character)
wm.ky_character_choice = invariants.HERO
wm.ky_tab, wm.ky_motion_kind = "BODY", "WALK"

# ================================================================ B: every Clear asks, with the right numbers
sections = animate_sections
scene.frame_current = scene.frame_start
scene.ky_chest_bounce = True

# Walk (with the chest bounce of its frames)
if press("kyoushvi.make_walk_cycle"):
    outcome = guard("Walk", "kyoushvi.clear_walk", sections.KYOUSHVI_PT_AnimateMotion)
    counted("Walk", outcome)
    check("B7 Walk: the question names the walk's frames and the chest keys apart",
          "walk keyframe" in outcome.message and " on frames " in outcome.message, outcome.message)

# Idle
wm.ky_motion_kind = "IDLE"
if press("kyoushvi.make_idle"):
    counted("Idle", guard("Idle", "kyoushvi.clear_idle", sections.KYOUSHVI_PT_AnimateMotion))

# Dance (a layer of its own)
wm.ky_motion_kind = "DANCE"
scene.ky_bounce_follow = False
scene.ky_bounce_bpm = 120.0
if press("kyoushvi.make_bounce"):
    outcome = guard("Dance", "kyoushvi.clear_bounce", sections.KYOUSHVI_PT_AnimateMotion)
    counted("Dance", outcome)
    check("B7 Dance: every removed key was in the dance layer", all(key[0] for key in outcome.removed),
          sorted({key[0] for key in outcome.removed}))
wm.ky_motion_kind = "WALK"

# Hair & cloth: spring and chest
scene.ky_spring_collide = False
if press("kyoushvi.bake_spring") and press("kyoushvi.bake_chest"):
    outcome = guard("Hair & cloth", "kyoushvi.clear_hair_cloth", sections.KYOUSHVI_PT_AnimateHairCloth)
    counted("Hair & cloth", outcome)
    check("B7 Hair & cloth: the question names the spring keys and the chest keys",
          "spring keyframe" in outcome.message and "chest keyframe" in outcome.message, outcome.message)


# Lipsync (needs the face sliders, which come off later)
def vocal():
    import vowel_synth
    signal = vowel_synth.song("female", seed=3, repeats=1)[0]
    path = WORK / "vocal.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(vowel_synth.RATE)
        handle.writeframes((signal * 32767).astype("<i2").tobytes())
    return path


scene.frame_current = scene.frame_start
if press("kyoushvi.lipsync", filepath=str(vocal())):
    outcome = guard("Lipsync", "kyoushvi.clear_lipsync", sections.KYOUSHVI_PT_AnimateLipsync)
    counted("Lipsync", outcome)

# Ragdoll (short, from the first frame)
scene.ky_ragdoll_length = 24
scene.frame_current = scene.frame_start + 10
if press("kyoushvi.make_ragdoll"):
    counted("Ragdoll", guard("Ragdoll", "kyoushvi.clear_ragdoll", sections.KYOUSHVI_PT_AnimateRagdoll))
scene.frame_current = scene.frame_start

# Magic: Undo Magic asks, and its OK puts every key back as it was before Magic
for part in ("hair", "blink"):
    if hasattr(scene, "ky_magic_" + part):
        setattr(scene, "ky_magic_" + part, False)
before_magic = all_keys(hero())
if press("kyoushvi.magic"):
    # a key the user makes after Magic, on a curve that already exists (review fix: the question said such work was
    # lost, while Undo Magic keeps it since S1-40)
    later_path = hero().pose.bones["hand_fk.L"].path_from_id("rotation_quaternion")
    later_frame = scene.frame_start + int(round(2.5 * scene.render.fps / scene.render.fps_base)) + 0.5
    keyops.write_curve(keyops.find_fcurve(hero(), later_path, 1), [later_frame], [0.07])
    later_key = ("", later_path, 1, round(later_frame, 3))
    outcome = guard("Magic", "kyoushvi.undo_magic", sections.KYOUSHVI_PT_AnimateAlive)
    check("B4 Magic: the question says what Undo Magic takes out and that work made after Magic stays; OK puts "
          "every key back as before Magic and keeps the key made after it",
          outcome.done == {"FINISHED"} and "made after Magic stay" in outcome.message
          and "lost" not in outcome.message and outcome.after == before_magic | {later_key}
          and outcome.message in outcome.tooltip,
          (outcome.message, len(outcome.after ^ (before_magic | {later_key}))))
    check("B4 Magic: the question counts the keyframes Magic added",
          said_keys(outcome.message) is not None and said_keys(outcome.message) > 0, outcome.message)

# Magic with only Overlap ticked (Q-04, schema 3): everything it adds is its motion layer "Animate Magic Motion"
# (and the pose keys that layer keeps), so the question has to count that layer, or it says nothing goes
from mathutils import Vector  # noqa: E402

from setup_wizard.kyoushvi import magic  # noqa: E402

ticked = {part: getattr(scene, "ky_magic_" + part) for part in magic.PARTS}
for part in magic.PARTS:
    setattr(scene, "ky_magic_" + part, part == "overlap")
# posed but not keyed: the head and chest moved by hand with their location keys deleted, so the layer keeps that
# pose with keys of Magic's own (key ledger), which the question has to count as well
posed = [hero().pose.bones[name] for name in ("chest", "neck", "head") if name in hero().pose.bones]
for bone in posed:
    keyops.remove_fcurves(hero(), lambda curve, path=bone.path_from_id("location"): curve.data_path == path)
    bone.location = (0.0, 0.004, 0.002)
before_overlap = all_keys(hero())
if press("kyoushvi.magic"):
    kept = (magic._motion_entry(magic.record_of(hero())) or {}).get("keep", 0)
    layered = [track.name for track in hero().animation_data.nla_tracks if track.name == magic.MOTION_TRACK]
    outcome = guard("Magic Overlap only", "kyoushvi.undo_magic", sections.KYOUSHVI_PT_AnimateAlive)
    real, back = len(outcome.removed), len(outcome.added)
    # counted() reads the tooltip's first sentence, which for Undo Magic is the operator's own description: the
    # question's sentence is checked inside the tooltip instead (as B4 Magic above does)
    check("B4 Magic Overlap only: OK clears, and the question said how many keys go (%d) and how many come back (%d)"
          % (real, back),
          outcome.done == {"FINISHED"} and real >= 1 and said_keys(outcome.message) == real == outcome.count
          and said_back(outcome.message) == back == outcome.back, (outcome.done, outcome.message, real, back))
    check("B5 Magic Overlap only: the tooltip carries the question with the same numbers",
          outcome.message in outcome.tooltip, outcome.tooltip)
    check("B7 Magic Overlap only: Magic wrote its motion layer and kept the hand-made pose of %d channels with keys "
          "of its own; the question names the overlap; OK puts every key back as before Magic" % kept,
          layered == [magic.MOTION_TRACK] and kept > 0 and "overlap" in outcome.message
          and outcome.after == before_overlap
          and all((hero().pose.bones[bone.name].location - Vector((0.0, 0.004, 0.002))).length < 1e-6
                  for bone in posed)
          and magic.MOTION_TRACK not in [track.name for track in hero().animation_data.nla_tracks],
          (layered, kept, outcome.message, len(outcome.after ^ before_overlap)))
else:
    check("B7 Magic Overlap only: Make Magic with only Overlap ticked runs on the hero", False)
for part, value in ticked.items():
    setattr(scene, "ky_magic_" + part, value)

# Reference: the question names the clip (in top-bar popover since U-02)
picture = bpy.data.images.new("s1_95_reference", 8, 8)
picture.filepath_raw = str(WORK / "reference.png")
picture.file_format = "PNG"
picture.save()
clip_name = bpy.data.movieclips.load(str(WORK / "reference.png")).name
scene.ky_ref_clip = clip_name
outcome = guard("Reference", "kyoushvi.remove_reference", more=(animate_ui.KYOUSHVI_PT_ReferencePopover, ""))
check("B4 Reference: the question names the clip, says the file stays, and OK removes it",
      outcome.done == {"FINISHED"} and '"%s"' % clip_name in outcome.message and "stays on disk" in outcome.message
      and not scene.ky_ref_clip and clip_name not in bpy.data.movieclips, outcome.message)

# Face sliders (under More)
from setup_wizard.kyoushvi import face_sliders, hand_sliders  # noqa: E402

face_count = len(face_sliders.names(hero()))
scene.frame_current = scene.frame_start + 150      # Clear Lipsync took the face keys of its frames: key a face again
press("kyoushvi.face_key")
scene.frame_current = scene.frame_start
outcome = guard("Face sliders", "kyoushvi.face_remove", more=(sections.KYOUSHVI_PT_AnimateFace, "ky_more_face"))
counted("Face sliders", outcome)
check("B7 Face sliders: the question says how many sliders go (%d), and they are gone" % face_count,
      face_count > 0 and "%d face sliders" % face_count in outcome.message and not face_sliders.names(hero()),
      outcome.message)

# ================================================================ C: one undo step, under the Clear's own name
# Hand sliders: header X and More; then the Clear runs as a click does (undo on), and one Ctrl+Z brings it back.
rig = hero()
cls = ASKED["kyoushvi.hands_remove"]
header = draw(sections.KYOUSHVI_PT_AnimateHands, "draw_header_preset")
check("B1 Hands: the header X runs the asking operator", [op["idname"] for op in header["operators"]]
      == [cls.bl_idname], header["operators"])
Node.open_folds.add("ky_more_hands")
body = draw(sections.KYOUSHVI_PT_AnimateHands)
Node.open_folds.discard("ky_more_hands")
check("B1 Hands: Clear Hand Sliders under More runs the asking operator",
      cls.bl_idname in [op["idname"] for op in body["operators"]], body["operators"])
hand_keys = {key for key in all_keys(rig) if '["kyh_' in key[1]}
hand_count = sum(1 for owner in [rig] + list(rig.pose.bones) for name in owner.keys() if name.startswith("kyh_"))
asked = animate_sections.question(bpy.context, "kyoushvi.hands_remove")
tooltip = cls.description(bpy.context, None)
check("B4 Hands: the question and the tooltip count the hand slider keys (%d) and sliders (%d)"
      % (len(hand_keys), hand_count),
      len(hand_keys) > 0 and said_keys(asked.message) == len(hand_keys) == asked.keys
      and said_keys(tooltip) == len(hand_keys) and "%d hand sliders" % hand_count in asked.message,
      (asked.message, tooltip))
before = all_keys(rig)
bpy.ops.ed.undo_push(message="S1-95 before Clear Hand Sliders")
registered_before = len(wm.operators)
done = bpy.ops.kyoushvi.ask_hands_remove("EXEC_DEFAULT", True)    # as a click on OK runs it: undo on
after = all_keys(hero())
last = wm.operators[-1] if len(wm.operators) else None
check("C1 the Clear is the operator Blender registers (its name is the Undo History entry), the asking one is not",
      done == {"FINISHED"} and last is not None and last.bl_idname == "KYOUSHVI_OT_hands_remove"
      and last.name == "Clear Hand Sliders" and not any(op.bl_idname.startswith("KYOUSHVI_OT_ask_")
                                                        for op in wm.operators),
      (done, [(op.bl_idname, op.name) for op in wm.operators][-3:], registered_before))
check("C1 ... and it removed exactly the counted keys", before - after == hand_keys and not after - before,
      (len(before - after), len(hand_keys)))
bpy.ops.ed.undo()
scene = bpy.context.scene      # undo reloads the file's data: earlier Python references are stale
check("C2 one Ctrl+Z brings every key back exactly", all_keys(hero()) == before and hand_sliders.is_set_up(hero()),
      len(all_keys(hero()) ^ before))

# The undo-step name of every asking Clear is the Clear's own label, whatever its lane calls it today.
for target, owner in sorted(ASKED.items()):
    check("C3 %s makes its own undo step (UNDO option); the asking operator has none" % target,
          animate_sections.undoable(target) and "UNDO" not in owner.bl_options and "REGISTER" not in owner.bl_options,
          (animate_sections.operator_class(target).bl_options, owner.bl_options))

# A Clear that fails is said once: by its own transaction, not again by the question.
rig = hero()
scene.frame_current = scene.frame_start
press("kyoushvi.make_walk_cycle")
walk_before = all_keys(hero())
original = walk_generator.clear_walk


def broken(*_args, **_kwargs):   # clear_walk(rig, scene) since S1-30
    raise RuntimeError("S1-95 injected failure")


walk_generator.clear_walk = broken
seen = len(activity.history())
try:
    done = animate_sections.run_clear(bpy.context, "kyoushvi.clear_walk", "Clear Walk?")
finally:
    walk_generator.clear_walk = original
lines = [record for record in activity.history()[seen:] if record["level"] == activity.ERROR]
check("C4 a Clear that fails: CANCELLED, one red line that names the error, every key as it was",
      done == {"CANCELLED"} and len(lines) == 1 and "S1-95 injected failure" in lines[0]["text"]
      and all_keys(hero()) == walk_before, (done, [record["text"] for record in lines]))
bpy.ops.kyoushvi.ask_clear_walk()
seen = len(activity.history())
# the lipsync was cleared above: Clear Lipsync's poll fails, and nothing but the question can say so
done = animate_sections.run_clear(bpy.context, "kyoushvi.clear_lipsync", "Clear Lipsync?")
lines = [record for record in activity.history()[seen:] if record["level"] in (activity.ERROR, activity.WARNING)]
check("C5 a Clear that cannot run: CANCELLED and one line that says why",
      done == {"CANCELLED"} and len(lines) == 1 and "Clear Lipsync did not run" in lines[0]["text"],
      (done, [record["text"] for record in lines]))

# Make Walk and Clear Walk as Undo History lists them (the labels are the body lane's, ROADMAP rule).
bpy.ops.kyoushvi.make_walk_cycle("EXEC_DEFAULT", True)
made_name = wm.operators[-1].name if len(wm.operators) else ""
bpy.ops.kyoushvi.ask_clear_walk("EXEC_DEFAULT", True)
cleared_name = wm.operators[-1].name if len(wm.operators) else ""
check("C6 Undo History names Clear Walk's step after the Clear itself, not after the question",
      cleared_name == animate_sections.operator_class("kyoushvi.clear_walk").bl_label, (made_name, cleared_name))
if (made_name, cleared_name) != ("Make Walk", "Clear Walk"):
    note("Undo History shows %r / %r: the labels of kyoushvi.make_walk_cycle and kyoushvi.clear_walk belong to the "
         "body lane (walk_generator.py), which renames them to 'Make Walk' / 'Clear Walk'" % (made_name, cleared_name))

# ================================================================ D: labels and the red ERROR level
OWN = {"animate_ui", "animate_sections", "activity", "branding", "rig_panels", "diagnostics"}


def operator_classes():
    found, todo = [], list(bpy.types.Operator.__subclasses__())
    while todo:
        cls = todo.pop()
        todo += cls.__subclasses__()
        idname = getattr(cls, "bl_idname", "")
        if idname.startswith("kyoushvi.") and cls.is_registered and cls not in found:
            found.append(cls)
    return found


labels = {}
for cls in operator_classes():
    labels.setdefault(cls.bl_label, []).append(cls)
shared = {label: sorted(c.bl_idname for c in classes) for label, classes in labels.items() if len(classes) > 1}
ours = {label: idnames for label, idnames in shared.items()
        if any(c.__module__.rsplit(".", 1)[-1] in OWN for c in labels[label])}
check("D1 every operator of the panel modules and every asking operator has a label of its own",
      not ours and all(len(labels[cls.bl_label]) == 1 for cls in animate_sections.ASK_CLASSES), ours)
for label, idnames in sorted(shared.items()):
    if label not in ours:
        note("label %r is still shared by %s: each owning lane renames its own (ROADMAP rule, UX-14)"
             % (label, ", ".join(idnames)))
check("D2 the asking operators stay out of F3 search and of the redo panel (INTERNAL, not REGISTER)",
      all(cls.bl_options == {"INTERNAL"} for cls in animate_sections.ASK_CLASSES),
      [cls.bl_options for cls in animate_sections.ASK_CLASSES])

activity.clear()
activity.log(bpy.context, activity.ERROR, "S1-95 a red line")
activity.log(bpy.context, activity.SUCCESS, "S1-95 a plain line")
lines = draw(animate_ui.KYOUSHVI_PT_AnimateActivity)["labels"]
red = {text for text, _icon, alert in lines if alert}
check("D3 an ERROR line is drawn red in Activity, a success line is not",
      any("S1-95 a red line" in text for text in red) and not any("S1-95 a plain line" in text for text in red),
      lines)

failed = [name for name, ok in RESULTS if not ok]
print("S1-95 guards %s: %d checks, %d failed, %.1f s" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed),
                                                          time.perf_counter() - STARTED), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed[:8]))
