# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.6: library files, search, mirror and timing (no Blender needed).

    python -m unittest tests/kyoushvi/test_f2_6_library_store.py
"""
import importlib.util
import math
import os
import tempfile
import unittest
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "library_store.py"
_SPEC = importlib.util.spec_from_file_location("library_store", _PATH)
store = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(store)


def pose(name="Wave", category="Greeting", kind="pose", frames=1):
    turn = [math.cos(0.3), 0.0, math.sin(0.3), 0.0]
    return store.new_item(kind, name, category, 24, {"upper_arm_fk.L": [1.0, 0.0, 0.0], "head": [0.0, 0.0, 1.0]},
                          [{"upper_arm_fk.L": turn, "head": [1.0, 0.0, 0.0, 0.0]} for _ in range(frames)],
                          [[0.1, 0.0, -0.2] for _ in range(frames)])


class Files(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = self.folder.name

    def tearDown(self):
        self.folder.cleanup()

    def test_save_then_list_and_load(self):
        path = store.save_item(self.root, pose())
        self.assertTrue(path.endswith(os.path.join("library", "poses", "Wave.json")))
        entries, problems = store.list_items(self.root)
        self.assertEqual(problems, [])
        self.assertEqual([(entry["id"], entry["category"], entry["frames"]) for entry in entries],
                         [("pose/Wave", "Greeting", 1)])
        self.assertEqual(store.load_item(path)["rest"]["head"], [0.0, 0.0, 1.0])

    def test_poses_and_motions_are_kept_apart_and_sorted(self):
        store.save_item(self.root, pose("Bow", "Greeting", "motion", frames=3))
        store.save_item(self.root, pose("Wave", "Greeting"))
        store.save_item(self.root, pose("Idle", "Calm"))
        entries, _problems = store.list_items(self.root)
        self.assertEqual([entry["id"] for entry in entries], ["pose/Idle", "motion/Bow", "pose/Wave"])

    def test_saving_again_keeps_a_backup(self):
        path = store.save_item(self.root, pose())
        self.assertFalse(os.path.exists(path + ".bak"))
        store.save_item(self.root, pose(category="Other"))
        self.assertTrue(os.path.exists(path + ".bak"))
        self.assertEqual(store.load_item(path)["category"], "Other")
        self.assertEqual(store.load_item(path + ".bak")["category"], "Greeting")

    def test_delete_leaves_a_backup_and_removes_the_thumbnail(self):
        path = store.save_item(self.root, pose())
        open(store.thumbnail_path(path), "wb").close()
        store.delete_item(path)
        self.assertEqual(store.list_items(self.root)[0], [])
        self.assertTrue(os.path.exists(path + ".bak"))
        self.assertFalse(os.path.exists(store.thumbnail_path(path)))
        with self.assertRaises(store.LibraryError):
            store.delete_item(path)

    def test_names_are_made_file_safe_and_empty_names_refused(self):
        self.assertEqual(store.slug('  Peace/Sign: "V"  '), "PeaceSign V")
        with self.assertRaises(store.LibraryError):
            store.item_path(self.root, "pose", "///")
        with self.assertRaises(store.LibraryError):
            store.item_path(self.root, "dance", "Wave")

    def test_broken_files_are_reported_not_hidden(self):
        store.save_item(self.root, pose())
        with open(os.path.join(store.kind_dir(self.root, "pose"), "Broken.json"), "w", encoding="utf-8") as handle:
            handle.write("{not json")
        entries, problems = store.list_items(self.root)
        self.assertEqual(len(entries), 1)
        self.assertEqual(len(problems), 1)
        self.assertIn("Broken.json", problems[0])

    def test_search_looks_at_name_category_and_type(self):
        entry = {"name": "Wave", "category": "Greeting", "kind": "pose"}
        self.assertTrue(store.matches(entry, ""))
        self.assertTrue(store.matches(entry, "wav"))
        self.assertTrue(store.matches(entry, "greet pose"))
        self.assertFalse(store.matches(entry, "motion"))


class Mirror(unittest.TestCase):
    def test_names_swap_sides(self):
        self.assertEqual(store.mirror_name("upper_arm_fk.L"), "upper_arm_fk.R")
        self.assertEqual(store.mirror_name("f_index.01.R"), "f_index.01.L")
        self.assertEqual(store.mirror_name("head"), "head")

    def test_item_is_mirrored_and_twice_is_the_original(self):
        item = pose()
        flipped = store.mirror_item(item)
        self.assertEqual(set(flipped["frames"][0]), {"upper_arm_fk.R", "head"})
        self.assertEqual(flipped["rest"]["upper_arm_fk.R"], [-1.0, 0.0, 0.0])
        self.assertEqual(flipped["root"][0], [-0.1, 0.0, -0.2])
        self.assertAlmostEqual(flipped["frames"][0]["upper_arm_fk.R"][2], -math.sin(0.3))
        self.assertEqual(store.mirror_item(flipped), item)


class Timing(unittest.TestCase):
    def test_resample_keeps_the_duration(self):
        self.assertEqual(len(store.resample(49, 24, 60)), 121)
        self.assertEqual(store.resample(49, 24, 24), [float(index) for index in range(49)])
        self.assertEqual(store.resample(49, 24, 60)[-1], 48.0)
        self.assertEqual(store.resample(1, 24, 60), [0.0])

    def test_blend_weight_eases_in_and_out(self):
        weights = [store.blend_weight(index, 21, 5) for index in range(21)]
        self.assertEqual(weights[0], 0.0)
        self.assertEqual(weights[-1], 0.0)
        self.assertEqual(weights[5:16], [1.0] * 11)
        self.assertTrue(all(a <= b for a, b in zip(weights[:6], weights[1:6])))
        self.assertAlmostEqual(weights[2] + weights[3], 1.0)
        self.assertEqual(store.blend_weight(0, 21, 0), 1.0)
        self.assertEqual(store.blend_weight(0, 1, 5), 1.0)

    def test_frame_at_blends_between_frames(self):
        item = pose(kind="motion", frames=2)
        item["frames"][1]["head"] = [math.cos(0.5), math.sin(0.5), 0.0, 0.0]
        item["root"][1] = [0.3, 0.0, 0.0]
        frame, offset = store.frame_at(item, 0.5)
        self.assertAlmostEqual(frame["head"][0], math.cos(0.25))
        self.assertAlmostEqual(offset[0], 0.2)
        self.assertEqual(store.frame_at(item, 1.0)[0], item["frames"][1])
        self.assertEqual(store.frame_at(item, 7.0)[0], item["frames"][1])

    def test_slerp_takes_the_short_way(self):
        mixed = store.slerp([1.0, 0.0, 0.0, 0.0], [-1.0, 0.0, 0.0, 0.0], 0.5)
        self.assertAlmostEqual(abs(mixed[0]), 1.0)


if __name__ == "__main__":
    unittest.main()
