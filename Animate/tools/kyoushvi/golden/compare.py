# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Compare a golden build against the baseline manifest and report metric deltas (ROADMAP-10 P0-05).

    python tools/kyoushvi/golden/compare.py <candidate_dir_or_manifest>
    python tools/kyoushvi/golden/compare.py <candidate> --baseline tools/kyoushvi/golden/manifest.json --out <dir>

Exit code 0 when every expected golden exists, succeeded, and matches the baseline content and
metrics hashes; exit code 1 when any golden changed, failed, is missing, or was newly added.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.golden import common  # noqa: E402


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def metric_deltas(before_summary, after_summary, eps=1e-6):
    """Return {metric: {before, after, delta, pct}} for metrics whose value changed."""
    deltas = {}
    before = before_summary or {}
    after = after_summary or {}
    for key in sorted(set(before.keys()) | set(after.keys())):
        old_val = before.get(key)
        new_val = after.get(key)
        if _is_number(old_val) and _is_number(new_val):
            diff = float(new_val) - float(old_val)
            if abs(diff) <= eps:
                continue
            pct = (diff / abs(float(old_val)) * 100.0) if abs(float(old_val)) > 1e-12 else None
            deltas[key] = {
                "before": round(float(old_val), 6),
                "after": round(float(new_val), 6),
                "delta": round(diff, 6),
                "pct": round(pct, 2) if pct is not None else None,
            }
        elif old_val != new_val:
            deltas[key] = {"before": old_val, "after": new_val, "delta": None, "pct": None}
    return deltas


def compare_manifests(baseline, candidate):
    """Compare two schema v1 golden manifests and return a structured comparison report."""
    base_entries = (baseline or {}).get("entries") or {}
    cand_entries = (candidate or {}).get("entries") or {}
    base_keys = set(base_entries.keys())
    cand_keys = set(cand_entries.keys())

    missing = sorted(base_keys - cand_keys)
    added = sorted(cand_keys - base_keys)
    unchanged = []
    changed = []
    failed = []

    for key in sorted(base_keys & cand_keys):
        b = base_entries[key]
        c = cand_entries[key]
        if c.get("status") != "ok":
            failed.append({"id": key, "status": c.get("status"), "error": c.get("error", "")})
            continue
        content_same = b.get("content_hash") == c.get("content_hash")
        metrics_same = b.get("metrics_hash") == c.get("metrics_hash")
        if content_same and metrics_same:
            unchanged.append(key)
        else:
            changed.append({
                "id": key,
                "character": c.get("character"),
                "clip": c.get("clip"),
                "fps": c.get("fps"),
                "content_changed": not content_same,
                "metrics_changed": not metrics_same,
                "content_hash_before": b.get("content_hash"),
                "content_hash_after": c.get("content_hash"),
                "metrics_hash_before": b.get("metrics_hash"),
                "metrics_hash_after": c.get("metrics_hash"),
                "metric_deltas": metric_deltas(b.get("summary"), c.get("summary")),
            })

    for key in added:
        if cand_entries[key].get("status") != "ok":
            failed.append({"id": key, "status": cand_entries[key].get("status"),
                           "error": cand_entries[key].get("error", "")})

    ok = not (missing or added or changed or failed)
    ref = (candidate or {}).get("reference_clips") or (baseline or {}).get("reference_clips") or (
        common.reference_clips_hook()
    )
    return {
        "schema": common.SCHEMA_VERSION,
        "ok": ok,
        "baseline_git": (baseline or {}).get("git") or {},
        "candidate_git": (candidate or {}).get("git") or {},
        "candidate_faults": list((candidate or {}).get("faults") or []),
        "reference_clips": ref,
        "counts": {
            "baseline": len(base_keys),
            "candidate": len(cand_keys),
            "unchanged": len(unchanged),
            "changed": len(changed),
            "missing": len(missing),
            "added": len(added),
            "failed": len(failed),
        },
        "unchanged": unchanged,
        "changed": changed,
        "missing": missing,
        "added": added,
        "failed": failed,
    }


def _fmt_delta(metric, info):
    if info.get("delta") is None:
        return "%s: %r -> %r" % (metric, info.get("before"), info.get("after"))
    sign = "+" if info["delta"] >= 0 else ""
    pct = (" (%s%.1f%%)" % (sign, info["pct"])) if info.get("pct") is not None else ""
    return "%s: %.4g -> %.4g (%s%.4g%s)" % (metric, info["before"], info["after"], sign, info["delta"], pct)


def render_markdown(report):
    """Render a short human-readable comparison report (Indonesian headings for Kyoushvi)."""
    counts = report["counts"]
    verdict = "HIJAU (identik)" if report["ok"] else "BERUBAH / MERAH"
    base_short = (report.get("baseline_git") or {}).get("short") or "?"
    cand_short = (report.get("candidate_git") or {}).get("short") or "?"
    lines = [
        "# Laporan Compare Golden Suite (P0-05)",
        "",
        "**Hasil: %s** — baseline `%s` vs kandidat `%s`." % (verdict, base_short, cand_short),
        "- Total: %d identik, %d berubah, %d hilang, %d baru, %d gagal." % (
            counts["unchanged"], counts["changed"], counts["missing"], counts["added"], counts["failed"],
        ),
    ]
    if report.get("candidate_faults"):
        lines.append("- Suntikan fault aktif: `%s`." % ", ".join(report["candidate_faults"]))
    ref = report.get("reference_clips") or {}
    lines.append("- Klip acuan Kyoushvi (D-13): **%s**." % ref.get("status", "belum ada"))

    if report["failed"]:
        lines += ["", "## Gagal bangun", ""]
        for item in report["failed"]:
            lines.append("- `%s`: status=%s (%s)" % (item["id"], item.get("status"), item.get("error") or ""))

    if report["changed"]:
        lines += ["", "## Golden berubah", "", "| Golden | Hash | Delta metrik |", "|---|---|---|"]
        for item in report["changed"]:
            which = []
            if item["content_changed"]:
                which.append("content")
            if item["metrics_changed"]:
                which.append("metrics")
            deltas = item.get("metric_deltas") or {}
            delta_text = "; ".join(_fmt_delta(m, d) for m, d in list(deltas.items())[:6]) or "(tanpa delta skalar)"
            if len(deltas) > 6:
                delta_text += " (+%d lagi)" % (len(deltas) - 6)
            lines.append("| `%s` | %s | %s |" % (item["id"], "+".join(which), delta_text))

    if report["missing"]:
        lines += ["", "## Hilang dari kandidat", ""]
        lines += ["- `%s`" % key for key in report["missing"]]

    if report["added"]:
        lines += ["", "## Baru di kandidat (belum ada di baseline)", ""]
        lines += ["- `%s`" % key for key in report["added"]]

    return "\n".join(lines) + "\n"


def write_report(report, out_dir):
    """Write compare_report.json and compare_report.md into `out_dir`."""
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    json_path = dest / "compare_report.json"
    md_path = dest / "compare_report.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare a golden suite build against the baseline manifest.")
    parser.add_argument("candidate", help="Candidate golden build directory or manifest.json")
    parser.add_argument("--baseline", default=str(common.REPO_MANIFEST_PATH),
                        help="Baseline manifest.json (default: tools/kyoushvi/golden/manifest.json)")
    parser.add_argument("--out", default=None, help="Optional folder to write compare_report.json and .md")
    options = parser.parse_args(argv)

    try:
        baseline = common.load_manifest(options.baseline)
    except (OSError, ValueError) as exc:
        print("golden compare: cannot load baseline %s: %s" % (options.baseline, exc), file=sys.stderr)
        return 2
    try:
        candidate = common.load_manifest(options.candidate)
    except (OSError, ValueError) as exc:
        print("golden compare: cannot load candidate %s: %s" % (options.candidate, exc), file=sys.stderr)
        return 2

    report = compare_manifests(baseline, candidate)
    if options.out:
        json_path, md_path = write_report(report, options.out)
        print("golden compare: wrote %s and %s" % (json_path, md_path))

    counts = report["counts"]
    print(
        "golden compare: %s (unchanged=%d changed=%d missing=%d added=%d failed=%d)"
        % ("OK" if report["ok"] else "CHANGED", counts["unchanged"], counts["changed"],
           counts["missing"], counts["added"], counts["failed"])
    )
    for item in report["changed"][:20]:
        deltas = ", ".join(_fmt_delta(m, d) for m, d in list((item.get("metric_deltas") or {}).items())[:4])
        print("  CHANGED %s: %s" % (item["id"], deltas or "hash changed"))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
