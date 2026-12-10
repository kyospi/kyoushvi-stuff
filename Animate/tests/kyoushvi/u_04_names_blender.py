# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-04 human names and glossary, in Blender (spec docs/kyoushvi/specs/U-04.md).

1. Identifiers: every kyoushvi.* operator, ky_* property and enum item identifier of the add-on before U-04
   (tests/kyoushvi/data/u_04_rna_identifiers.json, read from commit cb48875) is still there, enum items in the same
   order; an old file's Feel, dance style and breeze settings load unchanged and show the new labels.
2. String table (docs/kyoushvi/GLOSSARY.md, audit UX-13 verify): each glossary term is on one row; every identifier
   a row lists shows its term; a retired word shows only inside a term that contains it; no two operators share a
   label; in one sidebar section no enum item label repeats another enum's item label.
3. Display name (UX-11): the picker, the card and the Activity line say "Changli" for a WuWa rig stamped
   "R2T1Changlimd10011"; the name typed on the card wins, survives save/reload, and clearing it gives the rule back;
   the rig, its objects and rig["gacha_character"] keep their names.
4. Face sliders: the slider list shows the plain label (Blink, Look left, ...), the raw shape key name stays in the
   tooltip, the search finds both.
5. Harness (R16_SKIP_HARNESS=1 skips it; opened read-only, never saved): 80 % or more of the face sliders of Changli,
   Yvonne and Nanally show a plain label in the slider list, and the picker names them.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_04_names_blender.py
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="u_04_names_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, u_04_rna  # noqa: E402
from qa.x_03_sidebar import RecordingLayout  # noqa: E402

FRIENDLY_SHARE = 0.80   # ROADMAP U-04 / UX-11 verify
HARNESS = Path(os.environ.get("ANIMATE_HARNESS", "E:/Keshii/Dev/test-runs"))
REAL = {"Changli": "WUTHERING_WAVES/Changli_result.blend", "Yvonne": "ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
        "Nanally": "NEVERNESS_TO_EVERNESS/Nanally_result.blend"}
failures = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" - %s" % (detail,)) if detail != "" else ""))
    if not ok:
        failures.append(name)


invariants.enable_addon()
from setup_wizard.kyoushvi import (activity, animate_sections, animate_ui, character, character_profile,  # noqa: E402
                                   face_sliders, hooks)
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

# ---------------------------------------------------------------- 1. identifiers
before = json.loads((ROOT / "tests/kyoushvi/data/u_04_rna_identifiers.json").read_text(encoding="utf-8"))
now = u_04_rna.identifiers()
check("U04-1a every operator id from before U-04 is still registered (%d)" % len(before["operators"]),
      not set(before["operators"]) - set(now["operators"]), sorted(set(before["operators"]) - set(now["operators"])))
check("U04-1b every ky_* property from before U-04 is still there (%d)" % len(before["properties"]),
      not set(before["properties"]) - set(now["properties"]),
      sorted(set(before["properties"]) - set(now["properties"])))
DYNAMIC = ("Scene.ky_character_choice", "WindowManager.ky_character_choice")   # items are the scene's characters
moved = {key: (items, now["enums"].get(key)) for key, items in before["enums"].items()
         if key not in DYNAMIC and (now["enums"].get(key) or [])[:len(items)] != items}   # new items may follow (X-11)
check("U04-1c every enum keeps its item identifiers in the same order (%d enums)" % len(before["enums"]), not moved,
      moved)

scene = bpy.context.scene
scene.ky_spring_preset_hair, scene.ky_spring_preset, scene.ky_bounce_style = "SOFT", "HAIR", "SWAY"
scene.ky_sway_strength = 1.7
old_file = WORK / "old_settings.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(old_file), copy=True)
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.wm.open_mainfile(filepath=str(old_file))
scene = bpy.context.scene


def enum_label(owner, prop):
    return owner.bl_rna.properties[prop].enum_items[getattr(owner, prop)].name


check("U04-1d a saved file keeps Feel, dance style and breeze strength, and shows them by their new names",
      (scene.ky_spring_preset_hair, scene.ky_spring_preset, scene.ky_bounce_style) == ("SOFT", "HAIR", "SWAY")
      and abs(scene.ky_sway_strength - 1.7) < 1e-6
      and (enum_label(scene, "ky_spring_preset_hair"), enum_label(scene, "ky_spring_preset"),
           enum_label(scene, "ky_bounce_style")) == ("Floaty", "Lively", "Lean"),
      (scene.ky_spring_preset_hair, enum_label(scene, "ky_spring_preset_hair"), scene.ky_bounce_style))

# ---------------------------------------------------------------- 2. string table against the glossary
rows = []
for line in (ROOT / "docs/kyoushvi/GLOSSARY.md").read_text(encoding="utf-8").splitlines():
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if line.startswith("|") and len(cells) == 4 and cells[0] != "Term" and not set(cells[0]) <= set("-"):
        rows.append({"term": cells[0], "shown": [s.strip() for s in cells[2].split(";") if s.strip()],
                     "not": [s.strip() for s in cells[3].split(";") if s.strip()]})
table = u_04_rna.labels()
label_of = dict(table)
terms = [row["term"].lower() for row in rows]
check("U04-2a the glossary has its terms, each on one row (%d terms)" % len(rows),
      len(rows) >= 25 and len(set(terms)) == len(terms), [t for t in terms if terms.count(t) > 1])


def has_word(text, word):
    return re.search(r"(?<![A-Za-z])%s(?![A-Za-z])" % re.escape(word), text or "", re.IGNORECASE) is not None


wrong = []
for row in rows:
    for ident in row["shown"]:
        shown = label_of.get(ident)
        if shown is None or not has_word(shown, row["term"]):
            wrong.append((row["term"], ident, shown))
check("U04-2b every place the glossary lists shows the term (one concept, one label)", not wrong, wrong)
owner_rows = {ident: row for row in rows for ident in row["shown"]}
back = []
for row in rows:
    for word in row["not"]:
        for ident, text in table:
            if has_word(text, word):
                home = owner_rows.get(ident)
                if home is None or not has_word(home["term"], word):
                    back.append((word, ident, text))
check("U04-2c retired words (Sway, Bounce Style) show nowhere outside a term that contains them",
      not back, back)
ops = [(ident, text) for ident, text in table if ident.startswith("kyoushvi.")]
seen = {}
for ident, text in ops:
    seen.setdefault(text.lower(), []).append(ident)
twice = {text: idents for text, idents in seen.items() if len(idents) > 1}
check("U04-2d no two operators share a label (%d operators; Undo History and F3 tell them apart)" % len(ops),
      not twice, twice)
check("U04-2e the hair Sway is Breeze, the dance Sway is Lean, Make/Clear Bounce say Dance (D-4, UX-13)",
      (label_of["kyoushvi.add_sway"], label_of["kyoushvi.remove_sway"], label_of["Scene.ky_bounce_style:SWAY"],
       label_of["kyoushvi.make_bounce"], label_of["kyoushvi.clear_bounce"])
      == ("Make Breeze", "Clear Breeze", "Lean", "Make Dance", "Clear Dance"))

# ---------------------------------------------------------------- a character for the panels
rig = bpy.data.objects.new("RIG-R2T1Changlimd10011", bpy.data.armatures.new("RIG-R2T1Changlimd10011"))
scene.collection.objects.link(rig)
rig["gacha_game"], rig["gacha_character"] = "WUTHERING_WAVES", "R2T1Changlimd10011"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, head, tail, parent in (("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 1.0), (0, 0, 1.2), "root"),
                                 ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"),
                                 ("head", (0, 0, 1.5), (0, 0, 1.7), "chest")):
    bone = rig.data.edit_bones.new(name)
    bone.head, bone.tail = head, tail
    if parent:
        bone.parent = rig.data.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")
other = bpy.data.objects.new("YvonneRig", bpy.data.armatures.new("YvonneRig"))
scene.collection.objects.link(other)
other["gacha_game"], other["gacha_character"] = "ARKNIGHTS_ENDFIELD", "Yvonne"
FACE = ("E_Close", "E_Close.L", "E_Close.R", "Pupil_L", "Pupil_R", "Pupil_Up", "Pupil_Down", "M_Smile_L", "M_Smile_R",
        "A", "S_05")
mesh = bpy.data.meshes.new("Face")
mesh.from_pydata([(-0.03, -0.09, 1.6), (0.03, -0.09, 1.6), (0, -0.09, 1.57), (0, -0.09, 1.63)], [],
                 [(0, 2, 1), (0, 1, 3)])
face = bpy.data.objects.new("R2T1Changlimd10011_Face", mesh)
scene.collection.objects.link(face)
face.parent = rig
face.modifiers.new("Armature", "ARMATURE").object = rig
face.vertex_groups.new(name="head").add([0, 1, 2, 3], 1.0, "REPLACE")
face.shape_key_add(name="Basis")
for number, key_name in enumerate(FACE):
    block = face.shape_key_add(name=key_name, from_mix=False)
    block.data[number % 4].co.z += 0.002
    block.value = 0.0
scene.ky_character = rig
context = bpy.context

# ---------------------------------------------------------------- 3. display name
labels = sorted(item[1] for item in animate_ui._character_items(scene, context))
check("U04-3a the picker names the characters by their readable names (before: R2T1Changlimd10011)",
      labels == ["Changli", "Yvonne"], labels)
card = RecordingLayout()
animate_ui.KYOUSHVI_PT_AnimateCharacter.draw(SimpleNamespace(layout=card), context)
card_props = [event for event in card.events if event[0] == "prop" and event[1] == "ky_name"]
check("U04-3b the Character card shows the name as an editable field",
      len(card_props) == 1 and rig.ky_name == "Changli", (card_props, rig.ky_name))
hooks._report_scene(context, scene, None, [rig], ["the Look"])
lines = [activity.line_text(entry) for entry in activity.entries()][-3:]
check("U04-3c the setup's Activity line says Changli, not the model code",
      any("Changli got the Look" in line for line in lines) and not any("R2T1" in line for line in lines), lines)
rig.ky_name = "Changli (Shot 2)"
same = (rig.name, rig.data.name, rig["gacha_character"], face.name)
check("U04-3d a typed name wins in the picker and the rig keeps its own names",
      character.display_name(rig) == "Changli (Shot 2)"
      and "Changli (Shot 2)" in [item[1] for item in animate_ui._character_items(scene, context)]
      and same == ("RIG-R2T1Changlimd10011", "RIG-R2T1Changlimd10011", "R2T1Changlimd10011",
                   "R2T1Changlimd10011_Face"), (character.display_name(rig), same))
named_file = WORK / "named.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(named_file), copy=True)
bpy.ops.wm.open_mainfile(filepath=str(named_file))
scene, context = bpy.context.scene, bpy.context
rig = bpy.data.objects["RIG-R2T1Changlimd10011"]
check("U04-3e the typed name is saved with the file (rig['ky_display_name'])",
      rig.ky_name == "Changli (Shot 2)" and rig.get(character_profile.NAME_EDIT) == "Changli (Shot 2)")
rig.ky_name = ""
check("U04-3f clearing the name gives the rule's name back",
      rig.ky_name == "Changli" and character_profile.NAME_EDIT not in rig, rig.ky_name)
rig.ky_name = "Changli"
check("U04-3g typing the rule's own name stores nothing", character_profile.NAME_EDIT not in rig)

# ---------------------------------------------------------------- 4. face slider labels
face_sliders.set_up(scene, rig)
face_sliders.fill_list(rig)


def slider_texts(target):
    shown = {}
    for item in target.ky_face_items:
        layout = RecordingLayout()
        face_sliders.KYOUSHVI_UL_FaceSliders.draw_item(None, context, layout, target, item, 0, None, "", 0)
        texts = ([event[2] for event in layout.events if event[0] == "prop"]
                 or [event[1] for event in layout.events if event[0] == "label"])
        shown[item.name] = texts[0] if texts else None
    return shown


shown = slider_texts(rig)
check("U04-4a the slider list shows Q-16 names: Blink, Wink left, Look left, Look up",
      (shown.get("E_Close"), shown.get("E_Close.L"), shown.get("Pupil_L"), shown.get("Pupil_Up"))
      == ("Blink", "Wink left", "Look left", "Look up"), shown)
check("U04-4b a mouth expression key reads as the expression, a lone vowel as 'Vowel A', an unknown key stays raw",
      (shown.get("M_Smile_L") or "").startswith("Smile") and shown.get("A") == "Vowel A"
      and shown.get("S_05") == "S_05", shown)
home = face_sliders.owner(rig)
tips = [home.id_properties_ui(face_sliders.prop_name(name)).as_dict().get("description", "") for name in FACE]
check("U04-4c the raw shape key name stays in each slider's tooltip",
      all(name in tip for name, tip in zip(FACE, tips)), tips[:3])
scene.ky_face_category = "ALL"


def search(text):
    ul = SimpleNamespace(filter_name=text, bitflag_filter_item=1 << 30)
    flags, _order = face_sliders.KYOUSHVI_UL_FaceSliders.filter_items(ul, context, rig, "ky_face_items")
    return [item.name for item, flag in zip(rig.ky_face_items, flags) if flag]


found, found_raw = search("blink"), search("e_close")
check("U04-4d the slider search finds a slider by its plain label and by its shape key name",
      "E_Close" in found and set(found_raw) >= {"E_Close", "E_Close.L", "E_Close.R"}, (found, found_raw))

# ---------------------------------------------------------------- 2f. enums in one section
open_all = type("OpenAll", (), {"__contains__": lambda self, _name: True})()
props_by_name = {}
for _struct_name, struct in u_04_rna._structs():
    for prop in struct.bl_rna.properties:
        if prop.type == "ENUM" and not prop.is_enum_flag:
            props_by_name.setdefault(prop.identifier, prop)
clashes, judged = [], 0
for cls in animate_sections.SECTIONS:
    layout = RecordingLayout(open_folds=open_all)
    if getattr(cls, "tab", ""):
        animate_ui.show_tab(context, cls.tab)
    try:
        if not hasattr(cls, "poll") or cls.poll(context):
            cls.draw(SimpleNamespace(layout=layout), context)
    except Exception as error:  # noqa: BLE001 - a section that cannot draw on this toy rig is skipped, not judged
        print("SKIP section %s on the toy rig: %s" % (cls.bl_idname, error))
        continue
    judged += 1
    drawn = {event[1] for event in layout.events if event[0] in ("prop", "prop_enum") and event[1] in props_by_name}
    words = {}
    for name in drawn:
        item_set = tuple(sorted(item.name for item in props_by_name[name].enum_items))
        for item_name in item_set:
            words.setdefault(item_name.lower(), set()).add(item_set)
    clashes += [(cls.bl_idname, word) for word, sets in words.items() if len(sets) > 1]
check("U04-2f in one section no enum item label repeats another enum's item label (UX-13 verify; before: 'Hair' "
      "was both a Feel and an Apply To choice in Hair & cloth; %d sections)" % judged, not clashes and judged >= 8,
      clashes)

# ---------------------------------------------------------------- 5. harness characters (read-only)
if os.environ.get("R16_SKIP_HARNESS") or not all((HARNESS / rel).is_file() for rel in REAL.values()):
    print("SKIP harness characters (R16_SKIP_HARNESS or no %s)" % HARNESS)
else:
    total = friendly_total = 0
    for name, rel in REAL.items():
        bpy.ops.wm.open_mainfile(filepath=str(HARNESS / rel), load_ui=False)
        scene, context = bpy.context.scene, bpy.context
        real = pm.find_characters(scene)[0]
        face_sliders.set_up(scene, real)     # in memory only: the file is never saved
        face_sliders.fill_list(real)
        shown = slider_texts(real)
        friendly = [key for key, text in shown.items() if text and text != key]
        share = len(friendly) / max(1, len(shown))
        total, friendly_total = total + len(shown), friendly_total + len(friendly)
        check("U04-5 %s: %d of %d face sliders show a plain label (%.0f %%, target %.0f %%); picker name %r" % (
            name, len(friendly), len(shown), 100 * share, 100 * FRIENDLY_SHARE, character.display_name(real)),
            share >= FRIENDLY_SHARE and character.display_name(real) == name,
            sorted(set(shown) - set(friendly))[:20])
    print("U04-5 all three: %d of %d (%.0f %%)" % (friendly_total, total, 100.0 * friendly_total / max(1, total)))

print("U-04 names %s: %d failed" % ("PASSED" if not failures else "FAILED", len(failures)))
sys.exit(1 if failures else 0)
