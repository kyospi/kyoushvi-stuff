# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Mouth buttons: one click poses the whole mouth (R4, Kyoushvi 19 Nov 2026: "akan sulit dan memakan waktu jika
menggeser slider satu persatu").

Two rows of buttons in Face & mouth, after the mouth charts animators use:
- Shapes (visemes): A I U E O, and M B P, F V, W Q, CH SH, L TH, S T K. One click sets every mouth vowel slider
  at once. The consonant shapes are mixes of the vowel keys, so every character has them; a character without a
  key for some vowel borrows its open (A) key, a little less open, as lipsync does. A mix cannot put the lower lip
  on the teeth, push the lips forward or move the tongue, so the tooltips of F V, CH SH, L TH and S T K say they
  are approximations, and a real lip key is used where the character has one (REAL_KEYS: NTE mouthPucker and
  mouthFunnel for W Q and CH SH, mouthRollLower for F V, mouthClose or the lip rolls for M B P; Q-16, audit
  SECONDARY-16). The lower jaw and teeth
  follow the opening as in lipsync (mouth_follow.py, the Jaw Follow slider of the Lipsync box).
- Expressions: Smile, Grin, Sad, Angry, Pout, Cat, Smirk, Tongue, each from the character's own mouth
  expression shape key. The names differ per game; the lists below were picked by rendering the mouth of the
  test characters (WuWa, NTE, Endfield, AKE PMX) with every candidate key (19 Nov 2026). Keys whose meshes break
  or show a sticker (NTE TD_Pout and the jawOpen_*_CLO correctives) are never used: the list lives in
  character_profile.py and face_sliders gives them no slider (S1-71). One expression at a
  time; clicking the lit one again (same Amount) turns it off. They use other keys than the shapes, so the
  character can smile while it talks. A button whose key the character lacks is not drawn.
With Key on (default), a click also keys every slider of its row at the current frame, so the shape before is
replaced there (also over lipsync keys). Amount scales both rows. All of it is written on the face sliders
(face_sliders.py) as ordinary keys. A click is the user's own key (keyops, no feature): Update and Clear Lipsync
never delete it; a lipsync made later covers it and Clear Lipsync brings it back (S1-70).
Spec: docs/kyoushvi/specs/R4-mouth.md.
"""
import bpy
from bpy.app.handlers import persistent
from bpy.props import FloatProperty, StringProperty
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, autokey, character_profile, face_sliders, keyops, lipsync, mouth_follow
from setup_wizard.kyoushvi import performance_mode as pm

VOWELS = lipsync.VOWELS
# id, button text, what it is for (tooltip), {vowel: share at Amount 1}. The consonant shapes are mixes of the vowel
# keys, so their tooltips say what the mix can show (audit SECONDARY-16, Q-16): no game key moves the tongue, and the
# lower lip reaches the teeth or the lips push forward only with a real key for it (REAL_KEYS below).
SHAPES = (
    ("A", "A", "Open wide: a (\"ah\", \"cat\")", {"A": 1.0}),
    ("I", "I", "Wide, teeth showing: i (\"ee\")", {"I": 1.0}),
    ("U", "U", "Small and round: u (\"oo\")", {"U": 1.0}),
    ("E", "E", "Half open and wide: e (\"eh\")", {"E": 1.0}),
    ("O", "O", "Round and open: o (\"oh\")", {"O": 1.0}),
    ("MBP", "M B P", "Lips closed: m, b, p, and the mouth at rest", {}),
    ("FV", "F V", "f, v. An approximation: a narrow, slightly wide mouth (a little I and E); the lower lip touches the "
     "teeth only on a character with a lower-lip key", {"I": 0.3, "E": 0.1}),
    ("WQ", "W Q", "w, q: small and round (the U key with a little O); the lips push forward on a character with a "
     "pucker or funnel key", {"U": 1.0, "O": 0.2}),
    ("CH", "CH SH", "ch, sh, j. An approximation: teeth nearly together, a little round (I and U); the lips push "
     "forward only on a character with a funnel or pucker key", {"I": 0.5, "U": 0.35}),
    ("L", "L TH", "l, th. An approximation: a little open (A and E); no game key moves the tongue",
     {"A": 0.45, "E": 0.25}),
    ("S", "S T K", "s, t, d, k, g, n, r, z, y. An approximation: teeth nearly together (I and E); no tongue",
     {"I": 0.45, "E": 0.2}),
)
# Real lip keys a character may have for a consonant (ARKit-style names; NTE has mouthPucker, mouthFunnel and
# mouthRoll*): ({key: share}, {vowel: share}) candidates in order, used instead of the plain vowel mix when every key
# is there and no mouth expression of the character uses it (expressions keep their own keys, so Pout stays on Mint,
# whose only pout key is mouthPucker).
REAL_KEYS = character_profile.MOUTH_REAL_KEYS
SHAPE_ROWS = (("A", "I", "U", "E", "O"), ("MBP", "FV", "WQ"), ("CH", "L", "S"))
# id, button text, tooltip, candidate key sets in order of preference (every key of a set must exist)
EXPRESSIONS = character_profile.MOUTH_EXPRESSIONS
_SHAPE = {entry[0]: entry for entry in SHAPES}
_EXPRESSION = {entry[0]: entry for entry in EXPRESSIONS}
ON = 0.02   # a slider above this counts as used when the panel lights the button of what is on the face


# ---------------------------------------------------------------- what the buttons do on a character
def palette_for(names, game=""):
    """What the buttons do on a character whose face sliders have these shape key names (no bpy needed), or None
    when it has no mouth key: {"shapes": {id: {key: value at Amount 1}}, "shape_keys": [keys the shapes set],
    "expressions": {id: (key, ...)}, "expression_keys": [...], "mixes": {id: {vowel: share}} (the vowel part of
    each shape), "real": {id: (real lip keys a consonant uses, REAL_KEYS)}}. Keys that break the mesh on `game`
    (character_profile; "" = every game's list) are never used."""
    names = character_profile.safe_face_keys(names, game)
    keys = lipsync.mouth_keys_for(names)
    if keys["OPEN"] is None:
        return None
    vowel_keys = {keys[v] for v in VOWELS if keys[v]} | {keys["OPEN"]}
    expressions = _expressions(names, vowel_keys)
    taken = {key for found in expressions.values() for key in found} | vowel_keys
    find = character_profile.key_finder(names)
    shapes, mixes, real = {}, {}, {}
    for shape_id, _text, _tip, mix in SHAPES:
        values = {}
        for candidate, vowels in REAL_KEYS.get(shape_id, ()):
            found = {find(name): share for name, share in candidate.items()}
            if all(found) and not set(found) & taken:
                values, mix = dict(found), vowels
                real[shape_id] = tuple(found)
                break
        for vowel, share in mix.items():
            name = keys[vowel] or keys["OPEN"]
            if keys[vowel] is None:
                share *= lipsync.OPENNESS[vowel]
            values[name] = min(1.0, values.get(name, 0.0) + share)
        shapes[shape_id] = values
        mixes[shape_id] = dict(mix)
    shape_keys = sorted(vowel_keys | {key for found in real.values() for key in found})
    return {"shapes": shapes, "shape_keys": shape_keys, "expressions": expressions,
            "expression_keys": sorted({key for found in expressions.values() for key in found}),
            "mixes": mixes, "real": real}


def _expressions(names, shape_keys):
    exact = set(names)
    lower = {name.strip().lower(): name for name in names}
    expressions = {}
    for expression_id, _text, _tip, choices in EXPRESSIONS:
        for choice in choices:
            found = [want if want in exact else lower.get(want.strip().lower()) for want in choice]
            if all(found) and not set(found) & set(shape_keys):   # never a key the shapes set too
                expressions[expression_id] = tuple(found)
                break
    return expressions


def expressions_for(names, game=""):
    """{id: (key, ...)} of everything on a character with these shape key names that means the same in every game:
    the mouth expressions (also without mouth vowel keys) and the semantic face controls of Q-16 (blinks, eyes,
    brows, look, the surprised mouth: character_profile.face_controls). Copy Motion matches two characters of
    different games with it, id by id. Unsafe keys (character_profile) are never used, nor the mouth's vowel keys."""
    names = character_profile.safe_face_keys(names, game)
    keys = lipsync.mouth_keys_for(names)
    vowel_keys = {keys[v] for v in VOWELS if keys[v]} | ({keys["OPEN"]} if keys["OPEN"] else set())
    found = _expressions(names, vowel_keys)
    for control_id, control in character_profile.face_controls(names, game).items():
        if not set(control) & vowel_keys:
            found.setdefault(control_id, control)
    return found


_palettes = {}
_plans = {}


def palette(rig):
    """palette_for the character's face sliders (cached: the panel asks on every redraw)."""
    if rig is None or not face_sliders.is_set_up(rig):
        return None
    cache = (tuple(face_sliders.names(rig)), character_profile.game_of(rig))
    if cache not in _palettes:
        if len(_palettes) > 16:
            _palettes.clear()
        _palettes[cache] = palette_for(*cache)
    return _palettes[cache]


def _value(home, name):
    return float(home.get(face_sliders.prop_name(name), 0.0))


def _fits(values, mix, scale):
    return all(abs(value - mix.get(name, 0.0) * scale) < ON for name, value in values.items())


def active_shape(rig, found=None, amount=None):
    """The shape on the face now, or "". Shapes made at `amount` are looked for first: on a character whose
    vowels all borrow one open key, I (that key at 45 %) is also A at Amount 0.45."""
    found = found or palette(rig)
    if found is None:
        return ""
    home = face_sliders.owner(rig)
    values = {name: _value(home, name) for name in found["shape_keys"]}
    if all(value < ON for value in values.values()):
        return "MBP"
    shapes = [(shape_id, mix) for shape_id, mix in found["shapes"].items() if mix]
    if amount:
        for shape_id, mix in shapes:
            if _fits(values, mix, amount):
                return shape_id
    for shape_id, mix in shapes:
        biggest = max(mix, key=mix.get)
        scale = values[biggest] / mix[biggest]
        if scale > 0.05 and _fits(values, mix, scale):
            return shape_id
    return ""


def active_expression(rig, found=None):
    """The expression on the face now, or ""."""
    found = found or palette(rig)
    if found is None:
        return ""
    home = face_sliders.owner(rig)
    values = {name: _value(home, name) for name in found["expression_keys"]}
    for expression_id, keys in found["expressions"].items():
        if all(values[k] > ON for k in keys) and all(v < ON for k, v in values.items() if k not in keys):
            return expression_id
    return ""


def jaw_plan(context, rig, open_key):
    """mouth_follow.plan for the character, measured once per session (it reads the meshes)."""
    cache = (rig.as_pointer(), rig.name, open_key)
    if cache not in _plans:
        _plans[cache] = mouth_follow.plan(context, rig, open_key)
    return _plans[cache]


def _write(rig, home, values, frame, key, channels=None):
    """Set the sliders (and jaw `channels` {(path, index): value}); with `key`, key them at `frame` as the user's
    own keys (keyops, no feature: a lipsync's Update or Clear never deletes them)."""
    keys = keyops.Writer(rig, None) if key else None
    for name, value in values.items():
        prop = face_sliders.prop_name(name)
        if prop not in home:
            continue
        home[prop] = float(value)
        if keys is not None:
            keys.keys(face_sliders.slider_path(rig, prop), 0, [frame], [float(value)], group="Face")
    for (path, index), value in (channels or {}).items():
        mouth_follow.set_channel(rig, path, index, float(value))
        if keys is not None:
            keys.keys(path, index, [frame], [float(value)], group="Face")
    if keys is not None:
        keys.commit()


def apply_shape(context, rig, shape_id, amount=1.0, key=True, jaw=1.0):
    """Pose the mouth as `shape_id` (keyed at the current frame when `key`). Returns how the jaw followed
    (mouth_follow plan kind) or "off"."""
    found = palette(rig)
    mix = found["shapes"][shape_id]
    frame = context.scene.frame_current
    values = {name: mix.get(name, 0.0) * amount for name in found["shape_keys"]}
    opening = sum(share * mouth_follow.JAW[vowel] for vowel, share in found["mixes"][shape_id].items())
    channels = {}
    kind = "off"
    if jaw > 0.0:
        follow = jaw_plan(context, rig, lipsync.mouth_keys(rig)["OPEN"])
        kind = follow["kind"]
        drop = min(1.5, opening * amount * jaw)
        if kind == "shape":
            for name in follow["keys"]:
                values[name] = min(1.0, drop)
        channels = mouth_follow.channel_values(follow, [drop])
    _write(rig, face_sliders.owner(rig), values, frame, key,
           {channel: float(column[0]) for channel, column in channels.items()})
    rig.update_tag()
    return kind


def apply_expression(context, rig, expression_id, amount=1.0, key=True):
    """Put `expression_id` on the mouth, or take it off when it is on already at this Amount. Every other
    expression goes off. Returns True when it is on afterwards."""
    found = palette(rig)
    keys = found["expressions"][expression_id]
    home = face_sliders.owner(rig)
    off = active_expression(rig, found) == expression_id and all(abs(_value(home, k) - amount) < ON for k in keys)
    values = {name: (amount if name in keys and not off else 0.0) for name in found["expression_keys"]}
    _write(rig, home, values, context.scene.frame_current, key)
    rig.update_tag()
    return not off


# ---------------------------------------------------------------- panel
def draw(layout, context, rig):
    """The mouth box of Face & mouth (animate_sections.draw_face)."""
    found = palette(rig)
    if found is None:
        return
    scene = context.scene
    box = layout.box()
    activity.draw_wrapped(box, context, "SHAPEKEY_DATA", "Mouth: one click sets the whole mouth")
    row = box.row(align=True)
    row.prop(scene, "ky_mouth_amount", slider=True)
    toggle = row.row(align=True)
    toggle.ui_units_x = 3.2
    autokey.draw(toggle, context)   # U-05: Blender's own Auto-key, the one switch for face, hands and mouth
    shape_on = active_shape(rig, found, scene.ky_mouth_amount)
    column = box.column(align=True)
    for shape_row in SHAPE_ROWS:
        line = column.row(align=True)
        for shape_id in shape_row:
            button = line.operator("kyoushvi.mouth_shape", text=_SHAPE[shape_id][1], depress=shape_id == shape_on)
            button.shape = shape_id
    available = [entry for entry in EXPRESSIONS if entry[0] in found["expressions"]]
    if not available:
        return
    expression_on = active_expression(rig, found)
    box.label(text="Expression")
    grid = box.grid_flow(row_major=True, columns=4, even_columns=True, even_rows=True, align=True)
    for expression_id, text, _tip, _choices in available:   # a short last row keeps the same button width
        button = grid.operator("kyoushvi.mouth_expression", text=text, depress=expression_id == expression_on)
        button.expression = expression_id


# ---------------------------------------------------------------- Blender glue
class _MouthOperator(Operator):
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return palette(pm.current_rig(context)) is not None


def _uses(mix):
    return ", ".join("%s %d%%" % (name, round(value * 100)) for name, value in sorted(mix.items())) or "all at 0"


class KYOUSHVI_OT_MouthShape(_MouthOperator):
    bl_idname = "kyoushvi.mouth_shape"
    bl_label = "Mouth Shape"
    bl_description = ("Set the whole mouth to this shape in one click (all mouth sliders at once). With Key on, "
                      "it is keyed at the current frame, so it stays there")

    shape: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        entry = _SHAPE.get(properties.shape)
        if entry is None:
            return cls.bl_description
        found = palette(pm.current_rig(context))
        uses = _uses(found["shapes"][entry[0]]) if found else ""
        if found and entry[0] in found["real"]:
            uses += " (real lip key: %s)" % ", ".join(found["real"][entry[0]])
        elif found and entry[0] in REAL_KEYS:
            uses += " (a mix of the vowel keys: this character has no lip key for it)"
        return "%s.\n%s.\nOn this character: %s" % (entry[2], cls.bl_description, uses)

    def execute(self, context):
        if self.shape not in _SHAPE:
            self.report({"WARNING"}, "Unknown mouth shape '%s'" % self.shape)
            return {"CANCELLED"}
        scene = context.scene
        apply_shape(context, pm.current_rig(context), self.shape, scene.ky_mouth_amount, autokey.is_on(context),
                    scene.ky_lipsync_jaw)
        return {"FINISHED"}


class KYOUSHVI_OT_MouthExpression(_MouthOperator):
    bl_idname = "kyoushvi.mouth_expression"
    bl_label = "Mouth Expression"
    bl_description = ("Put this expression on the mouth (another one goes off; click the lit one again to take it "
                      "off). It adds to the mouth shapes, so the character can smile while it talks. With Key on, "
                      "it is keyed at the current frame")

    expression: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        entry = _EXPRESSION.get(properties.expression)
        if entry is None:
            return cls.bl_description
        found = palette(pm.current_rig(context))
        keys = found["expressions"].get(entry[0], ()) if found else ()
        return "%s.\n%s.\nOn this character: %s" % (entry[2], cls.bl_description, ", ".join(keys) or "no key")

    def execute(self, context):
        rig = pm.current_rig(context)
        if self.expression not in palette(rig)["expressions"]:
            self.report({"WARNING"}, "This character has no shape key for '%s'" % self.expression.title())
            return {"CANCELLED"}
        scene = context.scene
        apply_expression(context, rig, self.expression, scene.ky_mouth_amount, autokey.is_on(context))
        return {"FINISHED"}


@persistent
def _forget(_dummy=None):
    """Another file: its characters are other objects, measure their jaws again."""
    _plans.clear()
    _palettes.clear()


_CLASSES = (KYOUSHVI_OT_MouthShape, KYOUSHVI_OT_MouthExpression)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    bpy.types.Scene.ky_mouth_amount = FloatProperty(
        name="Amount", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
        description="How far the mouth buttons move the mouth (1 = the full shape, 0.5 = half way)")
    # U-05: the old Key toggle is now a view of Blender's Auto-key (one switch; nothing of its own is stored)
    bpy.types.Scene.ky_mouth_key = autokey.mirror()
    if _forget not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_forget)


def unregister():
    if _forget in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_forget)
    for name in ("ky_mouth_amount", "ky_mouth_key"):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    _forget()
