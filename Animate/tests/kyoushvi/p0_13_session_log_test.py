# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-13: Animate's log file rotates, keeps only the newest sessions and never breaks the caller (no Blender).

Spec: docs/kyoushvi/specs/P0-13.md.

    python -m unittest tests/kyoushvi/p0_13_session_log_test.py
"""
import datetime
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "session_log.py"
spec = importlib.util.spec_from_file_location("session_log_under_test", SOURCE)
session_log = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session_log)

NOW = datetime.datetime(2026, 11, 20, 15, 30, 12)


class SessionLogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p0_13_log_")
        self.folder = os.path.join(self.temp.name, "logs")

    def tearDown(self):
        self.temp.cleanup()

    def lines(self, log):
        text = "".join(Path(path).read_text(encoding="utf-8") for path in log.files())
        return text.splitlines()

    def test_lines_go_to_one_file_named_after_the_session(self):
        log = session_log.SessionLog(self.folder, started=NOW, pid=4242)
        for number in range(3):
            self.assertTrue(log.write("line %d" % number))
        log.close()
        self.assertEqual(os.path.basename(log.path), "animate-20261120-153012-4242.log")
        self.assertEqual(self.lines(log), ["line 0", "line 1", "line 2"])

    def test_a_full_file_rotates_and_the_newest_lines_stay(self):
        log = session_log.SessionLog(self.folder, max_bytes=300, started=NOW, pid=7)
        lines = ["%03d %s" % (number, "x" * 36) for number in range(40)]   # 41 bytes a line, 1640 in all
        for line in lines:
            self.assertTrue(log.write(line))
        log.close()
        current, older = log.path, log.path[:-len(".log")] + ".1.log"
        self.assertTrue(os.path.isfile(older))
        self.assertLessEqual(os.path.getsize(current), 300)
        self.assertLessEqual(os.path.getsize(older), 300)
        kept = self.lines(log)
        self.assertEqual(kept, lines[-len(kept):])   # the newest lines, in order, nothing in between missing
        self.assertGreaterEqual(len(kept), 300 // 41)

    def test_only_the_newest_sessions_are_kept_and_nothing_else_is_touched(self):
        os.makedirs(self.folder)
        old = ["animate-202501%02d-000000-%d" % (day, day) for day in range(1, 6)]
        for name in old:
            Path(self.folder, name + ".log").write_text("old\n", encoding="utf-8")
            Path(self.folder, name + ".1.log").write_text("older\n", encoding="utf-8")
        strangers = ["notes.txt", "animate-weird.log", "animate.log"]
        for name in strangers:
            Path(self.folder, name).write_text("mine\n", encoding="utf-8")
        log = session_log.SessionLog(self.folder, keep=3, started=NOW, pid=1)
        log.write("first line")
        log.close()
        left = sorted(os.listdir(self.folder))
        expected = sorted(strangers + [os.path.basename(log.path)] +
                          [name + suffix for name in old[-2:] for suffix in (".log", ".1.log")])
        self.assertEqual(left, expected)

    def test_a_failing_write_reports_instead_of_raising(self):
        blocker = os.path.join(self.temp.name, "not_a_folder")
        Path(blocker).write_text("a file where the folder should be", encoding="utf-8")
        log = session_log.SessionLog(os.path.join(blocker, "logs"), started=NOW, pid=2)
        self.assertFalse(log.write("lost line"))
        self.assertTrue(log.error)
        # the folder can be made later: the log works again and the error clears
        log.folder = self.folder
        self.assertTrue(log.write("kept line"))
        log.close()
        self.assertEqual(log.error, "")
        self.assertEqual(self.lines(log), ["kept line"])

    def test_records_read_like_activity_with_the_traceback_indented(self):
        record = {"time": "2026-11-20T15:30:12+07:00", "kind": "entry", "level": "WARNING", "count": 1,
                  "text": "Make Spring stopped with an error: RuntimeError: x",
                  "details": "Traceback (most recent call last):\n  File \"a.py\", line 1\nRuntimeError: x"}
        text = session_log.format_record(record)
        self.assertEqual(text.splitlines()[0], "2026-11-20T15:30:12+07:00 WARNING Make Spring stopped with an error: "
                                               "RuntimeError: x")
        self.assertTrue(all(line.startswith("    ") for line in text.splitlines()[1:]))
        self.assertEqual(len(text.splitlines()), 4)
        repeat = dict(record, count=3, repeat=True)
        self.assertIn("(again, x3)", session_log.format_record(repeat))
        opened = dict(record, kind="file", level="INFO", text="Opened a.blend", details=None)
        self.assertTrue(session_log.format_record(opened).endswith("[file]"))


if __name__ == "__main__":
    unittest.main()
