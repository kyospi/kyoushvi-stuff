# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The Animate panel: one workflow for every game, in five task tabs (Character, Body, Face, Polish, Shot; D-7 = B3).

Upstream's per-game panels are hidden (see branding.py) and their operators are used
behind the scenes. Spec and mockup: docs/kyoushvi/specs/F1.4.md (tabs: section "Revisi 16 Nov").
The Animate tab's sections live in animate_sections.py (spec R2).

Layout (Kyoushvi, 17 Nov 2026, like MMD Tools): the "Animate" panel with the switch, the tabs and the
character picker comes first; every section of the open tab is then a top-level panel of its own,
with its own header bar, ordered with bl_order; Activity is the last panel on every tab. No panel
hides its header: Blender sorts header-less panels above all the others.

The open tab and the character picker are panel state, not scene data (S1-95, UX-16): their buttons are
WindowManager properties, because Blender makes no undo step for a button on the window manager. A click on a tab
or on another character therefore never lands in Undo History, and the first Ctrl+Z after Make Walk and a look at
the Shot tab takes the walk back, as Activity says. The pick itself stays in Scene.ky_character (character.py),
changed by the picker without an undo step. Scene.ky_tab, ky_tab_switch and ky_character_choice remain as
pass-throughs for scripts and older tests; the panel never draws them.
"""
import os

import bpy
from bpy.types import Panel
from setup_wizard.kyoushvi.activity import Operator

from bpy.app.handlers import persistent

from setup_wizard.kyoushvi import activity, branding, character, game_detect, keyops, migrate, results
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import (
    camera_moves, light_aim, look, next_step, performance_mode_ui, posing, preview_video, render_output, shader_choice,
    shorts_ready, shot_extras, song, templates, texture_fix, ui_style, vram,
)

_ARCHIVES = (".zip", ".7z")
_WIDE_SIDEBAR = 360
MODEL_TYPES = "*.fbx;*.pmx;*.uemodel;*.zip;*.7z"
# D-7 = B3 (29 Nov 2026): five task tabs with Reference in the top bar.
# Enum integer numbers keep 0=CHARACTER, 1=BODY (old ANIMATE), 2=SHOT (old SHOT), while FACE=4 and POLISH=5
# avoid colliding with old 3=RENDER so saved 4-tab .blend files map unambiguously to the right tab.
# Icons from ui_style.ICONS (U-09): one icon per concept, so Polish no longer shares SHADERFX with Magic.
TABS = (
    ("CHARACTER", "Character", "Set up a character, look and shader", ui_style.ICONS["character"], 0),
    ("BODY", "Body", "Motion, poses, hands and ragdoll", ui_style.ICONS["body"], 1),
    ("FACE", "Face", "Expressions, eyes and lipsync", ui_style.ICONS["face"], 4),
    ("POLISH", "Polish", "Magic, hair, cloth, chest and easing", ui_style.ICONS["polish"], 5),
    ("SHOT", "Shot", "Camera, song and render", ui_style.ICONS["shot"], 2),
)
_VALID_TABS = frozenset(item[0] for item in TABS)
_VALID_TAB_NUMS = frozenset(item[4] for item in TABS)
LEGACY_TAB_MAP = {
    "CHARACTER": "CHARACTER",
    "ANIMATE": "BODY",
    "SHOT": "SHOT",
    "RENDER": "SHOT",
    0: "CHARACTER",
    1: "BODY",
    2: "SHOT",
    3: "SHOT",
}
# Scene.ky_tab (a pass-through for scripts, never drawn) also accepts the old 4-tab names, so a script or test that
# still sets scene.ky_tab = "ANIMATE" or "RENDER" opens Body or Shot; reading it gives the new name.
_SCENE_TAB_ITEMS = TABS + (
    ("ANIMATE", "Animate (old)", "Old 4-tab name: opens Body", ui_style.ICONS["body"], 1),
    ("RENDER", "Render (old)", "Old 4-tab name: opens Shot", ui_style.ICONS["shot"], 3),
)
TAB_SCALE_Y = 1.15
NARROW_TAB_SCALE_X = 1.25
MAIN_SCALE_Y = 1.25  # every section's one main button, on every tab
NEEDS_CHARACTER = ("BODY", "FACE", "POLISH", "SHOT")  # tabs that show the empty-state card without one
# bl_order of the top-level panels, top to bottom (Character 10+, Body 20+, Face 30+, Polish 40+, Shot 50+).
ORDER = {
    "animate": 0, "empty": 1,
    "character": 10, "look": 11, "shader": 12,
    "body": 20, "face": 30, "polish": 40,
    "shot": 50, "render": 51, "render_formats": 52,
    "activity": 100,
}
SECTION_ORDER = 20


def _game_label(scene):
    items = bpy.types.Scene.bl_rna.properties["game_type_dropdown"].enum_items
    return items[scene.game_type_dropdown].name


def _on_path_changed(scene, _context):
    """Fill in the game from the folder's file names, or ask the user to choose."""
    path = bpy.path.abspath(scene.ky_character_path) if scene.ky_character_path else ""
    if not path:
        scene.ky_game_hint = ""
        return
    game = game_detect.detect_game(path)
    if game:
        scene.game_type_dropdown = game
        scene.ky_game_hint = "Game detected: " + _game_label(scene)
    elif os.path.exists(path):
        # Q-26: an unknown game is asked when Set Up Character starts (the picker), not read from the Game list
        scene.ky_game_hint = "Game not recognised from the file names: choose it when Set Up Character asks"
    else:
        scene.ky_game_hint = "This folder does not exist"


class KYOUSHVI_OT_SetupCharacter(Operator):
    bl_idname = "kyoushvi.setup_character"
    bl_label = "Set Up Character"
    bl_description = (
        "Pick the character's folder, zip or model file (.fbx, .pmx, .uemodel) and the setup starts "
        "right away: materials, rig and face controls are built in the background, then a report appears here"
    )

    filepath: bpy.props.StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    directory: bpy.props.StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    filter_glob: bpy.props.StringProperty(default=MODEL_TYPES, options={"HIDDEN"})
    again: bpy.props.BoolProperty(
        name="Again", default=False, options={"SKIP_SAVE", "HIDDEN"},
        description="Set up the last character again without opening the file browser")

    def invoke(self, context, _event):
        scene = context.scene
        if self.again and scene.ky_character_path:
            return self.execute(context)
        last = bpy.path.abspath(scene.ky_character_path) if scene.ky_character_path else ""
        if last:
            self.directory = last if os.path.isdir(last) else os.path.dirname(last)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def _chosen_path(self, scene):
        for candidate in (self.filepath, self.directory):
            path = os.path.abspath(bpy.path.abspath(candidate)) if candidate else ""
            if path and os.path.exists(path):
                return path
        last = scene.ky_character_path
        return os.path.abspath(bpy.path.abspath(last)) if last else ""

    def execute(self, context):
        scene = context.scene
        path = self._chosen_path(scene)
        if not path or not os.path.exists(path):
            self.report({"ERROR"}, "Choose the character's folder, zip or model file first")
            return {"CANCELLED"}
        if scene.ky_character_path != path:
            scene.ky_character_path = path  # also fills in the game from the file names
        # A game the names do not tell is asked for by the launch itself (Q-26, hooks.before_launch): no setup starts
        # until one is picked, so nothing is said here about which game it would be set up as.
        is_model_file = os.path.isfile(path) and not path.lower().endswith(_ARCHIVES)
        from setup_wizard.services.isolation import isolation_service
        return isolation_service.launch_job(
            context,
            self,
            character_dir=os.path.dirname(path) if is_model_file else path,
            selected_model_file=path if is_model_file else "",
            game_type=scene.game_type_dropdown,
        )


class KYOUSHVI_OT_PoseCharacter(Operator):
    bl_idname = "kyoushvi.pose_character"
    bl_label = "Pose Character"
    bl_description = (
        "Select the character's rig and switch to Pose Mode, where its controls can be moved "
        "and keyframed"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        rig = pm.current_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        active = context.view_layer.objects.active
        if active is not None and active.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for obj in context.selected_objects:
            obj.select_set(False)
        rig.select_set(True)
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="POSE")
        return {"FINISHED"}


class _AnimatePanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = branding.TAB


def window_manager(context=None):
    """The window manager that holds the panel's own state (open tab, picker), or None without one."""
    found = getattr(context, "window_manager", None) if context is not None else None
    if found is None:
        found = bpy.context.window_manager
    if found is None and len(bpy.data.window_managers):
        found = bpy.data.window_managers[0]
    return found


def map_legacy_tab(value):
    """Map an old 4-tab string or integer index (CHARACTER/ANIMATE/SHOT/RENDER) to its B3 tab."""
    if value in _VALID_TABS:
        return value
    return LEGACY_TAB_MAP.get(value, "CHARACTER")


def open_tab(context=None):
    """The tab the Animate panel shows: CHARACTER, BODY, FACE, POLISH or SHOT."""
    holder = window_manager(context)
    if holder is None:
        return "CHARACTER"
    value = getattr(holder, "ky_tab", "")
    if value in _VALID_TABS:
        return value
    return map_legacy_tab(holder.get("ky_tab"))


def show_tab(context, tab):
    """Open `tab` in the Animate panel (no undo step: the tab is not scene data). Accepts legacy 4-tab names."""
    window_manager(context).ky_tab = map_legacy_tab(tab)


def _stored_groups(idblock):
    """The property groups an older Animate may have saved Scene.ky_tab in: Blender 5 keeps bpy.props values in the
    ID's system properties, older files and scripts in its own custom properties."""
    getter = getattr(idblock, "bl_system_properties_get", None)
    system = getter() if getter is not None else None
    return [group for group in (system, idblock) if group is not None]


def _migrate_tabs(scene, _fresh):
    """Upgrade a tab choice saved by the 4-tab Animate (Scene.ky_tab 0..3, before S1-95 moved the open tab to the
    window manager, which is not saved) to the 5 B3 tabs (U-02): 0 Character, 1 Animate -> Body, 2 Shot,
    3 Render -> Shot. The stored value is removed, so a second load changes nothing. Only the file's active scene
    opens its tab; other scenes are just cleaned."""
    found = None
    for group in _stored_groups(scene):
        if "ky_tab" in group:
            raw = group["ky_tab"]
            del group["ky_tab"]
            if found is None:
                found = raw
    if found is None:
        return 0
    wm = window_manager()
    active = getattr(bpy.context, "scene", None)
    if wm is not None and (active is None or active == scene):
        wm.ky_tab = map_legacy_tab(found)
    return 1


# ---------------------------------------------------------------- per-redraw draw cache (X-03 / L-drawcost)
_DRAW_CACHE_MAX = 128
_draw_cache = {}
_draw_epoch = 0
_draw_cache_enabled = True
_draw_stats = {"hits": 0, "misses": 0}
_last_draw_obj_count = -1
_DRAW_HARD_HANDLERS = ("load_pre", "load_post", "undo_pre", "undo_post", "redo_pre", "redo_post")


def invalidate_draw_cache(*_args):
    """Forget cached sidebar panel poll and header queries (X-03)."""
    global _draw_epoch
    _draw_epoch += 1
    _draw_cache.clear()


@persistent
def _on_draw_invalidate(*_args):
    global _last_draw_obj_count
    _last_draw_obj_count = -1
    invalidate_draw_cache()


@persistent
def _on_draw_depsgraph(_scene, depsgraph=None):
    """Invalidate on structural/geometry updates; keep draw memo warm on transform-only posing/scrubbing."""
    global _last_draw_obj_count
    obj_count = len(bpy.data.objects)
    if obj_count != _last_draw_obj_count or depsgraph is None:
        _last_draw_obj_count = obj_count
        invalidate_draw_cache()
        return
    updates = depsgraph.updates
    if not updates:
        return
    for update in updates:
        if update.is_updated_geometry or not isinstance(update.id, bpy.types.Object) or not update.is_updated_transform:
            invalidate_draw_cache()
            return


def set_draw_cache(enabled):
    """Turn the animate_ui draw cache on or off (for tests)."""
    global _draw_cache_enabled
    _draw_cache_enabled = bool(enabled)
    invalidate_draw_cache()


def draw_cache_stats():
    """{"hits", "misses"} since the last reset_draw_cache_stats()."""
    return dict(_draw_stats)


def reset_draw_cache_stats():
    _draw_stats.update(hits=0, misses=0)


def _rig_signature(rig):
    """X-03 core rig key: (rig pointer, ky_made, action pointer, F-curve count)."""
    if rig is None:
        return (0, "", 0, 0)
    anim = rig.animation_data
    action = anim.action if anim is not None else None
    bag = keyops.channelbag(rig)
    return (
        rig.as_pointer(),
        str(rig.get(results.RECORD, "")),
        action.as_pointer() if action is not None else 0,
        len(bag.fcurves) if bag is not None else 0,
    )


def _draw_memo(key, compute):
    if not _draw_cache_enabled:
        return compute()
    hit = _draw_cache.get(key)
    if hit is not None:
        _draw_stats["hits"] += 1
        return hit
    _draw_stats["misses"] += 1
    val = compute()
    if len(_draw_cache) >= _DRAW_CACHE_MAX:
        _draw_cache.clear()
    _draw_cache[key] = val
    return val


def _has_current_rig(context):
    if not _draw_cache_enabled or not character.memo_enabled():
        return pm.current_rig(context) is not None
    scene = getattr(context, "scene", None)
    if scene is None:
        return False
    vl = getattr(context, "view_layer", None)
    active = vl.objects.active if vl is not None else None
    picked = getattr(scene, "ky_character", None)
    key = (
        "has_rig",
        _draw_epoch,
        character._epoch,
        scene.as_pointer(),
        vl.as_pointer() if vl is not None else 0,
        active.as_pointer() if active is not None else 0,
        picked.as_pointer() if picked is not None else 0,
        len(bpy.data.objects),
    )
    return _draw_memo(key, lambda: pm.current_rig(context) is not None)


def _has_any_character(context, scene):
    if not _draw_cache_enabled:
        return bool(pm.find_characters(scene))
    if _has_current_rig(context):
        return True
    rig = pm.current_rig(context)
    key = (
        "any_char",
        _draw_epoch,
        character._epoch if character.memo_enabled() else 0,
        scene.as_pointer(),
        len(scene.objects),
        _rig_signature(rig),
    )
    return _draw_memo(key, lambda: bool(pm.find_characters(scene)))


def _has_multiple_rigs(context):
    if not _draw_cache_enabled or not character.memo_enabled():
        return len(character.rigs(context)) >= 2
    scene = getattr(context, "scene", None)
    if scene is None:
        return False
    vl = getattr(context, "view_layer", None)
    key = (
        "multi_rig",
        _draw_epoch,
        character._epoch,
        scene.as_pointer(),
        vl.as_pointer() if vl is not None else 0,
        len(bpy.data.objects),
    )
    return _draw_memo(key, lambda: len(character.rigs(context)) >= 2)


def _draw_fast_preview_toggle(layout, context):
    """Draw Full look | Fast preview, Auto play toggle (B3), Reference popover, and Fast Preview options."""
    scene = context.scene
    row = layout.row(align=True)
    switch_row = row.row(align=True)
    switch_row.enabled = pm.is_enabled(scene) or _has_any_character(context, scene)
    switch_row.prop(scene, "ky_view_mode", expand=True)
    row.prop(scene, "ky_perf_auto", text="", icon="PLAY", toggle=True)
    row.popover(panel="KYOUSHVI_PT_ReferencePopover", text="", icon="WINDOW")
    row.popover(
        panel=performance_mode_ui.KYOUSHVI_PT_FastPreviewOptions.__name__,
        text="",
        icon="PREFERENCES",
    )


class KYOUSHVI_PT_ReferencePopover(Panel):
    """Reference video or picture controls, opened from the top bar on any tab (D-7 = B3)."""
    bl_label = "Reference"
    bl_idname = "KYOUSHVI_PT_ReferencePopover"
    bl_space_type = "VIEW_3D"
    bl_region_type = "HEADER"
    bl_ui_units_x = 13

    def draw(self, context):
        from setup_wizard.kyoushvi import animate_sections
        layout = self.layout
        rig = pm.current_rig(context)
        text, clear, enabled, icon = animate_sections.reference_status(context, rig)
        head = layout.row(align=True)
        head.label(text="Reference", icon=animate_sections.ICONS["reference"])
        if enabled:
            animate_sections.draw_status(head, context, "Reference", text, clear, enabled, icon)
        animate_sections.draw_reference(layout, context)


def tab_shows(context, tab, needs_character=True):
    """True while `tab` is the open tab and, when `needs_character`, the scene has a character."""
    if open_tab(context) != tab:
        return False
    return not needs_character or _has_current_rig(context)


class KYOUSHVI_PT_Animate(_AnimatePanel, Panel):
    bl_label = "Animate"
    bl_idname = "KYOUSHVI_PT_Animate"
    bl_order = ORDER["animate"]
    # The logo is the very top of the tab (Kyoushvi, 19 Nov 2026): no header bar above it. The version is in
    # About and in Preferences.
    bl_options = {"HIDE_HEADER"}

    def draw(self, context):
        layout = self.layout
        state = window_manager(context)   # the tabs are panel state: no undo step per click (UX-16)
        branding.draw_logo(layout, context)   # AniMate! by kyoushvi, above the Full look | Fast preview switch
        _draw_fast_preview_toggle(layout, context)
        # Four labelled tabs need about 360 px. In a narrower sidebar every tab shows its icon and
        # only the open tab also shows its name.
        scale = context.preferences.system.ui_scale or 1.0  # 0 without a window
        wide = context.region is None or context.region.width >= _WIDE_SIDEBAR * scale
        if wide:  # a grid keeps the five buttons equally wide
            tabs = layout.grid_flow(row_major=True, columns=len(TABS), even_columns=True, even_rows=True, align=True)
        else:
            tabs = layout.row(align=True)
            # A row keeps an icon-only button as narrow as its icon; widen those a little. The open
            # tab, the only one with text, takes the rest of the row either way.
            tabs.scale_x = NARROW_TAB_SCALE_X
        tabs.scale_y = TAB_SCALE_Y
        active_tab = open_tab(context)
        for value, label, _description, icon, _number in TABS:
            if value == active_tab:
                tabs.prop_enum(state, "ky_tab", value, text=label, icon=icon)
            else:
                tabs.prop_enum(state, "ky_tab_switch", value, text=label if wide else "", icon=icon)
        draw_character_picker(layout, context)
        # U-03: the one next step of the short (right after a setup: the frame rate), on every tab
        next_step.draw_card(layout, context)
        posing.draw_bar(layout, context)   # U-06: the Pose row, first in the Body tab (Body only)


class _TabPanel(_AnimatePanel):
    """One section of a tab: a top-level panel with its own header bar, shown while its tab is open
    and, when it needs one, the scene has a character (otherwise KYOUSHVI_PT_AnimateEmpty shows)."""
    tab = ""
    needs_character = True

    @classmethod
    def poll(cls, context):
        return tab_shows(context, cls.tab, cls.needs_character)


def _display_name(rig):
    """The character's readable name (U-04): typed on the card, else the per-game rule (character_profile)."""
    return character.display_name(rig)


def _get_name(rig):
    """Object.ky_name: the name the card shows and edits."""
    return character.display_name(rig) if pm.is_character(rig) else ""


def _set_name(rig, value):
    """A typed name wins over the rule (it is kept in rig["ky_display_name"]); an empty name, or the rule's own
    name, takes the typed one away. Only the display changes: the rig, its objects and rig["gacha_character"]
    keep their names, so nothing that finds the character by name breaks."""
    from setup_wizard.kyoushvi import character_profile
    value = (value or "").strip()
    if value and value != character_profile.rule_display_name(rig, rig.name):
        rig[character_profile.NAME_EDIT] = value
    elif character_profile.NAME_EDIT in rig:
        del rig[character_profile.NAME_EDIT]
    invalidate_draw_cache()


def _game_name(rig):
    return str(rig.get(pm.GAME_KEY, "")).replace("_", " ").title()


def _character_line(context):
    """(name, game) of the character Animate works on, or None."""
    rig = pm.current_rig(context)
    if rig is None:
        return None
    return _display_name(rig), _game_name(rig)


# ---------------------------------------------------------------- character picker (spec R2)
# The picked rig is kept in Scene.ky_character, which pm.current_rig() reads for every feature.
# The dropdown is a separate enum so it always names the rig in use, also before anything is picked. The panel
# draws the window manager's copy (WindowManager.ky_character_choice): a pick makes no undo step (S1-95).
_picker_items = []  # Blender needs the item strings kept alive while the menu is open


def _is_scene_character(scene, obj):
    return pm.is_character(obj) and scene.objects.get(obj.name) == obj


def _picker_view_layer(scene):
    return bpy.context.view_layer if bpy.context.scene == scene else None


def _character_items(scene, _context):
    # only the characters the buttons can work on: in the view layer, visible, not linked (S1-04)
    rigs = character.rigs(scene=scene, view_layer=_picker_view_layer(scene)) if scene is not None else []
    names = [_display_name(rig) for rig in rigs]
    items = []
    for number, rig in enumerate(rigs):
        label = names[number] if names.count(names[number]) == 1 else "%s (%s)" % (names[number], rig.name)
        items.append((rig.name, label, "Animate works on %s (%s)" % (label, _game_name(rig) or "rig"),
                      "ARMATURE_DATA", number))
    _picker_items[:] = items or [("NONE", "No character", "Set up a character first", "BLANK1", 0)]
    return _picker_items


def _tab_number(tab):
    mapped = map_legacy_tab(tab)
    return next(number for value, _label, _description, _icon, number in TABS if value == mapped)


def _tab_value(number):
    for value, _label, _description, _icon, item in TABS:
        if item == number:
            return value
    return map_legacy_tab(number)


def _get_tab_switch(state):
    return _tab_number(open_tab(None) if state is None else map_legacy_tab(getattr(state, "ky_tab", "CHARACTER")))


def _set_tab_switch(state, number):
    state.ky_tab = _tab_value(number)


def _get_scene_tab(_scene):
    """Scene.ky_tab, kept for scripts: the open tab is the window manager's."""
    return _tab_number(open_tab())


def _set_scene_tab(_scene, number):
    show_tab(None, _tab_value(number))


def _window_character_items(_state, context):
    scene = getattr(context, "scene", None) if context is not None else None
    return _character_items(scene or bpy.context.scene, context)


def _get_window_picked(_state):
    return _get_picked(bpy.context.scene)


def _set_window_picked(_state, value):
    _set_picked(bpy.context.scene, value)


def _get_picked(scene):
    view_layer = _picker_view_layer(scene)
    rigs = character.rigs(scene=scene, view_layer=view_layer)
    rig = character.scene_rig(scene, view_layer)
    return rigs.index(rig) if rig in rigs else 0


def _set_picked(scene, value):
    rigs = character.rigs(scene=scene, view_layer=_picker_view_layer(scene))
    if 0 <= value < len(rigs):
        pick_character(bpy.context, rigs[value])


def pick_character(context, rig):
    """Make `rig` the character Animate works on: in Object Mode it also becomes the active object, in Pose Mode
    the pose moves to it (character.pick). When it cannot be picked, Activity says why."""
    reason = character.pick(context, rig)
    if reason:
        activity.log(context, activity.WARNING, reason)


def draw_character_picker(layout, context):
    """Which character the buttons work on; shown only when more than one can be worked on."""
    if not _has_multiple_rigs(context):
        return
    row = layout.row(align=True)
    row.label(text="Character")
    row.prop(window_manager(context), "ky_character_choice", text="")


_MSGBUS_OWNER = object()


def _follow_active_object():
    """Selecting a character (or one of its meshes) in the viewport also picks it in the panel."""
    context = bpy.context
    scene, view_layer = context.scene, context.view_layer
    if scene is None or view_layer is None or not hasattr(scene, "ky_character"):
        return
    rig = character.rig_of(view_layer.objects.active, character.rigs(scene=scene, view_layer=view_layer))
    if rig is not None and scene.ky_character != rig:
        scene.ky_character = rig


@persistent
def _subscribe(*_args):
    bpy.msgbus.clear_by_owner(_MSGBUS_OWNER)
    bpy.msgbus.subscribe_rna(key=(bpy.types.LayerObjects, "active"), owner=_MSGBUS_OWNER, args=(),
                             notify=_follow_active_object)


def game_row_here(context):
    """True while the Game list belongs in the Character section: no character yet, or the files did not
    tell the game. Once a character is set up with a known game it moves to Setup options."""
    return pm.current_rig(context) is None or context.scene.ky_game_hint.startswith("Game not")


def draw_game_row(layout, context):
    """The Game list, with the detection hint right under it (the hint says "above")."""
    scene = context.scene
    layout.prop(scene, "game_type_dropdown", text="Game")
    if scene.ky_game_hint:
        activity.draw_wrapped(layout, context, "INFO", scene.ky_game_hint)


def _has_broken_textures_or_parts(scene):
    """True when the character has broken textures or broken parts that need Fix Textures / Repair Look (D-4)."""
    if getattr(scene, "ky_broken_textures", 0) > 0:
        return True
    if getattr(scene, "ky_broken_parts", 0) > 0:
        return True
    from setup_wizard.kyoushvi import setup_report, setup_report_ui
    report = setup_report_ui.load_report(scene)
    return bool(setup_report.broken_parts(report))


def _draw_shader_card_row(layout, context, rig):
    """Shader choice inside the Character card: show Apply only when the choice differs from applied (B3)."""
    game = str(rig.get("gacha_game", ""))
    if game not in shader_choice.CHOICES:
        return
    scene = context.scene
    prop = "ky_shader_wuwa" if game == shader_choice.WUWA else "ky_shader_endfield"
    picked = getattr(scene, prop)
    current = rig.get(shader_choice.APPLIED, "BUILT_IN")
    target, files, _reason = shader_choice.wanted(scene, rig)
    borrowed = bool(files) and len(files) > 2 and bool(files[2])   # no XIYAG preset of its own (X-08)
    row = layout.row(align=True)
    row.prop(scene, prop, text="")
    if current != picked or shader_choice.other_donor(rig, target, files):
        row.operator(shader_choice.KYOUSHVI_OT_SwitchShader.bl_idname, text="Apply", icon="MATERIAL")
    if borrowed and picked == "XIYAG" and hasattr(rig, "ky_xiyag_donor"):
        layout.prop(rig, "ky_xiyag_donor")       # whose XIYAG look (X-09); Apply appears when it changes
    if current == "XIYAG" and picked == "XIYAG" and hasattr(rig, "ky_xiyag_skin"):
        layout.prop(rig, "ky_xiyag_skin", slider=True)   # paler / warmer XIYAG skin (X-10)
    lines = shader_choice.card_lines(scene, rig)
    for icon, text in lines:
        activity.draw_wrapped(layout, context, icon, text)
    if any(text.endswith("no XIYAG preset for this character") for _icon, text in lines):
        layout.operator(shader_choice.KYOUSHVI_OT_PickXiyagFolder.bl_idname, icon="FILE_FOLDER")
    shader_choice.draw_notables(layout, scene, rig, lines)   # Dirt slider / Find NoTables File (X-11)


class KYOUSHVI_PT_AnimateCharacter(_TabPanel, Panel):
    bl_label = "Character"
    bl_idname = "KYOUSHVI_PT_AnimateCharacter"
    bl_order = ORDER["character"]
    tab = "CHARACTER"
    needs_character = False

    def draw_header(self, _context):
        self.layout.label(icon="USER")

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        column = layout.column()
        button = column.row()
        button.scale_y = MAIN_SCALE_Y
        button.operator(KYOUSHVI_OT_SetupCharacter.bl_idname, text="Set Up Character...", icon="FILEBROWSER")
        if scene.ky_character_path:
            row = column.row(align=True)
            row.label(text=os.path.basename(os.path.normpath(bpy.path.abspath(scene.ky_character_path))),
                      icon="FILE_FOLDER")
            row.operator(KYOUSHVI_OT_SetupCharacter.bl_idname, text="Again", icon="FILE_REFRESH").again = True
        if game_row_here(context):
            draw_game_row(column, context)
        elif scene.ky_game_hint and not scene.ky_game_hint.startswith("Game"):  # e.g. the folder is gone
            activity.draw_wrapped(column, context, "INFO", scene.ky_game_hint)
        line = _character_line(context)
        rig = pm.current_rig(context) if line else None
        if line:
            card = layout.box()
            if rig is not None and hasattr(rig, "ky_name"):   # U-04: the name is editable on the card
                card.prop(rig, "ky_name", text="", icon="ARMATURE_DATA")
            else:
                card.label(text=line[0], icon="ARMATURE_DATA")
            if line[1]:
                card.label(text=line[1], icon="WORLD")
            status = card.column()
        else:
            status = layout.column()
        from setup_wizard.services.isolation import isolation_service
        isolation_service.draw_setup_status_box(status, context, column)
        broken = bool(line) and _has_broken_textures_or_parts(scene)
        if line:
            _draw_shader_card_row(status, context, rig)
            light_aim.draw(status, context, rig)   # Turn / Height of the Light empty (X-14)
            if broken:   # D-4: Fix Textures shows in the card only when something is broken
                texture_fix.draw(status, context)
        else:   # W-07: a Rigify rig that Animate did not set up can still give its motion
            from setup_wizard.kyoushvi import copy_motion
            copy_motion.draw_motion_source_card(status, context)
        # Setup options live inside More (B3: 3 sections on Character tab)
        header, body = layout.panel("ky_more_character", default_closed=True)
        header.label(text="More")
        if body is None:
            return
        activity.draw_wrapped(body, context, "INFO", "Used by the next Set Up Character")
        if not game_row_here(context):  # the character is set up: its game is a setup option now
            draw_game_row(body.column(), context)
        shader = {"GENSHIN_IMPACT": "gi_shader_type", "ZENLESS_ZONE_ZERO": "zzz_shader_type"}.get(
            scene.game_type_dropdown, "")
        if shader and hasattr(scene, shader):
            body.prop(scene, shader, text="Shader at setup")
        rigger = getattr(scene, "character_rigger_props", None)
        if rigger is not None:
            # UX-05 / D-4: hair/clothes physics lives only in Polish > Hair & cloth (not duplicated here)
            body.prop(rigger, "disable_rigging", text="Skip rig (materials only)")
        if line and not broken:
            texture_fix.draw(body, context)


_DOT = " · "  # the same separator as the Animate tab's headers (animate_sections.DOT)
_LIT_FROM = {"LEFT": "lit from the left", "RIGHT": "lit from the right", "BACK": "lit from behind"}


def _enum_name(data, prop):
    item = data.bl_rna.properties[prop].enum_items.get(getattr(data, prop))
    return item.name if item is not None else str(getattr(data, prop))


def look_status(scene):
    """(header text, whether anything differs from the look the setup made) for the Look section."""
    parts = []
    if not scene.ky_look_outline:
        parts.append("no outline")
    if scene.ky_look_preset != "NEUTRAL":
        parts.append(_enum_name(scene, "ky_look_preset") + " light")
    elif abs(scene.ky_look_brightness - 1.0) > 1e-3 or any(abs(value - 1.0) > 1e-3 for value in scene.ky_look_color):
        parts.append("own light")
    if getattr(scene, "ky_shot_light", "FRONT") in _LIT_FROM:
        parts.append(_LIT_FROM[scene.ky_shot_light])
    if abs(getattr(scene, "ky_look_rim", 1.0) - 1.0) > 1e-3 and look.rim_trees(scene):
        parts.append("rim %.1f" % scene.ky_look_rim)
    if abs(scene.ky_look_eye_glow - 1.0) > 1e-3:
        parts.append("eye glow %.1f" % scene.ky_look_eye_glow)
    text = _DOT.join(parts) or "as set up"
    return text[0].upper() + text[1:], bool(parts)


class KYOUSHVI_PT_AnimateLook(_TabPanel, Panel):
    bl_label = "Look"
    bl_idname = "KYOUSHVI_PT_AnimateLook"
    bl_order = ORDER["look"]
    bl_options = {"DEFAULT_CLOSED"}
    tab = "CHARACTER"

    def draw_header(self, _context):
        self.layout.label(icon="SHADING_RENDERED")

    def draw_header_preset(self, context):
        from setup_wizard.kyoushvi import animate_sections  # it imports this module
        text, changed = look_status(context.scene)
        animate_sections.draw_status(self.layout, context, "Look", text, "kyoushvi.reset_look", changed)

    def draw(self, context):
        look.draw(self.layout, context)


class KYOUSHVI_PT_AnimateShader(_TabPanel, Panel):
    """The character's game shader settings (upstream's Item tab Character Settings, without lighting and
    physics; Kyoushvi 18 Nov 2026)."""
    bl_label = "Shader"
    bl_idname = "KYOUSHVI_PT_AnimateShader"
    bl_order = ORDER["shader"]
    bl_options = {"DEFAULT_CLOSED"}
    tab = "CHARACTER"

    @classmethod
    def poll(cls, context):
        from setup_wizard.kyoushvi import shader_settings
        return tab_shows(context, cls.tab, cls.needs_character) and shader_settings.has_settings(context)

    def draw_header(self, _context):
        self.layout.label(icon="NODE_MATERIAL")

    def draw_header_preset(self, context):
        from setup_wizard.kyoushvi import shader_settings
        self.layout.label(text=shader_settings.GAMES.get(shader_settings.game_of(pm.current_rig(context)), ""))

    def draw(self, context):
        from setup_wizard.kyoushvi import shader_settings
        shader_settings.draw(self.layout, context)


def draw_empty_card(layout, context):
    """The one card a tab that works on a character shows while the scene has none: the panel header
    says "No character yet", the card one short line and the way to the Character tab."""
    state = window_manager(context)
    activity.draw_wrapped(layout, context, "NONE", "The %s tab needs a character" % _enum_name(state, "ky_tab"))
    if character.all_rigs(context.scene):  # there is one, but it is hidden, excluded or linked: say which and why
        activity.draw_wrapped(layout, context, "INFO", character.why_none(context))
    row = layout.row()
    row.scale_y = MAIN_SCALE_Y
    row.prop_enum(state, "ky_tab", "CHARACTER", text="Go to Character", icon="USER")
    from setup_wizard.kyoushvi import copy_motion
    copy_motion.draw_motion_source_card(layout, context)   # W-07


class KYOUSHVI_PT_AnimateEmpty(_AnimatePanel, Panel):
    """The Body, Face, Polish or Shot tab while the scene has no character: one card instead of its sections."""
    bl_label = "No character yet"
    bl_idname = "KYOUSHVI_PT_AnimateEmpty"
    bl_order = ORDER["empty"]

    @classmethod
    def poll(cls, context):
        return open_tab(context) in NEEDS_CHARACTER and pm.current_rig(context) is None

    def draw_header(self, _context):
        self.layout.label(icon="INFO")

    def draw(self, context):
        draw_empty_card(self.layout, context)


def shot_status(scene):
    """The Shot header: format and framing once Make Shot Ready made the camera."""
    if not shorts_ready.shot_made(scene):
        return ""
    return scene.ky_shot_format + _DOT + _enum_name(scene, "ky_shot_framing")


class KYOUSHVI_PT_AnimateShot(_TabPanel, Panel):
    bl_label = "Shot"
    bl_idname = "KYOUSHVI_PT_AnimateShot"
    bl_order = ORDER["shot"]
    tab = "SHOT"

    def draw_header(self, _context):
        self.layout.label(icon="VIEW_CAMERA")

    def draw_header_preset(self, context):
        from setup_wizard.kyoushvi import animate_sections  # it imports this module
        animate_sections.draw_status(self.layout, context, "Shot", shot_status(context.scene))

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        song.draw_song(layout, context)  # the Song slot (S1-80): the scene's length and Dance's beat
        templates.draw_picker(layout, context)  # U-10: Dance / Sing / Showcase / Pose reveal
        layout.row(align=True).prop(scene, "ky_shot_format", expand=True)
        layout.row(align=True).prop(scene, "ky_shot_framing", expand=True)
        layout.prop(scene, "ky_shot_move", text="Camera")
        button = layout.row()
        button.scale_y = MAIN_SCALE_Y
        button.operator(shorts_ready.KYOUSHVI_OT_MakeShotReady.bl_idname, icon="OUTLINER_OB_CAMERA")
        note = layout.row()
        note.alignment = "CENTER"
        if shorts_ready.shot_made(scene):
            kind = "MP4" if scene.render.image_settings.file_format == "FFMPEG" else "PNG frames"
            note.label(text="%d x %d · %s fps · %s" % (
                scene.render.resolution_x, scene.render.resolution_y, shorts_ready.fps_label(scene.render), kind))
            shorts_ready.draw_camera_state(layout, context)
            why = camera_moves.stale(scene, scene.camera)
            if why:
                activity.draw_wrapped(layout, context, "INFO", why + ": press Make Shot Ready again")
        else:
            note.label(text="creates the camera, sets the size")
        # Shot options + Background + extra camera controls live under More (B3: <= 5 controls before More)
        header, body = layout.panel("ky_more_shot", default_closed=True)
        header.label(text="More")
        if body is None:
            return
        shot_extras.draw(body, context)
        cam_col = body.column(align=True)
        cam_col.prop(scene, "ky_shot_angle", text="Angle")
        cam_row = cam_col.row(align=True)
        cam_row.prop(scene, "ky_shot_handheld", text="Handheld", icon=ui_style.ICONS["handheld"], toggle=True)
        cam_row.prop(scene, "ky_shot_beat_zoom", text="Beat Zoom", icon="SOUND", toggle=True)
        shot_extras.draw_cast(body, context)
        shorts_ready.draw_advanced(body, context)


def fps_text(render):
    return shorts_ready.fps_label(render) + " fps"  # written as Shot options writes it


def output_lines(scene):
    """(icon, text) lines saying where Render puts its files, for the Render section."""
    render = scene.render
    video = render.image_settings.file_format == "FFMPEG"
    what = "Video" if video else "Frames"
    if render.filepath.startswith("//") and not bpy.data.filepath:
        # "//" means next to the .blend file; unsaved, Blender would write next to its own program.
        folder = os.path.dirname(render.filepath[2:].replace("\\", "/"))
        where = ("ERROR", "Save the .blend file first: the %s go%s %snext to it" % (
            what.lower(), "es" if video else "", "in the %s folder " % folder if folder else ""))
    else:
        where = ("FILE_FOLDER", "%s: %s" % (what, render.frame_path(frame=scene.frame_start)))
    return [where, render_output.still_line(scene)]   # U-08: Render Image saves the still itself


class KYOUSHVI_PT_AnimateRender(_TabPanel, Panel):
    bl_label = "Render"
    bl_idname = "KYOUSHVI_PT_AnimateRender"
    bl_order = ORDER["render"]
    tab = "SHOT"

    def draw_header(self, _context):
        self.layout.label(icon=ui_style.ICONS["render"])

    def draw_header_preset(self, context):
        from setup_wizard.kyoushvi import animate_sections
        render = context.scene.render
        percent = render.resolution_percentage
        size = "%d×%d" % (render.resolution_x * percent // 100, render.resolution_y * percent // 100)
        animate_sections.draw_status(self.layout, context, "Render", size)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        render = scene.render
        # Read only: Shot > More owns the frame rate and size, so each is set in one place.
        percent = render.resolution_percentage
        column = layout.column(align=True)
        size = "%d x %d" % (render.resolution_x * percent // 100, render.resolution_y * percent // 100)
        column.label(
            text="%s%s · %s · frames %d–%d" % (
                size, "" if percent == 100 else " (%d%%)" % percent, fps_text(render),
                scene.frame_start, scene.frame_end,
            ),
            icon="IMAGE_DATA",
        )
        song.draw_sound(column, context)  # what the video will sound like (S1-80)
        # B3 + W-06: compact Memory Saver toggle before More (Check VRAM in More; Apply Cap only when over threshold)
        active = vram.is_laptop_safe(scene)
        layout.operator(
            vram.KYOUSHVI_OT_ToggleLaptopSafe.bl_idname,
            text="Memory Saver: On" if active else "Memory Saver",
            icon="SHADING_RENDERED",
            depress=active,
        )
        if vram.estimate_scene(scene)["over_threshold"]:
            layout.operator(vram.KYOUSHVI_OT_ApplyVramCap.bl_idname, icon="ERROR")
        has_camera = scene.camera is not None
        if not has_camera:  # Blender would stop with "No camera found in scene"
            activity.draw_wrapped(layout, context, "ERROR", "No camera yet: make the shot first", alert=True)
        render_output.draw_save_row(layout, context)   # U-08: "Save .blend now" while unsaved or changed
        # B3: ONE main button (Render Video) + Preview Video (50%); Render Image lives in More
        main_row = layout.row(align=True)
        main_row.scale_y = MAIN_SCALE_Y
        main_row.enabled = has_camera
        main_row.operator("render.render", text="Render Video", icon=ui_style.ICONS["render_video"]).animation = True
        prev_row = layout.row(align=True)
        prev_row.enabled = has_camera and not preview_video.is_running()
        prev_row.operator(
            preview_video.KYOUSHVI_OT_RenderPreviewVideo.bl_idname,
            text="Preview Video (50%)",
            icon=ui_style.ICONS["preview_video"],
        )
        render_output.draw_output(layout, context)   # U-08: Open Folder | Play for the last video or image
        header, body = layout.panel("ky_more_render", default_closed=True)
        header.label(text="More")
        if body is None:
            return
        img_row = body.row(align=True)
        img_row.enabled = has_camera
        img_row.operator(render_output.KYOUSHVI_OT_RenderImage.bl_idname, text="Render Image",
                         icon=ui_style.ICONS["render_image"])   # U-08: saved next to the video, no Save As
        body.operator(vram.KYOUSHVI_OT_CheckVram.bl_idname, icon="MEMORY")
        for icon, text in output_lines(scene):
            activity.draw_wrapped(body, context, icon, text, max_lines=4)


class KYOUSHVI_PT_AnimateRenderFormats(_TabPanel, Panel):
    bl_label = "Batch formats"
    bl_idname = "KYOUSHVI_PT_AnimateRenderFormats"
    bl_order = ORDER["render_formats"]
    bl_options = {"DEFAULT_CLOSED"}
    tab = "SHOT"

    def draw_header(self, _context):
        self.layout.label(icon="RENDERLAYERS")

    def draw(self, context):
        shot_extras.draw_batch(self.layout, context, main_scale=MAIN_SCALE_Y)


class KYOUSHVI_PT_AnimateActivity(_AnimatePanel, Panel):
    """Activity, the last panel of every tab: what Animate did last and the Fast preview status."""
    bl_label = "Activity"
    bl_idname = "KYOUSHVI_PT_AnimateActivity"
    bl_order = ORDER["activity"]
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, _context):
        self.layout.label(icon="SORTTIME")

    def draw_header_preset(self, context):
        activity.draw_header(self.layout, context)

    def draw(self, context):
        activity.draw(self.layout, context)


_CLASSES = (
    KYOUSHVI_OT_SetupCharacter, KYOUSHVI_OT_PoseCharacter, KYOUSHVI_PT_ReferencePopover,
    KYOUSHVI_PT_Animate, KYOUSHVI_PT_AnimateEmpty,
    KYOUSHVI_PT_AnimateCharacter, KYOUSHVI_PT_AnimateLook, KYOUSHVI_PT_AnimateShader,
    KYOUSHVI_PT_AnimateShot, KYOUSHVI_PT_AnimateRender,
    KYOUSHVI_PT_AnimateRenderFormats, KYOUSHVI_PT_AnimateActivity,
)
# Each tab's own top-level panels, top to bottom (Character and Shot live here; Body, Face and Polish
# are registered by animate_sections.py and ae_curve.py).
TAB_PANELS = {
    "CHARACTER": (KYOUSHVI_PT_AnimateCharacter, KYOUSHVI_PT_AnimateLook, KYOUSHVI_PT_AnimateShader),
    "SHOT": (KYOUSHVI_PT_AnimateShot, KYOUSHVI_PT_AnimateRender, KYOUSHVI_PT_AnimateRenderFormats),
}


_PICKER_TEXT = ("The character the Animate buttons work on. Selecting a character in the viewport also picks it "
                "here")
# Panel state (S1-95): on the window manager, so a click makes no undo step and nothing is keyframed or saved per
# scene. Not animatable (options=set()).
_WINDOW_PROPERTIES = {
    "ky_tab": bpy.props.EnumProperty(name="Tab", items=TABS, default="CHARACTER", options=set(),
                                     description="Which part of the Animate panel to show"),
    # The tab buttons that are not open set ky_tab through this twin. Blender keeps the button under the
    # mouse from the last redraw: if the clicked icon-only button were the same property as the open tab
    # (icon and name), its icon would stay centred and be drawn under the name.
    "ky_tab_switch": bpy.props.EnumProperty(
        name="Tab", items=TABS, get=_get_tab_switch, set=_set_tab_switch, options=set(),
        description="Which part of the Animate panel to show"),
    "ky_character_choice": bpy.props.EnumProperty(
        name="Character", items=_window_character_items, get=_get_window_picked, set=_set_window_picked,
        options=set(), description=_PICKER_TEXT),
}
# U-04: the character's display name, edited on the card (Character tab). Not stored itself: the typed name is
# rig["ky_display_name"] (character_profile.NAME_EDIT), so files without the add-on keep it.
_OBJECT_PROPERTIES = {
    "ky_name": bpy.props.StringProperty(
        name="Name", get=_get_name, set=_set_name, options=set(),
        description="The name Animate shows for this character (picker, Activity). Type to rename it; clear it to "
                    "get the name from the character's folder back. The rig and its objects keep their names"),
}
_SCENE_PROPERTIES = {
    # Pass-throughs to the window manager's tab, for scripts and older tests: the panel never draws them.
    "ky_tab": bpy.props.EnumProperty(name="Tab", items=_SCENE_TAB_ITEMS, get=_get_scene_tab, set=_set_scene_tab,
                                     options={"HIDDEN"}, description="Which part of the Animate panel to show"),
    "ky_tab_switch": bpy.props.EnumProperty(
        name="Tab", items=_SCENE_TAB_ITEMS, get=_get_scene_tab, set=_set_scene_tab, options={"HIDDEN"},
        description="Which part of the Animate panel to show"),
    "ky_character": bpy.props.PointerProperty(
        name="Character", type=bpy.types.Object, poll=_is_scene_character,
        description="The character the Animate buttons work on"),
    "ky_character_choice": bpy.props.EnumProperty(
        name="Character", items=_character_items, get=_get_picked, set=_set_picked,
        options={"HIDDEN"},  # a picker, not something to keyframe; the panel draws the window manager's
        description=_PICKER_TEXT),
    "ky_character_path": bpy.props.StringProperty(
        name="Character Folder", subtype="FILE_PATH", default="", update=_on_path_changed,
        description="Folder, zip or model file of the character to set up. Click the folder icon to browse"),
    "ky_game_hint": bpy.props.StringProperty(name="Game Hint", default="", options={"HIDDEN"}),
    # D-5 (Q-06): read through keyops.keeps_every_frame() by Make Spring, Copy Motion / Apply and Make Ragdoll.
    keyops.EVERY_FRAME_PROP: bpy.props.BoolProperty(
        name="Every-frame keys", default=False, options=set(),
        description="Keep a key on every frame, exactly as made. Off: Animate keeps only the keys the motion needs "
                    "(at most 0.3° or 0.5 mm away), easier to edit and lighter"),
}


def register():
    branding.load_logo()
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for name, prop in _WINDOW_PROPERTIES.items():
        setattr(bpy.types.WindowManager, name, prop)
    for name, prop in _OBJECT_PROPERTIES.items():
        setattr(bpy.types.Object, name, prop)
    for cls in _CLASSES:  # safe to repeat, like the rest of the fork
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    next_step.register()   # the Next card's own buttons (U-03)
    render_output.register()   # Render Image that saves, Open Folder, Play (U-08)
    migrate.add_step(
        "tabs",
        _migrate_tabs,
        lambda n: "panel tab updated" if n == 1 else "%d panel tabs updated" % n,
        scene=True,
    )
    _subscribe()
    if _subscribe not in bpy.app.handlers.load_post:  # a loaded file drops message bus subscriptions
        bpy.app.handlers.load_post.append(_subscribe)
    for name in _DRAW_HARD_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_draw_invalidate not in handlers:
            handlers.append(_on_draw_invalidate)
    if _on_draw_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_draw_depsgraph)
    invalidate_draw_cache()


def unregister():
    if _on_draw_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_draw_depsgraph)
    for name in _DRAW_HARD_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_draw_invalidate in handlers:
            handlers.remove(_on_draw_invalidate)
    invalidate_draw_cache()
    if _subscribe in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_subscribe)
    bpy.msgbus.clear_by_owner(_MSGBUS_OWNER)
    migrate.remove_step("tabs")
    render_output.unregister()
    next_step.unregister()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _WINDOW_PROPERTIES:
        if hasattr(bpy.types.WindowManager, name):
            delattr(bpy.types.WindowManager, name)
    for name in _OBJECT_PROPERTIES:
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    branding.free_logo()
