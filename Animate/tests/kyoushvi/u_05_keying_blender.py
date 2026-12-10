# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-05 one keying model (audit UX-09): face, hand and mouth controls follow Blender's own Auto-key.

On "Hero" of the invariants harness (a real Rigify rig with face sliders, hand sliders and vowel shape keys), every
face and hand slider first gets a key at frame 1, so it "already has keys" (the snap-back case of UX-09). Then:
A  the panel's Auto-key toggle is Blender's own setting: the old toggles (ky_face_key, ky_mouth_key) read and
   write tool_settings.use_keyframe_insert_auto, and the mouth box draws that setting itself.
B  Auto-key ON: a button changes sliders at frame 10, the frame goes to 15 and back to 10 (frame_set): the changed
   values are still there. For face (Neutral, an expression), hand (Relax Hands, Mirror Hands) and mouth (a shape,
   an expression).
C  Auto-key OFF: the same buttons at frame 20 create no key at all (the action's key count is unchanged).
Dragging a slider in the panel is Blender's own UI auto-key (it keys a property that already has keys); that needs
a window, so it is a local check (docs/kyoushvi/specs/U-05.md section 7).

U05_ROOT=<checkout> runs the same checks on another checkout's add-on (the numbers before U-05).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_05_keying_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(os.environ.get("U05_ROOT") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
RESULTS = []
os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="u05_cfg_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


from qa import invariants  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="u05_"))
ctx = invariants.open_file(invariants.base_file(work, 30, seeded=False))
from setup_wizard.kyoushvi import anim_utils, face_semantic, face_sliders, hand_sliders, mouth_shapes  # noqa: E402

scene, rig = ctx.scene, ctx.hero
settings = scene.tool_settings
face_home = face_sliders.owner(rig)


def all_keys():
    return sum(len(c.keyframe_points) for c in anim_utils.action_fcurves(rig))


def slider_values():
    """{data path: value} of every face and hand slider."""
    out = {}
    for name in face_sliders.names(rig):
        prop = face_sliders.prop_name(name)
        out[face_sliders.slider_path(rig, prop)] = round(float(face_home[prop]), 4)
    for prop in hand_sliders.all_props():
        home = hand_sliders.home_of(rig, prop)
        if prop in home:
            out[hand_sliders.slider_path(rig, prop)] = round(float(home[prop]), 4)
    return out


def seed_keys():
    """Every face and hand slider keyed at frame 1 (face A at 0.8 and Fist L at 0.6, the rest at 0)."""
    face_sliders.zero(rig)
    face_home[face_sliders.prop_name("A")] = 0.8
    for prop in hand_sliders.all_props():
        home = hand_sliders.home_of(rig, prop)
        if prop in home:
            home[prop] = 0.6 if prop == hand_sliders.prop_name("fist", "L") else 0.0
    face_sliders.key_all(rig, 1)
    hand_sliders.key_all(rig, 1)
    scene.frame_set(1)


# ---------------------------------------------------------------- A: one switch, Blender's own
settings.use_keyframe_insert_auto = True
mirrors_on = (getattr(scene, "ky_face_key", None), getattr(scene, "ky_mouth_key", None))
settings.use_keyframe_insert_auto = False
mirrors_off = (getattr(scene, "ky_face_key", None), getattr(scene, "ky_mouth_key", None))
check("U-05 A the face and mouth toggles read Blender's Auto-key (on -> on, off -> off)",
      mirrors_on == (True, True) and mirrors_off == (False, False), (mirrors_on, mirrors_off))
scene.ky_mouth_key = True
via_mouth = settings.use_keyframe_insert_auto
scene.ky_face_key = False
via_face = settings.use_keyframe_insert_auto
check("U-05 A setting the old toggles sets Blender's Auto-key", via_mouth is True and via_face is False,
      (via_mouth, via_face))


class FakeLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"props": []}

    def prop(self, data, name, **_kwargs):
        self.log["props"].append((type(data).__name__, name))

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


layout = FakeLayout()
mouth_shapes.draw(layout, bpy.context, rig)
toggles = [entry for entry in layout.log["props"] if "key" in entry[1].lower()]
check("U-05 A the mouth box draws Blender's Auto-key itself, no toggle of its own",
      toggles == [("ToolSettings", "use_keyframe_insert_auto")], toggles)

# ---------------------------------------------------------------- B / C: buttons, with a scrub between
expression = next(iter(face_semantic.recipes_for(face_semantic.controls(rig))), None)
palette = mouth_shapes.palette(rig) or {"expressions": {}}
mouth_expression = next(iter(palette["expressions"]), None)


def prepare_mirror():
    for kind in ("index", "spread"):
        prop = hand_sliders.prop_name(kind, "L")
        hand_sliders.home_of(rig, prop)[prop] = 0.45


BUTTONS = [
    ("face Neutral", None, lambda: bpy.ops.kyoushvi.face_zero()),
    ("hand Relax Hands", None, lambda: bpy.ops.kyoushvi.hands_relax()),
    ("hand Mirror Hands", prepare_mirror, lambda: bpy.ops.kyoushvi.hands_mirror(to_right=True)),
    ("mouth shape O", None, lambda: bpy.ops.kyoushvi.mouth_shape(shape="O")),
]
if expression:
    BUTTONS.append(("face expression %s" % expression, None,
                    lambda: bpy.ops.kyoushvi.face_expression(expression=expression)))
if mouth_expression:
    BUTTONS.append(("mouth expression %s" % mouth_expression, None,
                    lambda: bpy.ops.kyoushvi.mouth_expression(expression=mouth_expression)))
print("buttons tested: %s" % ", ".join(b[0] for b in BUTTONS))

survived = {}
for label, prepare, press in BUTTONS:
    seed_keys()
    settings.use_keyframe_insert_auto = True
    scene.frame_set(10)
    if prepare:
        prepare()
    before = slider_values()
    result = press()
    after = slider_values()
    changed = {path: value for path, value in after.items() if abs(value - before[path]) > 1e-4}
    scene.frame_set(15)
    scene.frame_set(10)
    back = slider_values()
    lost = {path: (value, back[path]) for path, value in changed.items() if abs(back[path] - value) > 1e-4}
    survived[label] = bool(changed) and not lost
    check("U-05 B Auto-key on: %s survives a scrub (%d sliders changed, %d lost)" % (label, len(changed), len(lost)),
          result == {"FINISHED"} and changed and not lost, lost or result)

    seed_keys()
    settings.use_keyframe_insert_auto = False
    scene.frame_set(20)
    if prepare:
        prepare()
    keys_before = all_keys()
    result = press()
    made = all_keys() - keys_before
    check("U-05 C Auto-key off: %s creates no key (%d made)" % (label, made), result == {"FINISHED"} and made == 0,
          result)

check("U-05 face, hand and mouth buttons are all covered",
      any(k.startswith("face") for k in survived) and any(k.startswith("hand") for k in survived)
      and any(k.startswith("mouth") for k in survived), sorted(survived))

failed = [name for name, ok in RESULTS if not ok]
print("U-05 keying: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)))
sys.exit(1 if failed else 0)
