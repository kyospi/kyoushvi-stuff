# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shader settings of the character's game, in Animate's Character tab (Kyoushvi, 18 Nov 2026).

Upstream shows them in the Item tab's "Character Settings" panel, one per game. Kyoushvi asked to have them in
Animate's Character tab instead, without the lighting (Look has it) and without the hair and clothes physics
(Hair & cloth has it); upstream's Animate Mode button goes too (the Full look | Fast preview switch does that).
What is left, per game:
- Arknights: Endfield: Smoothness Max and Normal Strength for the body and for the hair, Eyes Brightness, Rain.
- Wuthering Waves: Blush, the Resonator star, Fresnel, Alpha Transparency, outline colours and thickness.
The sliders are upstream's own scene properties: their update functions write the selected character's materials,
and upstream reads that character's values back into them while drawing (as its own panel does). Both work on the
character selected in the viewport, so the settings show only while that is the character Animate works on.
Upstream's Item tab panels are hidden unless "Show legacy panels" is on (Preferences).
"""
import bpy

from setup_wizard.kyoushvi import activity
from setup_wizard.kyoushvi import performance_mode as pm

ENDFIELD, WUWA = "ARKNIGHTS_ENDFIELD", "WUTHERING_WAVES"
GAMES = {ENDFIELD: "Endfield", WUWA: "Wuthering Waves"}
# Upstream's Item tab panels this replaces (class names), hidden unless legacy panels are shown.
_UPSTREAM_PANELS = ("AKE_PT_Rig_Character_Settings", "WW_PT_Rig_Character_Settings")
_ENDFIELD_PROPS = ("ake_smoothness_max", "ake_normal_strength", "ake_hair_smoothness_max",
                   "ake_hair_normal_strength", "ake_eyes_brightness", "ake_rain_on")
_WUWA_PROPS = ("ww_blush_value", "ww_use_fresnel", "ww_alpha_transparency", "ww_outline_mode",
               "ww_outline_thickness")


def game_of(rig):
    """The rig's game ("ARKNIGHTS_ENDFIELD", ...) or None."""
    if rig is None:
        return None
    game = rig.get(pm.GAME_KEY)
    if game:
        return str(game)
    from setup_wizard.ui.character_settings_utils import detect_armature_game
    return detect_armature_game(rig)


def _props_there(scene, game):
    names = _ENDFIELD_PROPS if game == ENDFIELD else _WUWA_PROPS
    return all(hasattr(scene, name) for name in names)


def has_settings(context):
    """True when the character Animate works on is from a game with settings here."""
    game = game_of(pm.current_rig(context))
    return game in GAMES and _props_there(context.scene, game)


def _target(context, game):
    """The character upstream's settings work on now (the one selected in the viewport), or None."""
    if game == ENDFIELD:
        from setup_wizard.ui.ake_ui_setup_wizard_menu import _resolve_ake_target_rig
        return _resolve_ake_target_rig(context)
    from setup_wizard.ui.character_settings_utils import resolve_settings_armature
    return resolve_settings_armature(context)


def _pull(scene, context, game):
    """Upstream copies the selected character's material values into its sliders (as its own panel does)."""
    if game == ENDFIELD:
        from setup_wizard.ui.ake_ui_setup_wizard_menu import pull_ake_panel_values
        pull_ake_panel_values(scene, context)
    else:
        from setup_wizard.wuwa_operations import pull_wuwa_panel_values
        pull_wuwa_panel_values(scene, context)


def _row(layout, title, scene, *props):
    """A label on the left, its sliders on the right."""
    split = layout.split(factor=0.24, align=True)
    split.label(text=title)
    column = split.column(align=True)
    for prop, text in props:
        column.prop(scene, prop, text=text, slider=True)


def _draw_endfield(layout, scene, rig=None):
    from setup_wizard.kyoushvi import notables_shader, xiyag_file
    from setup_wizard.kyoushvi.shader_choice import APPLIED
    if rig is not None and rig.get(APPLIED) == notables_shader.KEY:
        # X-20: NoTables' copies keep its file's values, so these sliders would change nothing
        layout.label(text="NoTables sets Smoothness and Normal from its file", icon="INFO")
    elif rig is not None and rig.get(APPLIED) == xiyag_file.KEY:
        layout.label(text="XIYAG's file sets Smoothness and Normal", icon="INFO")   # X-25, as X-20
    else:
        _row(layout, "Body", scene, ("ake_smoothness_max", "Smoothness Max"),
             ("ake_normal_strength", "Normal Strength"))
        _row(layout, "Hair", scene, ("ake_hair_smoothness_max", "Smoothness Max"),
             ("ake_hair_normal_strength", "Normal Strength"))
    _row(layout, "Eyes", scene, ("ake_eyes_brightness", "Brightness"))
    layout.prop(scene, "ake_rain_on", text="Rain", icon="MOD_FLUIDSIM")


def _draw_wuwa(layout, scene):
    layout.prop(scene, "ww_blush_value", text="Blush", slider=True)
    layout.operator("wuthering_waves.toggle_star_motion", text="Resonator Star", icon="LIGHT_SUN")
    column = layout.column(align=True)
    column.prop(scene, "ww_use_fresnel", text="Fresnel")
    if scene.ww_use_fresnel:
        column.prop(scene, "ww_fresnel_color", text="")
        column.prop(scene, "ww_fresnel_scale", text="Scale")
        column.prop(scene, "ww_fresnel_strength", text="Strength")
    layout.prop(scene, "ww_alpha_transparency", text="Alpha Transparency")
    column = layout.column(align=True)
    split = column.split(factor=0.24, align=True)
    split.label(text="Outline")
    split.prop(scene, "ww_outline_mode", text="")
    if scene.ww_outline_mode == "CUSTOM":
        row = column.row(align=True)
        row.prop(scene, "ww_outline_color_1", text="")
        row.prop(scene, "ww_outline_color_2", text="")
    column.prop(scene, "ww_outline_thickness", text="Thickness", slider=True)


def draw(layout, context):
    scene = context.scene
    rig = pm.current_rig(context)
    game = game_of(rig)
    if game not in GAMES:
        return
    if _target(context, game) != rig:
        activity.draw_wrapped(layout, context, "INFO", "Select %s in the viewport to change its shader" % rig.name)
        return
    try:
        _pull(scene, context, game)
    except Exception as error:   # shown, not swallowed: the sliders may then show another character's values
        activity.draw_wrapped(layout, context, "ERROR", "Could not read the character's shader values: %s" % error)
    if game == ENDFIELD:
        _draw_endfield(layout, scene, rig)
    else:
        _draw_wuwa(layout, scene)


def hide_upstream_panels():
    """Upstream's Item tab Character Settings panels: hidden unless legacy panels are shown (Preferences)."""
    from setup_wizard.kyoushvi import branding
    hidden = []
    for name in _UPSTREAM_PANELS:
        cls = getattr(bpy.types, name, None) or next(
            (c for c in branding._panel_classes() if c.__name__ == name), None)
        if cls is not None and not getattr(cls, "_ky_hidden", False):
            branding._hide_unless_legacy(cls)
            cls._ky_hidden = True
            hidden.append(name)
    return hidden
