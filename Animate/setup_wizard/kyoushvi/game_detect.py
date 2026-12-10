# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Guess which game a character folder comes from, by the way its files are named.

Used by the Animate panel so a beginner does not have to pick the game by hand. It only
guesses when a known naming pattern is present; otherwise it returns None and the user
picks. Spec: docs/kyoushvi/specs/F1.4.md.

Q-26 (docs/kyoushvi/specs/Q-26.md, finding SETUP-17): a setup never starts with a game nobody chose. When the names
tell nothing, Set Up Character stops before its job starts (hooks.before_launch calls launch_gate) and the game
picker asks once; the pick is kept per model path in the scene (`PICKS_KEY`), so Again and later setups of the same
model do not ask again. A .zip is judged by the names inside it (its own folder says nothing about it), a .7z cannot
be read without extra tools and is asked. An MMD model (.pmx) goes to the setup as the model file, which sends it
through the PMX importer (character_rig_setup/mmd_rig.find_pmx), and its game is asked when its textures do not tell.

The detection and the gate's decision are plain Python (no `bpy`, unit-tested without Blender); the picker
(KYOUSHVI_OT_PickGame, draw_game_picker) is made when register() runs inside Blender.
"""
import json
import os
import re
import zipfile

_MAX_FILES = 3000

# Game -> pattern matched against each file name. Names are those of domain.game_types.GameType.
_PATTERNS = {
    "NEVERNESS_TO_EVERNESS": re.compile(r"(^|_)player_\d{3}_", re.IGNORECASE),
    "ARKNIGHTS_ENDFIELD": re.compile(r"^[TSM]_actor_", re.IGNORECASE),
    "WUTHERING_WAVES": re.compile(r"(^|_)(R\dT\d|NH\d?)[A-Za-z]+Md\d{4,}", re.IGNORECASE),
    "GENSHIN_IMPACT": re.compile(r"Avatar_(Girl|Boy|Lady|Male|Loli)_\w+_Tex_", re.IGNORECASE),
    "HONKAI_STAR_RAIL": re.compile(r"Avatar_\w+_\d{2}_\w*(Color|LightMap)", re.IGNORECASE),
    "ZENLESS_ZONE_ZERO": re.compile(r"Avatar_(Female|Male)_Size\d", re.IGNORECASE),
}


# What the user reads for a GameType name (Setup Report, Activity, the 'Use <game> look' button).
GAME_NAMES = {
    "WUTHERING_WAVES": "Wuthering Waves", "ARKNIGHTS_ENDFIELD": "Arknights: Endfield",
    "NEVERNESS_TO_EVERNESS": "Neverness to Everness", "GENSHIN_IMPACT": "Genshin Impact",
    "HONKAI_STAR_RAIL": "Honkai: Star Rail", "ZENLESS_ZONE_ZERO": "Zenless Zone Zero",
    "PUNISHING_GRAY_RAVEN": "Punishing: Gray Raven", "HONKAI_IMPACT_3RD": "Honkai Impact 3rd",
    "HONKAI_NEXUS_ANIMA": "Honkai: Nexus Anima",
}

ARCHIVES = (".zip", ".7z")
MODEL_FILES = (".fbx", ".uemodel")
PICKS_KEY = "ky_game_picks"      # scene ID property: {model path key: GameType name the user picked}
PENDING_KEY = "ky_game_pending"  # scene ID property: the launch waiting for a pick (path, folder, model, why)
# The operators whose launches need a known game: Animate's Set Up Character (and the picker that starts it again).
GATED_OPERATORS = ("kyoushvi.setup_character", "kyoushvi.pick_game")


def game_name(game):
    """'WUTHERING_WAVES' -> 'Wuthering Waves'; an unknown name is title-cased, an empty one is 'this game'."""
    game = str(game or "").upper()
    if not game:
        return "this game"
    return GAME_NAMES.get(game, game.replace("_", " ").title())


def _best(names):
    scores = dict.fromkeys(_PATTERNS, 0)
    for name in names:
        for game, pattern in _PATTERNS.items():
            if pattern.search(name):
                scores[game] += 1
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None


def _folder_names(folder):
    seen = 0
    for _root, _folders, files in os.walk(folder):
        for name in files:
            seen += 1
            yield name
        if seen > _MAX_FILES:
            return


def _archive_names(path):
    """File names inside a .zip ([] for anything this cannot read: a .7z, a damaged zip)."""
    if not path.lower().endswith(".zip"):
        return []
    try:
        with zipfile.ZipFile(path) as handle:
            return [name.rsplit("/", 1)[-1] for name in handle.namelist()[:_MAX_FILES] if not name.endswith("/")]
    except (OSError, zipfile.BadZipFile):
        return []


def detect_game(path):
    """Return the GameType name for a character folder, a file inside it or an archive, or None."""
    if path and os.path.isfile(path) and path.lower().endswith(ARCHIVES):
        return _best(_archive_names(path))
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if not folder or not os.path.isdir(folder):
        return None
    return _best(_folder_names(folder))


def pmx_model(path):
    """The MMD model the setup will import for `path`, or "" (the same rule as mmd_rig.find_pmx: a .pmx picked
    itself, or a folder whose only models are .pmx; a folder with an .fbx/.uemodel keeps the game's own path)."""
    if not path:
        return ""
    if os.path.isfile(path):
        return path if path.lower().endswith(".pmx") else ""
    if not os.path.isdir(path):
        return ""
    models = []
    for root, folders, files in os.walk(path):
        folders[:] = [name for name in folders if name != "__MACOSX"]
        for name in files:
            if name.startswith("."):
                continue
            lower = name.lower()
            if lower.endswith(MODEL_FILES):
                return ""
            if lower.endswith(".pmx"):
                models.append(os.path.join(root, name))
    return min(models, key=lambda p: (len(os.path.basename(p)), p)) if models else ""


def path_key(path):
    """How a model path is compared and kept in the picks: absolute, case and separators as the OS compares them."""
    return os.path.normcase(os.path.abspath(path)) if path else ""


def picked_game(picks, path):
    """The game the user picked for this model path before, or None."""
    return (picks or {}).get(path_key(path)) or None


def _archive_pmx(path):
    """Name of the .pmx inside a .zip whose only models are .pmx, or ''."""
    names = _archive_names(path)
    if not names or any(name.lower().endswith(MODEL_FILES) for name in names):
        return ""
    pmx = [name for name in names if name.lower().endswith(".pmx")]
    return min(pmx, key=lambda name: (len(name), name)) if pmx else ""


def launch_gate(path, picks=None):
    """What a launch for `path` needs: {"game": detected or picked game or None, "how": "detected" / "picked" /
    "ask", "pmx": the MMD model or "", "why": what the picker tells the user}."""
    path = path or ""
    pmx = pmx_model(path)
    detected = detect_game(path)
    if detected:
        return {"game": detected, "how": "detected", "pmx": pmx, "why": ""}
    picked = picked_game(picks, path)
    if picked:
        return {"game": picked, "how": "picked", "pmx": pmx, "why": ""}
    zip_pmx = _archive_pmx(path) if not pmx and path and os.path.isfile(path) else ""
    if pmx:
        why = ("%s is an MMD model (.pmx): its file names do not say which game the character is from"
               % os.path.basename(pmx))
    elif zip_pmx:
        why = ("%s inside %s is an MMD model (.pmx): its file names do not say which game the character is from"
               % (zip_pmx, os.path.basename(path)))
    elif path.lower().endswith(".7z"):
        why = "the names inside a .7z archive cannot be read before the setup unpacks it"
    else:
        why = "no file name in %s matches a game Animate knows" % os.path.basename(os.path.normpath(path))
    return {"game": None, "how": "ask", "pmx": pmx, "why": why}


def is_gated(operator):
    """True for the operators whose launches need a known game (bl_idname in either of Blender's spellings)."""
    name = str(getattr(operator, "bl_idname", "") or "").lower().replace("_ot_", ".")
    return name in GATED_OPERATORS


# ---------------------------------------------------------------- Blender side: the picker (made by register())
_CLASSES = []
_ITEMS = []   # the game list's enum items; kept here because Blender needs the strings to stay alive


def clean_picks(data, known):
    """{path key: game} of `data` with only the games in `known` (the Game list's identifiers). A .blend can carry a
    pick this add-on cannot set up as (a game removed since, a hand-edited value): such a pick is dropped, so the
    picker asks again instead of the launch failing on the Game list (merged review 26 Nov 2026)."""
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items() if key and str(value) in known}


def known_games():
    """Identifiers of the games a setup can run as: the Game list (upstream's game_type_dropdown)."""
    return {item[0] for item in _game_items()}


def scene_picks(scene):
    """{path key: game} the scene keeps (a plain dict; stored as JSON because IDProperty keys cap at 63 chars), only
    picks of games the Game list has."""
    raw = scene.get(PICKS_KEY) if scene is not None else None
    if not raw:
        return {}
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
    else:
        data = dict(raw.items())
    return clean_picks(data, known_games())


def remember_pick(scene, path, game):
    if not path:
        return
    picks = scene_picks(scene)
    picks[path_key(path)] = str(game)
    scene[PICKS_KEY] = json.dumps(picks)


def pending(scene):
    """The launch waiting for a game pick ({"path", "folder", "model", "why"}), or None."""
    raw = scene.get(PENDING_KEY) if scene is not None else None
    return {str(key): str(value) for key, value in raw.items()} if raw else None


def clear_pending(scene):
    if PENDING_KEY in scene:
        del scene[PENDING_KEY]


def _game_items(_self=None, _context=None):
    import bpy
    if not _ITEMS:
        for item in bpy.types.Scene.bl_rna.properties["game_type_dropdown"].enum_items:
            _ITEMS.append((item.identifier, item.name, item.description or item.name))
    return _ITEMS


def stop_for_pick(context, operator, path, character_dir, model, gate):
    """Keep the launch that waits for a pick on the scene, say so, and open the picker when there is a window."""
    import bpy
    scene = context.scene
    scene[PENDING_KEY] = {"path": path, "folder": character_dir or "",
                          "model": model or gate.get("pmx") or "", "why": gate["why"]}
    if operator is not None:
        operator.report({"WARNING"}, "Which game is this character from? Animate cannot tell (%s). Choose the game "
                        "in the box under Set Up Character; the setup starts then" % gate["why"])
    from setup_wizard.kyoushvi import activity
    activity.log(context, activity.WARNING, "The setup waits for a game: %s. Choose it under Set Up Character"
                 % gate["why"])
    if not bpy.app.background:
        bpy.app.timers.register(_open_picker, first_interval=0.05)
    return True


def _open_picker():
    """Open the picker dialog in the first window (a timer: the setup operator has finished by then)."""
    import bpy
    window_manager = bpy.context.window_manager
    window = window_manager.windows[0] if window_manager and len(window_manager.windows) else None
    if window is None:
        return None
    area = next((area for area in window.screen.areas if area.type == "VIEW_3D"), None)
    override = {"window": window, "area": area} if area is not None else {"window": window}
    with bpy.context.temp_override(**override):
        if pending(bpy.context.scene):
            bpy.ops.kyoushvi.pick_game("INVOKE_DEFAULT")
    return None


def draw_game_picker(layout, context):
    """The box that asks for the game while a setup waits for one (drawn under Set Up Character)."""
    waiting = pending(context.scene)
    if not waiting:
        return
    box = layout.box()
    from setup_wizard.kyoushvi import activity
    activity.draw_wrapped(box, context, "QUESTION", "Which game is %s from? %s" % (
        os.path.basename(os.path.normpath(waiting["path"])), waiting["why"][:1].upper() + waiting["why"][1:]))
    row = box.row(align=True)
    row.prop(context.scene, "game_type_dropdown", text="")
    row.operator_context = "EXEC_DEFAULT"   # the game is chosen in the list beside it: no dialog
    row.operator("kyoushvi.pick_game", text="Set Up", icon="PLAY").game = context.scene.game_type_dropdown
    row.operator("kyoushvi.pick_game", text="", icon="X").cancel = True


def _make_classes():
    import bpy
    from setup_wizard.kyoushvi.activity import Operator

    class KYOUSHVI_OT_PickGame(Operator):
        bl_idname = "kyoushvi.pick_game"
        bl_label = "Which Game?"
        bl_description = ("Choose the game this character comes from; the setup that waits for it starts right "
                          "away. Animate remembers the choice for this model")
        bl_options = {"REGISTER"}

        game: bpy.props.EnumProperty(name="Game", items=_game_items,
                                     description="The game the character's model comes from")
        cancel: bpy.props.BoolProperty(name="Cancel", default=False, options={"SKIP_SAVE"},
                                       description="Cancel waiting for a game pick without starting setup")

        @classmethod
        def poll(cls, context):
            return pending(context.scene) is not None

        @classmethod
        def description(cls, _context, properties):
            """The X button says it stops waiting (merged review 26 Nov 2026: it showed the Set Up text)."""
            if properties.cancel:
                return "Stop waiting for a game: the setup does not start. Set Up Character asks again next time"
            return cls.bl_description

        def invoke(self, context, _event):
            if self.cancel:
                return self.execute(context)
            self.game = context.scene.game_type_dropdown
            return context.window_manager.invoke_props_dialog(self, width=420, title="Which game is this from?",
                                                              confirm_text="Set Up")

        def draw(self, context):
            waiting = pending(context.scene) or {}
            from setup_wizard.kyoushvi import activity
            activity.draw_wrapped(self.layout, context, "QUESTION", "%s. The setup builds the shader and rig of the "
                                  "game chosen here." % (waiting.get("why", "")[:1].upper()
                                                         + waiting.get("why", "")[1:]))
            self.layout.prop(self, "game")

        def execute(self, context):
            scene = context.scene
            if self.cancel:
                clear_pending(scene)
                return {"CANCELLED"}
            waiting = pending(scene)
            if not waiting:
                self.report({"WARNING"}, "No setup is waiting for a game")
                return {"CANCELLED"}
            path = waiting["path"]
            chosen = waiting["model"] or path
            remember_pick(scene, path, self.game)
            if chosen != path:
                remember_pick(scene, chosen, self.game)
            clear_pending(scene)
            scene.game_type_dropdown = self.game
            if hasattr(scene, "ky_character_path") and scene.ky_character_path != chosen:
                scene.ky_character_path = chosen   # its detection finds nothing; the hint below says what was chosen
            if hasattr(scene, "ky_game_hint"):
                scene.ky_game_hint = "Game chosen: %s" % game_name(self.game)
            kwargs = {"filepath": chosen} if os.path.isfile(chosen) else {"directory": chosen.rstrip("\\/") + os.sep}
            return bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", **kwargs)

    return [KYOUSHVI_OT_PickGame]


def register():
    import bpy
    if not _CLASSES:
        _CLASSES.extend(_make_classes())
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    import bpy
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
