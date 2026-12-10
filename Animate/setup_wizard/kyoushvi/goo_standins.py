# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Stand-ins for the Goo Engine nodes in AKE's shader groups (X-13, Kyoushvi 4 Dec 2026, "Ya, buat ulang").

AKE (and NoTables, built on it) reads Goo Engine's 'Shader Info' (Cast Shadows, Ambient Lighting) and, inside
'DepthRim', 'Screenspace Info' (Scene Depth). Blender 5.2 does not know these nodes: a link from one is ignored and
the socket it feeds keeps its own default, so AKE got cast shadows of 100000 / 0.5 / (0, 0, 0), a white ambient and
no depth rim. sync() moves those links to two small groups made of Blender's own nodes:

- 'AKE Shader Info (Blender)': Cast Shadows 1 (nothing casts a shadow; AKE shades itself from the Light empty) and
  Ambient Lighting AMBIENT (one grey to tune, in one place). Since X-15, on a mesh whose character has a shadow
  Sun (NoTables' Cast shadows, cast_shadow.py), Cast Shadows is that Sun's shadow in EEVEE, as in Goo Engine.
- 'AKE Depth Rim (Blender)': the rim near the silhouette from the camera-space normal (as X-12), as wide as
  Rim_width_X / Rim_width_Y, at Goo's full value (4) on the edge.

The Goo nodes stay in the groups, unlinked, and each stand-in keeps the links it took. When Goo Engine knows the
nodes again, sync() puts the links back and removes the stand-in. Spec: docs/kyoushvi/specs/X-13.md.
"""
import json
import math

import bpy

SHADER_INFO = "AKE Shader Info (Blender)"
DEPTH_RIM = "AKE Depth Rim (Blender)"
AMBIENT = (0.5, 0.5, 0.5, 1.0)       # the socket default only; since X-17 the world's light (world_ambient.py)
RIM_EDGE = (0.9, 0.99)               # camera-space normal reach where the rim starts and is full (as X-12)
RIM_FULL = 4.0                       # DepthRim on a silhouette in Goo: a big depth step, mapped 0..5 -> 0..8, / 2
FLAG = "ky_goo_standin"              # on our groups: which stand-in they are
HELPER = "ky_goo_helper"             # on a node added only for a stand-in: that stand-in's name
AMBIENT_ROLE = "ky_ambient_role"     # on a node of our Shader Info group: which ambient number it holds (X-17)
RECORD = "ky_goo_links"              # on a stand-in node: {"goo": [Goo node names], "links": [[from, out, to, in]]}
VERSION_KEY = "ky_goo_version"       # on our 'Shader Info' group: which build it is (1 = X-13, no key)
VERSION = 4                          # X-17: Ambient Lighting from the world (3 = X-15 Cast Shadows Sun)
CAST_FLAG = "ky_cast_shadows"        # on a mesh: its Cast Shadows come from its character's shadow Sun (X-15)
SUN_ENERGY = 10.0                    # the shadow Sun's strength: the world's light is small beside it
SHADOW_FADE = (0.02, 0.1)            # N.L where the cast shadow fades in (below: AKE's own dark side)
MARKER = 4.0                         # an Emission added before Shader to RGB: EEVEE gives >= 4, Cycles about 0.5
DIFFUSE_PER_ENERGY = 1.0 / math.pi   # EEVEE: a white Diffuse under a Sun of strength E at N.L gives E.N.L / pi
_INFO_OUTPUTS = ("Cast Shadows", "Ambient Lighting")


def is_goo_known(node):
    """True in Goo Engine, where 'Shader Info' and 'Screenspace Info' are real nodes."""
    return node.bl_idname != "NodeUndefined"


def _ours(kind):
    group = next((g for g in bpy.data.node_groups if g.get(FLAG) == kind and g.library is None), None)
    if group is not None:
        return group, False
    group = bpy.data.node_groups.new(kind, "ShaderNodeTree")
    group[FLAG] = kind
    return group, True


def _node(tree, kind, x, y, **settings):
    made = tree.nodes.new(kind)
    made.location = (x, y)
    for key, value in settings.items():
        setattr(made, key, value)
    return made


def shader_info_group():
    """The 'Shader Info' stand-in. A version 1 group (X-13: Cast Shadows a constant 1) is rebuilt in place, so the
    nodes that use it keep their links."""
    group, new = _ours(SHADER_INFO)
    if not new and group.get(VERSION_KEY) == VERSION:
        return group
    for node in list(group.nodes):
        group.nodes.remove(node)
    face = group.interface
    for name, kind, value in (("Cast Shadows", "NodeSocketFloat", 1.0),
                              ("Ambient Lighting", "NodeSocketColor", AMBIENT)):
        item = next((i for i in face.items_tree if i.item_type == "SOCKET" and i.in_out == "OUTPUT"
                     and i.name == name), None)
        if item is None:
            item = face.new_socket(name, in_out="OUTPUT", socket_type=kind)
        item.default_value = value
    out = _node(group, "NodeGroupOutput", 900, 0)
    group.links.new(_cast_shadows(group), out.inputs["Cast Shadows"])
    group.links.new(_ambient(group), out.inputs["Ambient Lighting"])
    group[VERSION_KEY] = VERSION
    return group


def _ambient(group):
    """X-17: max(c0 + c1 . N, 0) per channel, N the world-space normal; the numbers come from update_ambient."""
    geometry = _node(group, "ShaderNodeNewGeometry", -200, -300)
    dots = []
    for i, channel in enumerate("rgb"):
        dot = _node(group, "ShaderNodeVectorMath", 100, -250 - 150 * i, operation="DOT_PRODUCT",
                    label="Ambient c1 " + channel.upper())
        dot[AMBIENT_ROLE] = "ambient_" + channel
        group.links.new(geometry.outputs["Normal"], dot.inputs[0])
        dots.append(dot)
    combine = _node(group, "ShaderNodeCombineColor", 300, -350)
    for dot, socket in zip(dots, ("Red", "Green", "Blue")):
        group.links.new(dot.outputs["Value"], combine.inputs[socket])
    c0 = _node(group, "ShaderNodeRGB", 300, -600, label="Ambient c0")
    c0[AMBIENT_ROLE] = "ambient_c0"
    c0.outputs[0].default_value = AMBIENT
    add = _node(group, "ShaderNodeVectorMath", 500, -400, operation="ADD")
    group.links.new(combine.outputs[0], add.inputs[0])
    group.links.new(c0.outputs[0], add.inputs[1])
    floor = _node(group, "ShaderNodeVectorMath", 700, -400, operation="MAXIMUM", label="Ambient Lighting")
    floor.inputs[1].default_value = (0.0, 0.0, 0.0)
    group.links.new(add.outputs[0], floor.inputs[0])
    return floor.outputs[0]


def in_use():
    """True when this file has the 'Shader Info' stand-in group (a Goo node is stood in for)."""
    return any(g.get(FLAG) == SHADER_INFO and g.library is None and g.users for g in bpy.data.node_groups)


def update_ambient(scene):
    """Put the scene world's ambient numbers (world_ambient.coefficients) in the stand-in. Returns them."""
    from . import world_ambient
    sh = world_ambient.coefficients(scene)
    group = shader_info_group()
    for node in group.nodes:
        role = node.get(AMBIENT_ROLE, "")
        if role == "ambient_c0":
            node.outputs[0].default_value = tuple(sh[0]) + (1.0,)
        elif role.startswith("ambient_") and role[-1] in "rgb":
            i = "rgb".index(role[-1])
            node.inputs[1].default_value = (sh[1][i], sh[2][i], sh[3][i])
    return sh


def _cast_shadows(group):
    """X-15: on a mesh with `CAST_FLAG`, 0 where the character's shadow Sun (cast_shadow.py, strength SUN_ENERGY,
    lighting only that character) is blocked and 1 where it gets through; 1 everywhere else. Shader to RGB of a white
    Diffuse plus an Emission of MARKER gives MARKER + E.N.L.visible / pi in EEVEE (+ the world, small beside E);
    visible = (that - MARKER) / (E.N.L / pi),
    with N.L from the LightDirection attribute (as X-12). Where N.L nears 0 (AKE's own dark side) it fades to 1.
    Cycles has no Shader to RGB (it gives about 0.5 whatever goes in, measured 5 Dec 2026), below MARKER / 2: then
    1, as X-13. Returns the output socket."""
    links = group.links
    gate = _node(group, "ShaderNodeAttribute", -1200, 400, attribute_type="OBJECT", attribute_name=CAST_FLAG)
    diffuse = _node(group, "ShaderNodeBsdfDiffuse", -1200, 200)
    diffuse.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    marker = _node(group, "ShaderNodeEmission", -1200, 0, label="Marker")
    marker.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    marker.inputs["Strength"].default_value = MARKER
    both = _node(group, "ShaderNodeAddShader", -1000, 100)
    links.new(diffuse.outputs[0], both.inputs[0])
    links.new(marker.outputs[0], both.inputs[1])
    to_rgb = _node(group, "ShaderNodeShaderToRGB", -850, 100)
    links.new(both.outputs[0], to_rgb.inputs[0])
    total = _node(group, "ShaderNodeRGBToBW", -700, 100)
    links.new(to_rgb.outputs["Color"], total.inputs[0])
    sun_part = _node(group, "ShaderNodeMath", -550, 100, operation="SUBTRACT")
    links.new(total.outputs[0], sun_part.inputs[0])
    sun_part.inputs[1].default_value = MARKER

    geometry = _node(group, "ShaderNodeNewGeometry", -1200, -250)
    light = _node(group, "ShaderNodeAttribute", -1200, -500, attribute_type="GEOMETRY",
                  attribute_name="LightDirection")
    toward = _node(group, "ShaderNodeVectorMath", -1000, -450, operation="NORMALIZE")
    links.new(light.outputs["Vector"], toward.inputs[0])
    facing = _node(group, "ShaderNodeVectorMath", -850, -350, operation="DOT_PRODUCT")
    links.new(geometry.outputs["Normal"], facing.inputs[0])
    links.new(toward.outputs["Vector"], facing.inputs[1])
    least = _node(group, "ShaderNodeMath", -700, -300, operation="MAXIMUM")
    links.new(facing.outputs["Value"], least.inputs[0])
    least.inputs[1].default_value = SHADOW_FADE[0]
    full = _node(group, "ShaderNodeMath", -550, -300, operation="MULTIPLY")
    links.new(least.outputs["Value"], full.inputs[0])
    full.inputs[1].default_value = SUN_ENERGY * DIFFUSE_PER_ENERGY
    visible = _node(group, "ShaderNodeMath", -350, 0, operation="DIVIDE", use_clamp=True)
    links.new(sun_part.outputs["Value"], visible.inputs[0])
    links.new(full.outputs["Value"], visible.inputs[1])
    fade = _node(group, "ShaderNodeMapRange", -550, -550, interpolation_type="SMOOTHSTEP")
    links.new(facing.outputs["Value"], fade.inputs["Value"])
    fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = SHADOW_FADE
    lit_side = _mix(group, -150, -100, fade.outputs["Result"], visible.outputs["Value"])

    shader_to_rgb_ran = _node(group, "ShaderNodeMath", -550, 300, operation="GREATER_THAN")
    links.new(total.outputs[0], shader_to_rgb_ran.inputs[0])
    shader_to_rgb_ran.inputs[1].default_value = MARKER / 2.0
    use = _node(group, "ShaderNodeMath", -350, 350, operation="MULTIPLY", use_clamp=True)
    links.new(gate.outputs["Fac"], use.inputs[0])
    links.new(shader_to_rgb_ran.outputs["Value"], use.inputs[1])
    return _mix(group, 100, 200, use.outputs["Value"], lit_side, label="Cast Shadows")


def _mix(group, x, y, factor, value, label=""):
    """1 where `factor` is 0, `value` where it is 1. Returns the output socket."""
    mix = _node(group, "ShaderNodeMix", x, y, data_type="FLOAT", label=label)
    group.links.new(factor, next(s for s in mix.inputs if s.identifier == "Factor_Float"))
    next(s for s in mix.inputs if s.identifier == "A_Float").default_value = 1.0
    group.links.new(value, next(s for s in mix.inputs if s.identifier == "B_Float"))
    return next(s for s in mix.outputs if s.identifier == "Result_Float")


def depth_rim_group():
    group, new = _ours(DEPTH_RIM)
    if not new:
        return group
    face = group.interface
    face.new_socket("DepthRim", in_out="OUTPUT", socket_type="NodeSocketFloat")
    for name in ("Rim_width_X", "Rim_width_Y"):
        face.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat").default_value = 0.5
    links = group.links
    gin, gout = _node(group, "NodeGroupInput", -900, -200), _node(group, "NodeGroupOutput", 500, 0)
    geometry = _node(group, "ShaderNodeNewGeometry", -900, 100)
    camera = _node(group, "ShaderNodeVectorTransform", -700, 100, vector_type="NORMAL", convert_from="WORLD",
                   convert_to="CAMERA")
    links.new(geometry.outputs["Normal"], camera.inputs["Vector"])
    split = _node(group, "ShaderNodeSeparateXYZ", -500, 100)
    links.new(camera.outputs["Vector"], split.inputs["Vector"])
    side = _node(group, "ShaderNodeCombineXYZ", -100, 50)
    for row, (axis, width) in enumerate((("X", "Rim_width_X"), ("Y", "Rim_width_Y"))):
        scaled = _node(group, "ShaderNodeMath", -300, 150 - 150 * row, operation="MULTIPLY")
        links.new(split.outputs[axis], scaled.inputs[0])
        links.new(gin.outputs[width], scaled.inputs[1])
        links.new(scaled.outputs["Value"], side.inputs[axis])
    reach = _node(group, "ShaderNodeVectorMath", 50, 50, operation="LENGTH")
    links.new(side.outputs["Vector"], reach.inputs[0])
    per_width = _node(group, "ShaderNodeMath", 200, 50, operation="MULTIPLY")   # width 0.5 (AKE's default) = 1
    links.new(reach.outputs["Value"], per_width.inputs[0])
    per_width.inputs[1].default_value = 2.0
    edge = _node(group, "ShaderNodeMapRange", 350, 50, interpolation_type="SMOOTHSTEP")
    links.new(per_width.outputs["Value"], edge.inputs["Value"])
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = RIM_EDGE
    edge.inputs["To Max"].default_value = RIM_FULL
    links.new(edge.outputs["Result"], gout.inputs["DepthRim"])
    return group


def _socket(sockets, identifier):
    return next((s for s in sockets if s.identifier == identifier), None)


def _stand_in(tree, group, near, goo_names, moves):
    """Add a stand-in node of `group` and move each (socket, stand-in output name) link to it, keeping a record."""
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = group
    node.location = (near.location.x, near.location.y - 250)
    record = []
    for socket, name in moves:
        for link in list(socket.links):
            target = link.to_socket
            record.append([link.from_node.name, socket.identifier, link.to_node.name, target.identifier])
            tree.links.new(node.outputs[name], target)
    node[RECORD] = json.dumps({"goo": goo_names, "links": record})
    return node


def _restore(tree):
    """In Goo Engine: the links a stand-in took go back to the Goo nodes, the stand-in goes away."""
    done = 0
    for node in [n for n in tree.nodes if n.get(RECORD)]:
        record = json.loads(node[RECORD])
        goo = [tree.nodes.get(name) for name in record["goo"]]
        if not goo or not all(n is not None and is_goo_known(n) for n in goo):
            continue
        for from_name, out_id, to_name, in_id in record["links"]:
            source, target = tree.nodes.get(from_name), tree.nodes.get(to_name)
            out = _socket(source.outputs, out_id) if source is not None else None
            into = _socket(target.inputs, in_id) if target is not None else None
            if out is not None and into is not None:
                tree.links.new(out, into)
            else:
                print("[Animate] Goo link %s -> %s in %s not restored: node missing" % (from_name, to_name, tree.name))
        for helper in [n for n in tree.nodes if n.get(HELPER) == node.name]:
            tree.nodes.remove(helper)
        tree.nodes.remove(node)
        done += 1
    return done


def _is_depth_rim(tree):
    output = next((i for i in tree.interface.items_tree if i.item_type == "SOCKET" and i.in_out == "OUTPUT"), None)
    return output is not None and output.name == "DepthRim" and any(
        "Scene Depth" in n.outputs and not is_goo_known(n) for n in tree.nodes)


def _patch(tree):
    done = 0
    for node in list(tree.nodes):
        if is_goo_known(node) or not all(name in node.outputs for name in _INFO_OUTPUTS):
            continue
        moves = [(node.outputs[name], name) for name in _INFO_OUTPUTS if node.outputs[name].is_linked]
        if moves:
            _stand_in(tree, shader_info_group(), node, [node.name], moves)
            done += 1
    if _is_depth_rim(tree):
        out = next((n for n in tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output), None)
        socket = out.inputs[0] if out is not None else None
        source = socket.links[0].from_node if socket is not None and socket.links else None
        if source is not None and not (source.type == "GROUP" and source.get(RECORD)):
            goo = [n.name for n in tree.nodes if "Scene Depth" in n.outputs and not is_goo_known(n)]
            rim = _stand_in(tree, depth_rim_group(), out, goo, [(socket.links[0].from_socket, "DepthRim")])
            widths = _node(tree, "NodeGroupInput", rim.location.x - 250, rim.location.y)
            widths[HELPER] = rim.name          # removed with the stand-in in Goo Engine
            for name in ("Rim_width_X", "Rim_width_Y"):
                tree.links.new(widths.outputs[name], rim.inputs[name])
            done += 1
    return done


def sync():
    """Put Animate's stand-ins in for Goo nodes this Blender does not know, and take them out where it does.
    Every node group in the file; safe to call again. Returns how many stand-ins were added or removed."""
    done = 0
    for tree in list(bpy.data.node_groups):
        if tree.get(FLAG) or tree.library is not None or tree.bl_idname != "ShaderNodeTree":
            continue
        done += _restore(tree) + _patch(tree)
    return done
