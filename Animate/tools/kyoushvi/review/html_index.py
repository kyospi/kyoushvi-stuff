# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Static HTML review index builder and 2-screen layout budget meter (ROADMAP-10 P0-07, PRODUCT-07).

Renders tools/kyoushvi/review/template.html with embedded report JSON so the resulting `index.html`
opens directly in any browser with zero network requests and fits one feature (3 reference
characters) within <= 2 screens so Kyoushvi can review it in <= 2 minutes.
"""
import html
import json
import math
from pathlib import Path

from tools.kyoushvi.review import decision as review_decision

TEMPLATE_PATH = Path(__file__).resolve().parent / "template.html"

# Layout height estimates matching template.html CSS rules (px).
TOPBAR_PX = 52
TOOLBAR_PX = 48
BANNER_PX = 40
CARD_HEIGHT_PX = 620
GRID_GAP_PX = 10
MAX_COLUMNS = 3


def layout_budget(report):
    """Compute measurable density and review-time budget for one feature in the HTML index."""
    characters = report.get("characters") or []
    n_chars = len(characters)
    columns = min(MAX_COLUMNS, max(1, n_chars))
    rows = max(1, math.ceil(n_chars / columns)) if n_chars else 1
    media_per_char = 3  # 1 contact sheet + 1 turntable + 1 feature playblast
    media_per_feature = n_chars * media_per_char

    banner = 0 if (report.get("baseline") or {}).get("signed") else BANNER_PX
    total_px = TOPBAR_PX + TOOLBAR_PX + banner + rows * CARD_HEIGHT_PX + max(0, rows - 1) * GRID_GAP_PX
    screens_800 = round(total_px / 800.0, 2)
    screens_1080 = round(total_px / 1080.0, 2)
    # 3s playblast + 3s turntable per char (playable simultaneously across 3 columns) + ~15s glance/click
    review_seconds = int(15 + n_chars * 8)
    return {
        "characters": n_chars,
        "columns": columns,
        "rows_per_feature": rows,
        "media_per_feature": media_per_feature,
        "estimated_height_px": total_px,
        "estimated_screens_800px": screens_800,
        "estimated_screens_1080px": screens_1080,
        "estimated_review_seconds": review_seconds,
    }


def _safe_json_for_script(obj):
    """Serialize JSON safely for inline <script> embedding (escapes </script> sequences)."""
    return json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")


def render_html(report, existing_decision=None, template_path=TEMPLATE_PATH):
    """Fill template.html with `report` and optional `existing_decision`."""
    template = Path(template_path).read_text(encoding="utf-8")
    title = html.escape(str(report.get("change") or "pack"))
    return (
        template
        .replace("__TITLE__", title)
        .replace("__REPORT_JSON__", _safe_json_for_script(report))
        .replace("__DECISION_JSON__", _safe_json_for_script(existing_decision))
    )


def write_index(pack_dir, report, *, existing_decision=None):
    """Write `<pack_dir>/index.html` and return its Path."""
    target_dir = Path(pack_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    current_decision = existing_decision if existing_decision is not None else review_decision.load_decision(target_dir)
    content = render_html(report, existing_decision=current_decision)
    out_path = target_dir / "index.html"
    out_path.write_text(content, encoding="utf-8")
    return out_path
