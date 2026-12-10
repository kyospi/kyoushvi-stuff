# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Setup chores done for the user (U-07, audit UX-10).

Before this, every new character showed buttons that looked like work (Make Face Sliders, Make Hand Sliders), and
every add-on update left red Update buttons in older files (Update Face Sliders, Update Hand Sliders, Fit Fist to
This Hand). Now:
- after_setup(context, scene, rigs): called by hooks.after_append right after Set Up Character. Face sliders are
  made at once (0.02-0.05 s); hand sliders are the existing Make Hand Sliders job (fitting the fist takes seconds):
  run to the end without a window (background, the harness), and started as a job just after the setup in a window
  (a timer, so the setup's own undo step and report come first; Esc stops it and changes nothing).
- pending(rig) / pending_in(scene): what an older file still needs, in plain words; draw_upgrade(layout, context)
  draws one "Upgrade this file" button (nothing when nothing is pending), in place of the red Update buttons.
- KYOUSHVI_OT_UpgradeFile ("Upgrade this file"): runs the file upgrades of migrate.py, Update Face Sliders for
  every character that needs it, then one Make Hand Sliders job for every character whose hand sliders are older
  (before R3) or not fitted to the hand yet (before Q-17). Values and keys of the sliders stay.
Spec: docs/kyoushvi/specs/U-07.md.
"""
import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, character, face_sliders, hand_sliders, jobs

LABEL = "Upgrade this file"
_RETRY_SECONDS = 1.0
_RETRIES = 60          # a running job (another bake) is waited for up to about a minute, then the button stays


# ---------------------------------------------------------------- what an older file needs
def _face_pending(rig):
    if not face_sliders.is_set_up(rig):
        return False
    return len(rig.ky_face_items) != len(face_sliders.names(rig)) or face_sliders.needs_update(rig)


def _hands_pending(rig):
    return hand_sliders.needs_update(rig) or hand_sliders.refit_available(rig)


def pending(rig):
    """[plain phrase] of what Upgrade this file would do for `rig` ([] when it is up to date)."""
    if rig is None:
        return []
    out = []
    if _face_pending(rig):
        out.append("face sliders")
    if hand_sliders.needs_update(rig):
        out.append("hand sliders")
    elif hand_sliders.refit_available(rig):
        out.append("fist fitted to the hand")
    return out


def pending_in(scene):
    """{rig name: [phrases]} for every character of the scene that needs Upgrade this file."""
    found = {}
    for rig in character.all_rigs(scene):
        needs = pending(rig)
        if needs:
            found[rig.name] = needs
    return found


def draw_upgrade(layout, context):
    """One "Upgrade this file" button when a character of this file was made by an older Animate (in place of the
    red Update Face Sliders / Update Hand Sliders / Fit Fist buttons). Draws nothing otherwise; returns True when
    drawn."""
    found = pending_in(context.scene)
    if not found:
        return False
    parts = sorted({phrase for needs in found.values() for phrase in needs})
    layout.operator(KYOUSHVI_OT_UpgradeFile.bl_idname, text=LABEL, icon="FILE_REFRESH")
    activity.draw_wrapped(layout, context, "INFO", "Made by an older Animate: brings the %s up to date. Values and "
                          "keys stay" % " and ".join(parts))
    return True


# ---------------------------------------------------------------- hand sliders as one job
def _hands_job(rigs, name):
    names = [rig.name for rig in rigs]

    def steps():
        for rig_name in names:
            rig = bpy.data.objects.get(rig_name)
            if rig is not None and hand_sliders.hand_fingers(rig):
                yield from hand_sliders.make_steps(rig)

    def summary(_result):
        shown = [character.display_name(bpy.data.objects[n]) if n in bpy.data.objects else n for n in names]
        return "%s: hand sliders of %s" % (name, ", ".join(shown))

    return jobs.Job(name, steps(), summary=summary, text="Fitting the fist to the hand")


def _window_context():
    wm = bpy.context.window_manager
    for window in getattr(wm, "windows", ()):
        screen = window.screen
        area = next((a for a in screen.areas if a.type == "VIEW_3D"), None) if screen is not None else None
        return {"window": window, "screen": screen, "area": area}
    return None


def start_hands(context, rigs, name="Make Hand Sliders", defer=False):
    """Make (or Update) the hand sliders of `rigs` as one job. Without a window it runs to the end now. In a window
    it starts as a job; with `defer` it starts from a timer, once the caller (the setup's poll) has finished.
    Returns {'FINISHED'} / {'CANCELLED'} for a run now, or "deferred"."""
    rigs = [rig for rig in rigs if rig is not None and hand_sliders.hand_fingers(rig)]
    if not rigs:
        return {"CANCELLED"}
    if bpy.app.background or _window_context() is None:
        return jobs.start(context, _hands_job(rigs, name), modal=False)
    if not defer:
        return jobs.start(context, _hands_job(rigs, name))
    names = [rig.name for rig in rigs]
    tries = {"left": _RETRIES}

    def later():
        if jobs.would_refuse():
            tries["left"] -= 1
            return _RETRY_SECONDS if tries["left"] > 0 else None
        found = [bpy.data.objects[n] for n in names if n in bpy.data.objects]
        found = [rig for rig in found if not hand_sliders.is_set_up(rig) or _hands_pending(rig)]
        if not found:
            return None
        where = _window_context()
        try:
            if where is None:
                jobs.start(bpy.context, _hands_job(found, name), modal=False)
            else:
                with bpy.context.temp_override(**{k: v for k, v in where.items() if v is not None}):
                    jobs.start(bpy.context, _hands_job(found, name))
        except Exception as error:  # noqa: BLE001 - a timer must not raise: logged, the Make button stays
            activity.log_exception(bpy.context, "Make Hand Sliders did not start after the setup", error)
        return None

    bpy.app.timers.register(later, first_interval=0.2)
    return "deferred"


# ---------------------------------------------------------------- after Set Up Character
def after_setup(context, scene, rigs):
    """hooks.after_append: face sliders now, hand sliders as a job. Returns [phrase] of what was done or started."""
    done = []
    faces = 0
    for rig in rigs:
        if rig is None or face_sliders.is_set_up(rig) or not face_sliders.face_keys(scene, rig):
            continue
        faces += face_sliders.set_up_report(scene, rig)["count"]
    if faces:
        done.append("%d face sliders" % faces)
    wanted = [rig for rig in rigs if rig is not None and not hand_sliders.is_set_up(rig)
              and hand_sliders.hand_fingers(rig)]
    if wanted:
        result = start_hands(context, wanted, defer=True)
        if result == "deferred":
            done.append("hand sliders (fitting after the setup)")
        elif result == {"FINISHED"} and all(hand_sliders.is_set_up(rig) for rig in wanted):
            done.append("hand sliders")
    return done


# ---------------------------------------------------------------- Upgrade this file
class KYOUSHVI_OT_UpgradeFile(Operator):
    bl_idname = "kyoushvi.upgrade_file"
    bl_label = LABEL
    bl_description = ("Bring what an older Animate made in this file up to date, in one go: the face sliders "
                      "(Update Face Sliders), the hand sliders and the fist fitted to each hand (Update Hand "
                      "Sliders, a few seconds; Esc stops it), and the file's stored data. The values and keys of "
                      "the sliders stay")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if jobs.would_refuse():
            cls.poll_message_set(jobs.busy_text())
            return False
        return bool(pending_in(context.scene))

    def execute(self, context):
        from setup_wizard.kyoushvi import migrate
        scene = context.scene
        line = (migrate.upgrade() or {}).get("line", "")
        faces = [rig for rig in character.all_rigs(scene) if _face_pending(rig)]
        for rig in faces:
            face_sliders.set_up_report(scene, rig)
        hands = [rig for rig in character.all_rigs(scene) if _hands_pending(rig)]
        done = []
        if faces:
            done.append("face sliders of %d character%s" % (len(faces), "" if len(faces) == 1 else "s"))
        if hands:
            result = start_hands(context, hands, name="Update Hand Sliders")
            if result == {"CANCELLED"}:
                self.report({"WARNING"}, "Face sliders upgraded; the hand sliders were not (stopped or busy)")
                return {"FINISHED"}
            done.append("hand sliders of %d character%s" % (len(hands), "" if len(hands) == 1 else "s"))
        if line:
            done.append(line.rstrip("."))
        self.report({"INFO"}, "Upgraded: %s" % ("; ".join(done) if done else "nothing needed it"))
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_UpgradeFile,)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
