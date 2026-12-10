# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Long Animate tasks run a little at a time, so Blender keeps drawing and Esc can stop them (ROADMAP-10 S1-03).

Audit PERF-02, RELIABILITY-07, UX-03, ENG-V4 (part). Bakes of 10-80 s ran inside execute(): Windows greyed the window
out as "Not Responding" after 5 s, there was no progress and no way to stop a bake started on the wrong range. Here a
long task is a job: a generator that does one small step (one frame) per yield. One modal timer operator
(kyoushvi.run_job) drives it about TICK_SECONDS of work per tick and lets Blender redraw in between.

Words
    job       a name ("Make Spring": also the undo step's name), its steps and a commit
    steps     a generator; the work between two of its yields is one step (one frame of a bake, as a rule)
    commit    commit(context, value) runs once, after the generator returned `value`: it writes the keys
    runner    drives one job: ticks, progress, cancel, the undo step and the Activity line

Writing a job (lanes)
    def steps():
        with bake.stepping(scene, [rig]):                  # meshes hidden while frames are stepped
            samples = yield from bake.sample(scene, frames, read_pose)    # one yield per frame
        return samples                                      # nothing written yet: stopping here changes nothing
    def commit(context, samples):
        with keyops.Writer(rig, "spring", replace=True) as keys:          # all keys at once, at the end
            ...
    job = jobs.Job("Make Spring", steps(), commit=commit, summary=lambda result: "Hair & cloth made")
    return jobs.start(context, job, operator=self)          # from invoke(): modal; from execute(): pass modal=False

Rules for jobs
    - Write keys (and anything else the user would see) only in commit, or after the generator's last yield. Esc can
      stop the job only at a yield, so stopping then leaves the file as it was. Job(guard=owners) is a safety net
      for a job that cannot keep this rule: the owners' F-curves (keyops.snapshot), transforms and number
      properties (an armature's pose bones too) are kept when the job is made and put back when it stops or fails.
    - Keep a step short (one frame, ~1-50 ms): Esc and redraws wait for the step that is running.
    - Put cleanup in try/finally or a with-block inside the generator: stopping closes the generator at its yield
      (GeneratorExit), so finally blocks and bake.stepping's restore run.
    - An operator that starts a job has no "UNDO" in bl_options: the job pushes one undo step named after itself
      when it finishes (a modal operator's own undo step would be pushed before the work is done).
    - Inside a step, run sub-work with `yield from` (it stays cancellable). run_sync inside a running job's step
      runs inline as part of that job (no undo step, no Activity line of its own).

API
    Job(name, steps, *, commit=None, cancelled=None, summary=None, guard=(), undo=True, total=0, text="")
        cancelled(context) runs after the job was stopped (Esc, cancel(), another file opened, add-on disabled);
        summary(result) -> text for the Activity line when it finished (default "<name> finished in 2.4 s");
        total / text: progress shown before the first step reports its own.
    Progress(done, total=0, text="")   what a step yields to report progress (absolute numbers); a plain `yield`
        counts one step (done + 1). Anything else fails the job with TypeError.
    relabel(steps, done, total, text)   `yield from` it to run a sub-generator that reports Progress(done, total,
        text) at each of its yields (the thinning of Q-06 inside Copy Motion and the hair re-bake)
    start(context, job, operator=None, modal=None) -> {'FINISHED'} | {'CANCELLED'}
        In a window (not background mode) the job runs as kyoushvi.run_job and start returns at once; without one,
        or with modal=False (an operator's execute, so scripts get the result before the call returns), it runs to
        the end before start returns. {'CANCELLED'}: another job is running (said through operator.report or
        Activity), or the synchronous run was stopped. Errors of a synchronous run are raised.
    run_sync(job_or_generator, *, undo=False, log=False, context=None) -> the job's result
        Raises Cancelled when stopped (cancel() called from a step), Busy when another job is running (outside of
        it), and whatever a step or commit raised (after the generator was closed and the guard restored).
    begin(job, *, undo=True, log=True) -> Runner     make `job` the active job without driving it (the operator, tests)
    active() -> Runner | None, busy() -> bool, cancel(reason="") -> bool (True when there was a job to stop)
    would_refuse() -> bool   True when start() would refuse a new job now (character.poll_rig greys buttons then)
    A job that fails is logged as a red ERROR line with its traceback (S1-04).
    Runner: .job .state (READY RUNNING FINISHED CANCELLED FAILED) .running .done .total .text .fraction .seconds
        .remaining() .result .error .reason .ticks .longest_tick .undo_pushed; .tick(budget, context) -> True while
        there is more to do; .cancel(reason, context); .run(context) -> result (raises like run_sync)
    event_action(event_type, value) -> CANCEL | TICK | PASS | SWALLOW: what the operator does with an event. Only
        Esc (pressed) stops the job and only mouse motion passes (hover highlights); every other event is eaten, so
        no click, key, Ctrl+Z, drop or file load can change the scene under a running job.
    status_line(runner) -> "Make Spring: frame 340 · 39 % · about 12 s left · Esc to stop" (the status bar text)

This module imports bpy only inside the functions that need Blender, so its engine runs in plain Python
(tests/kyoushvi/s1_03_jobs_test.py). Spec: docs/kyoushvi/specs/S1-03.md.
"""
import collections
import math
import time

TICK_SECONDS = 0.05   # work per tick: Blender redraws between ticks (10-15 times a second)
TIMER_STEP = 0.01     # how often the operator's timer fires
MIN_GAP = 0.004       # two ticks are at least this far apart, so a second timer event cannot skip a redraw
DOT = " · "

READY, RUNNING, FINISHED, CANCELLED, FAILED = "READY", "RUNNING", "FINISHED", "CANCELLED", "FAILED"
CANCEL, TICK, PASS, SWALLOW = "CANCEL", "TICK", "PASS", "SWALLOW"
PASS_EVENTS = frozenset({"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"})   # motion only: hover highlights, never a change

Progress = collections.namedtuple("Progress", "done total text", defaults=(0, ""))


def relabel(steps, done, total, text):
    """Run generator `steps` as part of a job, reporting Progress(done, total, text) at each of its yields instead
    of what it yields (e.g. keyops.thin_owned_steps' plain yields, which would count past the job's total). Returns
    its result. Stopped at a yield (Esc), it is closed there, so its own clean-up runs."""
    try:
        while True:
            try:
                next(steps)
            except StopIteration as finished:
                return finished.value
            yield Progress(done, total, text)
    finally:
        steps.close()


class Busy(RuntimeError):
    """Another job is running; Animate runs one at a time."""


class Cancelled(RuntimeError):
    """The job was stopped before it finished; nothing of its commit was written."""


class Job:
    """A long task. See the module docstring for what each argument means."""

    def __init__(self, name, steps, *, commit=None, cancelled=None, summary=None, guard=(), undo=True, total=0,
                 text=""):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A job needs a name (it names the undo step and the status line)")
        if not hasattr(steps, "__iter__"):
            raise TypeError("A job's steps must be a generator or another iterable, not %r" % (steps,))
        for label, function in (("commit", commit), ("cancelled", cancelled), ("summary", summary)):
            if function is not None and not callable(function):
                raise TypeError("Job %s must be callable" % label)
        if total < 0:
            raise ValueError("Job total must be 0 (unknown) or more")
        self.name = name.strip()
        self.steps = steps
        self.commit = commit
        self.cancelled = cancelled
        self.summary = summary
        self.guard = tuple(guard)
        self.undo = bool(undo)
        self.total = int(total)
        self.text = str(text)

    def __repr__(self):
        return "Job(%r)" % self.name


# ---------------------------------------------------------------- hooks into Blender (replaced by the plain tests)
def _context():
    import bpy
    return bpy.context


def _log(context, level, text):
    """One Activity line; returns its entry (so the undo hint can be set) or None."""
    from setup_wizard.kyoushvi import activity
    return activity.log(context, getattr(activity, level), text)


def _log_exception(context, text, error):
    """A red ERROR line with the traceback of `error` (S1-04: a job that broke is an error, not a warning)."""
    from setup_wizard.kyoushvi import activity
    return activity.log_error(context, text, error)


def _push_undo(name):
    """Push one undo step named `name`. False when there is no undo stack (background mode has none: the step
    would be dropped anyway, and ed.undo cannot run there)."""
    import bpy
    if bpy.app.background or not bpy.ops.ed.undo_push.poll():
        return False
    bpy.ops.ed.undo_push(message=name)
    return True


_TRANSFORMS = ("rotation_mode", "location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")


def _values(owner):
    """What a removed F-curve leaves behind: Blender keeps a property at the last value its curve gave it. So the
    guard also keeps the owner's transforms and number properties (an object, its pose bones: IK_FK, sliders)."""
    targets = [owner]
    pose = getattr(owner, "pose", None) if getattr(owner, "type", None) == "ARMATURE" else None
    if pose is not None:
        targets.extend(pose.bones)
    values = []
    for target in targets:
        fields = {}
        for name in _TRANSFORMS:
            if hasattr(target, name):
                value = getattr(target, name)
                fields[name] = value if isinstance(value, str) else tuple(value)
        for key in target.keys():
            value = target[key]
            if isinstance(value, (int, float)):
                fields["[%s]" % key] = value
        values.append((target, fields))
    return values


def _put_values(values):
    for target, fields in values:
        for name, value in fields.items():
            if name.startswith("["):
                target[name[1:-1]] = value
            else:
                setattr(target, name, value)


def _snapshot(owner):
    from setup_wizard.kyoushvi import keyops
    return keyops.snapshot(owner), _values(owner)


def _restore(snapshot):
    from setup_wizard.kyoushvi import keyops
    keys, values = snapshot
    changed = keyops.restore(keys)
    _put_values(values)
    return changed


# ---------------------------------------------------------------- the runner
def _duration(seconds):
    seconds = max(0.0, float(seconds))
    if seconds < 90.0:
        return "%d s" % max(1, int(round(seconds)))
    return "%d min" % int(round(seconds / 60.0))


class Runner:
    """Drives one job. Made by begin(), start() and run_sync(); the operator and tests call tick() and cancel()."""

    def __init__(self, job, *, undo=False, log=False, nested=False, clock=time.perf_counter):
        if not isinstance(job, Job):
            raise TypeError("Runner needs a jobs.Job, not %r" % (job,))
        self.job = job
        self.state = READY
        self.done, self.total, self.text = 0, job.total, job.text
        self.result = None
        self.error = None
        self.reason = ""
        self.started = None
        self.ended = None
        self.ticks = 0
        self.longest_tick = 0.0
        self.undo, self.log, self.nested = bool(undo), bool(log), bool(nested)
        self.undo_pushed = False
        self.report = None   # the modal operator's report() while it drives this job
        self._clock = clock
        self._cancel_requested = False
        self._inside = False   # True while a step or the commit runs (a cancel() then waits for the step to end)
        # The guard is taken now, before anything ran: what the job's owners were when it was asked for.
        self._snapshots = [_snapshot(owner) for owner in job.guard]
        self._steps = iter(job.steps)

    def __repr__(self):
        return "<Runner %r %s %d/%d>" % (self.job.name, self.state, self.done, self.total)

    # ------------------------------------------------------------ facts
    @property
    def running(self):
        return self.state in (READY, RUNNING)

    @property
    def seconds(self):
        if self.started is None:
            return 0.0
        return (self.ended if self.ended is not None else self._clock()) - self.started

    @property
    def fraction(self):
        """How much is done (0..1), or None while the total is unknown."""
        if self.total <= 0:
            return None
        return min(1.0, max(0.0, self.done / float(self.total)))

    def remaining(self):
        """Seconds left at the speed so far, or None before half a second of work or without a total."""
        fraction, seconds = self.fraction, self.seconds
        if fraction is None or self.done <= 0 or seconds < 0.5 or not self.running:
            return None
        return seconds * (self.total - self.done) / float(self.done)

    # ------------------------------------------------------------ driving
    def tick(self, budget=TICK_SECONDS, context=None, *, raise_errors=False):
        """Run steps until `budget` seconds passed (at least one step). Returns True while there is more to do.

        When the generator ends, the commit, the undo step and the Activity line happen in this same tick. An error
        of a step or the commit fails the job: it is logged (raise_errors=False, the modal operator) or raised
        after the cleanup (raise_errors=True, run_sync)."""
        if not self.running:
            return False
        if self._inside:
            raise RuntimeError("A step of job '%s' tried to drive the job itself" % self.job.name)
        start = self._clock()
        if self.state == READY:
            self.state, self.started = RUNNING, start
        self._inside = True
        try:
            while True:
                if self._cancel_requested:
                    self._stop(context)
                    return False
                try:
                    value = next(self._steps)
                except StopIteration as stop:
                    self._complete(context, stop.value)
                    return False
                self._note(value)
                if self._clock() - start >= budget:
                    return True
        except Exception as error:
            self._fail(context, error, raised=raise_errors)
            if raise_errors:
                raise
            return False
        finally:
            self._inside = False
            took = self._clock() - start
            self.ticks += 1
            self.longest_tick = max(self.longest_tick, took)

    def run(self, context=None):
        """Drive the job to its end right here. Returns the result; raises Cancelled or the job's error."""
        self.tick(math.inf, context, raise_errors=True)
        if self.state == CANCELLED:
            raise Cancelled("%s was stopped%s" % (self.job.name, (": " + self.reason) if self.reason else ""))
        return self.result

    def cancel(self, reason="", context=None):
        """Stop the job: at once between ticks (Esc), or right after the step that is running when called from one.
        Returns False when the job had already ended."""
        if not self.running:
            return False
        if reason and not self.reason:
            self.reason = str(reason)
        if self._inside:
            self._cancel_requested = True
            return True
        self._stop(context)
        return True

    # ------------------------------------------------------------ inside
    def _note(self, value):
        if value is None:
            self.done += 1
        elif isinstance(value, Progress):
            self.done = int(value.done)
            if value.total:
                self.total = int(value.total)
            if value.text:
                self.text = str(value.text)
        else:
            raise TypeError("A step of job '%s' yielded %r; yield nothing or a jobs.Progress" % (self.job.name, value))

    def _complete(self, context, value):
        result = value
        if self.job.commit is not None:
            result = self.job.commit(context if context is not None else _context(), value)
        self.result = result
        self.state = FINISHED
        self.ended = self._clock()
        try:
            self._after_finish(context)
        finally:
            self._release()

    def _after_finish(self, context):
        """The undo step and the Activity line. The work is written by now and stays: a failure here is logged,
        never turned into a failed job."""
        if self.nested:
            return
        if self.undo:
            try:
                self.undo_pushed = bool(_push_undo(self.job.name))
            except Exception as error:  # noqa: BLE001 - the keys are written; only the undo step is missing
                # a WARNING, not an ERROR: the work is done. Logged inside the except, so it carries the traceback
                _log(context, "WARNING", "%s finished, but its undo step failed: %s: %s" % (
                    self.job.name, type(error).__name__, error))
        if not self.log:
            return
        text = None
        if self.job.summary is not None:
            try:
                text = self.job.summary(self.result)
            except Exception as error:  # noqa: BLE001 - the work is done and kept; only its line is missing
                _log(context, "WARNING", "%s finished, but its Activity line failed: %s: %s" % (
                    self.job.name, type(error).__name__, error))
        if not text:
            text = "%s finished in %.1f s" % (self.job.name, self.seconds)
        entry = _log(context, "SUCCESS", text)
        if entry is not None and self.undo_pushed:
            entry["undo"] = "Ctrl+Z"

    def _stop(self, context):
        self.state = CANCELLED
        self.ended = self._clock()
        problems = []
        try:
            self._close(problems)
            self._restore_guard(problems)
            if self.job.cancelled is not None:
                try:
                    self.job.cancelled(context if context is not None else _context())
                except Exception as error:  # noqa: BLE001 - logged below with the other problems
                    problems.append(error)
            if self.log and not self.nested:
                where = " at %d %%" % int(self.fraction * 100) if self.fraction is not None else ""
                because = " (%s)" % self.reason if self.reason else ""
                _log(context, "INFO", "%s stopped%s%s. Nothing was changed" % (self.job.name, where, because))
            for problem in problems:
                _log_exception(context, "%s did not stop cleanly: %s: %s. Copy Debug Info in About has the details"
                               % (self.job.name, type(problem).__name__, problem), problem)
        finally:
            self._release()

    def _fail(self, context, error, raised):
        """Clean up after `error`. Called inside the except block, so a report can carry the traceback."""
        self.state = FAILED
        self.error = error
        self.ended = self._clock()
        problems = []
        try:
            self._close(problems)
            self._restore_guard(problems)
            if not raised:   # nobody above will say it: the operator's report shows it in the status bar too
                text = "%s stopped with an error: %s: %s. Copy Debug Info in About has the details" % (
                    self.job.name, type(error).__name__, error)
                if self.report is not None:
                    self.report({"ERROR"}, text)   # Activity copies it, with the traceback being handled
                else:
                    _log_exception(context, text, error)
            for problem in problems:
                _log_exception(context, "%s did not stop cleanly: %s: %s" % (
                    self.job.name, type(problem).__name__, problem), problem)
        finally:
            self._release()

    def _close(self, problems):
        close = getattr(self._steps, "close", None)
        if close is None:
            return
        try:
            close()   # GeneratorExit at the yield: the job's finally blocks and with-blocks run
        except Exception as error:  # noqa: BLE001 - a cleanup of the job raised; the caller logs it
            problems.append(error)

    def _restore_guard(self, problems):
        snapshots, self._snapshots = self._snapshots, []
        for snapshot in snapshots:
            try:
                _restore(snapshot)
            except Exception as error:  # noqa: BLE001 - the caller logs it; the next snapshot is still restored
                problems.append(error)

    def _release(self):
        global _active
        if _active is self:
            _active = None


# ---------------------------------------------------------------- the active job
_active = None   # the Runner of the job that runs now, or None
_ui = {}         # while kyoushvi.run_job drives the active job: wm, window, timer, runner, last tick, total shown


def active():
    return _active


def busy():
    return _active is not None


def would_refuse():
    """True when start() would refuse a new job now: one runs, and this is not one of its own steps asking."""
    return _active is not None and not _active._inside


def begin(job, *, undo=True, log=True):
    """Make `job` the active job (raises Busy when there is one) and return its Runner, not yet started."""
    global _active
    if _active is not None:
        raise Busy("%s is still running" % _active.job.name)
    runner = Runner(job, undo=undo, log=log)
    _active = runner
    return runner


def cancel(reason="", context=None):
    """The cancel hook: Esc, another file opened, the add-on turned off. True when a job was told to stop."""
    runner = _active
    if runner is None:
        return False
    return runner.cancel(reason, context)


def run_sync(job, *, undo=False, log=False, context=None):
    """Run a job (or a bare generator) to its end before returning, as headless tests and window-less callers do."""
    global _active
    if not isinstance(job, Job):
        job = Job("Animate task", job)
    outer = _active
    nested = outer is not None
    if nested and not outer._inside:
        raise Busy("%s is still running" % outer.job.name)
    runner = Runner(job, undo=undo, log=log, nested=nested)
    if not nested:
        _active = runner
    try:
        return runner.run(context)
    finally:
        runner._release()


def busy_text():
    runner = _active
    if runner is None:
        return ""
    return "Animate is still busy with %s. Wait for it to finish, or press Esc to stop it" % runner.job.name


def event_action(event_type, value):
    """What the job operator does with one event (see the module docstring)."""
    if event_type == "ESC":
        return CANCEL if value == "PRESS" else SWALLOW
    if event_type == "TIMER":
        return TICK
    if event_type in PASS_EVENTS:
        return PASS
    return SWALLOW


def status_line(runner):
    head = runner.job.name + (": " + runner.text if runner.text else "")
    parts = [head]
    fraction = runner.fraction
    if fraction is not None:
        parts.append("%d %%" % int(fraction * 100))
    left = runner.remaining()
    if left is not None:
        parts.append("about %s left" % _duration(left))
    parts.append("Esc to stop")
    return DOT.join(parts)


# ---------------------------------------------------------------- Blender glue
def can_run_modal(context):
    """A modal job needs a window with an event loop: never in background mode (which still has a window)."""
    import bpy
    return (not bpy.app.background and getattr(context, "window", None) is not None
            and getattr(context, "window_manager", None) is not None)


def _refuse(context, operator):
    text = busy_text()
    if operator is not None:
        operator.report({"WARNING"}, text)
    else:
        _log(context, "WARNING", text)


def start(context, job, operator=None, modal=None):
    """Run `job` for an operator: modal in a window, synchronous otherwise. Returns the set the operator returns."""
    import bpy
    outer = _active
    if outer is not None and not outer._inside:
        _refuse(context, operator)
        return {"CANCELLED"}
    if outer is not None:
        modal = False   # asked from a step of the running job: part of that job's work
    elif modal is not False:
        modal = can_run_modal(context)
    if modal:
        runner = begin(job, undo=job.undo, log=True)
        try:
            result = bpy.ops.kyoushvi.run_job("INVOKE_DEFAULT")
        except Exception:
            runner.cancel("it could not start")
            raise
        if "RUNNING_MODAL" not in result:
            runner.cancel("it could not start")
            raise RuntimeError("%s could not start as a job (%s)" % (job.name, ", ".join(sorted(result))))
        return {"FINISHED"}
    try:
        run_sync(job, undo=job.undo, log=True, context=context)
    except Cancelled:
        return {"CANCELLED"}
    return {"FINISHED"}


def _redraw(window):
    screen = window.screen
    for area in screen.areas if screen is not None else ():
        if area.type in ("VIEW_3D", "DOPESHEET_EDITOR", "GRAPH_EDITOR", "TIMELINE"):
            area.tag_redraw()


def _show(runner):
    """Status bar text, cursor progress and a redraw of the job's window."""
    window, wm = _ui["window"], _ui["wm"]
    window.workspace.status_text_set(status_line(runner))
    if runner.total > 0:
        if _ui.get("total") != runner.total:
            if _ui.get("total"):
                wm.progress_end()
            wm.progress_begin(0, runner.total)
            _ui["total"] = runner.total
        wm.progress_update(runner.done)
    _redraw(window)


def _end_ui():
    """Take the timer, status text and progress away (once: a timer must not be removed twice)."""
    if not _ui:
        return
    wm, window, timer, total = _ui["wm"], _ui["window"], _ui["timer"], _ui.get("total")
    _ui.clear()
    wm.event_timer_remove(timer)
    if total:
        wm.progress_end()
    try:
        workspace = window.workspace
    except ReferenceError:   # the window was closed: its status bar went with it
        workspace = None
    if workspace is not None:
        workspace.status_text_set(None)
        _redraw(window)


_OPERATOR = None


def _operator_class():
    """kyoushvi.run_job, made when the add-on registers (this module imports without Blender)."""
    global _OPERATOR
    if _OPERATOR is not None:
        return _OPERATOR
    from setup_wizard.kyoushvi import activity

    class KYOUSHVI_OT_RunJob(activity.Operator):
        bl_idname = "kyoushvi.run_job"
        bl_label = "Animate Task"
        bl_description = ("Run a long Animate task a little at a time, so Blender keeps drawing. The status bar "
                          "shows how far it got; press Esc to stop it. Nothing is changed until it is done")
        bl_options = {"INTERNAL"}   # no UNDO: the job pushes its own undo step, named after it, once it is done

        @classmethod
        def poll(cls, context):
            return _active is not None and not _active._inside and not _ui and can_run_modal(context)

        def invoke(self, context, _event):
            runner = _active
            wm = context.window_manager
            runner.report = self.report
            _ui.update(wm=wm, window=context.window, runner=runner, last=0.0, total=0,
                       timer=wm.event_timer_add(TIMER_STEP, window=context.window))
            wm.modal_handler_add(self)
            _show(runner)
            return {"RUNNING_MODAL"}

        def modal(self, context, event):
            runner = _ui.get("runner")
            if runner is None or not runner.running:
                return self._end(runner)
            action = event_action(event.type, event.value)
            if action == PASS:
                return {"PASS_THROUGH"}
            if action == SWALLOW:
                return {"RUNNING_MODAL"}
            if action == CANCEL:
                runner.cancel("Esc", context)
            elif time.perf_counter() - _ui["last"] >= MIN_GAP:
                runner.tick(TICK_SECONDS, context)
                if _ui:
                    _ui["last"] = time.perf_counter()
            if runner.running:
                _show(runner)
                return {"RUNNING_MODAL"}
            return self._end(runner)

        def cancel(self, context):
            """Blender removes the operator: another file is loading, the window closes or Blender quits."""
            runner = _ui.get("runner")
            _end_ui()
            if runner is not None and runner.running:
                runner.cancel("Blender closed the task", context)

        def _end(self, runner):
            _end_ui()
            return {"FINISHED"} if runner is not None and runner.state == FINISHED else {"CANCELLED"}

    _OPERATOR = KYOUSHVI_OT_RunJob
    return _OPERATOR


def _on_load_pre(*_args):
    """Another file is about to load: stop the job while the old file's data is still there to restore."""
    cancel("another file was opened")


def _on_undo_pre(*_args):
    """An undo step is about to load (from a script: the operator eats Ctrl+Z): stop the job first."""
    cancel("an undo step was loaded")


_HANDLERS = (("load_pre", _on_load_pre), ("undo_pre", _on_undo_pre), ("redo_pre", _on_undo_pre))


def register():
    import bpy
    from bpy.app.handlers import persistent
    cls = _operator_class()
    if not cls.is_registered:
        bpy.utils.register_class(cls)
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler not in handlers:
            handlers.append(persistent(handler))


def unregister():
    import bpy
    cancel("Animate was turned off")
    _end_ui()
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler in handlers:
            handlers.remove(handler)
    cls = _OPERATOR
    if cls is not None and cls.is_registered:
        bpy.utils.unregister_class(cls)
