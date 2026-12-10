# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-22 outcome measures for the Shot camera: is every character inside the 9:16 safe zone on every frame?

Spec: docs/kyoushvi/specs/Q-22.md. Findings SETUP-05, PRODUCT-05, PRODUCT-V2 (AUDIT-10.json); the check comes from
their verify text: "project the mesh bbox every frame: 100 % of frames must sit inside the safe guide".

What is measured is what the viewer sees, not what the add-on aimed at: the evaluated bounding box of every mesh of
every character in the render (8 corners each, world space), projected through the scene camera of that frame with
qa.metrics.camera_view, against metrics.SHORT_SAFE_ZONE. A frame counts as inside when every corner is. Nothing here
imports the add-on's framing code, so the same functions measure an older checkout (the BEFORE numbers).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q22_framing.py -- \
        --root <checkout> [--out result.json]

runs the real-character scenarios on the add-on in <checkout> (default: this one) and prints one METRIC line per
scenario: Changli Walk Forward, Changli Dance, Changli + Jinhsi dancing side by side. Needs the harness results
under E:/Keshii/Dev/test-runs (KYOUSHVI_TEST_RUNS names another folder); they are appended read-only, nothing is
saved.
"""
import json
import os
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from qa import metrics  # noqa: E402
else:
    from . import metrics

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
CHANGLI = RUNS / "WUTHERING_WAVES" / "Changli_result.blend"
JINHSI = RUNS / "runs2" / "WUWA_JINHSI" / "Jinhsi_result.blend"
SHOT_SECONDS = 5.0      # length of each scenario
SHOT_FPS = 30           # D-6


def render_meshes(scene, rig):
    """The rig's meshes that show in a render (not hidden from it, in the view layer)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    layer = bpy.context.view_layer
    return [mesh for mesh in pm.character_meshes(scene, [rig])
            if not mesh.hide_render and mesh.name in layer.objects]


_SKIN = {}   # mesh name -> (vertex count, rest points in armature space, entries) for skinned_box


def _skin_data(mesh, rig):
    """Rest positions (armature space) and (vertex, bone, weight) entries of a mesh's deform-bone vertex groups."""
    import numpy as np
    count = len(mesh.data.vertices)
    cached = _SKIN.get(mesh.name)
    if cached is not None and cached[0] == count:
        return cached
    flat = np.empty(count * 3, dtype=np.float64)
    mesh.data.vertices.foreach_get("co", flat)
    to_rig = np.asarray(rig.matrix_world.inverted() @ mesh.matrix_world, dtype=np.float64)
    rest = flat.reshape(count, 3) @ to_rig[:3, :3].T + to_rig[:3, 3]
    bones = rig.data.bones
    group_bone = {group.index: group.name for group in mesh.vertex_groups
                  if group.name in bones and bones[group.name].use_deform}
    verts, names, weights = [], [], []
    for vertex in mesh.data.vertices:
        for element in vertex.groups:
            name = group_bone.get(element.group)
            if name is not None and element.weight > 0.0:
                verts.append(vertex.index)
                names.append(name)
                weights.append(element.weight)
    order = sorted(set(names))
    index = {name: i for i, name in enumerate(order)}
    data = (count, rest, order, np.asarray(verts, dtype=np.int64),
            np.asarray([index[n] for n in names], dtype=np.int64), np.asarray(weights, dtype=np.float64))
    _SKIN[mesh.name] = data
    return data


def skinned_box(mesh, rig):
    """(low, high) world box of a mesh deformed by its armature with linear blend skinning, from its rest vertices
    and the rig's current pose (shape keys left out). Used when Blender hands back an empty evaluated mesh in
    background mode, as it does for the harness's shape-keyed game meshes."""
    import numpy as np
    _count, rest, order, verts, bones, weights = _skin_data(mesh, rig)
    if not len(verts):
        world = rest @ np.asarray(rig.matrix_world)[:3, :3].T + np.asarray(rig.matrix_world)[:3, 3]
        return world.min(axis=0), world.max(axis=0)
    deform = np.asarray([np.asarray(rig.pose.bones[name].matrix @ rig.data.bones[name].matrix_local.inverted())
                         for name in order], dtype=np.float64)
    moved = np.einsum("nij,nj->ni", deform[bones][:, :3, :3], rest[verts]) + deform[bones][:, :3, 3]
    total = np.zeros(len(rest))
    np.add.at(total, verts, weights)
    summed = np.zeros_like(rest)
    np.add.at(summed, verts, moved * weights[:, None])
    weighted = total > 0.0
    points = rest.copy()
    points[weighted] = summed[weighted] / total[weighted][:, None]
    matrix = np.asarray(rig.matrix_world, dtype=np.float64)
    world = points @ matrix[:3, :3].T + matrix[:3, 3]
    return world.min(axis=0), world.max(axis=0)


def mesh_corners(scene, rigs):
    """World corners of the bounding box of every rendering mesh of the rigs, now: the evaluated mesh's, or the
    skinned rest mesh's when the evaluated one comes back empty (see skinned_box)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = []
    for rig in rigs:
        for mesh in render_meshes(scene, rig):
            evaluated = mesh.evaluated_get(depsgraph)
            if len(evaluated.data.vertices) or not len(mesh.data.vertices):
                corners.extend(tuple(evaluated.matrix_world @ Vector(corner)) for corner in evaluated.bound_box)
                continue
            armature = next((m.object for m in mesh.modifiers if m.type == "ARMATURE" and m.object is not None
                             and m.show_render), None)
            if armature is None:
                corners.extend(tuple(mesh.matrix_world @ Vector(corner)) for corner in mesh.bound_box)
                continue
            low, high = skinned_box(mesh, armature)
            corners.extend((float(x), float(y), float(z)) for x in (low[0], high[0]) for y in (low[1], high[1])
                           for z in (low[2], high[2]))
    return corners


def in_render(scene):
    """Characters with at least one mesh in the render."""
    from setup_wizard.kyoushvi import performance_mode as pm
    return [rig for rig in pm.find_characters(scene) if render_meshes(scene, rig)]


def frames_inside(scene, zone=metrics.SHORT_SAFE_ZONE, rigs=None, frames=None):
    """{"frames", "inside", "share", "worst"}: frames whose every corner sits inside `zone` through the camera of that
    frame; worst = the lowest share of corners inside on one frame. The scene goes back to the frame it was on."""
    rigs = rigs if rigs is not None else in_render(scene)
    frames = frames or list(range(scene.frame_start, scene.frame_end + 1))
    keep = scene.frame_current
    inside, worst, outside_frames = 0, 1.0, []
    try:
        for frame in frames:
            scene.frame_set(frame)
            share = metrics.inside_share(metrics.camera_of(scene), mesh_corners(scene, rigs), zone)
            worst = min(worst, share)
            if share == 1.0:
                inside += 1
            else:
                outside_frames.append(frame)
    finally:
        scene.frame_set(keep)
    return {"frames": len(frames), "inside": inside, "share": inside / len(frames) if frames else 0.0,
            "worst": worst, "outside": outside_frames[:12]}


def boxes_intersect(scene, a, b):
    """True when the two characters' mesh boxes overlap (current frame), seen from above."""
    def box(rig):
        points = mesh_corners(scene, [rig])
        return (min(p[0] for p in points), max(p[0] for p in points), min(p[1] for p in points),
                max(p[1] for p in points))
    ax0, ax1, ay0, ay1 = (float(v) for v in box(a))
    bx0, bx1, by0, by1 = (float(v) for v in box(b))
    return bool(ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1)


def subject_height_share(scene, rigs=None):
    """Mean share of the frame height the characters' boxes fill (how big they are in the shot), over the frames."""
    rigs = rigs if rigs is not None else in_render(scene)
    keep = scene.frame_current
    shares = []
    try:
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            camera = metrics.camera_of(scene)
            ys = [metrics.camera_view(camera, corner)[1] for corner in mesh_corners(scene, rigs)]
            shares.append(max(ys) - min(ys))
    finally:
        scene.frame_set(keep)
    return sum(shares) / len(shares) if shares else 0.0


# ---------------------------------------------------------------- real-character scenarios (BEFORE / AFTER)
def _press(idname, **props):
    module, name = idname.split(".")
    started = time.perf_counter()
    result = getattr(getattr(bpy.ops, module), name)(**props)
    return "FINISHED" in result, time.perf_counter() - started


def append(path, game="WUTHERING_WAVES"):
    """Append a harness result into the current scene the way Set Up Character's last step does. Returns the rig."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.services.isolation import isolation_service
    scene = bpy.context.scene
    before = set(pm.find_characters(scene))
    isolation_service.append_result(str(path), target_scene=scene, game_type=game)
    added = [rig for rig in pm.find_characters(scene) if rig not in before]
    if not added:
        raise RuntimeError("appending %s added no character" % path.name)
    return added[0]


def place_apart(scene, rig):
    """Place `rig` beside the other characters: the add-on's place_beside when it has one (what Set Up Character
    does from Q-22 on), else the same rule by hand, so an older checkout is measured with the characters apart too."""
    from setup_wizard.kyoushvi import shot_extras
    if hasattr(shot_extras, "place_beside"):
        return shot_extras.place_beside(scene, rig) or "already apart"
    from setup_wizard.kyoushvi import performance_mode as pm
    others = [other for other in pm.find_characters(scene) if other != rig]
    right = max(corner[0] for corner in mesh_corners(scene, others))
    left = min(corner[0] for corner in mesh_corners(scene, [rig]))
    step = right + 0.3 - left
    for obj in [rig] + [mesh for mesh in pm.character_meshes(scene, [rig]) if mesh.parent is None]:
        obj.location.x += step
    bpy.context.view_layer.update()
    return "moved %.2f m by hand" % step


def _set_up_scene(scene):
    scene.ky_shot_fps = str(SHOT_FPS)
    scene.frame_start = 1
    scene.frame_end = int(round(SHOT_SECONDS * SHOT_FPS))
    scene.frame_set(1)


def _shot(scene):
    ok, seconds = _press("kyoushvi.make_shot_ready")
    if not ok:
        raise RuntimeError("Make Shot Ready did not finish")
    return seconds


def run_scenarios():
    """The three acceptance scenarios on Changli (and Jinhsi). Returns {scenario: numbers}."""
    from setup_wizard.kyoushvi import performance_mode as pm
    out = {}
    scene = bpy.context.scene
    changli = append(CHANGLI)
    _set_up_scene(scene)
    scene.ky_character = changli
    scene.ky_shot_format, scene.ky_shot_framing = "9:16", "FULL"

    scene.ky_walk_mode = "FORWARD"
    ok, walk_seconds = _press("kyoushvi.make_walk_cycle")
    if not ok:
        raise RuntimeError("Make Walk did not finish")
    shot_seconds = _shot(scene)
    out["walk_forward"] = dict(frames_inside(scene), shot_seconds=round(shot_seconds, 2),
                               height_share=round(subject_height_share(scene), 3))
    _press("kyoushvi.clear_walk")

    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = 120.0
    scene.ky_bounce_style = "HYPE"
    ok, _ = _press("kyoushvi.make_bounce")
    if not ok:
        raise RuntimeError("Make Dance did not finish")
    shot_seconds = _shot(scene)
    out["dance"] = dict(frames_inside(scene), shot_seconds=round(shot_seconds, 2),
                        height_share=round(subject_height_share(scene), 3))

    jinhsi = append(JINHSI)
    _set_up_scene(scene)
    overlapping = boxes_intersect(scene, changli, jinhsi)
    placed = place_apart(scene, jinhsi)
    scene.ky_character = jinhsi
    ok, _ = _press("kyoushvi.make_bounce")
    if not ok:
        raise RuntimeError("Make Dance on the second character did not finish")
    scene.ky_character = changli
    shot_seconds = _shot(scene)
    out["two_characters"] = dict(frames_inside(scene, rigs=[changli, jinhsi]), shot_seconds=round(shot_seconds, 2),
                                 overlapped_after_append=overlapping, placed=placed,
                                 apart_after_placing=not boxes_intersect(scene, changli, jinhsi),
                                 characters=[rig.name for rig in pm.find_characters(scene)])
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root = Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path(__file__).resolve().parents[3]
    target = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    sys.path.insert(0, str(root))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(Path(bpy.app.tempdir or ".") / "q22_config"))
    import addon_utils

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    print("INFO add-on from %s" % Path(setup_wizard.__file__).resolve().parent, flush=True)
    results = run_scenarios()
    for name, numbers in results.items():
        print("METRIC q22 %s %s" % (name, json.dumps(numbers, sort_keys=True)), flush=True)
    if target is not None:
        target.write_text(json.dumps(results, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
