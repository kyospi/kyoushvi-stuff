# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""One style for the Animate sidebar (ROADMAP-10 U-09, audit UX-17). Spec: docs/kyoushvi/specs/U-09.md.

- ICONS: one icon per concept and no icon for two concepts, so an icon teaches what a button does. The tabs, the
  Motion kinds, the sections (animate_sections.py) and the Render section (render_output.py) take their icons from
  here; tests/kyoushvi/u_09_style_blender.py fails when two concepts share an icon.
- A stale result (the panel's choices differ from the ones the last result was made with: "Make ..." becomes
  "Update ...") is drawn with ICONS["update"] and pressed in (depress), not in Blender's error red: red is kept for
  real problems (a muted song, no camera, two copies of the vocal).
- SPLIT: the one split factor of the label | controls rows the sections draw, so their label columns line up.

The logo size stays as it is (Kyoushvi's call, U-09).
"""

ICONS = {
    # the five tabs (D-7 = B3); the Face tab and the Face section are one concept
    "character": "OUTLINER_OB_ARMATURE",
    "body": "POSE_HLT",
    "face": "SHAPEKEY_DATA",
    "polish": "MOD_SMOOTH",
    "shot": "VIEW_CAMERA",
    # the Motion kinds (Body > Motion)
    "walk": "ANIM",
    "dance": "MOD_WAVE",
    "idle": "FORCE_HARMONIC",
    # the sections and their buttons
    "reference": "IMAGE_REFERENCE",
    "show_window": "WINDOW",
    "hide_window": "PANEL_CLOSE",
    "alive": "SHADERFX",
    "overlap": "FORWARD",
    "lipsync": "FILE_SOUND",
    "sound_on": "PLAY_SOUND",
    "sound_off": "MUTE_IPO_ON",
    "eyes": "HIDE_OFF",
    "hands": "HAND",
    "mirror": "MOD_MIRROR",
    "hair": "MOD_CLOTH",
    "damped_track": "CON_TRACKTO",   # W-09: the Damped Tracking button (Blender's tracking constraints)
    "hair_moves": "STRANDS",
    "clothes_move": "MATCLOTH",
    "sway": "FORCE_WIND",
    "chest": "MOD_SOFT",
    "ragdoll": "PHYSICS",
    "library": "ASSET_MANAGER",
    "key": "KEY_HLT",
    "clear": "X",
    "undo": "LOOP_BACK",
    "update": "FILE_REFRESH",
    # Shot: the camera's Handheld toggle (once shared VIEW_PAN with Hands)
    "handheld": "VIEW_PAN",
    # Render (U-08)
    "render": "OUTPUT",
    "render_video": "RENDER_ANIMATION",
    "preview_video": "SEQ_PREVIEW",
    "render_image": "RENDER_STILL",
    "output_folder": "FILE_FOLDER",
    "play_output": "FILE_MOVIE",
    "save_blend": "FILE_TICK",
}

STALE_ICON = ICONS["update"]

# The label column of a "label | controls" row (Hands > More, Hair & cloth > More): one factor for every section.
SPLIT = 0.28

