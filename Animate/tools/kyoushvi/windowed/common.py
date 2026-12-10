# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Pure-Python helpers for the P0-06 windowed tier (ENG-V2, UX-15).

Reuses tools/kyoushvi/harness/common.py (P0-04) for isolated Blender environments, git/Blender
stamps, add-on origin checks, and real-character case definitions. No bpy import at module load.
"""
import os
import re
from pathlib import Path

from tools.kyoushvi.harness import common as harness_common
from tools.kyoushvi.windowed.lock import DEFAULT_LOCK_PATH

REPO_ROOT = Path(__file__).resolve().parents[3]
BOOT_SCRIPT = Path(__file__).resolve().parent / "_boot.py"
PROBE_SCRIPT = Path(__file__).resolve().parent / "probe_ui.py"
RUNNER_SCRIPT = Path(__file__).resolve().parent / "runner.py"

DEFAULT_BLENDER = harness_common.DEFAULT_BLENDER
DEFAULT_HARNESS_OUT_BASE = harness_common.DEFAULT_HARNESS_OUT_BASE
DEFAULT_RUNS_ROOT = harness_common.DEFAULT_RUNS_ROOT
DEFAULT_WINDOWED_OUT_BASE = DEFAULT_RUNS_ROOT / "windowed"
HARNESS_DIR_ENV = "ANIMATE_HARNESS_DIR"
FAULTS_ENV = "ANIMATE_WINDOWED_FAULTS"

ALL_CASES = harness_common.ALL_CASES
CORE_CASES = tuple(harness_common.CASES.keys())

DEFAULT_GEOMETRY = (0, 0, 1280, 900)
TARGET_SIDEBAR_WIDTH = 280
SIDEBAR_TOLERANCE_PX = 8

# Canonical Animate tabs and expected top-level panels per tab (with a character present; U-02 / D-7 = B3).
EXPECTED_TABS = ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT")
SHARED_TOP_PANELS = ("KYOUSHVI_PT_Animate",)
SHARED_BOTTOM_PANELS = ("KYOUSHVI_PT_AnimateActivity",)
EXPECTED_SECTIONS = {
    "CHARACTER": (
        "KYOUSHVI_PT_AnimateCharacter",
        "KYOUSHVI_PT_AnimateLook",
        "KYOUSHVI_PT_AnimateShader",
    ),
    "BODY": (
        "KYOUSHVI_PT_AnimateMotion",
        "KYOUSHVI_PT_AnimateLibrary",
        "KYOUSHVI_PT_AnimateHands",
        "KYOUSHVI_PT_AnimateRagdoll",
    ),
    "FACE": (
        "KYOUSHVI_PT_AnimateFace",
        "KYOUSHVI_PT_AnimateLipsync",
    ),
    "POLISH": (
        "KYOUSHVI_PT_AnimateAlive",
        "KYOUSHVI_PT_AnimateHairCloth",
        "KYOUSHVI_PT_Easing",
    ),
    "SHOT": (
        "KYOUSHVI_PT_AnimateShot",
        "KYOUSHVI_PT_AnimateRender",
        "KYOUSHVI_PT_AnimateRenderFormats",
    ),
}

# Re-export P0-04 harness helpers so callers (including P0-08 benchmarks) have one import point.
git_stamp = harness_common.git_stamp
make_stamp = harness_common.make_stamp
verify_addon_origin = harness_common.verify_addon_origin
isolated_blender_env = harness_common.isolated_blender_env
command_for_blender = harness_common.command_for_blender
blender_version_from_cli = harness_common.blender_version_from_cli
parse_worker_log = harness_common.parse_worker_log
case_output_dir = harness_common.case_output_dir


# Games that expose the Character > Shader panel (shader_settings.GAMES).
SHADER_PANEL_GAMES = ("WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD")


def expected_panels_for_tab(tab, game=None):
    """Ordered tuple of every top-level panel bl_idname expected on `tab` when a character exists."""
    sections = EXPECTED_SECTIONS[tab]
    if tab == "CHARACTER" and game is not None and game not in SHADER_PANEL_GAMES:
        sections = tuple(pid for pid in sections if pid != "KYOUSHVI_PT_AnimateShader")
    return SHARED_TOP_PANELS + sections + SHARED_BOTTOM_PANELS


def default_output_dir(repo_root=REPO_ROOT, base=DEFAULT_WINDOWED_OUT_BASE):
    """Default output folder outside the repo: E:/Keshii/Dev/test-runs/windowed/<short-head>."""
    short = git_stamp(repo_root).get("short") or "nogit"
    return Path(base) / short


def find_harness_dir(
    repo_root=REPO_ROOT,
    explicit=None,
    harness_base=DEFAULT_HARNESS_OUT_BASE,
    legacy_root=None,
):
    """Locate the newest P0-04 harness output directory (or fallback read-only test-runs root).

    Search order:
    1. Explicit --harness-dir or ANIMATE_HARNESS_DIR.
    2. <harness_base>/<short-head> matching this checkout's HEAD.
    3. Newest subfolder under <harness_base> containing harness_report.json.
    4. KYOUSHVI_TEST_RUNS / legacy_root (default E:/Keshii/Dev/test-runs), read-only.
    """
    if explicit:
        return Path(explicit)
    env_dir = os.environ.get(HARNESS_DIR_ENV, "").strip()
    if env_dir:
        return Path(env_dir)

    base = Path(harness_base)
    short = git_stamp(repo_root).get("short")
    if short:
        exact = base / short
        if exact.is_dir() and (exact / "harness_report.json").is_file():
            return exact

    if base.is_dir():
        candidates = []
        for entry in base.iterdir():
            report = entry / "harness_report.json"
            if entry.is_dir() and report.is_file():
                try:
                    mtime = report.stat().st_mtime
                except OSError:
                    mtime = 0.0
                candidates.append((mtime, entry))
        if candidates:
            candidates.sort(key=lambda pair: pair[0], reverse=True)
            return candidates[0][1]

    fallback = Path(legacy_root) if legacy_root is not None else Path(
        os.environ.get("KYOUSHVI_TEST_RUNS", str(DEFAULT_RUNS_ROOT))
    )
    return fallback


def resolve_character_blends(case_keys, harness_dir):
    """Resolve `*_result.blend` paths for P0-04 harness `case_keys` under `harness_dir`.

    Returns (resolved: dict[case_key -> Path], missing: list[str]).
    """
    base = Path(harness_dir)
    resolved = {}
    missing = []
    for key in case_keys:
        if key not in ALL_CASES:
            missing.append("%s: unknown P0-04 harness case" % key)
            continue
        char = ALL_CASES[key]["character"]
        cdir = case_output_dir(base, key)
        expected = cdir / ("%s_result.blend" % char)
        if expected.is_file():
            resolved[key] = expected
            continue
        # Fallback: glob inside base for <Character>_result.blend
        found = sorted(base.rglob("%s_result.blend" % char)) if base.is_dir() else []
        if found:
            resolved[key] = found[0]
        else:
            missing.append("%s (%s): missing %s" % (key, char, expected))
    return resolved, missing


def windowed_blender_command(blender_path, script_path, script_args=(), geometry=DEFAULT_GEOMETRY, boot_script=None):
    """Build argv to launch windowed Blender 5.2 with --factory-startup and --enable-event-simulate.

    Never includes --background / -b. Uses _boot.py by default so add-on origin is enforced.
    """
    gx, gy, gw, gh = (int(v) for v in geometry)
    runner = Path(boot_script) if boot_script else BOOT_SCRIPT
    cmd = command_for_blender(blender_path) + [
        "--factory-startup",
        "--enable-event-simulate",
        "--window-geometry", str(gx), str(gy), str(gw), str(gh),
        "--python-exit-code", "1",
        "--python", str(runner),
    ]
    if script_args:
        cmd += ["--"] + [str(a) for a in script_args]
    return cmd


def parse_faults(raw_faults):
    """Parse seeded fault specs such as 'hide-section:KYOUSHVI_PT_AnimateHands' or 'break-curve-card'.

    Returns a list of (kind, target) tuples. Raises ValueError on unknown fault specs.
    """
    parsed = []
    if not raw_faults:
        return parsed
    items = [raw_faults] if isinstance(raw_faults, str) else list(raw_faults)
    for item in items:
        for token in str(item).split(","):
            spec = token.strip()
            if not spec:
                continue
            if spec == "break-curve-card":
                parsed.append(("break-curve-card", ""))
            elif spec.startswith("hide-section:"):
                target = spec.split(":", 1)[1].strip()
                if not target:
                    raise ValueError("hide-section fault requires a panel bl_idname")
                parsed.append(("hide-section", target))
            else:
                raise ValueError("unknown windowed fault spec: %r" % spec)
    return parsed


def discover_existing_windowed_tests(root=REPO_ROOT):
    """Find existing tests/kyoushvi/*_windowed.py scripts so --tier windowed reuses them directly.

    Returns a list of dicts: {'name', 'path', 'harness', 'heavy'}.
    """
    tests_dir = Path(root) / "tests" / "kyoushvi"
    found = []
    if not tests_dir.is_dir():
        return found
    for path in sorted(tests_dir.glob("*_windowed.py")):
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            source = ""
        uses_harness = bool(re.search(r"test-runs|KYOUSHVI_TEST_RUNS", source))
        found.append({
            "name": path.name,
            "path": path,
            "harness": "required" if uses_harness else "",
            "heavy": True,
        })
    return found


__all__ = [
    "ALL_CASES",
    "BOOT_SCRIPT",
    "CORE_CASES",
    "DEFAULT_BLENDER",
    "DEFAULT_GEOMETRY",
    "DEFAULT_HARNESS_OUT_BASE",
    "DEFAULT_LOCK_PATH",
    "DEFAULT_RUNS_ROOT",
    "DEFAULT_WINDOWED_OUT_BASE",
    "EXPECTED_SECTIONS",
    "EXPECTED_TABS",
    "FAULTS_ENV",
    "HARNESS_DIR_ENV",
    "PROBE_SCRIPT",
    "REPO_ROOT",
    "RUNNER_SCRIPT",
    "SHARED_BOTTOM_PANELS",
    "SHARED_TOP_PANELS",
    "SIDEBAR_TOLERANCE_PX",
    "TARGET_SIDEBAR_WIDTH",
    "blender_version_from_cli",
    "case_output_dir",
    "command_for_blender",
    "default_output_dir",
    "discover_existing_windowed_tests",
    "expected_panels_for_tab",
    "find_harness_dir",
    "git_stamp",
    "isolated_blender_env",
    "make_stamp",
    "parse_faults",
    "parse_worker_log",
    "resolve_character_blends",
    "verify_addon_origin",
    "windowed_blender_command",
]
