# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-24 (Kyoushvi, 19 Nov 2026): "rambutnya terlalu liar" and "ada rambut yang tembus ke dada".

- The hair has its own Feel (default Calm), the clothes keep theirs: one Make Spring bakes each with its own.
- Calm moves less than Hair and settles sooner.
- The chest's real surface keeps the hair out (a breast bone's capsule is only as wide as the bone).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b24_hair_calm_blender.py
"""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import animate_sections, results, sway_spring  # noqa: E402

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

# ---------------------------------------------------------------- a character: spine, head, a bust, hair, a skirt
rig = bpy.data.objects.new("Calm", bpy.data.armatures.new("Calm"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
chain = [("DEF-spine.001", (0, 0, 0.95), (0, 0, 1.10)), ("DEF-spine.002", (0, 0, 1.10), (0, 0, 1.22)),
         ("DEF-spine.003", (0, 0, 1.22), (0, 0, 1.40)), ("DEF-spine.006", (0, 0, 1.45), (0, 0, 1.65))]
previous = None
for name, head, tail in chain:
    bone = edit.new(name)
    bone.head, bone.tail, bone.parent = head, tail, previous
    previous = bone
holder = edit.new("head_holder")      # the strand hangs from a still bone: the chest moves into it
holder.head, holder.tail = (0, -0.20, 1.42), (0, -0.20, 1.45)
previous = holder
for index in range(4):              # a lock of hair hanging in front of the chest, 3 cm bones
    bone = edit.new("Bn_binfa_l_A%02d" % (index + 1))
    bone.head = (0, -0.20, 1.42 - 0.03 * index)
    bone.tail = (0, -0.20, 1.39 - 0.03 * index)
    bone.parent = previous
    previous = bone
skirt = edit.new("Bn_qunbai_a01")
skirt.head, skirt.tail, skirt.parent = (0.12, 0, 0.95), (0.12, 0, 0.80), edit["DEF-spine.001"]
bpy.ops.object.mode_set(mode="OBJECT")
hair_collection = rig.data.collections.new("Hair")
clothes_collection = rig.data.collections.new("Clothes")
for bone in rig.data.bones:
    if bone.name.startswith("Bn_binfa"):
        hair_collection.assign(bone)
clothes_collection.assign(rig.data.bones["Bn_qunbai_a01"])

# the bust: a sphere in front of the chest bone, weighted to it (its bone is far thinner than it)
mesh = bpy.data.meshes.new("Bust")
shape = bmesh.new()
bmesh.ops.create_uvsphere(shape, u_segments=24, v_segments=12, radius=0.11,
                          matrix=Matrix.Translation((0.0, -0.06, 1.30)))
shape.to_mesh(mesh)
shape.free()
bust = bpy.data.objects.new("Bust", mesh)
scene.collection.objects.link(bust)
bust.parent = rig
bust.modifiers.new("Armature", "ARMATURE").object = rig
bust.vertex_groups.new(name="DEF-spine.003").add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
bpy.context.view_layer.update()

# the chest bends forward into the hair and back
chest = rig.pose.bones["DEF-spine.001"]
chest.rotation_mode = "XYZ"
for frame, angle in ((1, 0.0), (6, 0.35), (12, 0.0), (40, 0.0)):
    chest.rotation_euler = (angle, 0.0, 0.0)
    chest.keyframe_insert("rotation_euler", frame=frame)
scene.frame_start, scene.frame_end = 1, 40


def deepest():
    """How far the strand's tips and middles go inside the bust (metres; 0 = never)."""
    worst = 0.0
    for frame in range(1, 41):
        scene.frame_set(frame)
        centre = rig.matrix_world @ (rig.pose.bones["DEF-spine.003"].matrix @ (
            rig.data.bones["DEF-spine.003"].matrix_local.inverted() @ Vector((0.0, -0.06, 1.30))))
        for bone in rig.pose.bones:
            if bone.name.startswith("Bn_binfa"):
                for point in (bone.tail, (bone.head + bone.tail) / 2):
                    worst = max(worst, 0.11 - ((rig.matrix_world @ point) - centre).length)
    return worst


check("the chest's real surface is found (a shell, not only the thin bone capsules)",
      sway_spring.torso_shell(scene, rig, {"Bn_binfa_l_A01"}) is not None)
real_shell = sway_spring.torso_shell
sway_spring.torso_shell = lambda *_args: None   # as before B-24: only the capsules around the bones
limit_share = sway_spring.LIMIT_SHARE
sway_spring.LIMIT_SHARE = 0.0                    # and as before W-08: no limit distance
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, *sway_spring.PRESETS["SOFT"], collide=True)
capsules_only = deepest()
sway_spring.LIMIT_SHARE = limit_share
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, *sway_spring.PRESETS["SOFT"], collide=True)
capsules_limited = deepest()
check("W-08: the limit distance alone keeps the hair out of the bust too (under 1 cm, capsules only)",
      capsules_limited < 0.01, "%.1f mm" % (capsules_limited * 1000))
sway_spring.torso_shell = real_shell
sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, *sway_spring.PRESETS["SOFT"], collide=True)
with_shell = deepest()
check("the chest bends 20 degrees into the hair: with only capsules the hair sinks deep into the bust, with the "
      "chest's surface it stays out (under 1 cm in this violent bend; the capsules-only bake without the W-08 limit)",
      capsules_only > 0.03 and with_shell < 0.01, "capsules %.1f mm, surface %.1f mm" % (capsules_only * 1000, with_shell * 1000))


# Kyoushvi: "rambut masih agak sedikit jittery". The chest sways gently and touches the hanging lock again and
# again (as Elyms' side hair on her dance): the lock must sway smoothly, without shaking from frame to frame.
saved_action = rig.animation_data.action.copy()
for curve in [c for c in __import__("setup_wizard.kyoushvi.anim_utils", fromlist=["x"]).action_fcurves(rig)
              if c.data_path == 'pose.bones["DEF-spine.001"].rotation_euler']:
    curve.keyframe_points.clear()
for frame in range(1, 61, 6):
    chest.rotation_euler = (0.22 if (frame // 6) % 2 else 0.0, 0.0, 0.0)
    chest.keyframe_insert("rotation_euler", frame=frame)
scene.frame_end = 60


def fast_share(preset):
    """RMS of the 2nd difference of the lock's deviation from its no-spring path over RMS of its 1st difference:
    0.77 for a smooth sway of 8 frames, 1.41 for a shake every 4 frames, 2.0 for one every frame."""
    def tips():
        out = []
        for frame in range(1, 61):
            scene.frame_set(frame)
            out.append([(rig.matrix_world @ rig.pose.bones["Bn_binfa_l_A%02d" % i].tail).copy() for i in (3, 4)])
        return out
    sway_spring.clear_spring(rig, "HAIR")
    rigid_tips = tips()
    sway_spring.bake_spring(rig, scene, "HAIR", 1, 60, *sway_spring.PRESETS[preset], collide=True)
    moved = tips()
    worst = 0.0
    for i in range(2):
        d = [m[i] - r[i] for m, r in zip(moved, rigid_tips)]
        d1 = [(d[t + 1] - d[t]).length_squared for t in range(len(d) - 1)]
        d2 = [(d[t + 1] - 2 * d[t] + d[t - 1]).length_squared for t in range(1, len(d) - 1)]
        worst = max(worst, math.sqrt(sum(d2) / max(sum(d1), 1e-12)))
    return round(worst, 2)


shaking = {preset: fast_share(preset) for preset in ("CALM", "SOFT")}
# Elyms' bust is two curves and her side lock hangs over the edge of one: there the outermost surface seen from
# inside the chest jumps between a breast and the gap next to it. Same sway, a second bust like that.
bust.hide_viewport = bust.hide_render = True
bust.modifiers["Armature"].show_viewport = False
bust.vertex_groups.clear()
pair = bpy.data.meshes.new("Pair")
shape = bmesh.new()
for x in (-0.075, 0.075):
    bmesh.ops.create_uvsphere(shape, u_segments=24, v_segments=12, radius=0.075,
                              matrix=Matrix.Translation((x, -0.075, 1.30)))
shape.to_mesh(pair)
shape.free()
breasts = bpy.data.objects.new("Pair", pair)
scene.collection.objects.link(breasts)
breasts.parent = rig
breasts.modifiers.new("Armature", "ARMATURE").object = rig
breasts.vertex_groups.new(name="DEF-spine.003").add(list(range(len(pair.vertices))), 1.0, "REPLACE")
holder_bone = rig.data.bones["head_holder"]
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for index in range(4):   # the lock over the inner edge of the left breast, just in front of it
    bone = rig.data.edit_bones["Bn_binfa_l_A%02d" % (index + 1)]
    shift = Vector((0.02, 0.04, 0.0))
    bone.head, bone.tail = bone.head + shift, bone.tail + shift
bpy.ops.object.mode_set(mode="OBJECT")
edge = {preset: fast_share(preset) for preset in ("CALM", "SOFT")}
check("a lock the chest keeps touching sways smoothly, without frame-to-frame shaking (fast share under 1.0; "
      "round bust, two-curve bust)",
      all(value < 1.0 for value in list(shaking.values()) + list(edge.values())), (shaking, edge))
rig.animation_data.action = saved_action
scene.frame_end = 40

# ---------------------------------------------------------------- Calm, and a Feel per part
check("there is a Calm preset, and the hair's Feel starts on it",
      "CALM" in sway_spring.PRESETS and scene.ky_spring_preset_hair == "CALM"
      and bpy.types.Scene.bl_rna.properties["ky_spring_preset_hair"].default == "CALM")


def strand_tip_path():
    out = []
    for frame in range(1, 41):
        scene.frame_set(frame)
        out.append((rig.matrix_world @ rig.pose.bones["Bn_binfa_l_A04"].tail).copy())
    return out


root = rig.pose.bones["head_holder"]   # the head (the strand's root) jerks sideways and stops
for frame, x in ((1, 0.0), (6, 0.02), (12, 0.0), (40, 0.0)):   # about the speed of the head in a dance
    root.location = (x, 0.0, 0.0)
    root.keyframe_insert("location", frame=frame)
sway_spring.clear_spring(rig, "HAIR")
rigid = strand_tip_path()
swing = {}
for preset in ("HAIR", "CALM"):
    sway_spring.bake_spring(rig, scene, "HAIR", 1, 40, *sway_spring.PRESETS[preset], collide=False)
    moved = strand_tip_path()
    swing[preset] = (max((a - b).length for a, b in zip(moved, rigid)),
                     max((a - b).length for a, b in zip(moved[24:], rigid[24:])))
check("Calm swings less than Hair and has settled 0.4 s after the body stops",
      swing["CALM"][0] < swing["HAIR"][0] * 0.7 and swing["CALM"][1] < 0.005,
      {k: tuple(round(v * 1000, 1) for v in vs) for k, vs in swing.items()})

scene.ky_character = rig
scene.ky_motion_target = "BOTH"
scene.ky_spring_preset_hair, scene.ky_spring_preset = "CALM", "SOFT"
result = bpy.ops.kyoushvi.bake_spring()
parts = results.spring_parts(rig)
check("one Make Spring bakes the hair with the hair's Feel and the skirt with the clothes' Feel",
      result == {"FINISHED"} and parts["HAIR"]["settings"]["preset"] == "CALM"
      and parts["CLOTHES"]["settings"]["preset"] == "SOFT", parts)
check("nothing to update right after", not results.changed(scene, rig, results.SPRING))
scene.ky_spring_preset_hair = "STIFF"
check("changing the hair's Feel asks to Update", results.changed(scene, rig, results.SPRING))
scene.ky_spring_preset_hair = "CALM"


class FakeLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"props": [], "labels": []}

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, *_args, **_kwargs):
        return SimpleNamespace()

    def panel(self, *_args, **_kwargs):
        return FakeLayout(self.log), FakeLayout(self.log)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


def drawn(target):
    scene.ky_motion_target = target
    layout = FakeLayout()
    animate_sections.draw_hair(layout, bpy.context)
    return [p for p in layout.log["props"] if p.startswith("ky_spring_preset")], layout.log["labels"]


both, only_hair, only_clothes = drawn("BOTH"), drawn("HAIR"), drawn("CLOTHES")
# U-02 B3: Feel sits on one row before More, with the other part's Feel inside More (both exposed, no duplicate).
check("the panel exposes both Hair feel and Cloth feel (one row before More, the other in More; B3 / B-24)",
      set(both[0]) == {"ky_spring_preset_hair", "ky_spring_preset"}
      and only_hair[0][0] == "ky_spring_preset_hair"
      and only_clothes[0][0] == "ky_spring_preset"
      and "Feel:" in both[1] and "Cloth feel" in both[1],
      (both, only_hair, only_clothes))

failed = [name for name, ok in RESULTS if not ok]
print("B-24 hair calm: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
