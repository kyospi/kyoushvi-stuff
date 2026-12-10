# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""XIYAG's file outline on a game (FBX) Endfield character (X-27). Outline work by 新杨XIYAG.

XIYAG's file draws its own outline on four of Fluorite's meshes (hair, face and two cloths): the group '平滑描边'
(AKE's 'Outlines' plus a UV input), 0.001 wide, no vertex colour, and per mesh a material 'YS_*_outline' (the mesh's
texture times 0.25, darker where Goo's Shader Info gives a cast shadow). Animate's outline (AKE's, on every mesh,
0.0005 wide, near black) was the largest difference left against Goo (Fluorite, 8 Dec 2026). Apply gives the meshes
the file outlines the file's outline and leaves the meshes it does not outline without one; remove puts Animate's
back. Spec: docs/kyoushvi/specs/X-27.md.
"""
import json

import bpy

from setup_wizard.kyoushvi import notables_shader as notables
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property

STATE = "ky_xiyag_outline"   # on a mesh: its outline modifier before Apply, {"modifier", "group", "inputs"} as JSON
LIT = "Animate outline lit"  # the value node standing in for Cast Shadows in a copy of the file's outline material
_CAST = "Cast Shadows"
_ID_KINDS = {"MATERIAL": "materials", "IMAGE": "images", "OBJECT": "objects", "COLLECTION": "collections",
             "TEXTURE": "textures"}
_CHARACTERS_OWN = ("NodeSocketImage", "NodeSocketObject", "NodeSocketCollection", "NodeSocketTexture")


def _state(obj, mark=STATE):
    return json.loads(obj.get(mark, "null"))


def _inputs(group):
    return [item for item in group.interface.items_tree
            if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.socket_type != "NodeSocketGeometry"]


def _changed(obj, state, tag=None):
    """The modifier a former Apply changed: by its name, else (renamed since) the Geometry Nodes one wearing the
    file's group (tagged `tag`, XIYAG's file by default) or none."""
    from setup_wizard.kyoushvi import xiyag_file
    tag = tag or xiyag_file.TAG
    return obj.modifiers.get(state["modifier"]) or next(
        (m for m in obj.modifiers if m.type == "NODES" and (m.node_group is None or m.node_group.get(tag))), None)


def _modifier(obj, mark=STATE, tag=None):
    """The mesh's outline modifier: the one a former Apply changed (its state under `mark`, the file's group tagged
    `tag`), else Animate's (Geometry Nodes, with a group)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    state = _state(obj, mark)
    if state is not None:
        return _changed(obj, state, tag)
    return next((m for m in obj.modifiers
                 if m.type == "NODES" and m.node_group is not None and pm.is_outline_modifier(m)), None)


def _remember(obj, modifier, mark=STATE):
    if mark in obj:
        return
    group = modifier.node_group
    inputs = notables._plain_inputs(modifier, _inputs(group), "identifier") if group is not None else {}
    obj[mark] = json.dumps({"modifier": modifier.name, "group": group.name if group else None, "inputs": inputs})


def _value(plain):
    """A saved input value back: a data-block from [kind, name] (None when it is gone), the rest as it is."""
    if isinstance(plain, list) and len(plain) == 2 and plain[0] in _ID_KINDS:
        return getattr(bpy.data, _ID_KINDS[plain[0]]).get(plain[1])
    return tuple(plain) if isinstance(plain, list) else plain


def _materials(spec):
    return [value[1] for value in spec["inputs"].values() if isinstance(value, list) and value[:1] == ["MATERIAL"]]


def _file_outline(obj, outlines, meshes, templates):
    """(known, the file's outline or None) for a character mesh: the file's mesh with the same key, else the file's
    meshes wearing the file materials the mesh's copies came from (the first with an outline). Not known: Animate's
    outline stays."""
    key = notables._mesh_key(obj.name)
    if key in outlines:
        return True, outlines[key]
    wearing = sorted(k for k, names in meshes.items() if templates & set(names))
    if not wearing:
        return False, None
    return True, next((outlines[k] for k in wearing if outlines.get(k)), None)


def _unknown_info(node):
    """Goo Engine's Shader Info in a Blender that does not know it (Goo Engine itself keeps the real node)."""
    return node.bl_idname == "NodeUndefined" and _CAST in node.outputs


def unshadow(material, unknown=_unknown_info):
    """In Goo the outline is never in a cast shadow (XIYAG's file in Blender 5.2, Fluorite: outline 23.3 to 8.3 with
    Cast Shadows 1, 23.6 with 0): an unknown Shader Info's Cast Shadows becomes 1. Returns the links moved."""
    tree = material.node_tree
    moved = 0
    for node in [n for n in tree.nodes if unknown(n)]:
        links = list(node.outputs[_CAST].links)
        if not links:
            continue
        lit = tree.nodes.new("ShaderNodeValue")
        lit.name = lit.label = LIT
        lit.location = node.location
        lit.outputs[0].default_value = 1.0
        for link in links:
            tree.links.new(lit.outputs[0], link.to_socket)   # an input takes one link: the Shader Info's goes
            moved += 1
    return moved


def _own_first(own, every):
    """The character's textures for an outline copy: a map the mesh's own material has (by role: 'D', 'ST') comes from
    it, not from another material's texture of the file's name (a second hair mesh outlines with its own colour)."""
    from setup_wizard.kyoushvi import xiyag_file
    roles = {xiyag_file._role(stem) for stem in own}
    return {stem: image for stem, image in every.items() if stem in own or xiyag_file._role(stem) not in roles}


def _drop_loose_images(material):
    """Remove image nodes whose colour goes nowhere (XIYAG's hair outline keeps the hair's ST map unlinked; the
    character has no texture to give it, and it draws nothing)."""
    tree = material.node_tree
    for node in [n for n in tree.nodes if n.type == "TEX_IMAGE" and not any(o.is_linked for o in n.outputs)]:
        tree.nodes.remove(node)


def _fill(modifier, spec, material):
    """The file's input values on the modifier (now with the file's group): its outline material is the character's
    copy; images, objects and collections stay the character's own (the file's are Fluorite's)."""
    for item in _inputs(modifier.node_group):
        if item.name not in spec["inputs"] or item.socket_type in _CHARACTERS_OWN:
            continue
        value = spec["inputs"][item.name]
        if item.socket_type == "NodeSocketMaterial":
            value = material if value else None
        set_modifier_property(modifier, item.identifier, _value(value))


def apply(scene, rig, path, key, found, plan):
    """Give the character's meshes the file's outline, or none where the file has none. `found` is the file's scene
    (notables_shader._read_scene), `plan` xiyag_file's [(mesh, slot, character material, file material)]. Returns
    {"outlined": meshes with the file's outline, "without": meshes left without one, "kept": [(mesh, why)] that keep
    Animate's}."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import xiyag_file
    outlines = found.get("outlines") or {}
    facts = {"outlined": 0, "without": 0, "kept": []}
    if not any(outlines.values()):
        return facts    # the file draws no outline: Animate's stays
    meshes = found.get("meshes", {})
    templates, characters = {}, {}
    for obj, _index, material, template in plan:
        templates.setdefault(obj.name, set()).add(notables._base(template))
        characters.setdefault(obj.name, material)    # the mesh's first slot the file shades
    work = []
    for obj in pm.character_meshes(scene, [rig]):
        modifier = _modifier(obj)
        if modifier is None:
            continue
        known, spec = _file_outline(obj, outlines, meshes, templates.get(obj.name, set()))
        if not known:
            continue
        if spec is not None and len(_materials(spec)) != 1:
            facts["kept"].append((obj.name, "the file's outline picks faces by material"))
            continue
        work.append((obj, modifier, spec))
    specs = [spec for _obj, _modifier, spec in work if spec is not None]
    files, groups = xiyag_file._append(path, key, sorted({_materials(s)[0] for s in specs}),
                                       sorted({s["group"] for s in specs})) if specs else ({}, {})
    every = {}
    for _obj, _index, material, _template in plan:
        every.update(xiyag_file._textures(material))
    copies = {}
    for obj, modifier, spec in work:
        if spec is None:
            _remember(obj, modifier)
            modifier.node_group = None   # a Geometry Nodes modifier without a group passes the mesh through
            facts["without"] += 1
            continue
        name, group = _materials(spec)[0], groups.get(spec["group"])
        character = characters.get(obj.name)
        if group is None or files.get(name) is None:
            facts["kept"].append((obj.name, "%s is not in the file" % (name if group else spec["group"])))
            continue
        made = (name, character.name if character else obj.name)
        if made not in copies:     # one copy per file outline and character material: (copy, why there is none)
            copy = files[name].copy()
            copy.name = "%s%s outline" % (xiyag_file.PREFIX, made[1])
            xiyag_file._tag(copy, key)
            _drop_loose_images(copy)
            own = xiyag_file._textures(character)
            missing = xiyag_file._retarget(copy, own, _own_first(own, every), key)
            if missing:
                bpy.data.materials.remove(copy)
                copies[made] = (None, "no texture for " + ", ".join(missing))
            else:
                unshadow(copy)
                copies[made] = (copy, None)
        copy, why = copies[made]
        if copy is None:
            facts["kept"].append((obj.name, why))
            continue
        _remember(obj, modifier)
        modifier.node_group = group
        _fill(modifier, spec, copy)
        facts["outlined"] += 1
    for material in files.values():
        if material.users == 0:
            bpy.data.materials.remove(material)
    xiyag_file._drop_unused(key)
    return facts


def remove(scene, rig, mark=STATE, tag=None):
    """Animate's outline back on the meshes Apply changed (state under `mark`, the file's blocks tagged `tag`:
    XIYAG's file by default, NoTables' outline for X-28). Returns (the file keys of what it let go, for
    xiyag_file._drop_unused; the meshes whose outline could not all come back: its modifier, group or a material or
    image it used is gone)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import xiyag_file
    tag = tag or xiyag_file.TAG
    keys, lost = set(), []
    for obj in pm.character_meshes(scene, [rig]):
        state = _state(obj, mark)
        if state is None:
            continue
        modifier = _changed(obj, state, tag)
        if modifier is None:
            lost.append(obj.name)
        else:
            if modifier.node_group is not None:
                keys.add(modifier.node_group.get(tag))
                for item in _inputs(modifier.node_group):
                    value = get_modifier_property(modifier, item.identifier)
                    if isinstance(value, bpy.types.ID):
                        keys.add(value.get(tag))
            group = bpy.data.node_groups.get(state["group"]) if state["group"] else None
            modifier.node_group = group
            gone = group is None and bool(state["group"])
            if group is not None:
                for identifier, plain in state["inputs"].items():
                    value = _value(plain)
                    gone = gone or (value is None and plain is not None)
                    set_modifier_property(modifier, identifier, value)
            if gone:
                lost.append(obj.name)
        del obj[mark]
    return keys - {None}, sorted(lost)
