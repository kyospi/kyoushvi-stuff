# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Approve/Reject decision JSON persistence and optional local loopback server (P0-07).

Writes `decision.json` directly beside `index.html` inside the review pack folder.
"""
import datetime
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DECISION_FILENAME = "decision.json"
VALID_VERDICTS = ("pending", "approved", "rejected")
SCHEMA_VERSION = 1


def decision_path(pack_dir):
    return Path(pack_dir) / DECISION_FILENAME


def load_decision(pack_dir):
    """Read decision.json next to index.html, or return None if not written yet."""
    path = decision_path(pack_dir)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def record_decision(pack_dir, *, change, overall="pending", features=None, characters=None,
                    reviewer="Kyoushvi", note=""):
    """Write decision.json atomically right next to index.html inside `pack_dir`."""
    verdict = str(overall or "pending").lower()
    if verdict not in VALID_VERDICTS:
        raise ValueError("invalid verdict %r (expected one of %s)" % (overall, VALID_VERDICTS))

    payload = {
        "schema": SCHEMA_VERSION,
        "change": str(change),
        "overall": verdict,
        "features": dict(features or {}),
        "characters": dict(characters or {}),
        "reviewer": str(reviewer or "Kyoushvi"),
        "note": str(note or ""),
        "updated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    target = decision_path(pack_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(target)
    return payload


class _ReviewRequestHandler(SimpleHTTPRequestHandler):
    """Serves a single review pack folder on 127.0.0.1 and saves POST /api/decision to decision.json."""

    def __init__(self, *args, pack_dir=None, **kwargs):
        self._pack_dir = Path(pack_dir)
        super().__init__(*args, directory=str(self._pack_dir), **kwargs)

    def log_message(self, format_str, *args):
        # Keep console output concise during interactive review or tests.
        return

    def _send_json(self, status, body):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/api/decision":
            data = load_decision(self._pack_dir)
            self._send_json(200, {"ok": True, "decision": data})
            return
        super().do_GET()

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/decision":
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(max(0, min(length, 1024 * 1024)))
            body = json.loads(raw.decode("utf-8"))
            saved = record_decision(
                self._pack_dir,
                change=body.get("change", self._pack_dir.name),
                overall=body.get("overall", "pending"),
                features=body.get("features"),
                characters=body.get("characters"),
                reviewer=body.get("reviewer", "Kyoushvi"),
                note=body.get("note", ""),
            )
            self._send_json(200, {"ok": True, "path": str(decision_path(self._pack_dir)), "decision": saved})
        except (ValueError, OSError) as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})


def make_server(pack_dir, host="127.0.0.1", port=0):
    """Create a loopback-only HTTP server serving `pack_dir` with POST /api/decision."""
    handler = functools.partial(_ReviewRequestHandler, pack_dir=Path(pack_dir).resolve())
    return ThreadingHTTPServer((host, int(port)), handler)
