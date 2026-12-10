# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The fork's entry points in upstream's setup code (D-2: upstream files carry one-line calls into this module).

isolation_service.py, the isolated setup's host side, calls:
- launch_job():     before_launch(context, operator, character_dir, selected_model_file, game_type) first, which
                    returns the game to set up as, or None: Animate's Set Up Character then waits for a game pick
                    when the file names do not tell the game (Q-26), or for the outfit choice when the folder lacks
                    its textures (Q-20 pre-flight), and no job starts meanwhile;
- append_result():  before_append(scene, game) at its start, and sync_scene(guard, sync_scene_environment, scene,
                    game) instead of its own sync_scene_environment(...) call (scene_guard.py, S1-10);
- _poll_job():      after_append(context, scene, rig_stats) where it used to switch the shader, appended_images()
                    in its archive packing loop (only this setup's images are packed, PERF-13), append_failed(scene,
                    error) when the append raised, and finish_setup(context, scene, status text) for its final
                    status line: the second audit in the user's scene, merged into the Setup Report, then one
                    'Set Up Character' undo step (S1-11).
A persistent load_post handler stops a setup that was still running when another file was opened: Blender drops
the poll timer on a file load, so that job would otherwise block every later setup (RELIABILITY-V5).
Spec: docs/kyoushvi/specs/S1-10.md, docs/kyoushvi/specs/S1-11.md.
"""
import os
import shutil

import bpy
from bpy.app.handlers import persistent

from setup_wizard.kyoushvi import activity, game_detect, scene_guard

UNDO_NAME = "Set Up Character"
# The append of the setup job being finished now (one at a time: there is only one isolated job).
_run = {}
_last = {}   # what the last finish_setup saw (tests read it through last_run(): undo, rigs, problems)


def _problems():
    return _run.setdefault("problems", [])


def _job():
    from setup_wizard.services.isolation import isolation_service
    return isolation_service._ACTIVE_JOB


def _in_worker():
    return os.environ.get("GACHA_SETUP_ISOLATED_WORKER") == "1"


# ---------------------------------------------------------------- launch_job
def before_launch(context, operator, character_dir, selected_model_file="", game_type=""):
    """Hook at the start of launch_job: the game this launch sets up as, or None when no job may start yet
    (launch_job then cancels).

    Only Animate's Set Up Character (and the picker that restarts it) is checked; upstream's own panels choose
    their game explicitly and get `game_type` back. Q-26: the game comes from the file names or from the user's
    pick for this model (game_detect), which wins over whatever the Game list shows meanwhile (another model's
    detection may have changed it). Again with another game chosen in the Game list is how a wrong pick is put right:
    that game becomes the pick. Q-20: a folder whose outfit lacks its body or hair textures stops once for the
    pre-flight choice (texture_search).
    """
    if _in_worker() or not game_detect.is_gated(operator):
        return game_type
    scene = context.scene
    path = selected_model_file or character_dir or ""
    from setup_wizard.kyoushvi import texture_search
    picks = game_detect.scene_picks(scene)
    picked = game_detect.picked_game(picks, path)
    if picked and game_type and game_type != picked and getattr(operator, "again", False):
        for where in {path, character_dir or ""}:   # the picker keeps a folder's pick under its .pmx as well
            if game_detect.picked_game(picks, where):
                game_detect.remember_pick(scene, where, game_type)
    gate = game_detect.launch_gate(path, game_detect.scene_picks(scene))
    if gate["game"] is None:
        texture_search.clear_preflight(scene)
        game_detect.stop_for_pick(context, operator, path, character_dir, selected_model_file, gate)
        return None
    game_detect.clear_pending(scene)
    if gate["how"] == "picked" and game_type != gate["game"]:
        activity.log(context, activity.INFO, "Setting up as %s, the game chosen for this model"
                     % game_detect.game_name(gate["game"]))
        scene.game_type_dropdown = gate["game"]
    if texture_search.stop_for_preflight(context, operator, path, gate["game"]):
        return None
    texture_search.clear_preflight(scene)
    return gate["game"] if (gate["how"] == "picked" or not game_type) else game_type


# ---------------------------------------------------------------- append_result
def before_append(scene, game):
    """Hook at the start of append_result: note the scene as it is before the character arrives."""
    guard = scene_guard.begin(scene, game)
    _run.clear()
    _run.update(job=_job(), scene=scene.name, guard=guard, game=str(game or ""), problems=[], error=None,
                log="", steps=[])
    return guard


def sync_scene(guard, sync_fn, scene, game):
    """Hook in append_result, instead of its sync_scene_environment(...) call: the guarded sync (scene_guard)."""
    if guard is None:
        guard = before_append(scene, game)
    try:
        return scene_guard.sync(guard, sync_fn, scene, game)
    except Exception as error:  # noqa: BLE001 - see below: re-raised, or reported and upstream's sync still runs
        if guard.synced:
            raise   # upstream's own sync raised (the settings were put back first): the append fails as before
        activity.log_error(bpy.context, "Animate could not keep this scene's settings while adding the character "
                           "(%s: %s); the game's scene settings were applied" % (type(error).__name__, error), error)
        _problems().append(("keeping the scene's settings", "%s: %s" % (type(error).__name__, error)))
        guard.synced = True
        sync_fn(target_scene=scene, game_type=game)
        return guard


def appended_images():
    """The images this setup's append brought in (PERF-13: only those are packed for an archive import; the user's
    other images are never packed into the file by a setup)."""
    guard = _run.get("guard")
    if guard is None:
        return []
    return guard.new_images()


def pack_appended_images(context=None):
    """Hook in _poll_job for an archive import: pack this setup's images, whose files sit in the temporary folder
    that is removed next. Returns (packed count, names that failed); a failure is logged and reported, because
    that texture goes missing with the folder."""
    context = context or bpy.context
    packed, failed = 0, []
    for image in appended_images():
        if image.source not in ("FILE", "SEQUENCE") or image.packed_file is not None:
            continue
        try:
            image.pack()
            packed += 1
        except RuntimeError as error:
            failed.append(image.name)
            _problems().append(("packing the texture %s into the file" % image.name, str(error).strip()))
    if failed:
        activity.log(context, activity.WARNING,
                     "%s could not be packed into the file and will be missing once the setup's temporary folder is "
                     "removed: %s" % (activity.count_text(len(failed), "texture"), ", ".join(failed[:4])))
    _run["packed"] = packed
    return packed, failed


# ---------------------------------------------------------------- _poll_job
def _step(context, name, function, *args):
    """Run one after-append step; a failure is logged with its traceback and goes to the second audit."""
    try:
        return function(*args)
    except Exception as error:  # noqa: BLE001 - each step is optional: logged, reported, the rest still runs
        text = "%s: %s" % (type(error).__name__, error)
        activity.log_exception(context, "After the setup, %s did not finish: %s" % (name, text), error)
        _problems().append((name, text))
        return None


def after_append(context, scene, rig_stats=None):
    """Hook in _poll_job right after append_result: the new character gets its shader and what the panels show for
    the characters already there (S1-10, SETUP-V2): Look, light direction, a place beside the others when it stands
    inside them (Q-22, shot_extras.place_beside), the Shot background / Alpha output, face and hand sliders (U-07,
    setup_chores.after_setup), and Fast preview. Returns the
    shader message (also kept in scene.ky_shader_message, as before)."""
    from setup_wizard.kyoushvi import character, look, setup_chores, shader_choice, shot_extras, texture_fix
    from setup_wizard.kyoushvi import performance_mode as pm
    character.invalidate()
    guard = _run.get("guard") if _run.get("scene") == scene.name else None
    rigs = guard.new_rigs(scene) if guard is not None else pm.find_characters(scene)[-1:]
    _run["rigs"] = [rig.name for rig in rigs]
    # Repair Look and Borrow Texture later search this character's own folder, not the scene's last setup's
    _step(context, "noting the folder the character was set up from", texture_fix.remember_source, rigs,
          texture_fix.setup_source(_run.get("job") or _job()))
    if rig_stats and rig_stats.get("rig_ui_errors"):
        _problems().append(("the rig panel", "; ".join(str(e) for e in rig_stats["rig_ui_errors"])[:300]))
    done = []
    with scene_guard.capture() as tee:
        fast = pm.is_enabled(scene)
        if fast:   # Fast preview keeps its own copy of the materials: off while the new character changes, on after
            for problem in _step(context, "switching Fast preview off", pm.disable, scene) or []:
                _problems().append(("switching Fast preview off", problem))
        message = _step(context, "the shader switch", shader_choice.after_setup_rigs, context, scene, rigs) or ""
        if message.startswith("Shader switch failed"):
            _problems().append(("the shader switch", message))
        changed = _step(context, "the Look", look.apply_changed, scene) or []
        if changed:
            done.append("Look (%s)" % ", ".join(changed))
        preset = getattr(scene, "ky_shot_light", "FRONT")
        if preset != "FRONT":
            turned = [name for rig in rigs for name in (_step(context, "the light direction", scene_guard.turn_light,
                                                              scene, rig, preset) or [])]
            if turned:
                done.append("light from the %s" % preset.lower() if preset != "BACK" else "light from behind")
        placed = [_step(context, "placing the character beside the others", shot_extras.place_beside, scene, rig)
                  for rig in rigs]
        background = _step(context, "the Shot background", scene_guard.reapply_background, scene)
        if background:
            done.append(background)
        # U-07 (UX-10): the face sliders now, the hand sliders as their job (after the setup in a window)
        done.extend(_step(context, "making the face and hand sliders", setup_chores.after_setup, context, scene,
                          rigs) or [])
        if fast:
            counts = _step(context, "switching Fast preview on", pm.enable, scene,
                           getattr(scene, "ky_perf_limit_textures", False))
            if counts is not None:
                done.append("Fast preview")
    _run["log"] = _run.get("log", "") + tee.text()
    _report_scene(context, scene, guard, rigs, done, [text for text in placed if text])
    return message


def _report_scene(context, scene, guard, rigs, done, placed=()):
    """One Activity line: what the scene kept (or what the first character set), what the new one was given, and
    where it was moved to (`placed`: place_beside's sentences)."""
    from setup_wizard.kyoushvi import character
    names = ", ".join(character.display_name(rig) for rig in rigs) or "the new character"
    parts = []
    if guard is not None and guard.kept:
        record = scene_guard.kept(scene) or {"game": guard.game, "items": guard.kept}
        parts.append("Kept this scene's look (%s). Use %s Look in the Character tab takes that game's look"
                     % (scene_guard.kept_text(record), game_detect.game_name(guard.game)))
    if guard is not None and guard.changed:
        parts.append("Scene set to %s, the Shot frame rate (change it in Shot options)" % guard.changed[0]["text"])
    if done:
        parts.append("%s got %s like the others" % (names, ", ".join(done)) if guard is not None and not guard.first
                     else "%s got %s" % (names, ", ".join(done)))
    parts.extend(placed)
    if parts:
        activity.log(context, activity.INFO, ". ".join(parts))
    for what, error in (guard.problems if guard is not None else []):
        activity.log(context, activity.WARNING, "Could not put %s back after the setup: %s" % (what, error))
        _problems().append(("putting %s back" % what, error))


def append_failed(scene, error):
    """Hook in _poll_job's except branch: the append raised, so the report must end FAILED."""
    if _run.get("scene") != scene.name or _run.get("job") is not _job():
        _run.clear()
        _run.update(job=_job(), scene=scene.name, guard=None, problems=[], log="", game="")
    _run["error"] = "%s: %s" % (type(error).__name__, error)


def _undo_push(context):
    """One undo step named 'Set Up Character' (Ctrl+Z takes the character away, Ctrl+Shift+Z brings it back).
    False when Blender has no undo stack: background mode has none, and the timer has no window otherwise."""
    if bpy.app.background:
        return False
    windows = context.window_manager.windows if context.window_manager else []
    window = context.window or (windows[0] if len(windows) else None)
    if window is None:
        return False
    with context.temp_override(window=window):
        if not bpy.ops.ed.undo_push.poll():
            return False
        bpy.ops.ed.undo_push(message=UNDO_NAME)
    return True


def finish_setup(context, scene, status_text):
    """Hook for _poll_job's final status line: after an append, audit the user's scene, merge that into the stored
    Setup Report and push the undo step; then return the status line the report decides (S1-11)."""
    from setup_wizard.kyoushvi import setup_audit, setup_report, setup_report_ui
    job = _job()
    attempted = bool(_run) and _run.get("scene") == scene.name and job is not None and _run.get("job") is job
    if attempted:
        guard = _run.get("guard")
        report = setup_report_ui.load_report(scene)
        findings = []
        if _run.get("error"):
            findings.append({"level": setup_report.ERROR, "category": "append_error", "name": _run["error"],
                             "detail": "the character may be partly in the scene; Ctrl+Z removes it"})
        elif guard is not None:
            steps = (report or {}).get("steps", [])
            try:
                findings += setup_audit.audit_scene(
                    scene, guard.new_objects(scene), job.get("character_directory", ""), guard.game,
                    # import_outlines (WuWa), ake_setup_outlines, nte_setup_outlines: the worker made outlines
                    expect_outlines=any("outlines" in s["name"] and s["state"] == "done" for s in steps),
                    first=guard.first)
            except Exception as error:  # noqa: BLE001 - an audit that cannot run must not pass for a clean one
                activity.log_exception(context, "The check of the new character in your scene did not run", error)
                findings.append({"level": setup_report.WARNING, "category": "audit_error",
                                 "name": "The character in your scene could not be checked",
                                 "detail": "%s: %s" % (type(error).__name__, error)})
            if guard.kept:
                findings.append({"level": setup_report.NOTE, "category": "scene_kept",
                                 "name": scene_guard.kept_text({"items": guard.kept}),
                                 "detail": "%s setups would change them; Use %s Look in the Character tab takes "
                                           "them" % (game_detect.game_name(guard.game),
                                                     game_detect.game_name(guard.game))})
        for what, error in _run.get("problems", []):
            findings.append({"level": setup_report.WARNING, "category": "scene_step", "name": what, "detail": error})
        log_text = (guard.log if guard is not None else "") + _run.get("log", "")
        merged = setup_report.merge_scene_audit(report, findings, log_text)
        if guard is not None:   # E-02: what each feature found on the new character, with red flags
            from setup_wizard.kyoushvi import readiness
            merged = readiness.add_to_report(merged, scene, guard.new_rigs(scene))
        setup_report_ui.store_report(scene, merged)
        try:
            _run["undo"] = _undo_push(context)
        except (RuntimeError, AttributeError) as error:
            activity.log_exception(context, "The 'Set Up Character' undo step could not be added; Ctrl+Z may take "
                                   "back more than the setup", error)
            _run["undo"] = False
    last = dict(_run, attempted=attempted)
    _run.clear()
    _last.clear()
    _last.update(last)
    return setup_report_ui.final_status_text(scene, status_text)


def last_run():
    return dict(_last)


# ---------------------------------------------------------------- a file opened while a setup runs
def stop_orphaned_job(context=None):
    """Stop the isolated setup job when the file it was adding a character to is gone. Returns the stopped job or
    None. Its temporary folder is removed when the preferences say so (as Cancel does)."""
    from setup_wizard.services.isolation import isolation_service
    job = isolation_service._ACTIVE_JOB
    _run.clear()
    if not job:
        return None
    context = context or bpy.context
    process = job.get("process")
    running = process is not None and process.poll() is None
    if running:
        try:
            process.terminate()
        except OSError as error:
            activity.log_exception(context, "The stopped setup's background Blender could not be ended", error)
    handle = job.get("log_handle")
    if handle is not None:
        try:
            handle.close()
        except OSError as error:
            activity.log_exception(context, "The stopped setup's log could not be closed", error)
    result = job.get("result_path", "")
    folder = job.get("job_dir", "")
    removed = False
    if folder and os.path.isdir(folder) and isolation_service.should_auto_cleanup():
        try:
            shutil.rmtree(folder)
            removed = True
        except OSError as error:
            activity.log_exception(context, "The stopped setup's temporary folder %s could not be removed" % folder,
                                   error)
    isolation_service._ACTIVE_JOB = None
    isolation_service._POLL_TIMER_REGISTERED = False
    character = os.path.basename(os.path.normpath(job.get("character_directory", "") or "")) or "the character"
    activity.log(context, activity.WARNING,
                 "Opening a file stopped the setup of %s before the character was added. Press Set Up Character "
                 "again to add it to this file" % character,
                 details="job folder: %s (%s); result file: %s (%s); the background Blender was %s"
                 % (folder, "removed" if removed else "kept", result,
                    "it existed" if result and os.path.isfile(result) else "not written yet",
                    "still running and was ended" if running else "already finished"))
    return job


def _reset_stale_status(context):
    """A file saved while a setup ran still says 'running', which greys out Set Up Character forever."""
    from setup_wizard.services.isolation import isolation_service
    if isolation_service.job_is_running():
        return 0
    count = 0
    for scene in bpy.data.scenes:
        if getattr(scene, "gacha_setup_is_running", False):
            scene.gacha_setup_is_running = False
            scene.gacha_setup_status = "The last setup did not finish in this file. Press Set Up Character again"
            count += 1
    if count:
        activity.log(context, activity.WARNING, "This file was saved while a setup ran; that setup did not finish. "
                     "Press Set Up Character again")
    return count


@persistent
def _on_load_post(*_args):
    if _in_worker():
        return
    context = bpy.context
    try:
        stop_orphaned_job(context)
        _reset_stale_status(context)
    except Exception as error:  # noqa: BLE001 - a handler must not break file loading; logged with its traceback
        activity.log_exception(context, "Animate could not tidy up an unfinished setup after the file was opened",
                               error)


def register():
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)


def unregister():
    while _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
