# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-02 (ROADMAP-10, audit ENG-03): every per-game bone and shape key name list lives in character_profile.py.

The check reads the source of every add-on file (no Blender): a string in code (not a docstring) that holds one of
the marker names below (a blink, vowel or mouth key, a pinyin or Japanese hair or cloth word, a chest, eye or body
bone) is a name list kept outside the profile. Upstream files (the fork's original game setups) and a few material
name tables are allowed by name in ALLOWED, each with its reason; anything else fails.

    python -m unittest tests/kyoushvi/e_02_profile_test.py
"""
import ast
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / "setup_wizard"
PROFILE = ADDON / "kyoushvi" / "character_profile.py"
spec = importlib.util.spec_from_file_location("character_profile_e02", PROFILE)
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)

MARKERS = (
    # blink, wink and eye keys
    "E_Close", "biyan", "まばたき", "Fcl_EYE", "eyeBlink", "Eye_WinkB", "ｳｨﾝｸ",
    # vowel, open and mouth keys
    "jawOpen", "Mouth_A01", "Fcl_MTH", "vrc.v_", "mouth_a_normal", "M_Smile", "weixiao", "mouthPucker", "mouthFunnel",
    "daxiao",
    # hair and cloth bone words (pinyin, Japanese)
    "liuhai", "binfa", "piaodai", "hudiejie", "スカート", "髪", "リボン",
    # chest, eye, head and body bones
    "breast.L", "胸", "上半身", "ORG-eye", "CTRL-Eye-Aim", "EyeTracker", "Bon_eyeball", "左目", "DEF-(spine", "頭",
    # face slider categories and look keys
    "^EB_", "eye_?offset", "|目|瞳",
)
UPSTREAM = "upstream file of the fork (PaoloESAN/gacha-setup): its game setups name bones and keys themselves"
ALLOWED = {
    # path relative to setup_wizard: reason
    "character_rig_setup/ake_rig_script.py": UPSTREAM,
    "character_rig_setup/bangboo_rig.py": UPSTREAM,
    "character_rig_setup/character_riggers.py": UPSTREAM,
    "character_rig_setup/hi3_face_rig.py": UPSTREAM,
    "character_rig_setup/hi3_rig_script.py": UPSTREAM,
    "character_rig_setup/hna_rig_script.py": UPSTREAM,
    "character_rig_setup/hsr_rig_script.py": UPSTREAM,
    "character_rig_setup/mmd_rig.py": UPSTREAM,
    "character_rig_setup/npc_rig_script.py": UPSTREAM,
    "character_rig_setup/nte_face_rig.py": UPSTREAM,
    "character_rig_setup/nte_rig_script.py": UPSTREAM,
    "character_rig_setup/pgr_rig_script.py": UPSTREAM,
    "character_rig_setup/rig_script.py": UPSTREAM,
    "character_rig_setup/rig_ui_utils.py": UPSTREAM,
    "character_rig_setup/wuwa_face_on_model.py": UPSTREAM,
    "character_rig_setup/wuwa_face_panel.py": UPSTREAM,
    "character_rig_setup/wuwa_rig_script.py": UPSTREAM,
    "character_rig_setup/wuwa_visual_controls.py": UPSTREAM,
    "character_rig_setup/zzz_face_rig.py": UPSTREAM,
    "character_rig_setup/zzz_rig_script.py": UPSTREAM,
    "ui/character_settings_utils.py": UPSTREAM,
    "utilites/facial_transfer.py": UPSTREAM,
    "utilites/vmd_motion.py": UPSTREAM,
    "utils/genshin_eye_pivots.py": UPSTREAM,
    "utils/mmd_model_adapter.py": UPSTREAM,
    "set_up_head_driver.py": UPSTREAM,
    "kyoushvi/character_profile.py": "the profile itself",
    # (path, top-level name): material names, not bone or shape key names (outside E-02's scope)
    ("kyoushvi/look.py", "_EYE_MATERIAL"): "material names of the eyes (Eye Glow), not bones or keys",
    ("kyoushvi/shader_choice.py", "_PMX_PARTS"): "PMX material names the setup renamed, not bones or keys",
    ("kyoushvi/sway_spring.py", "_FACE_MATERIAL"): "material names of the face and eyes (collision), not bones",
    # (path, top-level name): the VMD format's own standard MMD skeleton (what a motion file names), not a character's
    ("kyoushvi/motion_import.py", "_CENTRAL"): "standard MMD skeleton of the VMD format, not a character's names",
    ("kyoushvi/motion_import.py", "_SIDE"): "standard MMD skeleton of the VMD format, not a character's names",
    ("kyoushvi/motion_import.py", "_BODY_MAP"): "standard MMD skeleton of the VMD format, not a character's names",
    ("kyoushvi/motion_import.py", "bone_name"): "VMD bone name spelling (full and half width), not a name list",
}


def _docstrings(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


def _owner(tree):
    """{id(node): the top-level name it is assigned to (or the function or class it is in), or ""}."""
    owner = {}
    for statement in tree.body:
        name = getattr(statement, "name", "")
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            name = getattr(statement.targets[0], "id", "")
        for node in ast.walk(statement):
            owner[id(node)] = name
    return owner


def name_lists(root=ADDON):
    """[(path, line, top-level name, marker)] of every marker string outside the allowed places."""
    hits = []
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        if relative in ALLOWED:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs, owner = _docstrings(tree), _owner(tree)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in docs:
                continue
            marker = next((m for m in MARKERS if m in node.value), None)
            if marker and (relative, owner.get(id(node), "")) not in ALLOWED:
                hits.append((relative, node.lineno, owner.get(id(node), ""), marker))
    return hits


class NameListsLiveInTheProfile(unittest.TestCase):
    def test_no_name_list_outside_the_profile(self):
        hits = name_lists()
        self.assertEqual(hits, [], "name lists outside character_profile.py:\n" + "\n".join(
            "  %s:%d %s (%s)" % hit for hit in hits[:40]))

    def test_allow_list_has_no_stale_entries(self):
        for entry in ALLOWED:
            relative = entry if isinstance(entry, str) else entry[0]
            self.assertTrue((ADDON / relative).is_file(), "allowed file is gone: %s" % relative)

    def test_the_profile_holds_every_table(self):
        for name in ("BLINK_KEYS", "COPY_BLINKS", "VOWEL_KEYS", "OPEN_KEYS", "MOUTH_REAL_KEYS", "MOUTH_EXPRESSIONS",
                     "MMD_MORPH_ALIASES", "FACE_SKIP", "FACE_CATEGORIES", "FACE_SLIDER_HOLDERS", "CHEST_BONES",
                     "PMX_CHEST_BONE", "CHEST_PARENT_BONE", "HAIR_BONE", "CLOTHES_BONE", "ORNAMENT_BONE",
                     "RIGIFY_PREFIXES", "EYEBALL_BONES", "EYE_CONTROL_BONES", "LOOK_KEY", "EYE_POINT_BONES",
                     "NOT_SWINGING_BONE", "BODY_COLLIDER_BONE", "HEAD_BONE", "NOT_HEAD_BONE", "TORSO_BONE",
                     "TORSO_HOLDERS", "HEAD_CAPSULE_BONE", "HEAD_HOLDERS"):
            self.assertTrue(hasattr(profile, name), name)

    def test_the_tables_still_pick_the_harness_names(self):
        # names read from the harness characters (Elyms' bangs, Mint's ribbons, Laevatain's skirt, Nanally's typo)
        for name in ("Bn_liuhai_l_E01", "Bn_binfa_R_01", "Bn_m_hariBa01", "前髪1"):
            self.assertTrue(profile.HAIR_BONE.search(name), name)
        for name in ("Bn_hudiejie_01", "Bn_L_piaodai_02", "スカート_0_0", "spring_base__skirt_jnt"):
            self.assertTrue(profile.CLOTHES_BONE.search(name), name)
        self.assertTrue(profile.ORNAMENT_BONE.search("髪飾り"))
        self.assertTrue(profile.PMX_CHEST_BONE.search("胸.L") and profile.PMX_CHEST_BONE.search("左胸"))
        self.assertEqual(profile.VOWEL_KEYS["A"][:4], ("A", "a", "あ", "jawOpen_a"))
        self.assertIn("biyan", profile.BLINK_KEYS)

    def test_a_list_put_back_in_a_module_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder) / "kyoushvi" / "new_feature.py"
            module.parent.mkdir()
            module.write_text('"""Uses liuhai in a docstring: allowed."""\n_HAIR = ("Bn_liuhai", "髪")\n',
                              encoding="utf-8")
            self.assertEqual([hit[:3] for hit in name_lists(Path(folder))],
                             [("kyoushvi/new_feature.py", 2, "_HAIR")] * 2)


if __name__ == "__main__":
    unittest.main()
