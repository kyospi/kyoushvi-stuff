# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R4 mouth buttons: one click poses the whole mouth (shapes A..O, M B P, F V ...) or puts on an expression.

Checks which keys the buttons use for each game's naming (lists taken from the test characters), what a click
writes and keys on a synthetic character (jaw bone included), the panel, and, when the harness results exist
(E:\\Keshii\\Dev\\test-runs, not in the repo), the six test characters (opened read-only, never saved).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r4_mouth_blender.py
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import anim_utils, animate_sections, face_sliders, lipsync, mouth_shapes  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

# ---------------------------------------------------------------- which keys, per game (no Blender data needed)
WUWA = ["Pupil_Up", "B_Anger", "E_Close", "E_Smile_L", "Aa", "A", "E", "I", "O", "U", "M_Smile_R", "M_Smile_L",
        "M_Ennui_R", "M_Ennui_L", "M_OpenSmall", "M_Laugh", "M_Scared", "M_ScaredTooth", "M_Anger", "M_Trapezoid",
        "M_O", "M_A", "M_Nutcracker", "S_01"]
NANALLY = ["TD_Scale", "EL_Happy_l_CLO", "jawOpen", "jawOpen_Happy_01_OP", "jawOpen_Angry_01_CLO",
           "jawOpen_CatMouth_CLO", "TD_LickMouth_R", "TD_LickMouth_C", "mouthRollUpper", "mouthPucker", "TD_Pout",
           "jawOpen_a", "jawOpen_yi", "jawOpen_wu", "jawOpen_ei", "jawOpen_o", "maozuixiao", "maozui", "weixiao",
           "daxiao", "LPSmouthSmile", "beishang", "buman_zui", "fennu", "fennu_zui"]
MINT = ["jawOpen", "jawOpen_Happy_01_OP", "TD_LickMouth_R", "mouthPucker", "jawOpen_a", "jawOpen_yi", "jawOpen_wu",
        "jawOpen_ei", "jawOpen_o", "weixiao", "daxiao", "daxiao_zui", "LPSmouthSmile", "beishang", "fennu_zui",
        "deyi", "deyi_zui"]
ENDFIELD = ["Blink", "A", "I", "U", "E", "O", "eye_happy_m_R", "mouth_happy_s", "mouth_happy_m", "mouth_happy_l",
            "mouth_laugh_a", "mouth_sad_m", "mouth_angry_m", "mouth_tsundere_a", "mouth_confidence_a",
            "mouth_a_normal", "mouth_o_normal"]
PMX = ["Eye_Ha", "Mouth_A01", "Mouth_Smile01", "Mouth_Neko01", "Mouth_Smile02", "Mouth_Open01", "Mouth_A02", "ん",
       "▲", "∧", "ワ", "Mouth_Neko02", "ω□", "Mouth_Doya01", "にやり２", "にっこり", "口横広げ", "真面目"]
EXPECTED = {
    "WuWa": (WUWA, {"SMILE": ("M_Smile_L", "M_Smile_R"), "GRIN": ("M_Laugh",), "SAD": ("M_Ennui_L", "M_Ennui_R"),
                    "ANGRY": ("M_Anger",), "SMIRK": ("M_Smile_L",)}),
    "NTE Nanally": (NANALLY, {"SMILE": ("LPSmouthSmile",), "GRIN": ("daxiao",), "SAD": ("beishang",),
                              "ANGRY": ("fennu_zui",), "POUT": ("buman_zui",), "CAT": ("maozui",),
                              "TONGUE": ("TD_LickMouth_R",)}),
    "NTE Mint": (MINT, {"SMILE": ("LPSmouthSmile",), "GRIN": ("daxiao_zui",), "SAD": ("beishang",),
                        "ANGRY": ("fennu_zui",), "POUT": ("mouthPucker",), "SMIRK": ("deyi_zui",),
                        "TONGUE": ("TD_LickMouth_R",)}),
    "Endfield": (ENDFIELD, {"SMILE": ("mouth_happy_m",), "GRIN": ("mouth_laugh_a",), "SAD": ("mouth_sad_m",),
                            "ANGRY": ("mouth_angry_m",), "POUT": ("mouth_tsundere_a",),
                            "SMIRK": ("mouth_confidence_a",)}),
    "AKE PMX": (PMX, {"SMILE": ("にっこり",), "GRIN": ("ワ",), "SAD": ("∧",), "CAT": ("Mouth_Neko02",),
                      "SMIRK": ("にやり２",)}),
}
for game, (names, expected) in EXPECTED.items():
    found = mouth_shapes.palette_for(names)
    check("R4 %s: the expressions use the keys picked from the renders" % game,
          found is not None and found["expressions"] == expected, found and found["expressions"])
    check("R4 %s: every mouth shape has keys (M B P: none, all closed)" % game,
          found is not None and set(found["shapes"]) == {s[0] for s in mouth_shapes.SHAPES}
          and found["shapes"]["MBP"] == {} and all(found["shapes"][s] for s in found["shapes"] if s != "MBP"),
          found and found["shapes"])
    check("R4 %s: no expression shares a key with the shapes" % game,
          found is not None and not set(found["expression_keys"]) & set(found["shape_keys"]),
          found and (found["expression_keys"], found["shape_keys"]))
broken = {"TD_Pout", "jawOpen_Angry_01_CLO", "jawOpen_CatMouth_CLO"}
check("R4 keys whose meshes break are never used (TD_Pout, jawOpen_Angry/CatMouth_CLO)",
      not broken & set(mouth_shapes.palette_for(NANALLY)["expression_keys"]))
wuwa = mouth_shapes.palette_for(WUWA)
check("R4 the consonant shapes are mixes of the vowel keys (L TH = A 45 % + E 25 %)",
      wuwa["shapes"]["L"] == {"A": 0.45, "E": 0.25} and wuwa["shapes"]["A"] == {"A": 1.0}
      and wuwa["shape_keys"] == ["A", "E", "I", "O", "U"], wuwa["shapes"])
pmx = mouth_shapes.palette_for(PMX)
check("R4 a character with only an open key borrows it for every vowel, less open (as lipsync)",
      pmx["shape_keys"] == ["Mouth_A01"] and abs(pmx["shapes"]["I"]["Mouth_A01"] - 0.45) < 1e-9
      and abs(pmx["shapes"]["O"]["Mouth_A01"] - 0.8) < 1e-9, pmx["shapes"])
check("R4 a character without mouth keys gets no buttons", mouth_shapes.palette_for(["Blink", "Brow_Up"]) is None)

# ---------------------------------------------------------------- a synthetic character with a jaw bone
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
MOUTH = (0.0, -0.07, 1.45)


def make_character():
    rig = bpy.data.objects.new("MouthRig", bpy.data.armatures.new("MouthRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    head = rig.data.edit_bones.new("head")
    head.head, head.tail = (0.0, 0.0, 1.40), (0.0, 0.0, 1.60)
    jaw = rig.data.edit_bones.new("jaw")
    jaw.head, jaw.tail, jaw.parent = (0.0, -0.035, 1.462), (0.0, -0.072, 1.438), head
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.pose.bones["jaw"].rotation_mode = "XYZ"
    x0, y0, z0 = MOUTH
    parts, verts = {}, []
    for part, z, y in (("upper", z0 + 0.002, y0), ("lower", z0 - 0.002, y0), ("chin", z0 - 0.012, y0 + 0.002)):
        parts[part] = list(range(len(verts), len(verts) + 5))
        verts += [(x0 + dx, y, z) for dx in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    faces = []
    for top, bottom in (("upper", "lower"), ("lower", "chin")):
        a, b = parts[top], parts[bottom]
        faces += [(a[i], a[i + 1], b[i + 1], b[i]) for i in range(4)]
    mesh = bpy.data.meshes.new("MouthFace")
    mesh.from_pydata(verts, [], faces)
    face = bpy.data.objects.new("MouthFace", mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    face.vertex_groups.new(name="head").add(parts["upper"], 1.0, "REPLACE")
    face.vertex_groups.new(name="jaw").add(parts["lower"] + parts["chin"], 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    moves = {"A": -0.004, "I": -0.001, "U": -0.0015, "E": -0.0025, "O": -0.003,
             "M_Smile_L": 0.001, "M_Smile_R": 0.001, "M_Laugh": -0.003}
    for name, dz in moves.items():
        block = face.shape_key_add(name=name, from_mix=False)
        for index in parts["lower"]:
            block.data[index].co.z += dz
    return rig


rig = make_character()
scene.ky_character = rig
check("R4 before Face Sliders the buttons cannot run", not bpy.ops.kyoushvi.mouth_shape.poll())
face_sliders.set_up(scene, rig)
check("R4 the character is the one the panel works on", pm.current_rig(bpy.context) == rig)
home = face_sliders.owner(rig)


def value(name):
    return round(float(home[face_sliders.prop_name(name)]), 4)


def keys_at(frame, prefix='["kyf_'):
    return sorted(c.data_path.split('["kyf_')[-1].rstrip('"]') for c in anim_utils.action_fcurves(rig)
                  if prefix in c.data_path and any(abs(p.co.x - frame) < 1e-4 for p in c.keyframe_points))


def jaw_keys_at(frame):
    return [c for c in anim_utils.action_fcurves(rig) if c.data_path == 'pose.bones["jaw"].rotation_euler'
            and any(abs(p.co.x - frame) < 1e-4 for p in c.keyframe_points)]


scene.ky_mouth_amount, scene.ky_mouth_key = 1.0, True
# U-05 (UX-09): the mouth's Key is Blender's own Auto-key (one switch for face, hands and mouth), not a toggle of
# its own that defaults to on: setting it on must turn Blender's Auto-key on
check("R4 settings: Amount 0..1 (default 1), Key is Blender's Auto-key (on here)",
      bpy.types.Scene.bl_rna.properties["ky_mouth_amount"].default == 1.0
      and scene.tool_settings.use_keyframe_insert_auto is True and scene.ky_mouth_key is True)
scene.frame_set(10)
result = bpy.ops.kyoushvi.mouth_shape(shape="A")
check("R4 A: one click sets every vowel slider (A 1, the rest 0)",
      result == {"FINISHED"} and [value(v) for v in "AIUEO"] == [1.0, 0.0, 0.0, 0.0, 0.0],
      [value(v) for v in "AIUEO"])
check("R4 A: all five vowel sliders are keyed at the current frame", keys_at(10) == ["A", "E", "I", "O", "U"],
      keys_at(10))
jaw_open = rig.pose.bones["jaw"].rotation_euler[0]
check("R4 A: the jaw bone opens with it and is keyed (Jaw Follow)",
      abs(jaw_open) > 0.05 and len(jaw_keys_at(10)) == 1, (round(jaw_open, 3), jaw_keys_at(10)))
scene.frame_set(14)
bpy.ops.kyoushvi.mouth_shape(shape="L")
check("R4 L TH: A 45 % + E 25 %, keyed", [value(v) for v in "AIUEO"] == [0.45, 0.0, 0.0, 0.25, 0.0]
      and keys_at(14) == ["A", "E", "I", "O", "U"], [value(v) for v in "AIUEO"])
scene.frame_set(20)
bpy.ops.kyoushvi.mouth_shape(shape="MBP")
check("R4 M B P: the mouth and jaw close", all(value(v) == 0.0 for v in "AIUEO")
      and abs(rig.pose.bones["jaw"].rotation_euler[0]) < 1e-6 and len(jaw_keys_at(20)) == 1)
scene.frame_set(10)
check("R4 the keys play back: frame 10 is A again", value("A") == 1.0 and abs(
    rig.pose.bones["jaw"].rotation_euler[0] - jaw_open) < 1e-5, value("A"))
lit = []
for frame in (10, 14, 20):
    scene.frame_set(frame)
    lit.append(mouth_shapes.active_shape(rig, amount=1.0))
check("R4 the lit button follows the frame (A at 10, L TH at 14, M B P at 20)", lit == ["A", "L", "MBP"], lit)
scene.frame_set(24)
scene.ky_mouth_amount = 0.5
bpy.ops.kyoushvi.mouth_shape(shape="O")
check("R4 Amount 0.5: O half way, and its button is lit",
      value("O") == 0.5 and mouth_shapes.active_shape(rig, amount=0.5) == "O", value("O"))
scene.ky_mouth_amount = 1.0
scene.frame_set(30)
bpy.ops.kyoushvi.mouth_shape(shape="I")
check("R4 I: keyed at frame 30 like the others", keys_at(30) == ["A", "E", "I", "O", "U"] and value("I") == 1.0)
scene.ky_mouth_key = False
scene.frame_set(32)
bpy.ops.kyoushvi.mouth_shape(shape="U")
check("R4 Key off: the click shows the shape without keying it", value("U") == 1.0 and keys_at(32) == [],
      keys_at(32))
scene.ky_mouth_key = True

# expressions: a separate layer
scene.frame_set(10)
bpy.ops.kyoushvi.mouth_expression(expression="SMILE")
check("R4 Smile: both smile keys on and keyed, the A shape stays",
      value("M_Smile_L") == 1.0 and value("M_Smile_R") == 1.0 and value("A") == 1.0
      and set(keys_at(10)) >= {"M_Smile_L", "M_Smile_R", "M_Laugh"}, keys_at(10))
check("R4 Smile is the lit expression", mouth_shapes.active_expression(rig) == "SMILE")
bpy.ops.kyoushvi.mouth_expression(expression="GRIN")
check("R4 Grin replaces Smile", value("M_Laugh") == 1.0 and value("M_Smile_L") == 0.0
      and mouth_shapes.active_expression(rig) == "GRIN")
bpy.ops.kyoushvi.mouth_expression(expression="SMIRK")
check("R4 Smirk: one side only (WuWa M_Smile_L), lit as Smirk not Smile",
      value("M_Smile_L") == 1.0 and value("M_Smile_R") == 0.0 and mouth_shapes.active_expression(rig) == "SMIRK")
bpy.ops.kyoushvi.mouth_expression(expression="SMIRK")
check("R4 clicking the lit expression again takes it off",
      value("M_Smile_L") == 0.0 and mouth_shapes.active_expression(rig) == "", value("M_Smile_L"))
result = bpy.ops.kyoushvi.mouth_expression(expression="TONGUE")
check("R4 an expression the character has no key for is refused with a message", result == {"CANCELLED"})

# over lipsync keys: one frame is replaced, the rest stays
values = [0.2 + 0.03 * i for i in range(21)]
lipsync.write_curve(rig, face_sliders.slider_path(rig, face_sliders.prop_name("U")), 0,
                    __import__("numpy").array(values), 40, tolerance=0.0)
scene.frame_set(45)
before = value("U")
scene.frame_set(50)
bpy.ops.kyoushvi.mouth_shape(shape="E")
scene.frame_set(50)
at_50 = (value("U"), value("E"))
scene.frame_set(45)
check("R4 over lipsync keys: the clicked frame takes the shape, other frames keep their keys",
      at_50 == (0.0, 1.0) and abs(value("U") - before) < 0.02, (at_50, before, value("U")))

# panel
class FakeLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"operators": [], "props": [], "depressed": []}

    def operator(self, idname, depress=False, text="", **_kwargs):
        self.log["operators"].append((idname, text))
        if depress:
            self.log["depressed"].append(text)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def panel(self, *_args, **_kwargs):   # open "More" fold (Mouth shapes & raw sliders live in More per U-02 B3)
        return FakeLayout(self.log), FakeLayout(self.log)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


scene.frame_set(14)
layout = FakeLayout()
animate_sections.draw_face(layout, bpy.context)
shape_texts = [text for idname, text in layout.log["operators"] if idname == "kyoushvi.mouth_shape"]
expression_texts = [text for idname, text in layout.log["operators"] if idname == "kyoushvi.mouth_expression"]
check("R4 panel: 11 shape buttons in chart order", shape_texts == [
    "A", "I", "U", "E", "O", "M B P", "F V", "W Q", "CH SH", "L TH", "S T K"], shape_texts)
check("R4 panel: only the expressions this character has", expression_texts == ["Smile", "Grin", "Smirk"],
      expression_texts)
check("R4 panel: Amount and Auto-key (Blender's own setting, U-05), and the shape on this frame is lit",
      {"ky_mouth_amount", "use_keyframe_insert_auto"} <= set(layout.log["props"])
      and [text for text in layout.log["depressed"] if text in shape_texts] == ["L TH"],
      (layout.log["props"], layout.log["depressed"]))
check("R4 panel: the mouth buttons come before the long slider list",
      layout.log["props"].index("ky_mouth_amount") < layout.log["props"].index("ky_face_category"))
tip = mouth_shapes.KYOUSHVI_OT_MouthShape.description(bpy.context, SimpleNamespace(shape="L"))
# Q-16 (SECONDARY-16): L TH is a vowel mix, so its tooltip says it is an approximation and never promises a tongue
check("R4 tooltip says what the shape is for (an approximation) and what it sets on this character",
      "approximation" in tip and "tongue up" not in tip and "A 45%" in tip and "E 25%" in tip, tip)

# ---------------------------------------------------------------- the test characters (if present)
HARNESS = Path(r"E:\Keshii\Dev\test-runs")
CHARACTERS = {"Changli": ("WUTHERING_WAVES/Changli_result.blend", {"SMILE", "GRIN", "SAD", "ANGRY", "SMIRK"}),
              "Yvonne": ("ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
                         {"SMILE", "GRIN", "SAD", "ANGRY", "POUT", "SMIRK"}),
              "Laevatain": ("runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend", {"SMILE", "GRIN", "SAD", "CAT", "SMIRK"}),
              "Nanally": ("NEVERNESS_TO_EVERNESS/Nanally_result.blend",
                          {"SMILE", "GRIN", "SAD", "ANGRY", "POUT", "CAT", "TONGUE"}),
              "Mint": ("runs2/NTE_MINT_SWIMSUIT/Mint_result.blend",
                       {"SMILE", "GRIN", "SAD", "ANGRY", "POUT", "SMIRK", "TONGUE"})}
if os.environ.get("R4_SKIP_HARNESS") or not HARNESS.is_dir():
    print("SKIP harness characters (no %s)" % HARNESS)
else:
    for name, (relative, expected) in CHARACTERS.items():
        path = HARNESS / relative
        if not path.is_file():
            print("SKIP %s (no %s)" % (name, path))
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        rig = pm.find_characters(scene)[0]
        scene.ky_character = rig
        face_sliders.set_up(scene, rig)
        found = mouth_shapes.palette(rig)
        scene.frame_set(scene.frame_start)
        shape = bpy.ops.kyoushvi.mouth_shape(shape="A")
        expression = bpy.ops.kyoushvi.mouth_expression(expression=sorted(expected)[0])
        home = face_sliders.owner(rig)
        opened = max(float(home[face_sliders.prop_name(k)]) for k in found["shapes"]["A"])
        check("R4 %s: %s; A opens the mouth and an expression goes on" % (name, ", ".join(sorted(expected))),
              set(found["expressions"]) == expected and shape == expression == {"FINISHED"} and opened > 0.5,
              (sorted(found["expressions"]), shape, expression, opened))

failed = [name for name, ok in RESULTS if not ok]
print("R4 mouth: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
