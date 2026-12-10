# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Check the finished character for problems the setup log cannot prove.

Two audits look at the data itself, not at what the log says was searched for:
- collect_audit() runs in the setup worker right before the result is saved: which images the materials really
  use and whether their files exist and can be read, and whether any driver ended up invalid.
- audit_scene() runs in the user's own Blender once the character was added to the scene (S1-11, SETUP-08):
  the rig is marked as a character, every texture is there and readable, outlines and the light direction
  arrived, and the scene's colour is the game's. Its findings are merged into the stored Setup Report.

Q-21 (docs/kyoushvi/specs/Q-21.md, findings SETUP-09, RELIABILITY-15): the worker audit also says which images the
character's materials really sample ("sampled_images": a texture the setup did not find in the folder but the
character already holds a readable copy of is not missing), and for every material on a character mesh which meshes
wear it and whether its base colour slot holds a readable image ("parts", to name the meshes of a part that looks
broken). base_colour_nodes() is also what Repair Look (texture_fix) fills.
"""
import os
import re

import bpy

from setup_wizard.kyoushvi import texture_search

_MAX_EXAMPLES = 5
# The light-direction inputs of the game shaders' geometry nodes (as in shot_extras._LIGHT_SOCKETS).
_LIGHT_INPUTS = {"light direction", "light", "main light direction", "光照方向"}
_OUTLINE_WORDS = ("outline", "描边")
# The view transform upstream gives a game's first scene (isolation_service.sync_scene_environment).
_GAME_VIEW = {"ARKNIGHTS_ENDFIELD": "AgX"}
_DEFAULT_VIEW = "Standard"


def _is_inside(path, folder):
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder + os.sep)


def _images_by_material(objects):
    """Map every image reachable from the objects' materials (node groups included) to its users."""
    users = {}

    def walk(tree, material_name, seen):
        if tree is None or tree in seen:
            return
        seen.add(tree)
        for node in tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                users.setdefault(node.image, set()).add(material_name)
            elif node.type == "GROUP":
                walk(node.node_tree, material_name, seen)

    materials = {slot.material for obj in objects if obj.type == "MESH"
                 for slot in obj.material_slots if slot.material}
    for material in materials:
        walk(material.node_tree, material.name, set())
    return users


def _file_path(image):
    return bpy.path.abspath(image.filepath, library=image.library) if image.filepath else ""


def _checked_images(objects):
    """(image, materials, path) for every file image the objects use that is not packed."""
    for image, materials in _images_by_material(objects).items():
        if image.source not in ("FILE", "SEQUENCE") or image.packed_file is not None:
            continue
        yield image, materials, _file_path(image)


def _missing_used_images(objects, character_dir):
    missing = []
    for image, materials, filepath in _checked_images(objects):
        if filepath and os.path.isfile(filepath):
            continue
        in_character_dir = bool(filepath and character_dir and _is_inside(filepath, character_dir))
        missing.append({
            "name": image.name,
            "filepath": filepath,
            "origin": "character" if in_character_dir else "other",
            "materials": sorted(materials),
        })
    return sorted(missing, key=lambda item: item["name"])


def _unreadable_used_images(objects, load=False):
    """Images whose file exists but cannot be read (ENG-V3): a bad header, or a 0 x 0 image once loaded.

    With load=True an image Blender has not loaded yet is loaded to see its size (the worker can afford it;
    in the user's Blender only the file header is read, which costs nothing).
    """
    found = []
    for image, materials, filepath in _checked_images(objects):
        if not filepath or not os.path.isfile(filepath):
            continue
        reason = texture_search.unreadable_reason(filepath)
        if not reason and (load or image.has_data) and tuple(image.size) == (0, 0):
            reason = "Blender reads it as a 0 x 0 image"
        if reason:
            found.append({"name": image.name, "filepath": filepath, "reason": reason, "materials": sorted(materials)})
    return sorted(found, key=lambda item: item["name"])


def _invalid_drivers(objects):
    owners = set()
    for obj in objects:
        owners.add(obj)
        if obj.data is not None:
            owners.add(obj.data)
            shape_keys = getattr(obj.data, "shape_keys", None)
            if shape_keys is not None:
                owners.add(shape_keys)
    count = 0
    examples = []
    for owner in sorted(owners, key=lambda item: item.name):
        animation = owner.animation_data
        if animation is None:
            continue
        for curve in animation.drivers:
            if curve.driver.is_valid:
                continue
            count += 1
            if len(examples) < _MAX_EXAMPLES:
                examples.append("%s: %s[%d]" % (owner.name, curve.data_path, curve.array_index))
    return {"count": count, "examples": examples}


# ---------------------------------------------------------------- base colour slots (Q-21, Q-20)
# Inputs a base colour texture feeds: Principled BSDF, and the game shaders' groups (NTE body 'Input', hair '基础色',
# face 'Color'; generic names of other groups). Labels the setups give the base colour image node (WuWa
# wuwa_texture_utils "_D" labels, MMD's 'Mmd Base Tex').
BASE_INPUTS = {"base color", "basecolor", "base colour", "input", "基础色", "固有色", "color", "diffuse", "albedo",
               "maintex", "main tex", "_d"}
BASE_LABELS = ("diffuse", "mmd base tex", "mmd_base_tex", "_d (srgb)", "base color", "basecolor", "albedo")


def _linked_inputs(node):
    return [link.to_socket for output in node.outputs for link in output.links]


def base_colour_nodes(material):
    """The image nodes of `material` (its own tree, not node groups) that feed its base colour."""
    tree = material.node_tree if material is not None else None
    if tree is None:
        return []
    found = []
    for node in tree.nodes:
        if node.type != "TEX_IMAGE":
            continue
        label = (node.label or node.name).casefold()
        sockets = _linked_inputs(node)
        if not sockets:
            continue
        if any(word in label for word in BASE_LABELS):
            found.append(node)
            continue
        for socket in sockets:
            target = socket.node
            if target.type in ("GROUP", "BSDF_PRINCIPLED") and socket.name.casefold() in BASE_INPUTS:
                found.append(node)
                break
    return found


def _image_broken(image):
    if image is None:
        return True
    if image.source not in ("FILE", "SEQUENCE") or image.packed_file is not None:
        return False
    path = _file_path(image)
    return not path or not os.path.isfile(path) or bool(texture_search.unreadable_reason(path))


def base_colour_state(material):
    """'ok' (a base colour slot holds a readable image), 'missing' (every one is empty or broken) or 'unknown'
    (no base colour slot found: not judged)."""
    nodes = base_colour_nodes(material)
    if not nodes:
        return "unknown"
    return "missing" if all(_image_broken(node.image) for node in nodes) else "ok"


def _character_meshes(objects):
    """Meshes an armature deforms (the character's), else every mesh with materials."""
    meshes = [obj for obj in objects if obj.type == "MESH" and obj.material_slots]
    rigged = [obj for obj in meshes if any(m.type == "ARMATURE" for m in obj.modifiers)]
    return rigged or meshes


def parts(objects, character_dir=""):
    """{material name without .001: {"meshes": [...], "base_colour": base_colour_state(), "part": 'hair', "short":
    'female_hair_a', "wanted": 't_..._hair_02_d'}} of the character (part and short as texture_search names them for
    the user; wanted: the base colour texture the part's material file names, when `character_dir` is given and the
    part has no readable base colour)."""
    found = {}
    for obj in _character_meshes(objects):
        for slot in obj.material_slots:
            if slot.material is None:
                continue
            name = _plain_name(slot.material.name)
            item = found.setdefault(name, {"meshes": [], "base_colour": "unknown",
                                           "part": texture_search.part_name(name),
                                           "short": texture_search.short_name(name)})
            if obj.name not in item["meshes"]:
                item["meshes"].append(obj.name)
            state = base_colour_state(slot.material)
            if item["base_colour"] != "ok" and state != "unknown":
                item["base_colour"] = state
    missing = [name for name, item in found.items() if item["base_colour"] == "missing"]
    wanted = texture_search.wanted_base_colours(character_dir, missing) if character_dir and missing else {}
    return {name: dict(item, meshes=sorted(item["meshes"]), wanted=wanted.get(name, ""))
            for name, item in sorted(found.items())}


def _sampled_images(objects):
    """Names of the images the character's materials sample (node groups included), without .001 and case: the
    image's own name and its file's name."""
    sampled = set()

    def walk(tree, seen):
        if tree is None or tree in seen:
            return
        seen.add(tree)
        for node in tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                sampled.add(_plain_name(node.image.name).casefold())
                if node.image.filepath:
                    sampled.add(_plain_name(os.path.basename(_file_path(node.image))).casefold())
            elif node.type == "GROUP":
                walk(node.node_tree, seen)

    for material in {slot.material for obj in _character_meshes(objects) for slot in obj.material_slots
                     if slot.material}:
        walk(material.node_tree, set())
    return sorted(sampled)


def collect_audit(character_dir, scene=None):
    """Return the audit of `scene` as plain data for the worker's status file."""
    scene = scene or bpy.context.scene
    objects = list(scene.objects)
    return {
        "missing_images": _missing_used_images(objects, character_dir),
        "unreadable_images": _unreadable_used_images(objects, load=True),
        "invalid_drivers": _invalid_drivers(objects),
        "sampled_images": _sampled_images(objects),
        "parts": parts(objects, character_dir),
    }


# ---------------------------------------------------------------- the second audit, in the user's scene
def _plain_name(name):
    """An image name as the report shows it: without Blender's .001 suffix (setup_report does the same)."""
    return re.sub(r"\.\d{3}$", "", name)


def _finding(level, category, name, detail=""):
    return {"level": level, "category": category, "name": name, "detail": detail}


def _outline_count(meshes):
    count = 0
    for obj in meshes:
        for modifier in obj.modifiers:
            group = modifier.node_group.name.lower() if modifier.type == "NODES" and modifier.node_group else ""
            if any(word in group or word in modifier.name.lower() for word in _OUTLINE_WORDS):
                count += 1
    return count


def _light_inputs(meshes):
    """(mesh, modifier, socket name, target object or None) for every light-direction input of the meshes."""
    from setup_wizard.utils.modifier_utils import get_modifier_property
    for obj in meshes:
        for modifier in obj.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None:
                continue
            for item in group.interface.items_tree:
                if getattr(item, "in_out", "") != "INPUT" or item.socket_type != "NodeSocketObject":
                    continue
                if item.name.lower() in _LIGHT_INPUTS:
                    yield obj, modifier, item.name, get_modifier_property(modifier, item.identifier)


def audit_scene(scene, objects, character_dir="", game="", expect_outlines=False, first=False):
    """Findings about the character that was just added to `scene` (its new `objects`), as report findings.

    - error: no armature arrived, or none of them is marked as a set-up character (gacha_game), so no Animate
      button would find it;
    - warning: a texture it uses is missing or unreadable, its outlines did not arrive although the worker made
      them (expect_outlines), its light direction object is missing from the scene, or (first character only:
      the scene takes that game's look) the view transform is not the game's.
    """
    from setup_wizard.kyoushvi import performance_mode as pm
    found = []
    objects = [obj for obj in objects if obj is not None and obj.name in scene.objects]
    armatures = [obj for obj in objects if obj.type == "ARMATURE"]
    rigs = [obj for obj in armatures if obj.get(pm.GAME_KEY)]
    if not armatures:
        found.append(_finding("error", "no_character", "the set-up file had no rig for this scene",
                              "%d object(s) arrived, none of them an armature" % len(objects)))
    elif not rigs:
        found.append(_finding("error", "unmarked_rig", ", ".join(sorted(obj.name for obj in armatures)),
                              "the rig has no '%s' tag, so Animate's buttons cannot find the character"
                              % pm.GAME_KEY))
    meshes = pm.character_meshes(scene, rigs) if rigs else [obj for obj in objects if obj.type == "MESH"]
    for image in _missing_used_images(meshes, character_dir):
        category = "character_texture" if image["origin"] == "character" else "shader_texture"
        found.append(_finding("warning", category, _plain_name(image["name"]), "used by %s; expected at %s"
                              % (", ".join(image["materials"]), image["filepath"] or "?")))
    for image in _unreadable_used_images(meshes):
        found.append(_finding("warning", "texture_unreadable", _plain_name(image["name"]),
                              "%s; used by %s; file %s" % (image["reason"], ", ".join(image["materials"]),
                                                           image["filepath"])))
    for material, item in parts(meshes).items():
        if item["base_colour"] == "missing":   # Q-21: the part shows black (empty slot) or pink (broken file)
            found.append(_finding("warning", "no_base_colour", material, "%s on %s: its colour slot holds no "
                                  "readable texture" % (texture_search.part_name(material),
                                                        ", ".join(item["meshes"]))))
    if expect_outlines and meshes and not _outline_count(meshes):
        found.append(_finding("warning", "outline_missing", ", ".join(sorted(r.name for r in rigs)) or "character",
                              "the setup made outlines, but none of the character's meshes has one in this scene"))
    for obj, modifier, socket, target in _light_inputs(meshes):
        if target is None:
            # No light direction at all: the toon shading has nothing to read, which shows.
            found.append(_finding("warning", "light_missing", "%s: %s" % (obj.name, modifier.name),
                                  "its %s input is empty: the shading has no light direction" % socket))
        elif target.name not in scene.objects:
            # The shading still reads the object (NTE's 'Light Direction' arrives this way), but the Shot
            # light presets only turn lights that are in the scene.
            found.append(_finding("note", "light_missing", "%s: %s" % (obj.name, modifier.name),
                                  "its %s input '%s' is not in this scene: the shading keeps its light, but the "
                                  "Light presets cannot turn it" % (socket, target.name)))
    if first and game:
        expected = _GAME_VIEW.get(str(game).upper(), _DEFAULT_VIEW)
        actual = scene.view_settings.view_transform
        if actual != expected:
            found.append(_finding("warning", "scene_colour", actual,
                                  "%s scenes use the %s view transform; this scene has %s"
                                  % (game, expected, actual)))
    return found
