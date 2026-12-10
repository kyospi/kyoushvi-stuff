# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shared helpers for the Animate real-character harness (ROADMAP-10 P0-04, ENG-05).

Pure Python (no bpy import at module load) so both system Python (run_tests.py, unit tests) and
Blender's Python (inspect_result.py, smoke_features.py) can share the same asset paths, git/Blender
stamps, add-on origin checks, and gate-mode validation rules.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
DEFAULT_ASSETS = Path(r"E:\Keshii\Ngedit\3D Asset")
DEFAULT_RUNS_ROOT = Path(r"E:\Keshii\Dev\test-runs")
DEFAULT_HARNESS_OUT_BASE = DEFAULT_RUNS_ROOT / "harness"

ASSETS_ENV = "ANIMATE_ASSETS"
BLENDER_ENV = "BLENDER"
SCHEMA_VERSION = 1

NTE_ZIP_REL = Path("NTE") / "NTE 1.4 _ Neverness to Everness-20261024T031730Z-1-001.zip"
NTE_ZIP_PREFIX = "NTE 1.4 _ Neverness to Everness/"

# Core 3 characters (one per currently supported game).
CASES = {
    "WUTHERING_WAVES": {
        "game": "WUTHERING_WAVES",
        "character": "Changli",
        "rel_path": "WUWA/CHARACTER/Changli/Default",
        "group": "core",
    },
    "ARKNIGHTS_ENDFIELD": {
        "game": "ARKNIGHTS_ENDFIELD",
        "character": "Yvonne",
        "rel_path": "ENDFIELD/CHARACTER/FBX/Yvonne",
        "group": "core",
    },
    "NEVERNESS_TO_EVERNESS": {
        "game": "NEVERNESS_TO_EVERNESS",
        "character": "Nanally",
        "rel_path": "NTE/Character/Nanally/Nanally",
        "group": "core",
        "nte_zip_rel": "Character/Nanally/Nanally",
    },
}

# Extra 5 characters (second round + B-28 Elyms), stored under <out>/runs2/<KEY> for layout compatibility.
EXTRA = {
    "WUWA_JINHSI": {
        "game": "WUTHERING_WAVES",
        "character": "Jinhsi",
        "rel_path": "WUWA/CHARACTER/Jinhsi/Default",
        "group": "extra",
    },
    "WUWA_CARLOTTA": {
        "game": "WUTHERING_WAVES",
        "character": "Carlotta",
        "rel_path": "WUWA/CHARACTER/Carlotta/Default",
        "group": "extra",
    },
    "AKE_LAEVATAIN_PMX": {
        "game": "ARKNIGHTS_ENDFIELD",
        "character": "Laevatain",
        "rel_path": "ENDFIELD/CHARACTER/PMX/Laevatain",
        "group": "extra",
    },
    "NTE_MINT_SWIMSUIT": {
        "game": "NEVERNESS_TO_EVERNESS",
        "character": "Mint",
        "rel_path": "NTE/Character/Mint/Mint swimsuit",
        "group": "extra",
        "nte_zip_rel": "Character/Mint/Mint swimsuit",
    },
    "NTE_ELYMS": {
        "game": "NEVERNESS_TO_EVERNESS",
        "character": "Elyms",
        "rel_path": "NTE/Character/Elyms/Elyms/Elyms",
        "group": "extra",
    },
}

ALL_CASES = {**CASES, **EXTRA}

_ORIGIN_RE = re.compile(r"^HARNESS_ORIGIN:\s*(.+?)\s*$", re.M)
_HARNESS_BLENDER_RE = re.compile(r"^HARNESS_BLENDER:\s*(.+?)\s*$", re.M)
_BLENDER_BANNER_RE = re.compile(r"^Blender\s+(\d+\.\d+(?:\.\d+)?(?:\S*)?(?:\s+LTS)?)", re.M)


def assets_root(explicit=None):
    """Resolve the asset root from --assets, ANIMATE_ASSETS, or DEFAULT_ASSETS.

    Returns None if ANIMATE_ASSETS is explicitly set to an empty string (treated as missing).
    """
    if explicit is not None:
        raw = str(explicit).strip()
        return Path(raw) if raw else None
    if ASSETS_ENV in os.environ:
        raw = os.environ[ASSETS_ENV].strip()
        return Path(raw) if raw else None
    return DEFAULT_ASSETS


def case_output_dir(base_out, key):
    """Output subfolder for one case, preserving <KEY> / runs2/<KEY> layout inside the new output dir."""
    base = Path(base_out)
    if ALL_CASES[key]["group"] == "extra":
        return base / "runs2" / key
    return base / key


def is_inside(path, root):
    """True when `path` resolves inside `root` (following junctions/symlinks)."""
    try:
        Path(os.path.realpath(str(path))).relative_to(Path(os.path.realpath(str(root))))
    except ValueError:
        return False
    return True


def verify_addon_origin(origin, repo_root):
    """Verify `setup_wizard` was loaded from `repo_root` and never from another checkout or the junction."""
    if not origin or origin == "none":
        return False, "add-on origin was not recorded"
    expected = Path(os.path.realpath(str(Path(repo_root) / "setup_wizard")))
    actual = Path(os.path.realpath(str(origin)))
    if not is_inside(actual, expected):
        return False, "add-on origin %s is outside this checkout (%s)" % (actual, expected)
    return True, str(actual)


def guard_output_dir(out_dir, allow_legacy_overwrite=False):
    """Refuse to overwrite the legacy test-runs root, its runs2 folder, legacy game folders, or smoke_*.json."""
    target = Path(out_dir).resolve()
    if allow_legacy_overwrite:
        return target
    legacy_root = DEFAULT_RUNS_ROOT.resolve()
    protected = {
        legacy_root,
        legacy_root / "runs2",
        legacy_root / "WUTHERING_WAVES",
        legacy_root / "ARKNIGHTS_ENDFIELD",
        legacy_root / "NEVERNESS_TO_EVERNESS",
    }
    if target in protected or is_inside(target, legacy_root / "runs2"):
        raise ValueError("Refusing to overwrite legacy harness folder %s; pass a new --out folder" % target)
    if target.is_dir() and not (target / "harness_report.json").is_file():
        has_legacy_markers = (target / "runs2").is_dir() or any(target.glob("smoke_*.json"))
        if has_legacy_markers:
            raise ValueError(
                "Refusing to overwrite legacy harness folder %s (contains runs2/ or smoke_*.json)" % target
            )
    if target.name == "runs2" and target.parent.is_dir() and not (target.parent / "harness_report.json").is_file():
        raise ValueError("Refusing to overwrite legacy runs2 directory %s" % target)
    return target


def git_stamp(repo_root=REPO_ROOT):
    """Commit stamp of `repo_root` (works identically in main checkout and linked git worktrees)."""
    root = Path(repo_root).resolve()

    def git(*args, strip=True):
        try:
            done = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True,
                                  timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if done.returncode != 0:
            return None
        return done.stdout.strip() if strip else done.stdout.rstrip("\r\n")

    head = git("rev-parse", "HEAD")
    if head is None:
        return {"head": None, "short": None, "branch": None, "dirty": None}
    status = git("status", "--porcelain", "--untracked-files=no", "--", "setup_wizard", "tests", "tools", strip=False)
    return {
        "head": head,
        "short": head[:7],
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "dirty": [line[3:] for line in (status or "").splitlines() if len(line) > 3],
    }


def default_output_dir(repo_root=REPO_ROOT, base=DEFAULT_HARNESS_OUT_BASE):
    """Default new output folder for a checkout: <base>/<short-head>."""
    short = git_stamp(repo_root).get("short") or "nogit"
    return Path(base) / short


def command_for_blender(blender_path):
    """Return argv prefix to run Blender (a .py stand-in runs under this Python for unit tests)."""
    text = str(blender_path)
    return [sys.executable, text] if text.endswith(".py") else [text]


def blender_version_from_cli(blender_path):
    """Query `blender --version` and return a concise version string, or None on error."""
    try:
        done = subprocess.run(command_for_blender(blender_path) + ["--version"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return blender_version_from_log(done.stdout + "\n" + done.stderr)


def blender_version_from_log(text):
    """Extract the Blender version from HARNESS_BLENDER or Blender's startup banner."""
    match = _HARNESS_BLENDER_RE.search(text)
    if match:
        return match.group(1).strip()
    match = _BLENDER_BANNER_RE.search(text)
    if match:
        return match.group(1).strip()
    return None


def parse_worker_log(text):
    """Return {'addon_origin': str|None, 'blender_version': str|None} parsed from a worker log."""
    origin_match = _ORIGIN_RE.search(text)
    return {
        "addon_origin": origin_match.group(1).strip() if origin_match else None,
        "blender_version": blender_version_from_log(text),
    }


def _stage_mmd_tools(user_scripts):
    """If mmd_tools lives in ANIMATE_MMD_TOOLS or legacy user scripts/addons, copy ONLY mmd_tools.

    Blender 5.2 extensions (BLENDER_USER_EXTENSIONS) remain visible automatically because only
    BLENDER_USER_CONFIG and BLENDER_USER_SCRIPTS are isolated; this fallback covers legacy installs
    of mmd_tools in scripts/addons while keeping the installed setup_wizard junction invisible.
    """
    import shutil

    target = Path(user_scripts) / "addons" / "mmd_tools"
    if target.is_dir():
        return
    candidates = []
    explicit = os.environ.get("ANIMATE_MMD_TOOLS", "").strip()
    if explicit:
        candidates.append(Path(explicit))
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        candidates.append(Path(appdata) / "Blender Foundation" / "Blender" / "5.2" / "scripts" / "addons" / "mmd_tools")
    for src in candidates:
        try:
            if src.is_dir() and (src / "__init__.py").is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(src, target)
                return
        except OSError as exc:
            print("harness: could not stage optional mmd_tools from %s: %s" % (src, exc), file=sys.stderr)


def isolated_blender_env(profile_dir, repo_root, config_dir=None, extra=None):
    """Build an environment that isolates Blender from AppData (junction install & user config)."""
    profile = Path(profile_dir).resolve()
    user_cfg = profile / "config"
    user_scripts = profile / "scripts"
    animate_cfg = Path(config_dir).resolve() if config_dir else (profile / "animate_config")
    for folder in (user_cfg, user_scripts, animate_cfg):
        folder.mkdir(parents=True, exist_ok=True)
    _stage_mmd_tools(user_scripts)

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["BLENDER_USER_CONFIG"] = str(user_cfg)
    env["BLENDER_USER_SCRIPTS"] = str(user_scripts)
    env["ANIMATE_CONFIG_DIR"] = str(animate_cfg)
    env["ANIMATE_HARNESS_ROOT"] = str(Path(repo_root).resolve())
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if extra:
        for key, value in extra.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = str(value)
    return env


def _extract_nte_from_zip(zip_path, extract_root):
    """Unpack NTE rip Character/ and Texture/CoreMaterials/ into `extract_root` without touching legacy folders."""
    target_root = Path(extract_root) / "NTE_rip"
    marker = target_root / ".extracted"
    if marker.is_file():
        return target_root
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if not info.filename.startswith(NTE_ZIP_PREFIX):
                continue
            relative = info.filename[len(NTE_ZIP_PREFIX):]
            if info.is_dir() or not relative.startswith(("Character/", "Texture/CoreMaterials/")):
                continue
            dest = target_root / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(info))
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(str(zip_path), encoding="utf-8")
    return target_root


def _zip_has_prefix(zip_path, rel_subpath):
    wanted = NTE_ZIP_PREFIX + rel_subpath.rstrip("/") + "/"
    try:
        with zipfile.ZipFile(zip_path) as zf:
            return any(name.startswith(wanted) and not name.endswith("/") for name in zf.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def check_assets(case_keys, root, extract_dir=None, allow_zip_fallback=True):
    """Resolve every requested case strictly inside `root` (ANIMATE_ASSETS).

    Returns (ok: bool, resolved: dict[key -> Path], missing: list[str]).
    Never falls back outside `root`.
    """
    resolved = {}
    missing = []
    if root is None or not Path(root).is_dir():
        for key in case_keys:
            label = ALL_CASES[key]["character"] if key in ALL_CASES else "unknown"
            missing.append("%s (%s): %s folder not found (%s)" % (key, label, ASSETS_ENV, root))
        return False, resolved, missing

    base = Path(root)
    nte_zip = base / NTE_ZIP_REL
    extracted_nte = None

    for key in case_keys:
        if key not in ALL_CASES:
            missing.append("%s: unknown harness case" % key)
            continue
        info = ALL_CASES[key]
        direct = base / info["rel_path"]
        if direct.is_dir() and any(direct.iterdir()):
            resolved[key] = direct
            continue
        zip_rel = info.get("nte_zip_rel")
        if allow_zip_fallback and zip_rel and nte_zip.is_file():
            if extract_dir is not None:
                if extracted_nte is None:
                    extracted_nte = _extract_nte_from_zip(nte_zip, extract_dir)
                candidate = extracted_nte / zip_rel
                if candidate.is_dir() and any(candidate.iterdir()):
                    resolved[key] = candidate
                    continue
            elif _zip_has_prefix(nte_zip, zip_rel):
                resolved[key] = nte_zip
                continue
        missing.append("%s (%s): missing asset folder %s" % (key, info["character"], direct))

    return not missing, resolved, missing


def make_stamp(repo_root, blender_version, addon_origin=None, assets=None):
    """Standard metadata block stamped into every harness report."""
    return {
        "schema": SCHEMA_VERSION,
        "timestamp": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "repo_root": str(Path(repo_root).resolve()),
        "git": git_stamp(repo_root),
        "blender_version": blender_version,
        "addon_origin": str(addon_origin) if addon_origin else None,
        "assets_root": str(assets) if assets else None,
    }


def verify_report_stamp(report, expected_head, repo_root=None, label="report", require_origin=False):
    """Validate HEAD commit, Blender version, and (optionally) add-on origin on a report dict."""
    failures = []
    if not isinstance(report, dict):
        return ["%s: not a JSON object" % label]
    container = report.get("harness") if isinstance(report.get("harness"), dict) else report
    git_info = container.get("git") if isinstance(container.get("git"), dict) else {}
    actual_head = git_info.get("head")
    if not actual_head:
        failures.append("%s: missing git commit stamp" % label)
    elif expected_head and actual_head != expected_head:
        failures.append("%s: stale commit %s (expected HEAD %s)" % (label, actual_head[:7], expected_head[:7]))

    bver = container.get("blender_version")
    if not bver or not isinstance(bver, str):
        failures.append("%s: missing blender_version stamp" % label)

    origin = container.get("addon_origin")
    if repo_root is not None and (origin or require_origin):
        ok, detail = verify_addon_origin(origin, repo_root)
        if not ok:
            failures.append("%s: %s" % (label, detail))
    return failures


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")), None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def verify_gate(report_dir, repo_root=REPO_ROOT, assets=None, expected_cases=None,
                require_inspect=False, require_smoke=False):
    """Gate-mode check: fail on missing assets, stale commit, missing Blender version, or bad origin."""
    failures = []
    root = Path(repo_root).resolve()
    report_path = Path(report_dir)
    stamp = git_stamp(root)
    expected_head = stamp.get("head")
    if not expected_head:
        failures.append("checkout %s has no git HEAD" % root)

    manifest_path = report_path / "harness_report.json"
    manifest, err = _read_json(manifest_path) if manifest_path.is_file() else (None, "file not found")
    if manifest is None:
        failures.append("harness_report.json missing or unreadable (%s): %s" % (manifest_path, err))
        cases = list(expected_cases) if expected_cases else list(CASES)
    else:
        failures.extend(verify_report_stamp(manifest, expected_head, root, label="harness_report.json"))
        if not manifest.get("ok"):
            failures.append("harness_report.json recorded ok=False")
        cases = list(expected_cases) if expected_cases else list(manifest.get("cases") or CASES)

    assets_dir = assets_root(assets)
    assets_ok, _resolved, missing_assets = check_assets(cases, assets_dir)
    if not assets_ok:
        for item in missing_assets:
            failures.append("missing asset: %s" % item)

    checked_cases = []
    for key in cases:
        if key not in ALL_CASES:
            failures.append("unknown case %s" % key)
            continue
        cdir = case_output_dir(report_path, key)
        summary_path = cdir / "summary.json"
        setup_path = cdir / "setup_report.json"
        if not summary_path.is_file():
            failures.append("%s: missing summary.json" % key)
            continue
        summary, s_err = _read_json(summary_path)
        if summary is None:
            failures.append("%s: unreadable summary.json (%s)" % (key, s_err))
            continue
        failures.extend(verify_report_stamp(summary, expected_head, root,
                                            label="%s/summary.json" % key, require_origin=True))
        if summary.get("exit_code") != 0:
            failures.append("%s: Blender exited with %s" % (key, summary.get("exit_code")))
        if summary.get("state") != "SUCCESS":
            failures.append("%s: setup state is %s (expected SUCCESS)" % (key, summary.get("state")))
        if not summary.get("result_blend"):
            failures.append("%s: result .blend was not created" % key)

        if not setup_path.is_file():
            failures.append("%s: missing setup_report.json" % key)
        else:
            setup_rep, r_err = _read_json(setup_path)
            if setup_rep is None:
                failures.append("%s: unreadable setup_report.json (%s)" % (key, r_err))
            else:
                failures.extend(verify_report_stamp(setup_rep, expected_head, root,
                                                    label="%s/setup_report.json" % key, require_origin=True))

        inspect_path = cdir / "inspect" / "inspect.json"
        if require_inspect or inspect_path.is_file():
            if not inspect_path.is_file():
                failures.append("%s: missing inspect/inspect.json" % key)
            else:
                insp, i_err = _read_json(inspect_path)
                if insp is None:
                    failures.append("%s: unreadable inspect.json (%s)" % (key, i_err))
                else:
                    failures.extend(verify_report_stamp(insp, expected_head, root, label="%s/inspect.json" % key))

        char_name = ALL_CASES[key]["character"]
        smoke_path = report_path / "smoke" / ("smoke_%s.json" % char_name)
        if require_smoke or smoke_path.is_file():
            if not smoke_path.is_file():
                failures.append("%s: missing smoke/smoke_%s.json" % (key, char_name))
            else:
                smk, sm_err = _read_json(smoke_path)
                if smk is None:
                    failures.append("%s: unreadable smoke_%s.json (%s)" % (key, char_name, sm_err))
                else:
                    failures.extend(verify_report_stamp(smk, expected_head, root,
                                                        label="smoke_%s.json" % char_name, require_origin=True))
                    if not smk.get("ok"):
                        failures.append("smoke_%s.json recorded %s failed checks" % (char_name, smk.get("failed")))
        checked_cases.append(key)

    return not failures, failures, {
        "repo_root": str(root),
        "expected_head": expected_head,
        "assets_root": str(assets_dir) if assets_dir else None,
        "cases": checked_cases,
    }
