# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R3 panels (Kyoushvi, 18 Nov 2026): the game's shader settings in Animate's Character tab (upstream's Item tab
Character Settings without lighting and physics), pins instead of stars on the rig's solo buttons, and the rig's
Rig Properties drawn inside Rig Layers.

Synthetic rig panels shaped like the ones in the characters' files (a "Rig Layers" panel with star solo buttons
and a "Rig Properties" panel for the same rig id).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r3_panels_blender.py
"""
import sys
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import animate_ui, rig_panels, shader_settings  # noqa: E402

scene = bpy.context.scene
layer = bpy.context.view_layer


class Mock:
    """Records what a panel draws."""

    def __init__(self, log):
        object.__setattr__(self, "log", log)

    def __getattr__(self, name):
        if name in ("row", "column", "split", "box", "grid_flow", "column_flow"):
            return lambda *a, **k: Mock(self.log)
        if name == "panel":
            def panel(idname, default_closed=False):
                self.log.append(("panel", idname, default_closed))
                return Mock(self.log), Mock(self.log)
            return panel
        if name == "prop":
            return lambda data, prop, **k: self.log.append(("prop", prop, k.get("text"), k.get("icon")))
        if name == "operator":
            def op(idname, **k):
                self.log.append(("operator", idname, k.get("text")))
                return type("Props", (), {})()
            return op
        if name == "label":
            return lambda **k: self.log.append(("label", k.get("text")))
        return lambda *a, **k: None

    def __setattr__(self, name, value):
        pass   # layout settings (scale_y, alert, ...) do not matter here


def draw_with(cls, context):
    log = []
    panel = type("PanelSelf", (), {})()
    panel.layout = Mock(log)
    cls.draw(panel, context)
    return log


# ---------------------------------------------------------------- the rig's own panels
RIG_ID = "kytest01"
armature = bpy.data.armatures.new("Rigged")
rig = bpy.data.objects.new("Rigged", armature)
scene.collection.objects.link(rig)
armature["rig_id"] = RIG_ID
for name in ("Torso", "Fingers"):
    armature.collections.new(name)


class RigLayers(bpy.types.Panel):
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Item"
    bl_label = "Rig Layers: Test"
    bl_idname = "VIEW3D_PT_rig_layers_" + RIG_ID

    @classmethod
    def poll(cls, context):
        return True

    def draw(self, context):
        collection = context.scene.objects["Rigged"].data.collections_all
        row = self.layout.row(align=True)
        row.prop(collection["Torso"], "is_visible", toggle=True, text="Torso")
        row.prop(collection["Torso"], "is_solo", toggle=True, text="★")
        sub = self.layout.column().row()
        sub.prop(collection["Fingers"], "is_visible", toggle=True, text="Fingers")
        sub.prop(collection["Fingers"], "is_solo", toggle=True, text="★")


class RigProperties(bpy.types.Panel):
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Item"
    bl_label = "Rig Properties: Test"
    bl_idname = "VIEW3D_PT_rig_ui_" + RIG_ID

    @classmethod
    def poll(cls, context):
        return context.scene.get("pose_mode_like", False)

    def draw(self, context):
        self.layout.label(text="IK-FK (hand.R)")
        self.layout.operator("pose.select_all", text="FK->IK (hand.R)")


bpy.utils.register_class(RigLayers)
bpy.utils.register_class(RigProperties)
original_layers_draw, original_props_poll = RigLayers.draw, RigProperties.poll
changed = rig_panels.tidy_rig_panels()
check("the rig's panels are found and tidied once", changed >= 2 and rig_panels.tidy_rig_panels() == 0, changed)
scene["pose_mode_like"] = True
log = draw_with(RigLayers, bpy.context)
solos = [e for e in log if e[0] == "prop" and e[1] == "is_solo"]
check("the solo buttons show a pin instead of the star (in nested rows too)",
      len(solos) == 2 and all(e[3] == "PINNED" and e[2] == "" for e in solos), solos)
visible = [e for e in log if e[0] == "prop" and e[1] == "is_visible"]
check("the collection buttons are drawn as before", [e[2] for e in visible] == ["Torso", "Fingers"], visible)
fold = [e for e in log if e[0] == "panel"]
check("Rig Properties is drawn inside Rig Layers, in an open fold on top, its own panel hidden",
      fold and fold[0][2] is False and log.index(fold[0]) == 0
      and ("operator", "pose.select_all", "FK->IK (hand.R)") in log and not RigProperties.poll(bpy.context),
      log[:4])
scene["pose_mode_like"] = False
log = draw_with(RigLayers, bpy.context)
check("when Rig Properties would not show (its own poll), Rig Layers draws no fold for it",
      not any(e[0] == "panel" for e in log) and any(e[1] == "is_solo" for e in log if e[0] == "prop"))
rig_panels.untidy_rig_panels()
check("turning the add-on off gives the panels their own draw and poll back",
      RigLayers.draw is original_layers_draw and RigProperties.poll.__func__ is original_props_poll.__func__
      and not getattr(RigLayers, "_ky_tidied", False), (RigLayers.draw, RigProperties.poll))
bpy.utils.unregister_class(RigLayers)
bpy.utils.unregister_class(RigProperties)

# ---------------------------------------------------------------- shader settings in the Character tab
character = bpy.data.objects.new("EndChar", bpy.data.armatures.new("EndChar"))
scene.collection.objects.link(character)
character["gacha_game"] = "ARKNIGHTS_ENDFIELD"
scene.ky_character = character
scene.ky_tab = "CHARACTER"
for obj in layer.objects:
    obj.select_set(False)
other = bpy.data.objects.new("Prop", None)
scene.collection.objects.link(other)
layer.objects.active = other
check("an Endfield character gets the Shader panel in the Character tab",
      shader_settings.has_settings(bpy.context) and animate_ui.KYOUSHVI_PT_AnimateShader.poll(bpy.context)
      and animate_ui.KYOUSHVI_PT_AnimateShader in animate_ui.TAB_PANELS["CHARACTER"])
log = draw_with(animate_ui.KYOUSHVI_PT_AnimateShader, bpy.context)
check("while another object is selected, the panel asks to select the character (upstream edits the selected one)",
      not any(e[0] == "prop" for e in log) and any("Select EndChar" in (e[1] or "") for e in log if e[0] == "label"),
      log[:3])
character.select_set(True)
layer.objects.active = character
log = draw_with(animate_ui.KYOUSHVI_PT_AnimateShader, bpy.context)
props = [e[1] for e in log if e[0] == "prop"]
check("Endfield: body and hair smoothness and normal strength, eye brightness and rain; no lighting, no physics",
      props == ["ake_smoothness_max", "ake_normal_strength", "ake_hair_smoothness_max", "ake_hair_normal_strength",
                "ake_eyes_brightness", "ake_rain_on"]
      and not any("light" in p or "physics" in p for p in props), props)
character["gacha_game"] = "WUTHERING_WAVES"
log = draw_with(animate_ui.KYOUSHVI_PT_AnimateShader, bpy.context)
props = [e[1] for e in log if e[0] == "prop"]
ops = [e[1] for e in log if e[0] == "operator"]
check("Wuthering Waves: blush, resonator star, fresnel, alpha and outline; no lighting, Animate Mode or physics",
      {"ww_blush_value", "ww_use_fresnel", "ww_alpha_transparency", "ww_outline_mode", "ww_outline_thickness"} <= set(props)
      and ops == ["wuthering_waves.toggle_star_motion"]
      and not any("light_mode" in p or "physics" in p for p in props), (props, ops))
character["gacha_game"] = "NEVERNESS_TO_EVERNESS"
check("a game without such settings gets no Shader panel", not animate_ui.KYOUSHVI_PT_AnimateShader.poll(bpy.context))
character["gacha_game"] = "ARKNIGHTS_ENDFIELD"
hidden = [name for name in ("AKE_PT_Rig_Character_Settings_Main", "WW_PT_Rig_Character_Settings_Main")
          if hasattr(bpy.types, name) and not getattr(bpy.types, name).poll(bpy.context)]
check("upstream's Item tab Character Settings panels are hidden (legacy panels off)", len(hidden) == 2, hidden)

failed = [name for name, ok in RESULTS if not ok]
print("R3 panels %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
