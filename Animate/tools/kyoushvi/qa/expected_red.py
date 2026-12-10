# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Checks that are known to fail on today's code, each tied to the audit finding that explains it (ROADMAP-10 P0-09).

The registry is ``expected_red.json`` next to this file. An entry names the test file (``scope``), a check name
pattern (``check``, fnmatch wildcards), the finding id from docs/kyoushvi/AUDIT-10.json (``finding``) and why it is
red (``why``). The harness turns into the gate for the lanes this way: a lane that fixes a finding sees its checks
pass, and must then delete their entries in the same commit, or the run stays red (an expected-red check that
passes is an XPASS, and XPASS fails, so a fix cannot quietly regress later).

Output lines (run_all.py reads them; PASS and FAIL lines are unchanged):
    PASS <name> - detail
    FAIL <name> - detail                      a new failure: red
    XFAIL <name> [MOTION-01] - detail         failed as registered: reported apart, not red
    XPASS <name> [MOTION-01] - ...            registered as red but passed: red until the entry is removed

Pure Python, no bpy: Blender scripts and unittests both use it.
"""
import fnmatch
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

REGISTRY = Path(__file__).with_name("expected_red.json")
SCHEMA = 1
FINDING = re.compile(r"^[A-Z]+-(?:V?\d+)$")
PASS, FAIL, XFAIL, XPASS = "PASS", "FAIL", "XFAIL", "XPASS"


@dataclass(frozen=True)
class Entry:
    finding: str
    scope: str
    check: str
    why: str

    def matches(self, name, scope):
        return (self.scope == scope or fnmatch.fnmatchcase(scope, self.scope)) and fnmatch.fnmatchcase(name, self.check)


class RegistryError(ValueError):
    """The registry file is missing, not JSON, or an entry is incomplete."""


class Registry:
    def __init__(self, entries=(), path=None):
        self.entries = list(entries)
        self.path = path

    @classmethod
    def load(cls, path=REGISTRY):
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError as error:
            raise RegistryError("cannot read %s: %s" % (path, error)) from error
        except ValueError as error:
            raise RegistryError("%s is not valid JSON: %s" % (path, error)) from error
        if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("entries"), list):
            raise RegistryError("%s: expected {\"schema\": %d, \"entries\": [...]}" % (path, SCHEMA))
        entries = []
        for number, raw in enumerate(data["entries"], 1):
            missing = [key for key in ("finding", "scope", "check", "why") if not str(raw.get(key, "")).strip()]
            if missing:
                raise RegistryError("%s entry %d lacks %s" % (path, number, ", ".join(missing)))
            if not FINDING.match(raw["finding"]):
                raise RegistryError("%s entry %d: %r is not a finding id like MOTION-01" % (path, number,
                                                                                           raw["finding"]))
            entries.append(Entry(raw["finding"], raw["scope"], raw["check"], raw["why"]))
        return cls(entries, path)

    def match(self, name, scope):
        """The first entry that covers check `name` in test file `scope`, or None."""
        return next((entry for entry in self.entries if entry.matches(name, scope)), None)

    def for_scope(self, scope):
        return [entry for entry in self.entries if entry.scope == scope or fnmatch.fnmatchcase(scope, entry.scope)]


def verdict(passed, entry):
    """PASS / FAIL / XFAIL / XPASS of one check."""
    if entry is None:
        return PASS if passed else FAIL
    return XPASS if passed else XFAIL


def line(kind, name, detail="", entry=None, limit=600):
    text = "%s %s" % (kind, name)
    if entry is not None:
        text += " [%s]" % entry.finding
    if kind == XPASS:
        detail = ("passes now: remove its entry from tools/kyoushvi/qa/expected_red.json (%s)" % entry.check
                  + (" - " + detail if detail else ""))
    if detail:
        text += " - " + str(detail)[:limit]
    return text


class Gate:
    """Check printer for a test script that has expected-red checks.

        gate = Gate("p0_invariants_blender.py")
        gate.check("walk@30 make: the face and hand slider keys stay", ok, detail)
        gate.finish()        # SystemExit("FAILED: ...") when anything is red (FAIL or XPASS)
    """

    def __init__(self, scope, registry=None, out=print):
        self.scope = scope
        self.registry = registry if registry is not None else Registry.load()
        self.out = out
        self.results = []     # (kind, name, entry)
        self.used = set()

    def check(self, name, ok, detail=""):
        entry = self.registry.match(name, self.scope)
        kind = verdict(bool(ok), entry)
        if entry is not None:
            self.used.add(entry)
        self.results.append((kind, name, entry))
        self.out(line(kind, name, detail, entry))
        return bool(ok)

    def count(self, kind):
        return sum(1 for result in self.results if result[0] == kind)

    def red(self):
        return [(kind, name) for kind, name, _entry in self.results if kind in (FAIL, XPASS)]

    def unused(self):
        """Entries of this scope that matched no check in this run (renamed checks, or a part that did not run)."""
        return [entry for entry in self.registry.for_scope(self.scope) if entry not in self.used]

    def summary(self):
        findings = sorted({entry.finding for kind, _name, entry in self.results if kind == XFAIL})
        return {"pass": self.count(PASS), "fail": self.count(FAIL), "xfail": self.count(XFAIL),
                "xpass": self.count(XPASS), "findings": findings}

    def finish(self, complete=True):
        """Print the summary and stop with an error when anything is red. complete=False: a partial run (some
        parts skipped by arguments), where unused entries are expected and only noted."""
        facts = self.summary()
        for entry in self.unused():
            self.out("NOTE expected-red entry matched no check%s: %s [%s]" % (
                "" if complete else " (partial run)", entry.check, entry.finding))
        self.out("SUMMARY %d passed, %d failed, %d expected red (%s), %d expected red but passing" % (
            facts["pass"], facts["fail"], facts["xfail"], ", ".join(facts["findings"]) or "none", facts["xpass"]))
        red = self.red()
        if red:
            raise SystemExit("FAILED: %d red check%s, first: %s %s" % (len(red), "" if len(red) == 1 else "s",
                                                                    red[0][0], red[0][1]))
        return facts


def finding_ids(audit_path=None):
    """Every finding id in docs/kyoushvi/AUDIT-10.json (used to validate the registry)."""
    path = Path(audit_path) if audit_path else Path(__file__).resolve().parents[3] / "docs" / "kyoushvi" / \
        "AUDIT-10.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {finding["id"] for dim in data.get("dims", []) for finding in dim.get("findings", [])}


def scope_of(path):
    """The scope name of a test file: its file name."""
    return os.path.basename(str(path))
