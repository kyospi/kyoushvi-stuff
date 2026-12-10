# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-08 morning report: turn the nightly run_all summaries into a short Indonesian Markdown page.

Called by tools/kyoushvi/nightly.ps1; spec docs/kyoushvi/specs/L-tools.md.

    python tools/kyoushvi/nightly_report.py --full <summary.json> --bench <summary.json> --hooks <hooks.json>
        --out reports/nightly/laporan-<date>.md [--date yyyy-mm-dd]

Red rows come first, then bench regressions, then the hook steps (golden suite, review pack), then the green rows.
Exit code 0 when everything is green, 1 when anything is red.
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

RED = ("fail", "timeout", "error")
STATUS_ID = {"fail": "GAGAL", "timeout": "WAKTU HABIS", "error": "ERROR", "pass": "lulus", "skipped": "dilewati"}
HOOK_ID = {"missing": "belum ada (hook di nightly.ps1)", "pass": "lulus", "fail": "GAGAL", "skipped": "dilewati"}
MAX_CHECKS = 3


def load(path):
    """A run_all summary dict, None when the file is missing or broken (the step did not finish)."""
    if not path:
        return None
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("nightly_report: cannot read %s: %s" % (path, exc), file=sys.stderr)
        return None


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ").strip()


def _duration(seconds):
    minutes = int(round((seconds or 0) / 60.0))
    return "%d j %d m" % divmod(minutes, 60) if minutes >= 60 else "%d m" % minutes


def regressions(bench):
    """FAIL lines of the bench tier that name a regression (> 20 % against the last clean bench row)."""
    found = []
    for entry in (bench or {}).get("items", []):
        found.extend(check for check in entry.get("failed_checks", []) if "regress" in check.lower())
    return found


def is_red(full, bench, hooks):
    if full is None or full.get("exit_code") != 0:
        return True
    if bench is not None and bench.get("exit_code") != 0:
        return True
    return any(hook.get("status") == "fail" for hook in hooks)


def render(full, bench, hooks, date=None, bench_skipped=False):
    date = date or datetime.date.today().isoformat()
    red = is_red(full, bench, hooks) or (bench is None and not bench_skipped)
    tiers = [("penuh", full, False), ("bench", bench, bench_skipped)]
    rows = []
    for tier, data, _ in tiers:
        for entry in (data or {}).get("items", []):
            rows.append((tier, entry))
    red_rows = [(tier, entry) for tier, entry in rows if entry.get("status") in RED]
    green_rows = [(tier, entry) for tier, entry in rows if entry.get("status") == "pass"]
    skipped = sum(1 for _, entry in rows if entry.get("status") == "skipped")
    git = (full or bench or {}).get("git") or {}
    lines = ["# Laporan pagi Animate: %s" % date, ""]
    verdict = "MERAH" if red else "HIJAU"
    lines.append("**Hasil: %s**: %d merah, %d lulus, %d dilewati. Commit `%s` (%s)." % (
        verdict, len(red_rows), len(green_rows), skipped, git.get("short") or "?", git.get("branch") or "?"))
    for tier, data, was_skipped in tiers:
        if data is not None:
            lines.append("- Tes %s: %s, exit %s." % (tier, _duration(data.get("seconds")), data.get("exit_code")))
        elif was_skipped:
            lines.append("- Tes %s: dilewati (sengaja)." % tier)
        else:
            lines.append("- Tes %s: tidak ada hasil (proses berhenti atau gagal mulai): MERAH." % tier)
    lines += ["", "## Merah dulu", ""]
    if red_rows:
        lines += ["| Item | Tes | Status | Cek gagal | Log |", "|---|---|---|---|---|"]
        for tier, entry in red_rows:
            checks = entry.get("failed_checks", [])
            shown = "; ".join(_cell(check) for check in checks[:MAX_CHECKS]) or _cell(entry.get("reason", ""))
            if len(checks) > MAX_CHECKS:
                shown += " (+%d lagi)" % (len(checks) - MAX_CHECKS)
            lines.append("| %s | %s | %s | %s | %s |" % (_cell(entry.get("name")), tier,
                                                     STATUS_ID.get(entry.get("status"), entry.get("status")),
                                                     shown, _cell(entry.get("log") or "")))
    else:
        lines.append("Tidak ada yang merah.")
    lines += ["", "## Regresi bench (lebih lambat > 20 %)", ""]
    found = regressions(bench)
    if found:
        lines += ["- %s" % _cell(check) for check in found]
    elif bench is None:
        lines.append("Bench tidak jalan malam ini.")
    else:
        lines.append("Tidak ada regresi.")
    lines += ["", "## Golden suite dan review pack", ""]
    if hooks:
        lines += ["| Langkah | Hasil |", "|---|---|"]
        lines += ["| %s | %s |" % (_cell(hook.get("name")), HOOK_ID.get(hook.get("status"), hook.get("status")))
                  for hook in hooks]
    else:
        lines.append("Tidak ada langkah tambahan.")
    lines += ["", "## Catatan", ""]
    for tier, data, _ in tiers:
        if data is None:
            continue
        expected = data.get("expected_red") or {}
        if expected.get("checks"):
            lines.append("- %s: merah yang sudah diketahui (expected red): %d cek di %d temuan." % (
                tier, expected["checks"], len(expected.get("findings") or {})))
        for entry in expected.get("now_green") or []:
            lines.append("- %s: `%s` [%s] sudah hijau: hapus dari expected_red.json." % (
                tier, _cell(entry.get("check")), _cell(entry.get("finding"))))
    if lines[-1] == "":
        lines.append("Tidak ada.")
    lines += ["", "## Hijau", ""]
    if green_rows:
        lines += ["| Item | Tes | Detik |", "|---|---|---|"]
        lines += ["| %s | %s | %.0f |" % (_cell(entry.get("name")), tier, entry.get("seconds") or 0)
                  for tier, entry in green_rows]
    else:
        lines.append("Tidak ada.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the E-08 nightly morning report (Indonesian Markdown).")
    parser.add_argument("--full", help="run_all summary.json of the full tier")
    parser.add_argument("--bench", help="run_all summary.json of the bench tier")
    parser.add_argument("--bench-skipped", action="store_true", help="the bench tier was skipped on purpose")
    parser.add_argument("--hooks", help="JSON list of {name, status} for the hook steps")
    parser.add_argument("--out", required=True, help="Markdown file to write")
    parser.add_argument("--date", default=None)
    options = parser.parse_args(argv)
    hooks = load(options.hooks) or []
    full, bench = load(options.full), load(options.bench)
    text = render(full, bench, hooks, date=options.date, bench_skipped=options.bench_skipped)
    out = Path(options.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    red = is_red(full, bench, hooks) or (bench is None and not options.bench_skipped)
    print("nightly_report: %s -> %s" % ("MERAH" if red else "HIJAU", out))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
