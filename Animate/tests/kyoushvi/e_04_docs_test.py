# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-04: the user guide names only what the add-on shows, covers the U-03 journey, and CLAUDE.md stays short.

Spec: docs/kyoushvi/specs/E-04.md. No Blender (the add-on's UI strings are read with ast, not imported).

    python -m unittest tests/kyoushvi/e_04_docs_test.py

P1  every **bold** text in PANDUAN.md is a label the add-on shows (bl_label, text=/name=/title=/confirm_text=,
    enum items and ("ID", "Label", ...) rows, LABEL constants, panel titles; "%s" labels match as patterns)
P2  the journey section walks the Next card's steps (read from next_step.py) in order, one numbered step each,
    and ends at Open Folder / Play
P3  the topics a beginner needs are all named; P4 no developer words
D1  CLAUDE.md <= 6 KB; D2 no @-included file (the PRD is pointed to); D3 every backticked path or identifier of
    the old CLAUDE.md is still in CLAUDE.md or GOTCHAS.md; D4 GOTCHAS.md keeps a marked place for E-06
A1  ARCHITECTURE.md names the modules of the Make flow, and they exist; R1 the README's fork part points to PANDUAN
"""
import ast
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "kyoushvi"
ADDON = ROOT / "setup_wizard" / "kyoushvi"
PANDUAN = DOCS / "PANDUAN.md"
GOTCHAS = DOCS / "GOTCHAS.md"
ARCHITECTURE = DOCS / "ARCHITECTURE.md"
CLAUDE = ROOT / "CLAUDE.md"
AGENTS = ROOT / "AGENTS.md"
README = ROOT / "README.md"
OLD_CLAUDE_COMMIT = "d3eb5b4"     # the last CLAUDE.md with every note inline (55 824 bytes)
CLAUDE_MAX_BYTES = 6 * 1024       # ROADMAP-10 E-04
JOURNEY_HEADING = "Dari scene kosong sampai video MP4"
LABEL_KEYWORDS = {"text", "name", "title", "confirm_text", "heading"}
ENUM_ID = re.compile(r"^[A-Z][A-Z0-9_]*$")
BOLD = re.compile(r"\*\*(.+?)\*\*")
DEVELOPER_WORDS = ("operator", "bpy", "keyops", "ledger", "f-curve", "fcurve", "headless", "junction", "registry",
                   "datablock", "python", "api", "idname", "commit", "repo", "ky_", "kyf_", "kyh_")
TOPICS = ("Set Up Character...", "Character", "Body", "Face", "Polish", "Shot", "Reference", "Templates",
          "Fast preview", "Full look", "Render Video", "Render Image", "Open Folder", "Play", "Upgrade this file",
          "Copy Debug Info", "Setup Report", "Activity", "About")
FLOW_MODULES = ("registry.py", "keyops.py", "results.py", "secondary.py", "jobs.py", "character.py",
                "rig_settings.py", "activity.py")
FMT = "\x00fmt:"   # marks a "%s" label in ui_strings()


def _read(path):
    return path.read_text(encoding="utf-8")


def _format_pattern(text):
    """A regex for a "%s"/"%d" label, or None when too little of it is literal to mean anything."""
    parts = re.split(r"%[-+ 0#]*\d*(?:\.\d+)?[sdgif]", text)
    if len(parts) < 2 or len("".join(parts).replace(" ", "")) < 8:   # "Make %s" alone would pass anything
        return None
    return re.compile("^" + ".+?".join(re.escape(part) for part in parts) + "$")


def _strings(node):
    """The constant strings a label expression can show: "x", "a" if c else "b", "x %s" % y (as patterns)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _strings(node.body) + _strings(node.orelse)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return [FMT + text for text in _strings(node.left)]
    return []


def ui_strings():
    """(labels, patterns): every text setup_wizard/kyoushvi can show on a button, tab, panel or field."""
    labels, patterns = set(), []

    def add(values):
        for value in values:
            if value.startswith(FMT):
                pattern = _format_pattern(value[len(FMT):])
                if pattern is not None:
                    patterns.append(pattern)
            elif value.strip():
                labels.add(value)

    for path in sorted(ADDON.rglob("*.py")):
        tree = ast.parse(_read(path), filename=str(path))
        for node in ast.walk(tree):
            rows = []
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    name = target.id if isinstance(target, ast.Name) else getattr(target, "attr", "")
                    if name == "bl_label" or re.fullmatch(r"(\w+_)?LABEL", name or ""):
                        add(_strings(node.value))
                    if name == "_PANEL_TITLES" and isinstance(node.value, ast.Dict):
                        for value in node.value.values:
                            add(_strings(value))
            elif isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if keyword.arg in LABEL_KEYWORDS:
                        add(_strings(keyword.value))
                rows = node.args
            elif isinstance(node, ast.Tuple):
                rows = node.elts
            if (len(rows) >= 2 and isinstance(rows[0], ast.Constant) and isinstance(rows[0].value, str)
                    and ENUM_ID.match(rows[0].value)):
                add(_strings(rows[1]))
    return labels, patterns


def is_ui_string(text, labels, patterns):
    if text in labels or text + "..." in labels:
        return True
    return any(pattern.match(text) for pattern in patterns)


def section(text, heading):
    """The lines under the first heading that contains `heading`, up to the next heading of that level or higher."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("#") and heading in line:
            level = len(line) - len(line.lstrip("#"))
            body = []
            for other in lines[index + 1:]:
                if other.startswith("#") and len(other) - len(other.lstrip("#")) <= level:
                    break
                body.append(other)
            return "\n".join(body)
    return None


def numbered_steps(text):
    """The numbered list items of `text`, each with its continuation lines."""
    steps = []
    for line in text.splitlines():
        if re.match(r"^\s*\d+\.\s", line):
            steps.append(line.strip())
        elif steps and line.startswith("   ") and line.strip():
            steps[-1] += " " + line.strip()
        elif steps and not line.strip():
            steps.append("")   # a blank line ends the item
    return [step for step in steps if step]


def journey():
    """[(step id, card text, [button labels])] in the Next card's order, read from next_step.py."""
    tree = ast.parse(_read(ADDON / "next_step.py"))
    order, buttons = [], {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "STEPS" for t in node.targets):
            for call in node.value.elts:
                order.append((call.args[0].value, call.args[1].value))
        if isinstance(node, ast.FunctionDef) and node.name == "_draw_fix":
            branch = node.body[0]
            while isinstance(branch, ast.If):
                step_id = branch.test.comparators[0].value
                found = []
                for inner in ast.walk(ast.Module(body=branch.body, type_ignores=[])):
                    if isinstance(inner, ast.Call):
                        for keyword in inner.keywords:
                            value = keyword.value
                            if (keyword.arg == "text" and isinstance(value, ast.Constant) and value.value
                                    and "%" not in value.value):
                                found.append(value.value)
                buttons[step_id] = found
                branch = branch.orelse[0] if branch.orelse else None
    return [(step_id, text, buttons.get(step_id, [])) for step_id, text in order]


def template_labels():
    tree = ast.parse(_read(ADDON / "templates.py"))
    return [node.args[1].value for node in ast.walk(tree)
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Template" and len(node.args) >= 2]


class PanduanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = _read(PANDUAN) if PANDUAN.exists() else ""

    def test_p1_bold_texts_are_ui_strings(self):
        self.assertTrue(self.text, "PANDUAN.md is missing")
        labels, patterns = ui_strings()
        bold = sorted(set(BOLD.findall(self.text)))
        unknown = [text for text in bold if not is_ui_string(text, labels, patterns)]
        print("P1 bold texts: %d, not in the add-on's UI strings: %d %s" % (len(bold), len(unknown), unknown))
        self.assertEqual(unknown, [], "bold texts the add-on does not show (Blender's own menus go in *italics*)")

    def test_p2_journey_step_by_step(self):
        body = section(self.text, JOURNEY_HEADING)
        self.assertIsNotNone(body, "PANDUAN.md has no section '%s'" % JOURNEY_HEADING)
        steps = numbered_steps(body)
        from_card = journey()
        self.assertGreaterEqual(len(from_card), 9, "next_step.py: STEPS not found")
        at, missing = -1, []
        for step_id, card_text, labels in from_card:
            needles = ["**%s**" % label for label in labels] if labels else ["**%s**" % card_text]
            hit = next((index for index in range(at + 1, len(steps))
                        if all(needle in steps[index] for needle in needles)), None)
            if step_id == "FPS" and hit is not None and "30" not in steps[hit]:
                hit = None
            if hit is None:
                missing.append(step_id)
            else:
                at = hit
        end = next((index for index in range(at + 1, len(steps))
                    if "**Open Folder**" in steps[index] or "**Play**" in steps[index]), None)
        if end is None:
            missing.append("OPEN_FOLDER/PLAY")
        print("P2 journey: %d card steps + MP4, %d numbered steps in the guide, not covered in order: %s"
              % (len(from_card), len(steps), missing))
        self.assertEqual(missing, [])

    def test_p3_topics(self):
        bold = set(BOLD.findall(self.text))
        wanted = TOPICS + tuple(template_labels())
        missing = [topic for topic in wanted if topic not in bold]
        missing += [words for words in ("Install from Disk", "Preferences") if words not in self.text]
        print("P3 topics: %d, missing: %s" % (len(wanted) + 2, missing))
        self.assertEqual(missing, [])

    def test_p4_no_developer_words(self):
        lower = self.text.lower()
        found = [word for word in DEVELOPER_WORDS
                 if (word.endswith("_") and word in lower)
                 or re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(word), lower)]
        print("P4 developer words: %s" % found)
        self.assertEqual(found, [])


class AgentDocsTest(unittest.TestCase):
    def test_d1_claude_md_size(self):
        size = CLAUDE.stat().st_size
        print("D1 CLAUDE.md: %d bytes (max %d)" % (size, CLAUDE_MAX_BYTES))
        self.assertLessEqual(size, CLAUDE_MAX_BYTES)

    def test_d2_no_include_and_pointers(self):
        for path in (CLAUDE, AGENTS):
            text = _read(path)
            included = [line for line in text.splitlines() if re.search(r"(^|\s)@[\w./-]+\.md", line)]
            print("D2 %s: @-includes %d" % (path.name, len(included)))
            self.assertEqual(included, [], path.name)
            for pointer in ("docs/kyoushvi/PRD.md", "docs/kyoushvi/GOTCHAS.md", "docs/kyoushvi/ARCHITECTURE.md"):
                self.assertIn(pointer, text, "%s does not point to %s" % (path.name, pointer))

    def test_d3_nothing_dropped(self):
        try:
            old = subprocess.run(["git", "show", "%s:CLAUDE.md" % OLD_CLAUDE_COMMIT], cwd=ROOT, check=True,
                                 capture_output=True).stdout.decode("utf-8")
        except (OSError, subprocess.CalledProcessError) as error:
            self.fail("cannot read the old CLAUDE.md (%s): %s" % (OLD_CLAUDE_COMMIT, error))
        now = _read(CLAUDE) + "\n" + (_read(GOTCHAS) if GOTCHAS.exists() else "")
        tokens = sorted(set(re.findall(r"`[^`\n]+`", old)))
        lost = [token for token in tokens if token not in now]
        print("D3 backticked paths/identifiers in the old CLAUDE.md: %d, lost: %d %s"
              % (len(tokens), len(lost), lost[:10]))
        self.assertEqual(lost, [])

    def test_d4_place_for_e06(self):
        self.assertTrue(GOTCHAS.exists(), "GOTCHAS.md is missing")
        self.assertRegex(_read(GOTCHAS), r"(?m)^#+ .*E-06", "GOTCHAS.md: no marked place for the E-06 note")

    def test_a1_architecture(self):
        text = _read(ARCHITECTURE) if ARCHITECTURE.exists() else ""
        missing = [name for name in FLOW_MODULES if name not in text or not (ADDON / name).exists()]
        print("A1 ARCHITECTURE.md modules: %d, missing or gone: %s" % (len(FLOW_MODULES), missing))
        self.assertEqual(missing, [])

    def test_r1_readme_points_to_panduan(self):
        fork_part = _read(README).split("\n---", 1)[0]
        self.assertIn("docs/kyoushvi/PANDUAN.md", fork_part)


if __name__ == "__main__":
    unittest.main()
