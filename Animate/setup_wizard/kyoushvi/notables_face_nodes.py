# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NoTables' face geometry nodes as the file sets them (X-31). Face setup by the author of the Tangtang file NoTables
shared.

The Tangtang file's face runs two geometry nodes modifiers with Material inputs, AKE's shapes: '光线投射' (AKE's
'Facemat': a raycast from the camera over the FaceMat faces) and '眼透位移' (AKE's 'Face_ALPHA': the iris and brow
faces shown again through the hair, pushed toward the camera and dressed in their ALPHA materials). In the FBX setup
those inputs name AKE's template materials ('iris_01', 'iris_01_ALPHA', ...), which no face wears once NoTables'
copies hold the slots: the see-through picked no face. The file also pushes by 0.1 where AKE's group pushes by 10,
and its ALPHA materials are a plain texture read Straight where AKE's read the iris through parallax.

Apply sets each such modifier as the file does: its inputs name the face's NoTables copies (the slot material of the
same name), or the file's own material (an ALPHA one) appended once as 'NT <name>' and showing the character's texture
of that name; a group whose values differ from the file's (the offset) gives way to a copy 'NT <group>' with the
file's values, so AKE's group stays as it is for other characters. Back to AKE puts groups and inputs back and drops
what Apply made. Measured on Tangtang (9 Dec 2026, face camera): eyes 4.17 to 2.02. Spec: docs/kyoushvi/specs/X-31.md.
"""
import json
import re

import bpy

from setup_wizard.kyoushvi import notables_shader as notables
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property

STATE = "ky_notables_face_nodes"        # on a mesh: {modifier: {"group": its group, "inputs": {identifier: material}}}
TAG = "ky_notables_face_nodes_file"     # on what Apply appended or copied: the file's key
ORIGIN = "ky_notables_face_nodes_group"  # on a group copy: the group it copies
KEPT = "ky_notables_face_nodes_kept"    # on an original Animate gave a fake user while a modifier names a copy
_SUFFIX = re.compile(r"\.\d{3}$")
_CLOSE = 1e-6


def _bare(name):
    """'NT M_actor_x_iris_01.001' -> 'M_actor_x_iris_01'."""
    if name.startswith(notables.PREFIX):
        name = name[len(notables.PREFIX):]
    return _SUFFIX.sub("", name)


def _same(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= _CLOSE
    return a == b


def _differences(group, values):
    """[(socket, the file's value)] for the group's unlinked node inputs whose value is not the file's; a node of the
    file's name counts only when it does the same (type and notables_shader.node_kind)."""
    found = []
    for name, (idname, inputs, kind) in values.items():
        node = group.nodes.get(name)
        if node is None or node.bl_idname != idname or notables.node_kind(node) != kind:
            continue
        for identifier, wanted in inputs.items():
            socket = next((s for s in node.inputs if s.identifier == identifier), None)
            if socket is None or socket.is_linked:
                continue
            if not _same(notables._plain(socket.default_value), wanted):
                found.append((socket, wanted))
    return found


def _keep(block):
    """B-46's fake user on an original no modifier names while Apply holds a copy in its place."""
    if block is not None and block.library is None and not block.use_fake_user:
        block.use_fake_user = True
        block[KEPT] = True


def _group_for(modifier, values, key):
    """The modifier's group, or a copy of it with the file's node values when they differ."""
    group = modifier.node_group
    differ = _differences(group, values)
    if not differ:
        return group
    if group.get(TAG) != key:
        copy = next((g for g in bpy.data.node_groups if g.get(TAG) == key and g.get(ORIGIN) == group.name
                     and g.library is None), None)
        if copy is None:
            copy = group.copy()
            copy.use_fake_user = False
            copy.name = notables.PREFIX + group.name
            copy[TAG], copy[ORIGIN] = key, group.name
        group = copy
        differ = _differences(group, values)
    for socket, wanted in differ:
        socket.default_value = wanted
    return group


def _own_images(material, key):
    """The character's texture of the same name in place of the file's, read as the file reads it (its colour space
    and alpha mode, notables_shader._in_space), in the material and the groups appended with it."""
    trees, seen = [material.node_tree], set()
    while trees:
        tree = trees.pop()
        if tree is None or tree.as_pointer() in seen:
            continue
        seen.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type == "GROUP" and node.node_tree is not None and node.node_tree.get(TAG) == key:
                trees.append(node.node_tree)
            image = getattr(node, "image", None) if node.type == "TEX_IMAGE" else None
            if image is None or image.get(TAG) != key:
                continue
            own = bpy.data.images.get(_SUFFIX.sub("", image.name))
            if own is None or own == image or own.library is not None or own.get(TAG):
                continue
            node.image = notables._in_space(own, image.colorspace_settings.name, image.alpha_mode)


def _file_materials(path, key, names):
    """{the file's material name: its NoTables copy 'NT <name>'} for `names`: one Apply appended earlier, else
    appended now."""
    from setup_wizard.kyoushvi import xiyag_file
    got = {}
    for name in names:
        material = bpy.data.materials.get(notables.PREFIX + name)
        if material is not None and material.get(TAG) == key and material.library is None:
            got[name] = material
    wanted = sorted(set(names) - set(got))
    if wanted:
        appended, _groups = xiyag_file._append(path, key, wanted, (), TAG)
        for name, material in appended.items():
            material.name = notables.PREFIX + name
            _own_images(material, key)
            got[name] = material
    return got


def _slot_material(obj, name):
    """The mesh's slot material of the file's name, its NoTables copy first."""
    found = [s.material for s in obj.material_slots if s.material is not None and _bare(s.material.name) == name]
    return next((m for m in found if m.name.startswith(notables.PREFIX)), found[0] if found else None)


def _inputs(modifier):
    return {item.name: item.identifier for item in notables.material_inputs(modifier.node_group)}


def apply(scene, rig, path, found):
    """Each character mesh's geometry nodes modifier with the Material inputs of one of the file's (same mesh key,
    same input names) set as the file's. `found` is notables_shader._read_scene(path). Returns how many modifiers."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import xiyag_file
    specs_by_mesh = found.get("face_nodes") or {}
    if not any(specs_by_mesh.values()):
        return 0
    key = xiyag_file._key(path)
    work = []
    for obj in pm.character_meshes(scene, [rig]):
        specs = list(specs_by_mesh.get(notables._mesh_key(obj.name)) or ())
        for modifier in obj.modifiers:
            if modifier.type != "NODES" or modifier.node_group is None or notables.outline_like(modifier):
                continue
            names = set(_inputs(modifier))
            spec = next((s for s in specs if names and set(s["inputs"]) == names), None)
            if spec is not None:
                specs.remove(spec)
                work.append((obj, modifier, spec))
    wanted = set()
    for obj, _modifier, spec in work:
        wanted |= {name for name in spec["inputs"].values() if name and _slot_material(obj, name) is None}
    files = _file_materials(path, key, wanted) if wanted else {}
    count = 0
    for obj, modifier, spec in work:
        state = json.loads(obj.get(STATE, "null")) or {}
        if modifier.name not in state:   # Apply while applied keeps what was there first
            ids = _inputs(modifier)
            state[modifier.name] = {"group": modifier.node_group.name,
                                    "inputs": {i: getattr(get_modifier_property(modifier, i), "name", None)
                                               for i in ids.values()}}
        saved = state[modifier.name]
        group = _group_for(modifier, spec["values"], key)
        changed = group != modifier.node_group
        if changed:
            modifier.node_group = group     # the same interface: the inputs keep their materials
        for name, identifier in _inputs(modifier).items():
            file_name = spec["inputs"].get(name)
            material = (_slot_material(obj, file_name) or files.get(file_name)) if file_name else None
            if file_name and material is None:
                continue     # not in the file after all: the input stays as it is
            set_modifier_property(modifier, identifier, material)
            changed = True
        if not changed:
            continue
        if group.name != saved["group"]:
            _keep(bpy.data.node_groups.get(saved["group"]))
        for original in saved["inputs"].values():
            if original and not original.startswith(notables.PREFIX):
                _keep(bpy.data.materials.get(original))
        obj[STATE] = json.dumps(state)
        count += 1
    xiyag_file._drop_unused(key, TAG)
    return count


def _release():
    """Take back _keep's fake users from what no mesh's record names any more."""
    listed = set()
    for obj in bpy.data.objects:
        for saved in (json.loads(obj.get(STATE, "null")) or {}).values():
            listed.add(("node_groups", saved["group"]))
            listed.update(("materials", name) for name in saved["inputs"].values() if name)
    for kind in ("materials", "node_groups"):
        for block in [b for b in getattr(bpy.data, kind) if KEPT in b and (kind, b.name) not in listed]:
            block.use_fake_user = False
            del block[KEPT]


def remove(scene, rig):
    """Groups and Material inputs back as before Apply, and what Apply appended or copied removed once nothing uses
    it. Returns the modifiers that could not come back (deleted or renamed since)."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import xiyag_file
    lost = []
    for obj in pm.character_meshes(scene, [rig]):
        state = json.loads(obj.get(STATE, "null"))
        if state is None:
            continue
        for name, saved in state.items():
            modifier = obj.modifiers.get(name)
            group = bpy.data.node_groups.get(saved["group"])
            if modifier is None or modifier.type != "NODES" or group is None:
                lost.append("%s: %s" % (obj.name, name))
                continue
            modifier.node_group = group
            gone = []
            for identifier, material in saved["inputs"].items():
                own = bpy.data.materials.get(material) if material else None
                if material and own is None:
                    gone.append(material)    # renamed or deleted since: the input stays as it is
                    continue
                set_modifier_property(modifier, identifier, own)
            if gone:
                lost.append("%s: %s (%s gone)" % (obj.name, name, ", ".join(gone)))
        del obj[STATE]
    _release()
    keys = {block.get(TAG) for kind in ("materials", "node_groups", "images") for block in getattr(bpy.data, kind)}
    keys.discard(None)
    for key in keys:
        xiyag_file._drop_unused(key, TAG)
    return lost
