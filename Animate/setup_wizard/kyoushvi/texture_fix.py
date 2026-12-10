# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Fix Textures: find the files of broken images and link them again, in one click.

An image is broken when a character material uses it but its file is gone or unreadable
(moved asset folder, a temporary folder that was cleaned, a path from someone else's PC).
The file is looked for by name, ignoring case and Blender's .001 suffix, in: the folder the
character was set up from, its other outfit folders, the rip's shared texture folder, the
add-on's shader folders, the .blend file's folder, and any folder the user picks.
Spec: docs/kyoushvi/specs/R1.md (R1.3).

Repair Look (Q-20, docs/kyoushvi/specs/Q-20.md, findings SETUP-01 and SETUP-10) is for the parts Fix Textures
cannot help: a part whose colour slot is empty (black) or that wears the shader's sample texture because the rip
has no material file for it. For each such part (the Setup Report's Looks broken list and the parts the audit
finds without a readable colour texture) it first looks for the part's own colour texture by its exact name in the
whole rip (texture_search.find_in_rip: the folder, the other outfits, every other character, the shared folder) of
the picked character, the folder its rig notes it was set up from (SOURCE_PROP, written at setup by hooks);
only when the rip has none does the part get a flat stand-in colour, an image named 'MISSING TEX - <part>', whose
colour is the average of the character's own colour texture for that part when one exists. Every substitution is
listed in the report under May look different. Another outfit's texture is never put on by Repair Look: the user
chooses it with Borrow Texture, which shows the texture first (outfit meshes rarely share their UV layout).
Ctrl+Z takes a repair back. The pre-flight choice (Q-20: pick a complete outfit before the setup starts) is also
drawn and answered here (draw_preflight, KYOUSHVI_OT_ChooseOutfit).
"""
import os
import re

import bpy
from setup_wizard.kyoushvi.activity import Operator
from bpy.utils import previews as bpy_previews

from setup_wizard.kyoushvi import activity, setup_report, texture_search

STAND_IN_PREFIX = "MISSING TEX - "
# On a character rig: the folder, archive or model file it was set up from (written by hooks.after_append).
SOURCE_PROP = "ky_source_path"
STAND_IN_SIZE = 4
# A stand-in colour (sRGB, as the image stores it) by part, when no texture of the character tells the colour:
# mid tones, so the toon shading still shows light and shadow and nothing renders near-black.
_PART_COLOURS = {"hair": (0.45, 0.36, 0.33), "body": (0.93, 0.80, 0.72), "face": (0.95, 0.83, 0.76),
                 "clothes": (0.72, 0.72, 0.76), "outfit": (0.72, 0.72, 0.76), "eyes": (0.45, 0.35, 0.30),
                 "eyelashes": (0.30, 0.24, 0.22), "eye highlight": (1.0, 1.0, 1.0)}
_MIN_STAND_IN = 0.22   # no channel set darker than this: the shader's shadow side must stay above near-black

_IMAGE_EXTENSIONS = (".png", ".tga", ".dds", ".jpg", ".jpeg", ".webp", ".hdr", ".bmp", ".tif", ".tiff", ".exr")


def _key(name):
    return re.sub(r"\.\d{3}$", "", os.path.basename(name or "").strip()).casefold()


def used_images(scene):
    """Images reachable from the materials of the scene's meshes (node groups included)."""
    found = set()

    def walk(tree, seen):
        if tree is None or tree in seen:
            return
        seen.add(tree)
        for node in tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                found.add(node.image)
            elif node.type == "GROUP":
                walk(node.node_tree, seen)

    for material in {slot.material for obj in scene.objects if obj.type == "MESH"
                     for slot in obj.material_slots if slot.material}:
        walk(material.node_tree, set())
    return found


def is_broken(image):
    """The file is gone, or it is there but cannot be read (S1-11: empty, damaged or renamed; it shows pink)."""
    if image.packed_file is not None or image.source not in ("FILE", "SEQUENCE"):
        return False
    path = bpy.path.abspath(image.filepath, library=image.library) if image.filepath else ""
    return not path or not os.path.isfile(path) or bool(texture_search.unreadable_reason(path))


def broken_images(scene):
    return sorted((image for image in used_images(scene) if is_broken(image)), key=lambda image: image.name)


def search_folders(scene, extra=None):
    """Folders to look in, most likely first. Missing folders are left out."""
    folders = []

    def add(folder):
        if folder and os.path.isdir(folder) and os.path.normcase(os.path.abspath(folder)) not in \
                {os.path.normcase(os.path.abspath(f)) for f in folders}:
            folders.append(folder)

    if extra:
        add(bpy.path.abspath(extra))
    chosen = bpy.path.abspath(scene.ky_character_path) if getattr(scene, "ky_character_path", "") else ""
    character = chosen if os.path.isdir(chosen) else os.path.dirname(chosen) if chosen else ""
    add(character)
    if character:
        add(texture_search._character_parent(os.path.abspath(character)))  # the character's other outfits
        rip = texture_search._rip_root(os.path.abspath(character))
        if rip:
            add(os.path.join(rip, "Texture"))
    add(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shaders"))
    if bpy.data.filepath:
        add(os.path.dirname(bpy.data.filepath))
    return folders


def _index(folder):
    files = {}
    for path in texture_search._walk(folder):
        if path.lower().endswith(_IMAGE_EXTENSIONS):
            files.setdefault(_key(path), []).append(path)
    return files


def _readable(paths, current):
    """The first of `paths` that is not the broken file itself and can be read (only these few are opened)."""
    current = os.path.normcase(os.path.abspath(current)) if current else ""
    return next((path for path in paths if os.path.normcase(os.path.abspath(path)) != current
                 and not texture_search.unreadable_reason(path)), None)


def remember_source(rigs, path):
    """Setup (hooks.after_append): note on each new rig what it was set up from (its folder, archive or model file),
    so Repair Look and Borrow Texture search this character's own rip later and not the folder of the scene's last
    setup (merged review 26 Nov 2026). Returns the names of the rigs noted."""
    path = os.path.abspath(bpy.path.abspath(path)) if path else ""
    if not path:
        return []
    for rig in rigs:
        rig[SOURCE_PROP] = path
    return [rig.name for rig in rigs]


def setup_source(job):
    """The path a setup job started from, as the user chose it: the archive (its extracted temporary folder is
    removed after the setup), else the model file, else the character folder."""
    job = job or {}
    return job.get("archive_path") or job.get("selected_model_file") or job.get("character_directory") or ""


def _folder_of(path):
    path = bpy.path.abspath(path) if path else ""
    if not path:
        return ""
    return path if os.path.isdir(path) else os.path.dirname(path)


def _texture_folders(scene, rig):
    """Folders (normcased) of `rig`'s own texture files on disk; packed images, the add-on's shader textures and
    Animate's stand-ins do not count."""
    shaders = os.path.normcase(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shaders"))
    folders = set()
    for entry in _character_materials(scene, rig).values():
        for material in entry["materials"]:
            for node in material.node_tree.nodes if material.node_tree else ():
                image = node.image if node.type == "TEX_IMAGE" else None
                if (image is None or image.source != "FILE" or image.packed_file is not None or not image.filepath
                        or image.name.startswith(STAND_IN_PREFIX)):
                    continue
                path = os.path.normcase(os.path.abspath(bpy.path.abspath(image.filepath, library=image.library)))
                if os.path.isfile(path) and not path.startswith(shaders + os.sep):
                    folders.add(os.path.dirname(path))
    return folders


def _is_family_of(chosen, folders):
    """Whether one of `folders` is `chosen` or one of its outfits (or a folder inside them)."""
    root = os.path.normcase(os.path.abspath(texture_search._character_parent(os.path.abspath(chosen)) or chosen))
    return any(folder == root or folder.startswith(root + os.sep) for folder in folders)


def _character_dir(scene, rig=None):
    """The folder Repair Look and Borrow Texture search for `rig`: the one it was set up from (SOURCE_PROP, written at
    setup). The last setup's pick (scene.ky_character_path) is only used when no rig is given, when `rig` is the
    scene's only character, or, for a rig set up before the note existed, when the rig's own texture files sit in
    that pick's folder or its outfits: in a scene with several characters the pick is often another one's folder,
    and searching it would offer that character's textures (merged review 26 Nov 2026). "" = no folder to search."""
    chosen = _folder_of(getattr(scene, "ky_character_path", "") or "")
    if rig is None:
        return chosen
    noted = _folder_of(str(rig.get(SOURCE_PROP) or ""))
    if noted and os.path.isdir(noted):
        return noted
    from setup_wizard.kyoushvi import character
    if not any(other is not rig for other in character.all_rigs(scene)):
        return chosen
    return chosen if chosen and _is_family_of(chosen, _texture_folders(scene, rig)) else ""


def _plain_name(name):
    return re.sub(r"\.\d{3}$", "", str(name or "").strip())


def fix(scene, extra=None):
    """Link every broken image to a file of the same name. Returns ({image name: new path}, [still broken])."""
    broken = broken_images(scene)
    if not broken:
        return {}, []
    wanted = {}
    for image in broken:
        for name in (os.path.basename(image.filepath or ""), image.name):
            if name:
                wanted.setdefault(_key(name), []).append(image)
    fixed = {}
    for folder in search_folders(scene, extra):
        if not wanted:
            break
        index = _index(folder)
        for key in [k for k in wanted if k in index]:
            images = [image for image in wanted[key] if image.name not in fixed]
            found = _readable(index[key], bpy.path.abspath(images[0].filepath) if images else "")
            if found is None:
                continue   # only the broken file itself (or other broken copies) here: try the next folder
            for image in wanted.pop(key):
                if image.name in fixed:
                    continue
                image.filepath = found
                image.reload()
                fixed[image.name] = found
    # Q-20 (SETUP-10): anything still missing is looked up by stem across the whole rip index.
    character = _character_dir(scene)
    if wanted and character and os.path.isdir(character):
        indexes = {}
        for key in list(wanted):
            images = [image for image in wanted[key] if image.name not in fixed]
            if not images:
                wanted.pop(key, None)
                continue
            stem = os.path.splitext(key)[0]
            current = os.path.normcase(os.path.abspath(bpy.path.abspath(images[0].filepath))) \
                if images[0].filepath else ""
            found, _label = texture_search.find_in_rip(character, [stem], indexes)
            if found and os.path.normcase(os.path.abspath(found)) != current:
                for image in wanted.pop(key):
                    if image.name in fixed:
                        continue
                    image.filepath = found
                    image.reload()
                    fixed[image.name] = found
    still = sorted({image.name for images in wanted.values() for image in images if image.name not in fixed})
    return fixed, still


# ---------------------------------------------------------------- Repair Look & Borrow Texture (Q-20)
_PREVIEWS = None
_PART_ITEMS = []
_CAND_ITEMS = []
_OUTFIT_ITEMS = []


def _preview_collection():
    global _PREVIEWS
    if _PREVIEWS is None:
        _PREVIEWS = bpy_previews.new()
    return _PREVIEWS


def _preview_icon(filepath):
    """Icon id for a texture preview in Borrow Texture, or 0 in background mode / on load error."""
    if bpy.app.background or not filepath or not os.path.isfile(filepath):
        return 0
    if texture_search.unreadable_reason(filepath):
        return 0
    collection = _preview_collection()
    key = os.path.normcase(os.path.abspath(filepath))
    if key not in collection:
        try:
            collection.load(key, filepath, "IMAGE")
        except (RuntimeError, OSError, KeyError) as error:
            activity.log_exception(bpy.context, "Borrow Texture could not build a preview for %s"
                                   % os.path.basename(filepath), error)
            return 0
    return collection[key].icon_id if key in collection else 0


def _deforming_rigs(obj):
    return {m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object is not None}


def _character_materials(scene, rig=None):
    """{plain material name: {"materials": [Material, ...], "meshes": [Mesh Object, ...]}} of the character parts:
    the meshes `rig` deforms (an Armature modifier targets it), or every character mesh of the scene when `rig` is
    None. The .001/.002 copies of one material are one part only inside one character: MI_Body of one character and
    MI_Body.001 of another (two outfits, two copies of one character) never share a part when `rig` is given, and
    the repairs only fill slots that do not hold a working texture (merged review 26 Nov 2026)."""
    from setup_wizard.kyoushvi import setup_audit
    meshes = setup_audit._character_meshes(list(scene.objects))
    if rig is not None:
        meshes = [obj for obj in meshes if rig in _deforming_rigs(obj)]
    grouped = {}
    for obj in meshes:
        for slot in obj.material_slots:
            if slot.material is None:
                continue
            entry = grouped.setdefault(_plain_name(slot.material.name), {"materials": [], "meshes": []})
            if slot.material not in entry["materials"]:
                entry["materials"].append(slot.material)
            if obj not in entry["meshes"]:
                entry["meshes"].append(obj)
    return grouped


def _is_shader_sample(image):
    if image is None or not image.filepath:
        return False
    return "yh shader" in bpy.path.abspath(image.filepath, library=image.library).lower()


def _uses_shader_sample(material):
    from setup_wizard.kyoushvi import setup_audit
    return any(_is_shader_sample(node.image) for node in setup_audit.base_colour_nodes(material))


def _replaceable(image):
    """A base colour image Repair Look and Borrow Texture may replace: none, broken, the shader's sample texture, or
    a stand-in colour Animate put there. A working texture of the part is never replaced by Repair Look."""
    return (image is None or is_broken(image) or image.name.startswith(STAND_IN_PREFIX)
            or _is_shader_sample(image))


def _report_listed(scene, grouped):
    """Names in `grouped` whose part the stored Setup Report lists under Looks broken (matched without .001: the
    report names the rip's materials)."""
    from setup_wizard.kyoushvi import setup_report_ui
    listed = {_plain_name(name).casefold() for name in setup_report.broken_parts(setup_report_ui.load_report(scene))}
    return {name for name in grouped if _plain_name(name).casefold() in listed}


def broken_parts(scene, rig=None):
    """Sorted plain material names of the character parts that look broken: empty/broken base colour, shader
    sample, or listed in the stored Setup Report under Looks broken. Only `rig`'s parts when it is given."""
    from setup_wizard.kyoushvi import setup_audit
    grouped = _character_materials(scene, rig)
    found = _report_listed(scene, grouped)
    for name, entry in grouped.items():
        for mat in entry["materials"]:
            if setup_audit.base_colour_state(mat) == "missing" or _uses_shader_sample(mat):
                found.add(name)
                break
    return sorted(found)


def _repairable_parts(scene, rig=None):
    """Broken parts plus any part currently wearing a stand-in or borrowed texture (for Borrow Texture); only
    `rig`'s parts when it is given."""
    from setup_wizard.kyoushvi import setup_audit, setup_report_ui
    grouped = _character_materials(scene, rig)
    by_key = {}
    for name in grouped:
        by_key.setdefault(_plain_name(name).casefold(), []).append(name)
    found = set(broken_parts(scene, rig))
    report = setup_report_ui.load_report(scene)
    for finding in (report or {}).get("findings", []):
        if finding["category"] in setup_report.PART_CATEGORIES:
            found.update(by_key.get(_plain_name(finding["name"]).casefold(), ()))
    for name, entry in grouped.items():
        for mat in entry["materials"]:
            if any(node.image and node.image.name.startswith(STAND_IN_PREFIX)
                   for node in setup_audit.base_colour_nodes(mat)):
                found.add(name)
                break
    return sorted(found)


def _average_image_colour(image):
    """Average sRGB RGB of opaque non-near-black pixels in `image`, or None when unreadable/empty."""
    if image is None or tuple(image.size) == (0, 0):
        return None
    try:
        import numpy as np
        width, height = int(image.size[0]), int(image.size[1])
        count = width * height
        if count <= 0:
            return None
        pixels = np.empty(count * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgba = pixels.reshape((count, 4))
        step = max(1, count // 4096)
        sample = rgba[::step]
        visible = sample[sample[:, 3] >= 0.5]
        if len(visible) == 0:
            return None
        lit = visible[np.max(visible[:, :3], axis=1) > 0.15]
        chosen = lit if len(lit) > 0 else visible
        mean = np.mean(chosen[:, :3], axis=0)
        return tuple(max(_MIN_STAND_IN, min(1.0, float(c))) for c in mean)
    except (RuntimeError, ValueError, TypeError):
        return None


def _mesh_rigs(meshes):
    return {m.object for obj in meshes for m in obj.modifiers if m.type == "ARMATURE" and m.object is not None}


def _has_base_colour_slot(materials):
    from setup_wizard.kyoushvi import setup_audit
    return any(setup_audit.base_colour_nodes(mat) for mat in materials)


def _sample_part_colour(scene, part, grouped, skip_names, target_meshes=None):
    """Average colour of another working material on the same character for `part`, else `_PART_COLOURS`."""
    from setup_wizard.kyoushvi import setup_audit
    skip = {name.casefold() for name in skip_names}
    target_rigs = _mesh_rigs(target_meshes) if target_meshes else set()
    target_set = set(target_meshes) if target_meshes else set()
    for name, entry in sorted(grouped.items()):
        if name.casefold() in skip or texture_search.part_name(_plain_name(name)) != part:
            continue
        if target_meshes:
            entry_rigs = _mesh_rigs(entry["meshes"])
            if target_rigs:
                if not (entry_rigs & target_rigs):
                    continue
            elif not (set(entry["meshes"]) & target_set):
                continue
        for mat in entry["materials"]:
            for node in setup_audit.base_colour_nodes(mat):
                img = node.image
                if img is None or img.name.startswith(STAND_IN_PREFIX) or is_broken(img):
                    continue
                colour = _average_image_colour(img)
                if colour is not None:
                    return colour
    base = _PART_COLOURS.get(part, _PART_COLOURS["outfit"])
    return tuple(max(_MIN_STAND_IN, min(1.0, float(c))) for c in base)


def _stand_in_image(mat_name, colour):
    """Packed flat-colour sRGB image named 'MISSING TEX - <short name>'."""
    short = texture_search.short_name(mat_name) or mat_name
    image_name = STAND_IN_PREFIX + short
    r, g, b = colour
    image = bpy.data.images.get(image_name)
    reuse = False
    if image is not None and tuple(image.size) == (STAND_IN_SIZE, STAND_IN_SIZE):
        if image.users == 0:
            reuse = True
        else:
            existing = tuple(image.pixels[:3])
            reuse = all(abs(a - c) <= 1.0 / 255.0 for a, c in zip(existing, (r, g, b)))
    if not reuse:
        if image is not None and image.users == 0:
            bpy.data.images.remove(image)
        image = bpy.data.images.new(image_name, width=STAND_IN_SIZE, height=STAND_IN_SIZE, alpha=True)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set([r, g, b, 1.0] * (STAND_IN_SIZE * STAND_IN_SIZE))
    image.update()
    image.pack()
    return image


def _candidate_stems(mat_name, wanted_map):
    stems = []
    if mat_name in wanted_map and wanted_map[mat_name]:
        stems.append(wanted_map[mat_name])
    clean = _plain_name(mat_name).casefold()
    if clean.startswith("mi_"):
        rest = clean[3:]
        for suffix in ("_d", "_diffuse", "_basecolor", "_albedo"):
            stems.append("t_" + rest + suffix)
            if not rest.startswith("player_") and re.match(r"^\d{3}_", rest):
                stems.append("t_player_" + rest + suffix)
    return stems


def _set_base_colour(materials, image, every=False):
    """Put `image` into the base colour nodes of `materials` whose image is empty, broken, the shader sample or a
    stand-in (`_replaceable`), or into every base colour node with `every` (Borrow Texture on the part the user
    chose, when it already wears a texture). Returns (nodes changed, broken image names that were replaced)."""
    from setup_wizard.kyoushvi import setup_audit
    changed, replaced_broken = 0, []
    for mat in materials:
        for node in setup_audit.base_colour_nodes(mat):
            if not every and not _replaceable(node.image):
                continue
            if node.image is not None and is_broken(node.image):
                replaced_broken.append(node.image.name)
                if node.image.filepath:
                    replaced_broken.append(os.path.basename(bpy.path.abspath(node.image.filepath)))
            node.image = image
            changed += 1
    return changed, replaced_broken


def _drop_replaced_broken(report, scene, replaced_broken):
    """Drop broken-texture findings for images that were replaced and are no longer used by any broken slot."""
    if not replaced_broken:
        return report
    still = {_key(img.name) for img in broken_images(scene)}
    cleared = [name for name in replaced_broken if _key(name) not in still]
    return setup_report.without_textures(report, cleared) if cleared else report


def _used_paths(scene):
    paths = []
    for image in used_images(scene):
        if image.filepath:
            path = bpy.path.abspath(image.filepath, library=image.library)
            if path and os.path.isfile(path):
                paths.append(path)
    return paths


def _empty_slots(materials):
    from setup_wizard.kyoushvi import setup_audit
    return any(_replaceable(node.image) for mat in materials for node in setup_audit.base_colour_nodes(mat))


def repair_look(scene, rig=None):
    """Repair every broken part of `rig` (every character in the scene when None): exact-name lookup across the
    whole rip first, else a packed 'MISSING TEX - <part>' stand-in colour, put only into the part's empty, broken or
    sample colour slots. Returns the list of repair records written into the Setup Report."""
    from setup_wizard.kyoushvi import setup_report_ui
    grouped = _character_materials(scene, rig)
    targets = broken_parts(scene, rig)
    if not targets:
        if hasattr(scene, "ky_broken_parts"):
            scene.ky_broken_parts = len(broken_parts(scene))
        return []
    character = _character_dir(scene, rig)
    wanted_map = (texture_search.wanted_base_colours(character, sorted({_plain_name(t) for t in targets}))
                  if character else {})
    indexes = {}
    repaired = []
    replaced_broken = []
    listed = _report_listed(scene, grouped)
    for mat_name in targets:
        entry = grouped.get(mat_name)
        # Only the empty, broken, sample or stand-in colour slots of the part are filled: a copy of it that holds a
        # working texture keeps it. A part the report lists (no material data in the rip) whose slots all hold a
        # texture wears a fallback one: then its every colour slot is filled.
        if not entry or not _has_base_colour_slot(entry["materials"]):
            continue
        every = mat_name in listed and not _empty_slots(entry["materials"])
        if not every and not _empty_slots(entry["materials"]):
            continue
        plain = _plain_name(mat_name)
        part = texture_search.part_name(plain)
        short = texture_search.short_name(plain)
        meshes = ", ".join(sorted(obj.name for obj in entry["meshes"]))
        where = "%s %s on %s" % (part, short, meshes) if meshes else "%s %s" % (part, short)
        found_path, source_label = ("", "")
        if character and os.path.isdir(character):
            stems = _candidate_stems(plain, wanted_map)
            found_path, source_label = texture_search.find_in_rip(character, stems, indexes)
        if found_path:
            try:
                image = bpy.data.images.load(found_path, check_existing=True)
            except RuntimeError as error:
                activity.log_exception(bpy.context, "Repair Look could not load %s" % os.path.basename(found_path),
                                       error)
                image = None
            if image is not None:
                image.colorspace_settings.name = "sRGB"
                replaced_broken.extend(_set_base_colour(entry["materials"], image, every)[1])
                repaired.append({
                    "material": plain,
                    "kind": "rip_texture",
                    "detail": "%s: linked %s from %s" % (where, os.path.basename(found_path), source_label),
                })
                continue
        colour = _sample_part_colour(scene, part, grouped, targets, target_meshes=entry["meshes"])
        stand_in = _stand_in_image(plain, colour)
        replaced_broken.extend(_set_base_colour(entry["materials"], stand_in, every)[1])
        repaired.append({
            "material": plain,
            "kind": "stand_in",
            "detail": "%s: stand-in colour '%s' (the rip has no texture for this part)" % (where, stand_in.name),
        })
    report = setup_report_ui.load_report(scene)
    if report and repaired:
        updated = _drop_replaced_broken(setup_report.with_repairs(report, repaired), scene, replaced_broken)
        setup_report_ui.store_report(scene, updated)
    if hasattr(scene, "ky_broken_parts"):
        scene.ky_broken_parts = len(broken_parts(scene))
    if hasattr(scene, "ky_broken_textures"):
        scene.ky_broken_textures = len(broken_images(scene))
    return repaired


def borrow_texture(scene, material_name, filepath, rig=None):
    """Opt-in Borrow Texture (Q-20): apply a user-chosen texture file to a broken or stand-in part of `rig` (of any
    character when None). `material_name` is the part's material name, with or without .001."""
    from setup_wizard.kyoushvi import setup_report_ui
    path = bpy.path.abspath(filepath) if filepath else ""
    if not path or not os.path.isfile(path):
        raise ValueError("Choose a texture file that exists")
    reason = texture_search.unreadable_reason(path)
    if reason:
        raise ValueError("%s cannot be read (%s)" % (os.path.basename(path), reason))
    grouped = _character_materials(scene, rig)
    if material_name in grouped:
        target = material_name
    else:
        same = sorted(name for name in grouped
                      if _plain_name(name).casefold() == _plain_name(material_name).casefold())
        target = next((name for name in same if _empty_slots(grouped[name]["materials"])), same[0] if same else "")
    if not target:
        raise ValueError("Part '%s' is not on this character" % material_name)
    entry = grouped[target]
    if not _has_base_colour_slot(entry["materials"]):
        raise ValueError("Part '%s' has no colour texture slot to put a texture into" % _plain_name(target))
    try:
        image = bpy.data.images.load(path, check_existing=True)
    except RuntimeError as error:
        raise ValueError("Blender could not load %s (%s)" % (os.path.basename(path), error)) from error
    image.colorspace_settings.name = "sRGB"
    # The part the user chose, on the picked character only: its empty, broken, sample or stand-in slots; when it
    # already wears a texture (borrowed before), its colour slots. Other parts and other characters are never touched.
    changed, replaced_broken = _set_base_colour(entry["materials"], image)
    if not changed:
        replaced_broken = _set_base_colour(entry["materials"], image, every=True)[1]
    plain = _plain_name(target)
    part = texture_search.part_name(plain)
    short = texture_search.short_name(plain)
    meshes = ", ".join(sorted(obj.name for obj in entry["meshes"]))
    where = "%s %s on %s" % (part, short, meshes) if meshes else "%s %s" % (part, short)
    source = os.path.basename(os.path.dirname(path)) or "another folder"
    record = {
        "material": plain,
        "kind": "outfit_texture",
        "detail": "%s: borrowed %s from %s (another outfit's UVs may differ)"
                  % (where, os.path.basename(path), source),
    }
    report = setup_report_ui.load_report(scene)
    if report:
        updated = _drop_replaced_broken(setup_report.with_repairs(report, [record]), scene, replaced_broken)
        setup_report_ui.store_report(scene, updated)
    if hasattr(scene, "ky_broken_parts"):
        scene.ky_broken_parts = len(broken_parts(scene))
    if hasattr(scene, "ky_broken_textures"):
        scene.ky_broken_textures = len(broken_images(scene))
    return record


def _picked_rig(context):
    from setup_wizard.kyoushvi import character
    return character.current(context)


def _borrow_part_items(self, context):
    _PART_ITEMS.clear()
    parts = _repairable_parts(context.scene, _picked_rig(context)) if context and context.scene else []
    for name in parts:
        plain = _plain_name(name)
        label = "%s: %s" % (texture_search.part_name(plain), texture_search.short_name(plain))
        _PART_ITEMS.append((name, label, name))
    if not _PART_ITEMS:
        _PART_ITEMS.append(("NONE", "No parts need a texture", ""))
    return _PART_ITEMS


def _borrow_candidate_items(self, context):
    _CAND_ITEMS.clear()
    scene = context.scene if context else None
    character = _character_dir(scene, _picked_rig(context)) if scene else ""
    mat = self.material or (self.part_choice if getattr(self, "part_choice", "NONE") != "NONE" else "")
    if character and os.path.isdir(character) and mat:
        for path, why in texture_search.colour_candidates(character, mat, _used_paths(scene)):
            _CAND_ITEMS.append((path, "%s (%s)" % (os.path.basename(path), why), path))
    if not _CAND_ITEMS:
        _CAND_ITEMS.append(("NONE", "No matching outfit textures found", ""))
    return _CAND_ITEMS


def _outfit_choice_items(_self, context):
    _OUTFIT_ITEMS.clear()
    waiting = texture_search.preflight_waiting(context.scene) if context and context.scene else None
    if not waiting:
        _OUTFIT_ITEMS.append(("ANYWAY", "Continue", ""))
        return _OUTFIT_ITEMS
    for folder in waiting.get("complete") or []:
        name = os.path.basename(folder)
        _OUTFIT_ITEMS.append((folder, "%s (complete outfit)" % name, folder))
    seen = set(waiting.get("complete") or [])
    for folder, count in waiting.get("others") or []:
        if folder not in seen and count < len(waiting.get("parts") or []):
            name = os.path.basename(folder)
            _OUTFIT_ITEMS.append((folder, "%s (%d missing part%s)" % (name, count, "" if count == 1 else "s"), folder))
    current = os.path.basename(waiting.get("folder", "")) or "this outfit"
    _OUTFIT_ITEMS.append(("ANYWAY", "Set up %s anyway (Repair Look can fill missing parts)" % current,
                          waiting.get("folder", "")))
    return _OUTFIT_ITEMS


class KYOUSHVI_OT_RepairLook(Operator):
    bl_idname = "kyoushvi.repair_look"
    bl_label = "Repair Look"
    bl_description = (
        "Fix parts that look black or wear the shader's sample texture: searches the whole rip for each part's "
        "exact colour texture first, and gives remaining missing parts a named stand-in colour. Ctrl+Z undoes"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        repaired = repair_look(scene, _picked_rig(context))
        if not repaired:
            self.report({"INFO"}, "No broken parts to repair")
            return {"FINISHED"}
        linked = sum(1 for item in repaired if item["kind"] == "rip_texture")
        stand_ins = sum(1 for item in repaired if item["kind"] == "stand_in")
        pieces = []
        if linked:
            pieces.append("%d linked from rip" % linked)
        if stand_ins:
            pieces.append("%d stand-in colour%s" % (stand_ins, "" if stand_ins == 1 else "s"))
        summary = "Repaired %d part%s (%s)" % (len(repaired), "" if len(repaired) == 1 else "s", ", ".join(pieces))
        self.report({"INFO"}, summary)
        return {"FINISHED"}


class KYOUSHVI_OT_BorrowTexture(Operator):
    bl_idname = "kyoushvi.borrow_texture"
    bl_label = "Borrow Texture"
    bl_description = (
        "Preview and apply a colour texture from another outfit of this character onto a missing or stand-in part. "
        "Another outfit's UVs may not line up; Ctrl+Z takes it back"
    )
    bl_options = {"REGISTER", "UNDO"}

    material: bpy.props.StringProperty(name="Material", default="", options={"SKIP_SAVE"})
    filepath: bpy.props.StringProperty(name="Texture File", default="", subtype="FILE_PATH", options={"SKIP_SAVE"})
    part_choice: bpy.props.EnumProperty(name="Part", items=_borrow_part_items,
                                        description="Broken or stand-in part to give a borrowed texture")
    candidate: bpy.props.EnumProperty(name="Texture", items=_borrow_candidate_items,
                                      description="Colour texture from this character's other outfits")

    def invoke(self, context, _event):
        parts = _repairable_parts(context.scene, _picked_rig(context))
        if not parts:
            self.report({"INFO"}, "No missing or stand-in parts to borrow a texture for")
            return {"CANCELLED"}
        if self.material and self.material in parts:
            self.part_choice = self.material
        return context.window_manager.invoke_props_dialog(self, width=440,
                                                          title="Borrow Texture from Another Outfit",
                                                          confirm_text="Apply")

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "part_choice")
        layout.prop(self, "candidate")
        chosen = self.filepath or (self.candidate if self.candidate != "NONE" else "")
        if chosen and os.path.isfile(chosen):
            icon_id = _preview_icon(chosen)
            box = layout.box()
            if icon_id:
                box.template_icon(icon_value=icon_id, scale=6.0)
            box.label(text=os.path.basename(chosen), icon="IMAGE_DATA")
            box.label(text="From: " + (os.path.basename(os.path.dirname(chosen)) or chosen))
        activity.draw_wrapped(layout, context, "INFO",
                              "Another outfit's mesh rarely shares the same UV layout. Check the preview above; "
                              "Ctrl+Z takes it back if it looks wrong.")

    def execute(self, context):
        mat = self.material or (self.part_choice if self.part_choice != "NONE" else "")
        path = self.filepath or (self.candidate if self.candidate != "NONE" else "")
        if not mat or not path:
            self.report({"WARNING"}, "Choose a part and a texture to borrow")
            return {"CANCELLED"}
        try:
            record = borrow_texture(context.scene, mat, path, _picked_rig(context))
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, "Borrowed texture for %s: %s"
                    % (texture_search.short_name(record["material"]), os.path.basename(path)))
        return {"FINISHED"}


class KYOUSHVI_OT_ChooseOutfit(Operator):
    bl_idname = "kyoushvi.choose_outfit"
    bl_label = "Choose Outfit"
    bl_description = (
        "Switch to a complete outfit folder or continue setting up this outfit anyway when NTE pre-flight "
        "finds missing body or hair textures"
    )
    bl_options = {"REGISTER"}

    outfit: bpy.props.StringProperty(name="Outfit Folder", default="", options={"SKIP_SAVE"})
    anyway: bpy.props.BoolProperty(name="Set Up Anyway", default=False, options={"SKIP_SAVE"})
    cancel: bpy.props.BoolProperty(name="Cancel", default=False, options={"SKIP_SAVE"})
    choice: bpy.props.EnumProperty(name="Outfit", items=_outfit_choice_items,
                                   description="Choose a complete outfit or set this one up anyway")

    @classmethod
    def poll(cls, context):
        return texture_search.preflight_waiting(context.scene) is not None

    @classmethod
    def description(cls, _context, properties):
        """Each button of the pre-flight box says what it does (merged review 26 Nov 2026: X showed Set Up's text)."""
        if properties.cancel:
            return "Stop waiting: no setup starts. Set Up Character asks again next time"
        if properties.anyway:
            return ("Set up this outfit as it is. Its parts without textures can be fixed afterwards with Repair "
                    "Look")
        if properties.outfit:
            return "Set up this outfit folder instead: %s" % os.path.basename(properties.outfit.rstrip("\\/"))
        return cls.bl_description

    def invoke(self, context, _event):
        if self.cancel or self.anyway or self.outfit:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self, width=480,
                                                          title="This outfit is missing textures",
                                                          confirm_text="Set Up")

    def draw(self, context):
        waiting = texture_search.preflight_waiting(context.scene) or {}
        outfit = os.path.basename(waiting.get("folder", "")) or "This outfit"
        parts = texture_search.broken_text(waiting.get("parts") or [])
        activity.draw_wrapped(self.layout, context, "ERROR",
                              "%s has no textures for: %s. Pick a complete outfit below, or set this one up "
                              "anyway and use Repair Look afterwards." % (outfit, parts))
        self.layout.prop(self, "choice")

    def execute(self, context):
        scene = context.scene
        if self.cancel:
            texture_search.clear_preflight(scene)
            return {"CANCELLED"}
        waiting = texture_search.preflight_waiting(scene)
        if not waiting:
            self.report({"WARNING"}, "No outfit setup is waiting for a choice")
            return {"CANCELLED"}
        chosen_folder = self.outfit
        if not chosen_folder and not self.anyway and self.choice and self.choice != "ANYWAY":
            chosen_folder = self.choice
        if chosen_folder:
            texture_search.clear_preflight(scene)
            # If the user picked a better-but-not-complete sibling outfit, do not stop a second time on it.
            if chosen_folder not in (waiting.get("complete") or []):
                texture_search.accept_outfit(scene, chosen_folder)
            return bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT",
                                                    directory=chosen_folder.rstrip("\\/") + os.sep)
        texture_search.accept_outfit(scene, waiting["folder"])
        texture_search.clear_preflight(scene)
        path = waiting["path"]
        kwargs = {"filepath": path} if os.path.isfile(path) else {"directory": path.rstrip("\\/") + os.sep}
        return bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", **kwargs)


def draw_preflight(layout, context):
    """Draw the NTE pre-flight outfit picker under Set Up Character while a launch waits for a choice."""
    waiting = texture_search.preflight_waiting(context.scene)
    if not waiting:
        return
    box = layout.box()
    outfit = os.path.basename(waiting.get("folder", "")) or "This outfit"
    parts = texture_search.broken_text(waiting.get("parts") or [])
    activity.draw_wrapped(box, context, "ERROR",
                          "%s has no textures for: %s." % (outfit, parts))
    complete = waiting.get("complete") or []
    col = box.column(align=True)
    col.operator_context = "EXEC_DEFAULT"
    if complete:
        col.label(text="Complete outfits:", icon="CHECKMARK")
        for folder in complete[:3]:
            op = col.operator(KYOUSHVI_OT_ChooseOutfit.bl_idname,
                              text="Set Up %s" % os.path.basename(folder), icon="PLAY")
            op.outfit = folder
    else:
        better = [(f, n) for f, n in (waiting.get("others") or []) if n < len(waiting.get("parts") or [])]
        if better:
            col.label(text="Outfits with fewer missing parts:", icon="INFO")
            for folder, count in better[:2]:
                op = col.operator(KYOUSHVI_OT_ChooseOutfit.bl_idname,
                                  text="Set Up %s (%d missing)" % (os.path.basename(folder), count), icon="PLAY")
                op.outfit = folder
    row = box.row(align=True)
    row.operator_context = "EXEC_DEFAULT"
    row.operator(KYOUSHVI_OT_ChooseOutfit.bl_idname, text="Set Up Anyway", icon="FORWARD").anyway = True
    row.operator(KYOUSHVI_OT_ChooseOutfit.bl_idname, text="", icon="X").cancel = True


class KYOUSHVI_OT_FixTextures(Operator):
    bl_idname = "kyoushvi.fix_textures"
    bl_label = "Fix Textures"
    bl_description = (
        "Find the files of textures that show as broken (pink or missing) and link them again. "
        "Looks in the character's folders, the add-on's shaders and next to your .blend file"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        return _run(self, context, None)


class KYOUSHVI_OT_FixTexturesFolder(Operator):
    bl_idname = "kyoushvi.fix_textures_folder"
    bl_label = "Search Folder..."
    bl_description = "Pick a folder that holds the missing texture files; they are found and linked by name"
    bl_options = {"REGISTER", "UNDO"}

    directory: bpy.props.StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if not self.directory or not os.path.isdir(bpy.path.abspath(self.directory)):
            self.report({"ERROR"}, "Choose a folder")
            return {"CANCELLED"}
        return _run(self, context, self.directory)


def _run(operator, context, extra):
    scene = context.scene
    if not broken_images(scene):
        operator.report({"INFO"}, "No broken textures found")
        scene.ky_broken_textures = 0
        return {"FINISHED"}
    fixed, still = fix(scene, extra)
    if fixed:
        from setup_wizard.kyoushvi import setup_report_ui
        setup_report_ui.forget_fixed_textures(scene, list(fixed) + [os.path.basename(p) for p in fixed.values()])
    scene.ky_broken_textures = len(still)  # after the report update, which sets its own count
    if still:
        operator.report({"WARNING"}, "%d texture(s) fixed, %d still missing: %s. Use Search Folder to point at "
                        "where they are" % (len(fixed), len(still), ", ".join(still[:4])))
    else:
        operator.report({"INFO"}, "%d texture(s) fixed" % len(fixed))
    return {"FINISHED"}


_COUNTED = {}   # {(scene pointer, image count): broken textures} for files never checked (count -1)


def broken_count(scene):
    """Broken textures: the count noted by the last setup or Fix Textures, or (-1: a file never checked) a count
    made once per scene and number of images, so drawing stays cheap."""
    count = getattr(scene, "ky_broken_textures", 0)
    if count >= 0:
        return count
    key = (scene.as_pointer(), len(bpy.data.images))
    if key not in _COUNTED:
        _COUNTED.clear()
        _COUNTED[key] = len(broken_images(scene))
    return _COUNTED[key]


def draw(layout, context):
    """Fix Textures (U-07, UX-10: only when the count is above 0) and Repair Look for broken parts."""
    scene = context.scene
    count = broken_count(scene)
    if count > 0:
        row = layout.row(align=True)
        row.operator(KYOUSHVI_OT_FixTextures.bl_idname, icon="ERROR",
                     text="Fix %d Broken Texture%s" % (count, "" if count == 1 else "s"))
        row.operator(KYOUSHVI_OT_FixTexturesFolder.bl_idname, text="", icon="FILE_FOLDER")
    part_count = getattr(scene, "ky_broken_parts", 0)
    report = None
    if part_count <= 0:
        from setup_wizard.kyoushvi import setup_report_ui
        report = setup_report_ui.load_report(scene)
        part_count = len(setup_report.broken_parts(report))
    if part_count > 0:
        repair_row = layout.row(align=True)
        repair_row.operator(KYOUSHVI_OT_RepairLook.bl_idname,
                            text="Repair %d Broken Part%s" % (part_count, "" if part_count == 1 else "s"),
                            icon="ERROR")
        repair_row.operator(KYOUSHVI_OT_BorrowTexture.bl_idname, text="", icon="IMAGE_DATA")
    else:
        has_repaired = any(f["category"] in ("stand_in", "outfit_texture")
                           for f in (report or {}).get("findings", []))
        if has_repaired:
            layout.operator(KYOUSHVI_OT_BorrowTexture.bl_idname, text="Borrow Texture...", icon="IMAGE_DATA")


_CLASSES = (
    KYOUSHVI_OT_FixTextures,
    KYOUSHVI_OT_FixTexturesFolder,
    KYOUSHVI_OT_RepairLook,
    KYOUSHVI_OT_BorrowTexture,
    KYOUSHVI_OT_ChooseOutfit,
)


def register():
    bpy.types.Scene.ky_broken_textures = bpy.props.IntProperty(
        name="Broken Textures", default=-1, options={"HIDDEN"},
        description="Broken textures found the last time they were checked (-1: not checked)")
    bpy.types.Scene.ky_broken_parts = bpy.props.IntProperty(
        name="Broken Parts", default=0, options={"HIDDEN"},
        description="Character parts without a readable base colour found by the last setup report")
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    global _PREVIEWS
    if _PREVIEWS is not None:
        bpy_previews.remove(_PREVIEWS)
        _PREVIEWS = None
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.Scene, "ky_broken_parts"):
        del bpy.types.Scene.ky_broken_parts
    if hasattr(bpy.types.Scene, "ky_broken_textures"):
        del bpy.types.Scene.ky_broken_textures
