# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-01 throwaway mockup panels for comparing Sidebar IA Option A (4 fixed tabs) vs Option B (5 task tabs).

NEVER imported or registered by setup_wizard. Registered only on demand by tests/kyoushvi/u_01_mockups_blender.py
or tools/kyoushvi/mockups/capture_u01.py while taking 280 px windowed screenshots (ROADMAP-10 U-01, D-4, D-7).
"""
import sys

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

MAIN_SCALE_Y = 1.25
TAB_SCALE_Y = 1.15
NARROW_TAB_SCALE_X = 1.25
WIDE_SIDEBAR_PX = 360
MOCKUP_CATEGORY = "Animate"

SHADER_ITEMS = (
    ("BUILT_IN", "Gustling Waters", "Built-in Wuthering Waves shader (default)"),
    ("JONN", "Jonn (Experimental)", "Community shader (experimental)"),
)

MOTION_KIND_ITEMS = (
    ("WALK", "Walk", "Walk cycle from key poses"),
    ("DANCE", "Dance", "Dance motion synced to song or BPM"),
    ("IDLE", "Idle", "Living idle layer (absorbs Magic breathing per D-4)"),
)

WALK_BODY_ITEMS = (("FEMALE", "Female", ""), ("MALE", "Male", ""))
WALK_STYLE_ITEMS = (("CASUAL", "Casual", ""), ("HAPPY", "Happy", ""), ("TIRED", "Tired", ""), ("CUTE", "Cute", ""))
WALK_MODE_ITEMS = (("IN_PLACE", "In Place", ""), ("FORWARD", "Forward", ""))

HAIR_FEEL_ITEMS = (("NATURAL", "Natural", ""), ("SOFT", "Soft", ""), ("BOUNCY", "Bouncy", ""), ("STIFF", "Stiff", ""))
RAGDOLL_MODE_ITEMS = (("LIMP", "Limp", ""), ("POWERED", "Powered", ""))
EXPRESSION_ITEMS = (("NEUTRAL", "Neutral", ""), ("HAPPY", "Happy", ""), ("SHY", "Shy", ""), ("WINK", "Wink", ""))
GAZE_ITEMS = (("CAMERA", "Camera", ""), ("FORWARD", "Forward", ""), ("TARGET", "Target", ""))
FORMAT_ITEMS = (("9_16", "9:16", ""), ("4_5", "4:5", ""), ("1_1", "1:1", ""), ("16_9", "16:9", ""))
FRAMING_ITEMS = (("FULL", "Full", ""), ("HALF", "Half", ""), ("FACE", "Face", ""))
CAM_MOVE_ITEMS = (("STILL", "Still", ""), ("FOLLOW", "Follow", ""), ("PUSH_IN", "Push-in", ""), ("ORBIT", "Orbit", ""))
FPS_ITEMS = (("24", "24 fps", ""), ("30", "30 fps", ""), ("60", "60 fps", ""))
BG_ITEMS = (("KEEP", "Keep", ""), ("ALPHA", "Alpha PNG", ""), ("SOLID", "Solid", ""))
GAME_ITEMS = (
    ("WUTHERING_WAVES", "Wuthering Waves", ""),
    ("ARKNIGHTS_ENDFIELD", "Arknights Endfield", ""),
    ("NEVERNESS_TO_EVERNESS", "Neverness to Everness", ""),
    ("PMX", "PMX / MMD", ""),
)
VIEW_MODE_ITEMS = (("FULL", "Full look", ""), ("FAST", "Fast preview", ""))
LOOK_PRESET_ITEMS = (("NEUTRAL", "As set up", ""), ("WARM", "Warm", ""), ("COOL", "Cool", ""), ("NIGHT", "Night", ""))
LIGHT_DIR_ITEMS = (("FRONT", "Front", ""), ("LEFT", "Left", ""), ("RIGHT", "Right", ""), ("BACK", "Back", ""))

MOCKUP_A_TABS = (
    {"id": "CHARACTER", "label": "Character", "icon": "OUTLINER_OB_ARMATURE"},
    {"id": "ANIMATE", "label": "Animate", "icon": "POSE_HLT"},
    {"id": "SHOT", "label": "Shot", "icon": "VIEW_CAMERA"},
    {"id": "RENDER", "label": "Render", "icon": "OUTPUT"},
)

MOCKUP_B_TABS = (
    {"id": "CHARACTER", "label": "Character", "icon": "OUTLINER_OB_ARMATURE"},
    {"id": "BODY", "label": "Body", "icon": "POSE_HLT"},
    {"id": "FACE", "label": "Face", "icon": "SHAPEKEY_DATA"},
    {"id": "POLISH", "label": "Polish", "icon": "SHADERFX"},
    {"id": "SHOT", "label": "Shot", "icon": "VIEW_CAMERA"},
)

TAB_ENUM_ITEMS = (
    ("CHARACTER", "Character", "Set up character, look and shader", "OUTLINER_OB_ARMATURE", 0),
    ("ANIMATE", "Animate", "All animation tools (Option A)", "POSE_HLT", 1),
    ("BODY", "Body", "Motion, poses, hands and ragdoll (Option B)", "POSE_HLT", 2),
    ("FACE", "Face", "Expressions, eyes and lipsync (Option B)", "SHAPEKEY_DATA", 3),
    ("POLISH", "Polish", "Magic, hair/cloth/chest and easing (Option B)", "SHADERFX", 4),
    ("SHOT", "Shot", "Camera, song and render", "VIEW_CAMERA", 5),
    ("RENDER", "Render", "Export video or image (Option A)", "OUTPUT", 6),
)

# Click-path comparison across 5 common Kyoushvi jobs (1 click = 1 UI click: tab, section header, option, button,
# or file-dialog confirm). Verified by tests/kyoushvi/u_01_mockups_blender.py.
CLICK_PATHS = (
    {
        "id": "setup",
        "job_id_text": "1. Set up karakter (scene kosong -> Changli siap)",
        "today": {
            "clicks": 2,
            "extra_note": "+2 klik nanti untuk bangun Face Sliders & Hand Sliders manual",
            "steps": (
                "Character > Set Up Character...",
                "Pilih folder Changli + konfirmasi",
            ),
        },
        "A": {
            "clicks": 2,
            "extra_note": "Face & Hand sliders otomatis dibangun saat setup (D-4)",
            "steps": (
                "Character > Set Up Character...",
                "Pilih folder Changli + konfirmasi",
            ),
        },
        "B": {
            "clicks": 2,
            "extra_note": "Face & Hand sliders otomatis dibangun saat setup (D-4)",
            "steps": (
                "Character > Set Up Character...",
                "Pilih folder Changli + konfirmasi",
            ),
        },
    },
    {
        "id": "walk",
        "job_id_text": "2. Buat jalan (Walk Casual, dari tab Character setelah setup)",
        "today": {
            "clicks": 2,
            "extra_note": "Motion sudah terbuka di tab Animate",
            "steps": (
                "Klik tab Animate",
                "Motion > Make Walk",
            ),
        },
        "A": {
            "clicks": 2,
            "extra_note": "Motion sudah terbuka di tab Animate (tanpa toggle Chest ganda)",
            "steps": (
                "Klik tab Animate",
                "Motion > Make Walk",
            ),
        },
        "B": {
            "clicks": 2,
            "extra_note": "Motion sudah terbuka di tab Body",
            "steps": (
                "Klik tab Body",
                "Motion > Make Walk",
            ),
        },
    },
    {
        "id": "alive",
        "job_id_text": "3. Hidupkan karakter (Magic + Hair & cloth + Chest, dari Motion)",
        "today": {
            "clicks": 5,
            "extra_note": "Scroll melewati Face & Hands; Make Spring & Make Chest terpisah",
            "steps": (
                "Buka section Make it alive",
                "Klik Make Magic",
                "Scroll & buka section Hair & cloth",
                "Klik Make Spring",
                "Klik Make Chest",
            ),
        },
        "A": {
            "clicks": 4,
            "extra_note": "Masih perlu scroll melewati Face & Hands; Chest sudah gabung di Hair & cloth",
            "steps": (
                "Buka section Make it alive",
                "Klik Make Magic",
                "Scroll & buka section Hair & cloth",
                "Klik Make Hair & Cloth",
            ),
        },
        "B": {
            "clicks": 3,
            "extra_note": "0 scroll: Make it alive dan Hair & cloth langsung terbuka berdampingan di Polish",
            "steps": (
                "Klik tab Polish",
                "Make it alive > Make Magic",
                "Hair & cloth > Make Hair & Cloth",
            ),
        },
    },
    {
        "id": "short_15s",
        "job_id_text": "4. Buat short 15 dtk (Song + Dance + Lipsync + Hair & cloth + Shot Ready)",
        "today": {
            "clicks": 15,
            "extra_note": "3 pindah tab + scroll panjang + bangun Face Sliders & Chest terpisah",
            "steps": (
                "Klik tab Shot",
                "Song > Pick Song...",
                "Konfirmasi file lagu",
                "Klik tab Animate",
                "Motion > pilih Dance",
                "Motion > Make Dance",
                "Buka section Face & mouth",
                "Klik Make Face Sliders",
                "Klik Make Lipsync...",
                "Konfirmasi file vokal",
                "Scroll & buka section Hair & cloth",
                "Klik Make Spring",
                "Klik Make Chest",
                "Klik tab Shot",
                "Shot > Make Shot Ready",
            ),
        },
        "A": {
            "clicks": 13,
            "extra_note": "3 pindah tab + scroll melewati Hands; Face sliders & Chest sudah otomatis/gabung",
            "steps": (
                "Klik tab Shot",
                "Song > Pick Song...",
                "Konfirmasi file lagu",
                "Klik tab Animate",
                "Motion > pilih Dance",
                "Motion > Make Dance",
                "Buka section Face & mouth",
                "Klik Make Lipsync...",
                "Konfirmasi file vokal",
                "Scroll & buka section Hair & cloth",
                "Klik Make Hair & Cloth",
                "Klik tab Shot",
                "Shot > Make Shot Ready",
            ),
        },
        "B": {
            "clicks": 13,
            "extra_note": "0 scroll, tiap langkah satu tab jelas (Shot -> Body -> Face -> Polish -> Shot)",
            "steps": (
                "Klik tab Shot",
                "Song > Pick Song...",
                "Konfirmasi file lagu",
                "Klik tab Body",
                "Motion > pilih Dance",
                "Motion > Make Dance",
                "Klik tab Face",
                "Lipsync > Make Lipsync...",
                "Konfirmasi file vokal",
                "Klik tab Polish",
                "Hair & cloth > Make Hair & Cloth",
                "Klik tab Shot",
                "Shot > Make Shot Ready",
            ),
        },
    },
    {
        "id": "render",
        "job_id_text": "5. Render video MP4 (langsung setelah Make Shot Ready di tab Shot)",
        "today": {
            "clicks": 2,
            "extra_note": "Harus pindah ke tab Render; kalau lupa ubah fps/format harus bolak-balik ke Shot",
            "steps": (
                "Klik tab Render",
                "Render > Video",
            ),
        },
        "A": {
            "clicks": 2,
            "extra_note": "Masih pindah ke tab Render yang terpisah dari Shot",
            "steps": (
                "Klik tab Render",
                "Render > Render Video",
            ),
        },
        "B": {
            "clicks": 1,
            "extra_note": "Render langsung terbuka di bawah Shot pada tab yang sama (0 pindah tab)",
            "steps": (
                "Render > Render Video",
            ),
        },
    },
)


class KYOUSHVI_OT_MockupNoop(Operator):
    """Inactive placeholder button used only for U-01 mockup screenshots."""

    bl_idname = "kyoushvi.mockup_noop"
    bl_label = "Mockup Action"
    bl_description = "Mockup preview button (does not change the scene)"
    bl_options = {"INTERNAL"}

    action: StringProperty(default="")

    def execute(self, _context):
        return {"FINISHED"}


class KYOUSHVI_PG_MockupState(PropertyGroup):
    """Throwaway state properties for U-01 sidebar mockups."""

    active_tab: EnumProperty(name="Tab", items=TAB_ENUM_ITEMS, default="CHARACTER")
    view_mode: EnumProperty(name="View Mode", items=VIEW_MODE_ITEMS, default="FAST")
    perf_auto: BoolProperty(name="Auto", description="Fast preview while playing, Full look when stopped", default=True)
    ref_visible: BoolProperty(name="Reference", default=False)
    broken_textures: IntProperty(name="Broken Textures", default=0, min=0)
    shader_choice: EnumProperty(name="Shader", items=SHADER_ITEMS, default="BUILT_IN")
    look_preset: EnumProperty(name="Look", items=LOOK_PRESET_ITEMS, default="NEUTRAL")
    look_tint: FloatProperty(name="Tint", default=1.0, min=0.5, max=1.3)
    look_dir: EnumProperty(name="Light", items=LIGHT_DIR_ITEMS, default="FRONT")
    look_outline: BoolProperty(name="Outline", default=True)
    shader_shadow: FloatProperty(name="Shadow Ramp", default=0.5, min=0.0, max=1.0)
    shader_rim: FloatProperty(name="Rim Intensity", default=0.8, min=0.0, max=2.0)
    setup_game: EnumProperty(name="Game", items=GAME_ITEMS, default="WUTHERING_WAVES")
    setup_skip_rig: BoolProperty(name="Skip rig (materials only)", default=False)

    # Reference
    ref_opacity: FloatProperty(name="Opacity", default=0.85, min=0.1, max=1.0)
    ref_sound: BoolProperty(name="Sound", default=True)

    # Motion (single home for Walk / Dance / Idle; Idle absorbs Magic breathing per D-4)
    motion_kind: EnumProperty(name="Motion", items=MOTION_KIND_ITEMS, default="WALK")
    walk_body: EnumProperty(name="Body", items=WALK_BODY_ITEMS, default="FEMALE")
    walk_style: EnumProperty(name="Style", items=WALK_STYLE_ITEMS, default="CASUAL")
    walk_mode: EnumProperty(name="Mode", items=WALK_MODE_ITEMS, default="IN_PLACE")
    walk_cycles: IntProperty(name="Cycles", default=2, min=1, max=20)
    walk_stride: FloatProperty(name="Stride", default=1.0, min=0.3, max=1.8)
    walk_cycle_sec: FloatProperty(name="Cycle (s)", default=1.1, min=0.5, max=2.5)

    # Make it alive (Magic without Breathing; Overlap Selected merged in More per D-4)
    magic_overlap: BoolProperty(name="Overlap", default=True)
    magic_easing: BoolProperty(name="Easing", default=True)
    magic_blinks: BoolProperty(name="Blinks", default=True)
    magic_strength: FloatProperty(name="Strength", default=1.0, min=0.1, max=2.0)
    overlap_delay: FloatProperty(name="Delay (s)", default=0.08, min=0.02, max=0.5)

    # Face & mouth (sliders auto-built at setup per D-4)
    face_expr: EnumProperty(name="Expression", items=EXPRESSION_ITEMS, default="HAPPY")
    face_gaze: EnumProperty(name="Look at", items=GAZE_ITEMS, default="CAMERA")
    face_auto_blink: BoolProperty(name="Auto Blink", default=True)
    lipsync_strength: FloatProperty(name="Strength", default=1.0, min=0.1, max=2.0)
    lipsync_jaw: FloatProperty(name="Jaw Follow", default=0.6, min=0.0, max=1.0)
    lipsync_lyrics: StringProperty(name="Lyrics", default="")
    lipsync_sound: BoolProperty(name="Sound", default=True)

    # Hands (sliders auto-built at setup per D-4)
    hand_fist_l: FloatProperty(name="Fist L", default=0.25, min=-1.0, max=1.0)
    hand_fist_r: FloatProperty(name="Fist R", default=0.25, min=-1.0, max=1.0)
    hand_spread_l: FloatProperty(name="Spread L", default=0.1, min=-1.0, max=1.0)
    hand_spread_r: FloatProperty(name="Spread R", default=0.1, min=-1.0, max=1.0)
    hand_thumb_l: FloatProperty(name="Thumb L", default=0.0, min=-1.0, max=1.0)
    hand_index_l: FloatProperty(name="Index L", default=0.0, min=-1.0, max=1.0)

    # Hair & cloth (ONE home for Hair, Cloth, Chest, Breeze per D-4 & UX-05)
    hair_on: BoolProperty(name="Hair", default=True)
    cloth_on: BoolProperty(name="Cloth", default=True)
    chest_on: BoolProperty(name="Chest", default=True)
    hair_feel: EnumProperty(name="Feel", items=HAIR_FEEL_ITEMS, default="NATURAL")
    hair_collide_body: BoolProperty(name="Body", default=True)
    hair_collide_objects: BoolProperty(name="Objects", default=False)
    chest_strength: FloatProperty(name="Chest Softness", default=0.5, min=0.0, max=1.0)
    breeze_strength: FloatProperty(name="Breeze Strength", default=0.35, min=0.0, max=2.0)
    breeze_speed: FloatProperty(name="Breeze Speed", default=1.0, min=0.2, max=3.0)
    skirt_follow: BoolProperty(name="Skirt Follow", default=False)
    every_frame_keys: BoolProperty(name="Every-frame keys", default=False)

    # Ragdoll (Beta)
    ragdoll_mode: EnumProperty(name="Mode", items=RAGDOLL_MODE_ITEMS, default="LIMP")
    ragdoll_stiffness: FloatProperty(name="Stiffness", default=0.4, min=0.0, max=1.0)
    ragdoll_length: FloatProperty(name="Length (s)", default=2.0, min=0.5, max=10.0)

    # Library
    lib_filter: StringProperty(name="Filter", default="")
    lib_auto_key: BoolProperty(name="Auto-key", default=True)

    # Easing
    ease_influence: FloatProperty(name="Influence", default=0.75, min=0.0, max=1.0)

    # Shot & Render (fps in ONE home)
    shot_format: EnumProperty(name="Format", items=FORMAT_ITEMS, default="9_16")
    shot_framing: EnumProperty(name="Framing", items=FRAMING_ITEMS, default="HALF")
    shot_move: EnumProperty(name="Camera", items=CAM_MOVE_ITEMS, default="FOLLOW")
    shot_bg: EnumProperty(name="Background", items=BG_ITEMS, default="KEEP")
    shot_fps: EnumProperty(name="Frame Rate", items=FPS_ITEMS, default="30")
    shot_fast_render: BoolProperty(name="Fast Render", default=False)
    shot_safe_area: BoolProperty(name="Safe Area", default=True)
    render_laptop_safe: BoolProperty(name="Laptop Safe (4 GB)", default=True)
    batch_9_16: BoolProperty(name="9:16 Vertical", default=True)
    batch_4_5: BoolProperty(name="4:5 Feed", default=True)
    batch_1_1: BoolProperty(name="1:1 Square", default=False)

    # More folds (all closed by default)
    more_character: BoolProperty(name="More", default=False)
    more_reference: BoolProperty(name="More", default=False)
    more_motion: BoolProperty(name="More", default=False)
    more_alive: BoolProperty(name="More", default=False)
    more_face: BoolProperty(name="More", default=False)
    more_lipsync: BoolProperty(name="More", default=False)
    more_hands: BoolProperty(name="More", default=False)
    more_hair: BoolProperty(name="More", default=False)
    more_ragdoll: BoolProperty(name="More", default=False)
    more_library: BoolProperty(name="More", default=False)
    more_easing: BoolProperty(name="More", default=False)
    more_shot: BoolProperty(name="More", default=False)
    more_render: BoolProperty(name="More", default=False)


_MORE_FIELDS = (
    "more_character", "more_reference", "more_motion", "more_alive", "more_face", "more_lipsync",
    "more_hands", "more_hair", "more_ragdoll", "more_library", "more_easing", "more_shot", "more_render",
)


def mockup_state(context):
    return context.scene.ky_u01_mockup


def reset_more_folds(state, open_all=False):
    for field in _MORE_FIELDS:
        setattr(state, field, bool(open_all))


def _character_identity(context):
    """Read real character name & game when a real rig is open (e.g. Changli), else fallback."""
    pm = sys.modules.get("setup_wizard.kyoushvi.performance_mode")
    if pm is not None:
        rig = pm.current_rig(context)
        if rig is not None:
            raw = str(rig.get("gacha_character") or rig.name)
            name = "Changli" if "changli" in raw.lower() else raw
            game = str(rig.get(pm.GAME_KEY, "")).replace("_", " ").title() or "Wuthering Waves"
            return name, game
    return "Changli", "Wuthering Waves"


def _main_btn(layout, text, icon, action=""):
    row = layout.row(align=True)
    row.scale_y = MAIN_SCALE_Y
    row.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text=text, icon=icon).action = action or text


def _note(layout, text):
    row = layout.row()
    row.alignment = "CENTER"
    row.enabled = False
    row.label(text=text)


def _more(layout, state, field):
    header, body = layout.panel_prop(state, field)
    header.label(text="More")
    return body


def _header_status(layout, text, icon=None):
    row = layout.row(align=True)
    row.alignment = "RIGHT"
    if text:
        sub = row.row()
        sub.enabled = False
        sub.label(text=text)
    if icon:
        row.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="", icon=icon, emboss=False).action = "clear"


# ---------------------------------------------------------------- shared section draw functions
def _draw_top_chrome(layout, context, variant):
    state = mockup_state(context)
    branding = sys.modules.get("setup_wizard.kyoushvi.branding")
    if branding is not None and hasattr(branding, "draw_logo"):
        branding.draw_logo(layout, context)   # a smaller logo was tried for B3: its three tiles split apart
    else:
        row = layout.row()
        row.alignment = "CENTER"
        row.label(text="AniMate!", icon="ARMATURE_DATA")

    perf = layout.row(align=True)
    perf.prop(state, "view_mode", expand=True)
    perf.prop(state, "perf_auto", text="", icon="PLAY", toggle=True)
    if variant == "B":
        perf.prop(state, "ref_visible", text="", icon="WINDOW", toggle=True)
    perf.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="", icon="PREFERENCES").action = "perf_options"

    tabs = MOCKUP_A_TABS if variant == "A" else MOCKUP_B_TABS
    scale = getattr(context.preferences.system, "ui_scale", 1.0) or 1.0
    width = context.region.width if getattr(context, "region", None) is not None else 280
    wide = width >= WIDE_SIDEBAR_PX * scale
    if wide:
        bar = layout.grid_flow(row_major=True, columns=len(tabs), even_columns=True, even_rows=True, align=True)
    else:
        bar = layout.row(align=True)
        bar.scale_x = NARROW_TAB_SCALE_X
    bar.scale_y = TAB_SCALE_Y
    for tab in tabs:
        is_open = state.active_tab == tab["id"]
        label = tab["label"] if (is_open or wide) else ""
        bar.prop_enum(state, "active_tab", tab["id"], text=label, icon=tab["icon"])


def _draw_character(layout, context, include_setup_more=False):
    state = mockup_state(context)
    name, game = _character_identity(context)
    _main_btn(layout, "Set Up Character...", "FILEBROWSER", "setup")
    card = layout.box()
    card.label(text=name, icon="ARMATURE_DATA")
    card.label(text=game, icon="WORLD")
    row = card.row(align=True)
    row.prop(state, "shader_choice", text="")
    if state.shader_choice != "BUILT_IN":   # B3: Apply only once the choice differs from what is applied
        row.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Apply").action = "apply_shader"
    if state.broken_textures > 0:
        card.operator(
            KYOUSHVI_OT_MockupNoop.bl_idname,
            text="Fix Textures (%d)" % state.broken_textures,
            icon="IMAGE_DATA",
        ).action = "fix_textures"
    if include_setup_more:
        body = _more(layout, state, "more_character")
        if body is not None:
            body.prop(state, "setup_game", text="Game")
            body.prop(state, "setup_skip_rig")


def _draw_look(layout, context):
    state = mockup_state(context)
    layout.prop(state, "look_preset", text="Light")
    layout.prop(state, "look_tint", slider=True)
    layout.row(align=True).prop(state, "look_dir", expand=True)
    layout.prop(state, "look_outline")


def _draw_shader(layout, context):
    state = mockup_state(context)
    layout.prop(state, "shader_shadow", slider=True)
    layout.prop(state, "shader_rim", slider=True)


def _draw_setup_options(layout, context):
    state = mockup_state(context)
    layout.label(text="Used by the next setup", icon="INFO")
    layout.prop(state, "setup_game", text="Game")
    layout.prop(state, "setup_skip_rig")


def _draw_reference(layout, context):
    state = mockup_state(context)
    _main_btn(layout, "Load Reference...", "WINDOW", "ref_load")
    layout.prop(state, "ref_visible", text="Show Reference", toggle=True, icon="HIDE_OFF")
    body = _more(layout, state, "more_reference")
    if body is not None:
        body.prop(state, "ref_opacity", slider=True)
        body.prop(state, "ref_sound", toggle=True)


def _draw_motion(layout, context):
    state = mockup_state(context)
    layout.row(align=True).prop(state, "motion_kind", expand=True)
    col = layout.column(align=True)
    col.row(align=True).prop(state, "walk_style", expand=True)
    pair = layout.row()
    pair.row(align=True).prop(state, "walk_body", expand=True)
    pair.row(align=True).prop(state, "walk_mode", expand=True)
    _main_btn(layout, "Make Walk", "POSE_HLT", "make_walk")
    _note(layout, "from frame 1 · 2 cycles")
    body = _more(layout, state, "more_motion")
    if body is not None:
        body.prop(state, "walk_cycles")
        body.prop(state, "walk_stride", slider=True)
        body.prop(state, "walk_cycle_sec", slider=True)
        box = body.box()
        box.label(text="VMD Dance (Beta)", icon="IMPORT")
        box.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Import VMD...", icon="FILE_MOVIE").action = "vmd"


def _draw_alive(layout, context):
    state = mockup_state(context)
    row = layout.row(align=True)
    row.prop(state, "magic_overlap", toggle=True)
    row.prop(state, "magic_easing", toggle=True)
    row.prop(state, "magic_blinks", toggle=True)
    _main_btn(layout, "Make Magic", "SHADERFX", "make_magic")
    _note(layout, "frames 1–120 · Idle is in Motion")
    body = _more(layout, state, "more_alive")
    if body is not None:
        body.prop(state, "magic_strength", slider=True)
        box = body.box()
        box.label(text="Overlap selected bones", icon="IPO_EASE_OUT")
        r = box.row(align=True)
        r.prop(state, "overlap_delay")
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Make Overlap", icon="IPO_EASE_OUT").action = "overlap"


def _draw_face_combined(layout, context):
    """Option A Face & mouth section (compact: 1 main button + More, sliders auto-built per D-4)."""
    state = mockup_state(context)
    layout.row(align=True).prop(state, "face_expr", expand=True)
    row = layout.row(align=True)
    row.prop(state, "face_gaze", text="Eyes")
    row.prop(state, "face_auto_blink", toggle=True)
    layout.prop(state, "lipsync_strength", slider=True)
    layout.prop(state, "lipsync_lyrics", text="Lyrics", icon="TEXT")
    _main_btn(layout, "Make Lipsync...", "SPEAKER", "lipsync")
    _note(layout, "at frame 1 · sliders ready")
    body = _more(layout, state, "more_face")
    if body is not None:
        body.prop(state, "lipsync_jaw", slider=True)
        body.prop(state, "lipsync_sound", toggle=True)
        r = body.row(align=True)
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Key Face", icon="KEY_HLT").action = "face_key"
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Neutral").action = "face_neutral"
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Raw Face Sliders...", icon="SHAPEKEY_DATA").action = "raw"


def _draw_face_expressions(layout, context):
    """Option B Face tab, section 1: Expressions & eyes."""
    state = mockup_state(context)
    layout.row(align=True).prop(state, "face_expr", expand=True)
    row = layout.row(align=True)
    row.prop(state, "face_gaze", text="Eyes")
    row.prop(state, "face_auto_blink", toggle=True)
    _main_btn(layout, "Key Expression", "KEY_HLT", "face_key")
    body = _more(layout, state, "more_face")
    if body is not None:
        r = body.row(align=True)
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Mouth Shapes", icon="SHAPEKEY_DATA").action = "mouth"
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Neutral").action = "face_neutral"
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Raw Face Sliders...", icon="SLIDERS").action = "raw"


def _draw_lipsync(layout, context):
    """Option B Face tab, section 2: Lipsync."""
    state = mockup_state(context)
    lyrics = layout.row(align=True)
    lyrics.prop(state, "lipsync_lyrics", text="Lyrics", icon="TEXT")
    lyrics.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="", icon="FILEBROWSER").action = "pick_lyrics"
    _main_btn(layout, "Make Lipsync...", "SPEAKER", "lipsync")
    _note(layout, "at frame 1 · vocal.wav")
    body = _more(layout, state, "more_lipsync")
    if body is not None:
        body.prop(state, "lipsync_strength", slider=True)
        body.prop(state, "lipsync_jaw", slider=True)
        body.prop(state, "lipsync_sound", toggle=True)
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Clear Vocal", icon="X").action = "clear_vocal"


def _draw_hands(layout, context):
    state = mockup_state(context)
    row = layout.row(align=True)
    row.prop(state, "hand_fist_l", text="Fist L", slider=True)
    row.prop(state, "hand_fist_r", text="Fist R", slider=True)
    row2 = layout.row(align=True)
    row2.prop(state, "hand_spread_l", text="Spread L", slider=True)
    row2.prop(state, "hand_spread_r", text="Spread R", slider=True)
    layout.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Relax Hands", icon="VIEW_PAN").action = "relax"
    _main_btn(layout, "Key Hands", "KEY_HLT", "key_hands")
    body = _more(layout, state, "more_hands")
    if body is not None:
        body.prop(state, "hand_thumb_l", slider=True)
        body.prop(state, "hand_index_l", slider=True)
        r = body.row(align=True)
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Mirror L->R", icon="MOD_MIRROR").action = "mirror"
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Fit Fist").action = "fit_fist"


def _draw_hair_cloth(layout, context):
    """Single home for Hair, Cloth, Chest and Breeze (D-4 & UX-05)."""
    state = mockup_state(context)
    row = layout.row(align=True)
    row.prop(state, "hair_on", toggle=True, icon="STRANDS")
    row.prop(state, "cloth_on", toggle=True, icon="MATCLOTH")
    row.prop(state, "chest_on", toggle=True, icon="META_BALL")
    feel_row = layout.row()
    feel_row.label(text="Feel:")
    feel_row.row(align=True).prop(state, "hair_feel", expand=True)
    col_row = layout.row(align=True)
    col_row.label(text="Collide:")
    col_row.prop(state, "hair_collide_body")
    col_row.prop(state, "hair_collide_objects")
    if state.chest_on:
        layout.prop(state, "chest_strength", slider=True)
    _main_btn(layout, "Make Hair & Cloth", "STRANDS", "make_hair_cloth")
    _note(layout, "frames 1–120 · redone after Motion")
    body = _more(layout, state, "more_hair")
    if body is not None:
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Make Chest Only", icon="META_BALL").action = "chest"
        box = body.box()
        box.label(text="Breeze (live hair sway)", icon="FORCE_WIND")
        r = box.row(align=True)
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Make Breeze", icon="FORCE_WIND").action = "breeze"
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Clear Breeze", icon="X").action = "clear_breeze"
        box.prop(state, "breeze_strength", slider=True)
        box.prop(state, "breeze_speed", slider=True)
        body.prop(state, "skirt_follow")
        body.prop(state, "every_frame_keys")


def _draw_ragdoll(layout, context):
    state = mockup_state(context)
    layout.row(align=True).prop(state, "ragdoll_mode", expand=True)
    _main_btn(layout, "Make Ragdoll", "MOD_PHYSICS", "ragdoll")
    _note(layout, "Beta · from frame 1 · 2.0 s")
    body = _more(layout, state, "more_ragdoll")
    if body is not None:
        body.prop(state, "ragdoll_stiffness", slider=True)
        body.prop(state, "ragdoll_length", slider=True)


def _draw_library(layout, context):
    state = mockup_state(context)
    row = layout.row(align=True)
    row.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Pose Character", icon="POSE_HLT").action = "pose"
    row.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Back to IK", icon="CON_KINEMATIC").action = "back_ik"
    layout.prop(state, "lib_filter", text="", icon="VIEWZOOM")
    _main_btn(layout, "Apply Pose", "ASSET_MANAGER", "apply_pose")
    body = _more(layout, state, "more_library")
    if body is not None:
        body.prop(state, "lib_auto_key")
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Save Pose / Motion", icon="ADD").action = "save"
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Copy Motion...", icon="COPYDOWN").action = "copy"


def _draw_easing(layout, context):
    state = mockup_state(context)
    _main_btn(layout, "Edit Curve", "IPO_BEZIER", "edit_curve")
    _note(layout, "12 keyframe gaps · frames 1–53")
    grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    for label in ("Easy Ease", "Ease In", "Ease Out", "Strong", "Overshoot", "Anticipate"):
        grid.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text=label).action = label
    body = _more(layout, state, "more_easing")
    if body is not None:
        body.prop(state, "ease_influence", slider=True)
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Linear", icon="IPO_LINEAR").action = "linear"


def _draw_shot(layout, context, include_options_in_more=False):
    state = mockup_state(context)
    row = layout.row(align=True)
    row.label(text="Song: song.mp3 (15 s)", icon="SOUND")
    row.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="", icon="FILEBROWSER").action = "pick_song"
    layout.row(align=True).prop(state, "shot_format", expand=True)
    layout.row(align=True).prop(state, "shot_framing", expand=True)
    layout.prop(state, "shot_move", text="Camera")
    _main_btn(layout, "Make Shot Ready", "VIEW_CAMERA", "make_shot")
    body = _more(layout, state, "more_shot")
    if body is not None:
        body.prop(state, "shot_bg", text="Background")
        if include_options_in_more:
            body.prop(state, "shot_fps")
            body.prop(state, "shot_fast_render")
            body.prop(state, "shot_safe_area")


def _draw_shot_options(layout, context):
    state = mockup_state(context)
    layout.prop(state, "shot_fps")
    layout.prop(state, "shot_fast_render")
    layout.prop(state, "shot_safe_area")


def _draw_render(layout, context):
    state = mockup_state(context)
    col = layout.column(align=True)
    col.label(text="1080 x 1920 · 30 fps · 1–450", icon="IMAGE_DATA")
    col.label(text="Sound: song.mp3 (AAC)", icon="SOUND")
    layout.prop(state, "render_laptop_safe")
    _main_btn(layout, "Render Video", "RENDER_ANIMATION", "render_video")
    layout.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Preview Video (50%)", icon="PLAY").action = "preview_video"
    body = _more(layout, state, "more_render")
    if body is not None:
        body.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Render Image", icon="RENDER_STILL").action = "render_img"
        r = body.row(align=True)
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Open Folder", icon="FILE_FOLDER").action = "open_dir"
        r.operator(KYOUSHVI_OT_MockupNoop.bl_idname, text="Play Video", icon="PLAY").action = "play"


def _draw_batch_formats(layout, context):
    state = mockup_state(context)
    row = layout.row(align=True)
    row.prop(state, "batch_9_16", toggle=True)
    row.prop(state, "batch_4_5", toggle=True)
    row.prop(state, "batch_1_1", toggle=True)
    _main_btn(layout, "Render Selected", "RENDERLAYERS", "batch")


def _draw_activity(layout, _context):
    col = layout.column(align=True)
    col.label(text="Walk written on frames 1–53 · Ctrl+Z", icon="CHECKMARK")
    col.label(text="Fast preview on (Changli)", icon="INFO")


# ---------------------------------------------------------------- dynamic panel factory
def _make_top_panel(variant):
    class _Top(Panel):
        bl_label = "Animate"
        bl_idname = "KYOUSHVI_PT_Mockup%sTop" % variant
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = MOCKUP_CATEGORY
        bl_order = 0
        bl_options = {"HIDE_HEADER"}

        def draw(self, context):
            _draw_top_chrome(self.layout, context, variant)

    _Top.__name__ = _Top.bl_idname
    return _Top


def _make_section_panel(variant, tab_id, key, label, icon, order, default_closed, status_text, status_icon, draw_fn):
    opts = {"DEFAULT_CLOSED"} if default_closed else set()
    idname = "KYOUSHVI_PT_Mockup%s_%s" % (variant, key.title().replace("_", ""))

    class _Sec(Panel):
        bl_label = label
        bl_idname = idname
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = MOCKUP_CATEGORY
        bl_order = order
        bl_options = opts
        mockup_tab = tab_id
        mockup_key = key
        mockup_default_closed = default_closed

        @classmethod
        def poll(cls, context):
            return hasattr(context.scene, "ky_u01_mockup") and mockup_state(context).active_tab == cls.mockup_tab

        def draw_header(self, _context):
            self.layout.label(icon=icon)

        def draw_header_preset(self, _context):
            if status_text or status_icon:
                _header_status(self.layout, status_text, status_icon)

        def draw(self, context):
            draw_fn(self.layout, context)

    _Sec.__name__ = idname
    return _Sec


def _make_activity_panel(variant):
    class _Act(Panel):
        bl_label = "Activity"
        bl_idname = "KYOUSHVI_PT_Mockup%sActivity" % variant
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = MOCKUP_CATEGORY
        bl_order = 99
        bl_options = {"DEFAULT_CLOSED"}

        def draw_header(self, _context):
            self.layout.label(icon="SORTTIME")

        def draw_header_preset(self, _context):
            _header_status(self.layout, "Walk 1–53", "X")

        def draw(self, context):
            _draw_activity(self.layout, context)

    _Act.__name__ = _Act.bl_idname
    return _Act


def _build_variant_panels(variant):
    top = _make_top_panel(variant)
    act = _make_activity_panel(variant)
    sections = []
    if variant == "A":
        defs = [
            # Character tab (4 sections)
            ("CHARACTER", "character", "Character", "USER", 10, False, "", None,
             lambda lay, ctx: _draw_character(lay, ctx, include_setup_more=False)),
            ("CHARACTER", "look", "Look", "SHADING_RENDERED", 11, True, "As set up", None, _draw_look),
            ("CHARACTER", "shader", "Shader", "NODE_MATERIAL", 12, True, "WuWa", None, _draw_shader),
            ("CHARACTER", "setup_options", "Setup options", "OPTIONS", 13, True, "", None, _draw_setup_options),
            # Animate tab (9 sections)
            ("ANIMATE", "reference", "Reference", "WINDOW", 20, True, "Off", None, _draw_reference),
            ("ANIMATE", "motion", "Motion", "POSE_HLT", 21, False, "Walk · 1–53", "X", _draw_motion),
            ("ANIMATE", "alive", "Make it alive", "SHADERFX", 22, True, "Magic · 1–120", "LOOP_BACK", _draw_alive),
            ("ANIMATE", "face", "Face & mouth", "SHAPEKEY_DATA", 23, True, "Ready", "X", _draw_face_combined),
            ("ANIMATE", "hands", "Hands", "VIEW_PAN", 24, True, "Ready", "X", _draw_hands),
            ("ANIMATE", "hair", "Hair & cloth", "STRANDS", 25, True, "Spring · Chest", "X", _draw_hair_cloth),
            ("ANIMATE", "ragdoll", "Ragdoll (Beta)", "MOD_PHYSICS", 26, True, "Beta", None, _draw_ragdoll),
            ("ANIMATE", "library", "Poses & library", "ASSET_MANAGER", 27, True, "3 poses", None, _draw_library),
            ("ANIMATE", "easing", "Easing", "IPO_BEZIER", 28, True, "12 gaps", None, _draw_easing),
            # Shot tab (2 sections)
            ("SHOT", "shot", "Shot", "VIEW_CAMERA", 30, False, "9:16 · 30 fps", None,
             lambda lay, ctx: _draw_shot(lay, ctx, include_options_in_more=False)),
            ("SHOT", "shot_options", "Shot options", "OPTIONS", 31, True, "30 fps", None, _draw_shot_options),
            # Render tab (2 sections)
            ("RENDER", "render", "Render", "OUTPUT", 40, False, "1080×1920", None, _draw_render),
            ("RENDER", "batch", "Render several formats", "RENDERLAYERS", 41, True, "", None, _draw_batch_formats),
        ]
    elif variant == "B":
        defs = [
            # Character tab (3 sections)
            ("CHARACTER", "character", "Character", "USER", 10, False, "", None,
             lambda lay, ctx: _draw_character(lay, ctx, include_setup_more=True)),
            ("CHARACTER", "look", "Look", "SHADING_RENDERED", 11, True, "As set up", None, _draw_look),
            ("CHARACTER", "shader", "Shader", "NODE_MATERIAL", 12, True, "WuWa", None, _draw_shader),
            # Body tab (4 sections)
            ("BODY", "motion", "Motion", "POSE_HLT", 20, False, "Walk · 1–53", "X", _draw_motion),
            ("BODY", "library", "Poses & library", "ASSET_MANAGER", 21, True, "3 poses", None, _draw_library),
            ("BODY", "hands", "Hands", "VIEW_PAN", 22, True, "Ready", "X", _draw_hands),
            ("BODY", "ragdoll", "Ragdoll (Beta)", "MOD_PHYSICS", 23, True, "Beta", None, _draw_ragdoll),
            # Face tab (2 sections, both open by default -> 9 controls <= 12)
            ("FACE", "face", "Expressions & eyes", "SHAPEKEY_DATA", 30, False, "Ready", None, _draw_face_expressions),
            ("FACE", "lipsync", "Lipsync", "SPEAKER", 31, False, "vocal.wav", "X", _draw_lipsync),
            # Polish tab (3 sections, top 2 open -> 12 controls <= 12)
            ("POLISH", "alive", "Make it alive", "SHADERFX", 40, False, "Magic · 1–120", "LOOP_BACK", _draw_alive),
            ("POLISH", "hair", "Hair & cloth", "STRANDS", 41, False, "Spring · Chest", "X", _draw_hair_cloth),
            ("POLISH", "easing", "Easing", "IPO_BEZIER", 42, True, "12 gaps", None, _draw_easing),
            # Shot tab (3 sections, Shot + Render open -> 8 controls <= 12)
            ("SHOT", "shot", "Shot", "VIEW_CAMERA", 50, False, "9:16 · 30 fps", None,
             lambda lay, ctx: _draw_shot(lay, ctx, include_options_in_more=True)),
            ("SHOT", "render", "Render", "OUTPUT", 51, False, "1080×1920", None, _draw_render),
            ("SHOT", "batch", "Batch formats", "RENDERLAYERS", 52, True, "", None, _draw_batch_formats),
        ]
    else:
        raise ValueError("Unknown mockup variant: %r" % variant)

    for args in defs:
        sections.append(_make_section_panel(variant, *args))
    return top, sections, act


_ACTIVE_STATE = {"variant": None, "classes": [], "sections": []}


def variant_spec(variant):
    tabs = MOCKUP_A_TABS if variant == "A" else MOCKUP_B_TABS
    return {"variant": variant, "tabs": tabs}


def sections_for_tab(variant, tab_id):
    if _ACTIVE_STATE["variant"] != variant:
        raise RuntimeError("Mockup %s is not currently registered" % variant)
    return [cls for cls in _ACTIVE_STATE["sections"] if cls.mockup_tab == tab_id]


def register_mockup(variant):
    unregister_mockup()
    top, sections, act = _build_variant_panels(variant)
    classes = [KYOUSHVI_OT_MockupNoop, KYOUSHVI_PG_MockupState, top, *sections, act]
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ky_u01_mockup = PointerProperty(type=KYOUSHVI_PG_MockupState)
    _ACTIVE_STATE["variant"] = variant
    _ACTIVE_STATE["classes"] = classes
    _ACTIVE_STATE["sections"] = sections
    return top, sections, act


def unregister_mockup():
    if hasattr(bpy.types.Scene, "ky_u01_mockup"):
        del bpy.types.Scene.ky_u01_mockup
    for cls in reversed(_ACTIVE_STATE["classes"]):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
    _ACTIVE_STATE["variant"] = None
    _ACTIVE_STATE["classes"] = []
    _ACTIVE_STATE["sections"] = []
