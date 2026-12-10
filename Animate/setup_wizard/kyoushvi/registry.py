# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The features of the Animate tab's sections, and what runs after their Make and Clear buttons (E-03, ENG-15).

One table, FEATURES, says for each feature the part (module) that registers and unregisters it (kyoushvi/__init__.py
runs the parts' register() and unregister() in its _REGISTER / _UNREGISTER order), its Make and Clear buttons, and
the hook that runs after each one finished:
    after Make:  results.made()    notes what was made on the rig for the section header; after a motion (Walk,
                                   Dance, Idle, Ragdoll) it bakes hair & cloth and chest again for it
                                   (secondary.refresh_after_motion)
    after Clear: results.cleared() drops that note; after a motion it bakes hair & cloth again over its frames
                                   (secondary.refresh_after_clear)
Copy Motion is in the table without hooks: it notes nothing and bakes nothing again (Ctrl+Z takes it back).

The buttons say so themselves: their execute() carries @after_make(WALK) or @after_clear(WALK) right above
@character.transaction, so nothing is attached to a class when the add-on registers. The decorator brings the panel
to the character the button works on first (rig_settings.sync), runs the button, and calls the hook only when it
FINISHED and character.failed() does not flag it (a failed button made nothing to note, S1-04).

A new feature with a Make and a Clear button: one row here, and the two decorators on its buttons.
Spec: docs/kyoushvi/specs/E-03.md.
"""
import functools
import traceback
from dataclasses import dataclass

WALK, DANCE, IDLE, RAGDOLL = "walk", "dance", "idle", "ragdoll"
MAGIC, LIPSYNC, SPRING, CHEST = "magic", "lipsync", "spring", "chest"
COPY = "copy"


def _made(context, feature):
    from setup_wizard.kyoushvi import results
    results.made(context, feature)


def _cleared(context, feature):
    from setup_wizard.kyoushvi import results
    results.cleared(context, feature)


@dataclass(frozen=True)
class Feature:
    name: str                  # the key of its note on the rig (results.record)
    part: str                  # the module that registers it (kyoushvi/__init__._REGISTER)
    make: str                  # bl_idname of its Make button
    clear: str                 # bl_idname of its Clear button ("" when it has none)
    after_make: object = None  # callable(context, name) run after Make finished, or None
    after_clear: object = None  # callable(context, name) run after Clear finished, or None


FEATURES = (
    Feature(WALK, "walk_generator", "kyoushvi.make_walk_cycle", "kyoushvi.clear_walk", _made, _cleared),
    Feature(DANCE, "bounce", "kyoushvi.make_bounce", "kyoushvi.clear_bounce", _made, _cleared),
    Feature(IDLE, "anti_stiff", "kyoushvi.make_idle", "kyoushvi.clear_idle", _made, _cleared),
    Feature(RAGDOLL, "ragdoll", "kyoushvi.make_ragdoll", "kyoushvi.clear_ragdoll", _made, _cleared),
    Feature(MAGIC, "magic", "kyoushvi.magic", "kyoushvi.undo_magic", _made, _cleared),
    Feature(LIPSYNC, "lipsync", "kyoushvi.lipsync", "kyoushvi.clear_lipsync", _made, _cleared),
    Feature(SPRING, "sway_spring", "kyoushvi.bake_spring", "kyoushvi.clear_spring", _made, _cleared),
    Feature(CHEST, "chest_bounce", "kyoushvi.bake_chest", "kyoushvi.clear_chest", _made, _cleared),
    Feature(COPY, "copy_motion", "kyoushvi.copy_motion", ""),
)
_BY_NAME = {feature.name: feature for feature in FEATURES}


def feature(name):
    """The row of FEATURES named `name` (KeyError for a name that is not in the table)."""
    return _BY_NAME[name]


def makers():
    """{Make bl_idname: feature name} of the buttons with an after-Make hook."""
    return {row.make: row.name for row in FEATURES if row.after_make is not None}


def clearers():
    """{Clear bl_idname: feature name} of the buttons with an after-Clear hook."""
    return {row.clear: row.name for row in FEATURES if row.clear and row.after_clear is not None}


def after_make(name):
    """Decorator for a Make button's execute(): run FEATURES[name].after_make once it finished."""
    return _after(feature(name), "make")


def after_clear(name):
    """Decorator for a Clear button's execute(): run FEATURES[name].after_clear once it finished."""
    return _after(feature(name), "clear")


def _after(row, step):
    hook = row.after_make if step == "make" else row.after_clear
    if hook is None:
        raise ValueError("%s has no after-%s hook in registry.FEATURES" % (row.name, step))

    def decorate(execute):
        @functools.wraps(execute)   # keeps what character.transaction marked on it (is_transaction)
        def run(self, context):
            from setup_wizard.kyoushvi import activity, character, rig_settings
            try:   # the panel shows the character this button works on, so it makes and records that one's values
                rig_settings.sync(context.scene, getattr(context, "view_layer", None))
            except Exception as error:  # noqa: BLE001 - the button still works with the panel as it is; say so
                activity.log_exception(context, "Animate could not load the picked character's settings into the "
                                       "panel (%s); %s uses the panel as it is" % (error, type(self).bl_label), error)
            result = execute(self, context)
            # A button that failed inside character.transaction() made nothing to note, also when it returns FINISHED
            # so that Ctrl+Z can take back what could not be put back (S1-04)
            if "FINISHED" in result and not character.failed(self):
                try:
                    hook(context, row.name)
                except Exception as error:  # noqa: BLE001 - the result itself is made; say what is missing
                    traceback.print_exc()
                    self.report({"WARNING"}, "Done, but Animate could not note it for the panel (%s). The section "
                                "header may not show it" % error)
            return result

        run.ky_original = execute
        run.ky_feature = (step, row.name)
        return run

    return decorate


def declared(function):
    """(step, feature name) an execute() declares with after_make / after_clear (under Activity's wrapper), or None."""
    function = getattr(function, "ky_activity_original", function)
    return getattr(function, "ky_feature", None)
