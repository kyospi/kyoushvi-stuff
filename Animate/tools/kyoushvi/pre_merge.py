#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Merge gate: a branch from a worktree reaches the main checkout only when run_all is green there (P0-03).

    python tools/kyoushvi/pre_merge.py lane/g-spring                     # check only
    python tools/kyoushvi/pre_merge.py lane/g-spring --merge             # check, then fast-forward
    python tools/kyoushvi/pre_merge.py lane/g-spring --skip-harness --jobs 1 --merge

1. Finds the branch's worktree (``git worktree list``), or uses --worktree.
2. Refuses a worktree with uncommitted changes: they would be tested but not merged.
3. Runs run_all.py inside that worktree (its own copy when it has one), so the tests import the worktree's code.
4. Accepts the run only when its summary is green, not interrupted, and stamped with the worktree's HEAD.
5. With --merge: ``git merge --ff-only <branch>`` in this checkout (clean tree required). Never pushes.

Exit code 0 green (and merged when asked), 1 red or refused, 2 bad arguments.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def git(root, *args):
    done = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), (done.stderr or done.stdout).strip()))
    return done.stdout.strip()


def worktree_of(branch, root=ROOT):
    """The folder where `branch` is checked out, or None."""
    current = {}
    for line in git(root, "worktree", "list", "--porcelain").splitlines() + [""]:
        if not line:
            if current.get("branch") in ("refs/heads/" + branch, branch):
                return Path(current["worktree"])
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value
    return None


def gate(worktree, run_all_args):
    """(green, why, summary dict or None) for the checkout in `worktree`."""
    dirty = git(worktree, "status", "--porcelain")
    if dirty:
        return False, "the worktree has uncommitted changes (they would be tested but not merged):\n" + dirty, None
    head = git(worktree, "rev-parse", "HEAD")
    runner = worktree / "tools" / "kyoushvi" / "run_all.py"
    if not runner.is_file():
        runner = ROOT / "tools" / "kyoushvi" / "run_all.py"   # a branch made before run_all existed
    with tempfile.TemporaryDirectory(prefix="animate_gate_") as folder:
        summary_path = Path(folder) / "summary.json"
        command = [sys.executable, str(runner), "--root", str(worktree), "--summary", str(summary_path)]
        code = subprocess.run(command + list(run_all_args), cwd=str(worktree), check=False).returncode
        if not summary_path.is_file():
            return False, "run_all wrote no summary (exit code %s)" % code, None
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("interrupted"):
        return False, "the run was interrupted", summary
    if summary.get("git", {}).get("head") != head:
        return False, "the summary is for %s, not the worktree's HEAD %s" % (summary.get("git", {}).get("head"),
                                                                           head), summary
    if code != 0 or summary.get("exit_code") != 0:
        return False, "red: " + ", ".join(summary.get("red") or ["exit code %s" % code]), summary
    return True, "green at %s (%s)" % (head[:7], ", ".join("%d %s" % (count, status) for status, count in
                                                         summary.get("totals", {}).items() if count)), summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the full gate in a branch's worktree, then fast-forward.")
    parser.add_argument("branch", help="branch to merge, checked out in a worktree")
    parser.add_argument("--worktree", default=None, help="the worktree folder (default: found from git)")
    parser.add_argument("--merge", action="store_true", help="fast-forward this checkout when the gate is green")
    parser.add_argument("--tier", choices=("fast", "full"), default="fast")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--skip-harness", action="store_true")
    parser.add_argument("--require-lint", action="store_true", help="a missing ruff makes the gate red")
    options = parser.parse_args(argv)
    try:
        worktree = Path(options.worktree) if options.worktree else worktree_of(options.branch)
    except RuntimeError as error:
        print("pre_merge: %s" % error, file=sys.stderr)
        return 2
    if worktree is None or not worktree.is_dir():
        print("pre_merge: %s is not checked out in any worktree" % options.branch, file=sys.stderr)
        return 2
    if worktree.resolve() == ROOT.resolve():
        print("pre_merge: %s is this checkout; the gate checks another worktree" % options.branch, file=sys.stderr)
        return 2
    args = ["--tier", options.tier, "--jobs", str(options.jobs)]
    if options.skip_harness:
        args.append("--skip-harness")
    if options.require_lint:
        args.append("--require-lint")
    try:
        green, why, _summary = gate(worktree, args)
    except (RuntimeError, OSError, ValueError) as error:
        print("pre_merge: the gate could not run: %s" % error, file=sys.stderr)
        return 1
    print("pre_merge: %s: %s" % (options.branch, why), flush=True)
    if not green:
        return 1
    if not options.merge:
        return 0
    try:
        if git(ROOT, "status", "--porcelain", "--untracked-files=no"):
            print("pre_merge: this checkout has uncommitted changes; commit or stash them first", file=sys.stderr)
            return 1
        print(git(ROOT, "merge", "--ff-only", options.branch), flush=True)
    except RuntimeError as error:
        print("pre_merge: not merged: %s" % error, file=sys.stderr)
        return 1
    print("pre_merge: %s fast-forwarded into %s" % (options.branch, git(ROOT, "rev-parse", "--abbrev-ref", "HEAD")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
