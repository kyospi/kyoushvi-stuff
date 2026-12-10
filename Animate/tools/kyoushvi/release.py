#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Make an installable Animate zip from a commit (ROADMAP-10 P0-01).

    python tools/kyoushvi/release.py                 # HEAD -> E:/Keshii/Dev/releases/animate-0.9.0-1a2b3c4.zip
    python tools/kyoushvi/release.py --ref <commit> --out <folder>
    python tools/kyoushvi/release.py --dry-run       # print what it would write
    python tools/kyoushvi/release.py --changelog     # CHANGELOG.md from the conventional commits (E-01)
    python tools/kyoushvi/release.py --tag [--dry-run]   # local annotated tag kyoushvi-vX.Y.Z (never pushed)
    python tools/kyoushvi/release.py --verify        # zip, install in a clean temp profile, run the journey test

The zip holds exactly the committed ``setup_wizard`` folder of that commit (``git archive``: nothing uncommitted,
nothing untracked) plus a generated ``setup_wizard/_build.py`` with the version, the commit and ``git describe``.
The installed add-on reads that file, so About, the Setup Report and Copy Debug Info all show the same build id,
``<version>-<short commit>`` (setup_wizard/kyoushvi/build_info.py). Install it in Blender with Preferences >
Add-ons > Install from Disk; installing an older zip the same way rolls back.

Exit code 0 when the zip was written (or already there, identical), 1 when it failed, 2 for bad arguments.
Spec: docs/kyoushvi/specs/P0-01.md; changelog, tag and --verify: docs/kyoushvi/specs/E-01.md.
"""
import argparse
import ast
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = Path(r"E:\Keshii\Dev\releases")
PACKAGE = "setup_wizard"
TAG_PATTERN = "kyoushvi-v*"   # the fork's own tags (upstream's v3.x tags are not ours)
STATUS_CODE = re.compile(r"^ ?[MADRCUT?! ]{1,2} ")


def _build_info():
    """setup_wizard/kyoushvi/build_info.py of this checkout, loaded on its own (it needs no bpy)."""
    path = ROOT / PACKAGE / "kyoushvi" / "build_info.py"
    spec = importlib.util.spec_from_file_location("animate_build_info", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(*args, root=ROOT, binary=False):
    done = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, check=False)
    if done.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout if binary else done.stdout.decode("utf-8", "replace").strip()


def version_at(ref, root=ROOT):
    """bl_info's version in setup_wizard/__init__.py at `ref`, as "0.9.0"."""
    source = git("show", "%s:%s/__init__.py" % (ref, PACKAGE), root=root)
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "bl_info" for t in node.targets):
            return ".".join(str(part) for part in ast.literal_eval(node.value)["version"])
    raise RuntimeError("no bl_info in %s/__init__.py at %s" % (PACKAGE, ref))


def stamp_for(ref, root=ROOT):
    """The BUILD dict written into the zip's _build.py."""
    commit = git("rev-parse", "%s^{commit}" % ref, root=root)
    return {
        "version": version_at(commit, root),
        "commit": commit,
        "short": commit[:7],
        "describe": git("describe", "--tags", "--match", TAG_PATTERN, "--always", commit, root=root),
        "date": git("show", "-s", "--format=%cI", commit, root=root),
        "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }


def zip_name(stamp):
    return "animate-%s-%s.zip" % (stamp["version"], stamp["short"])


def archive_entries(ref, root=ROOT):
    """[(path, bytes, unix mode)] of setup_wizard at `ref`, from git archive (committed files only)."""
    raw = git("archive", "--format=zip", ref, PACKAGE, root=root, binary=True)
    entries = []
    with zipfile.ZipFile(io.BytesIO(raw)) as source:
        for info in source.infolist():
            if info.is_dir():
                continue
            entries.append((info.filename, source.read(info), (info.external_attr >> 16) & 0o777 or 0o644))
    return entries


def write_zip(path, entries, stamp, build_info):
    """Write the release zip: the archive entries plus setup_wizard/_build.py. Returns its sha256."""
    stamp_path = "%s/%s" % (PACKAGE, build_info.BUILD_FILE)
    if any(name == stamp_path for name, _data, _mode in entries):
        raise RuntimeError("%s is committed; it must only exist inside release zips" % stamp_path)
    when = datetime.datetime.fromisoformat(stamp["date"]).timetuple()[:6]
    temporary = path.with_suffix(".zip.part")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as target:
        for name, data, mode in entries + [(stamp_path, build_info.stamp_source(stamp).encode("utf-8"), 0o644)]:
            info = zipfile.ZipInfo(name, date_time=when)
            info.external_attr = (mode & 0o777) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, data)
    os.replace(temporary, path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def uncommitted(root=ROOT):
    """Changed or untracked files under setup_wizard that the zip will NOT contain."""
    return _porcelain_paths(git("status", "--porcelain", "--", PACKAGE, root=root))


def _porcelain_paths(status):
    """Paths of `git status --porcelain` lines (git() strips the output, so the first line may have lost the
    leading blank of its 'XY' code)."""
    return [STATUS_CODE.sub("", line, count=1) for line in status.splitlines() if line.strip()]


# ---------------------------------------------------------------- E-01: version, CHANGELOG, tag
STATUS_FILE = "docs/kyoushvi/STATUS.md"
CHANGELOG_FILE = "CHANGELOG.md"
TAG_PREFIX = "kyoushvi-v"
UPSTREAM = "upstream/main"     # without a release tag the changelog lists the fork's own commits only
GROUPS = (("feat", "Fitur baru"), ("fix", "Perbaikan"), ("perf", "Performa"), ("docs", "Dokumentasi"))
CONVENTIONAL = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<breaking>!)?:\s*(?P<subject>.+)$")
UNTAGGED = "(belum ditag)"
UNRELEASED = "## Belum dirilis"
CHANGELOG_HEADER = """# Changelog

Animate (fork Kyoushvi dari Gacha Setup). Dibuat otomatis oleh `python tools/kyoushvi/release.py --changelog` dari
commit konvensional (`feat`, `fix`, `perf`, `docs`) sejak tag `kyoushvi-v*` terakhir; jangan diedit manual, bagian
teratas ditulis ulang setiap kali. Rilis terbaru di atas.
"""
LOG_FORMAT = "%H%x1f%cs%x1f%s%x1e"
US = chr(0x1f)


def status_version(ref="HEAD", root=ROOT):
    """The 'Versi add-on: **X.Y.Z**' row of docs/kyoushvi/STATUS.md at `ref`."""
    match = re.search(r"Versi add-on:\s*\*\*([0-9]+(?:\.[0-9]+)*)\*\*", git("show", "%s:%s" % (ref, STATUS_FILE),
                                                                         root=root))
    if not match:
        raise RuntimeError("no 'Versi add-on: **X.Y.Z**' row in %s at %s" % (STATUS_FILE, ref))
    return match.group(1)


def check_version(ref="HEAD", root=ROOT):
    """(ok, message): STATUS.md's version row equals bl_info's version, both at `ref`."""
    try:
        status, addon = status_version(ref, root), version_at(ref, root)
    except RuntimeError as error:
        return False, str(error)
    if status != addon:
        return False, "version mismatch at %s: %s says %s, bl_info in %s/__init__.py says %s" % (
            ref, STATUS_FILE, status, PACKAGE, addon)
    return True, "version %s (STATUS.md = bl_info)" % status


def last_tag(ref="HEAD", root=ROOT):
    """The newest kyoushvi-v* tag reachable from `ref`, or None."""
    try:
        return git("describe", "--tags", "--abbrev=0", "--match", TAG_PATTERN, ref, root=root) or None
    except RuntimeError:
        return None


def changelog_range(ref="HEAD", root=ROOT):
    """(git log revision arguments, readable 'since' text) for the commits after the last release."""
    tag = last_tag(ref, root)
    if tag:
        return ["%s..%s" % (tag, ref)], "tag %s" % tag
    try:
        base = git("merge-base", ref, UPSTREAM, root=root)
    except RuntimeError:
        return [ref], "awal riwayat"
    return [ref, "^" + UPSTREAM], "titik fork dari %s (%s)" % (UPSTREAM, base[:7])


def parse_log(text):
    """Commits from `git log --format=LOG_FORMAT` (newest first) as dicts; non-conventional ones get type None."""
    commits = []
    for record in text.split("\x1e"):
        record = record.strip("\r\n")
        if not record.strip():
            continue
        sha, day, subject = record.split("\x1f", 2)
        match = CONVENTIONAL.match(subject.strip())
        commits.append({
            "sha": sha.strip(), "date": day, "raw": subject,
            "type": match.group("type") if match else None,
            "scope": (match.group("scope") or "").strip() if match else "",
            "breaking": bool(match and match.group("breaking")),
            "subject": match.group("subject").strip() if match else subject.strip(),
        })
    return commits


def group_commits(commits):
    """({type: [commit, newest first]} in GROUPS order, only non-empty; number of commits left out)."""
    groups = {kind: [c for c in commits if c["type"] == kind] for kind, _title in GROUPS}
    groups = {kind: rows for kind, rows in groups.items() if rows}
    return groups, len(commits) - sum(len(rows) for rows in groups.values())


def propose_next(version, groups):
    """Next version by the commits: any feat -> minor up, else fix/perf -> patch up, else the same."""
    parts = [int(p) for p in version.split(".")] + [0, 0]
    major, minor, patch = parts[:3]
    if groups.get("feat"):
        return "%d.%d.0" % (major, minor + 1)
    if groups.get("fix") or groups.get("perf"):
        return "%d.%d.%d" % (major, minor, patch + 1)
    return "%d.%d.%d" % (major, minor, patch)


def render_section(title, groups, skipped, since):
    """One CHANGELOG section: `title`, then a ### block per group with one line per commit."""
    titles = dict(GROUPS)
    lines = [title, "", "Commit sejak %s." % since, ""]
    for kind, rows in groups.items():
        lines += ["### %s" % titles[kind], ""]
        for commit in rows:
            scope = "**%s**: " % commit["scope"] if commit["scope"] else ""
            breaking = " **(breaking)**" if commit["breaking"] else ""
            lines.append("- %s%s%s (`%s`)" % (scope, commit["subject"], breaking, commit["sha"][:7]))
        lines.append("")
    if skipped:
        lines += ["_%d commit lain (test, chore, refactor, merge, dst.) tidak dicantumkan._" % skipped, ""]
    return "\n".join(lines)


def _sections(text):
    """(header, [section text]) split at '## ' lines."""
    parts = re.split(r"(?m)^(?=## )", text)
    return parts[0], parts[1:]


def merge_changelog(existing, section, version, tagged=None):
    """The new CHANGELOG: header, `section`, then the older sections. The section it replaces ('## Belum dirilis',
    or '## <version> (belum ditag)' while that version has no tag) goes; an older '## V (belum ditag)' whose tag
    now exists ({version: date} in `tagged`) is kept and retitled '## V (date)'."""
    tagged = tagged or {}
    _header, sections = _sections(existing or "")
    replaced = [UNRELEASED] + ([] if version in tagged else ["## %s %s" % (version, UNTAGGED)])
    kept = []
    for text in sections:
        if any(text.startswith(title) for title in replaced):
            continue
        match = re.match(r"## (\S+) %s" % re.escape(UNTAGGED), text)
        if match and match.group(1) in tagged:
            text = "## %s (%s)%s" % (match.group(1), tagged[match.group(1)], text[match.end():])
        kept.append(text)
    body = [section.rstrip("\n") + "\n"] + [text.rstrip("\n") + "\n" for text in kept]
    return CHANGELOG_HEADER + "\n" + "\n".join(body)


def tagged_versions(root=ROOT):
    """{version: tag date} of every kyoushvi-v* tag."""
    listing = git("for-each-ref", "--format=%(refname:short)%1f%(creatordate:short)", "refs/tags/" + TAG_PREFIX + "*",
                  root=root)
    rows = [line.split(US) for line in listing.splitlines() if US in line]
    return {name[len(TAG_PREFIX):]: day for name, day in rows}


def section_title(ref="HEAD", root=ROOT):
    """'## X.Y.Z (belum ditag)' while STATUS.md's version has no tag yet, else '## Belum dirilis'."""
    version = status_version(ref, root)
    if git("tag", "-l", TAG_PREFIX + version, root=root):
        return UNRELEASED, version
    return "## %s %s" % (version, UNTAGGED), version


def build_changelog(ref="HEAD", root=ROOT):
    """(new CHANGELOG text, facts) for the commits since the last release."""
    revisions, since = changelog_range(ref, root)
    commits = parse_log(git("log", "--no-merges", "--format=" + LOG_FORMAT, *revisions, root=root))
    groups, skipped = group_commits(commits)
    title, version = section_title(ref, root)
    path = root / CHANGELOG_FILE
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    text = merge_changelog(existing, render_section(title, groups, skipped, since), version,
                           tagged_versions(root))
    facts = {"title": title, "since": since, "commits": len(commits), "skipped": skipped,
             "groups": {kind: len(rows) for kind, rows in groups.items()},
             "version": version, "proposed_next": propose_next(version, groups)}
    return text, facts


def dirty(root=ROOT):
    """Every changed, staged or untracked (not ignored) file of the whole working tree."""
    return _porcelain_paths(git("status", "--porcelain", "--untracked-files=all", root=root))


def top_section(text):
    _header, sections = _sections(text or "")
    return sections[0] if sections else ""


def make_tag(root=ROOT, dry_run=False):
    """(exit code, message): create the local annotated tag kyoushvi-v<version> on HEAD, or say why not."""
    left = dirty(root)
    if left:
        return 1, "refused: the working tree is dirty (%d file%s: %s); commit first" % (
            len(left), "" if len(left) == 1 else "s", ", ".join(left[:8]))
    ok, message = check_version("HEAD", root)
    if not ok:
        return 1, "refused: " + message
    version = version_at("HEAD", root)
    name = TAG_PREFIX + version
    if git("tag", "-l", name, root=root):
        return 1, "refused: tag %s already exists; bump the version in STATUS.md and bl_info first" % name
    committed = git("show", "HEAD:%s" % CHANGELOG_FILE, root=root) if (root / CHANGELOG_FILE).exists() else ""
    section = top_section(committed)
    if not section.startswith("## %s " % version) and not section.startswith("## %s\n" % version):
        return 1, ("refused: the top section of the committed CHANGELOG.md is not %s (run --changelog and commit "
                   "it first)" % version)
    notes = "Animate %s\n\n%s" % (version, section.split("\n", 1)[1].strip() if "\n" in section else "")
    if dry_run:
        return 0, "would create the local annotated tag %s on %s (dry run, nothing written)" % (
            name, git("rev-parse", "--short=7", "HEAD", root=root))
    handle, notes_path = tempfile.mkstemp(prefix="animate_tag_", suffix=".txt")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(notes + "\n")
        git("tag", "-a", name, "-F", notes_path, "HEAD", root=root)
    finally:
        os.remove(notes_path)
    return 0, "created the local annotated tag %s (not pushed: the repo is local only)" % name


# ---------------------------------------------------------------- E-01: --verify in a clean profile
DEFAULT_BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
JOURNEY = "p0_journey_blender.py"
JOURNEY_HELPERS = ("vowel_synth.py",)


def blender_binary():
    """$BLENDER, the running Blender (when called from a Blender test), or Blender 5.2."""
    if os.environ.get("BLENDER"):
        return os.environ["BLENDER"]
    try:
        import bpy
        return bpy.app.binary_path
    except ImportError:
        return DEFAULT_BLENDER


def daily_userpref():
    """Kyoushvi's own userpref.blend (must not change during --verify)."""
    appdata = os.environ.get("APPDATA")
    return Path(appdata) / "Blender Foundation" / "Blender" / "5.2" / "config" / "userpref.blend" if appdata else None


def clean_profile_env(work):
    """os.environ with every Blender user folder and Animate's config inside `work`, nothing from a checkout."""
    user = work / "user"
    env = dict(os.environ)
    for name in ("PYTHONPATH", "BLENDER_SYSTEM_SCRIPTS", "BLENDER_USER_RESOURCES"):
        env.pop(name, None)
    env.update(BLENDER_USER_RESOURCES=str(user), BLENDER_USER_CONFIG=str(user / "config"),
               BLENDER_USER_SCRIPTS=str(user / "scripts"), BLENDER_USER_EXTENSIONS=str(user / "extensions"),
               BLENDER_USER_DATAFILES=str(user / "datafiles"), ANIMATE_CONFIG_DIR=str(work / "animate_config"))
    return env


def _run_blender(args, env, log, cwd):
    started = time.perf_counter()
    with open(log, "w", encoding="utf-8", errors="replace") as stream:
        done = subprocess.run([blender_binary(), "--background", "--factory-startup", "--python-exit-code", "1"]
                              + args, env=env, cwd=str(cwd), stdout=stream, stderr=subprocess.STDOUT, check=False)
    text = Path(log).read_text(encoding="utf-8", errors="replace")
    return done.returncode, text, round(time.perf_counter() - started, 1)


def _lines(text, prefixes):
    return [line.strip() for line in text.splitlines() if line.strip().startswith(prefixes)]


def stage_journey(addons, root=ROOT):
    """The checkout's journey test next to the installed add-on (<addons>/tests/kyoushvi, <addons>/tools/kyoushvi/qa),
    so its J0 check ("the add-on under test is the folder beside this test") points at the installed copy."""
    tests = addons / "tests" / "kyoushvi"
    tests.mkdir(parents=True, exist_ok=True)
    for name in (JOURNEY,) + JOURNEY_HELPERS:
        shutil.copy2(root / "tests" / "kyoushvi" / name, tests / name)
    shutil.copytree(root / "tools" / "kyoushvi" / "qa", addons / "tools" / "kyoushvi" / "qa",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"), dirs_exist_ok=True)
    return tests / JOURNEY


def verify(zip_path, build_id, root=ROOT, keep=False):
    """Install `zip_path` into a fresh temporary Blender profile and run the P0-14 journey test against it.
    Returns a dict; result["ok"] is the verdict."""
    work = Path(tempfile.mkdtemp(prefix="animate_verify_"))
    env = clean_profile_env(work)
    profile = work / "user"
    daily = daily_userpref()
    daily_before = daily.stat().st_mtime_ns if daily and daily.exists() else None
    result = {"profile": str(profile), "zip": str(zip_path), "build_id": build_id}
    code, text, seconds = _run_blender(
        ["--python", str(root / "tools" / "kyoushvi" / "release_verify_install.py"), "--", str(zip_path), build_id,
         str(profile)], env, work / "install.log", work)
    result["install"] = {"exit": code, "seconds": seconds, "checks": _lines(text, ("PASS", "FAIL"))}
    ok = code == 0 and not any(line.startswith("FAIL") for line in result["install"]["checks"])
    if ok:
        addons = Path(env["BLENDER_USER_SCRIPTS"]) / "addons"
        journey = stage_journey(addons, root)
        code, text, seconds = _run_blender(["--python", str(journey)], env, work / "journey.log", work)
        checks = _lines(text, ("PASS", "FAIL", "XFAIL", "XPASS"))
        summary = _lines(text, ("SUMMARY",))
        j0 = [line for line in checks if " J0 " in line]
        result["journey"] = {"exit": code, "seconds": seconds, "summary": summary[-1] if summary else "",
                             "j0": j0[0] if j0 else "", "red": [c for c in checks if c.startswith(("FAIL", "XPASS"))]}
        ok = code == 0 and bool(summary) and bool(j0) and j0[0].startswith("PASS") and str(addons) in j0[0]
    result["userpref_written"] = (profile / "config" / "userpref.blend").exists()
    result["daily_userpref_changed"] = bool(daily_before is not None and daily.stat().st_mtime_ns != daily_before)
    ok = ok and not result["userpref_written"] and not result["daily_userpref_changed"]
    result["ok"] = ok
    if ok and not keep:
        shutil.rmtree(work, ignore_errors=True)    # a temp folder; whatever Windows keeps locked is reported below
        result["logs"] = str(work) + " (could not be removed fully)" if work.exists() else None
    else:
        result["logs"] = str(work)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Zip a commit of the Animate add-on for installing.")
    parser.add_argument("--ref", default="HEAD", help="commit, branch or tag to release (default HEAD)")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="folder for the zip (default %(default)s)")
    parser.add_argument("--force", action="store_true", help="write the zip again even if it exists")
    parser.add_argument("--dry-run", action="store_true", help="print what would be written, write nothing")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--changelog", action="store_true", help="write CHANGELOG.md from the conventional commits "
                        "since the last kyoushvi-v* tag (with --dry-run: print it)")
    parser.add_argument("--tag", action="store_true", help="create the local annotated tag kyoushvi-vX.Y.Z on HEAD "
                        "(clean tree, STATUS.md = bl_info, CHANGELOG names the version); never pushed")
    parser.add_argument("--verify", action="store_true", help="after the zip: install it into a fresh temporary "
                        "Blender profile and run the P0-14 journey test against that copy")
    parser.add_argument("--keep", action="store_true", help="--verify: keep the temporary profile and logs")
    parser.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)   # tests: a throwaway repository
    options = parser.parse_args(argv)
    root = Path(options.root)
    if options.changelog:
        return _changelog(options, root)
    if options.tag:
        if options.ref != "HEAD":
            print("release: --tag only tags HEAD", file=sys.stderr)
            return 2
        code, message = make_tag(root, options.dry_run)
        print("release: %s" % message, file=sys.stderr if code else sys.stdout)
        return code
    return _zip(options, root)


def _changelog(options, root):
    try:
        text, facts = build_changelog(options.ref, root)
    except RuntimeError as error:
        print("release: %s" % error, file=sys.stderr)
        return 1
    if not options.dry_run:
        with open(root / CHANGELOG_FILE, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    facts["written"] = not options.dry_run
    if options.json:
        print(json.dumps(facts, indent=1))
    else:
        print("release: %s %s: %s (%d commits since %s, %d left out); proposed next version %s" % (
            "wrote" if facts["written"] else "would write", CHANGELOG_FILE, facts["title"], facts["commits"],
            facts["since"], facts["skipped"], facts["proposed_next"]))
        print("release: " + ", ".join("%s %d" % item for item in facts["groups"].items()))
    return 0


def _zip(options, root):
    build_info = _build_info()
    try:
        stamp = stamp_for(options.ref, root)
    except RuntimeError as error:
        print("release: %s" % error, file=sys.stderr)
        return 2
    out = Path(options.out)
    path = out / zip_name(stamp)
    left_out = uncommitted(root) if options.ref == "HEAD" else []
    result = {"zip": str(path), "build_id": "%s-%s" % (stamp["version"], stamp["short"]), "stamp": stamp,
              "uncommitted_not_included": left_out}
    if left_out:
        print("release: %d uncommitted change%s under %s/ are NOT in the zip (it is made from the commit): %s" % (
            len(left_out), "" if len(left_out) == 1 else "s", PACKAGE, ", ".join(left_out[:8])), file=sys.stderr)
    if options.verify:
        ok, message = check_version(stamp["commit"], root)
        result["version_check"] = message
        if not ok:
            print("release: %s" % message, file=sys.stderr)
            return 1
    if options.dry_run:
        result["written"] = False
        print(json.dumps(result, indent=1) if options.json else "release: would write %s (build %s)%s" % (
            path, result["build_id"], ", then install and verify it in a clean profile" if options.verify else ""))
        return 0
    if path.exists() and not options.force:
        result.update(written=False, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                      note="already there; --force writes it again")
        if not options.json:
            print("release: %s is already there (build %s)" % (path, result["build_id"]))
    else:
        try:
            out.mkdir(parents=True, exist_ok=True)
            entries = archive_entries(stamp["commit"], root)
            result["sha256"] = write_zip(path, entries, stamp, build_info)
        except (OSError, RuntimeError, zipfile.BadZipFile) as error:
            print("release: could not write %s: %s" % (path, error), file=sys.stderr)
            return 1
        result.update(written=True, files=len(entries) + 1, bytes=path.stat().st_size)
        if not options.json:
            print("release: wrote %s (%d files, %.1f MB, build %s)" % (
                path, result["files"], result["bytes"] / 1048576.0, result["build_id"]))
    code = 0
    if options.verify:
        result["verify"] = verify(path, result["build_id"], root, keep=options.keep)
        code = 0 if result["verify"]["ok"] else 1
        if not options.json:
            _print_verify(result["verify"])
    if options.json:
        print(json.dumps(result, indent=1))
    return code


def _print_verify(report):
    install = report["install"]
    print("release: verify install %s in %.1f s (exit %d)" % (
        "green" if install["exit"] == 0 else "RED", install["seconds"], install["exit"]))
    for line in install["checks"]:
        print("  " + line)
    journey = report.get("journey")
    if journey:
        print("release: verify journey exit %d in %.1f s: %s" % (journey["exit"], journey["seconds"],
                                                                journey["summary"] or "no SUMMARY line"))
        print("  " + (journey["j0"] or "no J0 line"))
        for line in journey["red"][:10]:
            print("  " + line)
    print("release: temporary profile userpref.blend written: %s; daily userpref.blend changed: %s" % (
        report["userpref_written"], report["daily_userpref_changed"]))
    print("release: verify %s%s" % ("GREEN" if report["ok"] else "RED",
                                   "; logs in %s" % report["logs"] if report["logs"] else ""))


if __name__ == "__main__":
    sys.exit(main())
