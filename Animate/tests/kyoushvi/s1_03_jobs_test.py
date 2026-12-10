# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-03: the job runner keeps its promises, without Blender.

Spec: docs/kyoushvi/specs/S1-03.md. jobs.py and bake.py import bpy only inside their Blender functions, so they load
here on their own (under their real module names, in empty stand-in packages). Time is a fake clock that each step
moves on, so the tick budget is checked to the millisecond; Blender's undo push, Activity and keyops snapshots are
replaced by recorders.

    python -m unittest tests/kyoushvi/s1_03_jobs_test.py
"""
import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path

FORK = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi"


def _load(name):
    for package in ("setup_wizard", "setup_wizard.kyoushvi"):
        if package not in sys.modules:
            stand_in = types.ModuleType(package)
            stand_in.__path__ = []
            sys.modules[package] = stand_in
    full = "setup_wizard.kyoushvi." + name
    spec = importlib.util.spec_from_file_location(full, FORK / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[full] = module
    setattr(sys.modules["setup_wizard.kyoushvi"], name, module)
    spec.loader.exec_module(module)
    return module


if "bpy" in sys.modules:
    raise SystemExit("run this test with plain Python, not inside Blender")
jobs = _load("jobs")
bake = _load("bake")


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Recorder:
    """Stands in for Activity, the undo stack and keyops snapshots."""

    def __init__(self):
        self.lines, self.undo, self.snapshots, self.restored = [], [], [], []

    def install(self, test):
        originals = {name: getattr(jobs, name) for name in ("_log", "_log_exception", "_push_undo", "_snapshot",
                                                             "_restore", "_context")}
        test.addCleanup(lambda: [setattr(jobs, name, value) for name, value in originals.items()])
        jobs._log = lambda context, level, text: self.lines.append((level, text)) or {"text": text}
        jobs._log_exception = lambda context, text, error: self.lines.append(("WARNING", text))
        jobs._push_undo = lambda name: self.undo.append(name) or True
        jobs._snapshot = lambda owner: self.snapshots.append(owner) or ("snap", owner)
        jobs._restore = lambda snapshot: self.restored.append(snapshot)
        jobs._context = lambda: "context"
        return self


class Work:
    """A job's steps: each takes `cost` seconds of the fake clock; what ran and how it ended is recorded."""

    def __init__(self, clock, count, cost=0.007, fail_at=None, cancel_at=None):
        self.clock, self.count, self.cost = clock, count, cost
        self.fail_at, self.cancel_at = fail_at, cancel_at
        self.ran, self.closed, self.finished = [], False, False

    def steps(self):
        try:
            for index in range(self.count):
                self.clock.now += self.cost
                self.ran.append(index)
                if index == self.fail_at:
                    raise ZeroDivisionError("step %d broke" % index)
                if index == self.cancel_at:
                    jobs.cancel("test")
                yield jobs.Progress(index + 1, self.count, "frame %d" % (index + 1))
            self.finished = True
            return list(self.ran)
        finally:
            self.closed = True


class Base(unittest.TestCase):
    def setUp(self):
        jobs._active = None
        self.addCleanup(setattr, jobs, "_active", None)
        self.clock = Clock()
        self.rec = Recorder().install(self)

    def runner(self, job, **options):
        """A runner on the fake clock, made the active job as begin() does."""
        options.setdefault("undo", True)
        options.setdefault("log", True)
        runner = jobs.Runner(job, clock=self.clock, **options)
        jobs._active = runner
        return runner


class TickBudget(Base):
    def test_ticks_take_the_budget_and_no_more_than_one_extra_step(self):
        # Times are binary fractions (1/128 s steps, a 1/16 s budget), so the fake clock adds up exactly.
        work = Work(self.clock, 100, cost=1 / 128)
        runner = self.runner(jobs.Job("Dummy", work.steps()))
        done_after = []
        while runner.tick(1 / 16):
            done_after.append(runner.done)
        # a tick stops after the step that reaches the budget: 8 steps of 7.8 ms = 62.5 ms
        self.assertEqual(done_after, [8 * k for k in range(1, 13)])
        self.assertEqual(runner.ticks, 13)
        self.assertEqual(runner.longest_tick, 1 / 16)
        work = Work(self.clock, 100, cost=0.007)   # a step that does not divide the budget: one step over, no more
        runner = self.runner(jobs.Job("Dummy", work.steps()))
        while runner.tick(0.05):
            pass
        self.assertGreaterEqual(runner.longest_tick, 0.05)
        self.assertLessEqual(runner.longest_tick, 0.05 + 0.007 + 1e-9)
        self.assertEqual(runner.state, jobs.FINISHED)
        self.assertEqual(runner.result, list(range(100)))

    def test_a_slow_step_makes_one_long_tick_not_more(self):
        work = Work(self.clock, 5, cost=0.2)
        runner = self.runner(jobs.Job("Slow", work.steps()))
        per_tick = []
        while True:
            before = runner.done
            more = runner.tick(0.05)
            per_tick.append(runner.done - before)
            if not more:
                break
        self.assertEqual(per_tick, [1, 1, 1, 1, 1, 0])   # the last tick finds the end and commits
        self.assertAlmostEqual(runner.longest_tick, 0.2, places=9)

    def test_progress_fraction_and_time_left_follow_the_clock(self):
        work = Work(self.clock, 400, cost=1 / 256)
        runner = self.runner(jobs.Job("Make Spring", work.steps()))
        while runner.done < 96:
            runner.tick(1 / 16)
        self.assertEqual((runner.done, runner.ticks), (96, 6))
        self.assertEqual(runner.seconds, 0.375)
        self.assertEqual(runner.fraction, 0.24)
        self.assertIsNone(runner.remaining())   # under half a second of work: too early to guess
        self.assertEqual(jobs.status_line(runner), "Make Spring: frame 96 · 24 % · Esc to stop")
        while runner.done < 160:
            runner.tick(1 / 16)
        self.assertEqual(runner.seconds, 0.625)
        self.assertEqual(runner.remaining(), 0.625 * 240 / 160)   # 0.625 s for 160 frames, 240 to go: 0.94 s
        self.assertEqual(jobs.status_line(runner), "Make Spring: frame 160 · 40 % · about 1 s left · Esc to stop")
        work = Work(self.clock, 4000, cost=1 / 256)   # ten times longer: the estimate grows with it
        runner = self.runner(jobs.Job("Make Spring", work.steps()))
        while runner.done < 1600:
            runner.tick(1 / 16)
        self.assertEqual(runner.remaining(), 6.25 * 2400 / 1600)
        self.assertEqual(jobs.status_line(runner), "Make Spring: frame 1600 · 40 % · about 9 s left · Esc to stop")

    def test_plain_yields_count_steps_and_unknown_totals_show_no_percent(self):
        def steps():
            for _ in range(7):
                self.clock.now += 0.001
                yield
        runner = self.runner(jobs.Job("Count", steps()))
        runner.tick(0.0035)
        self.assertEqual(runner.done, 4)
        self.assertIsNone(runner.fraction)
        self.assertIsNone(runner.remaining())
        self.assertEqual(jobs.status_line(runner), "Count · Esc to stop")
        runner.tick(1.0)
        self.assertEqual((runner.state, runner.done), (jobs.FINISHED, 7))

    def test_a_wrong_yield_fails_the_job_and_closes_its_steps(self):
        closed = []

        def steps():
            try:
                yield "frame 1"
            finally:
                closed.append(True)
        runner = self.runner(jobs.Job("Odd", steps()))
        self.assertFalse(runner.tick())
        self.assertEqual(runner.state, jobs.FAILED)
        self.assertIsInstance(runner.error, TypeError)
        self.assertEqual(closed, [True])
        self.assertIsNone(jobs.active())


class CommitAndUndo(Base):
    def test_commit_runs_once_with_the_steps_result_then_one_undo_step(self):
        work = Work(self.clock, 30)
        commits = []
        job = jobs.Job("Make Spring", work.steps(), commit=lambda context, value: commits.append(value) or "keys",
                       summary=lambda result: "Hair & cloth made (%s)" % result)
        runner = self.runner(job)
        while runner.tick(0.05):
            self.assertEqual(commits, [])   # nothing is written while frames are stepped
        self.assertEqual(commits, [list(range(30))])
        self.assertEqual(runner.result, "keys")
        self.assertEqual(self.rec.undo, ["Make Spring"])
        self.assertEqual(self.rec.lines, [("SUCCESS", "Hair & cloth made (keys)")])
        self.assertTrue(runner.undo_pushed)
        self.assertIsNone(jobs.active())

    def test_default_activity_line_says_how_long_it_took(self):
        work = Work(self.clock, 50, cost=0.01)
        runner = self.runner(jobs.Job("Copy Motion", work.steps()))
        while runner.tick(0.05):
            pass
        self.assertEqual(self.rec.lines, [("SUCCESS", "Copy Motion finished in 0.5 s")])

    def test_no_undo_step_when_the_job_asks_for_none(self):
        runner = self.runner(jobs.Job("Quiet", Work(self.clock, 3).steps()), undo=False, log=False)
        runner.tick(1.0)
        self.assertEqual((self.rec.undo, self.rec.lines), ([], []))

    def test_a_failing_commit_restores_the_guard_and_pushes_no_undo(self):
        def commit(context, value):
            raise KeyError("half written")
        runner = self.runner(jobs.Job("Ragdoll", Work(self.clock, 4).steps(), commit=commit, guard=["rig"]))
        self.assertEqual(self.rec.snapshots, ["rig"])   # taken when the job was made, before any step
        runner.tick(1.0)
        self.assertEqual(runner.state, jobs.FAILED)
        self.assertEqual(self.rec.restored, [("snap", "rig")])
        self.assertEqual(self.rec.undo, [])
        self.assertTrue(any(level == "WARNING" and "Ragdoll stopped with an error: KeyError" in text
                            for level, text in self.rec.lines), self.rec.lines)


class Cancel(Base):
    def test_cancel_between_ticks_at_every_point_writes_nothing(self):
        for ticks_before in range(0, 8):   # 60 steps, 8 per tick: the 8th tick would finish
            with self.subTest(ticks_before=ticks_before):
                self.rec.lines.clear()
                work = Work(self.clock, 60)
                commits, stopped = [], []
                job = jobs.Job("Dummy", work.steps(), commit=lambda c, v: commits.append(v),
                               cancelled=lambda context: stopped.append(context), guard=["rig"])
                runner = self.runner(job)
                for _ in range(ticks_before):
                    runner.tick(0.05)
                self.assertTrue(jobs.cancel("Esc"))
                self.assertEqual(runner.state, jobs.CANCELLED)
                self.assertEqual(commits, [])
                self.assertEqual(stopped, ["context"])
                self.assertTrue(work.closed or ticks_before == 0)   # a generator never started has nothing to close
                self.assertFalse(work.finished)
                self.assertEqual(self.rec.restored[-1], ("snap", "rig"))
                self.assertIsNone(jobs.active())
                self.assertFalse(runner.tick())   # a stopped job never runs again
                self.assertEqual(len(work.ran), 8 * ticks_before)
                self.assertTrue(self.rec.lines[-1][1].startswith("Dummy stopped"), self.rec.lines)
                self.assertTrue(self.rec.lines[-1][1].endswith("(Esc). Nothing was changed"), self.rec.lines)

    def test_cancel_from_inside_a_step_stops_after_that_step(self):
        work = Work(self.clock, 200, cancel_at=41)
        commits = []
        job = jobs.Job("Dummy", work.steps(), commit=lambda c, v: commits.append(v))
        with self.assertRaises(jobs.Cancelled):
            jobs.run_sync(job)
        self.assertEqual(work.ran, list(range(42)))   # the step that asked finished, no other ran
        self.assertTrue(work.closed)
        self.assertEqual(commits, [])
        self.assertIsNone(jobs.active())

    def test_cancel_with_nothing_running(self):
        self.assertFalse(jobs.cancel())


class Errors(Base):
    def test_run_sync_raises_the_steps_own_error_after_cleaning_up(self):
        work = Work(self.clock, 100, fail_at=37)
        job = jobs.Job("Dummy", work.steps(), commit=lambda c, v: self.fail("no commit after an error"),
                       guard=["rig", "camera"])
        with self.assertRaises(ZeroDivisionError) as caught:
            jobs.run_sync(job)
        self.assertEqual(str(caught.exception), "step 37 broke")
        self.assertTrue(work.closed)
        self.assertEqual(self.rec.restored, [("snap", "rig"), ("snap", "camera")])
        self.assertIsNone(jobs.active())
        self.assertEqual(self.rec.lines, [])   # the caller (an operator's wrapper) says it, not the runner twice

    def test_modal_error_is_reported_while_its_traceback_is_at_hand(self):
        seen = []

        def report(kind, text):
            seen.append((kind, text, sys.exc_info()[0]))
        work = Work(self.clock, 100, fail_at=12)
        runner = self.runner(jobs.Job("Dummy", work.steps()))
        runner.report = report
        while runner.tick(0.05):
            pass
        self.assertEqual(runner.state, jobs.FAILED)
        self.assertEqual(len(seen), 1)
        kind, text, handling = seen[0]
        self.assertEqual(kind, {"ERROR"})
        self.assertIn("Dummy stopped with an error: ZeroDivisionError: step 12 broke", text)
        self.assertIs(handling, ZeroDivisionError)   # Activity attaches the traceback being handled

    def test_a_cleanup_that_raises_is_logged_not_hidden(self):
        def steps():
            try:
                yield
                yield
            finally:
                raise OSError("could not show the meshes again")
        runner = self.runner(jobs.Job("Dummy", steps(), total=2))
        runner.tick(0.0)
        self.assertTrue(jobs.cancel())
        self.assertEqual(runner.state, jobs.CANCELLED)
        self.assertTrue(any("did not stop cleanly: OSError: could not show the meshes again" in text
                            for _level, text in self.rec.lines), self.rec.lines)


class OneAtATime(Base):
    def test_a_second_job_is_refused_while_one_runs(self):
        jobs.begin(jobs.Job("First", Work(self.clock, 5).steps()))
        with self.assertRaises(jobs.Busy):
            jobs.begin(jobs.Job("Second", Work(self.clock, 5).steps()))
        with self.assertRaises(jobs.Busy):
            jobs.run_sync(jobs.Job("Third", Work(self.clock, 5).steps()))
        self.assertEqual(jobs.busy_text(), "Animate is still busy with First. Wait for it to finish, or press Esc "
                                           "to stop it")
        jobs.cancel()
        self.assertEqual(jobs.run_sync(jobs.Job("Fourth", Work(self.clock, 3).steps())), [0, 1, 2])

    def test_run_sync_inside_a_running_step_runs_inline(self):
        inner_results = []

        def outer():
            yield
            inner_results.append(jobs.run_sync(jobs.Job("Inner", Work(self.clock, 4).steps()), undo=True, log=True))
            yield
            return "outer done"
        runner = self.runner(jobs.Job("Outer", outer()))
        while runner.tick(1.0):
            pass
        self.assertEqual(inner_results, [[0, 1, 2, 3]])
        self.assertEqual(runner.result, "outer done")
        self.assertEqual(self.rec.undo, ["Outer"])   # one undo step, the outer job's
        self.assertEqual([text for _level, text in self.rec.lines], ["Outer finished in 0.0 s"])

    def test_a_step_cannot_drive_its_own_job(self):
        def steps():
            jobs.active().tick()
            yield
        runner = self.runner(jobs.Job("Loop", steps()))
        runner.tick()
        self.assertEqual(runner.state, jobs.FAILED)
        self.assertIsInstance(runner.error, RuntimeError)


class Events(unittest.TestCase):
    def test_only_esc_stops_and_only_mouse_motion_passes(self):
        self.assertEqual(jobs.event_action("ESC", "PRESS"), jobs.CANCEL)
        self.assertEqual(jobs.event_action("ESC", "RELEASE"), jobs.SWALLOW)
        self.assertEqual(jobs.event_action("TIMER", "NOTHING"), jobs.TICK)
        for kind in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE"):
            self.assertEqual(jobs.event_action(kind, "NOTHING"), jobs.PASS)
        for kind, value in (("LEFTMOUSE", "PRESS"), ("RIGHTMOUSE", "PRESS"), ("WHEELUPMOUSE", "PRESS"),
                            ("Z", "PRESS"), ("DEL", "PRESS"), ("RET", "PRESS"), ("TIMER0", "NOTHING"),
                            ("NDOF_MOTION", "NOTHING"), ("WINDOW_DEACTIVATE", "NOTHING"), ("TEXTINPUT", "NOTHING")):
            self.assertEqual(jobs.event_action(kind, value), jobs.SWALLOW, kind)


class Jobs(unittest.TestCase):
    def test_a_job_needs_a_name_and_steps(self):
        with self.assertRaises(ValueError):
            jobs.Job("  ", iter(()))
        with self.assertRaises(TypeError):
            jobs.Job("Dummy", 12)
        with self.assertRaises(TypeError):
            jobs.Job("Dummy", iter(()), commit="later")

    def test_durations_read_well(self):
        self.assertEqual([jobs._duration(s) for s in (0.2, 12.4, 89.0, 150.0)], ["1 s", "12 s", "89 s", "2 min"])


class FakeScene:
    def __init__(self):
        self.calls = []

    def frame_set(self, frame, subframe=0.0):
        self.calls.append((frame, subframe))


class Sample(unittest.TestCase):
    def test_sample_steps_whole_and_fractional_frames_in_order(self):
        scene = FakeScene()
        steps = bake.sample(scene, [1, 2.5, -1.25, 3.0], lambda frame: frame * 10)
        progress = list_until_return(steps)
        self.assertEqual(scene.calls, [(1, 0.0), (2, 0.5), (-2, 0.75), (3, 0.0)])
        self.assertEqual([p.done for p in progress.yielded], [1, 2, 3, 4])
        self.assertEqual({p.total for p in progress.yielded}, {4})
        self.assertEqual([p.text for p in progress.yielded], ["frame 1", "frame 2.50", "frame -1.25", "frame 3"])
        self.assertEqual(progress.value, [10, 25.0, -12.5, 30.0])

    def test_sample_closed_early_steps_no_further_frame(self):
        scene = FakeScene()
        steps = bake.sample(scene, range(100), lambda frame: frame)
        for _ in range(10):
            next(steps)
        steps.close()
        self.assertEqual(len(scene.calls), 10)

    def test_sample_as_a_job_through_run_sync(self):
        scene = FakeScene()
        result = jobs.run_sync(jobs.Job("Bake", bake.sample(scene, range(1, 1801), math.sqrt), undo=False))
        self.assertEqual(len(result), 1800)
        self.assertEqual(result[-1], math.sqrt(1800))
        self.assertEqual(scene.calls[0], (1, 0.0))
        self.assertEqual(scene.calls[-1], (1800, 0.0))


class Yielded:
    def __init__(self):
        self.yielded, self.value = [], None


def list_until_return(generator):
    out = Yielded()
    while True:
        try:
            out.yielded.append(next(generator))
        except StopIteration as stop:
            out.value = stop.value
            return out


if __name__ == "__main__":
    unittest.main()
