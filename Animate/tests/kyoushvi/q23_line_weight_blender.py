# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-23 line weight on a synthetic character: the outline follows the shot camera and keeps its width in pixels.

Spec: docs/kyoushvi/specs/Q-23.md. Finding SETUP-11. The pixel width itself is measured on real renders in
q23_line_weight_harness_blender.py; this test checks the wiring without game assets: a geometry nodes outline with
WuWa's inputs (Camera, Screen Space Switch, the distance clamps, Outline Thickness) on the invariants harness's Hero.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q23_line_weight_blender.py

With the switch on and both clamps at M the hull is pushed out by a constant M, so its width in pixels is proportional
to M x lens / (distance to the face) x the frame's longer side. The checks compare that product across framings and
formats (the distance is measured here, from the camera to Hero's eye bones), not the add-on's own constants.
L6 checks the per-mesh line weight on 10 cm balls painted with a known vertex green: it is the green on the vertices
that make the outline as the camera sees it, times Outline Thickness, and the multiplier follows it.
"""
import os
import re
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q23_lines_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
SAME = 0.03   # relative: this test measures the face between the ORG eye bones, Animate between all its eye bones
#                (Rigify's eye controls sit a little in front), a few cm apart; the audit allows +-25 % (1.5-2.5 px)
INPUTS = (("Geometry", "NodeSocketGeometry"), ("Camera", "NodeSocketObject"), ("Screen Space Switch", "NodeSocketFloat"),
          ("Outline Thickness", "NodeSocketFloat"), ("Clamp Minimum Distance Mult?", "NodeSocketBool"),
          ("Minimum Distance Mult", "NodeSocketFloat"), ("Clamp Maximum Distance Mult?", "NodeSocketBool"),
          ("Maximum Distance Mult", "NodeSocketFloat"))
SETUP = {"Screen Space Switch": 0.0, "Outline Thickness": 0.2, "Clamp Minimum Distance Mult?": False,
         "Minimum Distance Mult": 0.0, "Clamp Maximum Distance Mult?": False, "Maximum Distance Mult": 100.0}


def outline_group():
    group = bpy.data.node_groups.new("Test Outlines", "GeometryNodeTree")
    for name, kind in INPUTS:
        group.interface.new_socket(name, in_out="INPUT", socket_type=kind)
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    inputs, outputs = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    group.links.new(inputs.outputs[0], outputs.inputs[0])
    return group


def main():
    invariants.enable_addon()
    import setup_wizard
    gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
               setup_wizard.__file__)
    from setup_wizard.kyoushvi import shorts_ready
    from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property
    ctx = invariants.open_file(invariants.base_file(WORK, 30, seeded=False))
    scene, hero = ctx.scene, ctx.hero
    body = bpy.data.objects["HeroBody"]
    modifier = body.modifiers.new("Outlines", "NODES")
    modifier.node_group = outline_group()
    ids = shorts_ready._input_ids(modifier)
    for name, value in SETUP.items():
        set_modifier_property(modifier, ids[name], value)
    eyes = [bone for bone in hero.pose.bones if re.fullmatch(r"ORG-eye\.[LR]", bone.name)]
    gate.check("S1 Hero has eye bones to measure the face distance from", len(eyes) == 2, [b.name for b in eyes])

    def read(name):
        return get_modifier_property(modifier, ids[name])

    def width(longer):
        """Proportional to the line's width in pixels (see the module docstring)."""
        bpy.context.view_layer.update()
        camera = scene.camera
        face = sum((hero.matrix_world @ bone.head for bone in eyes), Vector()) / len(eyes)
        depth = -(camera.matrix_world.inverted() @ face).z
        return read("Maximum Distance Mult") * camera.data.lens / depth * longer

    scene.ky_shot_format, scene.ky_shot_framing = "9:16", "FULL"
    ok, text = invariants.press("kyoushvi.make_shot_ready")
    gate.check("L1 Make Shot Ready points the outline at the shot camera", ok and read("Camera") == scene.camera, text)
    gate.check("L1 and gives it a fixed distance multiplier: switch on, both clamps on at one value",
               read("Screen Space Switch") == 1.0 and read("Clamp Minimum Distance Mult?") is True
               and read("Clamp Maximum Distance Mult?") is True
               and abs(read("Minimum Distance Mult") - read("Maximum Distance Mult")) < 1e-6,
               [read(name) for name in SETUP])
    gate.check("L1 the outline's own thickness is left alone", abs(read("Outline Thickness") - 0.2) < 1e-7)
    gate.check("L1 the note says so", "line weight" in text.lower(), text)
    full = width(1920)
    for framing in ("HALF", "FACE"):
        scene.ky_shot_framing = framing
        other = width(1920)
        gate.check("L2 %s: the same line width in pixels as Full Body" % framing, abs(other - full) <= SAME * full,
                   "Full %.6g, %s %.6g (lens %.0f mm)" % (full, framing, other, scene.camera.data.lens))
    scene.ky_shot_format = "1:1"
    square = width(1080)
    gate.check("L3 1:1 (1080 px instead of 1920): the same width in pixels", abs(square - full) <= SAME * full,
               "%.6g" % square)
    scene.ky_shot_format = "9:16"
    scene.ky_shot_move = "PUSH_IN"
    gate.check("L3 a push-in: the width at the shot's current frame is the same too",
               abs(width(1920) - full) <= SAME * full, "%.6g" % width(1920))
    scene.ky_shot_move = "AUTO"

    scene.ky_shot_even_lines = False
    gate.check("L4 Even Line Weight off puts the outline's switch and clamps back exactly",
               all(read(name) == value if isinstance(value, bool) else abs(read(name) - value) < 1e-6
                   for name, value in SETUP.items()), [read(name) for name in SETUP])
    scene.ky_shot_even_lines = True
    set_modifier_property(modifier, ids["Maximum Distance Mult"], 3.5)
    ok, text = invariants.press("kyoushvi.make_shot_ready")
    gate.check("L5 a multiplier changed by hand after Make Shot Ready is the user's: left as it is",
               abs(read("Maximum Distance Mult") - 3.5) < 1e-6 and "kept" in text, text)
    scene.ky_shot_even_lines = False
    gate.check("L5 and Even Line Weight off leaves it too", abs(read("Maximum Distance Mult") - 3.5) < 1e-6)
    weight_checks(scene)


WEIGHT_INPUTS = (("Geometry", "NodeSocketGeometry"), ("Vertex Colors", "NodeSocketColor"),
                 ("Use Vertex Colors?", "NodeSocketBool"), ("Camera", "NodeSocketObject"),
                 ("Outline Thickness", "NodeSocketFloat"))
SIDE, INSIDE = 0.8, 0.2   # vertex green on the ball's outline as a front camera sees it, and everywhere else


def ball(name, material, green_of):
    """A 10 cm ball (the face) with one material and a float corner colour 'Col' whose green is green_of(co)."""
    import bmesh
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=0.1)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(bpy.data.materials.new(material))
    colours = mesh.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    for loop in mesh.loops:
        colours.data[loop.index].color = (1.0, green_of(mesh.vertices[loop.vertex_index].co), 1.0, 1.0)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (4.0, 0.0, 1.5)
    bpy.context.view_layer.update()   # a new object's matrix_world follows its location only after an update
    group = bpy.data.node_groups.new(name + " Outlines", "GeometryNodeTree")
    for socket, kind in WEIGHT_INPUTS:
        group.interface.new_socket(socket, in_out="INPUT", socket_type=kind)
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    group.links.new(group.nodes.new("NodeGroupInput").outputs[0], group.nodes.new("NodeGroupOutput").inputs[0])
    modifier = obj.modifiers.new("Outlines", "NODES")
    modifier.node_group = group
    from setup_wizard.kyoushvi import shorts_ready
    from setup_wizard.utils.modifier_utils import set_modifier_property
    ids = shorts_ready._input_ids(modifier)
    set_modifier_property(modifier, ids["Vertex Colors"] + "_use_attribute", True)
    set_modifier_property(modifier, ids["Vertex Colors"] + "_attribute_name", "Col")
    set_modifier_property(modifier, ids["Use Vertex Colors?"], True)
    set_modifier_property(modifier, ids["Outline Thickness"], 0.2)
    return obj, modifier, ids


def camera_at(location, rotation):
    camera = bpy.data.objects.new("Q23Cam", bpy.data.cameras.new("Q23Cam"))
    bpy.context.scene.collection.objects.link(camera)
    camera.location, camera.rotation_euler, camera.data.lens = location, rotation, 85.0
    return camera


def weight_checks(scene):
    """L6: the mesh's own line weight on the cheek (vertex green x thickness on the vertices that make the cheek's
    outline as the camera sees it), and the multiplier that follows from it."""
    import math
    from setup_wizard.kyoushvi import shorts_ready
    from setup_wizard.utils.modifier_utils import set_modifier_property
    front = camera_at((4.0, -1.0, 1.5), (math.pi / 2, 0.0, 0.0))     # looks along +Y at the ball
    side = camera_at((5.0, 0.0, 1.5), (math.pi / 2, 0.0, math.pi / 2))   # looks along -X
    bpy.context.view_layer.update()
    plain, plain_mod, plain_ids = ball("Q23Plain", "Q23 Face", lambda co: 0.35)
    weight = shorts_ready.line_weight(plain, plain_mod, plain_ids, front)
    gate.check("L6 one green on the face: the weight is green x thickness (0.35 x 0.2)",
               weight is not None and abs(weight - 0.07) < 1e-4, weight)
    set_modifier_property(plain_mod, plain_ids["Outline Thickness"], 0.4)
    thicker = shorts_ready.line_weight(plain, plain_mod, plain_ids, front)
    point = plain.matrix_world.translation
    gate.check("L6 twice the thickness: half the multiplier, so the same line",
               thicker and abs(shorts_ready.line_multiplier(front, "9:16", point, thicker)
                               / shorts_ready.line_multiplier(front, "9:16", point, weight) - 0.5) < 1e-3,
               (weight, thicker))
    set_modifier_property(plain_mod, plain_ids["Outline Thickness"], 0.2)

    sides, sides_mod, sides_ids = ball("Q23Sides", "Q23 Face", lambda co: SIDE if abs(co.y) <= 0.02 else INSIDE)
    seen_front = shorts_ready.line_weight(sides, sides_mod, sides_ids, front)
    gate.check("L6 a front camera reads the green on the ball's outline (%.1f), not the inside (%.1f)" % (SIDE, INSIDE),
               seen_front is not None and abs(seen_front - SIDE * 0.2) < 1e-4, seen_front)
    seen_side = shorts_ready.line_weight(sides, sides_mod, sides_ids, side)
    gate.check("L6 from the side the outline is other vertices: the inside green there",
               seen_side is not None and abs(seen_side - INSIDE * 0.2) < 1e-4, seen_side)

    set_modifier_property(sides_mod, sides_ids["Use Vertex Colors?"], False)
    gate.check("L6 vertex colours off: no weight read (the fallback is used)",
               shorts_ready.line_weight(sides, sides_mod, sides_ids, front) is None)
    body, body_mod, body_ids = ball("Q23Body", "Q23 Body", lambda co: 0.35)
    gate.check("L6 no face material: no weight read", shorts_ready.line_weight(body, body_mod, body_ids, front) is None)


main()
gate.finish()
