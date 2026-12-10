# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-06 unit tests: GPU lock, windowed runner isolation, P0-04 harness resolution, and run_all --tier windowed.

Spec: docs/kyoushvi/specs/P0-06.md. Findings: ENG-V2, UX-15.
Runs in --tier fast without opening a Blender window (uses a Python stand-in for blender.exe).

    python -m unittest tests/kyoushvi/p0_06_windowed_test.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUN_ALL = ROOT / "tools" / "kyoushvi" / "run_all.py"
RUNNER = ROOT / "tools" / "kyoushvi" / "windowed" / "runner.py"


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FAKE_WINDOWED_BLENDER = textwrap.dedent('''
    """Stand-in for windowed blender.exe: checks flags, lock presence, temp config, and runs target script."""
    import json, os, sys
    from pathlib import Path

    print("Blender 5.2.3 LTS (stand-in for P0-06 tests)", flush=True)
    argv = sys.argv[1:]
    if "--background" in argv or "-b" in argv:
        print("FAIL windowed Blender must never receive --background", flush=True)
        sys.exit(1)
    if "--enable-event-simulate" not in argv:
        print("FAIL missing --enable-event-simulate", flush=True)
        sys.exit(1)
    if "--factory-startup" not in argv:
        print("FAIL missing --factory-startup", flush=True)
        sys.exit(1)
    lock_path = os.environ.get("ANIMATE_GPU_LOCK", "")
    if lock_path and not Path(lock_path).is_dir():
        print("FAIL GPU lock was not held while Blender ran: %s" % lock_path, flush=True)
        sys.exit(1)
    user_cfg = os.environ.get("BLENDER_USER_CONFIG", "")
    if not user_cfg or not Path(user_cfg).is_dir():
        print("FAIL missing isolated BLENDER_USER_CONFIG", flush=True)
        sys.exit(1)

    record_file = os.environ.get("FAKE_RECORD_JSON", "")
    if record_file:
        Path(record_file).write_text(json.dumps({
            "argv": argv,
            "user_cfg": user_cfg,
            "lock_held": bool(lock_path and Path(lock_path).is_dir()),
            "faults": os.environ.get("ANIMATE_WINDOWED_FAULTS", ""),
            "harness_root": os.environ.get("ANIMATE_HARNESS_ROOT", ""),
        }), encoding="utf-8")

    mode = os.environ.get("FAKE_MODE", "pass")
    origin = os.environ.get("FAKE_ORIGIN", str(Path(os.environ.get("ANIMATE_HARNESS_ROOT", ".")) / "setup_wizard"))
    print("RUN_ALL origin: %s" % origin, flush=True)
    print("HARNESS_ORIGIN: %s" % origin, flush=True)
    if mode == "write_userpref":
        (Path(user_cfg) / "userpref.blend").write_bytes(b"FAKE")
        print("PASS simulated run", flush=True)
        sys.exit(0)
    if mode == "fault_check":
        faults = os.environ.get("ANIMATE_WINDOWED_FAULTS", "")
        if "hide-section:" in faults:
            print("FAIL hidden section detected (%s)" % faults, flush=True)
            sys.exit(1)
        if "break-curve-card" in faults:
            print("FAIL curve card draw error (%s)" % faults, flush=True)
            sys.exit(1)
    print("PASS fake windowed check", flush=True)
    sys.exit(0)
''')


class WindowedInfraTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p0_06_")
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)

    def test_gpu_lock_acquires_blocks_and_releases_on_error(self):
        from tools.kyoushvi.windowed import lock as gpu_lock

        lock_dir = self.tmp / ".gpu.lock"
        with gpu_lock.GpuLock(lock_dir, timeout_s=2.0, poll_s=0.05):
            self.assertTrue(lock_dir.is_dir())
            with self.assertRaises(TimeoutError):
                with gpu_lock.GpuLock(lock_dir, timeout_s=0.15, poll_s=0.03):
                    pass
        self.assertFalse(lock_dir.exists())

        with self.assertRaises(RuntimeError):
            with gpu_lock.GpuLock(lock_dir, timeout_s=2.0, poll_s=0.05):
                self.assertTrue(lock_dir.is_dir())
                raise RuntimeError("boom inside lock")
        self.assertFalse(lock_dir.exists())

    def test_gpu_lock_reclaims_stale_lock(self):
        from tools.kyoushvi.windowed import lock as gpu_lock

        lock_dir = self.tmp / ".gpu.lock"
        lock_dir.mkdir()
        old = time.time() - (50 * 60)
        os.utime(lock_dir, (old, old))
        with gpu_lock.GpuLock(lock_dir, timeout_s=2.0, poll_s=0.05, stale_s=45 * 60):
            self.assertTrue(lock_dir.is_dir())
        self.assertFalse(lock_dir.exists())

    def test_windowed_command_and_expected_sections(self):
        from tools.kyoushvi.windowed import common as wcommon

        cmd = wcommon.windowed_blender_command(
            "blender.exe", self.tmp / "script.py", script_args=["--synthetic"], geometry=(0, 0, 1280, 900)
        )
        self.assertIn("--factory-startup", cmd)
        self.assertIn("--enable-event-simulate", cmd)
        self.assertIn("--window-geometry", cmd)
        self.assertNotIn("--background", cmd)
        self.assertNotIn("-b", cmd)

        self.assertEqual(tuple(wcommon.EXPECTED_TABS), ("CHARACTER", "BODY", "FACE", "POLISH", "SHOT"))
        for tab in wcommon.EXPECTED_TABS:
            self.assertTrue(wcommon.EXPECTED_SECTIONS[tab], tab)
        self.assertIn("KYOUSHVI_PT_AnimateMotion", wcommon.EXPECTED_SECTIONS["BODY"])
        self.assertIn("KYOUSHVI_PT_AnimateHands", wcommon.EXPECTED_SECTIONS["BODY"])
        self.assertIn("KYOUSHVI_PT_Easing", wcommon.EXPECTED_SECTIONS["POLISH"])
        self.assertIn("KYOUSHVI_PT_AnimateShader", wcommon.expected_panels_for_tab("CHARACTER", game="WUTHERING_WAVES"))
        self.assertNotIn(
            "KYOUSHVI_PT_AnimateShader", wcommon.expected_panels_for_tab("CHARACTER", game="NEVERNESS_TO_EVERNESS")
        )

    def test_harness_character_resolution(self):
        from tools.kyoushvi.windowed import common as wcommon

        harness_base = self.tmp / "harness"
        run_a = harness_base / "aaa1111"
        run_b = harness_base / "bbb2222"
        for run_dir in (run_a, run_b):
            (run_dir / "WUTHERING_WAVES").mkdir(parents=True)
            (run_dir / "ARKNIGHTS_ENDFIELD").mkdir(parents=True)
            (run_dir / "NEVERNESS_TO_EVERNESS").mkdir(parents=True)
            (run_dir / "harness_report.json").write_text('{"ok": true}', encoding="utf-8")
            (run_dir / "WUTHERING_WAVES" / "Changli_result.blend").write_bytes(b"BLENDER")
            (run_dir / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend").write_bytes(b"BLENDER")
            (run_dir / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend").write_bytes(b"BLENDER")
        older = time.time() - 3600
        os.utime(run_a / "harness_report.json", (older, older))

        chosen = wcommon.find_harness_dir(ROOT, harness_base=harness_base, legacy_root=self.tmp / "missing")
        self.assertEqual(chosen.resolve(), run_b.resolve())
        resolved, missing = wcommon.resolve_character_blends(list(wcommon.CORE_CASES), chosen)
        self.assertEqual(missing, [])
        self.assertEqual(sorted(resolved.keys()), sorted(wcommon.CORE_CASES))

        (run_b / "WUTHERING_WAVES" / "Changli_result.blend").unlink()
        _resolved2, missing2 = wcommon.resolve_character_blends(["WUTHERING_WAVES"], chosen)
        self.assertEqual(len(missing2), 1)
        self.assertIn("Changli", missing2[0])

    def test_runner_lock_isolation_userpref_guard_and_faults(self):
        fake_blender = self.tmp / "fake_blender.py"
        fake_blender.write_text(FAKE_WINDOWED_BLENDER, encoding="utf-8")
        lock_dir = self.tmp / ".gpu.lock"
        record = self.tmp / "record.json"
        out_dir = self.tmp / "out"

        env = dict(os.environ)
        env["FAKE_RECORD_JSON"] = str(record)
        env["FAKE_MODE"] = "fault_check"
        cmd_base = [
            sys.executable, str(RUNNER),
            "--blender", str(fake_blender),
            "--root", str(ROOT),
            "--out", str(out_dir),
            "--lock-path", str(lock_dir),
            "--synthetic",
        ]
        # 1. Clean run passes, acquires and releases GPU lock, isolates BLENDER_USER_CONFIG
        done = subprocess.run(cmd_base, env=env, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse(lock_dir.exists())
        rec = json.loads(record.read_text(encoding="utf-8"))
        self.assertTrue(rec["lock_held"])
        self.assertNotIn("Blender Foundation", rec["user_cfg"])

        # 2. Seeded hide-section fault fails the runner
        done_fault = subprocess.run(
            cmd_base + ["--fault", "hide-section:KYOUSHVI_PT_AnimateHands"],
            env=env, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(done_fault.returncode, 0, done_fault.stdout + done_fault.stderr)
        self.assertFalse(lock_dir.exists())

        # 3. Writing userpref.blend inside BLENDER_USER_CONFIG fails the runner
        env_pref = dict(env, FAKE_MODE="write_userpref")
        done_pref = subprocess.run(cmd_base, env=env_pref, capture_output=True, text=True, timeout=60, check=False)
        self.assertNotEqual(done_pref.returncode, 0, done_pref.stdout + done_pref.stderr)
        self.assertIn("userpref.blend", done_pref.stdout + done_pref.stderr)
        self.assertFalse(lock_dir.exists())

        # 4. Foreign add-on origin fails the runner
        other = self.tmp / "other_checkout"
        (other / ".git").mkdir(parents=True)
        (other / "setup_wizard").mkdir()
        (other / "setup_wizard" / "__init__.py").write_text("", encoding="utf-8")
        env_origin = dict(env, FAKE_MODE="pass", FAKE_ORIGIN=str(other / "setup_wizard"))
        done_origin = subprocess.run(cmd_base, env=env_origin, capture_output=True, text=True, timeout=60, check=False)
        self.assertNotEqual(done_origin.returncode, 0, done_origin.stdout + done_origin.stderr)
        self.assertIn("outside this checkout", done_origin.stdout + done_origin.stderr)

    def test_run_all_registers_windowed_tier_only_when_requested(self):
        run_all = _load_module("run_all_p0_06", RUN_ALL)
        self.assertIn("windowed", run_all.TIERS)

        # --tier fast and --tier full must NEVER include windowed items
        for tier in ("fast", "full"):
            items = run_all.discover(ROOT, tier=tier, skip_harness=True, lint=False)
            windowed_items = [it for it in items if it.kind == "windowed" or it.name.endswith("_windowed.py")]
            self.assertEqual(windowed_items, [], "tier %s must not include windowed items" % tier)

        # --tier windowed includes p0_06_windowed and existing *_windowed.py tests
        w_items = run_all.discover(ROOT, tier="windowed", skip_harness=False, lint=False)
        names = [it.name for it in w_items]
        self.assertIn("p0_06_windowed", names)
        self.assertIn("s1_03_jobs_windowed.py", names)
        self.assertTrue(all(it.heavy for it in w_items))

        # --tier windowed --skip-harness skips real-character-only *_windowed.py tests
        w_synth = {it.name: it for it in run_all.discover(ROOT, tier="windowed", skip_harness=True, lint=False)}
        self.assertEqual(w_synth["p0_06_windowed"].skip, "")
        self.assertEqual(w_synth["s1_03_jobs_windowed.py"].skip, "")
        self.assertTrue(w_synth["q24_viewport_windowed.py"].skip)

        # End-to-end run_all --tier windowed --only p0_06* with fake Blender
        fake_blender = self.tmp / "fake_blender.py"
        fake_blender.write_text(FAKE_WINDOWED_BLENDER, encoding="utf-8")
        lock_dir = self.tmp / ".gpu.lock"
        summary = self.tmp / "summary.json"
        env = dict(os.environ, ANIMATE_GPU_LOCK=str(lock_dir), FAKE_MODE="pass")
        done = subprocess.run(
            [
                sys.executable, str(RUN_ALL),
                "--root", str(ROOT),
                "--tier", "windowed",
                "--skip-harness",
                "--no-lint",
                "--only", "p0_06*",
                "--blender", str(fake_blender),
                "--out", str(self.tmp / "run_all_out"),
                "--summary", str(summary),
            ],
            env=env, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(summary.read_text(encoding="utf-8"))
        self.assertEqual(data["totals"]["pass"], 1)
        self.assertEqual(data["totals"]["fail"], 0)
        self.assertFalse(lock_dir.exists())


if __name__ == "__main__":
    unittest.main()
