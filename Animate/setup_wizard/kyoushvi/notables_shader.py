# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""NoTables, the third Endfield shader (X-11, Kyoushvi 3 Dec 2026). Shader by NoTables (credit given by Kyoushvi);
its dirt group is 'Dirt effect by Layla3D'.

NoTables' file (Kyoushvi's copy: 'Tangtang TO DISTRIBUTE.blend') is the AKE shader (the same groups as
setup_wizard/shaders/ake/AKE.blend) with three things NoTables added: settings per material kind (skin, cloth, face,
hair, brow, iris), the 'Dirt effect by Layla3D' noise over the base colour (driven by a 'TANGTANG Dirt' attribute that
a geometry-nodes modifier writes), and a 'Lit rimlight TANGTANG' group around the output (Goo Engine nodes: in
Blender 5.2 they turn the character flat pink, so the rim is only added where they exist). The file carries no
licence text, so nothing of it is in the repository: at Apply the file is
linked only to read the values and unlinked again, and only the three small helper groups are appended (no textures).

The character's NoTables copy mirrors the file's material of the same name, else the file's _01 material of its kind
(B-42, Kyoushvi 4 Dec 2026: "aku ingin shader sama persis"): every free setting, the sockets the file leaves free,
its textures straight into the shader where the file has no colour nodes between, and its render method. The setup's
own textures stay. Specs: docs/kyoushvi/specs/X-11.md, docs/kyoushvi/specs/B-42.md.
"""
import glob
import json
import math
import os
import re

import bpy

from setup_wizard.kyoushvi.activity import Operator

KEY = "NOTABLES"
LABEL = "NoTables"
PREFIX = "NT "                      # the character's NoTables copies of its AKE materials
DIRT_MODIFIER = "NT Dirt"
DIRT_GROUP = "Dirt effect by Layla3D"
RIM_GROUP = "Lit rimlight TANGTANG"
SOOT_GROUP = "TANGTANG Dirt and Soot"
NATIVE_RIM = "NT Rim (Blender)"     # Animate's rim in place of the Goo Engine one (X-12)
RIM_EDGE = (0.9, 0.99)              # camera-space normal reach where the rim starts and is full (0.75: nose, collar
                                    # and side-on coat flaps went white on Kay, 4 Dec 2026)
RIM_SCALE_Y = 0.2                   # NoTables' Curvature Scale Y: the rim is thin at the top and bottom
RIM_VERSION = 2                     # 2: Goo's Diffuse Shading from the Sun (X-18); an older rim is rebuilt
RIM_SUN_DIFFUSE = 0.0               # X-18: what the Sun adds to Goo's Diffuse Shading in NoTables' rim, per N.L.
                                    # Measured 5 Dec 2026 in Goo 5.2.1: 0 in the Tangtang file (its own Sun) and in
                                    # all 6 Animate test characters (Animate's Sun), though a bare sphere gets
                                    # E/pi . N.L; cause not found. Rim off: character difference 5.10 -> 0.98
NOT_FOUND = "the NoTables shader file was not found"
_FILES = ("NoTables*.blend", "Tangtang*.blend")   # the file as NoTables shared it, or renamed
_REMEMBERED = "notables_shader_file.json"
_FILE_KINDS = {"body": "Skin", "cloth": "Cloth", "face": "Face", "hair": "Hair", "brow": "Brow", "iris": "Iris"}
_TEMPLATE = re.compile(r"^M_actor_[A-Za-z0-9]+_(body|cloth|face|hair|brow|iris)_01$")
_NAMED = re.compile(r"^M_actor_[A-Za-z0-9]+_[A-Za-z]+_\d+$")   # any character material of the file (B-42)
_SHARED = re.compile(r"^M_[A-Za-z]+_common_\d+$")   # a material characters share (eye shadow, hair shadow; X-24)
_GROUP_KINDS = {"Arknights: Endfield_PBRToonBaseFace": "Face", "Arknights: Endfield_PBRToonBaseHair": "Hair",
                "Arknights: Endfield_PBRToonBaseBrow": "Brow", "Arknights: Endfield_PBRToon_irisBase": "Iris",
                "Arknights: Endfield_PBRToonBase": "Base"}
_SKIN_WORDS = ("skin", "body", "肌", "面", "颜", "顔")
_CACHE = {}   # (notables path, its mtime) -> read_templates' answer
_COLOUR_NODES = {"CURVE_RGB", "HUE_SAT", "SEPXYZ", "COMBXYZ", "SEPRGB", "COMBRGB", "SEPARATE_COLOR",
                 "COMBINE_COLOR", "GAMMA", "BRIGHTCONTRAST", "INVERT", "MIX", "MIX_RGB"}   # AKE's grading between
                                                                                         # a texture and the shader


def _base(name):
    return re.sub(r"\.\d{3,}$", "", str(name))


def _family(name):
    """M_eyeshadow_common_03 -> M_eyeshadow_common: the shared material whatever its number (X-24)."""
    return re.sub(r"_\d+$", "", _base(name))


# ---------------------------------------------------------------- finding the file
def _remembered_path():
    base = os.environ.get("ANIMATE_CONFIG_DIR") or os.path.join(bpy.utils.user_resource("CONFIG"), "animate")
    return os.path.join(base, _REMEMBERED)


def remembered_file():
    try:
        with open(_remembered_path(), encoding="utf-8") as handle:
            path = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        print("[Animate] NoTables shader file not read: %s" % error)
        return None
    return path if isinstance(path, str) and os.path.isfile(path) else None


def remember_file(path):
    from setup_wizard.kyoushvi import paths
    target = _remembered_path()
    paths.ensure_dir(os.path.dirname(target))
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(os.path.normpath(path), handle, ensure_ascii=False)


def _newest(folder):
    found = sorted(f for pattern in _FILES for f in glob.glob(os.path.join(glob.escape(folder), pattern)))
    return found[-1] if found else None


def find(scene):
    """The NoTables .blend: in the shader folders Jonn is looked for in, else the file picked before, else the
    user's Downloads folder (Kyoushvi 4 Dec 2026: the file sat there as downloaded and the card said 'not found')."""
    from setup_wizard.kyoushvi import shader_choice
    for root in shader_choice.search_roots(scene):
        for folder in (root, os.path.join(root, "SHADER"), os.path.join(root, "ENDFIELD", "SHADER")):
            found = _newest(folder)
            if found:
                return found
    return remembered_file() or _newest(os.path.join(os.path.expanduser("~"), "Downloads"))


def looks_like_notables(path):
    """True when the .blend has the NoTables groups and at least one template material."""
    with bpy.data.libraries.load(path, link=True) as (source, _target):
        groups, materials = set(source.node_groups), list(source.materials)
    return RIM_GROUP in groups and DIRT_GROUP in groups and any(_TEMPLATE.match(m) for m in materials)


# ---------------------------------------------------------------- reading the values (link, read, unlink)
def _socket_value(socket):
    value = getattr(socket, "default_value", None)
    try:
        return tuple(value)
    except TypeError:
        return value


def _main_group(material):
    if material is None or material.node_tree is None:
        return None
    return next((n for n in material.node_tree.nodes if n.type == "GROUP" and n.node_tree
                 and _base(n.node_tree.name) in _GROUP_KINDS), None)


def _helper(material, name):
    return next((n for n in material.node_tree.nodes if n.type == "GROUP" and n.node_tree
                 and _base(n.node_tree.name) == name), None)


def _free_inputs(node):
    return {s.name: _socket_value(s) for s in node.inputs if not s.is_linked and hasattr(s, "default_value")}


_LINKABLE = ("materials", "node_groups", "images", "textures")


def _linked_ids(path):
    """Pointers of the IDs linked from `path` right now (the setup's own append can leave a Library behind)."""
    path = os.path.normcase(os.path.normpath(path))
    return {block.as_pointer() for kind in _LINKABLE for block in getattr(bpy.data, kind)
            if block.library and os.path.normcase(os.path.normpath(bpy.path.abspath(block.library.filepath))) == path}


def drop_empty_libraries(before):
    """Remove the Libraries made since `before` (pointers) that link nothing: an append leaves one behind, a trace of
    the shader file in the user's file (X-25)."""
    for library in [lib for lib in bpy.data.libraries if lib.as_pointer() not in before]:
        if not _linked_ids(bpy.path.abspath(library.filepath)):
            bpy.data.libraries.remove(library)


def _linked(path, names):
    """Link `names` materials of `path`; returns ({name: material}, (path, IDs linked before, libraries before))."""
    before = (path, _linked_ids(path), {lib.as_pointer() for lib in bpy.data.libraries})
    with bpy.data.libraries.load(path, link=True) as (source, target):
        target.materials = [name for name in names if name in source.materials]
    return {m.name: m for m in target.materials if m is not None}, before


def _unlink(before):
    """Remove only what _linked added: its IDs, and its Library when it was new."""
    path, ids, libraries = before
    norm = os.path.normcase(os.path.normpath(path))
    added = [block for kind in _LINKABLE for block in getattr(bpy.data, kind)
             if block.library and block.as_pointer() not in ids
             and os.path.normcase(os.path.normpath(bpy.path.abspath(block.library.filepath))) == norm]
    if added:
        bpy.data.batch_remove(added)
    for library in list(bpy.data.libraries):
        if library.as_pointer() not in libraries and \
                os.path.normcase(os.path.normpath(bpy.path.abspath(library.filepath))) == norm:
            bpy.data.libraries.remove(library)


def _is_dirt(node):
    return node.type == "GROUP" and node.node_tree is not None and _base(node.node_tree.name) == DIRT_GROUP


def _by_id(node, identifier):
    return next((s for s in node.inputs if s.identifier == identifier), None)


def _dirt_mix(node):
    """The file's face mixes the dirt back with the plain colour: Mix(Factor, A = dirt, B = colour). Its Factor, or
    None for any other node."""
    if node.type != "MIX" or getattr(node, "data_type", None) != "RGBA" or getattr(node, "blend_type", "") != "MIX":
        return None
    a, b, factor = _by_id(node, "A_Color"), _by_id(node, "B_Color"), _by_id(node, "Factor_Float")
    if a is None or b is None or factor is None or factor.is_linked or not (a.is_linked and b.is_linked):
        return None
    return factor.default_value if _is_dirt(a.links[0].from_node) else None


def _past_dirt(socket):
    """The link feeding `socket`, looking through the dirt group and the face's dirt mix (B-42: the file feeds its _D
    through them)."""
    link = socket.links[0] if socket.is_linked else None
    while link is not None:
        node = link.from_node
        if _is_dirt(node):
            first = node.inputs[0]
        elif _dirt_mix(node) is not None:
            first = _by_id(node, "B_Color")
        else:
            break
        link = first.links[0] if first.is_linked else None
    return link


def _straight_inputs(group):
    """{input: (texture output, texture reads a linked Vector, inputs fed by that texture, its colour space, its alpha
    mode)} for the main group's inputs that come straight from an image texture in the file (through the dirt group
    at most)."""
    found = {}
    for socket in group.inputs:
        link = _past_dirt(socket)
        if link is None or link.from_node.type != "TEX_IMAGE":
            continue
        texture = link.from_node
        fed = sorted({s.name for s in group.inputs
                      if (_past_dirt(s) is not None and _past_dirt(s).from_node == texture)})
        image = texture.image
        space = image.colorspace_settings.name if image is not None else None
        alpha = image.alpha_mode if image is not None else None
        found[socket.name] = (link.from_socket.name, texture.inputs["Vector"].is_linked, fed, space, alpha)
    return found


def _in_space(image, space, alpha=None):
    """`image` read as the file reads it: the setup's image when it already is, else a copy for the NoTables materials
    only ('<name> NT <space> <Alpha>'), so the AKE materials keep reading theirs. B-42: the colour space (cloth _E,
    sRGB in the FBX setup, Non-Color in the file). X-22: the alpha mode (the file's textures are Straight, the setup's
    Channel Packed; Straight darkens the colour where the alpha is low, which is Tangtang's darker lower fringe)."""
    if image is None:
        return image
    space = space if space and image.colorspace_settings.name != space else None
    alpha = alpha if alpha and image.alpha_mode != alpha else None
    if space is None and alpha is None:
        return image
    name = " ".join([image.name, "NT"] + ([space] if space else []) + ([alpha.title()] if alpha else []))
    copy = bpy.data.images.get(name)
    if copy is None:
        copy = image.copy()
        copy.name = name
        copy["ky_notables"] = True
        for what, value, owner, attribute in (("colour space", space, copy.colorspace_settings, "name"),
                                              ("alpha", alpha, copy, "alpha_mode")):
            if not value:
                continue
            try:
                setattr(owner, attribute, value)
            except TypeError as error:   # one refused setting must not skip the other
                print("[Animate] NoTables %s %s not set on %s: %s" % (what, value, image.name, error))
    return copy


def _template(material):
    group = _main_group(material)
    dirt, rim = _helper(material, DIRT_GROUP), _helper(material, RIM_GROUP)
    d_link = next((s.links[0] for s in group.inputs if s.name.startswith("_D(sRGB)R") and s.is_linked), None)
    return {"tuning": _free_inputs(group), "straight": _straight_inputs(group),
            "dirt_mix": _dirt_mix(d_link.from_node) if d_link is not None else None,
            "method": getattr(material, "surface_render_method", None),
            "dirt": _free_inputs(dirt) if dirt else None, "rim": _free_inputs(rim) if rim else None}


def read_templates(path):
    """{kind or file material name: template}. A template is the file material's whole state that Animate mirrors
    (B-42): "tuning" every free input of the main group, "straight" the inputs fed straight from a texture, "method"
    its render method, "dirt" and "rim" the helper groups' inputs (or None). A kind maps to its _01 material.
    A shared material without AKE's group (X-24) gives {"method": ..., "plain": True}, under its name and its family."""
    key = (os.path.normpath(path), os.path.getmtime(path))
    if key in _CACHE:
        return _CACHE[key]
    with bpy.data.libraries.load(path, link=True) as (source, _target):
        names = sorted(m for m in source.materials if _NAMED.match(m) or _SHARED.match(m))
    templates = {}
    source, source_library = _linked(path, names)
    try:
        for name, material in source.items():
            if _main_group(material) is None:
                if _SHARED.match(name):
                    templates[name] = {"method": getattr(material, "surface_render_method", None), "plain": True}
                    templates.setdefault(_family(name), templates[name])
                continue
            templates[name] = _template(material)
            if _TEMPLATE.match(name):
                templates.setdefault(_FILE_KINDS[_TEMPLATE.match(name).group(1)], templates[name])
    finally:
        _unlink(source_library)
    _CACHE.clear()
    _CACHE[key] = templates
    return templates


def _helper_groups(path):
    """The three helper groups, appended once (no textures: they hold none)."""
    wanted = (DIRT_GROUP, RIM_GROUP, SOOT_GROUP)
    have = {name: next((g for g in bpy.data.node_groups if _base(g.name) == name and g.library is None
                        and g.get("ky_notables")), None) for name in wanted}
    missing = [name for name, group in have.items() if group is None]
    if missing:
        libraries = {lib.as_pointer() for lib in bpy.data.libraries}
        with bpy.data.libraries.load(path, link=False) as (source, target):
            target.node_groups = [name for name in missing if name in source.node_groups]
        drop_empty_libraries(libraries)          # no trace of the file
        for group in target.node_groups:
            if group is not None:
                group["ky_notables"] = True
                have[_base(group.name)] = group
    rim = have.get(RIM_GROUP)
    if rim is not None and not runs_here(rim):
        # Goo Engine nodes, undefined here: the rim would turn the character flat pink (X-11 render, 3 Dec 2026);
        # Animate's own rim from Blender's nodes takes its place (X-12)
        if rim.users == 0:
            bpy.data.node_groups.remove(rim)
        have[RIM_GROUP] = native_rim()
    return have


def native_rim():
    """NoTables' rim light from Blender's own nodes (X-12): the same inputs as 'Lit rimlight TANGTANG'. Its
    Curvature 'Scene Rim' becomes the camera-space normal near the silhouette (wider to the sides than up and down,
    as its Scale (1, 0.2, 1)); its Shader Info 'Diffuse Shading' becomes N.L with the LightDirection attribute that
    AKE's Light modifier writes from the Light empty. EEVEE and Cycles alike: no Shader to RGB.

    X-18: that N.L stands for Goo's 'Diffuse Shading': Goo colours the rim with it (x 20) and mixes the rim in by
    it clamped to 1. The Sun's share of it is RIM_SUN_DIFFUSE per N.L, unclamped: 0, as measured in Goo Engine 5.2.1
    for NoTables' materials, so the rim stays off under the Sun as it does in Goo. A rim of an older version is
    rebuilt in place: the materials keep their links to it."""
    group = next((g for g in bpy.data.node_groups if _base(g.name) == NATIVE_RIM and g.library is None
                  and g.get("ky_notables")), None)
    if group is not None and group.get("ky_rim_version") == RIM_VERSION:
        return group
    if group is None:
        group = bpy.data.node_groups.new(NATIVE_RIM, "ShaderNodeTree")
        group["ky_notables"] = True
    face = group.interface
    have = {(item.in_out, item.name) for item in face.items_tree if getattr(item, "in_out", None)}
    for name, in_out, kind, default in (("Shader", "OUTPUT", "NodeSocketShader", None),
                                        ("Shader", "INPUT", "NodeSocketShader", None),
                                        ("Rim Light Colour", "INPUT", "NodeSocketColor", (1, 1, 1, 1)),
                                        ("Strength", "INPUT", "NodeSocketFloat", 20.0)):
        if (in_out, name) not in have:
            made = face.new_socket(name, in_out=in_out, socket_type=kind)
            if default is not None:
                made.default_value = default
    group.nodes.clear()
    group["ky_rim_version"] = RIM_VERSION
    nodes, links = group.nodes, group.links

    def node(kind, x, y, **settings):
        made = nodes.new(kind)
        made.location = (x, y)
        for key, value in settings.items():
            setattr(made, key, value)
        return made

    gin, gout = node("NodeGroupInput", -1200, 0), node("NodeGroupOutput", 400, 0)
    geometry = node("ShaderNodeNewGeometry", -1200, -300)
    light = node("ShaderNodeAttribute", -1200, -600, attribute_type="GEOMETRY", attribute_name="LightDirection")
    toward = node("ShaderNodeVectorMath", -1000, -600, operation="NORMALIZE")
    links.new(light.outputs["Vector"], toward.inputs[0])
    facing = node("ShaderNodeVectorMath", -800, -500, operation="DOT_PRODUCT")
    links.new(geometry.outputs["Normal"], facing.inputs[0])
    links.new(toward.outputs["Vector"], facing.inputs[1])
    facing_light = node("ShaderNodeMath", -600, -500, operation="MAXIMUM")
    links.new(facing.outputs["Value"], facing_light.inputs[0])
    facing_light.inputs[1].default_value = 0.0
    lit = node("ShaderNodeMath", -450, -500, operation="MULTIPLY", label="Diffuse Shading")   # Goo's, unclamped
    links.new(facing_light.outputs["Value"], lit.inputs[0])
    lit.inputs[1].default_value = RIM_SUN_DIFFUSE
    mixed_in = node("ShaderNodeClamp", -300, -450)        # Goo's Mix factor: the Diffuse Shading clamped to 0..1
    links.new(lit.outputs["Value"], mixed_in.inputs["Value"])
    camera = node("ShaderNodeVectorTransform", -1000, -250, vector_type="NORMAL", convert_from="WORLD",
                  convert_to="CAMERA")
    links.new(geometry.outputs["Normal"], camera.inputs["Vector"])
    split = node("ShaderNodeSeparateXYZ", -800, -250)
    links.new(camera.outputs["Vector"], split.inputs["Vector"])
    upward = node("ShaderNodeMath", -600, -280, operation="MULTIPLY")
    links.new(split.outputs["Y"], upward.inputs[0])
    upward.inputs[1].default_value = RIM_SCALE_Y
    side = node("ShaderNodeCombineXYZ", -450, -250)
    links.new(split.outputs["X"], side.inputs["X"])
    links.new(upward.outputs["Value"], side.inputs["Y"])
    reach = node("ShaderNodeVectorMath", -300, -250, operation="LENGTH")
    links.new(side.outputs["Vector"], reach.inputs[0])
    edge = node("ShaderNodeMapRange", -150, -250, interpolation_type="SMOOTHSTEP")
    links.new(reach.outputs["Value"], edge.inputs["Value"])
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = RIM_EDGE
    mask = node("ShaderNodeMath", 0, -300, operation="MULTIPLY", use_clamp=True)
    links.new(edge.outputs["Result"], mask.inputs[0])
    links.new(mixed_in.outputs["Result"], mask.inputs[1])
    colour = node("ShaderNodeVectorMath", -150, -550, operation="SCALE")
    links.new(gin.outputs["Rim Light Colour"], colour.inputs[0])
    links.new(lit.outputs["Value"], colour.inputs["Scale"])
    glow = node("ShaderNodeEmission", 0, -550)
    links.new(colour.outputs["Vector"], glow.inputs["Color"])
    links.new(gin.outputs["Strength"], glow.inputs["Strength"])
    mix = node("ShaderNodeMixShader", 200, 0)
    links.new(mask.outputs["Value"], mix.inputs["Fac"])
    links.new(gin.outputs["Shader"], mix.inputs[1])
    links.new(glow.outputs["Emission"], mix.inputs[2])
    links.new(mix.outputs["Shader"], gout.inputs["Shader"])
    return group


def runs_here(group):
    """False when the group holds nodes this Blender does not know (Goo Engine's Shader Info, Curvature...)."""
    return not any(node.bl_idname == "NodeUndefined" for node in group.nodes)


# ---------------------------------------------------------------- applying
def kind_of(material):
    group = _main_group(material)
    if group is None:
        return None
    kind = _GROUP_KINDS[_base(group.node_tree.name)]
    if kind != "Base":
        return kind
    flag = group.inputs.get("Is Skin?")
    name = material.name.lower()
    return "Skin" if (flag is not None and flag.default_value) or any(w in name for w in _SKIN_WORDS) else "Cloth"


def _set(socket, value):
    try:
        socket.default_value = value
    except (TypeError, ValueError) as error:
        print("[Animate] NoTables setting %s not set: %s" % (socket.name, error))


def _texture_behind(socket):
    """The image texture feeding `socket` in the character's copy, through AKE's colour nodes and the dirt group."""
    link = _past_dirt(socket)
    for _step in range(8):
        if link is None:
            return None
        node = link.from_node
        if node.type == "TEX_IMAGE":
            return node
        if node.type not in _COLOUR_NODES:
            return None
        feed = next((s for s in node.inputs if s.is_linked and s.type in ("RGBA", "VECTOR")), None)
        link = feed.links[0] if feed is not None else None
    return None


def _mirror(new, template):
    """Make the copy's main group read as the file's material does (B-42): every free setting the file has (its link
    removed where the setup links it), textures straight in where the file has no colour nodes between, the file's
    UV on those textures, and its render method."""
    tree = new.node_tree
    group = _main_group(new)
    for name, value in template["tuning"].items():
        socket = group.inputs.get(name)
        if socket is None:
            continue
        for link in list(socket.links):
            tree.links.remove(link)
        _set(socket, value)
    for name, (output, reads_vector, fed, space, alpha) in template.get("straight", {}).items():
        socket = group.inputs.get(name)
        if socket is None:
            continue
        texture = next((t for t in (_texture_behind(group.inputs[n]) for n in [name] + list(fed)
                                    if group.inputs.get(n) is not None) if t is not None), None)
        if texture is None or texture.outputs.get(output) is None:
            continue
        tree.links.new(texture.outputs[output], socket)
        texture.image = _in_space(texture.image, space, alpha)
        if not reads_vector:
            for link in list(texture.inputs["Vector"].links):
                tree.links.remove(link)
    loose = True
    while loose:   # AKE's colour nodes (and the parallax group) that now feed nothing
        loose = [n for n in tree.nodes if (n.type in _COLOUR_NODES or (n.type == "GROUP" and n != group))
                 and n.outputs and not any(s.is_linked for s in n.outputs)]
        for node in loose:
            tree.nodes.remove(node)
    _set_method(new, template.get("method"))


def _set_method(material, method):
    if method and getattr(material, "surface_render_method", None) is not None:
        try:
            material.surface_render_method = method
        except (TypeError, ValueError) as error:
            print("[Animate] NoTables render method %s not set: %s" % (method, error))


def owns(material):
    """True for a NoTables copy: upstream's AKE sliders leave its Smoothness Max and Normal Strength alone (X-20)."""
    return material is not None and material.name.startswith(PREFIX)


def _copy(material):
    from setup_wizard.kyoushvi.shader_choice import _KEPT
    new = material.copy()
    new.name = PREFIX + material.name
    new.use_fake_user = False   # B-46: the original's fake user, and its tag, stay with the original
    for key in [k for k in new.keys() if k.startswith("ake_") or k == _KEPT]:
        del new[key]   # upstream's AKE baselines (colours, Eyes Brightness) are retaken from NoTables' values (X-20)
    return new


def _plain_template(material, templates):
    """The file's shared material for one without AKE's group (X-24), when the file renders it another way."""
    template = templates.get(_base(material.name)) or templates.get(_family(material.name))
    if template is None or not template.get("plain") or not template["method"]:
        return None
    return template if template["method"] != getattr(material, "surface_render_method", None) else None


def _notables_material(material, kind, template, groups):
    new = _copy(material)
    tree = new.node_tree
    group = _main_group(new)
    _mirror(new, template)
    if template["dirt"] is not None and groups.get(DIRT_GROUP) is not None:
        link = next((each for each in tree.links if each.to_node == group
                     and each.to_socket.name.startswith("_D(sRGB)R")), None)
        if link is not None:
            dirt = tree.nodes.new("ShaderNodeGroup")
            dirt.node_tree = groups[DIRT_GROUP]
            dirt.name = dirt.label = "NoTables Dirt"
            dirt.location = (group.location.x - 250, group.location.y + 200)
            for name, value in template["dirt"].items():
                if dirt.inputs.get(name) is not None:
                    _set(dirt.inputs[name], value)
            source, target = link.from_socket, link.to_socket
            tree.links.new(source, dirt.inputs[0])
            factor = template.get("dirt_mix")
            if factor is None:
                tree.links.new(dirt.outputs[0], target)
            else:   # the face: only part of the dirt, as in the file
                mix = tree.nodes.new("ShaderNodeMix")
                mix.data_type, mix.blend_type = "RGBA", "MIX"
                mix.name = mix.label = "NoTables Dirt Mix"
                mix.location = (group.location.x - 120, group.location.y + 250)
                _by_id(mix, "Factor_Float").default_value = factor
                tree.links.new(dirt.outputs[0], _by_id(mix, "A_Color"))
                tree.links.new(source, _by_id(mix, "B_Color"))
                tree.links.new(next(o for o in mix.outputs if o.identifier == "Result_Color"), target)
    if template["rim"] is not None and groups.get(RIM_GROUP) is not None:
        out = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) or \
            next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is not None and out.inputs["Surface"].is_linked:
            rim = tree.nodes.new("ShaderNodeGroup")
            rim.node_tree = groups[RIM_GROUP]
            rim.name = rim.label = "NoTables Rim"
            rim.location = (out.location.x - 200, out.location.y - 150)
            for name, value in template["rim"].items():
                if rim.inputs.get(name) is not None:
                    _set(rim.inputs[name], value)
            source = out.inputs["Surface"].links[0].from_socket
            tree.links.new(source, rim.inputs[0])
            tree.links.new(rim.outputs[0], out.inputs["Surface"])
    return new


def dirt_of(modifier):
    item = next((i for i in modifier.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and i.name == "Dirt"), None)
    if item is None:
        return 0.0
    from setup_wizard.utils.modifier_utils import get_modifier_property
    return float(get_modifier_property(modifier, item.identifier) or 0.0)


def set_dirt(rig, value):
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi.shader_choice import _set_input
    for obj in pm.character_meshes(bpy.context.scene, [rig]):
        modifier = obj.modifiers.get(DIRT_MODIFIER)
        if modifier is not None and modifier.node_group is not None:
            _set_input(modifier, "Dirt", float(value))
            obj.update_tag()


# ---------------------------------------------------------------- the file's colour-management Curves (X-20)
_VIEW_KEY = "ky_notables_view"   # scene: {"before": state before the first NoTables Apply, "set": what Apply set}
_LIGHT_KEY = "ky_notables_light"  # rig: {"before": {light empty: its matrix_basis rows}, "set": direction Apply set}
_WORLD_KEY = "ky_notables_world_before"   # scene: {"before": its world's name ("" for none), "set": NoTables' world}
_WORLD_TAG = "ky_notables_world"  # on a world Apply appended: the NoTables file it came from
_WORLD_KEPT = "ky_shader_kept"    # on the scene's own world: Animate gave it a fake user meanwhile (as B-46)
_XIYAG_LOOK = "ky_shader_scene_look"   # scene: the look XIYAG's bridge noted on its first use (shader_choice)
WORLD_USERS = (KEY, "XIYAG_FILE")  # the shaders that put their file's world on the scene (X-23, xiyag_file X-25)
_SCENE_CACHE = {}                # (notables path, its mtime) -> {"view": Curves state, "light": LC - LF direction, ...}
_LOD = re.compile(r"^(.*_lod\d+)")
LIGHT_CLOSE = 1e-4               # a light empty whose matrix is this close to what Apply left was not touched since


def _view_state(view):
    """The Curves part of a scene's colour management, as plain data."""
    mapping = view.curve_mapping
    return {"use": bool(view.use_curve_mapping), "tone": mapping.tone,
            "black": [round(v, 5) for v in mapping.black_level], "white": [round(v, 5) for v in mapping.white_level],
            "curves": [[[round(p.location[0], 5), round(p.location[1], 5)] for p in c.points]
                       for c in mapping.curves]}


def _set_view(view, state):
    mapping = view.curve_mapping
    view.use_curve_mapping = state["use"]
    mapping.tone = state["tone"]
    mapping.black_level, mapping.white_level = state["black"], state["white"]
    for curve, wanted in zip(mapping.curves, state["curves"]):
        while len(curve.points) > 2:
            curve.points.remove(curve.points[1])
        curve.points[0].location, curve.points[-1].location = wanted[0], wanted[-1]
        for x, y in wanted[1:-1]:
            curve.points.new(x, y)
    mapping.update()


def _light_pair(objects):
    """(LC, LF) of the file's light: the empties '<prefix>LC' and '<prefix>LF' (Tangtang's 'Tangtang LC' and
    'Tangtang LF', what its light-direction modifier reads); the first prefix by name when there are more."""
    # 'Tangtang LC' wins over a leftover 'Tangtang LC.001': names without a suffix come last
    named = {_base(obj.name): obj for obj in sorted(objects, key=lambda obj: _base(obj.name) == obj.name)}
    prefixes = sorted(name[:-2] for name in named if name.endswith("LC") and name[:-2] + "LF" in named)
    return (named[prefixes[0] + "LC"], named[prefixes[0] + "LF"]) if prefixes else None


def _light_direction(scene):
    """The direction towards the light of the (linked) file scene: LC - LF, as AKE and NoTables read it (X-14), at the
    scene's frame, or None. A file keeps no world matrices (runtime data) and Tangtang's LC / LF follow an animated
    'Tangtang Light' through Child Of constraints, so the pair is evaluated in a scene of its own, removed after."""
    pair = _light_pair(scene.objects)
    if pair is None:
        return None
    needed, pending = [], list(pair)      # the pair and what moves it: parents, constraint and driver targets
    while pending:
        obj = pending.pop()
        if not isinstance(obj, bpy.types.Object) or obj in needed:
            continue
        needed.append(obj)
        pending.append(obj.parent)
        for constraint in obj.constraints:
            pending.append(getattr(constraint, "target", None))
            pending.extend(target.target for target in getattr(constraint, "targets", ()))
        drivers = obj.animation_data.drivers if obj.animation_data else ()
        pending.extend(target.id for driver in drivers for variable in driver.driver.variables
                       for target in variable.targets)
    temporary = bpy.data.scenes.new("KY NoTables light (temporary)")
    try:
        for obj in needed:
            temporary.collection.objects.link(obj)
        temporary.frame_current = scene.frame_current
        layer = temporary.view_layers[0]
        layer.update()                 # makes and evaluates the scene's depsgraph (None before)
        lc, lf = (obj.evaluated_get(layer.depsgraph).matrix_world.translation.copy() for obj in pair)
    finally:
        bpy.data.scenes.remove(temporary)
    vector = lc - lf
    return [round(v, 6) for v in vector.normalized()] if vector.length > 1e-6 else None


def _mesh_key(name):
    """A mesh's name up to its lod: 'S_actor_tangtang_fur_01_lod0' for the file's mesh and for the FBX setup's
    'S_actor_tangtang_fur_01_lod0_20' (X-22); None for a name without a lod."""
    found = _LOD.match(_base(name))
    return found.group(1) if found else None


def _mesh_materials(scene):
    """{mesh key: sorted names of the file's materials on that mesh's faces} for the scene's meshes (X-22)."""
    found = {}
    # 'S_..._lod0' wins over a leftover 'S_..._lod0.001': names without a suffix come last
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type != "MESH" or key is None or not obj.data.polygons:
            continue
        indices = [0] * len(obj.data.polygons)
        obj.data.polygons.foreach_get("material_index", indices)
        slots = obj.material_slots
        found[key] = sorted({_base(slots[i].material.name) for i in set(indices)
                             if i < len(slots) and slots[i].material is not None})
    return found


def _shadow_proxies(scene):
    """X-25: {mesh key: offset} for the scene's meshes whose geometry nodes add a shadow-only copy of the mesh moved
    along the light (XIYAG's 'Shadow Proxy': Pos Offset times the direction towards the light; -0.17 on Fluorite's
    coat, so the coat's shadow falls 17 cm farther than the coat)."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    found = {}
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type != "MESH" or key is None:
            continue
        for modifier in obj.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None or not modifier.show_render:
                continue
            inputs = {item.name: item for item in group.interface.items_tree if getattr(item, "in_out", "") == "INPUT"}
            if "Shadow Proxy" not in inputs or "Pos Offset" not in inputs:
                continue
            value = get_modifier_property(modifier, inputs["Pos Offset"].identifier)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                found[key] = float(value)
    return found


_OUTLINE_WORDS = ("outline", "描边")


def _plain(value):
    """A modifier input's value as JSON: numbers, flags and text as they are, a data-block as [kind, name]."""
    if isinstance(value, bpy.types.ID):
        return [value.id_type, value.name]
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    try:
        return [float(v) for v in value]
    except TypeError:
        return None


def _plain_inputs(modifier, items, by):
    """{item.<by>: value as JSON} of the modifier's `items`, leaving out a value JSON cannot hold (X-27 does not set
    it back)."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    found = {}
    for item in items:
        value = get_modifier_property(modifier, item.identifier)
        plain = _plain(value)
        if plain is not None or value is None:
            found[getattr(item, by)] = plain
    return found


def outline_like(modifier):
    """A geometry nodes modifier named for an outline, or whose group is."""
    group = modifier.node_group
    return any(word in group.name.lower() or word in modifier.name.lower() for word in _OUTLINE_WORDS)


def material_inputs(group):
    """X-31: the group's Material inputs (interface items)."""
    return [item for item in group.interface.items_tree if item.item_type == "SOCKET" and item.in_out == "INPUT"
            and item.socket_type == "NodeSocketMaterial"]


_NODE_KINDS = ("operation", "data_type", "domain", "mode", "blend_type")


def node_kind(node):
    """X-31: what a node does beyond its type (a Math node's operation...), to tell two nodes of one name apart."""
    return [value if isinstance(value, str) else None for value in (getattr(node, name, None) for name in _NODE_KINDS)]


def _node_values(group):
    """X-31: {node name: [bl_idname, {input identifier: value}, node_kind]} of the group's top-level nodes: the inputs
    no link feeds that hold a number, a vector or a flag (the see-through group's offset Scale)."""
    found = {}
    for node in group.nodes:
        values = {}
        for socket in node.inputs:
            value = getattr(socket, "default_value", None)
            if socket.is_linked or not socket.enabled or value is None or isinstance(value, (bpy.types.ID, str)):
                continue
            plain = _plain(value)
            if isinstance(plain, (bool, int, float)) or (isinstance(plain, list) and plain):
                values[socket.identifier] = plain
        if values:
            found[node.name] = [node.bl_idname, values, node_kind(node)]
    return found


def _face_nodes(scene):
    """X-31: {mesh key: [{"group": name, "inputs": {input name: material name or None}, "values": _node_values}]}
    for the scene's meshes: each geometry nodes modifier it renders that has Material inputs and is not an outline
    (the Tangtang face's eye see-through '眼透位移' and its FaceMat '光线投射')."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    found = {}
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type != "MESH" or key is None:
            continue
        specs = []
        for modifier in obj.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None or not modifier.show_render or outline_like(modifier):
                continue
            items = material_inputs(group)
            if not items:
                continue
            inputs = {}
            for item in items:
                value = get_modifier_property(modifier, item.identifier)
                inputs[item.name] = value.name if isinstance(value, bpy.types.Material) else None
            specs.append({"group": group.name, "inputs": inputs, "values": _node_values(group)})
        found[key] = specs
    return found


def _outlines(scene):
    """X-27: {mesh key: {"group": name, "inputs": {input name: value}, "viewport": shown there} or None} for the
    scene's meshes: the outline
    geometry nodes modifier each renders (XIYAG's '平滑描边': a group or modifier named for an outline, with a
    Material input), None for a mesh with none."""
    found = {}
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type != "MESH" or key is None:
            continue
        found[key] = None
        for modifier in obj.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None or not modifier.show_render:
                continue
            if not outline_like(modifier):
                continue
            inputs = [item for item in group.interface.items_tree if item.item_type == "SOCKET"
                      and item.in_out == "INPUT" and item.socket_type != "NodeSocketGeometry"]
            if not any(item.socket_type == "NodeSocketMaterial" for item in inputs):
                continue
            # X-30: "viewport", whether the file shows it in the viewport (Tangtang: only in renders on the cloth)
            found[key] = {"group": group.name, "inputs": _plain_inputs(modifier, inputs, "name"),
                          "viewport": modifier.show_viewport}
            break
    return found


def _mesh_faces(scene):
    """X-28: {mesh key: [faces, face corners]} for the scene's meshes: a character mesh with other counts is not the
    file's mesh (the Tangtang file's author edited the face, body and cloth)."""
    found = {}
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type == "MESH" and key is not None:
            found[key] = [len(obj.data.polygons), len(obj.data.loops)]
    return found


def _mesh_normals(scene):
    """X-29: {mesh key: {"custom": the file's mesh has custom normals, "weld": a Weld modifier joins it again, "mesh":
    its mesh's name (X-32)}} for the scene's meshes (the Tangtang file: only the face has custom normals, the body is
    welded)."""
    found = {}
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type == "MESH" and key is not None:
            found[key] = {"custom": obj.data.has_custom_normals,
                          "weld": any(m.type == "WELD" and (m.show_viewport or m.show_render) for m in obj.modifiers),
                          "mesh": obj.data.name}
    return found


def _hidden_meshes(scene):
    """X-25: mesh keys of the scene's meshes that are not rendered (XIYAG hides Fluorite's hair shadow mesh)."""
    found = {}
    for obj in sorted(scene.objects, key=lambda obj: _base(obj.name) == obj.name):
        key = _mesh_key(obj.name)
        if obj.type == "MESH" and key is not None:
            found[key] = obj.hide_render
    return sorted(key for key, hidden in found.items() if hidden)


def _read_scene(path):
    """The file's first scene: its Curves, its light direction, which materials its meshes wear and its world's
    name (linked, read, unlinked; about 2 s on the Tangtang file)."""
    key = (os.path.normpath(path), os.path.getmtime(path))
    if key in _SCENE_CACHE:
        return _SCENE_CACHE[key]
    before = set(bpy.data.libraries)
    with bpy.data.libraries.load(path, link=True) as (source, target):
        target.scenes = list(source.scenes)[:1]
    try:
        scene = target.scenes[0] if target.scenes else None
        found = {"view": _view_state(scene.view_settings) if scene else None, "light": None, "light_error": None,
                 "meshes": _mesh_materials(scene) if scene else {},
                 "proxies": _shadow_proxies(scene) if scene else {},
                 "hidden": _hidden_meshes(scene) if scene else [],
                 "outlines": _outlines(scene) if scene else {},
                 "faces": _mesh_faces(scene) if scene else {},
                 "normals": _mesh_normals(scene) if scene else {},
                 "face_nodes": _face_nodes(scene) if scene else {},
                 "world": scene.world.name if scene and scene.world else None,
                 # X-25: the rest of the colour management, for XIYAG's file (NoTables takes only the Curves)
                 "colour": {"transform": scene.view_settings.view_transform, "look": scene.view_settings.look,
                            "exposure": round(scene.view_settings.exposure, 5),
                            "gamma": round(scene.view_settings.gamma, 5)} if scene else None}
        try:
            found["light"] = _light_direction(scene) if scene else None
        except RuntimeError as error:   # the materials and Curves still apply; the message names it
            found["light_error"] = str(error)
    finally:
        for library in [lib for lib in bpy.data.libraries if lib not in before]:
            bpy.data.libraries.remove(library)
    _SCENE_CACHE.clear()
    _SCENE_CACHE[key] = found
    return found


def read_view(path):
    """The Curves of the file's first scene, or None."""
    return _read_scene(path)["view"]


def read_light(path):
    """The direction towards the light of the file's first scene (X-21), or None when it has no LC / LF pair."""
    return _read_scene(path)["light"]


def _apply_view(scene, path):
    state = read_view(path)
    if state is None:
        return False
    stored = json.loads(scene.get(_VIEW_KEY, "null")) or {"before": _view_state(scene.view_settings)}
    _set_view(scene.view_settings, state)
    stored["set"] = _view_state(scene.view_settings)
    scene[_VIEW_KEY] = json.dumps(stored)
    return True


def _restore_view(scene, rig):
    """Back to the Curves before NoTables once no character of the scene uses it, unless the user changed them."""
    from setup_wizard.kyoushvi.shader_choice import APPLIED
    stored = json.loads(scene.get(_VIEW_KEY, "null"))
    if stored is None or any(o != rig and o.get(APPLIED) == KEY for o in scene.objects):
        return
    if _view_state(scene.view_settings) == stored.get("set"):
        _set_view(scene.view_settings, stored["before"])
    del scene[_VIEW_KEY]


def _rows(matrix):
    return [list(row) for row in matrix]


def _apply_light(scene, rig, path):
    """X-21: aim the character's light empties as the file's light (measured on Tangtang: the file's comes from
    Turn 6.5 deg, Height 39 deg, a set-up character's from the front at Height 0, which lit hair and cloth evenly).
    Each empty's matrix before the first Apply and right after it is kept on the rig. An animated empty keeps its keys.
    Returns {"turn", "height" (degrees), "aimed": count, "animated": [names]}, {"error": text} when the file's light
    could not be read, or None when the file or the character has no light."""
    from mathutils import Vector

    from setup_wizard.kyoushvi import light_aim
    wanted = read_light(path)
    if _read_scene(path)["light_error"]:
        return {"error": _read_scene(path)["light_error"]}
    lights = light_aim.lights(scene, rig)
    if wanted is None or not lights:
        return None
    turn, height = light_aim.turn_height(Vector(wanted))
    stored = json.loads(rig.get(_LIGHT_KEY, "null")) or {"before": {}, "after": {}}
    aimed, animated = 0, []
    for light in lights:
        if light_aim.is_animated(light):
            animated.append(light.name)
            continue
        stored["before"].setdefault(light.name, _rows(light.matrix_basis))
        light_aim.aim(light, turn, height)
        stored["after"][light.name] = _rows(light.matrix_basis)
        aimed += 1
    if stored["before"]:
        rig[_LIGHT_KEY] = json.dumps(stored)
    return {"turn": math.degrees(turn), "height": math.degrees(height), "aimed": aimed, "animated": animated}


def _restore_light(scene, rig):
    """Back to the light before NoTables, unless the user turned, moved or keyed it after Apply."""
    from mathutils import Matrix

    from setup_wizard.kyoushvi import light_aim
    stored = json.loads(rig.get(_LIGHT_KEY, "null"))
    if stored is None:
        return
    for light in light_aim.lights(scene, rig):
        rows, after = stored["before"].get(light.name), stored.get("after", {}).get(light.name)
        if rows is None or after is None or light_aim.is_animated(light):
            continue
        if all(abs(a - b) < LIGHT_CLOSE for now, then in zip(light.matrix_basis, after) for a, b in zip(now, then)):
            light.matrix_basis = Matrix(rows)
    del rig[_LIGHT_KEY]


# ---------------------------------------------------------------- the file's world (X-23)
def _file_world(path, name):
    """NoTables' world `name` from the file at `path`: the one Apply appended before, else appended now. The images
    it brings along are tagged as _in_space's copies, so remove() deletes them once nothing uses them."""
    key = os.path.normcase(os.path.normpath(path))   # one copy also when two characters spell the path differently
    for world in bpy.data.worlds:
        if world.get(_WORLD_TAG) == key and world.library is None:
            return world
    images = {image.as_pointer() for image in bpy.data.images}
    libraries = {library.as_pointer() for library in bpy.data.libraries}
    with bpy.data.libraries.load(path, link=False) as (source, target):
        target.worlds = [name] if name in source.worlds else []
    drop_empty_libraries(libraries)
    world = target.worlds[0] if target.worlds else None
    if world is None:
        return None
    world.use_fake_user = False   # a fake user from the file would keep it after back to AKE
    world[_WORLD_TAG] = key
    for image in bpy.data.images:
        if image.as_pointer() not in images:
            image["ky_notables"] = True
    return world


def _keep_world(world):
    """The scene's own world keeps a fake user while NoTables' world holds the scene, so a save keeps it (as B-46)."""
    if world is not None and world.library is None and not world.use_fake_user:
        world.use_fake_user = True
        world[_WORLD_KEPT] = True


def _release_world(name):
    world = bpy.data.worlds.get(name) if name else None
    if world is not None and _WORLD_KEPT in world:
        world.use_fake_user = False
        del world[_WORLD_KEPT]


def _apply_world(scene, path):
    """X-23: light the scene with the file's world, as Goo shows the file (Tangtang's: a packed HDR for the light, a
    flat grey for the camera). Returns "set", "background" when the Shot background's own world is on (it stays), or
    None when the file has no world."""
    from setup_wizard.kyoushvi.shot_extras import WORLD_NAME
    name = _read_scene(path).get("world")
    if not name:
        return None
    current = scene.world
    if current is not None and current.name == WORLD_NAME:
        return "background"
    world = _file_world(path, name)
    if world is None:
        return None
    stored = json.loads(scene.get(_WORLD_KEY, "null"))
    if current != world and (stored is None or current is None or current.name != stored.get("set")):
        # first Apply in this scene, or the world was changed since: that one is the scene's own now
        if stored is not None:
            _release_world(stored["before"])
        stored = {"before": current.name if current is not None else ""}
        _keep_world(current)
    elif stored is None:
        # the scene shows NoTables' world already (left on when its own world was deleted): it is its own now
        stored = {"before": world.name}
    scene.world = world
    stored["set"] = world.name
    scene[_WORLD_KEY] = json.dumps(stored)
    return "set"


def _restore_world(scene, rig):
    """Back to the scene's own world once no character of the scene uses NoTables, unless the user picked another
    world since. NoTables' worlds nothing uses any more are deleted (their images go with remove()'s copies)."""
    from setup_wizard.kyoushvi import shot_extras
    from setup_wizard.kyoushvi.shader_choice import APPLIED
    stored = json.loads(scene.get(_WORLD_KEY, "null"))
    if stored is None or any(o != rig and o.get(APPLIED) in WORLD_USERS for o in scene.objects):
        return
    del scene[_WORLD_KEY]
    before = bpy.data.worlds.get(stored["before"]) if stored["before"] else None
    if stored["before"] and before is None:
        # the user deleted the scene's own world: NoTables' stays the scene's world, also for a Shot background or
        # XIYAG that noted it, so the scene never ends up with no world
        return
    if scene.world is not None and scene.world.name == stored.get("set"):
        scene.world = before
    waiting = False   # a Shot background or XIYAG gives the own world back later: it keeps its fake user till then
    if scene.get(shot_extras._ORIGINAL_WORLD_KEY) == stored.get("set"):
        # a Shot background put on top of NoTables' world noted it as the scene's own: its Keep gives this one back
        scene[shot_extras._ORIGINAL_WORLD_KEY] = stored["before"]
        waiting = True
    look = json.loads(scene.get(_XIYAG_LOOK, "null"))
    if look is not None and look.get("world") == stored.get("set"):
        # the same for the look XIYAG's bridge noted on its first use: leaving XIYAG brings this one back
        look["world"] = stored["before"]
        scene[_XIYAG_LOOK] = json.dumps(look)
        waiting = True
    if not waiting or scene.world == before:
        _release_world(stored["before"])
    for world in [w for w in bpy.data.worlds if w.get(_WORLD_TAG) and w.users == 0 and w.library is None]:
        bpy.data.worlds.remove(world)


def apply(scene, rig, path):
    """Switch the character's AKE materials to NoTables copies. Returns facts for the report."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi.shader_choice import APPLIED, _SLOTS, keep_original
    templates = read_templates(path)
    if not any(not template.get("plain") for template in templates.values()):
        raise ValueError("no NoTables materials in %s" % os.path.basename(path))
    groups = _helper_groups(path)
    found = _read_scene(path)
    worn = found["meshes"]
    meshes = pm.character_meshes(scene, [rig])
    own = {}    # the character's own (AKE) materials by game name, for a mesh that wears another one in the file
    for obj in meshes:
        for slot in obj.material_slots:
            if slot.material is not None and not slot.material.name.startswith(PREFIX):
                own.setdefault(_base(slot.material.name), slot.material)
    made, skipped = {}, []
    for obj in meshes:
        slots = json.loads(obj.get(_SLOTS, "null")) or [s.material.name if s.material else None
                                                         for s in obj.material_slots]
        dirty = False
        for slot in obj.material_slots:
            material = slot.material
            if material is None or material.name.startswith(PREFIX):
                dirty = dirty or bool(material and _helper(material, DIRT_GROUP))
                continue
            kind = kind_of(material)
            if kind is None:
                # X-24: no AKE group (the eye shadow): only the file's render method, on a copy (the setup
                # renders the eye shadow Blended, NoTables' file Dithered)
                plain = _plain_template(material, templates)
                if plain is not None:
                    if material.name not in made:
                        made[material.name] = _copy(material)
                        _set_method(made[material.name], plain["method"])
                    slot.material = made[material.name]
                    keep_original(material)
                continue
            # the file's material of the same name (the FBX setup names them as the game does)
            source, template = material, templates.get(_base(material.name))
            if template is not None and template.get("plain"):
                template = None
            if template is None:
                # X-22: the file has no such material, but dresses this mesh in one material of its own (Tangtang's
                # fur wears the hair material, where the FBX setup gives fur_01 / furhair_01): the character's
                # material of that name, as the file shades it
                wears = worn.get(_mesh_key(obj.name)) or []
                if len(wears) == 1 and wears[0] in templates and not templates[wears[0]].get("plain") \
                        and own.get(wears[0]) is not None:
                    source, template = own[wears[0]], templates[wears[0]]
                    kind = kind_of(source) or kind
            template = template or templates.get(kind)     # else the kind's _01
            if template is None:
                skipped.append(material.name)
                continue
            if source.name not in made:
                made[source.name] = _notables_material(source, kind, template, groups)
            slot.material = made[source.name]
            keep_original(material)      # B-46: saved with the file while the copy holds its slots
            dirty = dirty or _helper(made[source.name], DIRT_GROUP) is not None
        if any(s.material and s.material.name.startswith(PREFIX) for s in obj.material_slots):
            obj[_SLOTS] = json.dumps(slots)
        if dirty and groups.get(SOOT_GROUP) is not None and obj.modifiers.get(DIRT_MODIFIER) is None:
            modifier = obj.modifiers.new(DIRT_MODIFIER, "NODES")
            modifier.node_group = groups[SOOT_GROUP]
    set_dirt(rig, getattr(rig, "ky_notables_dirt", 0.0))
    rig[APPLIED] = KEY
    curves = _apply_view(scene, path)
    light = _apply_light(scene, rig, path)
    world = _apply_world(scene, path)
    from setup_wizard.kyoushvi import notables_face_nodes, notables_face_normals, notables_normals, notables_outline
    outline = notables_outline.apply(scene, rig, path, found)
    normals = notables_normals.apply(scene, rig, found)    # X-29: after the outline, to sit before it
    face_nodes = notables_face_nodes.apply(scene, rig, path, found)    # X-31: after the slots hold the copies
    face_normals = notables_face_normals.apply(scene, rig, path, found)    # X-32
    return {"materials": len(made), "skipped": sorted(set(skipped)), "rim": groups.get(RIM_GROUP) is not None,
            "curves": curves, "light": light, "world": world, "outline": outline, "normals": normals,
            "face_nodes": face_nodes, "face_normals": face_normals}


def remove(scene, rig):
    """Back to AKE. Returns (how many materials could not go back, B-46: a file saved before Animate kept them; the
    meshes whose outline could not all come back, X-28; the face modifiers and normals that could not go back, X-31
    and X-32)."""
    from setup_wizard.kyoushvi import notables_face_nodes, notables_face_normals, notables_normals, notables_outline
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi.shader_choice import APPLIED, _SLOTS, release_originals, restore_slots
    nodes_lost = notables_face_nodes.remove(scene, rig)  # X-31: first, so the copies it named are free to go below
    nodes_lost += notables_face_normals.remove(scene, rig)   # X-32
    notables_normals.remove(scene, rig)     # X-29
    outlines_lost = notables_outline.remove(scene, rig)
    copies, lost = set(), 0
    for obj in pm.character_meshes(scene, [rig]):
        modifier = obj.modifiers.get(DIRT_MODIFIER)
        if modifier is not None:
            obj.modifiers.remove(modifier)
        slots = json.loads(obj.get(_SLOTS, "null"))
        if slots is None:
            continue
        copies.update(slot.material.name for slot in obj.material_slots
                      if slot.material is not None and slot.material.name.startswith(PREFIX))
        lost += restore_slots(obj, slots, PREFIX)
        del obj[_SLOTS]
    release_originals()
    for name in copies:
        material = bpy.data.materials.get(name)
        if material is not None and material.users == 0:
            bpy.data.materials.remove(material)
    _restore_world(scene, rig)          # before the images: the world's own go with them
    for image in [i for i in bpy.data.images if i.get("ky_notables") and i.users == 0 and i.library is None]:
        bpy.data.images.remove(image)   # _in_space's copies, now unused
    _restore_view(scene, rig)
    _restore_light(scene, rig)
    if APPLIED in rig:
        del rig[APPLIED]
    return lost, outlines_lost, nodes_lost


# ---------------------------------------------------------------- Blender glue
def _dirt_changed(rig, _context):
    from setup_wizard.kyoushvi.shader_choice import APPLIED
    if rig.get(APPLIED) == KEY:
        set_dirt(rig, rig.ky_notables_dirt)


class KYOUSHVI_OT_PickNotablesFile(Operator):
    bl_idname = "kyoushvi.pick_notables_file"
    bl_label = "Find NoTables File..."
    bl_description = ("Pick NoTables' shader file ('Tangtang TO DISTRIBUTE.blend'). Animate remembers it for every "
                      "character and only reads its settings; the file itself is never changed or copied")
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.blend", options={"HIDDEN"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, _context):
        path = os.path.normpath(bpy.path.abspath(self.filepath))
        if not os.path.isfile(path) or not path.lower().endswith(".blend"):
            self.report({"ERROR"}, "Pick a .blend file")
            return {"CANCELLED"}
        try:
            if not looks_like_notables(path):
                self.report({"ERROR"}, "%s has no NoTables shader in it" % os.path.basename(path))
                return {"CANCELLED"}
            remember_file(path)
        except OSError as error:
            self.report({"ERROR"}, "Could not use the file: %s" % error)
            return {"CANCELLED"}
        self.report({"INFO"}, "NoTables shader: %s. Press Apply to use it" % os.path.basename(path))
        return {"FINISHED"}


CLASSES = (KYOUSHVI_OT_PickNotablesFile,)


def register_props():
    bpy.types.Object.ky_notables_dirt = bpy.props.FloatProperty(
        name="Dirt", default=0.0, min=0.0, max=1.0, update=_dirt_changed,
        description="NoTables shader: how dirty and dusty this character's clothes, skin and hair look. 0 is clean")


def unregister_props():
    _CACHE.clear()
    _SCENE_CACHE.clear()
    if hasattr(bpy.types.Object, "ky_notables_dirt"):
        del bpy.types.Object.ky_notables_dirt
