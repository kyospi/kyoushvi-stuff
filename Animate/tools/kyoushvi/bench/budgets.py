# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Scorecard and Phase 3 performance budgets as gate assertions (ROADMAP-10 X-08; PERF-08).

Single source of truth for every Animate performance budget from docs/kyoushvi/STATUS.md and
docs/kyoushvi/ROADMAP-10.md (Phase 3 X-01..X-07). Every threshold is a literal tied to its
source row (never imported from setup_wizard). Pure Python; no bpy import at module load.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class BudgetSpec:
    id: str
    metric: str
    op: str            # "<=", "<", or ">="
    limit: float
    unit: str
    source: str        # ROADMAP-10 / STATUS.md row + audit finding
    tier: str          # "fast", "bench", or "both"
    characters: tuple = ()   # empty => applies to every character
    frames: tuple = ()       # empty => applies to every frame count
    note: str = ""

    def matches(self, *, tier=None, character=None, frames=None):
        if tier is not None and self.tier != "both" and self.tier != tier:
            return False
        if self.characters and character is not None:
            wanted = {c.lower() for c in self.characters}
            if str(character).strip().lower() not in wanted:
                return False
        if self.frames and frames is not None:
            try:
                f_int = int(frames)
            except (TypeError, ValueError):
                return False
            if f_int not in self.frames:
                return False
        return True

    def check(self, value):
        val = float(value)
        if self.op == "<=":
            return val <= self.limit
        if self.op == "<":
            return val < self.limit
        if self.op == ">=":
            return val >= self.limit
        raise ValueError("Unsupported budget operator %r" % self.op)

    def violating_value(self):
        """Deterministic value guaranteed to violate this budget (used by seeded --fault budget:<metric>)."""
        if self.op in ("<=", "<"):
            if self.limit <= 0:
                return 2.0
            return round(self.limit * 2.0 + (0.1 if self.limit < 1.0 else 1.0), 4)
        if self.op == ">=":
            return round(max(0.0, self.limit * 0.5 - 1.0), 4)
        raise ValueError("Unsupported budget operator %r" % self.op)


# Single table of every Scorecard and Phase 3 performance budget (ROADMAP-10 X-08, PERF-08).
# Thresholds are literals copied from STATUS.md and ROADMAP-10.md / specs X-01..X-07.
BUDGETS = (
    BudgetSpec(
        id="sidebar_draw_ms",
        metric="sidebar_draw_ms",
        op="<=",
        limit=3.0,
        unit="ms",
        source="ROADMAP X-03 (PERF-07)",
        tier="both",
        note="Full Animate sidebar redraw (1800f spring synthetic and windowed bench) <= 3.0 ms.",
    ),
    BudgetSpec(
        id="activity_draw_ms",
        metric="activity_draw_ms",
        op="<=",
        limit=1.0,
        unit="ms",
        source="STATUS X-04 / L-drawcost (PERF-10)",
        tier="both",
        note="Activity panel redraw with cached VRAM estimate <= 1.0 ms.",
    ),
    BudgetSpec(
        id="rig_panels_no_change_ms",
        metric="rig_panels_no_change_ms",
        op="<=",
        limit=0.2,
        unit="ms",
        source="ROADMAP X-03 (PERF-14)",
        tier="fast",
        note="rig_panels.tidy_rig_panels() skip-scan when Panel subclass count is unchanged <= 0.2 ms.",
    ),
    BudgetSpec(
        id="shader_redraw_globs",
        metric="shader_redraw_globs",
        op="<=",
        limit=0,
        unit="calls",
        source="ROADMAP X-03b (PERF-07)",
        tier="fast",
        note="0 disk glob/listdir calls across 20 cached shader redraws.",
    ),
    BudgetSpec(
        id="auto_rebake_s_synthetic",
        metric="auto_rebake_s",
        op="<=",
        limit=2.0,
        unit="s",
        source="ROADMAP X-01 (PERF-04)",
        tier="fast",
        characters=("Hero", "Hero900"),
        frames=(900,),
        note="Synthetic 900-frame shot + ~104-frame Make Walk partial causal re-bake <= 2.0 s "
             "(real Changli ~12 s is guarded by the <= 20% regression gate).",
    ),
    BudgetSpec(
        id="auto_switch_s",
        metric="auto_switch_s",
        op="<",
        limit=0.3,
        unit="s",
        source="ROADMAP X-02 (PERF-03)",
        tier="both",
        note="Auto Fast on Play (play->Fast and stop->Full max switch time) < 0.3 s.",
    ),
    BudgetSpec(
        id="preview_450_s",
        metric="preview_450_s",
        op="<=",
        limit=90.0,
        unit="s",
        source="ROADMAP X-02 (PRODUCT-14)",
        tier="bench",
        characters=("Changli", "Yvonne", "Nanally"),
        note="One-click 50% viewport Preview Video MP4 (450 frames + Song) <= 90 s.",
    ),
    BudgetSpec(
        id="smooth_full_look_fps",
        metric="smooth_full_look_fps",
        op=">=",
        limit=15.0,
        unit="fps",
        source="ROADMAP X-02 (PERF-03)",
        tier="bench",
        characters=("Changli", "Yvonne", "Nanally"),
        note="Smooth Full Look viewport playback >= 15 fps on RTX 3050 4 GB (X-02 ceiling fallback from 24 fps).",
    ),
    BudgetSpec(
        id="make_walk_s",
        metric="make_walk_s",
        op="<=",
        limit=60.0,
        unit="s",
        source="STATUS Scorecard (Q-01)",
        tier="both",
        note="Usable walk cycle generated in <= 1 minute.",
    ),
    BudgetSpec(
        id="setup_s",
        metric="setup_s",
        op="<=",
        limit=180.0,
        unit="s",
        source="STATUS Scorecard (S1-11)",
        tier="bench",
        characters=("Changli", "Yvonne", "Nanally"),
        note="One-click character setup finishes in <= 3 minutes.",
    ),
    BudgetSpec(
        id="setup_non_xiyag_stall_s",
        metric="setup_non_xiyag_stall_s",
        op="<=",
        limit=2.0,
        unit="s",
        source="ROADMAP X-07 (PERF-13)",
        tier="fast",
        note="Main-thread after_setup_rigs stall on non-XIYAG characters (and deferred XIYAG pre-tick) <= 2.0 s.",
    ),
    BudgetSpec(
        id="vram_delta_mb",
        metric="vram_delta_mb",
        op="<",
        limit=3276.8,
        unit="MiB",
        source="ROADMAP X-04 (PERF-10)",
        tier="bench",
        characters=("Changli", "Yvonne", "Nanally"),
        note="Peak GPU VRAM delta stays below the 3.2 GB budget (3276.8 MiB) on RTX 3050 4 GB.",
    ),
    BudgetSpec(
        id="fast_preview_fps",
        metric="fast_preview_fps",
        op=">=",
        limit=24.0,
        unit="fps",
        source="STATUS Scorecard (S1-90)",
        tier="bench",
        characters=("Changli", "Yvonne"),
        note="Fast preview viewport playback >= 24 fps on Changli & Yvonne "
             "(Nanally ~16.6 fps is a known NTE diffuse-texture gap in STATUS.md; guarded by <= 20% regression).",
    ),
)

BUDGET_METRICS = frozenset(b.metric for b in BUDGETS)
BUDGET_BY_ID = {b.id: b for b in BUDGETS}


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


def budgets_for(*, tier=None, character=None, frames=None):
    """Return tuple of BudgetSpec entries matching the given tier, character, and frame count."""
    return tuple(b for b in BUDGETS if b.matches(tier=tier, character=character, frames=frames))


def parse_budget_fault_spec(raw_spec):
    """Parse `<metric_or_id>[=<numeric_value>]` for --fault budget:... -> (metric, override_float | None)."""
    spec = str(raw_spec or "").strip()
    if not spec:
        raise ValueError("budget fault requires <metric>[=<value>]")
    if "=" in spec:
        name, raw_val = spec.split("=", 1)
        name = name.strip()
        try:
            override = float(raw_val.strip())
        except ValueError as exc:
            raise ValueError("budget fault %r has non-numeric override %r" % (spec, raw_val)) from exc
    else:
        name = spec
        override = None

    if name in BUDGET_BY_ID:
        metric = BUDGET_BY_ID[name].metric
    elif name in BUDGET_METRICS:
        metric = name
    else:
        raise ValueError(
            "unknown budget metric %r (known: %s)" % (name, ", ".join(sorted(BUDGET_METRICS)))
        )
    return metric, override


def apply_budget_faults(row, faults):
    """Return a shallow copy of `row` with any `('budget', spec)` seeded faults applied."""
    out = dict(row)
    if not faults:
        return out
    for kind, payload in faults:
        if kind != "budget":
            continue
        metric, override = parse_budget_fault_spec(payload)
        if override is not None:
            out[metric] = override
        else:
            spec = next(b for b in BUDGETS if b.metric == metric)
            out[metric] = spec.violating_value()
    return out


def check_row(row, *, tier="bench", require_metrics=None):
    """Assert every applicable budget in `BUDGETS` against a single measured row.

    Returns a list of result dicts with keys:
    budget_id, metric, source, op, limit, actual, unit, ok, detail, character, frames.
    """
    character = row.get("character")
    frames = row.get("frames")
    required = set(require_metrics or ())
    results = []
    for spec in budgets_for(tier=tier, character=character, frames=frames):
        raw_val = row.get(spec.metric)
        val = _to_float(raw_val)
        if val is None:
            if spec.metric in required:
                results.append({
                    "budget_id": spec.id,
                    "metric": spec.metric,
                    "source": spec.source,
                    "op": spec.op,
                    "limit": spec.limit,
                    "actual": None,
                    "unit": spec.unit,
                    "ok": False,
                    "character": character,
                    "frames": frames,
                    "detail": "%s missing required value (budget %s %s %s; %s)" % (
                        spec.metric, spec.op, spec.limit, spec.unit, spec.source,
                    ),
                })
            continue
        ok = spec.check(val)
        results.append({
            "budget_id": spec.id,
            "metric": spec.metric,
            "source": spec.source,
            "op": spec.op,
            "limit": spec.limit,
            "actual": val,
            "unit": spec.unit,
            "ok": ok,
            "character": character,
            "frames": frames,
            "detail": "%s=%.4g %s (budget %s %g %s; %s)" % (
                spec.metric, val, spec.unit, spec.op, spec.limit, spec.unit, spec.source,
            ),
        })
    return results


def check_gate(rows, baseline_rows=(), *, tier="bench", rel_threshold=0.20, require_metrics=None):
    """Run the full X-08 gate on `rows`: absolute scorecard/Phase 3 budgets + >20% regression check."""
    from tools.kyoushvi.bench import common as bcommon

    budget_checks = []
    budget_failures = []
    regressions = []

    for row in rows:
        checks = check_row(row, tier=tier, require_metrics=require_metrics)
        budget_checks.extend(checks)
        budget_failures.extend(c for c in checks if not c["ok"])

        prev = bcommon.find_previous_row(
            baseline_rows, row.get("character", ""), row.get("frames", 0), exclude_faulted=True
        )
        if prev is not None:
            regs = bcommon.compare_against_previous(row, prev, rel_threshold=rel_threshold)
            for reg in regs:
                regressions.append(dict(
                    reg,
                    character=row.get("character", ""),
                    frames=row.get("frames", 0),
                    prev_commit=prev.get("commit_short") or "prev",
                ))

    return {
        "ok": not budget_failures and not regressions and bool(rows),
        "budget_checks": budget_checks,
        "budget_failures": budget_failures,
        "regressions": regressions,
    }


def format_budget_table():
    """Human-readable markdown table of every budget in BUDGETS with its source row."""
    lines = [
        "| Budget ID | Metric | Threshold | Tier | Scope | Source |",
        "|---|---|---|---|---|---|",
    ]
    for spec in BUDGETS:
        scope_parts = []
        if spec.characters:
            scope_parts.append("/".join(spec.characters))
        if spec.frames:
            scope_parts.append(",".join("%df" % f for f in spec.frames))
        scope = " ".join(scope_parts) or "all"
        lines.append(
            "| %s | `%s` | %s %g %s | %s | %s | %s |"
            % (spec.id, spec.metric, spec.op, spec.limit, spec.unit, spec.tier, scope, spec.source)
        )
    return "\n".join(lines)


__all__ = [
    "BUDGETS",
    "BUDGET_BY_ID",
    "BUDGET_METRICS",
    "BudgetSpec",
    "apply_budget_faults",
    "budgets_for",
    "check_gate",
    "check_row",
    "format_budget_table",
    "parse_budget_fault_spec",
]
