# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NoTables' cast shadows as in Goo Engine, in EEVEE (X-15, Kyoushvi 5 Dec 2026: "Merge, lalu bayangan").

In Goo Engine the AKE / NoTables groups read 'Shader Info' Cast Shadows: 0 where something else shadows the surface
(fringe on the eyes, hair on the face and neck, an arm on the body). Blender 5.2 has no such node; X-13's stand-in
gave a constant 1. attach() adds one Sun per character that sits on LC and looks at LF (constraints, as XIYAG's Sun
in B-41, so it follows the Light empty, the X-14 sliders and its keys) and lights only that character's meshes
(light linking); every object may cast its shadow. Those meshes carry `CAST_FLAG`, and the stand-in reads the Sun
there through Shader to RGB (goo_standins._cast_shadows). EEVEE only: in Cycles the stand-in stays 1.

The switch is the rig's 'Cast shadows' (on by default), shown while NoTables is the character's shader.
Spec: docs/kyoushvi/specs/X-15.md.

X-19 (6 Dec 2026): Goo moves the receiving point 5 cm towards the Sun before it reads the shadow, so a fringe less
than 5 cm over the face casts nothing. Here the casters move instead: a shadow proxy per mesh (geometry nodes: the
mesh, 5 cm away from the light) blocks a second Sun that lights only the diffuse the stand-in reads. The first Sun
keeps the specular and the real meshes. Spec: docs/kyoushvi/specs/X-19.md.
"""
import bpy
from mathutils import Matrix

from setup_wizard.kyoushvi import goo_standins, xiyag_light
from setup_wizard.kyoushvi import performance_mode as pm

FLAG = "ky_cast_sun"                 # on the Sun, its light data and its receiver collection: the rig's name
MESH_FLAG = goo_standins.CAST_FLAG
SUN_NAME = "Animate Shadow Sun"
RECEIVERS = "Animate Shadow Sun receivers"
RIG_KEY = "ky_cast_sun_key"         # on the rig: the key of its Sun (its first name)
PROP = "ky_cast_shadows"             # on the rig: the switch
NOTABLES = "NOTABLES"                # notables_shader.KEY: the shader whose groups read the shadow
XIYAG_FILE = "XIYAG_FILE"            # xiyag_file.KEY (X-25): XIYAG's Goo file reads it as NoTables does
# The Sun is NoTables' own (the Tangtang file's: Blender's default, 0.526 degrees wide, filter 1). X-15 first made it
# soft (40 degrees, filter 5) because the sharp one shadowed far more than Goo; the extra shadow came from the
# outline's inverted hull, which shadowed the body under it (B-45). With the hull left out (hull_materials), the
# sharp Sun is the closest to Goo on six characters (mean character difference 5.3 against 6.4 soft, 9.0 before).
SUN_ANGLE = 0.009180432              # radians
SUN_FILTER = 1.0                     # shadow filter radius
HULL_KEY = "ky_hull_no_shadow"       # on an outline material whose shadow attach() turned off: the Suns' keys

# X-19. The first Sun and the receivers carry no role; the rest says what it is.
ROLE = "ky_cast_role"
CAST = "cast"                        # the second Sun: diffuse only, blocked by the proxies
PROXY = "proxy"                      # a shadow proxy object, its empty mesh, the proxies' node group
PROXIES = "proxies"                  # the collection holding a character's proxies (in the scene)
BLOCKERS = "blockers"                # the second Sun's blockers: the character's own meshes, left out
SHARED = "ky_cast_proxy_blockers"    # on the collection of every proxy, left out: blockers of all other lamps
LAMP_KEY = "ky_cast_lamp"            # on a lamp of the user's whose empty blockers attach() filled with SHARED
CAST_NAME = "Animate Cast Sun"
PROXY_NAME = "Animate Shadow Proxy"
PROXIES_NAME = "Animate Shadow Proxies"
BLOCKERS_NAME = "Animate Cast Sun blockers"
SHARED_NAME = "Animate Shadow Proxy blockers"
PROXY_GROUP = "Animate Shadow Proxy"
BIAS = 0.05                          # Goo: min(0.05, distance / 2), the distance of a Sun being 1
FOLLOWED = ("hide_viewport", "hide_render", "visible_shadow")   # a proxy copies these from its mesh (drivers)
DISTANCE = "Distance"                # X-25: the proxies' group input, how far a proxy sits from its mesh
DISTANCE_KEY = "ky_cast_distance"    # on a mesh whose proxy sits farther than BIAS (XIYAG's own shadow proxy, X-25)
NO_PROXY_KEY = "ky_cast_no_proxy"    # on a mesh with no proxy: it casts no shadow on the character (XIYAG's hair, X-26)


# XIYAG's Character Material Bridge packs every visible lamp into its light table, light linking or not, so the
# shadow Sun (energy 10) lit XIYAG characters in the same scene ten times too bright (B-43, Kyoushvi 5 Dec 2026).
BRIDGES = ("character_material_bridge_user", "character_material_bridge")
_WRAPPED = "_ky_no_shadow_sun"


def hide_from_bridge():
    """Leave the shadow Suns out of the bridge's lamp list (its lighting._visible_lights), once per loaded bridge.
    Returns the bridges whose list could not be wrapped (an unknown version); the console says so too."""
    import sys
    missed = []
    for name in BRIDGES:
        if name not in sys.modules:
            continue
        lighting = sys.modules.get(name + ".lighting")
        visible = getattr(lighting, "_visible_lights", None)
        if not callable(visible):
            missed.append(name)
            continue
        if getattr(visible, _WRAPPED, False):
            continue

        def without_shadow_suns(*args, _visible=visible, **kwargs):
            return [obj for obj in _visible(*args, **kwargs) if not obj.get(FLAG)]
        setattr(without_shadow_suns, _WRAPPED, True)
        without_shadow_suns.original = visible
        lighting._visible_lights = without_shadow_suns
    if missed:
        print("Animate: cast shadows: the XIYAG bridge (%s) has no lamp list to leave the shadow Sun out of; XIYAG "
              "characters may look too bright next to a NoTables character with Cast shadows on" % ", ".join(missed))
    return missed


def show_to_bridge():
    """Undo hide_from_bridge() (on unregister)."""
    import sys
    for name in BRIDGES:
        lighting = sys.modules.get(name + ".lighting")
        visible = getattr(lighting, "_visible_lights", None)
        if getattr(visible, _WRAPPED, False):
            lighting._visible_lights = visible.original


def _ours(collection, key):
    return [item for item in collection if item.get(FLAG) == key and item.library is None]


def members(collection, key, role=""):
    """What attach_to() made for character `key` in `collection` (bpy.data.objects, .collections, ...) with `role`:
    "" the first Sun (objects) and the receivers (collections), else CAST, PROXY, PROXIES or BLOCKERS."""
    return [item for item in _ours(collection, key) if item.get(ROLE, "") == role]


def hull_materials(meshes):
    """The outline (inverted hull) materials of `meshes`: what a geometry nodes modifier gets as a Material input
    (NoTables' and AKE's 'Outlines') or a Solidify modifier with flipped normals gives its shell (material offset),
    when the material culls back faces (an inverted hull needs that) and is not one of the mesh's own materials."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    found = []
    for mesh in meshes:
        own = {slot.material for slot in mesh.material_slots}
        for modifier in mesh.modifiers:
            materials = []
            if modifier.type == "SOLIDIFY" and modifier.use_flip_normals:
                slots = [slot.material for slot in mesh.material_slots]
                index = min(modifier.material_offset, len(slots) - 1)
                if index > 0:                # offset 0 (or one slot): the shell wears the body's own material
                    materials.append(slots[index])
                    own.discard(slots[index])
            elif modifier.type == "NODES" and modifier.node_group is not None:
                for item in modifier.node_group.interface.items_tree:
                    if getattr(item, "in_out", "") == "INPUT" and getattr(item, "socket_type", "") == \
                            "NodeSocketMaterial":
                        materials.append(get_modifier_property(modifier, item.identifier))
            for material in materials:
                if isinstance(material, bpy.types.Material) and material.use_backface_culling and \
                        material.library is None and material not in own and material not in found:
                    found.append(material)
    return found


def _hull_keys(material):
    return [k for k in str(material.get(HULL_KEY, "")).split("\n") if k]


def leave_out_hulls(key, meshes):
    """B-45: the outline hull sits a hair's width over the body and, lit from the front, shadowed it (a striped band
    on Kay's belly, patterns on the hair); Goo's Cast Shadows has none of that. The hull's faces toward the light are
    its back faces, so culling them for shadows leaves the hull out. Only a material this changed carries the Sun's
    key (restore_hulls undoes it). Returns the materials."""
    hulls = hull_materials(meshes)
    for material in hulls:
        keys = _hull_keys(material)
        if not keys and material.use_backface_culling_shadow:
            continue                         # set so by someone else: not ours to undo
        material.use_backface_culling_shadow = True
        if key not in keys:
            material[HULL_KEY] = "\n".join(keys + [key])
    return hulls


def restore_hulls(key):
    """Undo leave_out_hulls for Sun `key`: a material no other Sun needs casts its hull's shadow again."""
    for material in bpy.data.materials:
        keys = _hull_keys(material)
        if key not in keys:
            continue
        keys.remove(key)
        if keys:
            material[HULL_KEY] = "\n".join(keys)
        else:
            del material[HULL_KEY]
            material.use_backface_culling_shadow = False


def _mark(item, key, role):
    item[FLAG] = key
    if role:
        item[ROLE] = role
    return item


def _collection(key, role, name):
    found = members(bpy.data.collections, key, role)
    return found[0] if found else _mark(bpy.data.collections.new("%s (%s)" % (name, key)), key, role)


def _hold(collection, objects, state=None, keep=()):
    """`collection` holds `objects` (and those in `keep`), each with light linking `state` when given."""
    for obj in [o for o in collection.objects if o not in objects and o not in keep]:
        collection.objects.unlink(obj)
    for obj in objects:
        if obj not in list(collection.objects):
            collection.objects.link(obj)
    if state is not None:
        for obj, link in zip(collection.objects, collection.collection_objects):
            if obj in objects:
                link.light_linking.link_state = state


def _sun(scene, key, role, name, lc, lf, receivers, home):
    """The Sun of `key` with `role`, made if missing: on `lc`, looking at `lf`, lighting `receivers`."""
    found = members(bpy.data.objects, key, role)
    sun = found[0] if found else None
    if sun is None:
        data = _mark(bpy.data.lights.new("%s (%s)" % (name, key), "SUN"), key, role)
        sun = _mark(bpy.data.objects.new(data.name, data), key, role)
        sun.hide_select = True
    sun.data.energy = goo_standins.SUN_ENERGY
    sun.data.use_shadow = True
    sun.data.angle = SUN_ANGLE
    sun.data.shadow_filter_radius = SUN_FILTER
    if sun.name not in scene.objects:
        # not LC's collection: a setup may keep the Light empty in a collection that is not rendered, and a Sun
        # there lights nothing (measured on Tangtang, 5 Dec 2026)
        (home or scene.collection).objects.link(sun)
    sun.light_linking.receiver_collection = receivers
    for constraint in list(sun.constraints):
        sun.constraints.remove(constraint)
    at = sun.constraints.new("COPY_LOCATION")
    at.target = lc
    look = sun.constraints.new("DAMPED_TRACK")
    look.target = lf
    look.track_axis = "TRACK_NEGATIVE_Z"      # a Sun shines along -Z: from LC towards LF, as AKE's light
    return sun


def proxy_group():
    """The proxies' geometry nodes: the mesh (Object) in world space, moved Distance (BIAS unless set) away from the
    light, along the Sun's (Sun) +Z axis, so it follows the Light empty and its keys without Python."""
    group = next((g for g in bpy.data.node_groups if g.get(ROLE) == PROXY and g.library is None), None)
    if group is not None:
        if DISTANCE not in group.interface.items_tree:
            _add_distance(group)             # made before X-25
        return group
    group = bpy.data.node_groups.new(PROXY_GROUP, "GeometryNodeTree")
    group[ROLE] = PROXY
    face = group.interface
    face.new_socket("Object", in_out="INPUT", socket_type="NodeSocketObject")
    face.new_socket("Sun", in_out="INPUT", socket_type="NodeSocketObject")
    face.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = group.nodes, group.links
    given = nodes.new("NodeGroupInput")
    mesh = nodes.new("GeometryNodeObjectInfo")
    mesh.transform_space = "RELATIVE"         # into the proxy's space; the proxy sits at the origin: world space
    sun = nodes.new("GeometryNodeObjectInfo")
    sun.transform_space = "ORIGINAL"          # the Sun's own (world) rotation
    up = nodes.new("FunctionNodeRotateVector")
    up.inputs["Vector"].default_value = (0.0, 0.0, 1.0)   # a Sun's +Z points towards the light
    away = nodes.new("ShaderNodeVectorMath")
    away.operation = "SCALE"
    away.inputs["Scale"].default_value = -BIAS
    move = nodes.new("GeometryNodeTransform")
    out = nodes.new("NodeGroupOutput")
    links.new(given.outputs["Object"], mesh.inputs["Object"])
    links.new(given.outputs["Sun"], sun.inputs["Object"])
    links.new(sun.outputs["Rotation"], up.inputs["Rotation"])
    links.new(up.outputs["Vector"], away.inputs[0])
    links.new(away.outputs["Vector"], move.inputs["Translation"])
    links.new(mesh.outputs["Geometry"], move.inputs["Geometry"])
    links.new(move.outputs["Geometry"], out.inputs["Geometry"])
    for x, node in enumerate((given, sun, up, away, move, out)):
        node.location = (200.0 * x, 0.0)
    mesh.location = (400.0, 300.0)
    _add_distance(group)
    return group


def _add_distance(group):
    """X-25: the Distance input (default BIAS) drives how far the proxy moves; a group saved before it moved BIAS."""
    item = group.interface.new_socket(DISTANCE, in_out="INPUT", socket_type="NodeSocketFloat")
    item.default_value = BIAS
    away = next(n for n in group.nodes if n.bl_idname == "ShaderNodeVectorMath" and n.operation == "SCALE")
    given = next(n for n in group.nodes if n.bl_idname == "NodeGroupInput")
    negate = group.nodes.new("ShaderNodeMath")
    negate.operation = "MULTIPLY"
    negate.inputs[1].default_value = -1.0    # away from the light: against the Sun's +Z
    group.links.new(given.outputs[DISTANCE], negate.inputs[0])
    group.links.new(negate.outputs["Value"], away.inputs["Scale"])
    negate.location = (away.location.x, away.location.y - 200.0)


def _proxy_modifier(proxy):
    return next((m for m in proxy.modifiers if m.type == "NODES" and m.node_group is not None
                 and m.node_group.get(ROLE) == PROXY), None)


def _socket(group, name):
    return group.interface.items_tree[name].identifier


def proxy_source(proxy):
    """The mesh a shadow proxy copies, or None."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    modifier = _proxy_modifier(proxy)
    if modifier is None:
        return None
    source = get_modifier_property(modifier, _socket(modifier.node_group, "Object"))
    return source if isinstance(source, bpy.types.Object) else None


def _drop(data):
    if data is None or data.users:
        return
    if isinstance(data, bpy.types.Light):
        bpy.data.lights.remove(data)
    elif isinstance(data, bpy.types.Mesh):
        bpy.data.meshes.remove(data)


def _remove(obj):
    data = obj.data
    bpy.data.objects.remove(obj)
    _drop(data)


def _follow(proxy, mesh):
    """Drivers (no script): the proxy hides with its mesh and casts only when the mesh does."""
    for prop in FOLLOWED:
        proxy.driver_remove(prop)
        if not proxy.bl_rna.properties[prop].is_animatable:
            setattr(proxy, prop, getattr(mesh, prop))
            continue
        driver = proxy.driver_add(prop).driver
        driver.type = "SUM"
        variable = driver.variables.new()
        variable.type = "SINGLE_PROP"
        variable.targets[0].id = mesh
        variable.targets[0].data_path = prop


def _proxies(scene, key, meshes, cast, home):
    """One shadow proxy per mesh, none for a mesh with NO_PROXY_KEY, in this character's proxy collection; stale ones
    go."""
    from setup_wizard.utils.modifier_utils import set_modifier_property
    group = proxy_group()
    meshes = [mesh for mesh in meshes if not mesh.get(NO_PROXY_KEY)]
    found = {}
    for proxy in members(bpy.data.objects, key, PROXY):
        source = proxy_source(proxy)
        if source in meshes and source not in found:
            found[source] = proxy
        else:
            _remove(proxy)
    holder = _collection(key, PROXIES, PROXIES_NAME)
    holder.hide_select = True
    if holder not in scene.collection.children_recursive:
        (home or scene.collection).children.link(holder)
    proxies = []
    for mesh in meshes:
        proxy = found.get(mesh)
        if proxy is None:
            data = _mark(bpy.data.meshes.new("%s (%s)" % (PROXY_NAME, mesh.name)), key, PROXY)
            proxy = _mark(bpy.data.objects.new(data.name, data), key, PROXY)
            proxy.hide_select = True
            for flag in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission",
                         "visible_volume_scatter"):
                setattr(proxy, flag, False)
            proxy.visible_shadow = True
            proxy.modifiers.new(PROXY_NAME, "NODES").node_group = group
        modifier = _proxy_modifier(proxy)
        set_modifier_property(modifier, _socket(group, "Object"), mesh)
        set_modifier_property(modifier, _socket(group, "Sun"), cast)
        set_modifier_property(modifier, _socket(group, DISTANCE), float(mesh.get(DISTANCE_KEY, BIAS)))
        proxy.parent = None
        proxy.matrix_basis = Matrix()          # at the origin: Object Info (Relative) gives the mesh in world space
        _follow(proxy, mesh)
        proxy.update_tag()
        proxies.append(proxy)
    _hold(holder, proxies)
    return proxies


def _shared():
    found = next((c for c in bpy.data.collections if c.get(SHARED) and c.library is None), None)
    if found is None:
        found = bpy.data.collections.new(SHARED_NAME)
        found[SHARED] = 1
    return found


def _cover_lamps(scene, shared):
    """The user's lamps in `scene` with no blockers of their own leave the proxies out too (a proxy would shadow
    their light 5 cm off). Lamps that have blockers are left alone; the console names them."""
    skipped = []
    for obj in scene.objects:
        if obj.type != "LIGHT" or obj.get(FLAG) or obj.library is not None:
            continue
        lit = obj.light_linking.receiver_collection
        if lit is not None and not lit.all_objects:
            continue                         # lights nothing (XIYAG's Sun next to a bridge, B-41)
        blockers = obj.light_linking.blocker_collection
        if blockers is None:
            obj.light_linking.blocker_collection = shared
            obj[LAMP_KEY] = 1
        elif blockers != shared:
            skipped.append(obj.name)
    if skipped:
        print("Animate: cast shadows: %s keep their own blocker collection, so the shadow proxies (5 cm off) shadow "
              "their light too" % ", ".join(skipped))
    return skipped


def attach_to(scene, key, lc, lf, meshes, home=None):
    """Add (or retarget) the shadow Suns of character `key`: on `lc`, looking at `lf`, lighting only `meshes`, in
    collection `home` (else the scene's own), and the meshes' shadow proxies (X-19). Returns the first Sun, or None
    without meshes."""
    meshes = [m for m in meshes if m is not None]
    if not meshes:
        return None
    hide_from_bridge()
    receivers = _collection(key, "", RECEIVERS)
    _hold(receivers, meshes)
    for mesh in meshes:
        mesh[MESH_FLAG] = 1
    leave_out_hulls(key, meshes)
    sun = _sun(scene, key, "", SUN_NAME, lc, lf, receivers, home)
    cast = _sun(scene, key, CAST, CAST_NAME, lc, lf, receivers, home)
    sun.data.diffuse_factor = 0.0             # the stand-in reads the diffuse of the second Sun only
    sun.data.specular_factor = sun.data.transmission_factor = sun.data.volume_factor = 1.0
    cast.data.diffuse_factor = 1.0
    cast.data.specular_factor = cast.data.transmission_factor = cast.data.volume_factor = 0.0
    proxies = _proxies(scene, key, meshes, cast, home)
    shared = _shared()
    _hold(shared, proxies, "EXCLUDE", keep=[o for o in shared.objects if o.get(FLAG) != key])
    sun.light_linking.blocker_collection = shared       # the real meshes shadow the specular, as in Goo
    blockers = _collection(key, BLOCKERS, BLOCKERS_NAME)
    _hold(blockers, meshes, "EXCLUDE")
    cast.light_linking.blocker_collection = blockers    # the proxies (and the rest) shadow the diffuse
    _cover_lamps(scene, shared)
    return sun


def _release_lamps():
    """Lamps attach_to() gave the shared blockers get none back once no proxy is left."""
    shared = next((c for c in bpy.data.collections if c.get(SHARED) and c.library is None), None)
    if shared is not None and shared.objects:
        return
    for obj in bpy.data.objects:
        if LAMP_KEY not in obj:
            continue
        if obj.type == "LIGHT" and shared is not None and obj.light_linking.blocker_collection == shared:
            obj.light_linking.blocker_collection = None
        del obj[LAMP_KEY]
    if shared is not None:
        bpy.data.collections.remove(shared)
    group = next((g for g in bpy.data.node_groups if g.get(ROLE) == PROXY and g.library is None), None)
    if group is not None and group.users == 0:
        bpy.data.node_groups.remove(group)


def detach_from(scene, key, meshes):
    """Remove the shadow Suns of character `key`, its proxies, its collections and the flag on `meshes` and on the
    meshes the Suns lit (also those no longer in this scene)."""
    lit = [o for c in members(bpy.data.collections, key) for o in c.objects]
    for mesh in list(meshes) + lit:
        if mesh is not None and MESH_FLAG in mesh:
            del mesh[MESH_FLAG]
    for obj in _ours(bpy.data.objects, key):
        _remove(obj)
    for data in _ours(bpy.data.lights, key) + _ours(bpy.data.meshes, key):
        _drop(data)
    for collection in _ours(bpy.data.collections, key):
        bpy.data.collections.remove(collection)
    _release_lamps()
    restore_hulls(key)


def _key(rig):
    """The rig's Sun key: its name the first time, kept on the rig so a rename does not lose the Sun."""
    if not rig.get(RIG_KEY):
        rig[RIG_KEY] = rig.name
    return rig[RIG_KEY]


def attach(scene, rig):
    """The rig's shadow Sun, following its Light empty. None when the rig has no Light empty (LC / LF) or no
    meshes."""
    pair = xiyag_light.light_pair(scene, rig)
    if pair is None:
        return None
    home = rig.users_collection[0] if rig.users_collection else None
    return attach_to(scene, _key(rig), pair[0], pair[1], pm.character_meshes(scene, [rig]), home)


def detach(scene, rig):
    detach_from(scene, _key(rig), pm.character_meshes(scene, [rig]))


def wanted(rig):
    """True when the rig's shader is NoTables or XIYAG's file (X-25) and its 'Cast shadows' switch is on."""
    from setup_wizard.kyoushvi.shader_choice import APPLIED
    return rig.get(APPLIED) in (NOTABLES, XIYAG_FILE) and bool(getattr(rig, PROP, True))


def sync(scene, rig):
    """Give the rig its shadow Sun when wanted() and take it away when not. Returns the Sun or None."""
    if rig is None or rig.type != "ARMATURE":
        return None
    if wanted(rig):
        return attach(scene, rig)
    if _ours(bpy.data.objects, _key(rig)) or any(MESH_FLAG in m for m in pm.character_meshes(scene, [rig])):
        detach(scene, rig)
    return None


def has_sun(rig):
    return bool(_ours(bpy.data.objects, rig.get(RIG_KEY, rig.name)))


# ---------------------------------------------------------------- Blender glue
def _changed(rig, context):
    sync(context.scene, rig)


@bpy.app.handlers.persistent
def _on_load_post(*_args):
    # a file opened with shadow Suns: the bridge may have loaded after Animate registered
    if any(obj.get(FLAG) for obj in bpy.data.objects):
        hide_from_bridge()
        upgrade()


def upgrade():
    """A file saved with X-15's one Sun gets X-19's second Sun and proxies; a lamp added since leaves the proxies
    out. Returns the rigs brought up to date."""
    done = []
    for scene in bpy.data.scenes:
        for rig in [o for o in scene.objects if o.type == "ARMATURE" and o.library is None]:
            key = rig.get(RIG_KEY, rig.name)
            if members(bpy.data.objects, key) and not members(bpy.data.objects, key, CAST) and wanted(rig):
                attach(scene, rig)
                done.append(rig)
        shared = next((c for c in bpy.data.collections if c.get(SHARED) and c.library is None), None)
        if shared is not None and any(o.name in scene.objects for o in shared.objects):
            _cover_lamps(scene, shared)
    return done


def register_props():
    hide_from_bridge()
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)
    bpy.types.Object.ky_cast_shadows = bpy.props.BoolProperty(
        name="Cast shadows", default=True, update=_changed,
        description=("Hair, fringe and arms throw shadows on the character as in Goo Engine (two hidden Suns and "
                     "hidden shadow copies of the meshes follow the Light). EEVEE only; the viewport gets heavier"))


def unregister_props():
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    show_to_bridge()
    if hasattr(bpy.types.Object, "ky_cast_shadows"):
        del bpy.types.Object.ky_cast_shadows
