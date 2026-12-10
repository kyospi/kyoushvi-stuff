# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Small animation helpers shared by the fork's features.

Since S1-02 these are thin wrappers over kyoushvi/keyops.py: they see only the action slot of the ID they are
given (two characters sharing one action no longer touch each other's curves), and the key writers are keyops'
bulk writer (keys equal keyframe_insert's). New code should call keyops directly and pass a feature name, so
Clear can remove exactly its keys.
"""
from setup_wizard.kyoushvi import keyops


def action_fcurves(owner):
    """F-curves of the action slot animating `owner` (an object, a shape-key block, ...)."""
    return keyops.fcurves(owner)


def remove_fcurves(owner, test):
    """Remove the F-curves of `owner`'s action slot for which test(curve) is true. Returns how many."""
    return keyops.remove_fcurves(owner, test)


def write_rotation_keys(bone, samples, group=None):
    """Key a pose bone's quaternion at many frames at once: [(frame, Quaternion), ...], frames rising.

    keyframe_insert once per frame was most of a spring bake's time (about 44,000 calls for a character's hair
    over 10 seconds); keyops writes each curve in one pass. Keys already at these frames are replaced."""
    return _write_keys(bone, "rotation_quaternion", samples, group)


def write_euler_keys(bone, samples, group=None):
    """write_rotation_keys for a bone in an Euler rotation mode: [(frame, Euler), ...], frames rising."""
    return _write_keys(bone, "rotation_euler", samples, group)


def write_location_keys(bone, samples, group=None):
    """write_rotation_keys for a pose bone's location: [(frame, Vector), ...], frames rising."""
    return _write_keys(bone, "location", samples, group)


def _write_keys(bone, prop, samples, group):
    if not samples:
        return 0
    # As before: the bone shows the first sample right away (the old writer keyed it with keyframe_insert).
    setattr(bone, prop, samples[0][1])
    keyops.write_bone(bone.id_data, None, bone, prop, [(frame, tuple(value)) for frame, value in samples],
                      group=group)
    return len(samples)
