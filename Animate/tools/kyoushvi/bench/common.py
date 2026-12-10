# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Pure-Python helpers for P0-08 windowed benchmarks (PERF-08, ENG-13, PERF-10, SETUP-14).

Handles CSV schema, append-only history outside the repo, regression detection against the
previous clean row for each (character, frames), seeded sleep-fault parsing, and Copy Motion
partner character mapping. No bpy import at module load.
"""
import csv
import os
from pathlib import Path

from tools.kyoushvi.windowed import common as wcommon
from tools.kyoushvi.windowed.lock import DEFAULT_LOCK_PATH

REPO_ROOT = Path(__file__).resolve().parents[3]
MEASURE_SCRIPT = Path(__file__).resolve().parent / "measure.py"
RUNNER_SCRIPT = Path(__file__).resolve().parent / "runner.py"

DEFAULT_BLENDER = wcommon.DEFAULT_BLENDER
DEFAULT_BENCH_DIR = wcommon.DEFAULT_RUNS_ROOT / "bench"
DEFAULT_CSV_PATH = DEFAULT_BENCH_DIR / "bench.csv"
BENCH_CSV_ENV = "ANIMATE_BENCH_CSV"
FAULTS_ENV = "ANIMATE_BENCH_FAULTS"

ALL_CASES = wcommon.ALL_CASES
CORE_CASES = wcommon.CORE_CASES
DEFAULT_FRAMES = (450, 900, 1800)
QUICK_CASES = ("WUTHERING_WAVES",)
QUICK_FRAMES = (450,)
DEFAULT_REGRESSION_PCT = 0.20

CSV_COLUMNS = (
    "timestamp",
    "commit",
    "commit_short",
    "branch",
    "dirty",
    "blender_version",
    "character",
    "game",
    "frames",
    "make_spring_ms_per_frame",
    "auto_rebake_s",
    "make_walk_s",
    "copy_motion_ms_per_frame",
    "sidebar_draw_ms",
    "activity_draw_ms",
    "full_look_fps",
    "smooth_full_look_fps",
    "fast_preview_fps",
    "auto_switch_s",
    "preview_450_s",
    "setup_s",
    "setup_longest_stall_s",
    "vram_delta_mb",
    "render_s_per_frame",
    "fault",
)

# metric -> (direction: "lower" | "higher", abs_noise_floor, unit)
# Floor prevents tiny sub-millisecond jitter from false-alarming while guaranteeing an injected
# 50 ms sleep (per frame in spring/copy/render or single-shot in walk/sidebar/activity/auto) is always flagged.
METRICS = {
    "make_spring_ms_per_frame": ("lower", 2.0, "ms/f"),
    "auto_rebake_s": ("lower", 0.25, "s"),
    "make_walk_s": ("lower", 0.03, "s"),
    "copy_motion_ms_per_frame": ("lower", 2.0, "ms/f"),
    "sidebar_draw_ms": ("lower", 1.0, "ms"),
    "activity_draw_ms": ("lower", 0.25, "ms"),
    "full_look_fps": ("higher", 1.0, "fps"),
    "smooth_full_look_fps": ("higher", 1.5, "fps"),
    "fast_preview_fps": ("higher", 2.0, "fps"),
    "auto_switch_s": ("lower", 0.03, "s"),
    "preview_450_s": ("lower", 3.0, "s"),
    "setup_s": ("lower", 3.0, "s"),
    "setup_longest_stall_s": ("lower", 0.2, "s"),
    "vram_delta_mb": ("lower", 64.0, "MiB"),
    "render_s_per_frame": ("lower", 0.25, "s/f"),
}

_FAULT_ALIASES = {
    "sleep": "sleep-spring",
    "sleep-spring": "sleep-spring",
    "sleep-rebake": "sleep-rebake",
    "sleep-walk": "sleep-walk",
    "sleep-copy": "sleep-copy",
    "sleep-sidebar": "sleep-sidebar",
    "sleep-activity": "sleep-activity",
    "sleep-auto": "sleep-auto",
    "sleep-render": "sleep-render",
    "sleep-setup": "sleep-setup",
}
_BUDGET_FAULT_ALIASES = {"budget", "break-budget"}

_COPY_PARTNERS = {
    "WUTHERING_WAVES": "ARKNIGHTS_ENDFIELD",
    "ARKNIGHTS_ENDFIELD": "WUTHERING_WAVES",
    "NEVERNESS_TO_EVERNESS": "WUTHERING_WAVES",
}


def default_csv_path(explicit=None):
    """Resolve bench CSV path from --csv, ANIMATE_BENCH_CSV, or E:/Keshii/Dev/test-runs/bench/bench.csv."""
    if explicit is not None and str(explicit).strip():
        return Path(explicit).resolve()
    env_csv = os.environ.get(BENCH_CSV_ENV, "").strip()
    if env_csv:
        return Path(env_csv).resolve()
    return DEFAULT_CSV_PATH


def default_output_dir(repo_root=REPO_ROOT, base=DEFAULT_BENCH_DIR):
    """Default per-commit run directory outside the repo: E:/Keshii/Dev/test-runs/bench/runs/<short-head>."""
    short = wcommon.git_stamp(repo_root).get("short") or "nogit"
    return Path(base) / "runs" / short


def partner_case_for(case_key):
    """Real-character source rig paired with `case_key` for Copy Motion benchmarking."""
    return _COPY_PARTNERS.get(case_key, "WUTHERING_WAVES")


def parse_faults(raw_faults):
    """Parse seeded benchmark fault specs (e.g. 'sleep:50', 'sleep-sidebar:50', 'budget:sidebar_draw_ms').

    Returns a list of (canonical_kind, value) tuples: float ms for sleep faults, or canonical spec
    string for 'budget' faults. Raises ValueError on invalid specs.
    """
    from tools.kyoushvi.bench import budgets

    parsed = []
    if not raw_faults:
        return parsed
    items = [raw_faults] if isinstance(raw_faults, str) else list(raw_faults)
    for item in items:
        for token in str(item).split(","):
            spec = token.strip()
            if not spec:
                continue
            if ":" not in spec:
                raise ValueError("bench fault requires <kind>:<value>, got %r" % spec)
            raw_kind, raw_val = spec.split(":", 1)
            kind_key = raw_kind.strip().lower()
            if kind_key in _BUDGET_FAULT_ALIASES:
                metric, override = budgets.parse_budget_fault_spec(raw_val)
                if override is None:
                    val_str = metric
                else:
                    num = ("%d" % int(override)) if float(override).is_integer() else ("%g" % float(override))
                    val_str = "%s=%s" % (metric, num)
                parsed.append(("budget", val_str))
                continue
            kind = _FAULT_ALIASES.get(kind_key)
            if kind is None:
                known = sorted(list(_FAULT_ALIASES) + list(_BUDGET_FAULT_ALIASES))
                raise ValueError("unknown bench fault kind %r (known: %s)" % (raw_kind, ", ".join(known)))
            try:
                ms = float(raw_val.strip())
            except ValueError as exc:
                raise ValueError("bench fault %r has non-numeric ms %r" % (spec, raw_val)) from exc
            if ms < 0.0:
                raise ValueError("bench fault %r must be >= 0 ms" % spec)
            parsed.append((kind, ms))
    return parsed


def format_faults(faults):
    """Canonical comma-separated string for a parsed fault list."""
    parts = []
    for kind, val in faults:
        if kind == "budget":
            parts.append("budget:%s" % val)
        else:
            num = ("%d" % int(val)) if float(val).is_integer() else ("%.2f" % float(val))
            parts.append("%s:%s" % (kind, num))
    return ",".join(parts)


def _to_float(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in ("none", "nan", "null", "n/a"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def read_csv_rows(csv_path):
    """Read existing CSV rows as a list of dicts (empty list if file does not exist yet)."""
    path = Path(csv_path)
    if not path.is_file():
        return []
    with open(path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader if row]


def _serialize_row(row):
    serialized = {}
    for col in CSV_COLUMNS:
        val = row.get(col, "")
        serialized[col] = "" if val is None else val
    return serialized


def append_csv_rows(csv_path, rows):
    """Append `rows` to `csv_path`, upgrading legacy P0-08 headers atomically if new columns were added."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    has_data = path.is_file() and path.stat().st_size > 0
    if has_data:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
        if header != list(CSV_COLUMNS):
            existing = read_csv_rows(path)
            tmp_path = path.with_name(path.name + ".tmp")
            with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for old_row in existing:
                    writer.writerow(_serialize_row(old_row))
                for new_row in rows:
                    writer.writerow(_serialize_row(new_row))
            os.replace(tmp_path, path)
            return

    with open(path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        if not has_data:
            writer.writeheader()
        for row in rows:
            writer.writerow(_serialize_row(row))


def find_previous_row(rows, character, frames, *, exclude_faulted=True):
    """Return the most recent row matching `(character, frames)` (skipping faulted rows by default)."""
    target_char = str(character).strip().lower()
    target_frames = str(int(frames))
    for row in reversed(rows):
        if str(row.get("character", "")).strip().lower() != target_char:
            continue
        if str(row.get("frames", "")).strip() != target_frames:
            continue
        if exclude_faulted and str(row.get("fault", "")).strip():
            continue
        return row
    return None


def compare_against_previous(current_row, previous_row, rel_threshold=DEFAULT_REGRESSION_PCT):
    """Compare `current_row` against `previous_row` and return a list of flagged regression dicts."""
    if not previous_row:
        return []
    regressions = []
    for metric, (direction, abs_floor, unit) in METRICS.items():
        prev_val = _to_float(previous_row.get(metric))
        curr_val = _to_float(current_row.get(metric))
        if prev_val is None or curr_val is None:
            continue
        # A 0.0 MiB nvidia-smi delta happens when the 4 GB GPU is already at the WDDM ceiling;
        # it is not a real 0 MiB baseline (absolute < 3276.8 MiB budget still applies).
        if metric == "vram_delta_mb" and (prev_val <= 0.0 or curr_val <= 0.0):
            continue
        if direction == "lower":
            delta = curr_val - prev_val
            if delta <= abs_floor:
                continue
            pct = (delta / prev_val) if prev_val > 0.0 else float("inf")
            if pct > rel_threshold:
                regressions.append({
                    "metric": metric,
                    "direction": direction,
                    "prev": prev_val,
                    "curr": curr_val,
                    "delta": round(delta, 4),
                    "pct": round(pct * 100.0, 1) if prev_val > 0.0 else 999.9,
                    "unit": unit,
                    "detail": "%s regressed: %.3f -> %.3f %s (+%.3f %s, +%.1f%% > %.0f%%)" % (
                        metric, prev_val, curr_val, unit, delta, unit,
                        (pct * 100.0) if prev_val > 0.0 else 999.9, rel_threshold * 100.0,
                    ),
                })
        else:
            delta = prev_val - curr_val
            if delta <= abs_floor or prev_val <= 0.0:
                continue
            pct = delta / prev_val
            if pct > rel_threshold:
                regressions.append({
                    "metric": metric,
                    "direction": direction,
                    "prev": prev_val,
                    "curr": curr_val,
                    "delta": round(-delta, 4),
                    "pct": round(-pct * 100.0, 1),
                    "unit": unit,
                    "detail": "%s regressed: %.2f -> %.2f %s (-%.2f %s, -%.1f%% > %.0f%%)" % (
                        metric, prev_val, curr_val, unit, delta, unit, pct * 100.0, rel_threshold * 100.0,
                    ),
                })
    return regressions


__all__ = [
    "ALL_CASES",
    "BENCH_CSV_ENV",
    "CORE_CASES",
    "CSV_COLUMNS",
    "DEFAULT_BENCH_DIR",
    "DEFAULT_BLENDER",
    "DEFAULT_CSV_PATH",
    "DEFAULT_FRAMES",
    "DEFAULT_LOCK_PATH",
    "DEFAULT_REGRESSION_PCT",
    "FAULTS_ENV",
    "MEASURE_SCRIPT",
    "METRICS",
    "QUICK_CASES",
    "QUICK_FRAMES",
    "REPO_ROOT",
    "RUNNER_SCRIPT",
    "append_csv_rows",
    "compare_against_previous",
    "default_csv_path",
    "default_output_dir",
    "find_previous_row",
    "format_faults",
    "parse_faults",
    "partner_case_for",
    "read_csv_rows",
]
