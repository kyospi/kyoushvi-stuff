# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-13 chest safety and variety: measured from the rig's evaluated pose and the mesh's own data, by its own skinning
(never chest_bounce's numbers or model). Spec: docs/kyoushvi/specs/Q-13.md.

    stretch_series(scene, rig, frames) -> [Stretch(frame, worst, p99, edges)]
        For every frame: the breast-weighted edges' largest relative length change caused by the chest keys, i.e.
        the same frame skinned with the chest controls as animated and with them put back at rest. "Breast-weighted"
        = an edge with a vertex that moves when the chest controls move (found by moving them, not from names).
        Skinning = Blender's linear blend: weights over the deforming bones' sum. Edges shorter than SHORT_EDGE are
        degenerate and not measured.
    side_heights(scene, rig, times) -> {control name: [cm]}   the up-down shift of each chest control (rig axes)
        from where the body carries it, at fractional frames
    peak_times(times, values, share=0.2) -> [(time, sign, size)]  sub-frame extremes of a series (parabola fit)
    peak_offsets(left, right, largest=None) -> [frames]        right peak time - left peak time, peak by peak (the
                                                               `largest` left peaks only, biggest first)
    side_lag(left, right, step, reach=2.0) -> frames           how much later the right side does what the left
                                                               side does: the shift (in `step` frame steps) that
                                                               best lines the two series up (least squares)
        Peaks of keyed motion sit on whole frames (auto-clamped handles put a curve's extremes on its keys), so
        peak_offsets can only give about 0 or 1 frame; side_lag measures the timing between them.
    build_test_chest(fps) -> rig                               Rigify human rig with a graded breast mesh

Run as a script for numbers (before/after: --root a checkout of another add-on version):
    blender -b --factory-startup -P tools/kyoushvi/qa/q_13_chest_measure.py -- [--root <checkout>] [--fps 24,30,60]
            [--blend <harness .blend> --name <character>]
"""
import collections
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Quaternion

SHORT_EDGE = 1e-4      # m (Q-13 spec: edges under 0.1 mm are degenerate)
Stretch = collections.namedtuple("Stretch", "frame worst p99 edges")
BREAST_RADIUS = 0.075  # m: the test breast is a dome this wide on each side of the chest ...
BREAST_FALLOFF = 0.05  # m: ... weighted 1.0 to DEF-breast inside (radius - falloff), falling linearly to 0 at the rim
                       # (the rest of each vertex's weight is DEF-spine.003)


def _np():
    import numpy
    return numpy


# ---------------------------------------------------------------- the rig and the mesh, read directly
def chest_controls(rig):
    """The chest controls the add-on keys (Rigify breast.L/R, PMX 胸上2.L/R): which bones they are is taken from
    chest_bounce.chest_bones; everything measured about them is worked out here."""
    from setup_wizard.kyoushvi import chest_bounce
    return chest_bounce.chest_bones(rig)


def _matrices(rig):
    """{deforming bone: rig-space skinning matrix (pose @ rest^-1)} as numpy 4x4."""
    np = _np()
    return {b.name: np.array(b.matrix @ b.bone.matrix_local.inverted()) for b in rig.pose.bones if b.bone.use_deform}


def _rest(controls):
    """Put the chest controls at rest for this evaluation (the next frame change gives the animation back)."""
    for bone in controls:
        bone.location = (0.0, 0.0, 0.0)
        bone.rotation_quaternion = Quaternion()
        bone.rotation_euler = (0.0, 0.0, 0.0)
        bone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)


def _moving_bones(scene, rig, controls):
    """Deforming bones that move when the chest controls move (found by moving them)."""
    np = _np()
    scene.frame_set(scene.frame_current)
    before = _matrices(rig)
    for bone in controls:
        bone.location = tuple(v + 0.01 for v in bone.location)
        if bone.rotation_mode == "QUATERNION":
            bone.rotation_quaternion = bone.rotation_quaternion @ Quaternion((1.0, 0.0, 0.0), 0.1)
        else:
            bone.rotation_euler = tuple(v + 0.1 for v in bone.rotation_euler)
    bpy.context.view_layer.update()
    after = _matrices(rig)
    scene.frame_set(scene.frame_current)
    return {name for name in before if np.abs(before[name] - after[name]).max() > 1e-7}


class _Skin:
    """The vertices of the edges touching chest-moved vertices, with their weights, for linear blend skinning."""

    def __init__(self, scene, rig):
        np = _np()
        controls = chest_controls(rig)
        moving = _moving_bones(scene, rig, controls)
        deform = {b.name for b in rig.data.bones if b.use_deform}
        to_rig = rig.matrix_world.inverted()
        self.parts = []
        for obj in scene.objects:
            if obj.type != "MESH" or not any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers):
                continue
            mesh = obj.data
            names = {g.index: g.name for g in obj.vertex_groups}
            if not any(names.get(i) in moving for i in names):
                continue
            rows = collections.defaultdict(dict)
            touched = set()
            for vertex in mesh.vertices:
                for item in vertex.groups:
                    name = names.get(item.group)
                    if name in deform and item.weight > 0.0:
                        rows[vertex.index][name] = rows[vertex.index].get(name, 0.0) + item.weight
                        if name in moving and item.weight > 1e-3:
                            touched.add(vertex.index)
            if not touched:
                continue
            ends = np.empty(len(mesh.edges) * 2, dtype=np.int64)
            mesh.edges.foreach_get("vertices", ends)
            ends = ends.reshape(-1, 2)
            mask = np.isin(ends[:, 0], list(touched)) | np.isin(ends[:, 1], list(touched))
            ends = ends[mask]
            used = np.unique(ends)
            where = {int(v): i for i, v in enumerate(used)}
            co = np.empty(len(mesh.vertices) * 3)
            mesh.vertices.foreach_get("co", co)
            matrix = np.array(to_rig @ obj.matrix_world)
            points = co.reshape(-1, 3)[used] @ matrix[:3, :3].T + matrix[:3, 3]
            bones = sorted({name for v in used for name in rows[int(v)]})
            column = {name: i for i, name in enumerate(bones)}
            weights = np.zeros((len(used), len(bones)))
            for i, v in enumerate(used):
                for name, weight in rows[int(v)].items():
                    weights[i, column[name]] += weight
            total = weights.sum(axis=1, keepdims=True)
            weights = np.where(total > 1e-9, weights / np.maximum(total, 1e-9), 0.0)
            pairs = np.array([[where[int(a)], where[int(b)]] for a, b in ends])
            self.parts.append((points, bones, weights, pairs))
        self.controls = controls

    def lengths(self, matrices):
        np = _np()
        out = []
        for points, bones, weights, pairs in self.parts:
            skinned = np.zeros_like(points)
            for i, name in enumerate(bones):
                m = matrices[name]
                skinned += weights[:, i:i + 1] * (points @ m[:3, :3].T + m[:3, 3])
            out.append(np.linalg.norm(skinned[pairs[:, 1]] - skinned[pairs[:, 0]], axis=1))
        return np.concatenate(out) if out else np.zeros(0)


class _RigOnly:
    """with _RigOnly(scene): frame changes evaluate the rigs only (every mesh hidden in the viewport; the skinning
    here reads mesh data, never an evaluated mesh), so a WuWa character's frames are cheap."""

    def __init__(self, scene):
        self.hidden = [obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_viewport]

    def __enter__(self):
        for obj in self.hidden:
            obj.hide_viewport = True
        return self

    def __exit__(self, *_exc):
        for obj in self.hidden:
            obj.hide_viewport = False
        return False


def stretch_series(scene, rig, frames):
    """See the module docstring. Returns [Stretch]."""
    with _RigOnly(scene):
        return _stretch_series(scene, rig, frames)


def _stretch_series(scene, rig, frames):
    np = _np()
    skin = _Skin(scene, rig)
    out = []
    for frame in frames:
        scene.frame_set(int(frame))
        moved = skin.lengths(_matrices(rig))
        _rest(skin.controls)
        bpy.context.view_layer.update()
        still = skin.lengths(_matrices(rig))
        keep = still >= SHORT_EDGE
        ratio = np.abs(moved[keep] / still[keep] - 1.0) if keep.any() else np.zeros(1)
        out.append(Stretch(int(frame), float(ratio.max()), float(np.percentile(ratio, 99)), int(keep.sum())))
    scene.frame_set(scene.frame_current)
    return out


def side_heights(scene, rig, times):
    """{control: [up-down shift in cm]} at each (fractional) frame: the control's head in rig space minus where its
    parent carries its rest head."""
    with _RigOnly(scene):
        return _side_heights(scene, rig, times)


def _side_heights(scene, rig, times):
    controls = chest_controls(rig)
    out = {bone.name: [] for bone in controls}
    for time in times:
        whole = int(math.floor(time))
        scene.frame_set(whole, subframe=time - whole)
        for bone in controls:
            carried = bone.parent.matrix @ (bone.parent.bone.matrix_local.inverted() @ bone.bone.matrix_local)
            out[bone.name].append((bone.matrix.translation - carried.translation).z * 100.0)
    scene.frame_set(int(times[0]))
    return out


def peak_times(times, values, share=0.2):
    """[(time, sign, size)]: local extremes of |values| above `share` of the largest, refined by a parabola."""
    top = max((abs(v) for v in values), default=0.0)
    found = []
    for i in range(1, len(values) - 1):
        a, b, c = abs(values[i - 1]), abs(values[i]), abs(values[i + 1])
        if b > share * top and b >= a and b > c:
            bend = a - 2.0 * b + c
            off = 0.5 * (a - c) / bend if bend else 0.0
            found.append((times[i] + off * (times[i + 1] - times[i]), 1 if values[i] > 0 else -1, b))
    return found


def peak_offsets(left, right, largest=None):
    """Right minus left peak time (frames), pairing each left peak with the nearest right peak of the same sign;
    `largest`: only that many of the left side's largest peaks, biggest first."""
    if largest is not None:
        left = sorted(left, key=lambda peak: -peak[2])[:largest]
    out = []
    for time, sign, _size in left:
        same = [t for t, s, _z in right if s == sign]
        if same:
            out.append(min(same, key=lambda t: abs(t - time)) - time)
    return out


def side_lag(left, right, step, reach=2.0):
    """See the module docstring. `left`/`right`: series on one grid, `step` frames apart."""
    best, size = None, len(left)
    for shift in range(-int(round(reach / step)), int(round(reach / step)) + 1):
        pairs = [(left[i], right[i + shift]) for i in range(max(0, -shift), min(size, size - shift))]
        error = sum((a - b) ** 2 for a, b in pairs) / max(len(pairs), 1)
        if best is None or error < best[1]:
            best = (shift * step, error)
    return best[0]


# ---------------------------------------------------------------- the synthetic character
def build_test_chest(fps, name="Chesty"):
    """A Rigify human rig (from the metarig) with a breast mesh: a dome per side in front of DEF-breast.L/R, weighted
    as BREAST_RADIUS / BREAST_FALLOFF say, the rest of the weight on DEF-spine.003; plus the torso box behind it.
    The scene runs at `fps`. Returns the rig."""
    import addon_utils
    addon_utils.enable("rigify", default_set=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = int(fps), 1.0
    bpy.ops.object.armature_human_metarig_add()
    metarig = bpy.context.active_object
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.pose.rigify_generate()
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not metarig and o.name not in
               {n for n in getattr(build_test_chest, "made", ())})
    meta_data = metarig.data
    bpy.data.objects.remove(metarig, do_unlink=True)
    bpy.data.armatures.remove(meta_data)
    rig.name = rig.data.name = name
    rig["gacha_game"] = "WUTHERING_WAVES"
    build_test_chest.made = set(getattr(build_test_chest, "made", ())) | {rig.name}
    verts, faces, groups = [], [], []
    rings, spokes = 8, 16
    for side in ("L", "R"):
        bone = rig.data.bones["DEF-breast." + side]
        centre = bone.head_local.copy()
        aim = (bone.tail_local - bone.head_local).normalized()
        basis = aim.to_track_quat("Z", "Y").to_matrix()
        first = len(verts)
        verts.append(tuple(centre + aim * 0.05))
        groups.append(1.0)
        for ring in range(1, rings + 1):
            radius = BREAST_RADIUS * ring / rings
            bulge = 0.05 * (1.0 - (radius / BREAST_RADIUS) ** 2)
            for spoke in range(spokes):
                angle = 2.0 * math.pi * spoke / spokes
                local = basis.col[0] * (radius * math.cos(angle)) + basis.col[1] * (radius * math.sin(angle))
                verts.append(tuple(centre + local + aim * bulge))
                groups.append(min(1.0, max(0.0, (BREAST_RADIUS - radius) / BREAST_FALLOFF)))
        for spoke in range(spokes):
            faces.append((first, first + 1 + spoke, first + 1 + (spoke + 1) % spokes))
        for ring in range(1, rings):
            for spoke in range(spokes):
                a = first + 1 + (ring - 1) * spokes + spoke
                b = first + 1 + (ring - 1) * spokes + (spoke + 1) % spokes
                faces.append((a, a + spokes, b + spokes, b))
    mesh = bpy.data.meshes.new(name + "Chest")
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(name + "Chest", mesh)
    scene.collection.objects.link(obj)
    obj.parent = rig
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    spine = obj.vertex_groups.new(name="DEF-spine.003")
    half = (len(verts)) // 2
    for side, offset in (("L", 0), ("R", half)):
        group = obj.vertex_groups.new(name="DEF-breast." + side)
        for index in range(offset, offset + half):
            if groups[index] > 0.0:
                group.add([index], groups[index], "REPLACE")
            if groups[index] < 1.0:
                spine.add([index], 1.0 - groups[index], "REPLACE")
    bpy.context.view_layer.objects.active = rig
    bpy.context.view_layer.update()
    return rig


# ---------------------------------------------------------------- numbers
def _arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"root": None, "fps": "24,30,60", "blend": None, "name": None, "strength": 3.0}
    for key, value in zip(argv[::2], argv[1::2]):
        out[key.lstrip("-")] = value
    return out


def _report(scene, rig, frames):
    series = stretch_series(scene, rig, frames)
    heights = side_heights(scene, rig, [frames[0] + 0.1 * i for i in range(int(10 * (frames[-1] - frames[0])))])
    names = list(heights)
    times = [frames[0] + 0.1 * i for i in range(len(heights[names[0]]))]
    offsets = peak_offsets(peak_times(times, heights[names[0]]), peak_times(times, heights[names[1]]), largest=4)
    lag = side_lag(heights[names[0]], heights[names[1]], 0.1)
    return {"stretch_worst_pct": round(100.0 * max(s.worst for s in series), 1),
            "stretch_p99_pct": round(100.0 * max(s.p99 for s in series), 1),
            "move_cm": round(max(max(abs(v) for v in heights[n]) for n in names), 2),
            "side_lag_frames": round(lag, 2), "peak_offset_frames": [round(v, 2) for v in offsets[:6]],
            "edges": series[0].edges}


def main():
    args = _arguments()
    if args["root"]:
        sys.path.insert(0, args["root"])
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    import addon_utils
    addon_utils.enable("setup_wizard", default_set=True)
    from setup_wizard.kyoushvi import character
    strength = float(args["strength"])
    out = {}
    if args["blend"]:
        scene = bpy.context.scene
        rig = next(o for o in scene.objects if o.type == "ARMATURE" and chest_controls(o)
                   and (args["name"] is None or args["name"] in o.name))
        character.pick(bpy.context, rig)
        scene.ky_chest_bounce, scene.ky_chest_bounce_strength = True, strength
        fps = scene.render.fps / scene.render.fps_base
        scene.frame_start, scene.frame_end = 1, int(round(3.0 * fps))
        scene.ky_walk_style, scene.ky_walk_body = "HAPPY", "FEMALE"
        bpy.ops.kyoushvi.make_walk_cycle()
        out["walk"] = _report(scene, rig, list(range(scene.frame_start, scene.frame_end + 1)))
        print("Q13 %s" % json.dumps({"character": args["name"] or rig.name, "fps": fps, **out}))
        return
    for fps in (int(v) for v in args["fps"].split(",")):
        bpy.ops.wm.read_homefile(use_empty=True)
        rig = build_test_chest(fps)
        scene = bpy.context.scene
        character.pick(bpy.context, rig)
        scene.frame_start, scene.frame_end = 1, int(round(3.0 * fps))
        scene.ky_chest_bounce, scene.ky_chest_bounce_strength = True, strength
        scene.ky_walk_style, scene.ky_walk_body = "HAPPY", "FEMALE"
        bpy.ops.kyoushvi.make_walk_cycle()
        out[fps] = _report(scene, rig, list(range(scene.frame_start, scene.frame_end + 1)))
    print("Q13 %s" % json.dumps(out))


if __name__ == "__main__":
    main()
