#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""One command for every fork test: lint, unit tests and headless Blender scripts (ROADMAP-10 P0-03).

    python tools/kyoushvi/run_all.py --tier fast --skip-harness      # synthetic run, a few minutes
    python tools/kyoushvi/run_all.py --only "f2_*" --only ruff       # some of it
    python tools/kyoushvi/run_all.py --list                          # what would run, and why not

What runs (all found on disk, nothing to register):
- ``ruff``: ruff check on setup_wizard/kyoushvi, tests/kyoushvi and tools/kyoushvi (config: pyproject.toml).
  Without ruff on the machine the step is "skipped" with a warning and only a syntax check runs;
  --require-lint turns that into a failure.
- every ``tests/kyoushvi/*.py`` that uses unittest, with this Python (the numpy ones restart themselves in
  Blender's Python).
- every ``tests/kyoushvi/*_blender.py`` in ``blender --background --factory-startup``, at most --jobs at a time,
  each with a timeout. Scripts that load real characters (they read E:/Keshii/Dev/test-runs) or render run
  one at a time after the others, because the laptop has one 4 GB GPU.

A test passes when its process exits 0 within the timeout, prints at least one ``PASS`` line (Blender) or runs
at least one test (unittest), and prints no ``FAIL`` line. A Blender script must also not have loaded the add-on
from another git checkout (checked by _blender_boot.py), so a worktree never tests the main checkout by accident;
a temporary copy or an unzipped release is fine.

Expected red (P0-09): a check listed in tools/kyoushvi/qa/expected_red.json prints ``XFAIL <name> [FINDING]``
while it still fails. Those are reported apart (per item and in the summary's ``expected_red``) and do not make
the run red. One that passes prints ``XPASS``: that is red until its registry entry is removed, so a fix cannot
quietly regress later.

--skip-harness sets every ``R<n>_SKIP_HARNESS`` flag to 1 (the scripts then use synthetic rigs only) and skips
tests that need the harness's real characters or reports. --tier full also runs those and the variants
(f0_1 against the junction install) and gives each process more time.

Exit code: 0 green, 1 red (a check failed, a process crashed or timed out), 2 the run could not start.
Summary: tools/kyoushvi/out/summary.json (latest) and tools/kyoushvi/out/runs/<stamp>/ with every log.
Spec: docs/kyoushvi/specs/P0-03.md.
"""
import argparse
import concurrent.futures
import datetime
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parents[1]
DEFAULT_BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
BOOT = HERE / "_blender_boot.py"
LINT_PATHS = ("setup_wizard/kyoushvi", "tests/kyoushvi", "tools/kyoushvi")
TIMEOUTS = {"fast": 900.0, "full": 3600.0, "windowed": 1800.0, "bench": 3600.0}  # s/process; --timeout overrides
TIERS = ("fast", "full", "windowed", "bench")
# Harness flags known today; any other R<n>_SKIP_HARNESS a script reads is found in its source.
SKIP_FLAGS = ("R2_SKIP_HARNESS", "R4_SKIP_HARNESS", "R5_SKIP_HARNESS")
# Extra runs of a script with arguments, in the full tier only: name -> [(suffix, args, reason)].
VARIANTS = {
    "f0_1_fork_safety_blender.py": [("installed", ["--installed"],
                                     "the add-on as Blender loads it from the junction install")],
    "p0_invariants_blender.py": [("all-variants", ["--variant-fps", "24,30,60"],
                                  "Clear after save/reload and after disable/enable at 24, 30 and 60 fps")],
}
PASS, FAIL, TIMEOUT, SKIPPED, ERROR = "pass", "fail", "timeout", "skipped", "error"
RED = (FAIL, TIMEOUT, ERROR)

_CHECK = re.compile(r"^(PASS|FAIL)\b[ \t:\-]*(.*)$")
# A Blender test that prints "SKIP <what>" did not check that part (no harness, a rig without the bone it needs):
# counted and shown in the summary, never red (merged review 26 Nov 2026: a silent skip looked like a pass).
_SKIP = re.compile(r"^SKIP\b[ \t:\-]*(.*)$")
SKIP_LINES_KEPT = 25
_EXPECTED = re.compile(r"^(XFAIL|XPASS)\b[ \t:\-]*(.*?)(?: \[([A-Z]+-V?\d+)\])?(?: - .*)?$")
REGISTRY = "tools/kyoushvi/qa/expected_red.json"
_UNIT_LINE = re.compile(r" \.\.\. (ok|skipped\b.*|FAIL|ERROR|expected failure|unexpected success)$")
_RAN = re.compile(r"^Ran (\d+) tests? in ")
_UNIT_RESULT = re.compile(r"^(OK|FAILED)\b(?: \((.*)\))?\s*$")
_ORIGIN = re.compile(r"^RUN_ALL origin: (.*)$")
_BLENDER_VERSION = re.compile(r"^Blender (\d+\.\d+(?:\.\d+)?)")
_TRACEBACK = "Traceback (most recent call last)"
_TRUNCATED = "... truncated"


# ---------------------------------------------------------------- what to run
class Item:
    """One process to run (or one step that is skipped, with the reason)."""

    def __init__(self, name, kind, path=None, args=(), heavy=False, harness="", skip_flags=(), reason=""):
        self.name = name            # unique: the file name, plus "[variant]"
        self.kind = kind            # "lint", "unit" or "blender"
        self.path = path
        self.args = list(args)
        self.heavy = heavy          # runs alone: real characters or rendering
        self.harness = harness      # "" none, "optional" (skippable by flag) or "required"
        self.skip_flags = tuple(skip_flags)
        self.reason = reason        # why it is skipped, or what a variant tests
        self.skip = ""

    def describe(self):
        tags = [self.kind]
        if self.heavy:
            tags.append("serial")
        if self.harness:
            tags.append("harness:" + self.harness)
        return "%-44s %s%s" % (self.name, ",".join(tags), ("  - " + self.skip) if self.skip else "")


def _source(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        return "# unreadable: %s" % error


def classify(path, source):
    """(kind, harness, skip_flags, heavy) of a test file from its name and source; kind None = not a test."""
    name = path.name
    flags = tuple(sorted(set(re.findall(r"\b(R\d+_SKIP_HARNESS)\b", source))))
    uses_harness = "test-runs" in source or "KYOUSHVI_TEST_RUNS" in source
    harness = "optional" if flags else ("required" if uses_harness else "")
    if name.endswith("_blender.py"):
        renders = "render.render(" in source or "write_still" in source
        return "blender", harness, flags, bool(harness) or renders
    if re.search(r"^\s*(?:import\s+[\w\s,.]*\bunittest\b|from\s+unittest\b)", source, re.M) and (
            "unittest.main" in source or "TestCase" in source):
        return "unit", harness, flags, False
    return None, "", (), False


def discover(root, tier="fast", skip_harness=False, only=(), lint=True):
    """Every Item for this run, skipped ones included (they carry .skip)."""
    items = []
    if tier == "bench":
        items.append(Item("p0_08_bench", "bench", root / "tools" / "kyoushvi" / "bench" / "runner.py",
                          args=["--synthetic", "--quick"] if skip_harness else [], heavy=True,
                          harness="optional" if skip_harness else "required"))
        if only:
            for item in items:
                if not item.skip and not _matches(item, only):
                    item.skip = "not selected by --only"
        return items
    if tier == "windowed":
        items.append(Item("p0_06_windowed", "windowed", root / "tools" / "kyoushvi" / "windowed" / "runner.py",
                          args=["--synthetic"] if skip_harness else [], heavy=True,
                          harness="optional" if skip_harness else "required"))
        for path in sorted((root / "tests" / "kyoushvi").glob("*_windowed.py")):
            source = _source(path)
            uses_harness = "test-runs" in source or "KYOUSHVI_TEST_RUNS" in source
            item = Item(path.name, "windowed", path, heavy=True, harness="required" if uses_harness else "")
            if uses_harness and skip_harness:
                item.skip = "needs real harness characters (--skip-harness)"
            items.append(item)
        if only:
            for item in items:
                if not item.skip and not _matches(item, only):
                    item.skip = "not selected by --only"
        return items
    if lint:
        items.append(Item("ruff", "lint"))
    tests = sorted((root / "tests" / "kyoushvi").glob("*.py"))
    for path in tests:
        source = _source(path)
        kind, harness, flags, heavy = classify(path, source)
        if kind is None:
            continue
        item = Item(path.name, kind, path, heavy=heavy and not (skip_harness and harness == "optional" and
                                                                  not _renders(source)),
                    harness=harness, skip_flags=flags)
        if harness == "required" and skip_harness:
            item.skip = "needs the harness's real characters or reports (--skip-harness)"
        elif harness == "required" and tier == "fast" and kind == "blender":
            item.skip = "real characters only: --tier full"
        items.append(item)
        for suffix, args, reason in VARIANTS.get(path.name, ()):
            variant = Item("%s[%s]" % (path.name, suffix), kind, path, args=args, heavy=True, harness=harness,
                           skip_flags=flags, reason=reason)
            if tier != "full":
                variant.skip = "variant (%s): --tier full" % reason
            items.append(variant)
    if only:
        for item in items:
            if not item.skip and not _matches(item, only):
                item.skip = "not selected by --only"
    return items


def _renders(source):
    return "render.render(" in source or "write_still" in source


def _matches(item, patterns):
    base = item.name.split("[")[0]
    stem = base[:-3] if base.endswith(".py") else base
    return any(fnmatch.fnmatch(name, pattern) for pattern in patterns for name in (item.name, base, stem))


# ---------------------------------------------------------------- reading a log
def parse_output(text):
    """Facts from a process's output: checks, unittest result, add-on origin, Blender version, tracebacks."""
    facts = {"passed": 0, "failed": 0, "failed_checks": [], "ran": None, "unit": None, "unit_detail": "",
             "skipped_tests": 0, "unit_ok": 0, "origin": None, "blender": None, "tracebacks": 0, "last_error": "",
             "xfail": [], "xpass": [], "skip_lines": 0, "skips": []}
    # Blender cuts a long error line with "... truncated" and no line break, so the script's next PASS/FAIL line
    # lands behind it: read what follows the marker as a line of its own.
    lines = [part for raw in text.splitlines() for part in raw.split(_TRUNCATED)]
    for raw in lines:
        line = raw.rstrip()
        match = _UNIT_LINE.search(line)
        if match:   # unittest -v: "test_x (module.Class.test_x) ... ok"
            facts["unit_ok"] += match.group(1) in ("ok", "expected failure")
            continue
        match = _EXPECTED.match(line)
        if match:   # expected red (qa/expected_red.py): [name, finding]
            facts["xfail" if match.group(1) == "XFAIL" else "xpass"].append([match.group(2)[:240],
                                                                             match.group(3) or ""])
            continue
        match = _CHECK.match(line)
        if match:
            if match.group(1) == "PASS":
                facts["passed"] += 1
            else:
                facts["failed"] += 1
                if len(facts["failed_checks"]) < 25:
                    facts["failed_checks"].append(match.group(2)[:240])
            continue
        match = _SKIP.match(line)
        if match:
            facts["skip_lines"] += 1
            if len(facts["skips"]) < SKIP_LINES_KEPT:
                facts["skips"].append(match.group(1)[:240])
            continue
        match = _RAN.match(line)
        if match:
            facts["ran"] = int(match.group(1))
            continue
        match = _UNIT_RESULT.match(line)
        if match and facts["ran"] is not None:
            facts["unit"], facts["unit_detail"] = match.group(1), match.group(2) or ""
            skipped = re.search(r"skipped=(\d+)", facts["unit_detail"])
            facts["skipped_tests"] = int(skipped.group(1)) if skipped else 0
            continue
        match = _ORIGIN.match(line)
        if match:
            facts["origin"] = match.group(1).strip()
            continue
        match = _BLENDER_VERSION.match(line)
        if match and facts["blender"] is None:
            facts["blender"] = match.group(1)
            continue
        if _TRACEBACK in line:
            facts["tracebacks"] += 1
        elif facts["tracebacks"] and re.match(r"^\w*(Error|Exception|Exit)\b.*", line):
            facts["last_error"] = line[:240]
    return facts


def _inside(path, root):
    try:
        Path(os.path.realpath(path)).relative_to(Path(os.path.realpath(root)))
    except ValueError:
        return False
    return True


def checkout_of(path):
    """The git checkout (folder with .git) that holds `path`, or None (a temporary copy, an unzipped release)."""
    folder = Path(os.path.realpath(path))
    for candidate in [folder] + list(folder.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def verdict(kind, exit_code, timed_out, facts, root=None):
    """(status, reason) of a finished process. Pure: the rules of a green test in one place."""
    if timed_out:
        return TIMEOUT, "still running at the timeout; the process was stopped"
    origin = facts.get("origin")
    # Loading a copy on purpose (an unzipped release, a temporary folder) is fine; loading another checkout's
    # code (the junction install, the main checkout from a worktree) means this checkout was not tested.
    if (kind in ("blender", "windowed", "bench") and root is not None and origin and origin != "none"
            and os.path.exists(origin) and not _inside(origin, root) and checkout_of(origin) is not None):
        return FAIL, "the add-on was loaded from %s, another checkout, not this one" % origin
    xpass = facts.get("xpass") or []
    if xpass:
        return FAIL, "%d expected-red check%s pass%s now: remove %s from %s (first: %s [%s])" % (
            len(xpass), "" if len(xpass) == 1 else "s", "es" if len(xpass) == 1 else "",
            "its entry" if len(xpass) == 1 else "their entries", REGISTRY, xpass[0][0], xpass[0][1])
    if exit_code != 0:
        detail = facts["failed_checks"][0] if facts["failed_checks"] else facts.get("last_error") or ""
        return FAIL, "exit code %s%s" % (exit_code, (": " + detail) if detail else "")
    if facts["failed"]:
        return FAIL, "%d failed check%s: %s" % (facts["failed"], "" if facts["failed"] == 1 else "s",
                                               facts["failed_checks"][0])
    if kind == "unit":
        if facts["unit"] == "FAILED":
            return FAIL, "unittest: " + (facts["unit_detail"] or "FAILED")
        if not facts["ran"]:
            return FAIL, "unittest ran no tests"
        if facts["unit"] != "OK":
            return FAIL, "unittest printed no result line"
        if not facts["unit_ok"]:
            return SKIPPED, "every test skipped itself (%s)" % facts["unit_detail"]
        xfail = facts.get("xfail") or []
        return PASS, "%d passed%s%s" % (facts["unit_ok"], (" (%s)" % facts["unit_detail"]) if facts["unit_detail"]
                                        else "", ", %d expected red checks" % len(xfail) if xfail else "")
    skips = facts.get("skip_lines", 0)
    if kind in ("blender", "windowed", "bench") and not facts["passed"]:
        if skips:   # like a unittest file whose tests all skipped themselves: shown, not green and not red
            return SKIPPED, "every check skipped itself (%d SKIP line%s, first: %s)" % (
                skips, "" if skips == 1 else "s", (facts.get("skips") or ["?"])[0])
        return FAIL, "the script printed no PASS line: nothing was checked"
    skipped = ", %d SKIP line%s" % (skips, "" if skips == 1 else "s") if skips else ""
    xfail = facts.get("xfail") or []
    if xfail:
        findings = sorted({finding for _name, finding in xfail if finding})
        return PASS, "%d checks, %d expected red (%s)%s" % (facts["passed"], len(xfail), ", ".join(findings) or "?",
                                                            skipped)
    return PASS, "%d checks%s" % (facts["passed"], skipped)


# ---------------------------------------------------------------- running a process
def _kill_tree(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()


def run_process(command, log_path, env, cwd, timeout, running=None):
    """Run `command` with its output in `log_path`. Returns (exit code or None, timed out, seconds).

    `running` (a set) holds the process while it runs, so an interrupted run can stop it.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    options = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    with open(log_path, "wb") as log:
        log.write(("$ %s\n" % subprocess.list2cmdline([str(part) for part in command])).encode("utf-8"))
        log.flush()
        process = subprocess.Popen([str(part) for part in command], cwd=str(cwd), env=env, stdout=log,
                                   stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **options)
        if running is not None:
            running.add(process)
        try:
            code = process.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            _kill_tree(process)
            code, timed_out = process.returncode, True
        finally:
            if running is not None:
                running.discard(process)
    return code, timed_out, time.monotonic() - started


def _command_for(program):
    """A program path as a command list; a .py file runs with this Python (used by the runner's own tests)."""
    return [sys.executable, program] if str(program).endswith(".py") else [program]


def _probe(command):
    """'' when `command --version` answers as ruff, else why not."""
    try:
        probe = subprocess.run(command + ["--version"], capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return "%s: %s" % (command[0], error)
    if probe.returncode == 0 and "ruff" in (probe.stdout + probe.stderr).lower():
        return ""
    return "%s: exit code %s" % (" ".join(command), probe.returncode)


def find_ruff(explicit=None):
    """(ruff command as a list or None, [why each candidate was not used]). Never downloads anything."""
    candidates = []
    if explicit:
        candidates.append(_command_for(explicit))
    if os.environ.get("RUFF"):
        candidates.append(_command_for(os.environ["RUFF"]))
    found = shutil.which("ruff")
    if found:
        candidates.append([found])
    if importlib.util.find_spec("ruff") is not None:
        candidates.append([sys.executable, "-m", "ruff"])
    uv = shutil.which("uv")
    if uv:
        candidates.append([uv, "tool", "run", "--offline", "ruff"])   # only a copy already in uv's cache
    notes = []
    for command in candidates:
        problem = _probe(command)
        if not problem:
            return command, notes
        notes.append(problem)
    return None, notes


def syntax_errors(root):
    """Files in the lint scope this Python cannot compile: [(path, message)]."""
    errors = []
    for folder in LINT_PATHS:
        if not (root / folder).is_dir():
            continue
        for path in sorted((root / folder).rglob("*.py")):
            if "out" in path.relative_to(root).parts:
                continue
            try:
                compile(path.read_bytes(), str(path), "exec", dont_inherit=True)
            except SyntaxError as error:
                errors.append((str(path.relative_to(root)), "line %s: %s" % (error.lineno, error.msg)))
    return errors


class Runner:
    def __init__(self, root, options, run_dir):
        self.root = root
        self.options = options
        self.run_dir = run_dir
        self.timeout = options.timeout or TIMEOUTS[options.tier]
        self.blender = options.blender or os.environ.get("BLENDER") or DEFAULT_BLENDER
        self.results = []
        self.lock = threading.Lock()
        self.done = 0
        self.total = 0
        self.warnings = []
        self.running = set()      # processes running now
        self.stopping = False     # Ctrl+C: start nothing new

    # ---- environment of one process
    def env_for(self, item):
        env = dict(os.environ)
        stem = re.sub(r"[^\w.-]+", "_", item.name)
        config = self.run_dir / "config" / stem
        config.mkdir(parents=True, exist_ok=True)
        env["ANIMATE_CONFIG_DIR"] = str(config)   # libraries, logs, reports: never the user's own
        env["ANIMATE_RUN_ALL"] = "1"
        env["ANIMATE_TIER"] = self.options.tier   # a wall-clock budget is enforced in the full tier only
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        # --skip-harness is the only switch: a flag left in the shell must not quietly skip real characters
        for flag in [name for name in env if re.fullmatch(r"R\d+_SKIP_HARNESS", name)]:
            del env[flag]
        if self.options.skip_harness:
            for flag in set(SKIP_FLAGS) | set(item.skip_flags):
                env[flag] = "1"
        if item.kind == "blender":
            env["ANIMATE_RUN_TEST"] = str(item.path)
            env["ANIMATE_RUN_ROOT"] = str(self.root)
        return env

    def log_path(self, item):
        return self.run_dir / "logs" / (re.sub(r"[^\w.-]+", "_", item.name) + ".log")

    # ---- the steps
    def run_lint(self, item):
        started = time.monotonic()
        log_path = self.log_path(item)
        ruff, tried = find_ruff(self.options.ruff)
        if ruff is None:
            problems = syntax_errors(self.root)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            lines = ["ruff is not installed: only a syntax check ran (install it with: uv tool install ruff)"]
            lines += ["tried %s" % note for note in tried]
            lines += ["FAIL syntax %s: %s" % problem for problem in problems]
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.warnings.append("ruff is not installed, the lint step only checked syntax: uv tool install ruff")
            if problems:
                status, reason = FAIL, "%d file%s with a syntax error" % (len(problems), "" if len(problems) == 1
                                                                         else "s")
            elif self.options.require_lint:
                status, reason = FAIL, "ruff is not installed and --require-lint was given"
            else:
                status, reason = SKIPPED, "ruff is not installed (syntax check passed): uv tool install ruff"
            return self.finish(item, status, reason, None, time.monotonic() - started, {"failed_checks": [
                "%s: %s" % problem for problem in problems]}, log_path)
        command = ruff + ["check", "--no-cache", "--output-format", "concise"] + list(LINT_PATHS)
        code, timed_out, seconds = run_process(command, log_path, self.env_for(item), self.root, 600, self.running)
        text = log_path.read_text(encoding="utf-8", errors="replace")
        problems = [line for line in text.splitlines()[1:] if re.match(r"^\S.*:\d+:\d+: \w+", line)]
        facts = {"failed_checks": problems[:25]}
        if timed_out:
            status, reason = TIMEOUT, "ruff did not finish"
        elif code == 0:
            status, reason = PASS, "no findings"
        elif code == 1:
            status, reason = FAIL, "%d finding%s" % (len(problems), "" if len(problems) == 1 else "s")
        else:
            status, reason = ERROR, "ruff stopped with exit code %s (configuration?)" % code
        return self.finish(item, status, reason, code, seconds, facts, log_path)

    def run_test(self, item):
        if self.stopping:
            item.skip = "the run was interrupted"
            return self.skipped(item)
        if item.kind == "unit":
            command = [sys.executable, "-m", "unittest", "-v", str(item.path)]
        elif item.kind == "bench":
            runner_script = self.root / "tools" / "kyoushvi" / "bench" / "runner.py"
            out_sub = self.run_dir / "bench" / re.sub(r"[^\w.-]+", "_", item.name)
            command = [sys.executable, str(runner_script), "--root", str(self.root),
                       "--blender", str(self.blender), "--out", str(out_sub), "--timeout", str(self.timeout)]
            command += item.args
        elif item.kind == "windowed":
            runner_script = self.root / "tools" / "kyoushvi" / "windowed" / "runner.py"
            out_sub = self.run_dir / "windowed" / re.sub(r"[^\w.-]+", "_", item.name)
            command = [sys.executable, str(runner_script), "--root", str(self.root),
                       "--blender", str(self.blender), "--out", str(out_sub), "--timeout", str(self.timeout)]
            if item.path != runner_script:
                command += ["--script", str(item.path)]
            command += item.args
        else:
            command = _command_for(self.blender) + ["--background", "--factory-startup", "--python-exit-code", "1",
                                                    "--python", str(BOOT)]
            if item.args:
                command += ["--"] + item.args
        log_path = self.log_path(item)
        code, timed_out, seconds = run_process(command, log_path, self.env_for(item), self.root, self.timeout,
                                               self.running)
        if self.stopping:
            item.skip = "the run was interrupted while it ran"
            return self.skipped(item)
        facts = parse_output(log_path.read_text(encoding="utf-8", errors="replace"))
        status, reason = verdict(item.kind, code, timed_out, facts, self.root)
        return self.finish(item, status, reason, code, seconds, facts, log_path)

    def finish(self, item, status, reason, code, seconds, facts, log_path):
        result = {
            "name": item.name, "kind": item.kind, "status": status, "reason": reason, "exit_code": code,
            "seconds": round(seconds, 2), "serial": item.heavy, "harness": item.harness,
            "checks": {"passed": facts.get("passed", 0), "failed": facts.get("failed", 0)},
            "failed_checks": facts.get("failed_checks", []),
            "log": str(log_path) if log_path else None,
        }
        if facts.get("origin"):
            result["addon_origin"] = facts["origin"]
        if facts.get("blender"):
            result["blender"] = facts["blender"]
        if facts.get("ran") is not None:
            result["tests"] = {"ran": facts["ran"], "passed": facts.get("unit_ok", 0),
                               "skipped": facts.get("skipped_tests", 0)}
        if facts.get("skip_lines"):
            result["skip_lines"] = {"count": facts["skip_lines"], "lines": facts.get("skips", [])}
        if facts.get("xfail") or facts.get("xpass"):
            result["expected_red"] = [{"check": name, "finding": finding} for name, finding in facts.get("xfail", [])]
            result["now_green"] = [{"check": name, "finding": finding} for name, finding in facts.get("xpass", [])]
        with self.lock:
            self.results.append(result)
            self.done += 1
            self._print(result)
        return result

    def skipped(self, item):
        result = {"name": item.name, "kind": item.kind, "status": SKIPPED, "reason": item.skip, "exit_code": None,
                  "seconds": 0.0, "serial": item.heavy, "harness": item.harness, "checks": {"passed": 0, "failed": 0},
                  "failed_checks": [], "log": None}
        with self.lock:
            self.results.append(result)
        return result

    def stop(self):
        """Ctrl+C: start nothing new and stop every process still running."""
        self.stopping = True
        for process in list(self.running):
            _kill_tree(process)

    def _print(self, result):
        width = len(str(self.total))
        print("[%*d/%d] %-7s %-44s %7.1f s  %s" % (width, self.done, self.total, result["status"].upper(),
                                                    result["name"], result["seconds"], result["reason"]), flush=True)
        if result["status"] in RED:
            for check in result["failed_checks"][:5]:
                print("            - %s" % check, flush=True)
            if result["log"]:
                print("            log: %s" % result["log"], flush=True)
        for line in (result.get("skip_lines") or {}).get("lines", [])[:5]:
            print("            SKIP %s" % line, flush=True)

    # ---- the whole run
    def run(self, items):
        runnable = [item for item in items if not item.skip]
        for item in items:
            if item.skip:
                self.skipped(item)
        self.total = len(runnable)
        lint = [item for item in runnable if item.kind == "lint"]
        units = [item for item in runnable if item.kind == "unit"]
        light = [item for item in runnable if item.kind == "blender" and not item.heavy]
        heavy = [item for item in runnable if item.kind in ("blender", "windowed", "bench") and item.heavy]
        try:
            for item in lint:
                self.run_lint(item)
            jobs = max(1, self.options.jobs)
            for group in (units, light):
                if not group:
                    continue
                with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
                    futures = [pool.submit(self.run_test, item) for item in group]
                    try:
                        for future in concurrent.futures.as_completed(futures):
                            future.result()
                    except KeyboardInterrupt:
                        pool.shutdown(wait=False, cancel_futures=True)
                        self.stop()
                        raise
            for item in heavy:   # real characters and renders: one at a time, nothing else running
                self.run_test(item)
        except KeyboardInterrupt:
            self.stop()
            raise


# ---------------------------------------------------------------- git stamp
def git_stamp(root):
    def git(*args):
        try:
            done = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True,
                                  timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    head = git("rev-parse", "HEAD")
    if head is None:
        return {"head": None, "short": None, "branch": None, "dirty": None}
    status = git("status", "--porcelain", "--untracked-files=no", "--", "setup_wizard", "tests", "tools")
    return {"head": head, "short": head[:7], "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "dirty": [line[3:] for line in (status or "").splitlines()]}


# ---------------------------------------------------------------- command line
def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run every Animate fork test and give one exit code.")
    parser.add_argument("--tier", choices=TIERS, default="fast",
                        help="fast: synthetic and harness-optional tests; full: also real-character-only tests, "
                             "variants and longer timeouts")
    parser.add_argument("--jobs", type=int, default=2, help="Blender processes at once (default 2)")
    parser.add_argument("--only", action="append", default=[], metavar="GLOB",
                        help="run only items whose file name or stem matches (repeatable; 'ruff' is the lint step)")
    parser.add_argument("--skip-harness", action="store_true",
                        help="set R2/R4/R5_SKIP_HARNESS=1 and skip tests that need real characters")
    parser.add_argument("--timeout", type=float, default=None, help="seconds per process (default by tier)")
    parser.add_argument("--blender", default=None, help="Blender executable (default: $BLENDER or Blender 5.2)")
    parser.add_argument("--ruff", default=None, help="ruff executable (default: found on PATH, never downloaded)")
    parser.add_argument("--no-lint", action="store_true", help="skip the ruff step")
    parser.add_argument("--require-lint", action="store_true", help="a missing ruff makes the run red")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="checkout to test (default: this one)")
    parser.add_argument("--out", default=None, help="output folder (default: tools/kyoushvi/out of --root)")
    parser.add_argument("--summary", default=None, help="also write the JSON summary to this file")
    parser.add_argument("--list", action="store_true", help="print what would run and exit")
    return parser.parse_args(argv)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")   # a check name the console cannot show must not stop the run
    options = parse_args(argv)
    root = Path(options.root).resolve()
    if not (root / "tests" / "kyoushvi").is_dir():
        print("run_all: %s has no tests/kyoushvi folder" % root, file=sys.stderr)
        return 2
    items = discover(root, options.tier, options.skip_harness, options.only, lint=not options.no_lint)
    if options.list:
        for item in items:
            print(item.describe())
        return 0
    needs_blender = any(item.kind in ("blender", "windowed", "bench") and not item.skip for item in items)
    blender = options.blender or os.environ.get("BLENDER") or DEFAULT_BLENDER
    if needs_blender and not Path(blender).is_file():
        print("run_all: Blender not found at %s (use --blender or $BLENDER)" % blender, file=sys.stderr)
        return 2
    out = Path(options.out).resolve() if options.out else root / "tools" / "kyoushvi" / "out"
    started = datetime.datetime.now().astimezone()
    run_dir = out / "runs" / started.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    stamp = git_stamp(root)
    print("run_all: %s @ %s%s, tier %s, %d job%s%s" % (
        root, stamp["short"] or "no git", " (uncommitted changes)" if stamp["dirty"] else "", options.tier,
        options.jobs, "" if options.jobs == 1 else "s", ", harness skipped" if options.skip_harness else ""),
        flush=True)
    runner = Runner(root, options, run_dir)
    clock = time.monotonic()
    interrupted = False
    try:
        runner.run(items)
    except KeyboardInterrupt:
        interrupted = True
        print("run_all: interrupted, running processes stopped", flush=True)
    order = {item.name: index for index, item in enumerate(items)}
    results = sorted(runner.results, key=lambda result: order.get(result["name"], len(order)))
    seen = {result["name"] for result in results}
    for item in items:   # interrupted before they started
        if item.name not in seen:
            item.skip = item.skip or "the run was interrupted"
            results.append(runner.skipped(item))
    totals = {status: sum(1 for result in results if result["status"] == status)
              for status in (PASS, FAIL, TIMEOUT, ERROR, SKIPPED)}
    expected = [dict(entry, item=result["name"]) for result in results for entry in result.get("expected_red", [])]
    now_green = [dict(entry, item=result["name"]) for result in results for entry in result.get("now_green", [])]
    totals["expected_red"] = len(expected)
    skipping = [result for result in results if result.get("skip_lines")]
    totals["skip_lines"] = sum(result["skip_lines"]["count"] for result in skipping)
    findings = {}
    for entry in expected:
        findings[entry["finding"] or "?"] = findings.get(entry["finding"] or "?", 0) + 1
    red = [result["name"] for result in results if result["status"] in RED]
    code = 2 if interrupted else (1 if red else 0)
    versions = sorted({result["blender"] for result in results if result.get("blender")})
    summary = {
        "schema": 1,
        "started": started.isoformat(timespec="seconds"),
        "finished": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "seconds": round(time.monotonic() - clock, 1),
        "root": str(root),
        "git": stamp,
        "options": {"tier": options.tier, "jobs": options.jobs, "skip_harness": options.skip_harness,
                    "only": options.only, "timeout": runner.timeout, "lint": not options.no_lint},
        "blender": {"path": blender if needs_blender else None, "versions": versions},
        "python": sys.version.split()[0],
        "totals": totals,
        "red": red,
        "expected_red": {"registry": REGISTRY, "checks": len(expected), "findings": dict(sorted(findings.items())),
                         "items": expected, "now_green": now_green},
        "interrupted": interrupted,
        "warnings": runner.warnings,
        "exit_code": code,
        "items": results,
    }
    text = json.dumps(summary, indent=1, ensure_ascii=False)
    (run_dir / "summary.json").write_text(text, encoding="utf-8")
    (out / "summary.json").write_text(text, encoding="utf-8")
    if options.summary:
        Path(options.summary).write_text(text, encoding="utf-8")
    verdict_text = "INTERRUPTED" if interrupted else ("RED" if red else "GREEN")
    print("run_all: %s in %.0f s: %d passed, %d failed, %d timed out, %d errors, %d skipped. Summary: %s" % (
        verdict_text, summary["seconds"], totals[PASS], totals[FAIL], totals[TIMEOUT], totals[ERROR],
        totals[SKIPPED], out / "summary.json"), flush=True)
    if expected:
        print("run_all: expected red (known, not counted): %d checks in %d findings: %s" % (
            len(expected), len(findings), ", ".join("%s x%d" % item for item in sorted(findings.items()))),
            flush=True)
    if now_green:
        print("run_all: expected red but passing now (remove from %s): %s" % (
            REGISTRY, "; ".join("%s [%s]" % (e["check"], e["finding"]) for e in now_green[:5])), flush=True)
    if skipping:
        print("run_all: SKIP lines (parts not checked, not red): %d in %d test%s: %s" % (
            totals["skip_lines"], len(skipping), "" if len(skipping) == 1 else "s",
            ", ".join("%s x%d" % (result["name"], result["skip_lines"]["count"]) for result in skipping)), flush=True)
    if red:
        print("run_all: red: " + ", ".join(red), flush=True)
    for warning in runner.warnings:
        print("run_all: warning: " + warning, flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
