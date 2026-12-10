# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""What Animate knows about each game's characters, kept in one place (ROADMAP-10 S1-71).

E-02 moves the other per-game name tables (vowels, hair, chest) here later. For now this module holds the face
shape keys that must never get a face slider or be used by a mouth button, and the per-game candidate keys of the
semantic face controls (Q-16: Blink, Wink, Happy eyes, Brows up, Look left, ...; face_semantic.py builds the
expressions and the Eyes feature on them). No bpy: tests and tools import it without Blender, and the rules are
plain data that a reviewer can read.

Unsafe face keys (audit SETUP-V4):
- ``TD_Pout``, ``jawOpen_Angry_01_CLO`` and ``jawOpen_CatMouth_CLO`` were rendered on the NTE test characters for
  the mouth buttons (R4, 19 Nov 2026): a flat sticker patch over the lips, or a broken mouth mesh.
- Measured on 20 Nov 2026 on Nanally and Mint (harness results, NTE 1.4): each key alone at 1.0, the triangles it
  moves whose normal turns over against the basis (the mesh folds through itself there). The vowel keys flip
  2-20 triangles and every ``jawOpen_*_OP`` key 0-10; TD_Pout flips 162 (11 %), and the ``jawOpen_*_CLO`` keys
  up to 264 (CatMouth on Mint), above 20 for 9 of 12 on Nanally and 10 of 13 on Mint. Which ones stay below
  changes per character (Tired 6 on Nanally, 70 on Mint; Smile 78 and 7; Despise 19 and 97), so the whole
  ``jawOpen_*_CLO`` family is left out, and each of them has an ``_OP`` partner that does not fold
  (``jawOpen_Happy_01_OP`` is a Grin candidate of the mouth buttons). tests/kyoushvi/s1_71_face_safety_blender.py
  measures this again on the harness characters.
A beginner who picks one of these gets a broken mouth in the shot, so Make Face Sliders leaves them out and the mouth
buttons never use them (spec docs/kyoushvi/specs/S1-71.md).
"""
import re

GAME_KEY = "gacha_game"   # stamped on the rig by every game's setup (character.GAME_KEY)
WUWA = "WUTHERING_WAVES"
NTE = "NEVERNESS_TO_EVERNESS"
ENDFIELD = "ARKNIGHTS_ENDFIELD"

# (game, pattern of the shape key name, why it is left out: shown in the panel and the Activity line)
UNSAFE_FACE_KEYS = (
    (NTE, re.compile(r"^TD_Pout$"), "shows a flat patch over the lips (a sticker piece of the mesh)"),
    (NTE, re.compile(r"^jawOpen_.+_CLO$"),
     "a corrective shape for the open jaw: alone it folds and tears the lips"),
)


def game_of(rig):
    """The game a character was set up from ("" when the rig does not say: set up before games were stamped, or
    by hand). `rig` is anything with .get(): a Blender object or a plain dict."""
    if rig is None:
        return ""
    return str(rig.get(GAME_KEY, "") or "")


def face_key_problem(name, game=""):
    """Why the face shape key `name` must not get a slider on a character of `game`, or "" when it is safe.
    With game "" every game's list counts: the names are specific enough that no other game uses them for a
    usable expression."""
    for rule_game, pattern, reason in UNSAFE_FACE_KEYS:
        if (not game or rule_game == game) and pattern.search(name):
            return reason
    return ""


def unsafe_face_keys(names, game=""):
    """{name: reason} for the unsafe keys among `names`, in their order."""
    found = {}
    for name in names:
        reason = face_key_problem(name, game)
        if reason:
            found[name] = reason
    return found


def safe_face_keys(names, game=""):
    """`names` without the unsafe ones, in their order."""
    return [name for name in names if not face_key_problem(name, game)]


def describe_unsafe(names, limit=3):
    """A short list for a report line: "TD_Pout, jawOpen_Angry_01_CLO and 12 more"."""
    names = list(names)
    if len(names) <= limit:
        return ", ".join(names)
    return "%s and %d more" % (", ".join(names[:limit]), len(names) - limit)


# ---------------------------------------------------------------- semantic face controls (ROADMAP-10 Q-16)
# One control is one thing a beginner wants from a face ("Brows up", "Wink left"), found on each game under its own
# shape key names. Each control lists, per game, candidate key sets in order of preference; a set is used only when
# every key of it is on the character (a WuWa smile is two halves, an Endfield brow is _L plus _R). Left and right
# are the character's own (+X of the rig): measured on the harness characters on 21 Nov 2026 by moving each key
# alone and reading where its vertices go (WuWa E_Close.L, Pupil_L, Endfield Blink_L, eye_offset_l_*, NTE biyan_L,
# look_L and PMX Eye_WinkB_L all move the character's left eye or both irises towards +X). The meanings were read
# the same way: brows up/down from the brow vertices' height change, wide/half eyes from the lids, happy eyes from
# both lids meeting. tests/kyoushvi/q16_face_semantic_blender.py measures it again on the harness characters.
# OTHER holds the names of models from no stamped game: MMD (PMX), VRoid (Fcl_*) and ARKit-style names.
OTHER = ""
GAMES = (WUWA, ENDFIELD, NTE, OTHER)
# id, panel label, group, tooltip, {game: candidate key sets}
FACE_CONTROLS = (
    ("BLINK", "Blink", "EYES", "Both eyes closed",
     {WUWA: (("E_Close",),), ENDFIELD: (("Blink",),), NTE: (("biyan",),),
      OTHER: (("まばたき",), ("Eye_Ha",), ("Fcl_EYE_Close",), ("eyeBlinkLeft", "eyeBlinkRight"), ("eyeBlink",),
              ("EyeBlink",), ("Eye_Close",))}),
    ("WINK_L", "Wink left", "EYES", "The character's left eye closed (a wink)",
     {WUWA: (("E_Close.L",),), ENDFIELD: (("Blink_L",),), NTE: (("biyan_L",),),
      OTHER: (("Eye_WinkB_L",), ("ウィンク２",), ("ｳｨﾝｸ２",), ("Fcl_EYE_Close_L",), ("eyeBlinkLeft",),
              ("eyeBlink_L",))}),
    ("WINK_R", "Wink right", "EYES", "The character's right eye closed (a wink)",
     {WUWA: (("E_Close.R",),), ENDFIELD: (("Blink_R",),), NTE: (("biyan_R",),),
      OTHER: (("ｳｨﾝｸ２右",), ("ウィンク２右",), ("Fcl_EYE_Close_R",), ("eyeBlinkRight",), ("eyeBlink_R",))}),
    ("EYES_HAPPY", "Happy eyes ^ ^", "EYES", "Eyes closed in a smile (^ ^)",
     {WUWA: (("E_Smile_L", "E_Smile_R"),),
      ENDFIELD: (("eye_happysquint_a_L", "eye_happysquint_a_R"), ("eye_laugh_a_L", "eye_laugh_a_R")),
      NTE: (("EL_Happy_l_CLO", "EL_Happy_r_CLO"), ("EL_Smile_01_CLO",), ("miyanxiao",)),
      OTHER: (("Eye_WinkB",), ("笑い",), ("なごみ",), ("Fcl_EYE_Joy",))}),
    ("EYES_WIDE", "Wide eyes", "EYES", "Eyes wide open (surprise)",
     {WUWA: (("E_Stare",),), ENDFIELD: (("eye_surprised_l_L", "eye_surprised_l_R"),
                                        ("eye_surprised_s_L", "eye_surprised_s_R")),
      NTE: (("EL_Surprised_01",),),
      OTHER: (("びっくり",), ("Fcl_EYE_Surprised",), ("eyeWideLeft", "eyeWideRight"))}),
    ("EYES_HALF", "Half-closed eyes", "EYES", "Upper lids half down (sleepy, bored, smug)",
     {WUWA: (("E_Insipid",),), ENDFIELD: (("eye_disdain_a_L", "eye_disdain_a_R"),),
      NTE: (("EL_Down",), ("EL_Tired_01_OP",)), OTHER: (("Eye_Jito",), ("じと目",), ("ジト目",))}),
    ("EYES_ANGRY", "Angry eyes", "EYES", "Narrowed, glaring eyes",
     {WUWA: (("E_Anger",),), ENDFIELD: (("eye_angry_m_L", "eye_angry_m_R"),), NTE: (("EL_Angry_01_OP",),),
      OTHER: (("ｷﾘｯ",), ("キリッ",), ("Fcl_EYE_Angry",))}),
    ("EYES_SAD", "Sad eyes", "EYES", "Sad, drooping eyes",
     {WUWA: (("E_Sad",),), ENDFIELD: (("eye_sad_m_L", "eye_sad_m_R"),), NTE: (("EL_Sad_01_OP",),),
      OTHER: (("Fcl_EYE_Sorrow",),)}),
    ("BROW_UP", "Brows up", "BROWS", "Both eyebrows raised",
     {WUWA: (("B_Up_Add",),), ENDFIELD: (("brow_offset_u_L", "brow_offset_u_R"),),
      NTE: (("taimei",), ("EB_UD_L", "EB_UD_R")), OTHER: (("上",), ("Fcl_BRW_Surprised",))}),
    ("BROW_DOWN", "Brows down", "BROWS", "Both eyebrows lowered",
     {WUWA: (("B_Down_Add",),), ENDFIELD: (("brow_offset_d_L", "brow_offset_d_R"),), NTE: (("jiangmei",),),
      OTHER: (("下",), ("browDownLeft", "browDownRight"))}),
    ("BROW_ANGRY", "Angry brows", "BROWS", "Brows pulled down and together (anger)",
     {WUWA: (("B_Anger",),), ENDFIELD: (("brow_angry_m_L", "brow_angry_m_R"),),
      NTE: (("EB_Angry_01",), ("zhoumei",)), OTHER: (("怒り",), ("Fcl_BRW_Angry",))}),
    ("BROW_SAD", "Worried brows", "BROWS", "Inner ends of the brows up (sad, worried)",
     {WUWA: (("B_Sad",),), ENDFIELD: (("brow_sad_m_L", "brow_sad_m_R"), ("brow_worried_a_L", "brow_worried_a_R")),
      NTE: (("EB_Sad_01",), ("jiongmei",)), OTHER: (("困る",), ("Fcl_BRW_Sorrow",))}),
    ("BROW_HAPPY", "Happy brows", "BROWS", "Relaxed, smiling brows",
     {WUWA: (("B_Happy",),), ENDFIELD: (("brow_happy_m_L", "brow_happy_m_R"),), NTE: (("EB_happy_01",),),
      OTHER: (("にこり",), ("Fcl_BRW_Joy",), ("Fcl_BRW_Fun",))}),
    ("LOOK_UP", "Look up", "LOOK", "Both eyes look up",
     {WUWA: (("Pupil_Up",),), ENDFIELD: (("eye_offset_u_L", "eye_offset_u_R"),), NTE: (("look_U",),),
      OTHER: (("eyeLookUpLeft", "eyeLookUpRight"),)}),
    ("LOOK_DOWN", "Look down", "LOOK", "Both eyes look down",
     {WUWA: (("Pupil_Down",),), ENDFIELD: (("eye_offset_d_L", "eye_offset_d_R"),), NTE: (("look_D",),),
      OTHER: (("eyeLookDownLeft", "eyeLookDownRight"),)}),
    ("LOOK_LEFT", "Look left", "LOOK", "Both eyes look to the character's left",
     {WUWA: (("Pupil_L",),), ENDFIELD: (("eye_offset_l_L", "eye_offset_l_R"),), NTE: (("look_L",),),
      OTHER: (("eyeLookOutLeft", "eyeLookInRight"),)}),
    ("LOOK_RIGHT", "Look right", "LOOK", "Both eyes look to the character's right",
     {WUWA: (("Pupil_R",),), ENDFIELD: (("eye_offset_r_L", "eye_offset_r_R"),), NTE: (("look_R",),),
      OTHER: (("eyeLookInLeft", "eyeLookOutRight"),)}),
    # The other mouth expressions (Smile, Grin, ...) are the mouth buttons' (mouth_shapes.EXPRESSIONS); this one is
    # only part of the Surprised face. WuWa M_Scared, Endfield mouth_surprised_*, NTE jawOpen_Surprised_01_OP and PMX
    # ▲ all drop the lower lip (measured, 21 Nov 2026).
    ("MOUTH_SURPRISED", "Surprised mouth", "MOUTH", "A small, open, surprised mouth",
     {WUWA: (("M_Scared",),), ENDFIELD: (("mouth_surprised_l_a",), ("mouth_surprised_s_a",)),
      NTE: (("jawOpen_Surprised_01_OP",), ("haipa_zui",)), OTHER: (("▲",), ("Fcl_MTH_Surprised",))}),
)
CONTROL_IDS = tuple(entry[0] for entry in FACE_CONTROLS)
CONTROL = {entry[0]: entry for entry in FACE_CONTROLS}
GROUPS = (("EYES", "Eyes"), ("BROWS", "Brows"), ("LOOK", "Look"), ("MOUTH", "Mouth"))


def key_finder(names):
    """find(name) -> the name as the character spells it, or None (exact first, then ignoring case: NTE writes
    biyan_L on one character and biyan_l on another)."""
    exact = set(names)
    lower = {}
    for name in names:
        lower.setdefault(name.strip().lower(), name)

    def find(want):
        return want if want in exact else lower.get(want.strip().lower())
    return find


def candidate_sets(control_id, game=""):
    """Candidate key sets of a control in the order they are tried: the character's own game first, then the other
    games, then the names of models from no stamped game (PMX, VRoid, ARKit)."""
    per_game = CONTROL[control_id][4]
    order = ([game] if game in per_game else []) + [g for g in GAMES if g != game]
    return [candidates for g in order for candidates in per_game.get(g, ())]


def control_keys(control_id, names, game=""):
    """The shape keys that make `control_id` on a character with these face keys, as the character spells them, or
    () when it has none. Unsafe keys (above) are never used."""
    find = key_finder(safe_face_keys(names, game))
    for candidates in candidate_sets(control_id, game):
        found = tuple(find(want) for want in candidates)
        if all(found):
            return found
    return ()


def face_controls(names, game=""):
    """{control id: (key, ...)} of the eye, brow and look controls this character has (the mouth's are in
    mouth_shapes.EXPRESSIONS). No bpy: Copy Motion matches characters of two games through it."""
    found = {}
    for control_id in CONTROL_IDS:
        keys = control_keys(control_id, names, game)
        if keys:
            found[control_id] = keys
    return found


# ---------------------------------------------------------------- display names (ROADMAP-10 U-04, audit UX-11)
# The picker, the card and the Activity lines name a character by a readable name, not by the rip's model code.
# Order: the name typed on the card (NAME_EDIT on the rig) wins; else the folder the character was set up from
# (SOURCE_KEY, written by texture_fix.remember_source at setup), when its rule gives a name; else the per-game rule on
# the model name (rig["gacha_character"]); else the rig's own name. Read from the 8 harness characters (1 Dec 2026):
# WuWa stamps the model code ("R2T1Changlimd10011"; Jinhsi is "R2T1Jinximd10011", Carlotta "R2T1Kamolamd10011"),
# Endfield and NTE stamp the plain name ("Yvonne", "Nanally"); the folders are "<Name>/Default" (WuWa),
# "FBX/<Name>" or "PMX/<Name>" (Endfield) and "<Name>/<Name>" or "<Name>/<Name> swimsuit" (NTE).
NAME_EDIT = "ky_display_name"     # on the rig: the name typed on the card ("" or missing = use the rule)
SOURCE_KEY = "ky_source_path"     # on the rig: what the setup started from (texture_fix.SOURCE_PROP)
# Folder names that never name a character: skins, formats and the rip tools' own folders.
_GENERIC_FOLDER = re.compile(
    r"^(default|skins?\d*|outfits?\d*|fbx|pmx|obj|gltf|glb|vrm|models?|mesh(es)?|characters?|chars?|textures?|tex|"
    r"export(ed)?|extract(ed)?|output|rip(ped)?|assets?|3d asset|new folder.*|downloads?|desktop|temp|tmp|"
    r"wuwa|nte|endfield|ake|genshin|hsr|zzz|lod\d*|\d+)$", re.IGNORECASE)
_MODEL_RULES = {  # game: patterns of a model or file name; group "name" is the character
    WUWA: (re.compile(r"^R\d+T\d+(?P<name>[A-Za-z]+?)md\d+", re.IGNORECASE),),
    NTE: (re.compile(r"^player_\d+_(?P<name>[A-Za-z]+)", re.IGNORECASE),),
    ENDFIELD: (re.compile(r"^S_actor_(?P<name>[A-Za-z]+)_", re.IGNORECASE),),
}
# A game's own code name -> the name players know. Only names read from a real rip (harness, 1 Dec 2026).
_CODE_NAMES = {WUWA: {"jinxi": "Jinhsi", "kamola": "Carlotta"}}


def _known(game, name):
    """`name` as players know it: a code name through _CODE_NAMES, else with a capital first letter."""
    name = name.strip(" _-")
    known = _CODE_NAMES.get(game, {}).get(name.lower())
    if known:
        return known
    if name.islower() or name.isupper():
        name = name.lower()
    return name[:1].upper() + name[1:]


def model_display_name(model, game=""):
    """The readable name in a model or file name ("R2T1Changlimd10011" -> "Changli"), or "" when no rule of the
    character's game (with game "": of any game) matches."""
    model = str(model or "").strip()
    for rule_game in ([game] if game in _MODEL_RULES else list(_MODEL_RULES)):
        for pattern in _MODEL_RULES[rule_game]:
            match = pattern.search(model)
            if match:
                return _known(rule_game, match.group("name"))
    return ""


def folder_display_name(path, game=""):
    """The character's name from the folder (or archive / model file) it was set up from, or "": the deepest part of
    the path (of its last two) that is not a skin, format or tool folder (".../Changli/Default" -> "Changli"). A model
    file or archive name goes through the model rule first ("R2T1Changlimd10011.fbx" -> "Changli")."""
    parts = [p.strip() for p in re.split(r"[\\/]+", str(path or "")) if p.strip() and not p.strip().endswith(":")]
    if not parts:
        return ""
    stem, dot, ext = parts[-1].rpartition(".")
    if dot and stem and 1 <= len(ext) <= 5 and ext.isalnum() and not ext.isdigit():
        from_model = model_display_name(stem, game)
        if from_model:
            return from_model
        parts[-1] = stem
    for part in reversed(parts[-2:]):   # the character's folder and, below it, a skin or format folder
        if not _GENERIC_FOLDER.match(part):
            return model_display_name(part, game) or _known(game, part)
    return ""


def rule_display_name(rig, fallback=""):
    """The name the rules give (no typed name): what the card shows again once the typed name is cleared. A plain
    stamped name ("Yvonne", "Nanally") stays; a model code ("R2T1Changlimd10011") gives way to the setup folder
    ("Changli/Default"), else to the per-game model rule. `rig` is anything with .get() (a Blender object or a
    dict); `fallback` (the rig's own name) when nothing names it."""
    game = game_of(rig)
    model = str(rig.get("gacha_character", "") or "").strip()
    from_model = model_display_name(model, game)
    if model and not from_model and not re.search(r"\d", model):
        return model
    return folder_display_name(rig.get(SOURCE_KEY, ""), game) or from_model or model or fallback


def display_name(rig, fallback=""):
    """The name the panel shows for a character: the typed name, else rule_display_name."""
    if rig is None:
        return fallback
    typed = str(rig.get(NAME_EDIT, "") or "").strip()
    return typed or rule_display_name(rig, fallback)


# ---------------------------------------------------------------- friendly face slider labels (U-04, UX-11)
# The face sliders show a plain label instead of the raw shape key name; the raw name stays in the tooltip.
# face_label() gives the Q-16 control name when the key is one of a control's keys (Blink, Wink left, Look up), else
# a per-game reading of the name word by word: a key gets a label only when every word of it is known, so no label
# guesses. The words come from the names (English in WuWa and Endfield, pinyin in NTE) and, where a name says little,
# from what the key moves, measured on Changli on 1 Dec 2026 (WuWa L_* / R_* move the shoulder and upper arm,
# C_ZL_Face / C_ZR_Face a cheek; S_02..S_11 move 2 vertices and stay raw).
FACE_PARTS = {  # game: ((first words of the name, lowercase, joined by "_"), part label), longest first
    WUWA: (("p_m", "Mouth"), ("p_nose", "Nose"), ("pupil", "Pupils"), ("e", "Eyes"), ("b", "Brows"),
           ("m", "Mouth"), ("c_zl", "Cheek L"), ("c_zr", "Cheek R"), ("c", "Face"), ("l", "Shoulder L"),
           ("r", "Shoulder R")),
    ENDFIELD: (("brow", "Brows"), ("eye", "Eyes"), ("mouth", "Mouth")),
    NTE: (("eb", "Brows"), ("el", "Eyes"), ("tds", "Effect"), ("td", "Effect"), ("jaw_open", "Mouth open"),
          ("look", "Look"), ("mouth", "Mouth")),
}
FACE_WORDS = {  # lowercase word -> text ("" = says nothing); shared by the games
    # WuWa
    "anger": "angry", "close": "closed", "stare": "wide", "insipid": "bored", "focus": "focused", "blephar": "lids",
    "cheerful": "cheerful", "flat": "flat", "inside": "inner", "add": "", "ennui": "bored", "laugh": "laugh",
    "open": "open", "small": "small", "scared": "scared", "tooth": "teeth", "trapezoid": "trapezoid",
    "lmove": "move left", "rmove": "move right", "midpoint": "middle", "scale": "size", "updownview": "up-down",
    "zl": "corner L", "zr": "corner R", "distant": "far", "face": "", "u": "raised", "f": "front", "back": "back",
    "mid": "middle", "point": "", "view": "", "m": "mouth", "l": "left", "r": "right", "top": "top",
    # shared English
    "up": "up", "down": "down", "smile": "smile", "sad": "sad", "happy": "happy", "angry": "angry", "blink": "blink",
    "left": "left", "right": "right", "surprised": "surprised", "serious": "serious", "shy": "shy", "evil": "evil",
    "tired": "tired", "despise": "scornful", "doubt": "doubtful", "rotate": "tilted", "light": "highlight",
    "normal": "neutral", "afraid": "afraid", "attack": "attack", "confidence": "confident", "contempt": "contempt",
    "disdain": "disdain", "favour": "fond", "fightidle": "battle idle", "happysquint": "happy squint",
    "highlighscale": "highlight size", "highlightoffset": "highlight", "lowereyelid": "lower lid", "offset": "",
    "pain": "pain", "puzzle": "puzzled", "relax": "relaxed", "sprint": "sprint", "thinkcloseeyes": "thinking",
    "thinklookleft": "thinking, look left", "thinkclosemouths": "thinking", "tsundere": "tsundere",
    "vertigo": "dizzy", "worried": "worried", "amazed": "amazed", "eggeyes": "egg eyes", "evi": "evil",
    "exclamation": "exclamation mark", "eyesclo": "eyes closed", "grass": "grass", "hate": "hate",
    "lickmouth": "lick lips", "speechless": "speechless", "sweaty": "sweat", "symboleye": "symbol eyes",
    "veins": "anger veins", "flower": "flower", "stareyes": "star eyes", "catmouth": "cat mouth", "chew": "chew",
    "feeling": "moved", "scare": "scared", "shout": "shout", "clo": "closed", "op": "open", "ud": "up-down",
    "funnel": "funnel", "pucker": "pucker", "roll": "roll", "lower": "lower", "upper": "upper", "thorny": "thorny",
    "stiff": "stiff", "heart": "heart", "triangle": "triangle", "star": "star", "eyes": "eyes", "eye": "eye",
    "egg": "egg", "cat": "cat", "symbol": "symbol", "lick": "lick", "mouth": "mouth", "beanie": "beanie",
    "smell": "sniff",
    "c": "middle", "ld": "left-down", "lu": "left-up", "rd": "right-down", "ru": "right-up",
    # NTE pinyin (the Chinese words the names spell)
    "biyan": "blink", "beishang": "sad", "buman": "displeased", "daxiao": "big laugh", "fennu": "angry",
    "haipa": "scared", "jiangmei": "brows down", "jiongmei": "worried brows", "maozui": "cat mouth",
    "maozuiluya": "cat mouth, teeth", "maozuixiao": "cat smile", "miyanxiao": "squint smile", "sisuo": "thinking",
    "taimei": "brows up", "tiaomei": "one brow raised", "wanmei": "curved brows", "weixiao": "smile",
    "yansu": "serious", "yihuo": "puzzled", "zhimei": "straight brows", "zhoumei": "frown", "ziya": "bared teeth",
    "zui": "mouth", "gandonglei": "moved tears", "haixiu": "shy blush", "heixian": "gloom lines",
    "leizhu": "teardrops", "lianhong": "blush", "liuhan": "sweat", "liulei": "tears", "shengluehao": "ellipsis",
    "tanqi": "sigh", "xianquan": "spiral", "yankuanglei": "teary eyes", "yunxuan": "dizzy", "gandong": "moved",
    "deyi": "smug", "jingya": "astonished", "jingxi": "pleasant surprise", "jinghuang": "panic",
    "gantanhao": "exclamation mark", "wenhao": "question mark", "xingxingyan": "star eyes", "shengqi": "angry",
    "jishou": "awkward", "han": "sweat", "gangadexiao": "awkward smile", "gangajinzhang": "awkward, nervous",
    "baozilian": "puffed cheeks", "dandanyan": "egg eyes", "doudouyanbiaoqing": "bean eyes",
    "fuhaoyan": "symbol eyes", "hua": "flower", "jiangying": "stiff", "mantoudahan": "heavy sweat",
    "quanquanyan": "swirl eyes",
}
_VOWELS = {"a": "A", "i": "I", "u": "U", "e": "E", "o": "O", "aa": "A (wide)", "ei": "EI", "wu": "U", "yi": "I"}
_SIZES = {"l": "big", "m": "mid", "s": "small", "a": "", "b": "2", "c": "3"}     # Endfield: brow_angry_m_L
_DIRECTIONS = {"d": "down", "u": "up", "l": "left", "r": "right"}                # Endfield: eye_offset_d_L
_AFTER_DIRECTION = ("offset", "highlightoffset", "scale", "highlighscale")
_SPLIT = re.compile(r"[_.\s]+")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")


def _words(name):
    """`name` as lowercase words, split at _ . and spaces and at a lower-to-upper case change ("jawOpen")."""
    return [piece.lower() for chunk in _SPLIT.split(name) for piece in _CAMEL.split(chunk) if piece]


def _control_label(name, game):
    """The Q-16 label of a key that is one of a control's keys for this game (or for a model of no game)."""
    for _id, text, _group, _tip, per_game in FACE_CONTROLS:
        for key_set in per_game.get(game, ()) + (per_game.get(OTHER, ()) if game != OTHER else ()):
            if name in key_set:
                return text if len(key_set) == 1 else "%s %s" % (text, "LR"[key_set.index(name) % 2])
    return ""


def _number(text):
    return "" if int(text) <= 1 else str(int(text))


def _tail(words):
    """(words without their numbers and a trailing side, side text, number text): "EL_Doubt_02_CLO" -> doubt,
    clo / "" / "2"; a number glued to a known word counts too ("biyan1", "baozilian001")."""
    number = ""
    kept = []
    for word in words:
        glued = re.match(r"^([a-z]+?)(\d+)$", word)
        if word.isdigit() or (glued and glued.group(1) in FACE_WORDS):
            number = number or _number(word if word.isdigit() else glued.group(2))
            if glued:
                kept.append(glued.group(1))
            continue
        kept.append(word)
    side = ""
    if len(kept) > 1 and kept[-1] in ("l", "r"):
        side, kept = kept[-1].upper(), kept[:-1]
    return kept, side, number


def _word_label(name, game):
    words, side, number = _tail(_words(name))
    part = ""
    for prefix, text in FACE_PARTS.get(game, ()):
        size = prefix.count("_") + 1
        if "_".join(words[:size]) == prefix:
            part, words = text, words[size:]
            break
    if part.startswith("Shoulder") and words[:1] == ["b"]:   # WuWa L_B / R_B: the back of the shoulder
        words = ["back"] + words[1:]
    if part.startswith("Shoulder") and words[:1] == ["p"]:   # L_P: lifts the shoulder top
        words = ["top"] + words[1:]
    text = []
    for index, word in enumerate(words):
        before = words[index - 1] if index else ""
        if part in ("Mouth", "Mouth open") and index == 0 and word in _VOWELS:
            text.append("vowel " + _VOWELS[word])
        elif game == ENDFIELD and before in _AFTER_DIRECTION and word in _DIRECTIONS:
            text.append(_DIRECTIONS[word])
        elif game == ENDFIELD and index and word in _SIZES:
            text.append(_SIZES[word])
        elif word in FACE_WORDS:
            text.append(FACE_WORDS[word])
        else:
            return ""   # one unknown word: no guess, the raw name stays
    if not part and not any(text):
        return ""
    label = " ".join(t for t in [part] + text + [number, side] if t)
    return label[:1].upper() + label[1:] if label.lower() != name.lower() else ""


def face_label(name, game=""):
    """The plain label of the face shape key `name` on a character of `game`, or "" when no rule knows it (the
    panel then shows the raw name). A lone vowel key ("A", "Aa", "I") reads "Vowel A"."""
    control = _control_label(name, game)
    if control:
        return control
    if len(name) <= 2 and name.lower() in _VOWELS:
        return "Vowel " + _VOWELS[name.lower()]
    return _word_label(name, game) if game else ""


def face_labels(names, game="", known=None):
    """{name: plain label} of a character's face sliders ("" = no rule knows it, the raw name stays). The keys of
    the Q-16 controls the character really uses (face_controls) read as the control ("Blink", "Look left"), and
    `known` ({key: label}, e.g. the mouth expressions) wins over everything. Two keys never share a label: the
    second and later get " 2", " 3" (a label names one slider)."""
    names = list(names)
    labels = {}
    for control_id, keys in face_controls(names, game).items():
        text = CONTROL[control_id][1]
        for index, key in enumerate(keys):
            labels[key] = text if len(keys) == 1 else "%s %s" % (text, "LR"[index % 2])
    labels.update(known or {})
    for name in names:
        if name not in labels:
            vowel = len(name) <= 2 and _VOWELS.get(name.lower())
            labels[name] = "Vowel " + vowel if vowel else (_word_label(name, game) if game else "")
    used = {text.lower() for text in labels.values() if text}
    seen = set()
    for name in names:
        text = labels[name]
        if not text:
            continue
        if text.lower() in seen:
            number = 2
            while ("%s %d" % (text, number)).lower() in used:
                number += 1
            text = labels[name] = "%s %d" % (text, number)
            used.add(text.lower())
        seen.add(text.lower())
    return {name: labels[name] for name in names}


# ---------------------------------------------------------------- readiness after setup (ROADMAP-10 E-02, ENG-03)
# readiness.facts() reads what each feature picks on a character; readiness() turns it into the Setup Report's short
# list. Level "ok" (found), "note" (missing, but many characters have none: chest, cloth) or "red" (a feature that
# will silently do nothing, or act on the wrong bones).
OK, NOTE, RED = "ok", "note", "red"
HAIR_IN_OTHER = 10   # audit ENG-03: Hair empty while this many chained bones sit in "Other" is a red flag


def _short(names, limit=4):
    return describe_unsafe(names, limit) if names else "none"


def readiness(facts):
    """[{"id", "label", "found", "level", "flag"}] for one character's facts (readiness.facts). No bpy."""
    items = []

    def add(item_id, label, found, level=OK, flag=""):
        items.append({"id": item_id, "label": label, "found": found, "level": level, "flag": flag})

    count = facts.get("face_keys", 0)
    cats = facts.get("categories", {})
    if count:
        add("FACE", "Face sliders", "%d keys (brows %d, eyes %d, mouth %d, other %d)" % (
            count, cats.get("BROWS", 0), cats.get("EYES", 0), cats.get("MOUTH", 0), cats.get("OTHER", 0)))
    else:
        add("FACE", "Face sliders", "none", RED, "No face shape keys: Make Face Sliders and the face buttons do "
                                                 "nothing")
    mouth = facts.get("mouth", {})
    vowels = [v for v in ("A", "I", "U", "E", "O") if mouth.get(v)]
    if vowels:
        missing = [v for v in ("A", "I", "U", "E", "O") if not mouth.get(v)]
        add("MOUTH", "Mouth keys", "vowels %s%s" % (" ".join(vowels), (" (no %s: borrowed from the open key)" %
                                                                        " ".join(missing)) if missing else ""))
    elif mouth.get("OPEN"):
        add("MOUTH", "Mouth keys", "open key %s only" % mouth["OPEN"], NOTE,
            "No vowel keys: lipsync only opens and closes the mouth")
    else:
        add("MOUTH", "Mouth keys", "none", RED, "No vowel or open key: lipsync and the mouth buttons do nothing")
    blink = facts.get("blink", [])
    if blink:
        add("BLINK", "Blink", ", ".join(blink))
    else:
        add("BLINK", "Blink", "none", RED, "No blink key: Auto blink and Make Eyes cannot close the eyes")
    chest = facts.get("chest", [])
    if chest:
        add("CHEST", "Chest", ", ".join(chest))
    else:
        add("CHEST", "Chest", "none", NOTE, "No chest bones: Make Chest has nothing to move")
    hair = facts.get("hair", {})
    other = facts.get("other_chained", 0)
    if hair.get("bones"):
        add("HAIR", "Hair chains", "%d chains, %d bones" % (hair.get("chains", 0), len(hair["bones"])))
    elif other >= HAIR_IN_OTHER:
        add("HAIR", "Hair chains", "none", RED,
            "Hair is empty while %d chained bones sit in Other: Make Spring will not move the hair" % other)
    else:
        add("HAIR", "Hair chains", "none", NOTE, "No hair bones: Make Spring has no hair to move")
    if hair.get("not_swinging"):
        add("HAIR_EYES", "Eye bones in Hair", _short(hair["not_swinging"]), RED,
            "Eye or socket bones sit in Hair: Spring leaves them out, check the Hair collection")
    clothes = facts.get("clothes", {})
    if clothes.get("bones"):
        add("CLOTHES", "Cloth chains", "%d chains, %d bones" % (clothes.get("chains", 0), len(clothes["bones"])))
    else:
        add("CLOTHES", "Cloth chains", "none", NOTE, "No cloth bones: Make Spring on Clothes has nothing to move")
    fingers = facts.get("fingers", {})
    if fingers:
        add("FINGERS", "Fingers", ", ".join("%s %d" % (side, len(found)) for side, found in sorted(fingers.items())))
    else:
        add("FINGERS", "Fingers", "none", RED, "No Rigify finger controls: the hand sliders do nothing")
    eyes = facts.get("eyeballs", [])
    looks = [key for control in ("LOOK_LEFT", "LOOK_RIGHT", "LOOK_UP", "LOOK_DOWN")
             for key in facts.get("expressions", {}).get(control, [])]
    if eyes or looks:
        add("EYES", "Eye control", ", ".join(eyes) if eyes else "look keys %s" % _short(looks))
    else:
        add("EYES", "Eye control", "none", RED, "No eyeball bones or look keys: Make Eyes cannot move the eyes")
    return items


# ---------------------------------------------------------------- per-game name tables (ROADMAP-10 E-02, ENG-03)
# Every bone and shape key name list the features pick by lives here; each module keeps its old name as an alias
# (lipsync.VOWEL_KEYS is character_profile.VOWEL_KEYS), so the picks are the same as before the move
# (tests/kyoushvi/e_02_readiness_blender.py snapshots them on the harness characters) and
# tests/kyoushvi/e_02_profile_test.py fails when a module keeps a name list of its own again.
# The measurements and stories behind each list stay in the docstring and comments of the module that uses it.
# face_sliders.py
FACE_SKIP = re.compile(r"^(basis|default|size)$|^breathe", re.IGNORECASE)
FACE_CATEGORIES = (  # checked in this order; the first match wins
    ("BROWS", re.compile(r"brow|^B_|^EB_|眉|真面目|困る|怒り|にこり|^上$|^下$", re.IGNORECASE)),
    ("EYES", re.compile(r"blink|wink|eye|pupil|^look_|biyan|^EL_|^E_|瞳|目|ｳｨﾝｸ|ウィンク|まばたき|笑い|なごみ|"
                        r"びっくり|ｷﾘｯ|ジト|じと|ハイライト|highlight", re.IGNORECASE)),
    ("MOUTH", re.compile(r"mouth|^M_|^ML_|^P_M_|^Aa$|^[AIUEO]$|口|^[あいうえおん]$|▲|∧|ワ|ω|にやり|にっこり|"
                         r"teeth|tooth|tongue|舌|lip|jaw", re.IGNORECASE)),
)
FACE_SLIDER_HOLDERS = ("head", "Head", "\u982d", "ORG-head", "DEF-head", "DEF-spine.006")
# lipsync.py
VOWEL_KEYS = {
    "A": ("A", "a", "あ", "jawOpen_a", "Mouth_A01", "MTH_A", "Fcl_MTH_A", "vrc.v_aa", "aa", "mouth_a_normal", "M_A"),
    "I": ("I", "i", "い", "jawOpen_yi", "Mouth_I01", "MTH_I", "Fcl_MTH_I", "vrc.v_ih", "ih", "mouth_i_normal"),
    "U": ("U", "u", "う", "jawOpen_wu", "Mouth_U01", "MTH_U", "Fcl_MTH_U", "vrc.v_ou", "ou", "mouth_u_normal"),
    "E": ("E", "e", "え", "jawOpen_ei", "Mouth_E01", "MTH_E", "Fcl_MTH_E", "vrc.v_e", "mouth_e_normal"),
    "O": ("O", "o", "お", "jawOpen_o", "Mouth_O01", "MTH_O", "Fcl_MTH_O", "vrc.v_oh", "oh", "mouth_o_normal", "M_O"),
}
OPEN_KEYS = ("jawOpen", "Mouth_Open01", "Mouth_A02", "ワ", "M_OpenSmall", "Aa", "mouthOpen", "MouthOpen")
# mouth_shapes.py
MOUTH_REAL_KEYS = {
    "MBP": (({"mouthClose": 1.0}, {}), ({"mouthRollUpper": 0.5, "mouthRollLower": 0.5}, {})),
    "FV": (({"mouthRollLower": 1.0}, {"I": 0.2}),),
    "WQ": (({"mouthPucker": 1.0}, {"U": 0.5}), ({"mouthFunnel": 0.8}, {"U": 0.7})),
    "CH": (({"mouthFunnel": 1.0}, {"I": 0.3}), ({"mouthPucker": 0.7}, {"I": 0.4})),
}
MOUTH_EXPRESSIONS = (
    ("SMILE", "Smile", "Closed smile",
     (("M_Smile_L", "M_Smile_R"), ("mouth_happy_m",), ("LPSmouthSmile",), ("weixiao_zui",), ("weixiao",),
      ("にっこり",), ("Mouth_Smile01",), ("mouthSmileLeft", "mouthSmileRight"), ("mouthSmile_L", "mouthSmile_R"),
      ("mouthSmile",), ("Fcl_MTH_Fun",))),
    ("GRIN", "Grin", "Big open smile (=D)",
     (("M_Laugh",), ("mouth_laugh_a",), ("daxiao_zui",), ("daxiao",), ("jawOpen_Happy_01_OP",), ("ワ",),
      ("Mouth_Smile02",), ("Fcl_MTH_Joy",))),
    ("SAD", "Sad", "Corners of the mouth down",
     (("M_Ennui_L", "M_Ennui_R"), ("mouth_sad_m",), ("beishang_zui",), ("beishang",), ("∧",),
      ("mouthFrownLeft", "mouthFrownRight"), ("Fcl_MTH_Sorrow",))),
    ("ANGRY", "Angry", "Tense, angry mouth",
     (("M_Anger",), ("mouth_angry_m",), ("fennu_zui",), ("Fcl_MTH_Angry",))),
    ("POUT", "Pout", "Pouting lips",
     (("buman_zui",), ("mouth_tsundere_a",), ("mouthPucker",))),
    ("CAT", "Cat ω", "Cat mouth (ω)",
     (("Mouth_Neko02",), ("maozui",), ("ω",), ("Mouth_Neko01",))),
    ("SMIRK", "Smirk", "Smug, one-sided smile",
     (("にやり",), ("にやり２",), ("Mouth_Doya01",), ("mouth_confidence_a",), ("deyi_zui",), ("M_Smile_L",),
      ("mouthSmileLeft",))),
    ("TONGUE", "Tongue", "Tongue out at the corner of the mouth",
     (("TD_LickMouth_R",), ("tongueOut",), ("Tongue_Out",), ("舌出し",), ("べー",))),
)
# magic.py
BLINK_KEYS = ("Blink", "E_Close", "biyan", "Eye_WinkB", "まばたき", "Fcl_EYE_Close", "eyeBlink", "EyeBlink",
              "Eye_Close", "eye_close", "blink")
# copy_motion.py
COPY_BLINKS = {
    "BLINK": ("Blink", "E_Close", "biyan", "まばたき", "Fcl_EYE_Close", "eyeBlink", "EyeBlink"),
    "BLINK_L": ("Blink_L", "E_Close.L", "biyan_L", "eyeBlinkLeft", "eyeBlink_L", "Fcl_EYE_Close_L"),
    "BLINK_R": ("Blink_R", "E_Close.R", "biyan_R", "eyeBlinkRight", "eyeBlink_R", "Fcl_EYE_Close_R"),
}
# motion_import.py
MMD_MORPH_ALIASES = {
    "ウィンク": (("ウィンク２", 1.0),), "ｳｨﾝｸ": (("ウィンク２", 1.0),), "ｳｨﾝｸ２": (("ウィンク２", 1.0),),
    "ウィンク右": (("ｳｨﾝｸ２右", 1.0),), "ｳｨﾝｸ右": (("ｳｨﾝｸ２右", 1.0),), "ウィンク２右": (("ｳｨﾝｸ２右", 1.0),),
    "笑い目": (("笑い", 1.0),), "はぅ": (("まばたき", 1.0),), "怒り目": (("ｷﾘｯ", 1.0),),
    "真面目": (("怒り", 0.5),), "悲しい目": (("困る", 0.5),),
    "あ２": (("あ", 1.0),), "□": (("あ", 1.0),), "えー": (("え", 1.0),), "おー": (("お", 1.0),),
    "口角上げ": (("にっこり", 1.0),), "口角下げ": (("∧", 1.0),),
    "口横広げ": (("い", 0.5),), "口横縮げ": (("う", 0.5),), "口横狭げ": (("う", 0.5),),
    "ぺろっ": (("舌出し", 1.0),), "てへぺろ": (("舌出し", 1.0),), "ω□": (("ω", 1.0),),
}
# chest_bounce.py
CHEST_BONES = ("breast.L", "breast.R")   # Rigify's chest controls; else a PMX chest bone on the spine
PMX_CHEST_BONE = re.compile(r"^(胸上2|胸上|胸)\.?(L|R)$|^(左|右)胸")
CHEST_PARENT_BONE = re.compile(r"spine|chest|上半身", re.IGNORECASE)
# physics_bones.py
HAIR_BONE = re.compile(r"(?:^|[_.\-\s])(liuhai|binfa|suifa|houfa|dingfa|qianfa|cefa|toufa|changfa|duanfa|juanfa|"
                       r"fashao|fasi|mawei|bianzi|hari)"
                       r"|髪|髮|头发|前发|后发|侧发|鬓发|刘海|呆毛|アホ毛|もみあげ", re.IGNORECASE)
CLOTHES_BONE = re.compile(r"(?:^|[_.\-\s])(hudiejie|huajie|piaodai|lingdai|pifeng|doupeng|liusu|suizi|spring_)"
                          r"|(?:^|_)jie(?:_|\d|$)"
                          r"|スカート|ｽｶｰﾄ|skirt|裙|リボン|ﾘﾎﾞﾝ|ribbon|ネクタイ|ﾈｸﾀｲ|マント|ﾏﾝﾄ", re.IGNORECASE)
ORNAMENT_BONE = re.compile(r"飾|饰")   # 髪飾り, 发饰: a hair clip or pin is part of the head, it does not swing
RIGIFY_PREFIXES = ("DEF-", "ORG-", "MCH-", "CTRL-", "LABEL-", "VIS_", "WGT-")
# eye_gaze.py
EYEBALL_BONES = (("ORG-eye.L", "ORG-eye.R"), ("DEF-eye.L", "DEF-eye.R"), ("DEF-eye_L", "DEF-eye_R"), ("左目", "右目"))
EYE_CONTROL_BONES = ("CTRL-Eye-Aim", "EyeTracker", "Eye-Track-Master")
LOOK_KEY = re.compile(r"look|pupil|eye_?offset", re.IGNORECASE)
EYE_POINT_BONES = EYEBALL_BONES + (("Eye.L", "Eye.R"), ("Bon_eyeball_L", "Bon_eyeball_R"), ("eye.L", "eye.R"))
# sway_spring.py
NOT_SWINGING_BONE = re.compile(r"eye|目|瞳", re.IGNORECASE)
BODY_COLLIDER_BONE = re.compile(r"^DEF-(spine|neck|head|chest|upper_arm|forearm|thigh|shin|pelvis|hips|breast)",
                                re.IGNORECASE)
HEAD_HOLDERS = ("DEF-spine.006", "DEF-head", "ORG-head", "head", "Head", "頭")
HEAD_BONE = re.compile(r"head|頭", re.IGNORECASE)
NOT_HEAD_BONE = re.compile(r"MCH|controller|tweak|socket|target|parent|eye|top|end", re.IGNORECASE)
TORSO_BONE = re.compile(r"^DEF-(spine\.00[123]|breast|chest)")
TORSO_HOLDERS = ("DEF-spine.003", "DEF-spine.002", "DEF-chest")
HEAD_CAPSULE_BONE = re.compile(r"^DEF-(spine\.00[456]|neck|head)", re.IGNORECASE)
