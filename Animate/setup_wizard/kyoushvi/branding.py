# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Animate's identity: name, sidebar tab, About block and the upstream credit.

Upstream's panel classes keep their source untouched; their tab and title are replaced
here when the add-on registers, so merging upstream stays clean. Spec: docs/kyoushvi/specs/F0.6.md.
"""
import os

import bpy
import bpy.utils.previews

from setup_wizard.kyoushvi import fork

NAME = "Animate"
TAB = "Animate"

# GPL credit to the add-on Animate is built on. Shown in About, in Preferences and in the README.
CREDIT = "Animate is based on Gacha Setup by Mken, OctavoPE, Enthralpy and PaoloESAN (GPL-3.0)."
_CREDIT_LINES = (  # the same sentence, split to fit a narrow sidebar
    "Animate is based on Gacha Setup by",
    "Mken, OctavoPE, Enthralpy and PaoloESAN",
    "(GPL-3.0).",
)

_TABS = {"Gacha Setup": TAB, "Gacha Setup Compositor": TAB + " Compositor"}
_PANEL_TITLES = {"CSW_PT_Updater_UI_Layout": "About"}


def _panel_classes(base=bpy.types.Panel):
    for cls in base.__subclasses__():
        yield cls
        yield from _panel_classes(cls)


def rebrand_panels():
    """Move the add-on's panels to the Animate tab. Call before the panels are registered."""
    package = __package__.split(".")[0]
    for cls in _panel_classes():
        if cls.__module__.split(".")[0] != package or cls.is_registered:
            continue
        if getattr(cls, "bl_category", None) in _TABS:
            cls.bl_category = _TABS[cls.bl_category]
        if cls.__name__ in _PANEL_TITLES:
            cls.bl_label = _PANEL_TITLES[cls.__name__]
        if (getattr(cls, "bl_category", None) == TAB and getattr(cls, "bl_space_type", "") == "VIEW_3D"
                and ".kyoushvi." not in cls.__module__ + "."):
            _hide_unless_legacy(cls)


def legacy_panels_shown(context):
    """True when the user asked for upstream's original panels (add-on preferences)."""
    addon = context.preferences.addons.get(__package__.split(".")[0])
    return bool(addon and getattr(addon.preferences, "show_legacy_panels", False))


def _hide_unless_legacy(cls):
    """F1.4: upstream's panels stay registered (their operators are used) but do not show."""
    previous = getattr(cls, "poll", None)

    def poll(_cls, context):
        return legacy_panels_shown(context) and (previous(context) if previous else True)

    cls.poll = classmethod(poll)


def version_text():
    from setup_wizard import bl_info
    return "v" + ".".join(str(part) for part in bl_info["version"])


def build_text():
    """"Build 0.9.0-1a2b3c4" for a release zip, "Build dev 1a2b3c4" for a working copy (P0-01)."""
    from setup_wizard.kyoushvi import build_info
    return "Build " + build_info.build_id()


# ---------------------------------------------------------------- logo at the top of the sidebar (19 Nov 2026)
# "AniMate! by kyoushvi" (docs/kyoushvi/brand). Sidebar icons are square, the logo is ~2.9:1, so it is drawn as
# three square tiles side by side (icons/logo_<tone>_<n>.png, cut through the empty columns between letters by
# docs/kyoushvi/brand/make_logo_tiles.py); white on a dark theme, dark on a light one. Blender leaves 6 px between
# two icons (measured); the cuts sit between letters, so that only reads as letter spacing.
LOGO_TILES = 3
LOGO_SHIFT = 0.2472   # make_logo_tiles.py: the ink sits this share of a tile right of the strip's middle
_GAP = 6.0            # px between two template_icon images at UI scale 1 (each is inset 3 px)
_LOGO_DIR = os.path.join(os.path.dirname(__file__), "icons")
_logo = None   # bpy.utils.previews collection


def load_logo():
    global _logo
    if _logo is not None:
        return
    _logo = bpy.utils.previews.new()
    for tone in ("white", "dark"):
        for index in range(LOGO_TILES):
            path = os.path.join(_LOGO_DIR, "logo_%s_%d.png" % (tone, index))
            if not os.path.isfile(path):
                print("Animate: logo tile missing: %s" % path)
                continue
            _logo.load("%s_%d" % (tone, index), path, "IMAGE")


def free_logo():
    global _logo
    if _logo is not None:
        bpy.utils.previews.remove(_logo)
        _logo = None


def _dark_panels(context):
    back = context.preferences.themes[0].user_interface.panel_back
    return 0.2126 * back[0] + 0.7152 * back[1] + 0.0722 * back[2] < 0.5


def draw_logo(layout, context):
    """The logo, centred and as wide as the sidebar allows (about 300 px at most)."""
    if _logo is None:
        return
    tone = "white" if _dark_panels(context) else "dark"
    names = ["%s_%d" % (tone, index) for index in range(LOGO_TILES)]
    if not all(name in _logo for name in names):
        return
    region = getattr(context, "region", None)
    ui_scale = context.preferences.system.ui_scale or 1.0
    room = region.width / ui_scale - 40.0 if region is not None else 240.0   # pixels at UI scale 1
    # one UI unit = 20 px; the spacer takes about half a tile (2 x LOGO_SHIFT)
    scale = max(2.0, min(room / (LOGO_TILES + 2.0 * LOGO_SHIFT) / 20.0, 5.0))
    spacer = 2.0 * LOGO_SHIFT * (scale * 20.0 - _GAP) / 20.0   # moves the ink back to the middle
    row = layout.row(align=True)
    row.alignment = "CENTER"
    for name in names:
        row.template_icon(icon_value=_logo[name].icon_id, scale=scale)
    row.template_icon(icon_value=_blank_icon(), scale=spacer)


def _blank_icon():
    return bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items["BLANK1"].value


def draw_about(layout, with_credit=False, context=None):
    """Name, version and build. Preferences also gets the upstream credit and the update note; the sidebar
    About panel (given its `context`) gets Copy Debug Info below (P0-13).

    Kyoushvi's decision (15 Nov 2026): the sidebar About panel stays short. The GPL credit
    lives in Preferences, in the README and in the source headers.
    """
    column = layout.column(align=True)
    column.label(text=NAME, icon="ARMATURE_DATA")
    column.label(text=version_text() + " by Kyoushvi")
    column.label(text=build_text())
    from setup_wizard import kyoushvi
    kyoushvi.draw_failures(layout, context)   # red: the parts of Animate that did not load (S1-04)
    if context is not None and not with_credit:
        from setup_wizard.kyoushvi import diagnostics
        diagnostics.draw_diagnostics(layout, context)
    if not with_credit:
        return
    column.separator()
    for line in _CREDIT_LINES:
        column.label(text=line)
    column.separator()
    fork.draw_updater_disabled_notice(column)
