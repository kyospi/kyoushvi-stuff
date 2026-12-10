# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Readiness after Set Up Character (ROADMAP-10 E-02, audit ENG-03): what each feature found on the character.

A new character or a game patch can make a feature silently do nothing (NTE hair in "Other", B-23) or act on the
wrong bones (eye bones swinging as hair, B-15). Right after the setup this reads, through each feature's own finder,
which face keys, mouth keys, blink, chest bones, hair and cloth chains, fingers and eye controls the character has,
and character_profile.readiness() turns that into a short list with red flags for what is missing. The list goes in
the Setup Report (setup_report.with_readiness) and tests/kyoushvi/e_02_readiness_blender.py keeps a snapshot of the
picks per harness character, so a changed name table shows up as a failed gate.
Read-only: nothing on the character changes (physics_bones.file_unfiled is worked out, not run).
"""
from setup_wizard.kyoushvi import (chest_bounce, character_profile, eye_gaze, face_sliders, hand_sliders, lipsync,
                                   mouth_shapes, physics_bones, sway_spring)


def _collections(bone):
    where = {collection.name for collection in bone.collections}
    kind = physics_bones.kind_of(bone.name)
    if kind is not None and where <= {"Other"}:   # file_unfiled moves it before a spring or sway
        return {physics_bones._FILED[kind]}
    return where


def facts(scene, rig):
    """The picks of every feature on `rig` as plain data (names only, sorted): what the snapshot keeps."""
    game = character_profile.game_of(rig)
    all_keys = list(face_sliders.face_keys(scene, rig, unsafe=True))
    names = list(face_sliders.face_keys(scene, rig))
    mouth = lipsync.mouth_keys_for(names)
    palette = mouth_shapes.palette_for(names, game) or {}
    controls = mouth_shapes.expressions_for(names, game)
    blink = controls.get("BLINK") or (
        controls["WINK_L"] + controls["WINK_R"] if "WINK_L" in controls and "WINK_R" in controls else ())
    if not blink:
        from setup_wizard.kyoushvi import magic
        first = next((name for name in magic.BLINK_KEYS if name in names), None)
        blink = (first,) if first else ()
    where = {bone.name: _collections(bone) for bone in rig.data.bones}
    chains = {}
    for kind in ("Hair", "Clothes"):
        members = sorted(name for name, at in where.items() if kind in at)
        roots = [name for name in members
                 if rig.data.bones[name].parent is None or kind not in where[rig.data.bones[name].parent.name]]
        chains[kind] = {"bones": members, "chains": len(roots),
                        "not_swinging": sorted(n for n in members if sway_spring._NOT_SWINGING.search(n))}
    other = [bone for bone in rig.data.bones if where[bone.name] <= {"Other"}]
    chained_other = sum(1 for bone in other if bone.parent is not None and where[bone.parent.name] <= {"Other"})
    fingers = hand_sliders.hand_fingers(rig)
    pose = rig.pose.bones
    return {
        "game": game,
        "face_keys": len(names),
        "unsafe_keys": sorted(set(all_keys) - set(names)),
        "categories": {cat: sum(1 for n in names if face_sliders.category(n) == cat)
                       for cat in ("BROWS", "EYES", "MOUTH", "OTHER")},
        "mouth": {key: value for key, value in mouth.items()},
        "mouth_shapes": sorted(palette.get("shape_keys", [])),
        "expressions": {key: list(value) for key, value in sorted(controls.items())},
        "blink": list(blink),
        "chest": [bone.name for bone in chest_bounce.chest_bones(rig)],
        "hair": chains["Hair"],
        "clothes": chains["Clothes"],
        "other_chained": chained_other,
        "body_colliders": sorted(b.name for b in rig.data.bones if sway_spring._BODY_BONES.search(b.name)),
        "fingers": {side: list(found) for side, found in sorted(fingers.items())},
        "eyeballs": [bone.name for bone in eye_gaze.eyeballs(rig)],
        "eye_control": next((name for name in eye_gaze._CONTROLS if name in pose), ""),
        "eye_points": next((list(pair) for pair in eye_gaze._EYE_POINTS if all(n in pose for n in pair)), []),
        "slider_holder": next((name for name in face_sliders.HOLDERS if name in pose), ""),
    }


def report_for(scene, rig):
    """{"character", "facts", "items"} for one rig: the readiness list of the Setup Report."""
    found = facts(scene, rig)
    return {"character": character_profile.display_name(rig, rig.name), "rig": rig.name, "facts": found,
            "items": character_profile.readiness(found)}


def add_to_report(report, scene, rigs):
    """`report` with the readiness of each rig in `rigs`. A rig whose check fails gets a warning line in the report
    (never a silent pass)."""
    from setup_wizard.kyoushvi import setup_report
    entries, problems = [], []
    for rig in rigs:
        if getattr(rig, "type", "") != "ARMATURE":
            continue
        try:
            entries.append(report_for(scene, rig))
        except Exception as error:  # noqa: BLE001 - a check that cannot run is reported, not passed
            problems.append({"level": setup_report.WARNING, "category": "readiness_error",
                             "name": "The readiness check of %s did not run" % rig.name,
                             "detail": "%s: %s" % (type(error).__name__, error)})
    return setup_report.with_readiness(report, entries, problems)
