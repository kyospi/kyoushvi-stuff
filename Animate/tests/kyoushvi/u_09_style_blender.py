# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-09: the style system (one ICONS map, stale results not red, one split constant).
Spec: docs/kyoushvi/specs/U-09.md. Finding: UX-17.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_09_style_blender.py

Measured: icons used by two concepts in the map (and in the tabs and Motion kinds that read it), rows that draw a
stale result's Update button in alert red (drawn through main_button, and counted in the sections' source), and
split factors written as numbers in the sections.
"""
import re
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

from qa import invariants  # noqa: E402

STALE_ICON = "FILE_REFRESH"   # UX-17 fix: "show stale results with a FILE_REFRESH icon and highlight instead of alert red"
MAX_SHARED_ICONS = 0          # UX-17 verify: "a test that the values in the ICONS map are unique"
MAX_RED_UPDATE_ROWS = 0       # ROADMAP U-09 acceptance: 0 alert-red rows for stale results
MAX_SPLIT_LITERALS = 0        # UX-17 fix: "use one split constant"

failures = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  [%s]" % (detail,)), flush=True)
    if not ok:
        failures.append(name)


def shared_icons(concepts):
    """{icon: [concepts]} for every icon that two or more different concepts use."""
    by_icon = {}
    for concept, icon in concepts.items():
        by_icon.setdefault(icon, []).append(concept)
    return {icon: sorted(names) for icon, names in by_icon.items() if len(names) > 1}


class Row:
    """A fake layout that remembers each operator with its own and its parents' alert state."""

    def __init__(self, log, parent=None):
        self.__dict__.update(_log=log, _parent=parent, alert=False, scale_y=1.0)

    def _red(self):
        node = self
        while node is not None:
            if node.__dict__.get("alert"):
                return True
            node = node.__dict__["_parent"]
        return False

    def operator(self, idname, text="", icon="NONE", depress=False, **_kwargs):
        self._log.append({"idname": idname, "text": text, "icon": icon, "depress": depress, "red": self._red()})
        return type("Props", (), {})()

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Row(self._log, self)


def red_update_sites(source):
    """Lines that set .alert on a row which then draws an "Update ..." button (within the next 3 lines)."""
    lines = source.splitlines()
    sites = []
    for number, line in enumerate(lines):
        match = re.search(r"(\w+)\.alert\s*=\s*(.+)$", line)
        if not match or match.group(2).strip() == "False":
            continue
        after = "\n".join(lines[number:number + 4])
        if "Update" in after:
            sites.append(number + 1)
    return sites


def main():
    invariants.enable_addon()
    valid = {item.identifier for item in bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items}
    try:
        from setup_wizard.kyoushvi import ui_style
    except ImportError as error:
        ui_style = None
        check("U09-0 setup_wizard.kyoushvi.ui_style exists", False, error)
    from setup_wizard.kyoushvi import animate_sections, animate_ui

    # ---- 1. one icon per concept
    icons = getattr(ui_style, "ICONS", {}) if ui_style else {}
    dups = shared_icons(icons)
    print("METRIC u09 concepts=%d shared_icons=%d %s" % (len(icons), len(dups), dups), flush=True)
    check("U09-1 ui_style.ICONS names %d concepts and no icon is shared by two (UX-17 verify)" % len(icons),
          len(icons) >= 30 and len(dups) <= MAX_SHARED_ICONS, dups)
    check("U09-2 the check itself catches a shared icon (two concepts, one icon)",
          shared_icons({"hands": "VIEW_PAN", "handheld": "VIEW_PAN", "hair": "MOD_CLOTH"})
          == {"VIEW_PAN": ["handheld", "hands"]})
    check("U09-3 every icon in the map exists in Blender", icons and set(icons.values()) <= valid,
          sorted(set(icons.values()) - valid))
    # The sidebar reads the map: the sections' own map, the Motion kinds and the tabs give the same icons.
    old = dict(animate_sections.ICONS)
    old.update({kind.lower(): spec[3] for kind, spec in animate_sections.MOTION.items()})
    old.update({tab[0].lower(): tab[3] for tab in animate_ui.TABS})
    old_dups = shared_icons(old)
    print("METRIC u09 sidebar concepts=%d shared_icons=%d %s" % (len(old), len(old_dups), old_dups), flush=True)
    check("U09-4 sections, Motion kinds and tabs together share no icon between two concepts",
          len(old_dups) <= MAX_SHARED_ICONS, old_dups)
    check("U09-4 ... and each takes its icon from ui_style.ICONS (same name, same icon)",
          icons and all(icons.get(name) == icon for name, icon in old.items()),
          {name: (icon, icons.get(name)) for name, icon in old.items() if icons.get(name) != icon})
    check("U09-4 Hands no longer uses VIEW_PAN, the camera's Handheld icon (UX-17 evidence)",
          animate_sections.ICONS.get("hands") not in ("VIEW_PAN", None), animate_sections.ICONS.get("hands"))

    # ---- 2. a stale result is not red
    log = []
    animate_sections.main_button(Row(log), "kyoushvi.make_walk_cycle", "Walk", "ANIM", changed=False)
    animate_sections.main_button(Row(log), "kyoushvi.make_walk_cycle", "Walk", "ANIM", changed=True)
    fresh, stale = log
    check("U09-5 a fresh result: Make Walk with the feature's icon, not pressed, not red",
          (fresh["text"], fresh["icon"], fresh["depress"], fresh["red"]) == ("Make Walk", "ANIM", False, False), fresh)
    check("U09-6 a stale result: Update Walk with FILE_REFRESH, pressed in, not red (UX-17 fix)",
          (stale["text"], stale["icon"], stale["depress"], stale["red"]) == ("Update Walk", STALE_ICON, True, False),
          stale)
    source = Path(animate_sections.__file__).read_text(encoding="utf-8")
    sites = red_update_sites(source)
    print("METRIC u09 red_update_rows=%d lines=%s" % (len(sites), sites), flush=True)
    check("U09-7 no section row draws an Update button in alert red (ROADMAP U-09: 0 rows)",
          len(sites) <= MAX_RED_UPDATE_ROWS, sites)
    lines = source.splitlines()
    plain = [n + 1 for n, line in enumerate(lines) if '"Update ' in line
             and ("text=" in line or " if " in line) and 'ICONS["update"]' not in " ".join(lines[n:n + 2])]
    check("U09-8 every Update button in the sections is drawn with the stale icon (the line or the next one)",
          not plain and any('"Update ' in line for line in lines), plain)

    # ---- 3. one split constant
    literals = re.findall(r"split\(factor=\s*[0-9.]+", source)
    print("METRIC u09 split_literals=%d" % len(literals), flush=True)
    check("U09-9 the sections write no split factor as a number (one constant, UX-17 fix)",
          len(literals) <= MAX_SPLIT_LITERALS and source.count("ui_style.SPLIT") >= 4, literals)
    check("U09-9 ... and that constant is a factor between 0 and 1", ui_style is not None
          and 0.0 < getattr(ui_style, "SPLIT", 0.0) < 1.0)


main()
print("u_09_style: %d failed" % len(failures), flush=True)
sys.exit(1 if failures else 0)
