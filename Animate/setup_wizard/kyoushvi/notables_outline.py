# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NoTables' file outline on the file's own meshes (X-28). Outline work by the author of the Tangtang file
NoTables shared.

The Tangtang file outlines its meshes with its own group ('Tangtang Outlines', AKE's 'Outlines' shape) and a material
per mesh: a texture times Goo's Shader Info Cast Shadows, which Blender 5.2 does not know and reads as 0, so the
outline went dark (the file itself in Blender 5.2: outline 27.6 against Goo, 0.6 with Cast Shadows 1). The file's
meshes hold the game's vertex buffer, apart at UV seams and sharp edges, where the FBX setup joins the vertices; an
outline pushed along the vertex normal then runs on over those edges and draws lines inside the hair (clips, beads).
So the file's group gets a Split Edges on its shell path, at an edge mark Apply puts on the mesh.

Only meshes with the file's faces take the file's outline: Tangtang's hair, fur and hair shadow. The file's author
edited the face, body and cloth, where the file's outline drew lines across the mouth and eyes; they keep Animate's.
The outline material is the file's as it is, textures too: Goo shows those (another character's, on Tangtang).
Measured on Tangtang (8 Dec 2026, face camera): outline 24.48 to 4.26, hair 4.46 to 3.36, character 2.34 to 2.15.
Spec: docs/kyoushvi/specs/X-28.md.

X-30: the file shows the outline of its body, cloth and face only in renders (off in the viewport), so Goo's viewport
draws no lines along the cloth's pieces. Apply switches Animate's outline on those meshes off in the viewport, renders
keep it. Measured on Tangtang (8 Dec 2026, face camera): cloth 4.31 to 3.53, character 1.76 to 1.43. Spec:
docs/kyoushvi/specs/X-30.md.
"""
import json
import re

import bpy
import numpy as np

from setup_wizard.kyoushvi import notables_shader as notables
from setup_wizard.kyoushvi import xiyag_outline as xo

STATE = "ky_notables_outline"          # on a mesh: its outline modifier before Apply (xiyag_outline's JSON)
TAG = "ky_notables_outline_file"       # on what Apply appended: the file's key
SPLIT = "ky_outline_split"             # edge attribute: where the file's mesh has its vertices apart
SPLIT_NODE = "Animate outline split"   # the Split Edges node Apply puts on the file group's shell path
VIEWPORT = "ky_notables_outline_viewport"   # on a mesh: its outline modifier and viewport flag before Apply (X-30)
_UV_APART = 1e-5                       # one vertex of an edge with UVs farther apart than this: a UV seam
_FAMILY = re.compile(r"^(.*?)_\d+_lod\d+$")   # 'S_actor_tangtang_cloth_03_lod0' -> 'S_actor_tangtang_cloth'


def _family(key):
    found = _FAMILY.match(key)
    return found.group(1) if found else None


def viewport_off(keys, outlines):
    """X-30: the mesh keys among `keys` whose outline the file shows only in renders (`outlines`, _read_scene's: its
    outline modifier off in the viewport, as the Tangtang file's body, cloth and face). A key the file has no mesh for
    follows its family (the name without '_NN_lodN': Tangtang's cloth_03, which the file joined into its cloth_02) when
    the file's meshes of that family agree. Empty for a character the file does not have."""
    keys = [key for key in keys if key is not None]
    if not any(key in outlines for key in keys):
        return set()
    shown = {key: spec["viewport"] for key, spec in outlines.items() if spec is not None and "viewport" in spec}
    families = {}
    for key, viewport in shown.items():
        families.setdefault(_family(key), set()).add(viewport)
    families.pop(None, None)
    off = set()
    for key in keys:
        if key in outlines:
            if shown.get(key) is False:
                off.add(key)
        elif families.get(_family(key)) == {False}:
            off.add(key)
    return off


def _render_only(scene, rig, outlines, facts):
    """X-30: Animate's outline off in the viewport on the meshes viewport_off names; what it was is kept on the mesh
    (VIEWPORT) for remove. An outline a driver switches is left alone and named in facts["kept"]."""
    from setup_wizard.kyoushvi import performance_mode as pm
    meshes = [(obj, notables._mesh_key(obj.name)) for obj in pm.character_meshes(scene, [rig])]
    off = viewport_off([key for _obj, key in meshes], outlines)
    for obj, key in meshes:
        modifier = xo._modifier(obj, STATE, TAG)
        if key not in off or modifier is None or not modifier.show_viewport:
            continue    # an outline already off in the viewport (the user's) is not ours to bring back
        if pm._viewport_driver(obj, modifier) is not None:
            facts["kept"].append((obj.name, "a driver switches its outline"))
            continue
        if VIEWPORT not in obj:
            obj[VIEWPORT] = json.dumps({"modifier": modifier.name, "viewport": modifier.show_viewport})
        modifier.show_viewport = False
        facts["render_only"] += 1


def _viewport_back(scene, rig):
    """X-30: each outline _render_only switched off shown in the viewport as it was; a renamed modifier is found as
    the mesh's outline."""
    from setup_wizard.kyoushvi import performance_mode as pm
    for obj in pm.character_meshes(scene, [rig]):
        saved = json.loads(obj.get(VIEWPORT, "null"))
        if saved is None:
            continue
        modifier = obj.modifiers.get(saved["modifier"]) or xo._modifier(obj, STATE, TAG)
        if modifier is not None:
            modifier.show_viewport = saved["viewport"]
        del obj[VIEWPORT]


def _faces(mesh):
    return [len(mesh.polygons), len(mesh.loops)]


def split_edges(mesh):
    """A bool per edge: where the file's mesh has its vertices apart. Sharp edges, and seams of the render UV map (an
    edge whose two faces give one of its vertices different UVs)."""
    apart = np.zeros(len(mesh.edges), dtype=bool)
    sharp = mesh.attributes.get("sharp_edge")
    if sharp is not None and sharp.domain == "EDGE" and sharp.data_type == "BOOLEAN":
        sharp.data.foreach_get("value", apart)
    uv = next((layer for layer in mesh.uv_layers if layer.active_render), None)
    corners = len(mesh.loops)
    if uv is None or not corners:
        return apart
    coords = np.empty(corners * 2, dtype=np.float32)
    uv.data.foreach_get("uv", coords)
    coords = coords.reshape(-1, 2)
    vertex, edge = np.empty(corners, dtype=np.int32), np.empty(corners, dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", vertex)
    mesh.loops.foreach_get("edge_index", edge)
    start, total = np.empty(len(mesh.polygons), dtype=np.int32), np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_start", start)
    mesh.polygons.foreach_get("loop_total", total)
    following = np.arange(1, corners + 1)
    following[start + total - 1] = start
    # a corner's edge runs from its vertex to the next corner's: both ends of the edge, with this face's UVs there
    edges = np.concatenate([edge, edge])
    ends = np.concatenate([vertex, vertex[following]])
    seen = np.concatenate([coords, coords[following]])
    order = np.lexsort((ends, edges))
    edges, ends, seen = edges[order], ends[order], seen[order]
    same_end = (edges[1:] == edges[:-1]) & (ends[1:] == ends[:-1])
    other_uv = np.abs(seen[1:] - seen[:-1]).max(axis=1) > _UV_APART
    apart[edges[1:][same_end & other_uv]] = True
    return apart


def _mark(mesh):
    attribute = mesh.attributes.get(SPLIT)
    if attribute is not None and (attribute.domain != "EDGE" or attribute.data_type != "BOOLEAN"):
        mesh.attributes.remove(attribute)
        attribute = None
    if attribute is None:
        attribute = mesh.attributes.new(SPLIT, "BOOLEAN", "EDGE")
    attribute.data.foreach_set("value", split_edges(mesh))


def _unmark(mesh):
    attribute = mesh.attributes.get(SPLIT)
    if attribute is not None:
        mesh.attributes.remove(attribute)


def _split_shell(group):
    """A Split Edges on the group's shell path (Group Input geometry into a Set Position), at the edges SPLIT marks:
    the outline comes apart where the file's mesh is apart, the mesh itself stays whole. Returns how many Set Position
    inputs it feeds (0 for a group of another shape, left as it is)."""
    done = group.nodes.get(SPLIT_NODE)
    if done is not None:
        return len(done.outputs["Mesh"].links)
    targets = [link for link in group.links if link.from_node.type == "GROUP_INPUT"
               and link.from_socket.type == "GEOMETRY" and link.to_node.type == "SET_POSITION"]
    if not targets:
        return 0
    split = group.nodes.new("GeometryNodeSplitEdges")
    split.name = split.label = SPLIT_NODE
    split.location = targets[0].to_node.location.x - 200, targets[0].to_node.location.y
    marked = group.nodes.new("GeometryNodeInputNamedAttribute")
    marked.name = marked.label = SPLIT_NODE + " edges"
    marked.data_type = "BOOLEAN"
    marked.inputs["Name"].default_value = SPLIT
    marked.location = split.location.x - 200, split.location.y - 150
    group.links.new(marked.outputs["Attribute"], split.inputs["Selection"])
    group.links.new(targets[0].from_socket, split.inputs["Mesh"])
    for link in targets:
        group.links.new(split.outputs["Mesh"], link.to_socket)
    return len(targets)


def apply(scene, rig, path, found):
    """The file's outline on the character's meshes that are the file's (same mesh key, same faces and corners), no
    outline where the file draws none. `found` is notables_shader._read_scene(path). Returns {"outlined": meshes with
    the file's outline, "without": meshes left without one, "kept": [(mesh, why)] keeping Animate's, "render_only":
    meshes whose outline now shows only in renders (X-30)}; meshes the file does not have keep Animate's outline
    unmentioned (a character other than the file's)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import xiyag_file
    outlines, faces = found.get("outlines") or {}, found.get("faces") or {}
    facts = {"outlined": 0, "without": 0, "kept": [], "render_only": 0}
    if not any(outlines.values()):
        return facts    # the file draws no outline: Animate's stays
    work = []
    for obj in pm.character_meshes(scene, [rig]):
        key = notables._mesh_key(obj.name)
        modifier = xo._modifier(obj, STATE, TAG)
        if modifier is None or key not in outlines:
            continue
        if faces.get(key) != _faces(obj.data):
            facts["kept"].append((obj.name, "the file's mesh differs"))
            continue
        spec = outlines[key]
        if spec is not None and len(xo._materials(spec)) != 1:
            facts["kept"].append((obj.name, "the file's outline picks faces by material"))
            continue
        work.append((obj, modifier, spec))
    specs = [spec for _obj, _modifier, spec in work if spec is not None]
    key = xiyag_file._key(path)
    files, groups = xiyag_file._append(path, key, sorted({xo._materials(s)[0] for s in specs}),
                                       sorted({s["group"] for s in specs}), TAG) if specs else ({}, {})
    for name, material in files.items():
        material.name = notables.PREFIX + name
        xo.unshadow(material, xo._unknown_info)   # looked up here: Goo Engine keeps its real Shader Info
    for name, group in groups.items():
        if not group.name.startswith(notables.PREFIX):
            group.name = notables.PREFIX + name
        _split_shell(group)
    for obj, modifier, spec in work:
        if spec is None:
            xo._remember(obj, modifier, STATE)
            modifier.node_group = None   # a Geometry Nodes modifier without a group passes the mesh through
            facts["without"] += 1
            continue
        name = xo._materials(spec)[0]
        group, material = groups.get(spec["group"]), files.get(name)
        if group is None or material is None:
            facts["kept"].append((obj.name, "%s is not in the file" % (name if group else spec["group"])))
            continue
        xo._remember(obj, modifier, STATE)
        modifier.node_group = group
        xo._fill(modifier, spec, material)
        _mark(obj.data)
        facts["outlined"] += 1
    xiyag_file._drop_unused(key, TAG)
    _render_only(scene, rig, outlines, facts)
    return facts


def remove(scene, rig):
    """Animate's outline back where Apply changed it, the split marks off the meshes, and what Apply appended that
    nothing uses any more removed. Returns the meshes whose outline could not all come back."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import xiyag_file
    _viewport_back(scene, rig)    # first: a renamed outline is still found through X-28's state
    keys, lost = xo.remove(scene, rig, STATE, TAG)
    for obj in pm.character_meshes(scene, [rig]):
        _unmark(obj.data)
    # also the file keys no modifier names any more (the outline modifier deleted after Apply)
    keys |= {block.get(TAG) for kind in ("materials", "node_groups", "images") for block in getattr(bpy.data, kind)}
    keys.discard(None)
    for key in keys:
        xiyag_file._drop_unused(key, TAG)
    return lost
