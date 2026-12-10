# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Look: outline on/off, light colour and brightness (with presets), and eye glow, for every character.

Each game's toon shader keeps these in different places:
- WuWa (Gustling Waters): light and ambient colour come out of a shared group, "Global Material
  Properties Main"; a multiply node is inserted there. Each WuWa character set up has its own copy
  (the second one's is "... Main.001"), and every copy is changed (S1-12, SETUP-V3).
- Other shaders (Endfield AKE, NTE): measured by rendering, their light-colour inputs barely change
  the image (Endfield dirLight_lightColor / AmbientLightColorTint: 0 %), so the base colour texture
  is multiplied by the light colour x brightness right where it enters the shader instead, also when
  the scene has WuWa characters too.
- Eye glow: the shader's own emission inputs where they exist (WuWa), plus, above 1, an emission in
  the iris texture's colour added on top of the eye materials (works for every shader).
The values the setup gave are stored the first time, so 1.0 / white always means "as set up".
Spec: docs/kyoushvi/specs/R1.md (R1.5).
"""
import json
import re

import bpy
from bpy.app.handlers import persistent
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity
from setup_wizard.kyoushvi import performance_mode as pm

PRESETS = {  # name -> (colour, tint strength)
    "NEUTRAL": ((1.0, 1.0, 1.0), 1.0),
    "WARM": ((1.0, 0.82, 0.62), 1.05),
    "COOL": ((0.72, 0.84, 1.0), 0.95),
    "NIGHT": ((0.45, 0.55, 0.9), 0.55),
    "STUDIO": ((1.0, 0.98, 0.96), 1.3),
}
# Q-24, SETUP-15: the slider multiplies the textures' colour evenly, so it is a tint, not a light; above about 1.3
# the toon colours wash out. Files saved with more are brought down to it when they open (migrate step "look tint").
TINT_MAX = 1.3
_ORIGINAL = "ky_look_original"
_WUWA_GLOBAL = "Global Material Properties Main"
_WUWA_LIGHT_OUTPUTS = ("Light Colour", "Ambient Colour")
_MULTIPLY_NODE = "KY Look %s"
_EYE_INPUTS = ("Top Highlight Emission Strength", "Bottom Highlight Emission Strength",
               "Eyes brightness", "Eyes HightLight brightness")
_BASE_COLOUR_INPUTS = ("BaseColor", "Base Color", "基础色", "Color", "Input", "Diffuse Color",
                       "_D(sRGB)R.G.B", "D_RGB")
# Endfield's colour reaches these through Curves / Hue-Saturation nodes, not straight from the texture.
_ANY_SOURCE_INPUTS = ("_D(sRGB)R.G.B", "D_RGB")
_TINT_NODE = "KY Look Tint"
_GLOW_NODES = ("KY Look Glow Add", "KY Look Glow Emission")
_GLOW_PER_STEP = 1.5          # emission strength added per step of Eye Glow above 1
_EYE_MATERIAL = re.compile(r"iris|pupil|eye|目|瞳", re.IGNORECASE)
_NOT_EYE = re.compile(r"brow|lash|white|shadow|touming|bantou|jiemao|gaoguang|highlight|睫|眉|白", re.IGNORECASE)
_EYE_GROUP_INPUTS = {"WW - Eye": ("Emission Strength",)}
_OUTLINE_NAMES = ("outline", "描边")
_MUTED = "ky_look_muted"


def _character_meshes(scene):
    return pm.character_meshes(scene, pm.find_characters(scene))


def _materials(scene):
    return sorted({slot.material for obj in _character_meshes(scene) for slot in obj.material_slots
                   if slot.material and slot.material.node_tree}, key=lambda m: m.name)


def _group_nodes(material):
    return [node for node in material.node_tree.nodes if node.type == "GROUP" and node.node_tree]


def _base(name):
    """A group's name without Blender's duplicate suffix (shader_choice.base_name): a second WuWa character's
    groups arrive as 'Global Material Properties Main.001', 'WW - Eye.001' (SETUP-V3)."""
    return re.sub(r"\.\d{3,}$", "", name)


def _global_groups(material):
    """The WuWa shared light groups a material uses, nested groups included."""
    found, seen, pending = [], set(), [material.node_tree]
    while pending:
        tree = pending.pop()
        if tree is None or tree.as_pointer() in seen:
            continue
        seen.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type == "GROUP" and node.node_tree:
                if _base(node.node_tree.name) == _WUWA_GLOBAL:
                    if node.node_tree not in found:
                        found.append(node.node_tree)
                else:
                    pending.append(node.node_tree)
    return found


def _tinted_materials(scene):
    """Materials of the characters lit through tint nodes: every character whose materials use no WuWa shared
    light group (a WuWa character's light is changed in that group, all its materials alike, as before)."""
    found = set()
    for rig in pm.find_characters(scene):
        materials = {slot.material for obj in pm.character_meshes(scene, [rig]) for slot in obj.material_slots
                     if slot.material and slot.material.node_tree}
        if not any(_global_groups(material) for material in materials):
            found |= materials
    return sorted(found, key=lambda m: m.name)


def wuwa_light_groups(scene):
    """Every distinct WuWa shared light group the scene's characters use: one per WuWa character set up."""
    groups = []
    for material in _materials(scene):
        for group in _global_groups(material):
            if group not in groups:
                groups.append(group)
    return groups


def _originals(material):
    return json.loads(material.get(_ORIGINAL, "{}"))


def _set_scaled(material, node, socket_name, factor):
    """socket = its set-up value x factor (a number, or an RGB triple for colours)."""
    socket = node.inputs.get(socket_name)
    if socket is None or socket.is_linked or not hasattr(socket, "default_value"):
        return False
    originals = _originals(material)
    key = "%s|%s" % (node.name, socket_name)
    if key not in originals:
        value = socket.default_value
        originals[key] = list(value) if hasattr(value, "__len__") else float(value)
        material[_ORIGINAL] = json.dumps(originals)
    original = originals[key]
    if isinstance(original, list):
        rgb = factor if isinstance(factor, (tuple, list)) else (factor, factor, factor)
        socket.default_value = [original[i] * rgb[i] for i in range(3)] + list(original[3:])
    else:
        socket.default_value = original * (factor if not isinstance(factor, (tuple, list)) else sum(factor) / 3.0)
    return True


# ---------------------------------------------------------------- outline
def outline_modifiers(scene):
    found = []
    for obj in _character_meshes(scene):
        for modifier in obj.modifiers:
            group = modifier.node_group.name.lower() if modifier.type == "NODES" and modifier.node_group else ""
            if any(word in group or word in modifier.name.lower() for word in _OUTLINE_NAMES):
                found.append((obj, modifier))
    return found


def set_outline(scene, shown):
    """Show or hide every character outline. Rig drivers that switch outlines are paused while hidden."""
    performance = pm.is_enabled(scene)
    count = 0
    for obj, modifier in outline_modifiers(scene):
        drivers = obj.animation_data.drivers if obj.animation_data else []
        for flag in ("show_viewport", "show_render"):
            if flag == "show_viewport" and performance:
                continue  # Performance Mode owns the viewport flag; it is applied again when the mode ends
            path = 'modifiers["%s"].%s' % (bpy.utils.escape_identifier(modifier.name), flag)
            driver = drivers.find(path) if drivers else None
            if driver is not None:
                if not shown and not driver.mute:
                    driver.mute = True
                    obj[_MUTED] = json.dumps(sorted(set(json.loads(obj.get(_MUTED, "[]"))) | {path}))
                elif shown and path in json.loads(obj.get(_MUTED, "[]")):
                    driver.mute = False
                    obj[_MUTED] = json.dumps(sorted(set(json.loads(obj.get(_MUTED, "[]"))) - {path}))
            if driver is None or not shown:
                setattr(modifier, flag, shown)
        count += 1
    return count


# ---------------------------------------------------------------- light
def _wuwa_multiply(group, output_name):
    """The multiply node feeding one of the shared group's outputs (created once)."""
    name = _MULTIPLY_NODE % output_name
    node = group.nodes.get(name)
    if node is not None:
        return node
    out = next((n for n in group.nodes if n.type == "GROUP_OUTPUT"), None)
    socket = out.inputs.get(output_name) if out else None
    if socket is None or not socket.is_linked:
        return None
    source = socket.links[0].from_socket
    node = group.nodes.new("ShaderNodeMix")
    node.name = node.label = name
    node.data_type = "RGBA"
    node.blend_type = "MULTIPLY"
    node.inputs["Factor"].default_value = 1.0
    node.location = (out.location.x - 200, out.location.y - 150)
    group.links.new(source, node.inputs[6])          # A (colour)
    node.inputs[7].default_value = (1.0, 1.0, 1.0, 1.0)  # B (colour)
    group.links.new(node.outputs[2], socket)          # Result (colour)
    return node


def _uses_wuwa_global(scene):
    return bool(wuwa_light_groups(scene))


def _behind_tint(socket):
    """Step back over a Look tint node, so the colour as set up is found."""
    while socket.is_linked and socket.links[0].from_node.name.startswith(_TINT_NODE):
        socket = socket.links[0].from_node.inputs[6]
    return socket


def _colour_source(socket):
    """What feeds a base colour input (before any Look tint): any node for Endfield's inputs,
    otherwise only a texture."""
    socket = _behind_tint(socket)
    if socket.name in _ANY_SOURCE_INPUTS or (socket.is_linked and socket.node.name.startswith(_TINT_NODE)):
        return socket.links[0].from_socket if socket.is_linked else None
    return _image_source(socket)


def _image_source(socket):
    """The image node feeding a socket, through reroutes; None when it is not a texture."""
    while socket.is_linked:
        node = socket.links[0].from_node
        if node.type == "TEX_IMAGE":
            return socket.links[0].from_socket
        if node.type != "REROUTE":
            return None
        socket = node.inputs[0]
    return None


def _tint_nodes(material):
    """Multiply nodes between the base colour texture and the shader (created once per input)."""
    tree = material.node_tree
    nodes = [n for n in tree.nodes if n.name.startswith(_TINT_NODE)]
    if nodes or material.get("ky_look_tinted"):
        return nodes
    for group in _group_nodes(material):
        for name in _BASE_COLOUR_INPUTS:
            socket = group.inputs.get(name)
            source = _colour_source(socket) if socket is not None else None
            if source is None:
                continue
            mix = tree.nodes.new("ShaderNodeMix")
            mix.name = mix.label = "%s %s" % (_TINT_NODE, group.name)
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.location = (group.location.x - 220, group.location.y + 40)
            tree.links.new(source, mix.inputs[6])
            mix.inputs[7].default_value = (1.0, 1.0, 1.0, 1.0)
            tree.links.new(mix.outputs[2], socket)
            nodes.append(mix)
            break
    material["ky_look_tinted"] = True
    return nodes


def set_light(scene, colour, brightness):
    """Tint and brighten the light on every character. Returns how many places were changed.

    WuWa characters take it in their shared light group, one group per character (S1-12: the second one's is a
    '.001' copy); every other character's materials get a tint node, also in a scene that mixes games."""
    changed = 0
    tint = [colour[i] * brightness for i in range(3)] + [1.0]
    neutral = abs(brightness - 1.0) < 1e-6 and all(abs(c - 1.0) < 1e-6 for c in colour)
    for group in wuwa_light_groups(scene):
        if neutral and not any(group.nodes.get(_MULTIPLY_NODE % name) for name in _WUWA_LIGHT_OUTPUTS):
            continue  # as set up already: no reason to add nodes
        for output_name in _WUWA_LIGHT_OUTPUTS:
            node = _wuwa_multiply(group, output_name)
            if node is None:
                continue
            node.inputs[7].default_value = tint if output_name == "Light Colour" else [brightness] * 3 + [1.0]
            changed += 1
    for material in _tinted_materials(scene):
        if neutral and not any(n.name.startswith(_TINT_NODE) for n in material.node_tree.nodes):
            continue  # nothing to undo here, and no reason to add nodes
        for node in _tint_nodes(material):
            node.inputs[7].default_value = tint
            changed += 1
    for tree in rim_trees(scene):
        _rim_colour(tree, colour)
    return changed


# ---------------------------------------------------------------- light direction the setup dropped (Q-24, SETUP-15)
# NTE's YH shader takes its light from an object handed to the "Light Vectors" modifier: the modifier writes the
# object's rotation (lightDir) and the face directions (FM, FR, LR) onto the mesh, the shader's "Dot Creation" group
# turns lightDir into N.L for the body, and its "Face Factor" group reads an SDF texture for the face shadow. The NTE
# setup deletes that object, Blender 5 leaves the face attributes unnamed, and the face group's lit/shadow mix has its
# Factor at 1 with nothing in it, so the light could not turn (F1.3: "Nanally: tidak ada"). prepare_light() puts the
# shader's own wiring back; Left/Right/Back then turn that object like any other game's light (shot_extras).
_LIGHT_SOCKET_NAMES = {"light direction", "光照方向"}
_HEAD_SOCKET_NAMES = {"head origin", "头部原点"}
# Which object turns each face vector of the Light Vectors group: FM/FR the head (its Head Origin follows the head
# bone), LR the light. From YH Shader's base axes: FM +Y and FR +X rotated by the head, LR -Z by the light.
_FACE_VECTOR_SOURCES = {"FM": "head", "FR": "head", "LR": "light"}
_LIGHT_EMPTY = "Light Direction"
# The rotation of the Light Direction empty in YH Shader.blend (the light NTE's shader was made with; stored there as
# Z -15.6556, the same turn), for a character whose setup deleted it: Front is then the shader author's front light.
_YH_LIGHT_ROTATION = (1.5708, 0.0, -3.0892)
_FACE_FACTOR = "Face Factor Main"
_LIGHT_RECORD = "ky_look_light"      # on the rig: JSON {"schema": 1, "light": name, "created": bool, ...}
_RIM = "KY Look Rim"                 # node-name prefix of the rim nodes inside a shader group
_DOT_OUTPUTS = ("NdotV", "L", "V")   # the outputs of NTE's "Dot Creation" group the rim reads
# Rim mask: a smoothstep of the grazing angle (1 - N.V) between these, times how much the light shines toward the
# camera (-L.V: NTE's L points from the surface to the light, V to the camera). Both measured on Nanally's renders
# (Q-24.md): +L.V lit the hair white at Front; from 0.45 the rim covered most of the hair, from 0.65 still 46 % of
# the silhouette (hair strands face every way), so the rim starts at 0.8.
RIM_EDGE = (0.8, 0.97)


def _modifier_value(modifier, key):
    from setup_wizard.utils.modifier_utils import get_modifier_property
    return get_modifier_property(modifier, key)


def _set_modifier_value(modifier, key, value):
    from setup_wizard.utils.modifier_utils import set_modifier_property
    set_modifier_property(modifier, key, value)


def _output_slot(modifier, identifier):
    """Blender 5's per-modifier record of one Geometry Nodes output (its attribute_name), or None."""
    outputs = getattr(getattr(modifier, "properties", None), "outputs", None)
    return getattr(outputs, identifier, None) if outputs is not None else None


def output_attribute(modifier, identifier):
    """The attribute name a Geometry Nodes output is written to ('' when none: Blender 5 then writes nothing)."""
    slot = _output_slot(modifier, identifier)
    return (getattr(slot, "attribute_name", "") or "") if slot is not None else ""


def light_modifiers(scene, rig):
    """[(mesh, modifier, input identifier)]: Geometry Nodes modifiers that hand a character's shader its light
    direction object (NTE's Light Vectors)."""
    found = []
    for mesh in pm.character_meshes(scene, [rig]):
        for modifier in mesh.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None:
                continue
            for item in group.interface.items_tree:
                if (getattr(item, "in_out", "") == "INPUT" and item.socket_type == "NodeSocketObject"
                        and item.name.lower() in _LIGHT_SOCKET_NAMES):
                    found.append((mesh, modifier, item.identifier))
    return found


def _shader_trees(materials):
    """Every shader node tree the materials use, nested groups included, each once."""
    trees, seen, pending = [], set(), [m.node_tree for m in materials if m.node_tree]
    while pending:
        tree = pending.pop()
        if tree is None or tree.as_pointer() in seen:
            continue
        seen.add(tree.as_pointer())
        trees.append(tree)
        pending.extend(node.node_tree for node in tree.nodes if node.type == "GROUP" and node.node_tree)
    return trees


def _rig_materials(scene, rig):
    return sorted({slot.material for obj in pm.character_meshes(scene, [rig]) for slot in obj.material_slots
                   if slot.material and slot.material.node_tree}, key=lambda m: m.name)


def _unnamed_attributes(scene, rig):
    """[(modifier, key, name)]: light modifier outputs the character's shaders read by name, left without an
    attribute name (Blender 5 writes no attribute then)."""
    wanted = {node.attribute_name for tree in _shader_trees(_rig_materials(scene, rig)) for node in tree.nodes
              if node.type == "ATTRIBUTE" and node.attribute_type == "GEOMETRY"}
    found = []
    for _mesh, modifier, _identifier in light_modifiers(scene, rig):
        for item in modifier.node_group.interface.items_tree:
            if getattr(item, "in_out", "") != "OUTPUT" or item.socket_type == "NodeSocketGeometry":
                continue
            if (item.name in wanted and _output_slot(modifier, item.identifier) is not None
                    and not output_attribute(modifier, item.identifier)):
                found.append((modifier, item.identifier, item.name))
    return found


def _loose_face_vectors(scene, rig):
    """[(group, object info node, group input socket name)]: inside the light modifier's group, the Object Info
    nodes that turn a base axis into one of the face vectors (FM, FR: the head's front and right; LR: the light)
    with nothing in their Object input. Measured on Nanally (Q-24.md): with them empty FM/FR/LR never move, so the
    face's SDF shadow stays half-dark whatever the light does."""
    found = []
    for _mesh, modifier, _identifier in light_modifiers(scene, rig):
        group = modifier.node_group
        if any(entry[0] == group for entry in found):
            continue
        inputs = {item.name: item.name for item in group.interface.items_tree
                  if getattr(item, "in_out", "") == "INPUT" and item.socket_type == "NodeSocketObject"}
        light = next((name for name in inputs if name.lower() in _LIGHT_SOCKET_NAMES), None)
        head = next((name for name in inputs if name.lower() in _HEAD_SOCKET_NAMES), None)
        out = next((n for n in group.nodes if n.type == "GROUP_OUTPUT"), None)
        if out is None or light is None or head is None:
            continue
        for socket in out.inputs:
            source = _FACE_VECTOR_SOURCES.get(socket.name)
            info = _object_info_behind(socket)
            if source is None or info is None or info.inputs["Object"].is_linked:
                continue
            found.append((group, info, light if source == "light" else head))
    return found


def _object_info_behind(socket):
    """The Object Info node whose Rotation turns the vector reaching `socket` (through Vector Math and Rotate)."""
    pending, seen = [socket], set()
    while pending:
        current = pending.pop()
        for link in current.links:
            node = link.from_node
            if node.as_pointer() in seen:
                continue
            seen.add(node.as_pointer())
            if node.type == "OBJECT_INFO" and link.from_socket.name == "Rotation":
                return node
            if node.type in ("VECT_MATH", "VECTOR_ROTATE", "REROUTE"):
                pending.extend(s for s in node.inputs if s.is_linked)
    return None


def _group_input_socket(group, name):
    node = next((n for n in group.nodes if n.type == "GROUP_INPUT"), None)
    if node is None:
        node = group.nodes.new("NodeGroupInput")
    return node, node.outputs.get(name)


def _face_mixes(scene, rig):
    """[(tree, factor group node, mix node)]: face groups whose own SDF face shadow (the Face Factor group) is not
    connected to the lit/shadow mix it was made for: one MIX with both colours linked and its Factor free."""
    found = []
    for tree in _shader_trees(_rig_materials(scene, rig)):
        factors = [
            n for n in tree.nodes if n.type == "GROUP" and n.node_tree and _base(n.node_tree.name) == _FACE_FACTOR
            and n.outputs and not any(o.is_linked for o in n.outputs)
        ]
        mixes = [n for n in tree.nodes if n.type == "MIX" and getattr(n, "data_type", "") == "RGBA"
                 and n.blend_type == "MIX" and not n.inputs["Factor"].is_linked
                 and n.inputs[6].is_linked and n.inputs[7].is_linked]
        if len(factors) == 1 and len(mixes) == 1:
            found.append((tree, factors[0], mixes[0]))
    return found


def _stored_light_attributes(group):
    """Light attributes a Geometry Nodes group stores itself (AKE's "Light" group: LightDirection, from LF and LC)."""
    names = set()
    for node in group.nodes:
        if node.bl_idname != "GeometryNodeStoreNamedAttribute":
            continue
        name = node.inputs["Name"]
        if not name.is_linked and "light" in (name.default_value or "").lower():
            names.add(name.default_value)
    return names


def _reads_attribute(mesh, names):
    """True when one of the mesh's shaders reads one of these geometry attributes."""
    materials = [slot.material for slot in mesh.material_slots if slot.material and slot.material.node_tree]
    return any(node.type == "ATTRIBUTE" and node.attribute_type == "GEOMETRY" and node.attribute_name in names
               for tree in _shader_trees(materials) for node in tree.nodes)


def unlit_meshes(scene, rig):
    """[(mesh, modifier to copy)]: character meshes whose shader reads a light attribute that a Geometry Nodes
    modifier on another part stores (AKE's "Light" -> LightDirection), but that lack the modifier themselves.

    Endfield setups before B-36 left it off the hair (upstream skipped hair meshes), so the hair read no light
    direction and did not turn with the light empty in the Full look: measured on Yvonne and Kay, Left vs Right
    changed 5-6 % of the hair pixels and 56-67 % of the body's."""
    meshes = pm.character_meshes(scene, [rig])
    stored = {}   # node group -> the light attributes it stores
    written = {}  # mesh -> the light attributes its own modifiers store
    source = {}   # light attribute -> a modifier (on some part) that stores it
    for mesh in meshes:
        written[mesh] = set()
        for modifier in mesh.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None:
                continue
            if group not in stored:
                stored[group] = _stored_light_attributes(group)
            written[mesh] |= stored[group]
            for name in stored[group]:
                source.setdefault(name, modifier)
    found = []
    for mesh in meshes:
        missing = sorted(set(source) - written[mesh])
        if missing and mesh.is_editable and _reads_attribute(mesh, missing):
            found.append((mesh, source[missing[0]]))
    return found


def _add_light_modifier(mesh, source):
    """Give `mesh` the light modifier `source` (another part's), right after its Armature, as the setup orders it."""
    added = mesh.modifiers.new(source.name, "NODES")
    added.node_group = source.node_group
    for item in source.node_group.interface.items_tree:
        if (getattr(item, "in_out", "") == "INPUT" and item.socket_type != "NodeSocketGeometry"
                and _modifier_value(source, item.identifier) is not None):
            _set_modifier_value(added, item.identifier, _modifier_value(source, item.identifier))
    after = max((i for i, m in enumerate(mesh.modifiers) if m.type == "ARMATURE"), default=-1) + 1
    mesh.modifiers.move(len(mesh.modifiers) - 1, after)
    return added


def light_missing(scene, rig):
    """True when the character's shader can take a light direction that is not wired: its light object is not in
    the scene, a part lacks the light modifier the others have, or the face attributes or the face shadow are not
    connected. Look then offers Use Light Direction."""
    if rig is None:
        return False
    if unlit_meshes(scene, rig):
        return True
    modifiers = light_modifiers(scene, rig)
    if not modifiers:
        return False
    for _mesh, modifier, identifier in modifiers:
        target = _modifier_value(modifier, identifier)
        if not isinstance(target, bpy.types.Object) or target.name not in scene.objects:
            return True
    return bool(_unnamed_attributes(scene, rig) or _loose_face_vectors(scene, rig) or _face_mixes(scene, rig))


def _character_collection(scene, rig):
    for collection in rig.users_collection:
        if collection.name in bpy.data.collections and not collection.name.lower().startswith("wgt"):
            return collection
    return scene.collection


def prepare_light(scene, rig):
    """Give the character's shader its light direction back (see the section comment). Returns what changed, as
    short phrases; [] when nothing needed it. Undo (Ctrl+Z) takes it back; Front keeps the light as it was."""
    changed = []
    record = json.loads(rig.get(_LIGHT_RECORD, "{}") or "{}")
    unlit = unlit_meshes(scene, rig)
    for mesh, source in unlit:
        _add_light_modifier(mesh, source)
    if unlit:
        changed.append("light on every part")
        record["meshes"] = sorted(set(record.get("meshes", [])) | {mesh.name for mesh, _source in unlit})
    modifiers = light_modifiers(scene, rig)
    if not modifiers:
        if changed:  # AKE: its light group has no object input, the empty is read inside it
            light = pm.light_of(scene, rig)
            record.update({"schema": 1, "light": light.name if light is not None else ""})
            rig[_LIGHT_RECORD] = json.dumps(record, sort_keys=True)
        return changed
    light = next((target for _m, modifier, identifier in modifiers
                  for target in [_modifier_value(modifier, identifier)] if isinstance(target, bpy.types.Object)), None)
    if light is None:
        light = bpy.data.objects.new(_LIGHT_EMPTY, None)
        light.empty_display_type = "SINGLE_ARROW"
        light.rotation_euler = _YH_LIGHT_ROTATION
        head = max((bone.tail_local for bone in rig.data.bones), key=lambda v: v.z, default=None)
        light.location = rig.matrix_world @ head if head is not None else rig.matrix_world.translation
        record["created"] = True
        changed.append("light direction made")
    if light.name not in scene.objects:
        _character_collection(scene, rig).objects.link(light)
        changed.append("light direction in the scene")
    for mesh, modifier, identifier in modifiers:
        if _modifier_value(modifier, identifier) != light:
            _set_modifier_value(modifier, identifier, light)
            mesh.update_tag()
    named = _unnamed_attributes(scene, rig)
    for modifier, identifier, name in named:
        _output_slot(modifier, identifier).attribute_name = name
        modifier.id_data.update_tag()
    if named:
        changed.append("face light attributes")
        record["attributes"] = sorted({name for _m, _k, name in named})
    loose = _loose_face_vectors(scene, rig)
    for group, info, input_name in loose:
        _node, socket = _group_input_socket(group, input_name)
        if socket is not None:
            group.links.new(socket, info.inputs["Object"])
    if loose:
        for mesh, _modifier, _identifier in light_modifiers(scene, rig):
            mesh.update_tag()
        changed.append("face directions")
        record["vectors"] = sorted({"%s<-%s" % (info.name, name) for _g, info, name in loose})
    wired = _face_mixes(scene, rig)
    for tree, factor, mix in wired:
        tree.links.new(factor.outputs[0], mix.inputs["Factor"])
    if wired:
        changed.append("face shadow")
        record["faces"] = sorted({tree.name for tree, _f, _m in wired})
    added = [tree.name for tree in _rim_candidates(scene, rig) if _add_rim(tree)]
    if added:
        changed.append("rim light")
        record["rims"] = sorted(set(record.get("rims", [])) | set(added))
    for tree in rim_trees(scene):
        _rim_colour(tree, tuple(scene.ky_look_color))
        _rim_strength(tree, scene.ky_look_rim)
    if changed:
        record.update({"schema": 1, "light": light.name})
        rig[_LIGHT_RECORD] = json.dumps(record, sort_keys=True)
    return changed


# ---------------------------------------------------------------- rim light (Q-24, SETUP-15)
def _dot_group(tree):
    return next((n for n in tree.nodes if n.type == "GROUP" and n.node_tree
                 and all(n.outputs.get(name) is not None for name in _DOT_OUTPUTS)), None)


def _colour_output(tree):
    """The group output socket carrying the shaded colour (the first linked colour socket)."""
    out = next((n for n in tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output), None)
    if out is None:
        return None
    return next((s for s in out.inputs if s.is_linked and s.type == "RGBA"), None)


def _rim_candidates(scene, rig):
    """Shader groups the character's materials use directly that have NTE's light vectors (N.V, L, V) inside and
    put out a colour: the rim goes on top of that colour, once per shared group."""
    found = []
    for material in _rig_materials(scene, rig):
        for node in _group_nodes(material):
            tree = node.node_tree
            if tree not in found and _dot_group(tree) is not None and _colour_output(tree) is not None:
                found.append(tree)
    return found


def rim_trees(scene):
    """Shader groups of this scene's characters that have Look's rim."""
    return [tree for tree in _shader_trees(_materials(scene)) if tree.nodes.get(_RIM + " Add") is not None]


def _add_rim(tree):
    """Add the rim nodes to one group (once). The rim is plain colour math on the group's colour: no Shader-to-RGB."""
    if tree.nodes.get(_RIM + " Add") is not None:
        return False
    socket = _colour_output(tree)
    dot = _dot_group(tree)
    if socket is None or dot is None:
        return False
    nodes, links = tree.nodes, tree.links
    out = socket.node
    x, y = out.location.x - 260, out.location.y - 260

    def node(kind, name, dx, dy, **settings):
        made = nodes.new(kind)
        made.name = made.label = "%s %s" % (_RIM, name)
        made.location = (x + dx, y + dy)
        for key, value in settings.items():
            setattr(made, key, value)
        return made

    grazing = node("ShaderNodeMath", "Grazing", -800, 0, operation="SUBTRACT")
    grazing.inputs[0].default_value = 1.0
    links.new(dot.outputs["NdotV"], grazing.inputs[1])
    edge = node("ShaderNodeMapRange", "Edge", -620, 0, interpolation_type="SMOOTHSTEP")
    links.new(grazing.outputs[0], edge.inputs["Value"])
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = RIM_EDGE
    toward = node("ShaderNodeVectorMath", "Toward Camera", -800, -200, operation="DOT_PRODUCT")
    links.new(dot.outputs["L"], toward.inputs[0])
    links.new(dot.outputs["V"], toward.inputs[1])
    behind = node("ShaderNodeMath", "Behind", -620, -200, operation="MULTIPLY", use_clamp=True)
    links.new(toward.outputs["Value"], behind.inputs[0])
    behind.inputs[1].default_value = -1.0   # light behind the character, shining toward the camera
    mask = node("ShaderNodeMath", "Mask", -440, -80, operation="MULTIPLY")
    links.new(edge.outputs[0], mask.inputs[0])
    links.new(behind.outputs[0], mask.inputs[1])
    strength = node("ShaderNodeMath", "Strength", -260, -80, operation="MULTIPLY", use_clamp=True)
    links.new(mask.outputs[0], strength.inputs[0])
    strength.inputs[1].default_value = 1.0
    add = node("ShaderNodeMix", "Add", -60, 60, data_type="RGBA", blend_type="ADD")
    links.new(strength.outputs[0], add.inputs["Factor"])
    links.new(socket.links[0].from_socket, add.inputs[6])
    add.inputs[7].default_value = (1.0, 1.0, 1.0, 1.0)
    links.new(add.outputs[2], socket)
    return True


def _rim_colour(tree, colour):
    add = tree.nodes.get(_RIM + " Add")
    if add is not None:
        add.inputs[7].default_value = tuple(colour[:3]) + (1.0,)


def _rim_strength(tree, value):
    strength = tree.nodes.get(_RIM + " Strength")
    if strength is not None:
        strength.inputs[1].default_value = value


def set_rim(scene, value):
    """Rim light strength on every character that has Look's rim. Returns how many groups changed."""
    trees = rim_trees(scene)
    for tree in trees:
        _rim_strength(tree, value)
    return len(trees)


# ---------------------------------------------------------------- viewport compositor (Q-24, SETUP-12)
# Nodes that only carry the render through; a compositor made of nothing else changes no pixel.
_PASS_THROUGH = {"R_LAYERS", "GROUP_INPUT", "GROUP_OUTPUT", "COMPOSITE", "VIEWER", "REROUTE", "FRAME"}


def game_compositor(scene):
    """True when the scene's renders go through a game's post-process (WuWa and NTE: GranTurismoWrapper and bloom,
    Endfield: AKE's tree): compositing on, and a compositor group that does more than pass the render through."""
    if scene is None or not scene.render.use_compositing:
        return False
    group = getattr(scene, "compositing_node_group", None)
    return group is not None and any(node.type not in _PASS_THROUGH for node in group.nodes)


def viewport_compositor(scene):
    """What a 3D view showing `scene` should use: "DISABLED" in Fast preview (it costs GPU time on a 4 GB card),
    "CAMERA" in Full look when a game compositor exists, so the camera view looks like F12; None leaves the view as
    the user set it."""
    if pm.is_enabled(scene):
        return "DISABLED"
    return "CAMERA" if game_compositor(scene) else None


# On a screen (an ID, so it is saved with the file), JSON: {"seen": true, "saved": {"<area>/<space>": value},
# "at": {"<area>/<space>": "<view pointer>"}}, the compositor setting each 3D view had when Fast preview turned it off
# (merged review #1, #2). A 3D view cannot hold a custom property, so the value is filed by the view's place on the
# screen, and "at" names the view that was there. While Blender runs the value goes back to that view wherever it is
# now (splitting, joining or swapping areas, or giving an area another editor, moves views to other places: LOW 5,
# review 26 Nov); a file just opened drops "at" (_on_load), its places are exactly the ones saved.
_VIEW_RECORD = "ky_view_compositor"
_COMPOSITOR_VALUES = ("DISABLED", "CAMERA", "ALWAYS")


def _view_record(screen):
    text = screen.get(_VIEW_RECORD)
    return json.loads(text) if isinstance(text, str) and text else {}


def _views(screen):
    """(place, view pointer, shading) of every 3D view on the screen; the place is (area, space) on the screen."""
    for area_index, area in enumerate(screen.areas):
        for space_index, space in enumerate(area.spaces):
            shading = getattr(space, "shading", None) if space.type == "VIEW_3D" else None
            if shading is not None:
                yield "%d/%d" % (area_index, space_index), str(space.as_pointer()), shading


def match_saved(record, views):
    """{view pointer: the value Fast preview kept for that view} for views [(place, pointer)] of the screen. With
    "at" (written while Blender runs) a value belongs to the view it was taken from, found by its pointer: a view that
    moved keeps its own value and the view now at its old place gets none. Without it (a file just opened, or a record
    from before LOW 5) the places are the ones saved."""
    saved = {place: value for place, value in (record.get("saved") or {}).items() if value in _COMPOSITOR_VALUES}
    at = record.get("at")
    if not isinstance(at, dict):
        return {pointer: saved[place] for place, pointer in views if place in saved}
    by_view = {str(at[place]): value for place, value in saved.items() if place in at}
    return {pointer: by_view[pointer] for _place, pointer in views if pointer in by_view}


def forget_view_pointers():
    """A file was opened: the views' pointers in each screen's record belong to the Blender that saved it."""
    for screen in bpy.data.screens:
        record = _view_record(screen)
        if "at" in record:
            del record["at"]
            screen[_VIEW_RECORD] = json.dumps(record, sort_keys=True)


def sync_viewport_compositor(scene=None, *, adopt=None):
    """Set the viewport compositor of every 3D view that shows `scene` (each window's own scene when None).

    Fast preview turns each view's compositor off and keeps what the view had (on its screen, so it lasts through
    saving and opening the file; while Blender runs it follows the view when areas are split, joined or swapped, see
    match_saved). Full look gives each view that value back, unless the user changed the view in the meantime (then
    the user's choice stays). With the game's compositor, a view that is off for its own reasons (not turned off by
    Fast preview) gets the camera-view compositor (Q-24) only when the game's compositor has just
    appeared (a setup, an append; `adopt` True, or when None: the scene was last seen without it) or when Animate
    meets the screen for the first time (a file from before this record). So a user's own Disabled stays through
    switches and file opens, and a view set to Always keeps it. Returns how many views changed. Without windows (a
    background run) nothing changes."""
    changed = 0
    manager = getattr(bpy.context, "window_manager", None)
    for window in (manager.windows if manager else ()):
        shown = window.scene
        if scene is not None and shown != scene:
            continue
        before = _SEEN.get(shown.as_pointer())
        fast, game = _SEEN[shown.as_pointer()] = _view_state(shown)
        appeared = game and (before is None or not before[1]) if adopt is None else bool(adopt)
        screen = window.screen
        record = _view_record(screen)
        first = not record.get("seen")
        camera = game and (appeared or first)   # Q-24's choice for a Disabled view
        views = list(_views(screen))
        kept = match_saved(record, [(place, pointer) for place, pointer, _shading in views])
        saved, at = {}, {}   # written again from the views there are now: a view that is gone takes its value along
        for place, pointer, shading in views:
            now = shading.use_compositor
            value = kept.get(pointer)
            if fast:
                if value is None:   # a later Fast preview sync must not overwrite the value from before it
                    value = "CAMERA" if camera and now == "DISABLED" else now
                elif camera and value == "DISABLED":
                    value = "CAMERA"   # the game's compositor came while Fast preview was on
                saved[place], at[place] = value, pointer
                wanted = "DISABLED"
            elif value is not None:
                if now != "DISABLED":
                    wanted = now   # changed by the user in Fast preview: theirs stays
                else:
                    wanted = "CAMERA" if camera and value == "DISABLED" else value
            elif camera and now == "DISABLED":
                wanted = "CAMERA"
            else:
                wanted = now
            if wanted != now:
                shading.use_compositor = wanted
                changed += 1
        text = json.dumps({"seen": True, "saved": saved, "at": at}, sort_keys=True)
        if screen.get(_VIEW_RECORD) != text:
            screen[_VIEW_RECORD] = text
    return changed


def _sync_logged(scene=None, *, adopt=None):
    try:
        return sync_viewport_compositor(scene, adopt=adopt)
    except Exception as error:  # following the switch must never break the switch itself; the error is logged
        activity.log_exception(bpy.context, "Look: the viewport compositor could not follow Full look / Fast "
                                            "preview", error)
        return 0


# What each scene showed the last time it was looked at: (Fast preview on, game compositor there). The views follow
# a change of either, never anything else, so a user's own choice stays until the next switch. Watched from
# depsgraph_update_post: the switch writes scene.ky_perf_enabled from Python, which the message bus does not report
# (measured in q24_viewport_windowed.py: 0 notifications).
_SEEN = {}


def _view_state(scene):
    return (pm.is_enabled(scene), game_compositor(scene))


@persistent
def _on_depsgraph(scene, _depsgraph=None):
    key, state = scene.as_pointer(), _view_state(scene)
    before = _SEEN.get(key)
    if before == state:
        return
    _SEEN[key] = state
    if before is not None:   # only a game compositor that has just appeared may switch a Disabled view to Camera
        _sync_logged(scene, adopt=state[1] and not before[1])


@persistent
def _on_load(*_args):
    """A file opened: its views may have been saved in Fast preview, or before Q-24 (a screen Animate has not met).
    A view the user set to Disabled stays Disabled (merged review #2)."""
    _SEEN.clear()
    forget_view_pointers()   # the screens are as they were saved: their places hold the views
    for scene in bpy.data.scenes:
        _SEEN[scene.as_pointer()] = _view_state(scene)
    _sync_logged(adopt=False)


def eye_materials(scene):
    found = []
    for material in _materials(scene):
        groups = {_base(node.node_tree.name) for node in _group_nodes(material)}
        if any(g in _EYE_GROUP_INPUTS for g in groups) or (
                _EYE_MATERIAL.search(material.name) and not _NOT_EYE.search(material.name)):
            found.append(material)
    return found


def _glow(material, strength):
    """Add (or update) an emission in the eye texture's colour on top of the material's shader."""
    tree = material.node_tree
    add, emission = (tree.nodes.get(name) for name in _GLOW_NODES)
    if strength <= 0.0 and add is None:
        return False
    if add is None:
        output = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        if output is None or not output.inputs["Surface"].is_linked:
            return False
        source = output.inputs["Surface"].links[0].from_socket
        add = tree.nodes.new("ShaderNodeAddShader")
        add.name = add.label = _GLOW_NODES[0]
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.name = emission.label = _GLOW_NODES[1]
        add.location = (output.location.x - 180, output.location.y)
        emission.location = (output.location.x - 380, output.location.y - 160)
        tree.links.new(source, add.inputs[0])
        tree.links.new(emission.outputs[0], add.inputs[1])
        tree.links.new(add.outputs[0], output.inputs["Surface"])
        image = None
        for group in _group_nodes(material):
            for name in _BASE_COLOUR_INPUTS:
                socket = group.inputs.get(name)
                image = _colour_source(socket) if socket is not None else None
                if image is not None:
                    break
            if image is not None:
                break
        if image is None:
            texture = next((n for n in tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
            image = texture.outputs[0] if texture else None
        if image is not None:
            tree.links.new(image, emission.inputs["Color"])
    emission.inputs["Strength"].default_value = strength
    return True


def set_eye_glow(scene, strength):
    changed = 0
    for material in _materials(scene):
        for node in _group_nodes(material):
            names = list(_EYE_INPUTS) + list(_EYE_GROUP_INPUTS.get(_base(node.node_tree.name), ()))
            for name in names:
                changed += _set_scaled(material, node, name, strength)
    extra = max(strength - 1.0, 0.0) * _GLOW_PER_STEP
    for material in eye_materials(scene):
        changed += _glow(material, extra)
    return changed


def supported(scene):
    """What this scene's characters let Look change: {"outline", "light", "eyes"}."""
    found = set()
    if outline_modifiers(scene):
        found.add("outline")
    materials = _materials(scene)
    if _uses_wuwa_global(scene) or any(
            _colour_source(node.inputs[name]) is not None for m in materials for node in _group_nodes(m)
            for name in _BASE_COLOUR_INPUTS if name in node.inputs) or any(
            n.name.startswith(_TINT_NODE) for m in materials for n in m.node_tree.nodes):
        found.add("light")
    if eye_materials(scene):
        found.add("eyes")
    return found


def apply(scene):
    """Apply every Look setting of the scene."""
    set_outline(scene, scene.ky_look_outline)
    set_light(scene, tuple(scene.ky_look_color), scene.ky_look_brightness)
    set_eye_glow(scene, scene.ky_look_eye_glow)
    set_rim(scene, scene.ky_look_rim)


def apply_changed(scene):
    """Apply the Look settings that differ from the setup's own look, e.g. to a character that was just set up
    (S1-10, SETUP-V2). Settings still as set up are left alone: Outline on would show outlines a setup hid on
    purpose. Returns the names of what was applied."""
    applied = []
    if not scene.ky_look_outline:
        set_outline(scene, False)
        applied.append("no outline")
    colour, brightness = tuple(scene.ky_look_color), scene.ky_look_brightness
    if abs(brightness - 1.0) > 1e-6 or any(abs(c - 1.0) > 1e-6 for c in colour):
        set_light(scene, colour, brightness)
        preset = scene.ky_look_preset
        applied.append("%s light" % preset.title() if preset != "NEUTRAL" else "light colour")
    if abs(scene.ky_look_eye_glow - 1.0) > 1e-6:
        set_eye_glow(scene, scene.ky_look_eye_glow)
        applied.append("eye glow %.1f" % scene.ky_look_eye_glow)
    if abs(scene.ky_look_rim - 1.0) > 1e-6 and set_rim(scene, scene.ky_look_rim):
        applied.append("rim %.1f" % scene.ky_look_rim)
    if sync_viewport_compositor(scene):  # the setup may have just made the game's compositor
        applied.append("viewport post-process")
    return applied


# ---------------------------------------------------------------- Blender glue
# Several settings change together (a preset, Reset Look). While that happens their own update
# functions stay quiet and the result is applied once. (In Blender 5, scene["prop"] no longer
# writes a bpy.props property, so the values have to be set normally.)
_quiet = {"on": False}


def _update_outline(scene, _context=None):
    if not _quiet["on"]:
        set_outline(scene, scene.ky_look_outline)


def _update_light(scene, _context=None):
    if not _quiet["on"]:
        set_light(scene, tuple(scene.ky_look_color), scene.ky_look_brightness)


def _update_eyes(scene, _context=None):
    if not _quiet["on"]:
        set_eye_glow(scene, scene.ky_look_eye_glow)


def _update_rim(scene, _context=None):
    if not _quiet["on"]:
        set_rim(scene, scene.ky_look_rim)


def _set_quietly(scene, **values):
    _quiet["on"] = True
    try:
        for name, value in values.items():
            setattr(scene, name, value)
    finally:
        _quiet["on"] = False


def _update_preset(scene, _context=None):
    if _quiet["on"]:
        return
    colour, brightness = PRESETS[scene.ky_look_preset]
    _set_quietly(scene, ky_look_color=colour, ky_look_brightness=brightness)
    set_light(scene, colour, brightness)


class KYOUSHVI_OT_ResetLook(Operator):
    bl_idname = "kyoushvi.reset_look"
    bl_label = "Reset Look"
    bl_description = ("Put the outline, the light (colour, brightness and direction) and the eye glow back to "
                      "how the setup made them")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        _set_quietly(scene, ky_look_outline=True, ky_look_color=(1.0, 1.0, 1.0), ky_look_brightness=1.0,
                     ky_look_eye_glow=1.0, ky_look_preset="NEUTRAL", ky_look_rim=1.0)
        apply(scene)
        if getattr(scene, "ky_shot_light", "FRONT") != "FRONT":
            scene.ky_shot_light = "FRONT"  # shot_extras turns the lights back to the setup's direction
        self.report({"INFO"}, "Look reset")
        return {"FINISHED"}


class KYOUSHVI_OT_UseLightDirection(Operator):
    bl_idname = "kyoushvi.use_light_direction"
    bl_label = "Use Light Direction"
    bl_description = ("Let Front, Left, Right and Back turn this character's light. Its shader can take a light "
                      "direction, but the setup left it unplugged: this plugs back the shader's own light object "
                      "(on every part, hair too), face shadow and a rim light for Back. Ctrl+Z takes it back")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return light_missing(context.scene, pm.current_rig(context))

    def execute(self, context):
        rig = pm.current_rig(context)
        changed = prepare_light(context.scene, rig)
        if not changed:
            self.report({"INFO"}, "%s's light direction was already plugged in" % rig.name)
            return {"CANCELLED"}
        if getattr(context.scene, "ky_shot_light", "FRONT") != "FRONT":
            from setup_wizard.kyoushvi import shot_extras
            shot_extras.set_light(context.scene, context.scene.ky_shot_light)
        self.report({"INFO"}, "Light direction on %s: %s · Ctrl+Z" % (rig.name, ", ".join(changed)))
        return {"FINISHED"}


def draw(layout, context):
    scene = context.scene
    able = supported(scene)
    row = layout.row(align=True)  # Reset Look is the X in the Look section's header
    row.prop(scene, "ky_look_outline", text="Outline", toggle=True, icon="MOD_SOLIDIFY")
    if "outline" not in able:
        row.enabled = False
    box = layout.box()
    box.label(text="Light", icon="LIGHT_SUN")
    if "light" in able:
        box.row(align=True).prop(scene, "ky_look_preset", expand=True)
        column = box.column(align=True)
        column.prop(scene, "ky_look_brightness", text="Tint", slider=True)
        column.prop(scene, "ky_look_color", text="")
    else:
        activity.draw_wrapped(box, context, "INFO", "This character's shader has no light controls")
    if hasattr(scene, "ky_shot_light"):
        from setup_wizard.kyoushvi import shot_extras
        rig = pm.current_rig(context)
        if rig is not None and light_missing(scene, rig):
            box.operator(KYOUSHVI_OT_UseLightDirection.bl_idname, icon="LIGHT_SUN")
        row = box.row(align=True)
        row.prop(scene, "ky_shot_light", expand=True)
        if rig is not None and not shot_extras.light_objects(scene, rig):
            row.enabled = False
        if rim_trees(scene):
            box.prop(scene, "ky_look_rim", slider=True)
    row = layout.row()
    row.prop(scene, "ky_look_eye_glow", slider=True)
    row.enabled = "eyes" in able


_CLASSES = (KYOUSHVI_OT_ResetLook, KYOUSHVI_OT_UseLightDirection)
_SCENE_PROPERTIES = {
    "ky_look_outline": bpy.props.BoolProperty(
        name="Outline", default=True, update=_update_outline,
        description="Show or hide the character's outline (in the viewport and in renders)"),
    "ky_look_preset": bpy.props.EnumProperty(
        name="Light Preset", default="NEUTRAL", update=_update_preset,
        description="Quick light colour and brightness",
        items=[("NEUTRAL", "Neutral", "As the setup made it"), ("WARM", "Warm", "Golden, like late afternoon"),
               ("COOL", "Cool", "Bluish daylight"), ("NIGHT", "Night", "Dim blue moonlight"),
               ("STUDIO", "Studio", "Bright, clean light")]),
    "ky_look_brightness": bpy.props.FloatProperty(  # named Brightness before Q-24; the identifier stays for old files
        name="Tint", default=1.0, min=0.0, max=TINT_MAX, update=_update_light,
        description=("How strongly the light colour tints the character's textures: below 1 darker, above 1 a "
                     "little brighter (1.3 at most). It changes every colour evenly; the light's direction "
                     "(Front, Left, Right, Back) is what makes a lit and a shadow side")),
    "ky_look_color": bpy.props.FloatVectorProperty(
        name="Light Colour", subtype="COLOR", size=3, min=0.0, max=1.0, default=(1.0, 1.0, 1.0),
        update=_update_light, description="Colour of the light on the character. White is as the setup made it"),
    "ky_look_eye_glow": bpy.props.FloatProperty(
        name="Eye Glow", default=1.0, min=0.0, max=5.0, update=_update_eyes,
        description="How much the eyes shine. 1 is as the setup made it, 0 turns the glow off"),
    "ky_look_rim": bpy.props.FloatProperty(
        name="Rim", default=1.0, min=0.0, max=2.0, update=_update_rim,
        description=("How bright the outline of light is when the light comes from behind (Back). It only shows "
                     "where the light shines toward the camera, so Front looks as set up. 0 turns it off")),
}


def _tint_too_strong(scene):
    """True when the scene's Tint, or what Look wrote into its nodes, is above TINT_MAX (a file from before Q-24,
    when Brightness went up to 3)."""
    if scene.ky_look_brightness > TINT_MAX + 1e-6:
        return True
    for group in wuwa_light_groups(scene):
        node = group.nodes.get(_MULTIPLY_NODE % _WUWA_LIGHT_OUTPUTS[1])  # ambient: the strength alone
        if node is not None and max(node.inputs[7].default_value[:3]) > TINT_MAX + 1e-6:
            return True
    for material in _tinted_materials(scene):
        for node in material.node_tree.nodes:
            if node.name.startswith(_TINT_NODE) and max(node.inputs[7].default_value[:3]) > TINT_MAX + 1e-6:
                return True  # colour <= 1, so a channel above the cap means a strength above it
    return False


def _cap_tint(scene, _fresh=None):
    """Migrate step "look tint": bring a Brightness saved above TINT_MAX down to it, nodes included. Returns 1 when
    the scene changed."""
    if not hasattr(scene, "ky_look_brightness") or not _tint_too_strong(scene):
        return 0
    # Above the cap in the slider or in the nodes: either way the user asked for more than TINT_MAX.
    _set_quietly(scene, ky_look_brightness=TINT_MAX)
    set_light(scene, tuple(scene.ky_look_color), TINT_MAX)
    return 1


_TINT_STEP = "look tint"


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    from setup_wizard.kyoushvi import migrate
    migrate.add_step(_TINT_STEP, _cap_tint, lambda n: "light tint capped at %.1f in %d scene%s" % (
        TINT_MAX, n, "" if n == 1 else "s"), scene=True)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if _on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)


def unregister():
    for handlers, handler in ((bpy.app.handlers.load_post, _on_load),
                              (bpy.app.handlers.depsgraph_update_post, _on_depsgraph)):
        if handler in handlers:
            handlers.remove(handler)
    _SEEN.clear()
    from setup_wizard.kyoushvi import migrate
    migrate.remove_step(_TINT_STEP)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
