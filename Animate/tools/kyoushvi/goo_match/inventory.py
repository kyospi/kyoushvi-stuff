# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16: what a source file holds that decides its look, as JSON (read only, never saved).

    blender --background --factory-startup <file.blend> --python inventory.py -- <out.json>

Objects (type, visibility, materials, modifiers), lights (every setting EEVEE reads), the world's nodes, colour
management, EEVEE settings, the compositor's nodes, Goo light-group bits where Goo Engine has them, and every link
out of a Goo node. Spec: docs/kyoushvi/specs/X-16.md.
"""
import json
import sys

import bpy

GOO_TYPES = ("ShaderNodeShaderInfo", "ShaderNodeScreenspaceInfo", "ShaderNodeCurvature")


def plain(value):
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    try:
        return [plain(v) for v in value]
    except TypeError:
        return getattr(value, "name", str(value))


def props(struct, skip=("rna_type",)):
    out = {}
    for p in struct.bl_rna.properties:
        if p.identifier in skip or p.type in ("POINTER", "COLLECTION"):
            continue
        try:
            out[p.identifier] = plain(getattr(struct, p.identifier))
        except (AttributeError, TypeError, RuntimeError) as error:
            out[p.identifier] = "<%s>" % error
    return out


def tree_dump(tree):
    if tree is None:
        return None
    nodes = {}
    for n in tree.nodes:
        inputs = {}
        for s in n.inputs:
            if not s.is_linked and hasattr(s, "default_value"):
                inputs[s.identifier] = plain(s.default_value)
        nodes[n.name] = {"type": n.bl_idname, "label": n.label, "inputs": inputs,
                         "tree": getattr(getattr(n, "node_tree", None), "name", None)}
    links = [[k.from_node.name, k.from_socket.identifier, k.to_node.name, k.to_socket.identifier] for k in tree.links]
    return {"nodes": nodes, "links": links}


def goo_links():
    out = []
    trees = [("MA", m.name, m.node_tree) for m in bpy.data.materials if m.node_tree] + \
            [("NG", g.name, g) for g in bpy.data.node_groups if g.bl_idname == "ShaderNodeTree"]
    for kind, name, tree in trees:
        for link in tree.links:
            n = link.from_node
            if n.bl_idname in GOO_TYPES or n.bl_idname == "NodeUndefined":
                out.append([kind, name, n.name, n.bl_idname, link.from_socket.name,
                            link.to_node.name, link.to_socket.name])
    return out


def main(out_path):
    scene = bpy.context.scene
    data = {"engine": bpy.app.version_string, "file": bpy.data.filepath, "scene": scene.name,
            "render": props(scene.render), "eevee": props(scene.eevee), "view": props(scene.view_settings),
            "display": props(scene.display_settings), "world": None, "objects": {}, "lights": {},
            "materials": {}, "compositor": None, "goo_links": goo_links()}
    if scene.world is not None:
        data["world"] = {"name": scene.world.name, "props": props(scene.world),
                         "tree": tree_dump(scene.world.node_tree)}
    comp = getattr(scene, "compositing_node_group", None) or getattr(scene, "node_tree", None)
    data["compositor"] = {"use": scene.render.use_compositing, "tree": tree_dump(comp)}
    for o in scene.objects:
        entry = {"type": o.type, "hide_render": o.hide_render, "visible": o.visible_get(),
                 "parent": o.parent.name if o.parent else None,
                 "location": plain(o.matrix_world.translation),
                 "materials": [s.material.name if s.material else None for s in getattr(o, "material_slots", [])],
                 "modifiers": [[m.name, m.type, m.show_viewport, m.show_render] for m in getattr(o, "modifiers", [])]}
        if o.type == "LIGHT":
            entry["light"] = props(o.data)
            entry["rotation"] = plain(o.matrix_world.to_euler())
            data["lights"][o.name] = entry["light"]
        if hasattr(o, "light_linking"):
            ll = o.light_linking
            entry["light_linking"] = [getattr(ll.receiver_collection, "name", None),
                                      getattr(ll.blocker_collection, "name", None)]
        data["objects"][o.name] = entry
    for m in bpy.data.materials:
        entry = {"users": m.users, "render_method": getattr(m, "surface_render_method", None),
                 "groups": sorted({n.node_tree.name for n in (m.node_tree.nodes if m.node_tree else [])
                                   if getattr(n, "node_tree", None)})}
        for key in ("light_group_bits", "light_group_shadow_bits"):
            if hasattr(m, key):
                entry[key] = plain(getattr(m, key))
        data["materials"][m.name] = entry
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=str)
    print("INVENTORY", out_path, len(data["objects"]), "objects;", len(data["goo_links"]), "Goo links", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
