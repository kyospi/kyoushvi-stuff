# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F1.4: the Animate panel (workflow steps, game auto-detect, legacy panels hidden).

Spec: docs/kyoushvi/specs/F1.4.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f1_4_animate_ui_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": []} if log is None else log

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def prop_enum(self, _data, name, _value, **_kwargs):
        if name not in self.log["props"]:
            self.log["props"].append(name)

    def panel(self, _idname, **_kwargs):
        # like UILayout.panel: (header, body), drawn open so the fold's contents are logged too
        return FakeLayout(self.log), FakeLayout(self.log)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


def all_subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from all_subclasses(sub)


def draw(panel):
    layout = FakeLayout()
    panel.draw(SimpleNamespace(layout=layout), bpy.context)
    return layout.log


os.environ["ANIMATE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="f14_config_")  # Poses & library reads it
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import animate_sections, animate_ui  # noqa: E402
from setup_wizard.services.isolation import isolation_service  # noqa: E402

scene = bpy.context.scene
work = Path(tempfile.mkdtemp(prefix="f14_ui_"))
endfield = work / "Yvonne"
(endfield / "Textures").mkdir(parents=True)
(endfield / "Yvonne.fbx").write_text("", encoding="utf-8")
(endfield / "Textures" / "T_actor_yvonne_body_01_D.png").write_text("", encoding="utf-8")
unknown = work / "Mystery"
unknown.mkdir()
(unknown / "model.fbx").write_text("", encoding="utf-8")

# ---- K2: picking a folder fills in the game ----
scene.game_type_dropdown = "GENSHIN_IMPACT"
scene.ky_character_path = str(endfield)
check("K2 choosing a folder sets the game", scene.game_type_dropdown == "ARKNIGHTS_ENDFIELD", scene.game_type_dropdown)
check("K2 the panel says the game was detected", "detected" in scene.ky_game_hint.lower(), scene.ky_game_hint)
scene.ky_character_path = str(unknown)
check("K2 an unknown folder leaves the game alone and asks the user to pick",
      scene.game_type_dropdown == "ARKNIGHTS_ENDFIELD" and "choose" in scene.ky_game_hint.lower(), scene.ky_game_hint)
scene.game_type_dropdown = "WUTHERING_WAVES"
check("K2 the game can still be picked by hand", scene.game_type_dropdown == "WUTHERING_WAVES")

# ---- K3: Set Up Character launches the setup job ----
calls = []
real_launch = isolation_service.launch_job


def fake_launch(context, operator, character_dir, selected_model_file="", game_type="", high_level_step_name=""):
    calls.append({"character_dir": character_dir, "model": selected_model_file, "game": game_type})
    return {"FINISHED"}


isolation_service.launch_job = fake_launch
try:
    scene.ky_character_path = str(endfield)
    result = bpy.ops.kyoushvi.setup_character()
    check("K3 Set Up Character starts a setup job for the folder and game",
          result == {"FINISHED"} and calls == [{"character_dir": str(endfield), "model": "", "game": "ARKNIGHTS_ENDFIELD"}],
          calls)
    calls.clear()
    scene.ky_character_path = str(endfield / "Yvonne.fbx")
    bpy.ops.kyoushvi.setup_character()
    check("K3 a model file is passed on with its folder",
          calls == [{"character_dir": str(endfield), "model": str(endfield / "Yvonne.fbx"), "game": "ARKNIGHTS_ENDFIELD"}],
          calls)
    calls.clear()
    scene.ky_character_path = str(work / "nowhere")
    try:
        result = bpy.ops.kyoushvi.setup_character()
    except RuntimeError:  # operator reported an error
        result = {"CANCELLED"}
    check("K3 a path that does not exist starts nothing", result == {"CANCELLED"} and not calls, calls)
    # Revision 16 Nov: the button opens the file browser; what is picked there starts the setup at once.
    calls.clear()
    bpy.ops.kyoushvi.setup_character(filepath=str(endfield / "Yvonne.fbx"))
    check("R1 a model file picked in the browser starts the setup and is remembered",
          calls == [{"character_dir": str(endfield), "model": str(endfield / "Yvonne.fbx"), "game": "ARKNIGHTS_ENDFIELD"}]
          and scene.ky_character_path == str(endfield / "Yvonne.fbx"), calls)
    calls.clear()
    bpy.ops.kyoushvi.setup_character(directory=str(endfield) + os.sep)
    check("R1 a folder picked in the browser starts the setup",
          calls == [{"character_dir": str(endfield), "model": "", "game": "ARKNIGHTS_ENDFIELD"}], calls)
    check("R1 the browser offers every supported model type",
          all(ext in animate_ui.MODEL_TYPES for ext in ("*.fbx", "*.pmx", "*.uemodel", "*.zip")))
finally:
    isolation_service.launch_job = real_launch

# ---- K4 / K6: what the panel shows ----
main = draw(animate_ui.KYOUSHVI_PT_Animate)
character = draw(animate_ui.KYOUSHVI_PT_AnimateCharacter)
# R2: without a character the Animate tab is one card (its sections are hidden with their parent).
animate = draw(animate_ui.KYOUSHVI_PT_AnimateEmpty)
check("K6 Performance Mode (Full look | Fast preview) sits at the top of the main panel",
      main["props"][:1] == ["ky_view_mode"], main)
check("K2 the Character tab shows the setup button and the game",
      "game_type_dropdown" in character["props"] and "kyoushvi.setup_character" in character["operators"], character)
check("R2 the main panel has the five B3 tabs (U-02)", "ky_tab" in main["props"] and len(animate_ui.TABS) == 5, main)
check("without a character the Animate tab says to set one up first",
      any("needs a character" in label for label in animate["labels"]) and not animate["operators"], animate)
buttons = main["operators"] + character["operators"] + animate["operators"]
check("K4 at most 8 buttons show by default", len(buttons) <= 8, buttons)
closed = [cls.__name__ for cls in (animate_ui.KYOUSHVI_PT_AnimateLook, animate_ui.KYOUSHVI_PT_AnimateRenderFormats,
                                   animate_ui.KYOUSHVI_PT_AnimateActivity)
          if "DEFAULT_CLOSED" in cls.bl_options]
check("K4 Look, Batch formats and Activity start closed (U-02 B3)", len(closed) == 3, closed)
# R2 / U-02: Performance options and Reference are popovers next to the switch, not sidebar sections.
check("R2/U-02 Performance options and Reference are popovers, not sidebar sections",
      not hasattr(animate_ui, "KYOUSHVI_PT_AnimateAnimateAdvanced")
      and not hasattr(bpy.types, "KYOUSHVI_PT_AnimateReference")
      and bpy.types.KYOUSHVI_PT_FastPreviewOptions.bl_region_type == "HEADER"
      and bpy.types.KYOUSHVI_PT_ReferencePopover.bl_region_type == "HEADER")
sidebar = sorted({cls for cls in all_subclasses(bpy.types.Panel)
                  if getattr(cls, "is_registered", False) and cls.__module__.startswith("setup_wizard.kyoushvi.")
                  and cls.bl_space_type == "VIEW_3D" and cls.bl_region_type == "UI"
                  and getattr(cls, "bl_category", "") == "Animate"}, key=lambda cls: cls.bl_order)


def shown_panels():
    """bl_idname of every Animate sidebar panel that shows now, top to bottom."""
    return [cls.bl_idname for cls in sidebar if not hasattr(cls, "poll") or cls.poll(bpy.context)]


TOP, CARD, LAST = "KYOUSHVI_PT_Animate", "KYOUSHVI_PT_AnimateEmpty", "KYOUSHVI_PT_AnimateActivity"
names = {tab: [cls.bl_idname for cls in panels] for tab, panels in animate_ui.TAB_PANELS.items()}
names["POLISH"] = list(names["POLISH"]) + ["KYOUSHVI_PT_Easing"]
shown = {}
for tab, *_rest in animate_ui.TABS:
    scene.ky_tab = tab
    shown[tab] = shown_panels()
check("U-02 without a character the Character tab shows Character then Activity (Setup options in More)",
      shown["CHARACTER"] == [TOP, "KYOUSHVI_PT_AnimateCharacter", LAST],
      shown["CHARACTER"])
check("U-02 without a character Body, Face, Polish and Shot show only the card (and Activity)",
      all(shown[tab] == [TOP, CARD, LAST] for tab in ("BODY", "FACE", "POLISH", "SHOT")), shown)
scene.ky_tab = "CHARACTER"
check("K6 there is no separate Performance Mode panel", not hasattr(bpy.types, "KYOUSHVI_PT_PerformanceMode"))
sections = [cls for cls in sidebar if cls.bl_idname != TOP]   # the top panel is the logo: no header (19 Nov 2026)
check("R2 every Animate sidebar panel is a top-level panel with its own header (the logo panel on top has none)",
      all(not getattr(cls, "bl_parent_id", "") and "HIDE_HEADER" not in getattr(cls, "bl_options", set()) for cls in sections)
      and "HIDE_HEADER" in animate_ui.KYOUSHVI_PT_Animate.bl_options,
      [cls.bl_idname for cls in sections if getattr(cls, "bl_parent_id", "") or "HIDE_HEADER" in getattr(cls, "bl_options", set())])

# ---- K5: upstream panels are hidden unless asked for ----
legacy = [cls for cls in all_subclasses(bpy.types.Panel)
          if cls.__module__.split(".")[0] == "setup_wizard" and ".kyoushvi." not in cls.__module__ + "."
          and cls.is_registered and getattr(cls, "bl_category", "") == "Animate"]
visible = sorted(cls.__name__ for cls in legacy if cls.poll(bpy.context))
check("K5 no upstream panel shows in the Animate tab by default", legacy and not visible, visible or len(legacy))
prefs = bpy.context.preferences.addons["setup_wizard"].preferences
prefs.show_legacy_panels = True
shown = [cls.__name__ for cls in legacy if cls.poll(bpy.context)]
check("K5 Show legacy panels brings them back", "CSW_PT_Unified_Character_Setup_Wizard_UI_Layout" in shown,
      len(shown))
prefs.show_legacy_panels = False
ours = [cls.__name__ for cls in (animate_ui.KYOUSHVI_PT_Animate, animate_ui.KYOUSHVI_PT_AnimateCharacter)
        if cls.is_registered and (not hasattr(cls, "poll") or cls.poll(bpy.context))]
check("K5 the Animate panels themselves always show", len(ours) == 2, ours)

# ---- Pose Character ----
rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
rig.data.edit_bones.new("root").tail = (0, 0, 1)
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.objects.active = None
result = bpy.ops.kyoushvi.pose_character()
shown = {}
for tab, *_rest in animate_ui.TABS:
    scene.ky_tab = tab
    shown[tab] = shown_panels()
scene.ky_tab = "CHARACTER"
check("with a character each of the 5 B3 tabs shows its own <= 5 sections, in order, and Activity last",
      all(shown[tab] == [TOP] + names[tab] + [LAST] and len(names[tab]) <= 5
          for tab in ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT")), shown)
check("with a character Polish ends with Easing before Activity",
      shown["POLISH"][-2:] == ["KYOUSHVI_PT_Easing", LAST], shown["POLISH"])
with_rig = draw(animate_sections.KYOUSHVI_PT_AnimateLibrary)
check("with a character Poses & library offers Pose Character", "kyoushvi.pose_character" in with_rig["operators"],
      with_rig)
check("Pose Character selects the character rig and enters Pose Mode",
      result == {"FINISHED"} and bpy.context.view_layer.objects.active == rig and rig.mode == "POSE", rig.mode)

failed = [name for name, ok in RESULTS if not ok]
print("F1.4 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
