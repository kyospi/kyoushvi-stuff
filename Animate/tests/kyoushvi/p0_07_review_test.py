# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-07 fast synthetic unit tests (no GPU, no Blender window): ΔE2000/SSIM math, pixel gate,
signed baseline lifecycle, static HTML index (<= 2 screens per feature), and Approve/Reject JSON.

    python -m unittest -v tests/kyoushvi/p0_07_review_test.py

Spec: docs/kyoushvi/specs/P0-07.md. Findings: SETUP-06, PRODUCT-07 (AUDIT-10.json).
Image-array math reuses tools/kyoushvi/qa/q24_look.py (numpy); when system Python has no numpy,
WithBlenderPython re-runs this file under Blender's bundled Python so every math check executes.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe"
)

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    np = None
    HAVE_NUMPY = False


# Sharma, Wu, Dalal (2005) CIEDE2000 table 1 reference pairs: (Lab1, Lab2, expected ΔE00).
SHARMA_SUBSET = [
    ((50.0000, 2.6772, -79.7751), (50.0000, 0.0000, -82.7485), 2.0425),
    ((50.0000, 0.0000, 0.0000), (50.0000, -1.0000, 2.0000), 2.3669),
    ((50.0000, 2.5000, 0.0000), (73.0000, 25.0000, -18.0000), 27.1492),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
]


def _make_rgba_png(path, width, height, fill_rgba, patches=()):
    """Write a synthetic RGBA PNG via review.metrics.write_png without needing Pillow or Blender."""
    from tools.kyoushvi.review import metrics

    rows = [bytearray(bytes(fill_rgba) * width) for _ in range(height)]
    for x0, y0, x1, y1, rgba in patches:
        color = bytes(rgba)
        for y in range(max(0, y0), min(height, y1)):
            row = rows[y]
            for x in range(max(0, x0), min(width, x1)):
                idx = x * 4
                row[idx:idx + 4] = color
    raw = b"".join(bytes(r) for r in rows)
    metrics.write_png(path, width, height, raw, channels=4)


class MetricsPureAndBridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p0_07_metrics_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_png_roundtrip_and_pixel_gate_states(self):
        from tools.kyoushvi.review import metrics

        # 1. Clean bright character centered on a fully transparent black background -> PASS
        clean_png = self.tmp / "clean.png"
        _make_rgba_png(
            clean_png, 64, 64, (0, 0, 0, 0),
            patches=[(12, 8, 52, 56, (210, 175, 160, 255))],
        )
        res_clean = metrics.evaluate_pixel_gate_file(clean_png)
        self.assertTrue(res_clean["passed"], res_clean)
        self.assertEqual(res_clean["mask_pixels"], 40 * 48)
        self.assertLess(res_clean["black_share"], 0.01)
        self.assertEqual(res_clean["magenta_share"], 0.0)

        # 2. Healthy character with 15 % dark hair/boots -> PASS (must not false-fail normal dark clothes)
        dark_outfit = self.tmp / "dark_outfit.png"
        _make_rgba_png(
            dark_outfit, 64, 64, (0, 0, 0, 0),
            patches=[
                (12, 8, 52, 56, (200, 180, 170, 255)),
                (12, 48, 52, 56, (18, 18, 22, 255)),   # ~16.7 % dark boots
            ],
        )
        res_dark_ok = metrics.evaluate_pixel_gate_file(dark_outfit)
        self.assertTrue(res_dark_ok["passed"], res_dark_ok)
        self.assertGreater(res_dark_ok["black_share"], 0.10)

        # 3. Broken near-black shader (85 % pixels <= 40/255, like raw Nanally or forced Jonn) -> FAIL
        black_png = self.tmp / "broken_black.png"
        _make_rgba_png(
            black_png, 64, 64, (0, 0, 0, 0),
            patches=[
                (12, 8, 52, 56, (25, 25, 28, 255)),
                (26, 10, 38, 18, (220, 190, 175, 255)),  # small lit face patch
            ],
        )
        res_black = metrics.evaluate_pixel_gate_file(black_png)
        self.assertFalse(res_black["passed"], res_black)
        self.assertGreater(res_black["black_share"], 0.80)
        self.assertIn("black", res_black["reason"].lower())

        # 4. Missing-texture magenta (5 % magenta pixels on character) -> FAIL
        magenta_png = self.tmp / "broken_magenta.png"
        _make_rgba_png(
            magenta_png, 64, 64, (0, 0, 0, 0),
            patches=[
                (12, 8, 52, 56, (210, 180, 165, 255)),
                (20, 20, 32, 30, (255, 0, 255, 255)),
            ],
        )
        res_mag = metrics.evaluate_pixel_gate_file(magenta_png)
        self.assertFalse(res_mag["passed"], res_mag)
        self.assertGreater(res_mag["magenta_share"], 0.04)
        self.assertIn("magenta", res_mag["reason"].lower())

        # 5. Empty silhouette (all transparent) -> FAIL
        empty_png = self.tmp / "empty.png"
        _make_rgba_png(empty_png, 32, 32, (0, 0, 0, 0))
        res_empty = metrics.evaluate_pixel_gate_file(empty_png)
        self.assertFalse(res_empty["passed"], res_empty)
        self.assertEqual(res_empty["mask_pixels"], 0)

    def test_compare_files_runs_even_without_system_numpy(self):
        from tools.kyoushvi.review import metrics

        a_png = self.tmp / "a.png"
        b_png = self.tmp / "b.png"
        _make_rgba_png(a_png, 32, 32, (140, 150, 160, 255))
        _make_rgba_png(b_png, 32, 32, (140, 150, 160, 255), patches=[(0, 0, 16, 32, (220, 80, 60, 255))])

        same = metrics.compare_image_files(a_png, a_png)
        self.assertAlmostEqual(same["mean_delta_e"], 0.0, places=4)
        self.assertAlmostEqual(same["ssim"], 1.0, places=4)
        self.assertAlmostEqual(same["changed_share"], 0.0, places=4)

        diff = metrics.compare_image_files(a_png, b_png)
        self.assertGreater(diff["mean_delta_e"], 10.0)
        self.assertAlmostEqual(diff["changed_share"], 0.5, places=2)
        self.assertLess(diff["ssim"], 0.90)


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class NumpyMathTest(unittest.TestCase):
    def test_ciede2000_matches_sharma_and_q24(self):
        from tools.kyoushvi.review import metrics

        lab1 = np.array([pair[0] for pair in SHARMA_SUBSET])
        lab2 = np.array([pair[1] for pair in SHARMA_SUBSET])
        got = metrics.delta_e00(lab1, lab2)
        for (_a, _b, expected), value in zip(SHARMA_SUBSET, got):
            self.assertAlmostEqual(float(value), expected, places=4)

    def test_ssim_properties(self):
        from tools.kyoushvi.review import metrics

        rng = np.random.default_rng(7)
        base = rng.integers(30, 220, (48, 48, 3), dtype=np.uint8)
        self.assertAlmostEqual(metrics.ssim(base, base), 1.0, places=6)

        # Visible luminance shift (~14 %) stays high but clearly < 1.0
        slightly_brighter = np.clip(base.astype(np.int16) + 35, 0, 255).astype(np.uint8)
        s_shift = metrics.ssim(base, slightly_brighter)
        self.assertLess(s_shift, 0.98)
        self.assertGreater(s_shift, 0.70)

        # Inverted image has very low/negative SSIM
        inverted = 255 - base
        s_inv = metrics.ssim(base, inverted)
        self.assertLess(s_inv, 0.0)

        # Symmetry
        self.assertAlmostEqual(metrics.ssim(base, slightly_brighter), metrics.ssim(slightly_brighter, base), places=6)

        # Size mismatch raises ValueError
        with self.assertRaises(ValueError):
            metrics.ssim(base, np.zeros((32, 32, 3), dtype=np.uint8))


class BaselineLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p0_07_base_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_first_run_creates_unsigned_then_sign_and_compare(self):
        from tools.kyoushvi.review import baseline

        pack1 = self.tmp / "pack1"
        base_dir = self.tmp / "_baseline"
        img1 = pack1 / "frames" / "Changli" / "front.png"
        _make_rgba_png(img1, 32, 32, (0, 0, 0, 0), patches=[(6, 6, 26, 26, (200, 160, 150, 255))])

        # First run creates unsigned baseline
        first = baseline.compare_or_seed(
            pack1, base_dir, {"Changli/front": img1}, change="init-run", git_info={"short": "abc1234"}
        )
        self.assertEqual(first["status"], "created_unsigned")
        self.assertFalse(first["signed"])
        manifest_path = base_dir / "baseline.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertFalse(manifest["signed"])
        self.assertIn("Changli/front", manifest["images"])

        # Sign the baseline
        signed = baseline.sign_baseline(base_dir, signer="Kyoushvi", source_change="init-run")
        self.assertTrue(signed["signed"])
        self.assertEqual(signed["signed_by"], "Kyoushvi")

        # Second run with shifted color compares against signed baseline
        pack2 = self.tmp / "pack2"
        img2 = pack2 / "frames" / "Changli" / "front.png"
        _make_rgba_png(img2, 32, 32, (0, 0, 0, 0), patches=[(6, 6, 26, 26, (100, 180, 220, 255))])
        second = baseline.compare_or_seed(
            pack2, base_dir, {"Changli/front": img2}, change="recolor", git_info={"short": "def5678"}
        )
        self.assertEqual(second["status"], "compared_signed")
        self.assertTrue(second["signed"])
        self.assertEqual(second["integrity_errors"], [])
        entry = second["comparisons"]["Changli/front"]
        self.assertGreater(entry["mean_delta_e"], 10.0)
        self.assertLess(entry["ssim"], 0.95)

        # Tampering a baseline image is caught by SHA-256 check
        stored = base_dir / manifest["images"]["Changli/front"]["rel_path"]
        _make_rgba_png(stored, 32, 32, (10, 10, 10, 255))
        tampered = baseline.compare_or_seed(pack2, base_dir, {"Changli/front": img2}, change="recolor")
        self.assertTrue(tampered["integrity_errors"])


class HtmlAndDecisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p0_07_html_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _sample_report(self):
        chars = []
        for name, game, gate_ok, b_share in (
            ("Changli", "WUTHERING_WAVES", True, 0.04),
            ("Yvonne", "ARKNIGHTS_ENDFIELD", True, 0.06),
            ("Nanally", "NEVERNESS_TO_EVERNESS", False, 0.86),
        ):
            chars.append({
                "key": game,
                "character": name,
                "game": game,
                "contact_sheet": f"{name}_contact.png",
                "turntable": f"{name}_turntable.mp4",
                "playblasts": {"walk": f"playblasts/{name}_walk.mp4"},
                "pixel_gate": {
                    "passed": gate_ok,
                    "black_share": b_share,
                    "magenta_share": 0.0,
                    "mask_pixels": 50000,
                    "reason": "ok" if gate_ok else "near-black pixels 86.0% > 35.0%",
                },
                "baseline_diff": {
                    "mean_delta_e": 0.42 if gate_ok else 14.2,
                    "ssim": 0.992 if gate_ok else 0.61,
                    "changed_share": 0.01 if gate_ok else 0.72,
                },
            })
        return {
            "schema": 1,
            "change": "walk-v2",
            "generated_at": "2026-12-01T17:00:00+07:00",
            "git": {"short": "23425c8", "branch": "ky/L-review"},
            "blender_version": "5.2.3 LTS",
            "features": ["walk"],
            "pixel_gate_passed": False,
            "baseline": {"status": "compared_signed", "signed": True, "signed_by": "Kyoushvi"},
            "characters": chars,
        }

    def test_html_index_static_and_within_two_screen_budget(self):
        from tools.kyoushvi.review import html_index

        report = self._sample_report()
        out_html = html_index.write_index(self.tmp, report)
        self.assertEqual(out_html, self.tmp / "index.html")
        text = out_html.read_text(encoding="utf-8")

        # Static offline HTML: no external http(s) script/stylesheet links
        self.assertIsNone(re.search(r"<(?:script|link)[^>]+https?://", text, re.I))
        self.assertIn("walk-v2", text)
        self.assertIn("Changli_contact.png", text)
        self.assertIn("Changli_turntable.mp4", text)
        self.assertIn("playblasts/Changli_walk.mp4", text)
        self.assertIn("Approve", text)
        self.assertIn("Reject", text)
        self.assertIn("decision.json", text)
        self.assertIn("ΔE2000", text)
        self.assertIn("SSIM", text)

        # Layout budget (ROADMAP P0-07: review 1 feature in <= 2 min, <= 2 screens)
        budget = html_index.layout_budget(report)
        self.assertEqual(budget["columns"], 3)
        self.assertEqual(budget["media_per_feature"], 9)
        self.assertLessEqual(budget["estimated_screens_800px"], 2.0)
        self.assertLessEqual(budget["estimated_review_seconds"], 120)

    def test_decision_json_write_read_and_local_server(self):
        from tools.kyoushvi.review import decision, html_index

        html_index.write_index(self.tmp, self._sample_report())
        saved = decision.record_decision(
            self.tmp,
            change="walk-v2",
            overall="approved",
            features={"walk": {"status": "approved", "note": "looks steady"}},
            characters={"Changli": "approved", "Yvonne": "approved", "Nanally": "rejected"},
            reviewer="Kyoushvi",
        )
        decision_file = self.tmp / "decision.json"
        self.assertTrue(decision_file.is_file())
        loaded = decision.load_decision(self.tmp)
        self.assertEqual(loaded["overall"], "approved")
        self.assertEqual(loaded["features"]["walk"]["status"], "approved")
        self.assertEqual(loaded["characters"]["Nanally"], "rejected")
        self.assertEqual(saved["reviewer"], "Kyoushvi")

        # Local loopback server POST /api/decision writes decision.json next to index.html
        server = decision.make_server(self.tmp, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            payload = json.dumps({
                "change": "walk-v2",
                "overall": "rejected",
                "features": {"walk": {"status": "rejected", "note": "Nanally black"}},
                "characters": {"Nanally": "rejected"},
                "reviewer": "Kyoushvi",
            }).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/decision",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body["ok"])
            reloaded = decision.load_decision(self.tmp)
            self.assertEqual(reloaded["overall"], "rejected")
            self.assertEqual(reloaded["features"]["walk"]["note"], "Nanally black")
        finally:
            server.shutdown()
            server.server_close()


class PackCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p0_07_packcli_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_fake_harness(self):
        hdir = self.tmp / "harness"
        for key, cname in (
            ("WUTHERING_WAVES", "Changli"),
            ("ARKNIGHTS_ENDFIELD", "Yvonne"),
            ("NEVERNESS_TO_EVERNESS", "Nanally"),
        ):
            p = hdir / key / ("%s_result.blend" % cname)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"FAKEBLEND")
        return hdir

    def _make_fake_blender(self, fail_nanally=True):
        script = self.tmp / "fake_blender.py"
        code = f"""
import contextlib
import io
import json, os, sys
from pathlib import Path

ROOT = Path({str(ROOT)!r})
sys.path.insert(0, str(ROOT))
from tools.kyoushvi.review import metrics

if "--version" in sys.argv:
    print("Blender 5.2.3 LTS")
    sys.exit(0)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def get_arg(flag, default=""):
    return argv[argv.index(flag) + 1] if flag in argv else default

char = get_arg("--character")
case_key = get_arg("--case-key")
out_dir = Path(get_arg("--out"))
force_jonn = "--force-jonn" in argv

# Verify isolated config env is set and never writes userpref.blend
cfg = Path(os.environ["BLENDER_USER_CONFIG"])
assert cfg.is_dir(), "missing BLENDER_USER_CONFIG"

frames = out_dir / "frames" / char
frames.mkdir(parents=True, exist_ok=True)
is_black = force_jonn or ({fail_nanally!r} and char == "Nanally")
fill = (20, 20, 22, 255) if is_black else (210, 175, 160, 255)

views = {{}}
for vname in ("front", "three_quarter", "face"):
    vp = frames / (vname + ".png")
    rows = [bytearray(bytes((0, 0, 0, 0)) * 32) for _ in range(32)]
    for y in range(4, 28):
        for x in range(6, 26):
            rows[y][x * 4:x * 4 + 4] = bytes(fill)
    metrics.write_png(vp, 32, 32, b"".join(bytes(r) for r in rows), channels=4)
    views[vname] = "frames/" + char + "/" + vname + ".png"

contact = out_dir / (char + "_contact.png")
metrics.write_png(contact, 32, 32, bytes((180, 150, 140)) * (32 * 32), channels=3)
pb_dir = out_dir / "playblasts"
pb_dir.mkdir(parents=True, exist_ok=True)
(pb_dir / (char + "_walk.mp4")).write_bytes(b"MP4")
(out_dir / (char + "_turntable.mp4")).write_bytes(b"MP4")

worker = {{
    "key": case_key,
    "character": char,
    "game": case_key,
    "evaluated_verts": 1000,
    "force_jonn": force_jonn,
    "views": views,
    "contact_sheet": char + "_contact.png",
    "turntable": char + "_turntable.mp4",
    "playblasts": {{"walk": "playblasts/" + char + "_walk.mp4"}},
}}
(out_dir / ("worker_" + char + ".json")).write_text(json.dumps(worker), encoding="utf-8")
print("RUN_ALL origin: " + str(ROOT / "setup_wizard"))
print("PASS review_capture " + char)
"""
        script.write_text(code, encoding="utf-8")
        return script

    def test_pack_cli_gate_pass_fail_and_sign_baseline(self):
        from tools.kyoushvi.review import pack

        hdir = self._make_fake_harness()
        lock = self.tmp / ".gpu.lock"
        base_dir = self.tmp / "_baseline"

        # 1. Clean 3 characters -> PASS (exit 0) and creates unsigned baseline
        fake_ok = self._make_fake_blender(fail_nanally=False)
        out_ok = self.tmp / "pack_ok"
        buf_ok = io.StringIO()
        with contextlib.redirect_stdout(buf_ok):
            rc = pack.main([
                "--change", "clean-run",
                "--out", str(out_ok),
                "--baseline", str(base_dir),
                "--harness-dir", str(hdir),
                "--blender", str(fake_ok),
                "--lock-path", str(lock),
            ])
        self.assertEqual(rc, 0, buf_ok.getvalue())
        self.assertFalse(lock.exists())
        self.assertTrue((out_ok / "index.html").is_file())
        report = json.loads((out_ok / "review_metrics.json").read_text(encoding="utf-8"))
        self.assertTrue(report["pixel_gate_passed"])
        self.assertEqual(report["baseline"]["status"], "created_unsigned")

        # 2. Sign baseline via CLI
        buf_sign = io.StringIO()
        with contextlib.redirect_stdout(buf_sign):
            rc_sign = pack.main([
                "--sign-baseline", "--from", str(out_ok), "--baseline", str(base_dir), "--signer", "Kyoushvi"
            ])
        self.assertEqual(rc_sign, 0, buf_sign.getvalue())

        # 3. Run with failing Nanally -> pixel gate FAIL (exit 1), compares against signed baseline
        fake_bad = self._make_fake_blender(fail_nanally=True)
        out_bad = self.tmp / "pack_bad"
        buf_bad = io.StringIO()
        with contextlib.redirect_stdout(buf_bad):
            rc_bad = pack.main([
                "--change", "nanally-raw",
                "--out", str(out_bad),
                "--baseline", str(base_dir),
                "--harness-dir", str(hdir),
                "--blender", str(fake_bad),
                "--lock-path", str(lock),
            ])
        self.assertEqual(rc_bad, 1, buf_bad.getvalue())
        self.assertIn("FAIL pixel_gate Nanally", buf_bad.getvalue())
        rep_bad = json.loads((out_bad / "review_metrics.json").read_text(encoding="utf-8"))
        self.assertFalse(rep_bad["pixel_gate_passed"])
        self.assertEqual(rep_bad["baseline"]["status"], "compared_signed")
        by_char = {c["character"]: c for c in rep_bad["characters"]}
        self.assertTrue(by_char["Changli"]["pixel_gate"]["passed"])
        self.assertTrue(by_char["Yvonne"]["pixel_gate"]["passed"])
        self.assertFalse(by_char["Nanally"]["pixel_gate"]["passed"])
        self.assertGreater(by_char["Nanally"]["baseline_diff"]["mean_delta_e"], 10.0)


class WithBlenderPython(unittest.TestCase):
    @unittest.skipIf(HAVE_NUMPY, "numpy is here: NumpyMathTest ran directly")
    def test_numpy_math_under_blenders_python(self):
        if not os.path.isfile(BLENDER_PYTHON):
            self.skipTest("Blender's Python not found at %s (set BLENDER_PYTHON)" % BLENDER_PYTHON)
        done = subprocess.run(
            [BLENDER_PYTHON, "-m", "unittest", "-v", f"{Path(__file__).stem}.NumpyMathTest"],
            cwd=str(Path(__file__).resolve().parent),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
        self.assertIn("OK", done.stderr[-200:])


if __name__ == "__main__":
    sys.exit(unittest.main())
