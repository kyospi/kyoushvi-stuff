# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Performance Mode: one scene-wide switch that makes every set-up character light to play back.

What it changes, and only for the viewport:
- each character mesh gets a Geometry Nodes modifier that swaps its materials for
  emission-only versions showing the base texture. Material slots are never edited and the
  modifier is off for renders, so renders always use the full look;
- when the character has a light empty (shot_extras.light_objects: "Light", "Light Direction"), those light
  materials get a two-tone toon term from it (B-36): the base texture where the light reaches, the base
  texture times SHADOW_TINT where it does not, split by dot(world normal, light direction). The direction is
  the empty's -Z axis, the axis the games' shaders read (AKE: LightDirection = LC - LF, LF on the empty's +Z;
  Light Vectors: the empty's rotation applied to (0, 0, -1)). It reaches the materials through drivers on one
  shared node group per light (LIGHT_GROUP_NAME), so moving, rotating or animating the empty updates the
  viewport live. Without a light empty (NTE before Use Light Direction) the light materials stay flat;
- outline and other heavy modifiers are hidden in the viewport;
- Simplify and frame dropping are switched on for the scene, EEVEE shadows and ray tracing are
  off for the viewport (put back for every render and every save);
- Lock Interface is on, so an F12 render never runs while the viewport reads the same data
  (render handlers write the scene from the render thread) and the viewport's memory is freed
  for the render.
Everything it touches is written to a snapshot on the scene and restored from there. Objects in
the snapshot are found by an id stamped on them (ID_PROP), so renaming or duplicating a mesh
while the mode is on is safe; their modifiers are found by persistent_uid.

The optional 1K texture limit is a Blender preference, not scene data (S1-90). While it is
applied, the user's own value is kept in this session's memory and noted in
<config>/animate/fast_preview.json. Every render and every save gets the user's value and the
limit comes back afterwards; loading a file, undo, redo, unregistering and quitting Blender put the
user's value back whenever no scene asks for the limit. The note is only for the next session:
when this one saved its preferences while the limit was applied and then crashed, or quit without
saving them again. (Animate's add-on preferences cannot hold it: in Blender 5.2 they take no
custom properties, and their class is upstream code.)

Spec: docs/kyoushvi/specs/F1.2.md, docs/kyoushvi/specs/S1-90.md.
"""
import functools
import json
import os
import time
import uuid

import bpy

from setup_wizard.kyoushvi import activity, character, paths

GAME_KEY = "gacha_game"  # stamped on the rig by every game's setup
MODIFIER_NAME = "KY Performance Materials"
LOW_PREFIX = "KY_Low_"
TEXTURE_LIMIT = "CLAMP_1024"
ID_PROP = "ky_perf_id"  # Object property (performance_mode_ui registers it): the mesh's key in the snapshot
RECORD_FILE = "fast_preview.json"  # in <config>/animate: the user's own texture size, for the next session

LIGHT_GROUP_NAME = "KY Fast Light"  # shader group with the toon term, one per light empty (B-36)
LIGHT_NODE = "Light Direction"      # Combine XYZ in that group: X, Y, Z driven by the empty's -Z axis
# Shadow side of the toon term: the base texture times this colour (a soft lavender, like the games' shadow ramps).
SHADOW_TINT = (0.72, 0.66, 0.80)
# Half-width of the soft step around dot(N, L) = 0, where the games' toon ramps put the shadow edge.
LIGHT_RAMP = 0.05

_GROUP_TAG = "ky_perf_group"    # on the override node group and the light group: the snapshot id (True before S1-90)
_SOURCE_TAG = "ky_perf_source"  # on a light material: the name of the material it stands in for
_OWNER_TAG = "ky_perf_owner"    # on a light material: the snapshot id
_OUTLINE_WORDS = ("outline", "描边")  # matches look.py's outline modifier detection (X-02)
FULL_VP_STATE_PROP = "ky_full_vp_state"
FULL_VP_PROPS = (
    "ky_full_vp_outlines",
    "ky_full_vp_vectors",
    "ky_full_vp_shadows",
    "ky_full_vp_raytracing",
    "ky_full_vp_compositor",
)

# Modifiers that cost time every frame and that a base-color preview does not need.
HEAVY_MODIFIER_TYPES = frozenset({
    "NODES", "SOLIDIFY", "SUBSURF", "MULTIRES", "CLOTH", "SOFT_BODY", "COLLISION",
    "PARTICLE_SYSTEM", "PARTICLE_INSTANCE", "CORRECTIVE_SMOOTH", "SMOOTH", "LAPLACIANSMOOTH",
    "DATA_TRANSFER", "NORMAL_EDIT", "WEIGHTED_NORMAL", "BEVEL", "DISPLACE", "FLUID",
    "DYNAMIC_PAINT", "EXPLODE", "OCEAN",
})

# Render settings in the snapshot. Lock Interface only acts while a render runs; the rest is
# Simplify, which renders do not see while its render-side values stay neutral.
_SCENE_RENDER_SETTINGS = (
    "use_simplify", "simplify_subdivision", "simplify_subdivision_render",
    "simplify_child_particles", "simplify_child_particles_render", "use_lock_interface",
)

# EEVEE settings that are switched off for the viewport only. They have no viewport-only switch,
# so apply_render_look() puts them back for renders and for saving. Measured on an RTX 3050 with
# one character playing in Rendered view: shadows on 18 fps, shadows off 88 fps (F1.2). Ray
# tracing off (S1-90, same laptop, Fast preview): Changli 42.2 -> 44.0 fps, 42.8 -> 44.8 with a
# glossy floor; Nanally 16.2 -> 16.8 (16.7 -> 16.4 with the floor). Small, mostly within noise
# (docs/kyoushvi/specs/S1-90.md); renders and saves get the scene's own value back.
_EEVEE_VIEWPORT_OFF = ("use_shadows", "use_raytracing")

# gl_texture_limit identifiers by the largest texture size they allow.
_LIMIT_SIZES = {"CLAMP_OFF": float("inf"), "CLAMP_8192": 8192, "CLAMP_4096": 4096, "CLAMP_2048": 2048,
                "CLAMP_1024": 1024, "CLAMP_512": 512, "CLAMP_256": 256, "CLAMP_128": 128}
_SESSION_STARTED = time.time()
_limit = {"original": "", "suspended": False}  # the user's own value while the limit is applied


def is_enabled(scene):
    return bool(getattr(scene, "ky_perf_enabled", False))


def _state(scene):
    raw = getattr(scene, "ky_perf_state", "")
    return json.loads(raw) if raw else {}


def summary(scene):
    """Counts from the last time the mode was switched on, or {} when it is off."""
    return _state(scene).get("summary", {})


# Which character the buttons work on lives in character.py since S1-04; these names stay for the callers.
CHARACTER_PROP = character.CHARACTER_PROP  # Scene: the character picked in the Animate panel (animate_ui)


def find_characters(scene):
    """Rigs produced by a Gacha Setup run (any game), hidden ones too: Fast preview works on the whole scene."""
    return character.all_rigs(scene)


def is_character(obj):
    return character.is_character(obj)


def rig_of(obj, rigs):
    """The character rig `obj` belongs to: the rig itself, or the rig a mesh is deformed by."""
    return character.rig_of(obj, rigs)


def scene_rig(scene, view_layer=None):
    """The character every Animate feature works on, or None (spec R2): character.scene_rig()."""
    return character.scene_rig(scene, view_layer)


def current_rig(context):
    """What Walk, Bounce, Magic, Face, Shot and the rest work on: character.current()."""
    return character.current(context)


def character_meshes(scene, rigs):
    rigs = set(rigs)
    return [obj for obj in scene.objects if obj.type == "MESH"
            and any(m.type == "ARMATURE" and m.object in rigs for m in obj.modifiers)]


# ---------------------------------------------------------------- light materials
def _base_texture(material):
    # Upstream already traces a material's base-color image for its own Animate Mode.
    from setup_wizard.genshin_animate_mode import _find_diffuse_image
    return _find_diffuse_image(material)


def _make_low_material(material, owner, light_group=None):
    """Emission-only stand-in for `material`, or None when it should keep its own look. `light_group()`, called
    only when the stand-in is made, gives the shared toon-term group the base texture goes through (B-36), or None."""
    if material.node_tree is None or material.surface_render_method == "BLENDED":
        return None
    image = _base_texture(material)
    if image is None:
        return None
    light_group = light_group() if light_group is not None else None
    low = bpy.data.materials.new(LOW_PREFIX + material.name)
    low[_SOURCE_TAG] = material.name
    low[_OWNER_TAG] = owner
    if low.node_tree is None:
        low.use_nodes = True
    tree = low.node_tree
    tree.nodes.clear()
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    emission = tree.nodes.new("ShaderNodeEmission")
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    colour = texture.outputs["Color"]
    if light_group is not None:
        lit = tree.nodes.new("ShaderNodeGroup")
        lit.node_tree = light_group
        tree.links.new(colour, lit.inputs[0])
        colour = lit.outputs[0]
    tree.links.new(colour, emission.inputs["Color"])
    tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return low


def light_of(scene, rig):
    """The light empty the character's toon shader reads, or None (NTE before Use Light Direction)."""
    from setup_wizard.kyoushvi import shot_extras  # shot_extras imports this module
    lights = shot_extras.light_objects(scene, rig)
    return lights[0] if lights else None


def _drive_light_direction(group, light):
    """Drive the group's light direction with the empty's world -Z axis: one driver per component.

    RNA paths index matrix_world column first, so "matrix_world[2][i]" is row i of the Z column (Python's
    matrix_world[i][2]). The variable reads the final world matrix, so a parent, a constraint or keyframes on the
    empty move the light too. "-z" is a simple expression: it runs without Python, with Auto Run off too."""
    for index, socket in enumerate(group.nodes[LIGHT_NODE].inputs[:3]):
        driver = socket.driver_add("default_value").driver
        driver.type = "SCRIPTED"
        variable = driver.variables.new()
        variable.name = "z"
        variable.type = "SINGLE_PROP"
        variable.targets[0].id_type = "OBJECT"
        variable.targets[0].id = light
        variable.targets[0].data_path = "matrix_world[2][%d]" % index
        driver.expression = "-z"


def _make_light_group(light, owner):
    """Shader group: colour in, colour times (SHADOW_TINT .. white) by the light on the surface out (B-36).

    lit = smoothstep(-LIGHT_RAMP, LIGHT_RAMP, dot(N, L)); out = colour * mix(SHADOW_TINT, 1, lit). Eight nodes,
    four of them math, shared by every light material of the character."""
    group = bpy.data.node_groups.new(LIGHT_GROUP_NAME, "ShaderNodeTree")
    group[_GROUP_TAG] = owner
    group.interface.new_socket("Color", in_out="INPUT", socket_type="NodeSocketColor")
    group.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    nodes, links = group.nodes, group.links
    source = nodes.new("NodeGroupInput")
    direction = nodes.new("ShaderNodeCombineXYZ")
    direction.name = direction.label = LIGHT_NODE
    geometry = nodes.new("ShaderNodeNewGeometry")
    normalize = nodes.new("ShaderNodeVectorMath")
    normalize.operation = "NORMALIZE"
    facing = nodes.new("ShaderNodeVectorMath")
    facing.operation = "DOT_PRODUCT"
    tone = nodes.new("ShaderNodeMapRange")
    tone.data_type = "FLOAT_VECTOR"
    tone.interpolation_type = "SMOOTHSTEP"
    tone_in = {socket.identifier: socket for socket in tone.inputs}  # the float sockets share these names
    tone_in["From_Min_FLOAT3"].default_value = (-LIGHT_RAMP,) * 3
    tone_in["From_Max_FLOAT3"].default_value = (LIGHT_RAMP,) * 3
    tone_in["To_Min_FLOAT3"].default_value = SHADOW_TINT
    tone_in["To_Max_FLOAT3"].default_value = (1.0, 1.0, 1.0)
    tone_out = next(socket for socket in tone.outputs if socket.identifier == "Vector")
    shade = nodes.new("ShaderNodeVectorMath")
    shade.operation = "MULTIPLY"
    result = nodes.new("NodeGroupOutput")
    links.new(direction.outputs[0], normalize.inputs[0])
    links.new(geometry.outputs["Normal"], facing.inputs[0])
    links.new(normalize.outputs[0], facing.inputs[1])
    links.new(facing.outputs["Value"], tone_in["Vector"])
    links.new(source.outputs[0], shade.inputs[0])
    links.new(tone_out, shade.inputs[1])
    links.new(shade.outputs[0], result.inputs[0])
    for x, node in enumerate((geometry, direction, normalize, facing, source, tone, shade, result)):
        node.location = (x * 180 - 600, 0)
    # The value until the drivers first run (a file opened with the mode on, before its first redraw).
    for index, socket in enumerate(direction.inputs[:3]):
        socket.default_value = -light.matrix_world[index][2]
    _drive_light_direction(group, light)
    return group


def _make_override_group(pairs, owner):
    """Node group that replaces each original material with its light version."""
    group = bpy.data.node_groups.new(MODIFIER_NAME, "GeometryNodeTree")
    group[_GROUP_TAG] = owner
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    geometry = group.nodes.new("NodeGroupInput").outputs[0]
    for original, low in pairs:
        # Replace Material, not Set Material: the original has to leave the evaluated mesh's
        # material list. If it stays (even with no faces), EEVEE still processes its heavy
        # shader every frame: measured 22 fps instead of 47 on an RTX 3050.
        replace = group.nodes.new("GeometryNodeReplaceMaterial")
        replace.inputs["Old"].default_value = original
        replace.inputs["New"].default_value = low
        group.links.new(geometry, replace.inputs["Geometry"])
        geometry = replace.outputs["Geometry"]
    group.links.new(geometry, group.nodes.new("NodeGroupOutput").inputs[0])
    return group


def _remove_created_datablocks(owner):
    """Remove the node groups and light materials of the snapshot `owner` (None: a snapshot from
    before S1-90, whose datablocks carry no owner, so every tagged one goes)."""
    def mine(tag):
        return tag is not None and (owner is None or tag == owner)
    for group in [g for g in bpy.data.node_groups if mine(g.get(_GROUP_TAG))]:
        bpy.data.node_groups.remove(group)
    for material in [m for m in bpy.data.materials if m.name.startswith(LOW_PREFIX)
                     and m.get(_SOURCE_TAG) is not None and (owner is None or m.get(_OWNER_TAG) == owner)]:
        bpy.data.materials.remove(material)


# ---------------------------------------------------------------- modifiers
def _viewport_driver(obj, modifier):
    if obj.animation_data is None:
        return None
    path = 'modifiers["%s"].show_viewport' % bpy.utils.escape_identifier(modifier.name)
    return obj.animation_data.drivers.find(path)


def _is_override(modifier):
    if modifier.type != "NODES":
        return False
    if modifier.node_group is not None:
        return modifier.node_group.get(_GROUP_TAG) is not None
    return modifier.name.startswith(MODIFIER_NAME)  # its group is already gone


def _hide_heavy_modifiers(obj, saved):
    """Hide heavy modifiers in the viewport, writing into `saved` what undoes it before each change."""
    for modifier in obj.modifiers:
        if modifier.type not in HEAVY_MODIFIER_TYPES or _is_override(modifier):
            continue
        saved["modifiers"][modifier.name] = modifier.show_viewport
        saved["uids"][modifier.name] = modifier.persistent_uid
        driver = _viewport_driver(obj, modifier)
        if driver is not None and not driver.mute:
            # An unmuted driver would switch the modifier straight back on.
            saved["muted_drivers"].append(modifier.name)
            driver.mute = True
        modifier.show_viewport = False


def _restore_object(obj, saved, problems):
    for override in [m for m in obj.modifiers if _is_override(m)]:
        obj.modifiers.remove(override)
    by_uid = {m.persistent_uid: m for m in obj.modifiers}
    uids = saved.get("uids", {})
    for modifier_name, shown in saved["modifiers"].items():
        modifier = by_uid.get(uids[modifier_name]) if modifier_name in uids else None
        if modifier is None:
            modifier = obj.modifiers.get(modifier_name)
        if modifier is None:
            problems.append("Modifier '%s' on '%s' no longer exists" % (modifier_name, obj.name))
            continue
        modifier.show_viewport = shown
        if modifier_name in saved["muted_drivers"]:
            # Found by the modifier's name now: renaming a modifier renames its driver path too.
            driver = _viewport_driver(obj, modifier)
            if driver is not None:
                driver.mute = False
    if hasattr(obj, ID_PROP):
        obj.property_unset(ID_PROP)


def _tagged_objects():
    found = {}
    for obj in bpy.data.objects:
        key = getattr(obj, ID_PROP, "")
        if key:
            found.setdefault(key, []).append(obj)
    return found


def _claimed_keys(scene):
    """Snapshot keys of the other scenes that have the mode on: their meshes are light already."""
    keys = set()
    for other in bpy.data.scenes:
        if other != scene and is_enabled(other):
            keys.update(_state(other).get("objects", {}))
    return keys


def _restore(scene, state, problems):
    """Put back everything `state` records, for `scene`. Problems are appended as text."""
    tagged = _tagged_objects()
    for key, saved in state.get("objects", {}).items():
        if "name" in saved:
            name, targets = saved["name"], tagged.get(key, [])  # a renamed mesh and its copies too
        else:  # a snapshot written before S1-90, keyed by object name
            name, obj = key, bpy.data.objects.get(key)
            targets = [obj] if obj is not None else []
        if not targets:
            problems.append("Object '%s' no longer exists, so its modifiers were not restored" % name)
        for obj in targets:
            _restore_object(obj, saved, problems)
    if "objects" in state:  # no snapshot at all: other scenes' light materials must stay
        _remove_created_datablocks(state.get("id"))
    for name, value in state.get("scene", {}).items():
        setattr(scene.render, name, value)
    for name, value in state.get("eevee", {}).items():
        setattr(scene.eevee, name, value)
    if "sync_mode" in state:
        scene.sync_mode = state["sync_mode"]


# ---------------------------------------------------------------- viewport look vs render look
def _upgrade_state(scene, state):
    """A snapshot from before S1-90 gains the settings S1-90 added, at their values now."""
    changed = False
    for name in _EEVEE_VIEWPORT_OFF:
        if name not in state.setdefault("eevee", {}):
            state["eevee"][name] = getattr(scene.eevee, name)
            changed = True
    if "use_lock_interface" not in state.setdefault("scene", {}):
        state["scene"]["use_lock_interface"] = scene.render.use_lock_interface
        scene.render.use_lock_interface = True
        changed = True
    if changed:
        scene.ky_perf_state = json.dumps(state)


def apply_viewport_look(scene):
    """Switch the costly EEVEE settings off (the state while Fast preview or Full look viewport overrides are on)."""
    if is_enabled(scene):
        _upgrade_state(scene, _state(scene))
        for name in _EEVEE_VIEWPORT_OFF:
            setattr(scene.eevee, name, False)
    elif has_full_viewport_overrides(scene):
        for name in _full_vp_state(scene).get("eevee", {}):
            setattr(scene.eevee, name, False)


def apply_render_look(scene):
    """Put the EEVEE settings back to their own values, for a render or for saving the file."""
    if is_enabled(scene):
        for name, value in _state(scene).get("eevee", {}).items():
            setattr(scene.eevee, name, value)
    elif has_full_viewport_overrides(scene):
        for name, value in _full_vp_state(scene).get("eevee", {}).items():
            setattr(scene.eevee, name, value)


# ---------------------------------------------------------------- Full look viewport-only toggles (X-02, PERF-03)
def is_outline_modifier(modifier):
    """True for a character outline modifier (Geometry Nodes or Solidify), excluding Fast preview's override."""
    if _is_override(modifier):
        return False
    group = modifier.node_group.name.lower() if modifier.type == "NODES" and modifier.node_group else ""
    name = modifier.name.lower()
    return any(word in group or word in name for word in _OUTLINE_WORDS)


def is_vector_gn_modifier(modifier):
    """True for a non-outline character Geometry Nodes modifier (Light Vectors, Face/Head helpers)."""
    return modifier.type == "NODES" and not _is_override(modifier) and not is_outline_modifier(modifier)


def _full_vp_state(scene):
    raw = getattr(scene, FULL_VP_STATE_PROP, "")
    return json.loads(raw) if raw else {}


def has_full_viewport_overrides(scene):
    """True while Full look has viewport-only toggles active on `scene`."""
    return bool(_full_vp_state(scene))


def full_viewport_requests(scene):
    """Current viewport toggle booleans for Full look (True = shown in viewport, False = hidden in viewport only)."""
    return {
        "outlines": bool(getattr(scene, "ky_full_vp_outlines", True)),
        "vectors": bool(getattr(scene, "ky_full_vp_vectors", True)),
        "shadows": bool(getattr(scene, "ky_full_vp_shadows", True)),
        "raytracing": bool(getattr(scene, "ky_full_vp_raytracing", True)),
        "compositor": bool(getattr(scene, "ky_full_vp_compositor", True)),
    }


def _scene_view3d_shadings(scene):
    """Yield (pointer_str, shading) for every 3D Viewport currently displaying `scene`."""
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return
    for window in wm.windows:
        if window.scene != scene:
            continue
        screen = getattr(window, "screen", None)
        if screen is None:
            continue
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D" and getattr(space, "shading", None) is not None:
                    yield str(space.as_pointer()), space.shading


def suspend_full_viewport_overrides(scene):
    """Restore the true scene values hidden by Full look viewport-only toggles, leaving the toggle checkboxes alone.

    Returns a list of any restore warnings.
    """
    state = _full_vp_state(scene)
    if not state:
        return []
    problems = []
    tagged = _tagged_objects()
    unset_id = not is_enabled(scene)
    for key, saved in state.get("objects", {}).items():
        targets = tagged.get(key, [])
        if not targets:
            obj = bpy.data.objects.get(saved.get("name", ""))
            targets = [obj] if obj is not None else []
        if not targets:
            problems.append("Object '%s' no longer exists, so its viewport modifiers were not restored"
                            % saved.get("name", key))
            continue
        for obj in targets:
            by_uid = {m.persistent_uid: m for m in obj.modifiers}
            uids = saved.get("uids", {})
            for modifier_name, shown in saved.get("modifiers", {}).items():
                modifier = by_uid.get(uids[modifier_name]) if modifier_name in uids else None
                if modifier is None:
                    modifier = obj.modifiers.get(modifier_name)
                if modifier is None:
                    problems.append("Modifier '%s' on '%s' no longer exists" % (modifier_name, obj.name))
                    continue
                modifier.show_viewport = shown
                if modifier_name in saved.get("muted_drivers", []):
                    driver = _viewport_driver(obj, modifier)
                    if driver is not None:
                        driver.mute = False
            if unset_id and hasattr(obj, ID_PROP):
                obj.property_unset(ID_PROP)
    for name, value in state.get("eevee", {}).items():
        setattr(scene.eevee, name, value)
    saved_comp = state.get("compositor", {})
    if saved_comp:
        for ptr, shading in _scene_view3d_shadings(scene):
            if ptr in saved_comp and shading.use_compositor == "DISABLED":
                shading.use_compositor = saved_comp[ptr]
    if hasattr(scene, FULL_VP_STATE_PROP):
        setattr(scene, FULL_VP_STATE_PROP, "")
    return problems


def sync_full_viewport_overrides(scene):
    """Apply the scene's Full look viewport-only toggles (no-op while Fast preview is active).

    Always restores from any existing snapshot first so the snapshot keeps the true original scene values.
    """
    if is_enabled(scene):
        return {}
    suspend_full_viewport_overrides(scene)
    req = full_viewport_requests(scene)
    if all(req.values()):
        return {}
    state = {"eevee": {}, "objects": {}, "compositor": {}}
    if not req["shadows"]:
        state["eevee"]["use_shadows"] = scene.eevee.use_shadows
        scene.eevee.use_shadows = False
    if not req["raytracing"]:
        state["eevee"]["use_raytracing"] = scene.eevee.use_raytracing
        scene.eevee.use_raytracing = False
    if not req["outlines"] or not req["vectors"]:
        rigs = find_characters(scene)
        for obj in character_meshes(scene, rigs):
            if not obj.is_editable:
                continue
            matched = []
            for modifier in obj.modifiers:
                if (not req["outlines"] and is_outline_modifier(modifier)) or (
                    not req["vectors"] and is_vector_gn_modifier(modifier)
                ):
                    matched.append(modifier)
            if not matched:
                continue
            key = getattr(obj, ID_PROP, "") or uuid.uuid4().hex
            setattr(obj, ID_PROP, key)
            saved = {"name": obj.name, "modifiers": {}, "uids": {}, "muted_drivers": []}
            for modifier in matched:
                saved["modifiers"][modifier.name] = modifier.show_viewport
                saved["uids"][modifier.name] = modifier.persistent_uid
                driver = _viewport_driver(obj, modifier)
                if driver is not None and not driver.mute:
                    saved["muted_drivers"].append(modifier.name)
                    driver.mute = True
                modifier.show_viewport = False
            state["objects"][key] = saved
    if not req["compositor"]:
        for ptr, shading in _scene_view3d_shadings(scene):
            if shading.use_compositor != "DISABLED":
                state["compositor"][ptr] = shading.use_compositor
                shading.use_compositor = "DISABLED"
    if hasattr(scene, FULL_VP_STATE_PROP):
        setattr(scene, FULL_VP_STATE_PROP, json.dumps(state))
    return state


def apply_smooth_full_look(scene):
    """One-click Smooth Full Look (15+ fps on RTX 3050): hide outlines, shadows, raytracing & compositor
    in the viewport while keeping toon shaders and GN light vectors. Renders stay unchanged."""
    scene.ky_full_vp_outlines = False
    scene.ky_full_vp_vectors = True
    scene.ky_full_vp_shadows = False
    scene.ky_full_vp_raytracing = False
    scene.ky_full_vp_compositor = False
    return sync_full_viewport_overrides(scene)


def reset_full_viewport_overrides(scene):
    """Restore every Full look viewport toggle back to ON and clear any viewport-only override snapshot."""
    scene.ky_full_vp_outlines = True
    scene.ky_full_vp_vectors = True
    scene.ky_full_vp_shadows = True
    scene.ky_full_vp_raytracing = True
    scene.ky_full_vp_compositor = True
    return suspend_full_viewport_overrides(scene)


# ---------------------------------------------------------------- texture limit (a Blender preference)
def _system():
    return bpy.context.preferences.system


def _looser(value, than):
    return _LIMIT_SIZES.get(value, 0) > _LIMIT_SIZES.get(than, 0)


def _asks_for_limit(scene):
    return is_enabled(scene) and bool(_state(scene).get("texture_limit"))


def texture_limit_wanted():
    """True while any scene in this file has Fast preview on with Limit Textures to 1K."""
    return any(_asks_for_limit(scene) for scene in bpy.data.scenes)


def texture_limit_original():
    """The user's own gl_texture_limit while Fast preview has the 1K limit applied, else ''."""
    return _limit["original"]


def _scene_original():
    """The value a scene recorded when it applied the limit (files saved by older versions)."""
    for scene in bpy.data.scenes:
        value = _state(scene).get("texture_limit") if is_enabled(scene) else None
        if isinstance(value, str) and _looser(value, TEXTURE_LIMIT):
            return value
    return ""


def sync_texture_limit():
    """Make the preference match the scenes: the 1K limit while a scene asks for it, else the user's
    own value. Returns "applied", "restored" or ""."""
    if _limit["suspended"]:
        return ""  # a render or a save is running with the user's own value; resume decides
    system = _system()
    current = system.gl_texture_limit
    original = _limit["original"]
    if texture_limit_wanted():
        if original:
            if current != TEXTURE_LIMIT:
                _limit["original"] = ""  # changed in Preferences meanwhile: that is the user's choice now
            return ""
        if _looser(current, TEXTURE_LIMIT):
            _remember(current)
            system.gl_texture_limit = TEXTURE_LIMIT
            return "applied"
        if current == TEXTURE_LIMIT and _scene_original():
            # Left at 1K by an older version: the scene knows what it was before.
            _remember(_scene_original())
        return ""
    if not original:
        return ""
    _limit["original"] = ""
    if current == TEXTURE_LIMIT:
        system.gl_texture_limit = original
        return "restored"
    return ""


def suspend_texture_limit():
    """Before a render: the user's own value, so final images use full-size textures (a save keeps the limit: a
    .blend file holds no preference)."""
    if _limit["original"] and not _limit["suspended"] and _system().gl_texture_limit == TEXTURE_LIMIT:
        _limit["suspended"] = True
        _system().gl_texture_limit = _limit["original"]


def resume_texture_limit():
    """After a render (finished or stopped): the limit again, if a scene still asks for it."""
    if not _limit["suspended"]:
        return
    _limit["suspended"] = False
    system = _system()
    if _limit["original"] and system.gl_texture_limit == _limit["original"] and texture_limit_wanted():
        system.gl_texture_limit = TEXTURE_LIMIT
    else:
        sync_texture_limit()


def release_texture_limit(at_exit=False):
    """Put the user's own value back whatever the scenes say (unregister, quitting Blender).

    At exit with Auto-Save Preferences on, Blender writes the preferences right after exit_pre, so
    the user's value is what gets saved and the note for the next session can go.
    """
    system = _system()
    original = _limit["original"]
    if original and system.gl_texture_limit == TEXTURE_LIMIT:
        system.gl_texture_limit = original
    _limit["original"] = ""
    _limit["suspended"] = False
    if at_exit and bpy.context.preferences.use_preferences_save:
        record = read_record()
        if record is not None and _is_ours(record):
            _remove_record()


# The note for the next session. It is kept after Full look too: preferences saved by hand while the
# limit was applied still hold it on disk, until Blender saves them again.
def record_path():
    """<config>/animate/fast_preview.json, or None in a script run without ANIMATE_CONFIG_DIR (never
    the user's own folder from a test or a setup worker)."""
    if bpy.app.background and not os.environ.get("ANIMATE_CONFIG_DIR"):
        return None
    from setup_wizard.kyoushvi import diagnostics  # diagnostics imports this module
    return diagnostics.config_dir(RECORD_FILE)


def _prefs_file():
    return os.path.join(bpy.utils.user_resource("CONFIG"), "userpref.blend")


def _prefs_mtime():
    path = _prefs_file()
    return os.path.getmtime(path) if os.path.isfile(path) else None


def _is_ours(record):
    return record.get("pid") == os.getpid() and record.get("written", 0) >= _SESSION_STARTED


def read_record():
    """The note a session left, or None. A damaged note is reported and treated as none."""
    path = record_path()
    if path is None or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError) as error:
        activity.log(bpy.context, activity.WARNING,
                     "Fast preview could not read %s (%s); it is ignored" % (path, error))
        return None
    return record if isinstance(record, dict) else None


def _remember(original):
    _limit["original"] = original
    path = record_path()
    if path is None:
        return
    record = {"schema": 1, "original": original, "applied": TEXTURE_LIMIT, "written": time.time(),
              "pid": os.getpid()}
    try:
        paths.ensure_dir(os.path.dirname(path))
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        os.replace(path + ".tmp", path)
    except OSError as error:
        activity.log(bpy.context, activity.WARNING,
                     "Fast preview could not note your texture size in %s (%s). It is still put back "
                     "when you switch to Full look or quit Blender" % (path, error))


def _remove_record():
    path = record_path()
    if path is None or not os.path.isfile(path):
        return
    try:
        os.remove(path)
    except OSError as error:
        activity.log(bpy.context, activity.WARNING,
                     "Fast preview could not remove %s (%s)" % (path, error))


def recover_texture_limit(prefs_mtime=None):
    """At the start of a session: put back the user's own value that a previous session left at 1K.

    That happened only when the previous session saved its preferences while the limit was on, so
    the value is put back only when the preference still is the 1K limit and the preferences file is
    newer than the note. Returns the value put back, or ''. The note goes either way, unless this
    session wrote it.
    """
    record = read_record()
    if record is None or _is_ours(record):
        return ""
    system = _system()
    original = record.get("original", "")
    saved = _prefs_mtime() if prefs_mtime is None else prefs_mtime
    put_back = ""
    if (not _limit["original"] and system.gl_texture_limit == record.get("applied") == TEXTURE_LIMIT
            and _looser(original, TEXTURE_LIMIT) and saved is not None and saved > record.get("written", 0)):
        system.gl_texture_limit = original
        put_back = original
        activity.log(bpy.context, activity.INFO,
                     "Fast preview had left your textures limited to 1K in Blender's preferences; "
                     "your own setting is back")
    _remove_record()
    return put_back


# ---------------------------------------------------------------- switch
def enable(scene, limit_textures=False):
    """Switch the mode on for `scene` and return its summary counts.

    Calling it while the mode is on re-applies it, which also picks up new characters. If anything
    fails on the way, what was already changed is put back and the error is raised.
    """
    if is_enabled(scene):
        disable(scene)
    if has_full_viewport_overrides(scene):
        # Restore true scene values before Fast preview snapshots them, so disabling later recovers originals.
        suspend_full_viewport_overrides(scene)

    rigs = find_characters(scene)
    meshes = character_meshes(scene, rigs)
    render = scene.render
    owner = uuid.uuid4().hex
    state = {
        "id": owner,
        "scene": {name: getattr(render, name) for name in _SCENE_RENDER_SETTINGS},
        "sync_mode": scene.sync_mode,
        "eevee": {name: getattr(scene.eevee, name) for name in _EEVEE_VIEWPORT_OFF},
        "texture_limit": None,
        "objects": {},
    }
    claimed = _claimed_keys(scene)
    low_by_material = {}
    light_by_rig, group_by_light = {}, {}
    skipped = {"linked": 0, "shared": 0}

    def light_group(obj):
        """The shared toon-term group for `obj`'s character, made on first use; None without a light empty."""
        rig = rig_of(obj, rigs)
        if rig not in light_by_rig:
            light_by_rig[rig] = light_of(scene, rig) if rig is not None else None
        light = light_by_rig[rig]
        if light is not None and light not in group_by_light:
            group_by_light[light] = _make_light_group(light, owner)
        return group_by_light.get(light)

    try:
        for obj in meshes:
            if not obj.is_editable:
                skipped["linked"] += 1  # linked from another file: its modifiers cannot change here
                continue
            if getattr(obj, ID_PROP, "") in claimed:
                skipped["shared"] += 1  # also in another scene that has the mode on: light already
                continue
            key = uuid.uuid4().hex
            saved = {"name": obj.name, "modifiers": {}, "uids": {}, "muted_drivers": []}
            state["objects"][key] = saved
            setattr(obj, ID_PROP, key)
            _hide_heavy_modifiers(obj, saved)
            pairs = []
            toon = functools.partial(light_group, obj)
            for material in dict.fromkeys(slot.material for slot in obj.material_slots if slot.material):
                if material not in low_by_material:
                    low_by_material[material] = _make_low_material(material, owner, toon)
                if low_by_material[material] is not None:
                    pairs.append((material, low_by_material[material]))
            if pairs:
                override = obj.modifiers.new(MODIFIER_NAME, "NODES")
                override.node_group = _make_override_group(pairs, owner)
                override.show_render = False

        if not render.use_simplify:
            # Simplify was off, so its render-side values were dormant. Keep renders unchanged.
            render.simplify_subdivision_render = 6
            render.simplify_child_particles_render = 1.0
        render.use_simplify = True
        render.simplify_subdivision = 0
        render.simplify_child_particles = 0.0
        render.use_lock_interface = True
        scene.sync_mode = "FRAME_DROP"
    except BaseException as error:
        problems = []
        _restore(scene, state, problems)
        if problems:
            error.add_note("Fast preview put back what it had changed, except: " + "; ".join(problems))
        raise

    if limit_textures:
        state["texture_limit"] = _system().gl_texture_limit  # the user's value; also kept by _remember
    state["summary"] = {
        "characters": len(rigs),
        "meshes": len(state["objects"]),
        "lightened": sum(1 for low in low_by_material.values() if low is not None),
        "kept": sum(1 for low in low_by_material.values() if low is None),
        "lights": len(group_by_light),  # light empties the light materials follow (B-36)
        **skipped,
    }
    scene.ky_perf_state = json.dumps(state)
    scene.ky_perf_enabled = True
    apply_viewport_look(scene)
    sync_texture_limit()
    return state["summary"]


def disable(scene):
    """Switch the mode off and restore the snapshot. Returns a list of things it could not restore."""
    problems = []
    _restore(scene, _state(scene), problems)
    scene.ky_perf_state = ""
    scene.ky_perf_enabled = False
    sync_texture_limit()
    sync_full_viewport_overrides(scene)
    return problems
