# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Hair, cloth and chest follow the body: keep them in step when the body's motion changes (spec R2).

Spring (hair, clothes) and Chest Bounce are baked from the body's motion. Kyoushvi chose that they
update by themselves: after a Walk, Dance, Idle or Ragdoll is made or updated, refresh_after_motion()
bakes the rig's earlier Spring and Chest results again, with the settings they were last made with,
and says so in Activity ("Hair & cloth updated for the new walk").
It is called by results.made() right after those operators finish.

Since Q-12 the spring is a layer over the hair's own keys (sway_spring.write_layer), and Breeze composes on top of
it, so a part with Breeze is baked again too.
The chest is not baked again after a Dance: the dance swings it in its own bounce layer (F2.8 R2).

S1-20 / S1-21 (docs/kyoushvi/specs/S1-20.md, S1-21.md; audit PERF-V4, SECONDARY-V2):
- The spring is baked again in one frame loop for hair and clothes (sway_spring.Spring), as a job: in a window it
  runs after the motion's own undo step, with progress in the status bar, and Esc stops it without changing anything.
- Frames: the union of what the spring covered (its record and its keys) and the new motion. When the motion starts
  after the spring's last frame, nothing the spring shows depends on it, so the spring is left as it is.
- A part switched off (Hair Moves / Clothes Move) is not baked; its record is marked out of date, so Hair & cloth
  lights Update Spring and one click brings it in step.
- After a motion is cleared, refresh_after_clear() bakes the spring again over its frames, so the hair settles with
  the body instead of swinging on with the cleared motion.
- The chest is baked before the spring: the spring's breast colliders then follow the new chest.

X-01 (docs/kyoushvi/specs/X-01.md; decision D-11; audit PERF-04, ENG-V4):
- Partial causal re-bake: after a Motion change over motion_range=(first, last), only the affected causal window
  (first - LEAD_IN_FRAMES .. last + decay_tail, clamped to the union) is simulated and rewritten in one pass for hair
  and clothes, while results.SPRING keeps the full union span (also on Esc). Chest re-bakes only the affected range or
  decay tail after motion_range. Keys outside the re-baked window stay bitwise unchanged.
"""
import traceback

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import (
    activity,
    character,
    chest_bounce,
    jobs,
    physics_bones,
    results,
    sway_spring,
    timebase,
)
from setup_wizard.kyoushvi import performance_mode as pm

_NOUNS = {results.WALK: "walk", results.DANCE: "dance", results.IDLE: "idle", results.RAGDOLL: "ragdoll"}
STALE = "stale"            # in a spring record's settings: the body changed while the part was switched off
LEAD_IN_FRAMES = 2         # 2 frames before motion[0]: clears solver first-step velocity carry before start-1 -> start
# W-10: the re-bake starts where the full bake would be anyway. Clamped to the spring's first frame (a walk made where
# the spring starts), Spring.begin_steps sees Make Walk's lead-in pose held before it and starts the hair settled on the
# walk's first pose, as the first bake did. Two frames before a walk inside the spring's frames, the solver starts
# settled on the held pose there and steps into the walk as the full bake does (X-01: the same keys inside the walk).
SPRING_TAIL_MIN = 1.5      # s: shortest decay tail after a motion ends (lets long chains settle below ~1 deg)
SPRING_TAIL_MAX = 2.5      # s: cap on decay tail so partial re-bakes stay responsive
CHEST_TAIL_SECONDS = 1.5   # s: settling tail for chest bounce after a motion ends


# ---------------------------------------------------------------- which frames to bake again
def decay_tail_seconds(preset="HAIR"):
    """Seconds after a motion ends over which a spring with `preset` settles back into the undisturbed tail."""
    freq, damping, _gravity = sway_spring.PRESETS.get(preset, sway_spring.PRESETS["HAIR"])
    rate = max(float(freq) * float(damping), 0.1)
    return min(SPRING_TAIL_MAX, max(SPRING_TAIL_MIN, 1.5 / rate))


def decay_tail_frames(scene=None, preset="HAIR"):
    """Whole frames of spring decay tail at `scene`'s frame rate (seconds-based, D-6)."""
    fps = timebase.fps(scene) if scene is not None else 30.0
    return max(1, int(round(decay_tail_seconds(preset) * fps)))


def chest_tail_frames(scene=None):
    """Whole frames of chest settling tail at `scene`'s frame rate (seconds-based, D-6)."""
    fps = timebase.fps(scene) if scene is not None else 30.0
    return max(1, int(round(CHEST_TAIL_SECONDS * fps)))


def union_span(recorded, motion_range=None):
    """The full recorded span (first, last) after a motion over motion_range, or None when the motion starts after
    the recorded range."""
    if recorded is None:
        return None
    start, end = int(recorded[0]), int(recorded[1])
    if motion_range is None:
        return start, end
    first, last = int(motion_range[0]), int(motion_range[1])
    if first - 1 > end:
        return None
    return min(start, first), max(end, last)


def rebake_span(recorded, motion_range=None, *, scene=None, preset="HAIR"):
    """The partial causal frames (first, last) a recorded spring is baked again over after a motion over motion_range,
    or None when the motion starts after the spring's last frame (X-01, D-11, PERF-04).

    Without motion_range, returns the full recorded range (Clear Motion, Copy Motion). With motion_range: starts at
    motion's first frame minus LEAD_IN_FRAMES (clamped to the union start; Spring.begin_steps simulates 1 s of unkeyed
    pre-roll before it) and ends at motion's last frame plus the preset's decay tail (clamped to the union end, and
    bridged to recorded[0] if the motion ended before the earlier spring so no unbaked gap is left)."""
    total = union_span(recorded, motion_range)
    if total is None or motion_range is None:
        return total
    rec_start, _rec_end = int(recorded[0]), int(recorded[1])
    first, last = int(motion_range[0]), int(motion_range[1])
    bake_start = max(total[0], first - LEAD_IN_FRAMES)
    bake_end = min(total[1], last + decay_tail_frames(scene, preset))
    if first < rec_start and bake_end < rec_start:
        bake_end = min(total[1], rec_start)
    return bake_start, bake_end


def recorded_span(rig, part, entry):
    """The frames the spring of `part` covers: its record, widened to the keys the spring owns on its bones."""
    spans = []
    if "start" in (entry or {}):
        spans.append((int(entry["start"]), int(entry["end"])))
    owned = sway_spring.owned_span(rig, sway_spring.spring_paths(rig, part))
    if owned is not None:
        spans.append(owned)
    layered = sway_spring.layer_parts(rig).get(part)   # Q-12: the spring layer's frames
    if layered is not None:
        spans.append(layered)
    if not spans:
        return None
    return min(a for a, _b in spans), max(b for _a, b in spans)


class Plan:
    """What a re-bake of the rig's spring does: bake (part, preset, collide, start, end) for the partial causal
    window, records {part: (union_start, union_end)} for the full recorded span kept in results.SPRING, stale
    (part, start, end) left for later, late (parts whose spring ends before the motion starts), options {part:
    {limit, method, softness, on_physics}} as recorded (W-09: Limit Distance, Physics or Damped Tracking,
    on Physics)."""

    def __init__(self):
        self.bake, self.stale, self.late = [], [], []
        self.records = {}
        self.options = {}

    def __bool__(self):
        return bool(self.bake or self.stale)


def plan_spring(scene, rig, motion_range=None):
    """Plan the partial causal re-bake of the rig's recorded spring parts (X-01, D-11)."""
    plan = Plan()
    recorded_parts = results.spring_parts(rig)
    for part in sway_spring.PARTS:   # hair first: a ribbon tied to the hair follows the hair (sway_spring.Spring)
        entry = recorded_parts.get(part)
        if entry is None:
            continue
        if not sway_spring.chains(rig, part):
            continue   # Breeze on the part is no reason to skip it: it composes on top of the spring (Q-12)
        made = entry.get("settings") or {}
        preset = made.get("preset") if made.get("preset") in sway_spring.PRESETS else "HAIR"
        recorded = recorded_span(rig, part, entry)
        total = union_span(recorded, motion_range)
        if total is None:
            if recorded is not None:
                plan.late.append(part)
            continue
        span = rebake_span(recorded, motion_range, scene=scene, preset=preset)
        if not sway_spring.part_on(scene, part):
            plan.stale.append((part, total[0], total[1]))
            continue
        collide = bool(made.get("collide", True))
        plan.bake.append((part, preset, collide, span[0], span[1]))
        plan.records[part] = total
        damped = made.get("method") == "DAMPED"   # W-09: the button it was made with, and its settings
        plan.options[part] = {"limit": bool(made.get("limit", True if damped else collide)),
                              "method": "DAMPED" if damped else "PHYSICS",
                              "softness": float(made.get("softness", sway_spring.SOFTNESS)),
                              "on_physics": damped and bool(made.get("physics", False))}   # round 2
    return plan


def _note(rig, baked=(), stale=(), records=None):
    """Write the full recorded frames each baked part covers, and mark parts left switched off as out of date."""
    if not baked and not stale:
        return
    records = records or {}
    parts = results.spring_parts(rig)
    rows = [(p, *(records.get(p) or (s, e)), False) for p, _preset, _collide, s, e in baked] + \
           [(p, s, e, True) for p, s, e in stale]
    for part, start, end, out_of_date in rows:
        entry = dict(parts.get(part) or {})
        settings = dict(entry.get("settings") or {})
        if out_of_date:
            settings[STALE] = True   # results.changed() compares the settings: Hair & cloth lights Update Spring
        else:
            settings.pop(STALE, None)
        entry.update(settings=settings, start=int(start), end=int(end))
        parts[part] = entry
    results.remember(rig, results.SPRING, parts)


def _steps(scene, rig, plan, text="frame"):
    physics_bones.file_unfiled(rig)
    parts = [sway_spring.Part(part, sway_spring.PRESETS[preset], start, end, collide, **plan.options.get(part, {}))
             for part, preset, collide, start, end in plan.bake]
    return sway_spring.engine_steps(scene, rig, parts, text=text)   # W-08: the panel's Physics choice too


def _commit(rig, plan, sim):
    count = sway_spring.write_layer(rig, sim)   # Q-12: the spring layer, over the hair's own keys (thinned, D-5)
    _note(rig, baked=plan.bake, records=plan.records)
    return count


def _stale_on_stop(rig, plan):
    """For a job's cancelled=: the spring was not baked for the new body motion, so its parts are marked out of
    date and Hair & cloth lights Update Spring (S1-03, ENG-V4), keeping each part's full recorded span."""
    def cancelled(_context):
        _note(rig, stale=[(part, *(plan.records.get(part) or (start, end)))
                          for part, _preset, _collide, start, end in plan.bake])
    return cancelled


def rebake_spring_steps(scene, rig, motion_range=None, *, text="hair & cloth frame"):
    """rebake_spring() as a generator (one frame per yield), for a job that runs it as one of its parts (Copy
    Motion, library Apply): after the last frame the spring layer is thinned on a scratch copy, one bone group per
    yield (D-5, Q-06), and written after the last of those yields (sway_spring.write_layer_steps: Esc there leaves
    the layer as it was, and that job's Transaction puts the rig's own action back). Returns the number of bones
    baked."""
    plan = plan_spring(scene, rig, motion_range)
    _note(rig, stale=plan.stale)
    if not plan.bake:
        return 0
    sim = yield from _steps(scene, rig, plan, text)
    frames = len(sim.frames)
    count = yield from jobs.relabel(sway_spring.write_layer_steps(rig, sim, scene), frames, frames,
                                    "fewer hair & cloth keys")
    _note(rig, baked=plan.bake, records=plan.records)
    return count


def rebake_spring(scene, rig, motion_range=None):
    """Bake the rig's recorded spring results again now (switched-off parts are marked out of date instead). Returns
    the number of bones baked."""
    count = jobs.run_sync(rebake_spring_steps(scene, rig, motion_range))
    scene.frame_set(scene.frame_current)
    return count


def _outside(span, inner):
    """The pieces of frame range `span` that lie outside `inner`."""
    pieces = []
    if span[0] < inner[0]:
        pieces.append((span[0], min(span[1], inner[0] - 1)))
    if span[1] > inner[1]:
        pieces.append((max(span[0], inner[1] + 1), span[1]))
    return [piece for piece in pieces if piece[0] <= piece[1]]


def plan_chest(scene, rig, motion_range, chest_done=None):
    """Where the chest bounce is baked again (see rebake_chest): (pieces [(start, end)], strength, cleared).
    Partial causal re-bake (X-01, D-11): only the frames affected by motion_range plus a settling tail are baked
    again; chest keys outside remain bitwise unchanged. With chest_done False the motion's frames lose their old
    chest keys here and now (a quick clear, no stepping)."""
    span = results.chest_span(rig)
    if span is None:
        return [], None, False
    span_start, span_end = int(span[0]), int(span[1])
    if motion_range is None:
        pieces, cleared = [(span_start, span_end)], False
    else:
        first, last = int(motion_range[0]), int(motion_range[1])
        if first - 1 > span_end:
            return [], None, False
        tail = chest_tail_frames(scene)
        if chest_done is None:
            lo = max(span_start, first - LEAD_IN_FRAMES)
            hi = min(span_end, last + tail)
            pieces, cleared = ([(lo, hi)] if lo <= hi else []), False
        elif chest_done:
            if span_end <= last or last + tail < span_start:
                return [], None, False  # the motion's own chest bake already covers the affected end
            lo = max(span_start, last + 1)
            hi = min(span_end, last + tail)
            pieces, cleared = ([(lo, hi)] if lo <= hi else []), False
        else:
            chest_bounce.clear_range(rig, first, last)
            lo = max(span_start, last + 1)
            hi = min(span_end, last + tail)
            pieces, cleared = ([(lo, hi)] if lo <= hi else []), True
    made = (results.record(rig, results.CHEST) or {}).get("settings") or {}
    return pieces, made.get("strength", scene.ky_chest_bounce_strength), cleared


def chest_steps(scene, rig, pieces, strength):
    """Bake the chest over `pieces` (one frame per yield; each piece is keyed after its last frame). Returns True
    when chest keys were baked."""
    baked = False
    for start, end in pieces:
        if (yield from chest_bounce.bake_steps(scene, rig, start, end, strength)) is not None:
            baked = True
    return baked


def rebake_chest(scene, rig, motion_range, chest_done=None):
    """Bake the chest bounce again where it is keyed, now.

    chest_done: True when the motion just baked the chest over motion_range itself, False when the
    motion was made with Chest Bounce off (its frames lose the old chest keys), None when the motion
    does not handle the chest (Ragdoll).
    Returns "baked" when chest keys were baked again, "cleared" when the motion's frames only lost
    their old chest keys, "" when nothing changed."""
    pieces, strength, cleared = plan_chest(scene, rig, motion_range, chest_done)
    current = scene.frame_current
    baked = jobs.run_sync(chest_steps(scene, rig, pieces, strength)) if pieces else False
    scene.frame_set(current)
    return "baked" if baked else ("cleared" if cleared else "")


def _stale_line(context, plan, why):
    if plan.stale:
        words = " and ".join("hair" if part == "HAIR" else "clothes" for part, _start, _end in plan.stale)
        activity.log(context, activity.INFO, "%s %s switched off: not updated %s. Update Spring in Hair & cloth "
                                             "brings %s in step" % (words[0].upper() + words[1:],
                                                                    "is" if len(plan.stale) == 1 else "are", why,
                                                                    "it" if len(plan.stale) == 1 else "them"))


def _run(context, rig, plan, text, step, chest=None):
    """Bake the plan (and the chest pieces first: the hair's breast colliders follow the chest) as one job, modal in
    a window, else now. chest: (pieces, strength) or None. Returns what it baked, or started in a window: a set of
    "spring" and "chest"."""
    scene = context.scene
    _note(rig, stale=plan.stale)   # the switched-off parts are noted at once; the baked ones by the commit
    pieces, strength = chest or ([], None)
    if not plan.bake and not pieces:
        return set()
    if jobs.would_refuse():
        activity.log(context, activity.WARNING, "Hair & cloth were not updated %s: %s. Press Make Spring in Hair & "
                                                "cloth when it is done" % (text, jobs.busy_text()))
        return set()
    done = {"chest": False}

    def steps():
        if pieces:
            # The chest is keyed once its frames are read (the spring then follows it); stopped before that,
            # nothing changed. Stopped during the spring, the chest is already right for the new motion.
            done["chest"] = yield from chest_steps(scene, rig, pieces, strength)
        if not plan.bake:
            return None
        return (yield from _steps(scene, rig, plan))

    def commit(commit_context, sim):
        count = 0
        if sim is not None:
            with character.Transaction(commit_context, [rig], "Hair & cloth"):
                count = _commit(rig, plan, sim)
        scene.frame_set(scene.frame_current)
        return count

    modal = jobs.can_run_modal(context)

    def summary(_count):
        what = "Hair & cloth and chest" if plan.bake and done["chest"] else ("Hair & cloth" if plan.bake else "Chest")
        undo = ""
        if modal:   # a job in a window pushes its own undo step after the motion's (review fix: say so)
            undo = (". It is an undo step of its own: the first Ctrl+Z takes back the %s, the second the %s"
                    % ("hair & cloth" if plan.bake else "chest", step.split(":")[0].lower()))
        return "%s updated %s%s" % (what, text, undo)

    job = jobs.Job(step, steps(), commit=commit, summary=summary, cancelled=_stale_on_stop(rig, plan),
                   text="getting ready")
    if "CANCELLED" in jobs.start(context, job):
        return set()
    return ({"spring"} if plan.bake else set()) | ({"chest"} if (done["chest"] if not modal else pieces) else set())


def refresh_after_motion(context, rig, motion, motion_range, chest_done=None):
    """After `motion` (walk, dance, idle, ragdoll) was made over motion_range: bake the rig's earlier
    Spring and Chest results again (one job, the chest first) and log it to Activity. Returns the names of what was
    updated (in a window it is baked as a job: the names then mean it started)."""
    scene = context.scene
    noun = _NOUNS.get(motion, motion)
    updated, cleared = [], False
    try:
        # The chest spring follows the rig's own animation only (chest_bounce.bake leaves the bounce layer
        # out), and a dance is a layer on top of it: a new dance leaves the chest keys as they are. The
        # dance's own chest swing is made with it, in its layer.
        pieces, strength = [], None
        if motion != results.DANCE:
            pieces, strength, cleared = plan_chest(scene, rig, motion_range, chest_done)
        plan = plan_spring(scene, rig, motion_range)
        baked = _run(context, rig, plan, "for the new %s" % noun, "%s: hair & cloth" % noun.capitalize(),
                     (pieces, strength))
        if "spring" in baked:
            updated.append("hair & cloth")
        if "chest" in baked:
            updated.append("chest")
    except Exception as error:  # noqa: BLE001 - the motion itself is made; the user is told what failed
        traceback.print_exc()
        activity.log(context, activity.WARNING, "Hair & cloth could not follow the new %s (%s). Press Make Spring "
                     "in Hair & cloth to bake it again" % (noun, error))
        return updated
    _stale_line(context, plan, "for the new %s" % noun)
    if plan.late and not plan.bake:
        activity.log(context, activity.INFO, "Hair & cloth kept their spring: the new %s starts after its last frame"
                     % noun)
    if cleared and "chest" not in updated:
        activity.log(context, activity.INFO, "Chest Bounce is off: the %s's frames have no chest bounce now" % noun)
        updated.append("chest cleared")
    return updated


def mark_switched_off(context, rig, motion, motion_range):
    """After `motion` was made by a button that bakes the hair and clothes that are on itself next (B-40,
    results.chest_leaves_spring): mark the recorded parts that are switched off as out of date, as
    refresh_after_motion does, and bake nothing."""
    plan = plan_spring(context.scene, rig, motion_range)
    _note(rig, stale=plan.stale)
    _stale_line(context, plan, "for the new %s" % _NOUNS.get(motion, motion))


def refresh_after_clear(context, rig, motion):
    """After `motion` (walk, dance, idle, ragdoll) was cleared: bake the rig's spring again over the frames it covers,
    so the hair and clothes follow the body as it is now instead of the cleared motion (SECONDARY-V2). Returns
    ["hair & cloth"] when it was baked (or started), else []."""
    if rig is None:
        return []
    noun = _NOUNS.get(motion, motion)
    try:
        plan = plan_spring(context.scene, rig)
        baked = _run(context, rig, plan, "now the %s is cleared" % noun, "Clear %s: hair & cloth" % noun.capitalize())
    except Exception as error:  # noqa: BLE001 - the motion is cleared; the user is told what failed
        traceback.print_exc()
        activity.log(context, activity.WARNING, "Hair & cloth could not follow the cleared %s (%s). Press Make "
                     "Spring in Hair & cloth to bake it again" % (noun, error))
        return []
    _stale_line(context, plan, "now the %s is cleared" % noun)
    return ["hair & cloth"] if baked else []


# ---------------------------------------------------------------- one Clear for the whole section
def has_any(rig):
    return rig is not None and (results.has_result(rig, results.SPRING) or results.has_result(rig, results.CHEST)
                                or sway_spring.layer_track(rig) is not None
                                or any(bone.get(sway_spring._SWAY_TAG) for bone in rig.pose.bones))


class KYOUSHVI_OT_ClearHairCloth(Operator):
    bl_idname = "kyoushvi.clear_hair_cloth"
    bl_label = "Clear Hair & Cloth"
    bl_description = ("Remove the baked spring, the sway and the chest bounce. Hair, clothes and chest go back to "
                      "how they were (keys you set on them yourself come back); the body's animation stays as it is")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return has_any(character.poll_rig(cls, context))

    @character.transaction
    def execute(self, context):
        rig = pm.current_rig(context)
        sways = sway_spring.remove_sway(rig, "BOTH", context.scene)   # first: a sway inside the layer comes out
        springs = sway_spring.clear_spring(rig, "BOTH")
        chest = chest_bounce.clear(rig) if chest_bounce.chest_bones(rig) else 0
        results.forget(rig, results.SPRING)
        results.forget(rig, results.CHEST)
        results.chest_left_dance(rig)  # the dance's chest swing went with it: Motion offers Update Dance
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "Hair & cloth cleared: %d spring keys, %d swaying bones, %d chest keys" % (
            springs, sways, chest))
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_ClearHairCloth,)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
