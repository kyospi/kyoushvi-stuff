# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-05 golden suite pure-Python unit tests (no Blender, no harness assets).

Covers manifest schema & validation, deterministic canonical hashing, compare mode
(identical, metric deltas, missing/added entries), fault specs (--fault walk-stride),
D-13 reference clips hook ('belum ada'), and output path guards (never inside the git
repo, harness folder, or Kyoushvi's own asset/edit folders).

    python -m unittest -v tests/kyoushvi/p0_05_golden_test.py
"""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "tools" / "kyoushvi" / "golden" / "manifest.json"


def _sample_manifest(stride_scale=1.0):
    from tools.kyoushvi.golden import common

    walk_payload = {
        "clip": "walk_in_place",
        "fps": 30,
        "frames": [1, 2, 3],
        "foot_l": [[0.0, 0.0, 0.0], [0.0, -0.1 * stride_scale, 0.05], [0.0, -0.2 * stride_scale, 0.0]],
        "summary": {
            "foot_skate_m": 0.0012 * stride_scale,
            "steps_per_minute": 110.0,
            "velocity_jump_max_cm_f": 0.35 * stride_scale,
            "pop_score": 0.42,
            "double_support": 0.11,
            "key_count": 320,
        },
    }
    dance_payload = {
        "clip": "dance_128",
        "fps": 30,
        "frames": [1, 2, 3],
        "torso": [[0.0, 0.0, 0.95], [0.0, 0.0, 0.90], [0.0, 0.0, 0.95]],
        "summary": {
            "cycles_per_minute": 128.0,
            "vertical_range_m": 0.05,
            "jitter_ratio": 0.22,
            "key_count": 410,
        },
    }
    entries = {
        "changli/walk_in_place_30fps": {
            "id": "changli/walk_in_place_30fps",
            "character": "changli",
            "character_name": "Changli",
            "game": "WUTHERING_WAVES",
            "harness_key": "WUTHERING_WAVES",
            "clip": "walk_in_place",
            "fps": 30,
            "frame_start": 1,
            "frame_end": 90,
            "duration_s": 3.0,
            "blend_rel": "changli/walk_in_place_30fps.blend",
            "metrics_rel": "changli/walk_in_place_30fps.metrics.json",
            "content_hash": common.canonical_hash(walk_payload),
            "metrics_hash": common.canonical_hash(walk_payload["summary"]),
            "summary": walk_payload["summary"],
            "status": "ok",
        },
        "changli/dance_128_30fps": {
            "id": "changli/dance_128_30fps",
            "character": "changli",
            "character_name": "Changli",
            "game": "WUTHERING_WAVES",
            "harness_key": "WUTHERING_WAVES",
            "clip": "dance_128",
            "fps": 30,
            "frame_start": 1,
            "frame_end": 120,
            "duration_s": 4.0,
            "blend_rel": "changli/dance_128_30fps.blend",
            "metrics_rel": "changli/dance_128_30fps.metrics.json",
            "content_hash": common.canonical_hash(dance_payload),
            "metrics_hash": common.canonical_hash(dance_payload["summary"]),
            "summary": dance_payload["summary"],
            "status": "ok",
        },
    }
    return common.make_manifest(
        entries,
        repo_root=ROOT,
        blender_version="5.2.3 LTS",
        harness_commit="e03e97b",
        fps_list=[30],
        characters=[common.CHARACTERS[0]],
        clips=[common.CLIP_BY_ID["walk_in_place"], common.CLIP_BY_ID["dance_128"]],
        faults=[] if stride_scale == 1.0 else ["walk-stride"],
    )


class GoldenCommonTest(unittest.TestCase):
    def test_catalog_covers_eight_characters_seven_clips_and_two_rates(self):
        from tools.kyoushvi.golden import common

        self.assertEqual(len(common.CHARACTERS), 8)
        names = [c["name"] for c in common.CHARACTERS]
        for expected in ("Changli", "Jinhsi", "Carlotta", "Yvonne", "Laevatain", "Nanally", "Mint", "Elyms"):
            self.assertIn(expected, names)
        self.assertEqual(common.DEFAULT_FPS, (30, 60))
        clip_ids = [c["id"] for c in common.CLIPS]
        self.assertEqual(
            clip_ids,
            ["walk_in_place", "walk_forward", "dance_128", "object_jump", "head_shake", "lipsync_10s", "copy_motion"],
        )
        # 8 characters x 6 single clips x 2 fps + 1 copy_motion pair x 2 fps = 98
        self.assertEqual(len(common.expected_entry_ids()), 98)

    def test_reference_clips_d13_hook_reports_belum_ada(self):
        from tools.kyoushvi.golden import common

        ref = common.reference_clips_hook()
        self.assertEqual(ref["decision"], "D-13")
        self.assertEqual(ref["status"], "belum ada")
        self.assertEqual(ref["items"], [])

    def test_canonical_hash_is_deterministic_and_normalizes_neg_zero(self):
        from tools.kyoushvi.golden import common

        a = {"b": [1.0, -0.0, 0.1234561], "a": {"z": 2, "y": 3}}
        b = {"a": {"y": 3, "z": 2}, "b": [1.0, 0.0, 0.1234564]}
        c = {"a": {"y": 3, "z": 2}, "b": [1.0, 0.0, 0.12400]}
        self.assertEqual(common.canonical_hash(a), common.canonical_hash(b))
        self.assertNotEqual(common.canonical_hash(a), common.canonical_hash(c))

    def test_fault_parsing(self):
        from tools.kyoushvi.golden import common

        self.assertEqual(common.parse_faults(None), [])
        self.assertEqual(common.parse_faults("walk-stride"), ["walk-stride"])
        self.assertEqual(common.parse_faults(["walk-stride,dance-strength"]), ["walk-stride", "dance-strength"])
        with self.assertRaises(ValueError):
            common.parse_faults("unknown-fault-xyz")

    def test_output_guard_blocks_repo_and_user_paths(self):
        from tools.kyoushvi.golden import common

        with self.assertRaises(ValueError):
            common.guard_output_dir(ROOT / "tools" / "kyoushvi" / "golden" / "bad_out", repo_root=ROOT)
        with self.assertRaises(ValueError):
            common.guard_output_dir(Path(r"E:\Keshii\Ngedit\Edit\2026"), repo_root=ROOT)
        with self.assertRaises(ValueError):
            common.guard_output_dir(common.DEFAULT_HARNESS_OUT_BASE / "e03e97b", repo_root=ROOT)
        tmp = Path(tempfile.mkdtemp(prefix="p0_05_guard_"))
        try:
            safe = common.guard_output_dir(tmp / "golden_out", repo_root=ROOT)
            self.assertTrue(str(safe).endswith("golden_out"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class GoldenCompareTest(unittest.TestCase):
    def test_identical_manifests_compare_green(self):
        from tools.kyoushvi.golden import compare

        base = _sample_manifest(stride_scale=1.0)
        cand = copy.deepcopy(base)
        report = compare.compare_manifests(base, cand)
        self.assertTrue(report["ok"])
        self.assertEqual(report["counts"]["unchanged"], 2)
        self.assertEqual(report["counts"]["changed"], 0)
        self.assertEqual(report["counts"]["missing"], 0)
        self.assertEqual(report["counts"]["added"], 0)
        self.assertEqual(report["reference_clips"]["status"], "belum ada")

    def test_seeded_walk_stride_fault_reports_walk_changed_with_metric_deltas(self):
        from tools.kyoushvi.golden import compare

        base = _sample_manifest(stride_scale=1.0)
        cand = _sample_manifest(stride_scale=1.25)
        report = compare.compare_manifests(base, cand)
        self.assertFalse(report["ok"])
        self.assertEqual(report["counts"]["changed"], 1)
        self.assertEqual(report["counts"]["unchanged"], 1)
        changed = report["changed"][0]
        self.assertEqual(changed["id"], "changli/walk_in_place_30fps")
        self.assertIn("foot_skate_m", changed["metric_deltas"])
        delta = changed["metric_deltas"]["foot_skate_m"]
        self.assertAlmostEqual(delta["before"], 0.0012, places=6)
        self.assertAlmostEqual(delta["after"], 0.0015, places=6)
        self.assertAlmostEqual(delta["pct"], 25.0, places=1)
        md = compare.render_markdown(report)
        self.assertIn("changli/walk_in_place_30fps", md)
        self.assertIn("foot_skate_m", md)
        self.assertIn("belum ada", md)

    def test_missing_and_added_entries_fail_compare(self):
        from tools.kyoushvi.golden import compare

        base = _sample_manifest(stride_scale=1.0)
        cand = copy.deepcopy(base)
        del cand["entries"]["changli/dance_128_30fps"]
        cand["entries"]["changli/extra_30fps"] = copy.deepcopy(cand["entries"]["changli/walk_in_place_30fps"])
        cand["entries"]["changli/extra_30fps"]["id"] = "changli/extra_30fps"
        report = compare.compare_manifests(base, cand)
        self.assertFalse(report["ok"])
        self.assertEqual(report["missing"], ["changli/dance_128_30fps"])
        self.assertEqual(report["added"], ["changli/extra_30fps"])

    def test_cli_compare_writes_json_and_md_and_returns_exit_code(self):
        from tools.kyoushvi.golden import compare

        tmp = Path(tempfile.mkdtemp(prefix="p0_05_cmp_"))
        try:
            base_path = tmp / "baseline.json"
            same_path = tmp / "same.json"
            diff_path = tmp / "diff.json"
            out_dir = tmp / "report"
            base = _sample_manifest(stride_scale=1.0)
            diff = _sample_manifest(stride_scale=1.25)
            base_path.write_text(json.dumps(base, indent=2), encoding="utf-8")
            same_path.write_text(json.dumps(base, indent=2), encoding="utf-8")
            diff_path.write_text(json.dumps(diff, indent=2), encoding="utf-8")

            self.assertEqual(compare.main([str(same_path), "--baseline", str(base_path), "--out", str(out_dir)]), 0)
            self.assertTrue((out_dir / "compare_report.json").is_file())
            self.assertTrue((out_dir / "compare_report.md").is_file())

            self.assertEqual(compare.main([str(diff_path), "--baseline", str(base_path), "--out", str(out_dir)]), 1)
            rep = json.loads((out_dir / "compare_report.json").read_text(encoding="utf-8"))
            self.assertFalse(rep["ok"])
            self.assertEqual(rep["counts"]["changed"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_repo_manifest_schema_when_present(self):
        from tools.kyoushvi.golden import common

        if not MANIFEST_PATH.is_file():
            self.skipTest("baseline manifest.json not generated yet")
        data = common.load_manifest(MANIFEST_PATH)
        errors = common.validate_manifest(data)
        self.assertEqual(errors, [], errors)
        self.assertEqual(data["reference_clips"]["status"], "belum ada")
        # Repo manifest must never embed absolute local paths inside entries
        for entry in data["entries"].values():
            self.assertFalse(Path(entry["blend_rel"]).is_absolute(), entry["blend_rel"])
            self.assertFalse(Path(entry["metrics_rel"]).is_absolute(), entry["metrics_rel"])


if __name__ == "__main__":
    unittest.main()
