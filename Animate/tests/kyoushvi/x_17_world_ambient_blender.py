# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-17: Goo Engine's 'Ambient Lighting' from the world, in Blender 5.2 (PLAN-SHADER S2). Spec: docs/kyoushvi/specs/X-17.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_17_world_ambient_blender.py
"""
import sys
from pathlib import Path

import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from setup_wizard.kyoushvi import goo_standins, world_ambient  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - %s" % (detail,) if detail else ""), flush=True)
    if not ok:
        FAILED.append(name)


def world_with(build):
    world = bpy.data.worlds.new("x17")
    nt = world.node_tree
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    build(nt, bg)
    bpy.context.scene.world = world
    return world


scene = bpy.context.scene
try:
    scene.render.engine = "BLENDER_EEVEE"
except TypeError as error:
    print("engines:", error)
    raise

# 1. a flat world: c0 is its colour, c1 nothing
world_with(lambda nt, bg: bg.inputs["Color"].__setattr__("default_value", (0.2, 0.4, 0.6, 1)))
sh = world_ambient.coefficients(scene)
check("A1 flat world: c0 is the world colour", all(abs(sh[0][i] - v) < 0.01 for i, v in enumerate((0.2, 0.4, 0.6))),
      sh[0])
check("A2 flat world: no direction term", max(abs(x) for row in sh[1:] for x in row) < 0.01, sh[1:])


# 2. bright above, dark below: c1.z positive, the sphere probe and the formula agree
def gradient(nt, bg):
    bg.inputs["Color"].default_value = (1, 1, 1, 1)
    geo = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = -1.0
    nt.links.new(geo.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Value"])
    nt.links.new(ramp.outputs[0], bg.inputs["Strength"])


world_with(gradient)
sh = world_ambient.coefficients(scene)
check("B1 gradient world: light from above (c1.z > 0)", all(sh[3][i] > 0.05 for i in range(3)), sh)
check("B2 gradient world: no sideways term", max(abs(sh[1][i]) + abs(sh[2][i]) for i in range(3)) < 0.02, sh)
calls = []
real = world_ambient.measure
world_ambient.measure = lambda s: calls.append(1) or real(s)
world_ambient.coefficients(scene)
check("B3 the same world is not measured again", calls == [], calls)


# 3. a small very bright spot (EEVEE makes it a sun): it stays out of the ambient, as in Goo
def sun_spot(nt, bg):
    bg.inputs["Color"].default_value = (0.1, 0.1, 0.1, 1)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (0.0, 0.0, 1.0)
    step = nt.nodes.new("ShaderNodeMath")
    step.operation = "GREATER_THAN"
    step.inputs[1].default_value = 0.995
    scale = nt.nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY_ADD"
    scale.inputs[1].default_value = 5000.0
    scale.inputs[2].default_value = 1.0
    nt.links.new(coord.outputs["Generated"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], step.inputs[0])
    nt.links.new(step.outputs[0], scale.inputs[0])
    nt.links.new(scale.outputs[0], bg.inputs["Strength"])


world = world_with(sun_spot)
world.sun_threshold = 10.0
sh = world_ambient.coefficients(scene)
check("C1 a sun above the threshold stays out of c0 (as Goo's ambient)", max(sh[0]) < 0.2, sh)

# 4. the stand-in group carries the world's numbers
world_with(lambda nt, bg: bg.inputs["Color"].__setattr__("default_value", (0.3, 0.3, 0.3, 1)))
group = goo_standins.shader_info_group()
goo_standins.update_ambient(scene)
check("D1 stand-in version 4", group.get(goo_standins.VERSION_KEY) == 4, group.get(goo_standins.VERSION_KEY))
c0 = next((n for n in group.nodes if n.get(goo_standins.AMBIENT_ROLE) == "ambient_c0"), None)
check("D2 stand-in c0 is the world's", c0 is not None and abs(c0.outputs[0].default_value[0] - 0.3) < 0.01,
      c0 and tuple(c0.outputs[0].default_value))

print("X-17 %s: %d failed" % ("FAILED" if FAILED else "PASSED", len(FAILED)), flush=True)
sys.exit(1 if FAILED else 0)
