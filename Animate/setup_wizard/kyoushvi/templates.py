# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-10: short templates. One button chains Animate's own buttons, song -> motion -> face -> shot, for the picked
character, so a set-up character becomes a short ready to render in a few clicks (PRODUCT-03).

    Dance        Add Song, Fit to Song, Make Dance, Make Magic, Make Shot Ready
    Sing         Add Song, Fit to Song, Lipsync from Vocal, Make Idle, Make Eyes, Make Shot Ready (Face framing)
    Showcase     Make Idle, Make Shot Ready (Orbit camera: the camera slowly turns around the character)
    Pose reveal  Apply the library pose (held, then the pose at the end), Make Idle, Make Shot Ready

How it runs
    - The files a template needs (the song, the vocal for Sing) are asked once, up front, in one small dialog; what
      the scene already has (its song, the character's vocal) is filled in. A missing input stops the template
      before anything changes, with one Activity line that says what to do.
    - The chain is one job (jobs.py): each step presses the existing button (bpy.ops, so registry's after-Make hooks
      and every keyops ledger rule apply) and runs inline as part of the job. Each step pushes its own undo step
      ("Dance: Make Dance"), so Ctrl+Z takes the steps back one at a time.
    - A step whose result is already on the character (a Dance, an Idle, a lipsync, Eyes, the song) is kept, not
      made again: a template never replaces what the user made before, and never writes over the user's keys.
    - Esc (or a step that fails) stops the rest, and the steps already done are taken back with their own Clear
      buttons, newest first (the ledger gives the user's keys back exactly); the frame range, the frame and the
      panel settings the template set go back too. The rig is then exactly as before the template.

Spec: docs/kyoushvi/specs/U-10.md. Test: tests/kyoushvi/u_10_templates_blender.py.
"""
import os
import time
from dataclasses import dataclass, field

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from setup_wizard.kyoushvi import activity, character, jobs, results
from setup_wizard.kyoushvi.activity import Operator

SONG, FIT, DANCE, MAGIC, LIPSYNC, IDLE, EYES, POSE, SHOT = (
    "SONG", "FIT", "DANCE", "MAGIC", "LIPSYNC", "IDLE", "EYES", "POSE", "SHOT")
LABELS = {SONG: "Add Song", FIT: "Fit to Song", DANCE: "Make Dance", MAGIC: "Make Magic",
          LIPSYNC: "Lipsync from Vocal", IDLE: "Make Idle", EYES: "Make Eyes", POSE: "Apply Pose",
          SHOT: "Make Shot Ready"}
REVEAL_SECONDS = 0.75   # Pose reveal: the character turns into the pose over 0.75 s before the pose key
POSE_END_SECONDS = 1.0  # ... and holds the pose for the last second of the shot


@dataclass(frozen=True)
class Template:
    id: str
    label: str
    icon: str
    steps: tuple
    song: bool = False      # it needs the song (asked when the scene has none)
    vocal: bool = False     # it needs a vocal-only file (asked when the character has none)
    pose: bool = False      # it needs a pose picked in Poses & library
    framing: str = ""       # the Shot framing it sets before Make Shot Ready ("" keeps the panel's)
    move: str = ""          # the Shot camera move it sets ("" keeps the panel's)
    text: str = ""


TEMPLATES = (
    Template("DANCE", "Dance", "SOUND", (SONG, FIT, DANCE, MAGIC, SHOT), song=True,
             text="The character dances to the song's beat with Magic's finishing touches, framed for a short"),
    Template("SING", "Sing", "SPEAKER", (SONG, FIT, LIPSYNC, IDLE, EYES, SHOT), song=True, vocal=True,
             framing="FACE", text="The character sings the vocal (lipsync), breathes and blinks, framed on the face"),
    Template("SHOWCASE", "Showcase", "CON_ROTLIKE", (IDLE, SHOT), move="ORBIT",
             text="The character stands and breathes while the camera slowly turns around it"),
    Template("POSE", "Pose reveal", "ARMATURE_DATA", (POSE, IDLE, SHOT), pose=True,
             text="The character breathes, then turns into the pose picked in Poses & library for the last second"),
)
_BY_ID = {item.id: item for item in TEMPLATES}

_after_step = None   # test seam: callable(index, step key) run after each finished step (the test presses Esc there)


def template(template_id):
    return _BY_ID[template_id]


# ---------------------------------------------------------------- inputs
def _song_module():
    from setup_wizard.kyoushvi import song
    return song


def scene_song(scene):
    """The path of the song already in the scene's Song slot, or ""."""
    song = _song_module()
    strip = song.strip(scene)
    return song.song_path(strip) if strip is not None else ""


def known_vocal(context):
    return getattr(context.scene, "ky_lipsync_path", "")


def pose_entry(scene):
    from setup_wizard.kyoushvi import pose_library
    entry = pose_library.selected_entry(scene)
    return entry if entry is not None and entry.get("kind") == "pose" else None


def questions(context, template_id):
    """The files the template's dialog asks for in this scene: a subset of ("song", "vocal")."""
    chosen = template(template_id)
    asked = []
    if chosen.song and not scene_song(context.scene):
        asked.append("song")
    if chosen.vocal and not known_vocal(context):
        asked.append("vocal")
    return tuple(asked)


def _is_file(path):
    return bool(path) and os.path.isfile(bpy.path.abspath(path))


def missing(context, template_id, song_path="", vocal_path=""):
    """One plain line saying what the template still needs, or "" when it can run."""
    chosen = template(template_id)
    name = chosen.label
    if character.current(context) is None:
        return "%s needs a set-up character: pick one at the top of the Animate tab first" % name
    if chosen.song and not _is_file(song_path or scene_song(context.scene)):
        return ("%s needs a song: choose the song file in the %s dialog (or Add Song in the Shot tab), then press %s "
                "again" % (name, name, name))
    if chosen.vocal and not _is_file(vocal_path or known_vocal(context)):
        return ("%s needs a vocal-only file (an acapella) for the lipsync: choose it in the %s dialog, then press %s "
                "again" % (name, name, name))
    if chosen.pose and pose_entry(context.scene) is None:
        return "%s needs a pose: pick one in Poses & library (Pose tab), then press %s again" % (name, name)
    return ""


# ---------------------------------------------------------------- the plan of one run
@dataclass
class Plan:
    template: Template
    rig_name: str
    song_path: str = ""
    vocal_path: str = ""
    done: list = field(default_factory=list)       # step keys this run made, in order
    kept: list = field(default_factory=list)       # step keys already on the character (not made again)
    scene_before: dict = field(default_factory=dict)
    pose_before: object = None
    stopped: str = ""                               # why it stopped ("" = finished)
    rolled_back: bool = False
    started: float = 0.0


_FRAMES = ("frame_start", "frame_end", "frame_current")
_PANEL = ("ky_shot_framing", "ky_shot_move", "ky_library_key", "ky_library_blend", "ky_lipsync_path")


def _remember_scene(scene):
    kept = {name: getattr(scene, name) for name in _FRAMES}
    for name in _PANEL:
        if hasattr(scene, name):
            kept[name] = getattr(scene, name)
    return kept


def _put_back_scene(scene, kept):
    for name in ("frame_start", "frame_end"):
        if getattr(scene, name) != kept[name]:
            setattr(scene, name, kept[name])
    for name in _PANEL:   # only what differs: the Shot settings' update reframes the shot
        if name in kept and getattr(scene, name) != kept[name]:
            setattr(scene, name, kept[name])
    scene.frame_set(kept["frame_current"])


def _rig(plan):
    return bpy.data.objects.get(plan.rig_name)


def _press(idname, **props):
    module, name = idname.split(".")
    return getattr(getattr(bpy.ops, module), name)("EXEC_DEFAULT", **props)


def _push_undo(text):
    """One undo step named `text` (a window only: background Blender has no undo stack)."""
    if bpy.app.background or not bpy.ops.ed.undo_push.poll():
        return False
    bpy.ops.ed.undo_push(message=text)
    return True


# ---------------------------------------------------------------- the steps
_FEATURE = {DANCE: results.DANCE, MAGIC: results.MAGIC, LIPSYNC: results.LIPSYNC, IDLE: results.IDLE}


def _already(key, context, plan):
    """True when the step's result is on the character already: the template keeps it."""
    rig = _rig(plan)
    scene = context.scene
    if key == SONG:
        here = scene_song(scene)
        return bool(here) and (not plan.song_path or os.path.normcase(bpy.path.abspath(plan.song_path))
                               == os.path.normcase(here))
    if key == FIT:
        return _song_module().is_fitted(scene)
    if key in _FEATURE:
        return results.has_result(rig, _FEATURE[key])
    if key == EYES:
        from setup_wizard.kyoushvi import face_semantic
        return face_semantic.has_result(rig)
    return False


def _run(key, context, plan):
    scene = context.scene
    chosen = plan.template
    simple = {DANCE: "kyoushvi.make_bounce", MAGIC: "kyoushvi.magic", IDLE: "kyoushvi.make_idle",
              EYES: "kyoushvi.make_eyes"}
    if key in simple:
        return _press(simple[key])
    if key in (SONG, FIT):   # Song slot buttons refuse while any job runs: their own functions, as they do it
        return _song_step(key, context, plan)
    if key == LIPSYNC:   # the vocal starts with the song (the scene start when there is no song)
        strip = _song_module().strip(scene)
        frame = scene.frame_current
        scene.frame_set(int(round(strip.frame_start)) if strip is not None else scene.frame_start)
        try:
            return _press("kyoushvi.lipsync", filepath=plan.vocal_path or known_vocal(context))
        finally:
            scene.frame_set(frame)
    if key == POSE:
        return _pose_reveal(context, plan)
    if key == SHOT:
        if chosen.framing and scene.ky_shot_framing != chosen.framing:
            scene.ky_shot_framing = chosen.framing
        if chosen.move and scene.ky_shot_move != chosen.move:
            scene.ky_shot_move = chosen.move
        return _press("kyoushvi.make_shot_ready")
    raise ValueError("unknown template step %r" % key)


def _song_step(key, context, plan):
    """Add Song / Fit to Song as their buttons do it (song.add fits the scene to the song), with their Activity
    line. The buttons themselves refuse while a job runs (song._SongOperator.poll uses jobs.busy())."""
    from setup_wizard.kyoushvi import timebase
    song = _song_module()
    scene = context.scene
    if key == FIT:
        first, last = song.fit_range(scene)
        activity.log(context, activity.INFO, "The scene is frames %d-%d, as long as the song" % (first, last))
        return {"FINISHED"}
    try:
        item = song.add(scene, plan.song_path)
    except ValueError as error:
        activity.log(context, activity.WARNING, str(error))
        return {"CANCELLED"}
    activity.log(context, activity.INFO, "Song: %s, %s. The scene is frames %d-%d now" % (
        song.file_name(item), timebase.describe(song.seconds(scene), scene), scene.frame_start, scene.frame_end))
    return {"FINISHED"}


def _pose_reveal(context, plan):
    """The picked library pose keyed for the shot's last second, and the pose the character has now keyed
    REVEAL_SECONDS before it (Blend 0): it holds still, then turns into the pose."""
    from setup_wizard.kyoushvi import keyops, timebase
    scene = context.scene
    rig = _rig(plan)
    plan.pose_before = (keyops.snapshot(rig), _values(rig))
    end = max(scene.frame_start, scene.frame_end - timebase.frame_count(POSE_END_SECONDS, scene))
    hold = max(scene.frame_start, end - timebase.frame_count(REVEAL_SECONDS, scene))
    frame, key, blend = scene.frame_current, scene.ky_library_key, scene.ky_library_blend
    scene.ky_library_key = True
    try:
        for at, mix in ((hold, 0.0), (end, 1.0)):
            scene.ky_library_blend = mix
            scene.frame_set(at)
            result = _press("kyoushvi.apply_library_item")
            if "FINISHED" not in result:
                return result
        return {"FINISHED"}
    finally:
        scene.ky_library_key, scene.ky_library_blend = key, blend
        scene.frame_set(frame)


def _values(rig):
    """The rig's and its pose bones' transforms and number properties (what Apply Pose sets besides keys)."""
    kept = []
    for target in [rig] + list(rig.pose.bones):
        fields = {name: tuple(getattr(target, name))
                  for name in ("location", "rotation_quaternion", "rotation_euler", "scale")}
        for name in target.keys():
            if isinstance(target[name], (int, float)):
                fields["[%s]" % name] = target[name]
        kept.append((None if target is rig else target.name, fields))
    return kept


def _put_values(rig, kept):
    for name, fields in kept:
        target = rig if name is None else rig.pose.bones.get(name)
        if target is None:
            continue
        for prop, value in fields.items():
            if prop.startswith("["):
                target[prop[1:-1]] = value
            else:
                setattr(target, prop, value)


def _undo(key, context, plan):
    """Take back what step `key` made, with the feature's own Clear (the ledger gives the user's keys back)."""
    clears = {DANCE: "kyoushvi.clear_bounce", MAGIC: "kyoushvi.undo_magic", IDLE: "kyoushvi.clear_idle",
              EYES: "kyoushvi.clear_eyes"}
    if key in clears:
        _press(clears[key])
    elif key == SONG:
        _song_module().remove(context.scene)
    elif key == LIPSYNC:
        _press("kyoushvi.clear_lipsync")
        if bpy.ops.kyoushvi.lipsync_clear_audio.poll():
            _press("kyoushvi.lipsync_clear_audio")
    elif key == POSE and plan.pose_before is not None:
        from setup_wizard.kyoushvi import keyops
        keys, values = plan.pose_before
        keyops.restore(keys)
        _put_values(_rig(plan), values)
    # FIT and SHOT: the frame range and the panel settings go back with the scene below. Make Shot Ready is the last
    # step, so a template that stops never leaves a shot of its own.


def rollback(context, plan):
    """Take back every step this run made, newest first, then the scene settings it changed. Returns problems."""
    problems = []
    for key in reversed(plan.done):
        try:
            _undo(key, context, plan)
        except Exception as error:  # noqa: BLE001 - the other steps still go back; the caller logs every problem
            problems.append("%s: %s" % (LABELS[key], error))
    plan.done = []
    try:
        _put_back_scene(context.scene, plan.scene_before)
    except Exception as error:  # noqa: BLE001 - logged by the caller
        problems.append("scene settings: %s" % error)
    plan.rolled_back = True
    return problems


def _rollback_logged(context, plan):
    problems = rollback(context, plan)
    _push_undo("%s stopped" % plan.template.label)
    if problems:
        activity.log(context, activity.ERROR, "%s could not take back everything: %s. Ctrl+Z goes back step by step"
                     % (plan.template.label, "; ".join(problems)))


def _rollback_later(plan):
    """Esc in a window stops the job between two ticks, when no button may start a job: Clear runs right after."""
    def later():
        window = next(iter(bpy.context.window_manager.windows), None)
        if window is None:
            _rollback_logged(bpy.context, plan)
            return None
        with bpy.context.temp_override(window=window, screen=window.screen):
            _rollback_logged(bpy.context, plan)
        return None
    bpy.app.timers.register(later, first_interval=0.0)


def _steps(context, plan):
    chosen = plan.template
    total = len(chosen.steps)
    try:
        for index, key in enumerate(chosen.steps):
            yield jobs.Progress(index, total + 1, LABELS[key])
            if _already(key, context, plan):
                plan.kept.append(key)
                continue
            result = _run(key, context, plan)
            if "FINISHED" not in result:
                plan.stopped = "%s did not finish (the line above says why)" % LABELS[key]
                break
            plan.done.append(key)
            _push_undo("%s: %s" % (chosen.label, LABELS[key]))
            if _after_step is not None:
                _after_step(index, key)
        if plan.stopped:
            _rollback_logged(context, plan)
        yield jobs.Progress(total, total + 1, "Done")
    except GeneratorExit:   # Esc: the rest stops, and what was done goes back
        if jobs.would_refuse():
            _rollback_later(plan)
        else:
            _rollback_logged(context, plan)
        raise
    except Exception:
        _rollback_logged(context, plan)
        raise
    return plan


def _summary(plan):
    chosen = plan.template
    if plan.stopped:
        return "%s stopped: %s. Nothing was changed" % (chosen.label, plan.stopped)
    made = ", ".join(LABELS[key] for key in plan.done) or "nothing new"
    kept = ("; kept what was there: %s" % ", ".join(LABELS[key] for key in plan.kept)) if plan.kept else ""
    return "%s ready in %.1f s: %s%s. Press Render Video (Shot tab) for the MP4" % (
        chosen.label, time.perf_counter() - plan.started, made, kept)


def make_job(context, template_id, song_path="", vocal_path=""):
    """(job, plan) of the template for the picked character. ValueError with the Activity text when an input lacks."""
    reason = missing(context, template_id, song_path, vocal_path)
    if reason:
        raise ValueError(reason)
    chosen = template(template_id)
    plan = Plan(chosen, character.current(context).name, song_path=song_path if chosen.song else "",
                vocal_path=vocal_path if chosen.vocal else "", scene_before=_remember_scene(context.scene),
                started=time.perf_counter())
    job = jobs.Job("%s template" % chosen.label, _steps(context, plan), summary=lambda _result: _summary(plan),
                   undo=False, total=len(chosen.steps) + 1, text=LABELS[chosen.steps[0]])
    return job, plan


def run(context, template_id, song_path="", vocal_path="", modal=False, operator=None):
    """Start the template (modal=False: to its end before returning). Returns (operator result set, plan or None)."""
    try:
        job, plan = make_job(context, template_id, song_path, vocal_path)
    except ValueError as error:
        activity.log(context, activity.WARNING, str(error))
        return {"CANCELLED"}, None
    return jobs.start(context, job, operator=operator, modal=modal), plan


# ---------------------------------------------------------------- Blender glue
def _template_items(_self, _context):
    return [(item.id, item.label, item.text, item.icon, index) for index, item in enumerate(TEMPLATES)]


class KYOUSHVI_OT_RunTemplate(Operator):
    bl_idname = "kyoushvi.run_template"
    bl_label = "Short Template"
    bl_description = ("Make a short in one go for the picked character: song, motion, face and camera, each step "
                      "its own undo step. Esc stops it and takes back what it made")
    bl_options = {"REGISTER"}   # it runs as a job; each step pushes its own undo step

    template: EnumProperty(name="Template", items=_template_items)
    song: StringProperty(name="Song", subtype="FILE_PATH", description="The song the short plays (wav, mp3, ogg)")
    vocal: StringProperty(name="Vocal", subtype="FILE_PATH",
                          description="The vocal-only file (an acapella) the mouth follows")
    from_window: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        chosen = _BY_ID.get(getattr(properties, "template", ""))
        if chosen is None:
            return cls.bl_description
        steps = ", ".join(LABELS[key] for key in chosen.steps)
        return "%s. Steps: %s. Each is its own undo step; Esc stops and takes back what it made" % (chosen.text, steps)

    @classmethod
    def poll(cls, context):
        if character.poll_rig(cls, context) is None:
            return False
        if jobs.would_refuse():
            cls.poll_message_set(jobs.busy_text())
            return False
        return True

    def invoke(self, context, _event):
        self.from_window = True
        self.song = self.song or scene_song(context.scene)
        self.vocal = self.vocal or known_vocal(context)
        chosen = template(self.template)
        if questions(context, self.template):
            return context.window_manager.invoke_props_dialog(self, width=420, title=chosen.label,
                                                              confirm_text="Make %s" % chosen.label)
        return self.execute(context)

    def draw(self, _context):
        chosen = template(self.template)
        if chosen.song:
            self.layout.prop(self, "song")
        if chosen.vocal:
            self.layout.prop(self, "vocal")
        self.layout.label(text="Esc stops it and takes back what it made", icon="INFO")

    def execute(self, context):
        result, _plan = run(context, self.template, self.song, self.vocal,
                            modal=None if self.from_window else False, operator=self)
        return result


def draw_picker(layout, context):
    """The four template buttons, two per row, in a fold that starts closed (Shot tab; the Next card while the
    character has no motion). Closed by default so the Shot tab keeps <= 12 controls before More (U-02, UX-04)."""
    header, body = layout.panel("ky_templates", default_closed=True)
    header.label(text="Templates", icon="SEQ_STRIP_DUPLICATE")
    if body is None:
        return
    grid = body.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    for item in TEMPLATES:
        grid.operator(KYOUSHVI_OT_RunTemplate.bl_idname, text=item.label, icon=item.icon).template = item.id


_CLASSES = (KYOUSHVI_OT_RunTemplate,)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
