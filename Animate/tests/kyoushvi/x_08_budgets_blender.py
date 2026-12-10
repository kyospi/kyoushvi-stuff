# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-08 headless Blender fast budget gate (ROADMAP-10 X-08; finding PERF-08).

Spec: docs/kyoushvi/specs/X-08.md.
Runs inside --tier fast (no window, no GPU, a few seconds):
- B1: Fast synthetic subset of scorecard & Phase 3 budgets is GREEN on current checkout
      (sidebar <= 3 ms, Activity <= 1 ms, rig_panels <= 0.2 ms, shader cache 0 globs,
      X-01 synthetic 900-frame partial re-bake <= 2.0 s, Auto switch < 0.3 s,
      Make Walk <= 60 s, non-XIYAG setup stall <= 2.0 s).
- B2: Seeded broken-budget timing fault (`sleep-sidebar:10`, `sleep-activity:5`) turns the gate RED.
- B3: Seeded explicit budget-breach fault (`budget:auto_switch_s`) turns the gate RED.
- B4: Seeded regression fault (`sleep:50`) turns the gate RED on both >20% regression and X-01 re-bake budget.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_08_budgets_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import addon_utils

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WORK = Path(tempfile.mkdtemp(prefix="x08_blender_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

check(
    "X-08 add-on loaded from this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)

try:
    from tools.kyoushvi.bench import budgets, fast_check
    has_modules = True
except ImportError as exc:
    budgets = None
    fast_check = None
    has_modules = False
    check("X-08 tools.kyoushvi.bench.budgets and fast_check exist", False, str(exc))

if not has_modules:
    sys.exit(1)

check("X-08 tools.kyoushvi.bench.budgets and fast_check exist", True, str(Path(budgets.__file__).resolve()))

from setup_wizard.kyoushvi import animate_ui  # noqa: E402

original_sidebar_draw = animate_ui.KYOUSHVI_PT_Animate.__dict__.get("draw")   # sleep-sidebar wraps it (section 2)

# 1. Clean fast synthetic budget check must be GREEN on current checkout
clean_out = fast_check.run_fast_budgets()
clean_row = clean_out["row"]
clean_verdict = clean_out["verdict"]

for item in clean_verdict["budget_checks"]:
    check(
        "X-08 fast budget %s (%s)" % (item["budget_id"], item["source"]),
        item["ok"],
        item["detail"],
    )

check(
    "X-08 fast synthetic subset is GREEN overall (0 budget failures)",
    clean_verdict["ok"] and len(clean_verdict["budget_checks"]) >= 8,
    "checks=%d failures=%d elapsed=%.2fs" % (
        len(clean_verdict["budget_checks"]),
        len(clean_verdict["budget_failures"]),
        clean_out["elapsed_s"],
    ),
)

# 2. Seeded broken-budget timing fault: sleep-sidebar:10 -> sidebar_draw_ms > 3.0 ms -> RED
sb_fault = fast_check.run_fast_budgets(faults=["sleep-sidebar:10"], only=("sidebar",))
sb_failed = [f["metric"] for f in sb_fault["verdict"]["budget_failures"]]
check(
    "X-08 seeded sleep-sidebar:10 breaks sidebar_draw_ms <= 3.0 ms budget (RED)",
    not sb_fault["verdict"]["ok"] and "sidebar_draw_ms" in sb_failed,
    "sidebar_draw_ms=%.3f ms failed=%s" % (sb_fault["row"].get("sidebar_draw_ms", -1.0), sb_failed),
)

# 3. Seeded broken-budget timing fault: sleep-activity:5 -> activity_draw_ms > 1.0 ms -> RED
act_fault = fast_check.run_fast_budgets(faults=["sleep-activity:5"], only=("activity",))
act_failed = [f["metric"] for f in act_fault["verdict"]["budget_failures"]]
check(
    "X-08 seeded sleep-activity:5 breaks activity_draw_ms <= 1.0 ms budget (RED)",
    not act_fault["verdict"]["ok"] and "activity_draw_ms" in act_failed,
    "activity_draw_ms=%.3f ms failed=%s" % (act_fault["row"].get("activity_draw_ms", -1.0), act_failed),
)

# 4. Seeded explicit broken-budget fault: budget:auto_switch_s -> auto_switch_s >= 0.3 s -> RED
auto_fault = fast_check.run_fast_budgets(faults=["budget:auto_switch_s"], only=("auto_switch",))
auto_failed = [f["metric"] for f in auto_fault["verdict"]["budget_failures"]]
check(
    "X-08 seeded budget:auto_switch_s breaks auto_switch_s < 0.3 s budget (RED)",
    not auto_fault["verdict"]["ok"] and "auto_switch_s" in auto_failed,
    "auto_switch_s=%s failed=%s" % (auto_fault["row"].get("auto_switch_s"), auto_failed),
)

# 5. Seeded regression fault: sleep:50 against clean baseline -> RED on both >20% regression & X-01 re-bake budget
reg_fault = fast_check.run_fast_budgets(
    faults=["sleep:50"],
    only=("rebake",),
    baseline_rows=[clean_row],
)
reg_metrics = [r["metric"] for r in reg_fault["verdict"]["regressions"]]
rebake_budget_failed = [f["metric"] for f in reg_fault["verdict"]["budget_failures"]]
check(
    "X-08 seeded sleep:50 triggers >20% regression and breaks X-01 2.0 s re-bake budget (RED)",
    (not reg_fault["verdict"]["ok"])
    and ("auto_rebake_s" in reg_metrics)
    and ("auto_rebake_s" in rebake_budget_failed),
    "clean=%.3fs fault=%.3fs regs=%s budget_fail=%s" % (
        clean_row.get("auto_rebake_s", -1.0),
        reg_fault["row"].get("auto_rebake_s", -1.0),
        reg_metrics,
        rebake_budget_failed,
    ),
)

# 6. Verify hooks restored cleanly after all faults (sidebar redraw is fast again). A busy machine only ever adds
# time: in the second W-11 gate (5 Dec 2026) the median here was 4.178 ms while the laptop was in use, against
# 0.961 ms in the gate before with the same add-on code. So the redraw is measured up to three times and the first
# within budget counts; a sleep-sidebar:10 hook left in place stays over 10 ms every time. The panel's draw must
# also be the original function again.
after_sidebar_ms = []
for _attempt in range(3):
    after_sb = fast_check.run_fast_budgets(only=("sidebar",))
    after_sidebar_ms.append(after_sb["row"].get("sidebar_draw_ms", -1.0))
    if after_sb["verdict"]["ok"]:
        break
sidebar_draw_restored = animate_ui.KYOUSHVI_PT_Animate.__dict__.get("draw") is original_sidebar_draw
check(
    "X-08 sidebar redraw returns <= 3.0 ms after fault restoration",
    after_sb["verdict"]["ok"] and sidebar_draw_restored,
    "sidebar_draw_ms=%s (up to 3 tries, the first within budget counts), draw restored=%s" % (
        after_sidebar_ms, sidebar_draw_restored),
)

failed = [name for name, ok in RESULTS if not ok]
print("X-08 blender: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
sys.exit(1 if failed else 0)
