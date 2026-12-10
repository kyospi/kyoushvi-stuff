# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shader choice per game (R1.9): Gustling Waters for WuWa with Jonn's "Gathering Wives" as an experimental choice
(D-9, S1-12), XIYAG presets for Endfield.

The setup always builds the built-in shader first (Gustling Waters for WuWa, AKE for Endfield). Right
after, Animate switches to the game's chosen shader when its files are on this computer; the switch can
be undone from the Character tab. The shader files are Kyoushvi's own and never go into the repository:
they are looked for in the folder set in the add-on preferences, and in the folders above the character
that was set up (for example ".../WUWA/CHARACTER/x" finds ".../WUWA/SHADER/JONN_WW_SHADER_1.4.blend").

- Jonn (WuWa): the Gathering Wives materials are appended once; every Gustling material of the character
  becomes a copy of the matching Jonn material with the same textures (node names mostly match; the LD
  textures Gustling does not use are found next to the diffuse texture). Jonn's Head Controller follows
  the head bone, Main Light gives the light direction, and each mesh gets Jonn's Vectors and Outlines
  modifiers; Gustling's are switched off, not deleted.
- XIYAG (Endfield, PMX models): the presets are packages of the "Character Material Bridge" add-on by
  XIYAG, which Kyoushvi has installed. Animate drives that add-on (choose package, analyse, load the
  mapping, apply). Its matching needs the PMX material names, which the setup renamed, so they are put
  back for the duration. Without that add-on, or for FBX models, AKE stays.
Spec: docs/kyoushvi/specs/R1.md (R1.9).
"""
import glob
import json
import os
import re
import zlib

import bpy
from bpy.app.handlers import persistent
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity
from setup_wizard.kyoushvi import cast_shadow
from setup_wizard.kyoushvi import goo_standins
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import notables_shader as notables
from setup_wizard.kyoushvi import xiyag_file
from setup_wizard.kyoushvi import xiyag_light

WUWA, ENDFIELD = "WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD"
# D-9 (S1-12, SETUP-02): WuWa starts on Gustling Waters. Jonn is experimental until Kyoushvi's viewport check
# passes: in every automated render so far (EEVEE and Cycles, Blender 5.2) it came out black, his demo file too.
CHOICES = {
    WUWA: [("BUILT_IN", "Gustling Waters", "The shader the setup builds in"),
           ("JONN", "Jonn (experimental)", "Jonn's Gathering Wives shader, from your shader folder. Experimental: "
            "it has rendered black in automated test renders, so check the character in the viewport after Apply")],
    ENDFIELD: [("XIYAG", "XIYAG Preset", "XIYAG's look (by 新杨XIYAG): the character's material preset through the "
                "Character Material Bridge add-on for PMX models, XIYAG's Goo render file for game models (FBX)"),
               ("BUILT_IN", "AKE", "The shader the setup builds in"),
               ("NOTABLES", "NoTables", "NoTables' Endfield shader: AKE with the settings, dirt and rim from NoTables' "
                "file (X-11), read from your own copy of that file")],
}
APPLIED = "ky_shader"                 # on the rig: the shader Animate switched to
DONOR = "ky_shader_donor"             # on the rig: the character whose XIYAG preset it borrowed (no preset of its own)
FILLED = "ky_shader_donor_fill"       # on the rig: {second donor: [parts]} for the parts the first had nothing for
BATCHES = "ky_shader_batches"         # on the rig: the bridge's transfer batches, [[part names]], restored one by one
SKIN = "ky_shader_skin_base"          # on the rig: {"image|column": XIYAG's own _BaseColor} of its skin materials
SWAPPED = "ky_shader_donor_swapped"   # on the rig: how many donor images were swapped for this character's own
_SLOTS = "ky_shader_slots"            # on a mesh: original material per slot (JSON)
_KEPT = "ky_shader_kept"              # on a material: Animate gave it a fake user while a copy holds its slots (B-46)
_OFF = "ky_shader_off"                # on a mesh: modifiers switched off, and drivers muted (JSON)
_JONN_FILES = ("JONN_WW_SHADER*.blend",)   # Jonn's template file (other "Gathering Wives" files are scenes)
_JONN_KINDS = {"WW - Main": "Main", "WW - Hair": "Hair", "Face Shader": "Face", "WW - Eye": "Eye",
               "Tacet Mark": "ResonatorStar"}
_JONN_ALIASES = {"Mask RGID": ("RGID",), "Bangs LD": (), "LD": ()}
_JONN_OBJECTS = ("Head Controller", "Main Light")
_JONN_COLLECTION = "Animate Jonn Shader"
_GUSTLING_MODIFIERS = ("Light Vectors", "WW - Outlines")
# PMX material names the setup renamed (setup_wizard/utils/mmd_model_adapter.py): part -> originals
_PMX_PARTS = {"Face": ("面", "颜", "顔", "颜2", "顔2", "白目", "口舌", "齿", "歯"), "Brow": ("睫眉", "眉", "まつげ"),
              "Pupil": ("目", "瞳"), "EyeStar": ("星目",), "Hair": ("发", "髮", "髪"), "Skin": ("肌",),
              "Skin2": ("肌2",), "Body": ("体",)}


# ---------------------------------------------------------------- finding the files (cached, X-03b / PERF-07)
_CACHE_MAX = 64
_JONN_CACHE = {}    # (character_path, preference_folder, blend_path) -> str | None
_XIYAG_CACHE = {}   # (character_path, preference_folder, blend_path, wanted) -> (pkg, map) | None


def invalidate_cache():
    """Clear the cached Jonn and XIYAG file lookups (called on load_post, after setup, and on Apply)."""
    _JONN_CACHE.clear()
    _XIYAG_CACHE.clear()
    _DONOR_CACHE.clear()
    xiyag_file.clear_caches()   # X-25


def _preference_folder():
    addon = bpy.context.preferences.addons.get("setup_wizard")
    return bpy.path.abspath(getattr(addon.preferences, "asset_folder", "")) if addon else ""


def _cache_key(scene):
    return (getattr(scene, "ky_character_path", "") or "", _preference_folder(), bpy.data.filepath)


def search_roots(scene):
    """The preference folder, then the folders above the character that was set up."""
    roots = []
    folder = _preference_folder()
    if folder and os.path.isdir(folder):
        roots.append(folder)
    path = bpy.path.abspath(getattr(scene, "ky_character_path", "") or "")
    path = os.path.dirname(path) if os.path.isfile(path) else path
    for _level in range(7):
        if not path:
            break
        if os.path.isdir(path):   # a moved or renamed character folder still leads to its parents
            roots.append(path)
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return roots


def find_jonn(scene):
    key = _cache_key(scene)
    if key in _JONN_CACHE:
        return _JONN_CACHE[key]
    found_path = None
    for root in search_roots(scene):
        for folder in (root, os.path.join(root, "SHADER"), os.path.join(root, "WUWA", "SHADER")):
            found = sorted(f for pattern in _JONN_FILES for f in glob.glob(os.path.join(folder, pattern)))
            if found:
                found_path = found[-1]     # the highest version
                break
        if found_path is not None:
            break
    if len(_JONN_CACHE) >= _CACHE_MAX:
        _JONN_CACHE.clear()
    _JONN_CACHE[key] = found_path
    return found_path


def _simple(name):
    return re.sub(r"[\s_\-]+", "", str(name)).lower()


def base_name(name):
    """A shader group's name without Blender's duplicate suffix: 'WW - Main.001' -> 'WW - Main'.

    Every WuWa setup appends groups with the same names, so the second character's arrive as '.001' copies
    (SETUP-V3). Anything that looks a shader group up by name has to compare base names."""
    return re.sub(r"\.\d{3,}$", "", str(name))


_PACKAGE_WORDS = re.compile(r"[\d.\s_\-]+$|材质包|材质|preset", re.IGNORECASE)


def _package_core(path):
    """'男管理员1.0.1.blend' -> '男管理员', '莱万汀材质包1.0.2.blend' -> '莱万汀': a package's name without its version."""
    stem = os.path.splitext(os.path.basename(path))[0]
    previous = None
    while previous != stem:
        previous, stem = stem, _PACKAGE_WORDS.sub("", stem)
    return _simple(stem)


def _source_models(rig):
    """(folder the character was set up from or "", simple names of its model files): '男管理员_Unmasked.pmx' ->
    '男管理员unmasked'. A PMX folder is often named after the character in English while the model file and XIYAG's
    package carry the Chinese name (Endmind: folder 'Endmind', model '男管理员', preset 'Male Endministrator')."""
    path = bpy.path.abspath(str(rig.get("ky_source_path", "") or ""))
    if not path:
        return "", frozenset()
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if not os.path.isdir(folder):
        return "", frozenset()
    files = [path] if os.path.isfile(path) else [os.path.join(folder, name) for name in os.listdir(folder)]
    return folder, frozenset(_simple(os.path.splitext(os.path.basename(f))[0]) for f in files
                             if f.lower().endswith((".pmx", ".fbx", ".uemodel")))


_REMEMBERED = "xiyag_preset_folders.json"


def _remembered_path():
    base = os.environ.get("ANIMATE_CONFIG_DIR") or os.path.join(bpy.utils.user_resource("CONFIG"), "animate")
    return os.path.join(base, _REMEMBERED)


def remembered_folders():
    """'Endfield Preset' folders found before or picked by the user: a model outside the asset folders (小刻 in
    Downloads, no asset folder in the preferences) still finds XIYAG's presets."""
    try:
        with open(_remembered_path(), encoding="utf-8") as handle:
            folders = json.load(handle)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        print("[Animate] XIYAG preset folders not read: %s" % error)
        return []
    return [folder for folder in folders if isinstance(folder, str) and os.path.isdir(folder)]


def remember_folder(folder):
    from setup_wizard.kyoushvi import paths
    known = remembered_folders()
    folder = os.path.normpath(folder)
    if folder in known:
        return
    path = _remembered_path()
    paths.ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as handle:
        json.dump([folder] + known, handle, ensure_ascii=False, indent=1)
    invalidate_cache()


def _preset_folders(scene, source):
    """XIYAG 'Endfield Preset' folders: above the model the character was set up from first, then the search roots,
    then the folders remembered from earlier characters (remembered_folders)."""
    roots = []
    path = source
    for _level in range(7):
        if not path:
            break
        roots.append(path)
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    roots += [root for root in search_roots(scene) if root not in roots]
    seen = set()
    for root in roots:
        for folder in (os.path.join(root, "Endfield Preset"), os.path.join(root, "CHARACTER", "Endfield Preset"),
                       os.path.join(root, "ENDFIELD", "CHARACTER", "Endfield Preset")):
            if os.path.isdir(folder):
                seen.add(os.path.normpath(folder))
                yield folder
    for folder in remembered_folders():
        if os.path.normpath(folder) not in seen:
            yield folder


def find_xiyag(scene, rig):
    """(package .blend, mapping .json or None) for the character, or None. A preset folder matches by its name
    (the character's or the rig's) or, since 28 Nov 2026, when its package's name is in the name of the model file
    the character was set up from; the folders above that model are searched first."""
    source, models = _source_models(rig)
    wanted = frozenset({_simple(rig.get("gacha_character", "")), _simple(rig.name).replace("rig", "")} - {""})
    key = _cache_key(scene) + (wanted, source, models)
    if key in _XIYAG_CACHE:
        return _XIYAG_CACHE[key]
    result = None
    for folder in _preset_folders(scene, source):
        by_model = None
        for name in sorted(os.listdir(folder)):
            packages = sorted(glob.glob(os.path.join(folder, name, "*.blend")))
            if not packages:
                continue
            if _simple(name) in wanted:
                result = packages[-1]
                break
            core = _package_core(packages[-1])
            if by_model is None and len(core) >= 2 and any(core in model for model in models):
                by_model = packages[-1]
        result = result or by_model
        if result is not None:
            break
    if result is not None:
        remember_folder(os.path.dirname(os.path.dirname(result)))
        mapping = result + ".mapping.json"
        result = (result, mapping if os.path.isfile(mapping) else None)
    if len(_XIYAG_CACHE) >= _CACHE_MAX:
        _XIYAG_CACHE.clear()
    _XIYAG_CACHE[key] = result
    return result


# ---------------------------------------------------------------- XIYAG donor (Kyoushvi's request, 1 Dec 2026)
# 小刻_运动服 (Endfield textures, codename 'sweetpie') has no XIYAG preset. XIYAG's shader (Ruri Uber) is the same for
# every character; a preset differs in its textures and tuning. A character with Endfield game textures but no
# preset of its own borrows the preset whose PMX material names fit it best, applied without the donor's mesh
# corrections and source UVs, and the donor's own textures (T_actor_<donor>_*) are then swapped for this character's.
_GAME_IMAGE = re.compile(r"^t_actor_(?!common_)([a-z0-9]+)_(.+)_([a-z]+)$")
_IMAGE_FILES = (".png", ".tga", ".jpg", ".jpeg", ".dds", ".tif", ".tiff", ".bmp", ".webp")
_DONOR_CACHE = {}   # (cache key, source, part names) -> (package, mapping, donor) | None


def _image_stem(image):
    """'T_actor_karin_cloth_01_E.001' / 'T_actor_x_face_01_D.png' -> 't_actor_karin_cloth_01_e' / 't_actor_x_face_01_d'."""
    name = re.sub(r"\.\d{3,}$", "", image.name)
    stem, ext = os.path.splitext(name)
    return (stem if ext.lower() in _IMAGE_FILES else name).lower()


def _diffuse_stem(material):
    """'t_actor_sweetpie_cloth_02' from a material's diffuse node (label '..._D') holding a game texture, or ''."""
    if material is None or not material.node_tree:
        return ""
    for node in material.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image and (node.label or "").lower().endswith("_d"):
            found = _GAME_IMAGE.match(_image_stem(node.image))
            if found and found.group(3) == "d":
                return _image_stem(node.image)[:-2]
    return ""


def _donor_name(obj, known):
    """The donor preset's PMX name for a part of this character that is not a standard MMD name: the skin to '肌',
    an outfit part to 'ClothN' by its texture set (cloth_02 -> Cloth2, else the donor's first Cloth)."""
    low = base_name(obj.name).lower()
    material = obj.material_slots[0].material if obj.material_slots else None
    stem = _diffuse_stem(material)
    if any(word in low for word in ("皮肤", "肌", "skin")) or "_body_" in stem + "_":
        return "肌" if "肌" in known else None
    found = re.search(r"_cloth_0*(\d+)$", stem)
    if found:
        cloths = sorted(name for name in known if re.fullmatch(r"cloth\d+", name, re.IGNORECASE))
        want = "Cloth" + found.group(1)
        return want if want in known else (cloths[0] if cloths else None)
    return None


AUTO = "AUTO"


def donor_candidates(scene, rig, meshes):
    """[(parts it fits, package, mapping, name)] of the presets in the 'Endfield Preset' folder nearest to the model,
    best fit first; [] for a character without Endfield game textures. Cached per character (X-03b)."""
    if not any(_diffuse_stem(slot.material) for obj in meshes for slot in obj.material_slots):
        return []
    source, _models = _source_models(rig)
    key = _cache_key(scene) + (source, tuple(sorted(base_name(obj.name) for obj in meshes)))
    if key in _DONOR_CACHE:
        return _DONOR_CACHE[key]
    found = []
    for folder in _preset_folders(scene, source):
        for name in sorted(os.listdir(folder)):
            packages = sorted(glob.glob(os.path.join(folder, name, "*.blend")))
            mapping = packages[-1] + ".mapping.json" if packages else ""
            if os.path.isfile(mapping):
                found.append((len(set(_pmx_names(meshes, mapping, donor=True).values())), packages[-1], mapping,
                              name))
        if found:
            break    # the preset folder nearest to the model only
    found.sort(key=lambda entry: (-entry[0], entry[3]))
    if found and found[0][0] >= 4:
        remember_folder(os.path.dirname(os.path.dirname(found[0][1])))
    if len(_DONOR_CACHE) >= _CACHE_MAX:
        _DONOR_CACHE.clear()
    _DONOR_CACHE[key] = found
    return found


def find_xiyag_donor(scene, rig, meshes, pick=AUTO):
    """(package, mapping, donor name) for a character with Endfield game textures and no preset of its own: the
    preset the user picked for it (X-09) or, on Auto, the one that fits most parts (4 or more); else None."""
    candidates = donor_candidates(scene, rig, meshes)
    if pick and pick != AUTO:
        chosen = next((entry for entry in candidates if entry[3] == pick and entry[0] >= 1), None)
        if chosen is not None:
            return chosen[1:]
    return candidates[0][1:] if candidates and candidates[0][0] >= 4 else None


_DONOR_ITEMS = []   # the dynamic enum's items stay referenced while Blender shows them


def _donor_items(rig, context):
    """'Look from' choices for a character without a XIYAG preset: Auto, then the presets by how many parts fit."""
    items = [(AUTO, "Auto", "The XIYAG preset that fits most parts of this character", 0)]
    scene = context.scene if context else None
    if scene is not None and rig is not None and rig.type == "ARMATURE":
        made = set(json.loads(rig.get("ky_shader_parts", "[]")))
        meshes = [obj for obj in pm.character_meshes(scene, [rig]) if obj.name not in made]
        for score, _package, _mapping, name in donor_candidates(scene, rig, meshes):
            if score:
                items.append((name, "%s (%d parts)" % (name, score),
                              "Use %s's XIYAG preset with this character's own textures; parts it has nothing "
                              "for get another preset that has them" % name, _item_number(name)))
    _DONOR_ITEMS[:] = items
    return _DONOR_ITEMS


def _item_number(name):
    return zlib.crc32(name.encode()) & 0x7FFFFFFF


def _picked(scene, rig, meshes):
    """The preset picked in 'Look from', read from the number the rig stores: the dynamic enum's own value is empty
    where Blender gives its item callback no context (the deferred XIYAG after a setup)."""
    store = rig.bl_system_properties_get()   # Blender 5: bpy.props values live apart from custom properties
    number = store.get("ky_xiyag_donor") if store is not None else None
    if not number:
        return AUTO
    return next((entry[3] for entry in donor_candidates(scene, rig, meshes) if _item_number(entry[3]) == number), AUTO)


def fill_donor(scene, rig, leftovers, used):
    """(package, mapping, donor name) of another preset for the parts the first donor had nothing for (小刻's tail
    from Mifu under Akekuri's look, X-09), or None when no preset in the folder has any of them."""
    source, _models = _source_models(rig)
    best = None
    for folder in _preset_folders(scene, source):
        for name in sorted(os.listdir(folder)):
            packages = sorted(glob.glob(os.path.join(folder, name, "*.blend")))
            mapping = packages[-1] + ".mapping.json" if packages else ""
            if name in used or not os.path.isfile(mapping):
                continue
            score = len(_pmx_names(leftovers, mapping, donor=True))
            if score and (best is None or score > best[0]):
                best = (score, packages[-1], mapping, name)
        break    # the nearest preset folder, as for the first donor
    return best[1:] if best is not None else None


def _texture_folder(rig, meshes):
    """Where _own_textures looks for this character's files: the model's path from the setup (ky_source_path), or,
    when the rig has none (result files saved before it was recorded), the folder holding the character's own game
    images on disk ('kay/other tex' and 'kay/textures' -> 'kay'). '' when neither is known."""
    source = bpy.path.abspath(str(rig.get("ky_source_path", "") or ""))
    if source and os.path.exists(source):
        return source
    folders = set()
    for obj in meshes:
        for slot in obj.material_slots:
            material = slot.material
            for node in (material.node_tree.nodes if material is not None and material.node_tree else ()):
                image = node.image if node.type == "TEX_IMAGE" else None
                if image is None or image.packed_file or not _GAME_IMAGE.match(_image_stem(image)):
                    continue
                path = os.path.normpath(bpy.path.abspath(image.filepath))
                if os.path.isfile(path):
                    folders.add(os.path.dirname(path))
    if not folders:
        return ""
    try:
        common = os.path.commonpath(sorted(folders))
    except ValueError:             # images on two drives: the first folder
        return sorted(folders)[0]
    return common if os.path.dirname(common) != common else sorted(folders)[0]   # never a whole drive


def _own_textures(made, stems, source):
    """Swap the donor's own textures on the bridge's new parts for this character's files with the same suffix;
    a donor map this character has no file for: its emission mask is switched off, the others stay. Returns the
    number of images swapped."""
    folder = source if os.path.isdir(source) else os.path.dirname(source)
    files = {}
    for root, _dirs, names in (os.walk(folder) if folder else ()):
        for name in names:
            if name.lower().endswith(_IMAGE_FILES):
                files.setdefault(os.path.splitext(name)[0].lower(), os.path.join(root, name))
    neutral = next((i for i in bpy.data.images if i.name.startswith("RuriNeutral_0.000_0.000_0.000_1.000_nc")), None)
    given, swapped = {}, 0
    for obj in made:
        stem = stems.get(obj.name.split("__")[0], "")
        if not stem:
            continue
        for slot in obj.material_slots:
            material = slot.material
            if material is None or not material.node_tree:
                continue
            if given.get(material, stem) != stem:     # two texture sets on one donor material: give this part a copy
                material = slot.material = material.copy()
            given[material] = stem
            for node in material.node_tree.nodes:
                found = _GAME_IMAGE.match(_image_stem(node.image)) if node.type == "TEX_IMAGE" and node.image else None
                if not found:
                    continue
                suffix = found.group(3)
                path = files.get("%s_%s" % (stem, suffix))
                if path:
                    image = bpy.data.images.load(path, check_existing=True)
                    image.colorspace_settings.name = "sRGB" if suffix == "d" else "Non-Color"
                    node.image = image
                    swapped += 1
                elif suffix == "e" and neutral is not None:
                    node.image = neutral
    return swapped


def bridge_available():
    try:
        bpy.ops.cmb.apply.get_rna_type()
        return True
    except (AttributeError, KeyError):
        return False


def choice(scene, game):
    return getattr(scene, {WUWA: "ky_shader_wuwa", ENDFIELD: "ky_shader_endfield"}.get(game, ""), "BUILT_IN")


# ---------------------------------------------------------------- Jonn (WuWa)
def _jonn_templates(path):
    """Jonn's materials (by kind) and objects, appended once."""
    templates = {kind: bpy.data.materials.get("GW Template - %s" % kind)
                 for kind in ("Main", "Hair", "Bangs", "Face", "Eye", "ResonatorStar")}
    objects = {name: bpy.data.objects.get("GW %s" % name) for name in _JONN_OBJECTS}
    if all(templates.values()) and all(objects.values()):
        return templates, objects
    wanted = ["WW - %s" % kind for kind in templates]
    with bpy.data.libraries.load(path, link=False) as (source, target):
        material_names = [name for name in source.materials if name in wanted]
        object_names = [name for name in source.objects if name in _JONN_OBJECTS]
        target.materials = list(material_names)
        target.objects = list(object_names)
        target.node_groups = [name for name in source.node_groups if name in ("[GW] Vectors", "[GW] Outlines")]
    # Appended blocks are named after the file's names (a ".001" is added when the scene already has one).
    for name, material in zip(material_names, target.materials):
        if material is not None:
            material.name = "GW Template - %s" % name.replace("WW - ", "", 1)
            material.use_fake_user = True
    collection = bpy.data.collections.get(_JONN_COLLECTION) or bpy.data.collections.new(_JONN_COLLECTION)
    for name, obj in zip(object_names, target.objects):
        if obj is not None:
            obj.name = "GW %s" % name
            if obj.name not in collection.objects:
                collection.objects.link(obj)
    return ({kind: bpy.data.materials.get("GW Template - %s" % kind) for kind in templates},
            {name: bpy.data.objects.get("GW %s" % name) for name in _JONN_OBJECTS})


def _gustling_kind(material):
    groups = {base_name(node.node_tree.name) for node in material.node_tree.nodes
              if node.type == "GROUP" and node.node_tree}
    for group, kind in _JONN_KINDS.items():
        if group in groups:
            return "Bangs" if kind == "Hair" and "bangs" in material.name.lower() else kind
    return None


def _sibling_image(image, suffix):
    """The texture next to `image` whose name ends in `suffix` instead of _D (loaded once)."""
    if image is None or not re.search(r"_D\.\w+$", image.name, re.IGNORECASE):
        return None
    name = re.sub(r"_D(\.\w+)$", r"%s\1" % suffix, image.name, flags=re.IGNORECASE)
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    path = os.path.join(os.path.dirname(bpy.path.abspath(image.filepath)), name)
    if os.path.isfile(path):
        loaded = bpy.data.images.load(path, check_existing=True)
        loaded.colorspace_settings.name = "sRGB"
        return loaded
    return None


def _folder_image(image, pattern):
    """A texture in the same folder as `image` whose file name matches `pattern` (loaded once)."""
    if image is None or not image.filepath:
        return None
    folder = os.path.dirname(bpy.path.abspath(image.filepath))
    found = sorted(glob.glob(os.path.join(folder, pattern)))
    if not found:
        return None
    loaded = bpy.data.images.load(found[0], check_existing=True)
    loaded.colorspace_settings.name = "sRGB"
    return loaded


def _jonn_material(material, template):
    new = template.copy()
    new.name = "GW " + material.name.replace("WW - ", "", 1)
    new.use_fake_user = False
    old_images = {node.name: node.image for node in material.node_tree.nodes if node.type == "TEX_IMAGE"}
    diffuse = next((image for name, image in old_images.items() if image and ("Diffuse" in name or name == "Base Color")),
                   None)
    for node in new.node_tree.nodes:
        if node.type != "TEX_IMAGE":
            continue
        image = old_images.get(node.name)
        for alias in _JONN_ALIASES.get(node.name, ()):
            image = image or old_images.get(alias)
        if image is None and node.name in ("LD", "Bangs LD"):
            image = _sibling_image(diffuse, "_LD")
        if image is None and node.name == "Skin":   # the character's skin ramp, T_<character>_Skin.png
            image = _folder_image(diffuse, "*_Skin.*")
        node.image = image
    return new


def keep_original(material):
    """B-46: the material a shader copy replaces has no user left, and a file drops such materials when saved; back to
    the built-in shader after reopening the file then emptied the slots. A fake user keeps it, tagged so that
    release_originals takes it back. A fake user the user set is left as it is."""
    if material is not None and material.library is None and not material.use_fake_user:
        material.use_fake_user = True
        material[_KEPT] = True


def release_originals():
    """Take back keep_original's fake users of the materials no mesh's slot record lists any more."""
    listed = set()
    for obj in bpy.data.objects:
        listed.update(json.loads(obj.get(_SLOTS, "null")) or ())
    for material in [m for m in bpy.data.materials if _KEPT in m and m.name not in listed]:
        material.use_fake_user = False
        del material[_KEPT]


def restore_slots(obj, slots, prefix):
    """Give the mesh's slots their recorded materials back. A material the file lost (saved before B-46) leaves the
    slot with its copy instead of an empty slot. Returns how many could not go back."""
    lost = 0
    for slot, name in zip(obj.material_slots, slots):
        material = bpy.data.materials.get(name) if name else None
        if name and material is None and slot.material is not None and slot.material.name.startswith(prefix):
            lost += 1
            continue
        slot.material = material
    return lost


def lost_text(lost):
    return ("; %d material%s could not go back (the file was saved before Animate kept them), set the character up "
            "again for its own" % (lost, "" if lost == 1 else "s")) if lost else ""


def outline_lost_text(meshes):
    """X-27: meshes whose outline could not all come back after XIYAG's file outline."""
    return ("; Animate's outline could not all come back on %s (its modifier, group, material or image is gone), "
            "use Setup Outlines again" % ", ".join(meshes)) if meshes else ""


def face_nodes_lost_text(parts):
    """X-31, X-32: the face modifiers and normals NoTables set as its file's that could not go back (deleted, renamed
    or changed since)."""
    return ("; these could not go back as before NoTables (deleted, renamed or changed since): %s"
            % ", ".join(parts)) if parts else ""


def _face_normals_text(facts):
    """X-32: the meshes with the file's face normals, and those it left as they were (and why)."""
    facts = facts or {}
    count = facts.get("set") or 0
    text = "; the file's face normals on %d mesh%s" % (count, "" if count == 1 else "es") if count else ""
    for key, why in (("apart", "not in line with the file's face"), ("editing", "in Edit Mode"),
                     ("shared", "its mesh is shared with other objects")):
        if facts.get(key):
            text += "; the file's face normals not used on %s (%s)" % (", ".join(facts[key]), why)
    return text


def _switch_off(obj, names):
    """Switch off the modifiers whose name starts with one of `names`; their drivers are muted too."""
    record = json.loads(obj.get(_OFF, "{}"))
    drivers = obj.animation_data.drivers if obj.animation_data else []
    for modifier in obj.modifiers:
        if not modifier.name.startswith(names) or modifier.name in record:
            continue
        muted = []
        for curve in drivers:
            if curve.data_path.startswith('modifiers["%s"]' % bpy.utils.escape_identifier(modifier.name)):
                if not curve.mute:
                    curve.mute = True
                    muted.append(curve.data_path)
        record[modifier.name] = [modifier.show_viewport, modifier.show_render, muted]
        modifier.show_viewport = modifier.show_render = False
    obj[_OFF] = json.dumps(record)


def _switch_back(obj):
    record = json.loads(obj.get(_OFF, "{}"))
    drivers = obj.animation_data.drivers if obj.animation_data else None
    for name, (viewport, render, muted) in record.items():
        modifier = obj.modifiers.get(name)
        if modifier is not None:
            modifier.show_viewport, modifier.show_render = viewport, render
        for path in muted:
            curve = drivers.find(path) if drivers is not None else None
            if curve is not None:
                curve.mute = False
    if _OFF in obj:
        del obj[_OFF]


def _set_input(modifier, name, value):
    from setup_wizard.utils.modifier_utils import set_modifier_property
    item = next((i for i in modifier.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and i.name == name), None)
    if item is not None:
        set_modifier_property(modifier, item.identifier, value)


def _head_bone(rig):
    return next((rig.pose.bones[n] for n in ("DEF-head", "DEF-spine.006", "head", "ORG-spine.006")
                 if n in rig.pose.bones), None)


def apply_jonn(scene, rig, path):
    """Switch the character to Jonn's shader. Returns facts for the report."""
    templates, objects = _jonn_templates(path)
    collection = bpy.data.collections[_JONN_COLLECTION]
    if collection.name not in scene.collection.children:
        scene.collection.children.link(collection)
    head = _head_bone(rig)
    controller = objects["Head Controller"]
    if head is not None and controller is not None:
        world = rig.matrix_world @ head.matrix
        controller.location = world.translation
        constraint = next((c for c in controller.constraints if c.type == "CHILD_OF"), None) or \
            controller.constraints.new("CHILD_OF")
        constraint.target, constraint.subtarget = rig, head.name
        constraint.inverse_matrix = world.inverted()
    made, skipped = {}, []
    for obj in pm.character_meshes(scene, [rig]):
        slots = json.loads(obj.get(_SLOTS, "null")) or [s.material.name if s.material else None
                                                         for s in obj.material_slots]
        obj[_SLOTS] = json.dumps(slots)
        face = eye = None
        for slot in obj.material_slots:
            material = slot.material
            if material is None or material.name.startswith("GW "):
                continue
            kind = _gustling_kind(material)
            if kind is None or templates.get(kind) is None:
                skipped.append(material.name)
                continue
            if material.name not in made:
                made[material.name] = _jonn_material(material, templates[kind])
            slot.material = made[material.name]
            keep_original(material)
            face = made[material.name] if kind == "Face" else face
            eye = made[material.name] if kind == "Eye" else eye
        if not any(s.material and s.material.name.startswith("GW ") for s in obj.material_slots):
            continue
        _switch_off(obj, _GUSTLING_MODIFIERS)
        vectors_group = bpy.data.node_groups.get("[GW] Vectors")
        outline_group = bpy.data.node_groups.get("[GW] Outlines")
        if vectors_group and not obj.modifiers.get("GW Vectors"):
            vectors = obj.modifiers.new("GW Vectors", "NODES")
            vectors.node_group = vectors_group
            _set_input(vectors, "Main Light", objects["Main Light"])
            _set_input(vectors, "Head Controller", controller)
            # The shader reads lightDirection / headForward / headUp: the modifier only writes them when
            # each output is given that attribute name (Jonn names them after the outputs).
            for item in vectors_group.interface.items_tree:
                if getattr(item, "in_out", "") == "OUTPUT" and item.socket_type != "NodeSocketGeometry":
                    output = getattr(vectors.properties.outputs, item.identifier, None)
                    if output is not None:
                        output.attribute_name = item.name
        if outline_group and not obj.modifiers.get("GW Outlines"):
            outline = obj.modifiers.new("GW Outlines", "NODES")
            outline.node_group = outline_group
            if face is not None:
                _set_input(outline, "Face Material", face)
            if eye is not None:
                _set_input(outline, "Eye Material", eye)
    rig[APPLIED] = "JONN"
    return {"materials": len(made), "skipped": sorted(set(skipped))}


def remove_jonn(scene, rig):
    """Back to Gustling Waters. Returns how many materials could not go back (B-46)."""
    lost = 0
    for obj in pm.character_meshes(scene, [rig]):
        slots = json.loads(obj.get(_SLOTS, "null"))
        if slots is None:
            continue
        lost += restore_slots(obj, slots, "GW ")
        for name in ("GW Vectors", "GW Outlines"):
            if obj.modifiers.get(name):
                obj.modifiers.remove(obj.modifiers[name])
        _switch_back(obj)
        del obj[_SLOTS]
    release_originals()
    if APPLIED in rig:
        del rig[APPLIED]
    return lost


# ---------------------------------------------------------------- XIYAG (Endfield, through the bridge add-on)
def _pmx_names(meshes, mapping, donor=False):
    """{material: PMX name to give it while the bridge matches}, from the package's mapping file. With donor, a part
    without a standard name gets the donor's skin or outfit name (_donor_name)."""
    known = set()
    if mapping:
        with open(mapping, encoding="utf-8") as handle:
            known = {re.sub(r"\.\d+$", "", name) for name in json.load(handle).get("by_material", {})}
    names = {}
    for obj in meshes:
        # a second character set up in the same file has 'Hair.001', 'Part面.001': without the base name its hair and
        # brows got no PMX name and the bridge left them on the built-in shader (Endmind next to Laevatain, 28 Nov 2026)
        part = base_name(obj.name)
        candidates = list(_PMX_PARTS.get(part, ())) + ([part[4:]] if part.startswith("Part") else [part])
        for slot in obj.material_slots:
            if slot.material is None or slot.material in names:
                continue
            pick = next((c for c in candidates if c in known), candidates[0] if not known else None)
            if pick is None and donor and known:
                pick = _donor_name(obj, known)
            if pick:
                names[slot.material] = pick
    return names


def _override(context):
    window = context.window or (context.window_manager.windows[0] if context.window_manager.windows else None)
    return {"window": window} if window else {}


_LOOK_SETTINGS = (("view_settings", ("view_transform", "look", "exposure", "gamma")),
                  ("display_settings", ("display_device",)), ("render", ("film_transparent",)))


def _snapshot_look(scene):
    """The scene's colour management, world and compositor: the bridge changes them on its first use."""
    shot = {"%s.%s" % (owner, name): getattr(getattr(scene, owner), name)
            for owner, names in _LOOK_SETTINGS for name in names}
    shot["world"] = scene.world.name if scene.world else ""
    group = getattr(scene, "compositing_node_group", None)
    shot["compositor"] = group.name if group else ""
    return json.dumps(shot)


def _restore_look(scene, text):
    shot = json.loads(text)
    for key, value in shot.items():
        if key == "world":
            scene.world = bpy.data.worlds.get(value) if value else None
        elif key == "compositor":
            if hasattr(scene, "compositing_node_group"):
                scene.compositing_node_group = bpy.data.node_groups.get(value) if value else None
        else:
            owner, name = key.split(".")
            setattr(getattr(scene, owner), name, value)


def _mesh_differs(error):
    """The bridge's refusal to restore a preset's mesh corrections on a different mesh (English or Chinese text)."""
    text = str(error)
    return "mesh positions/topology order differ" in text or "网格位置/拓扑顺序" in text


def apply_xiyag(context, rig, package, mapping, donor=None, only=None):
    """Give the character a XIYAG preset through the bridge. With donor (another character's preset, see
    find_xiyag_donor) the donor's mesh corrections and source UVs are left out and its textures swapped for ours.
    With only (a second donor for the parts the first had nothing for, X-09) just those meshes are transplanted and
    the new parts are added to the ones already made."""
    scene = context.scene
    if "ky_shader_scene_look" not in scene:
        scene["ky_shader_scene_look"] = _snapshot_look(scene)
    meshes = list(only) if only is not None else [
        obj for obj in pm.character_meshes(scene, [rig]) if obj.visible_get()]
    if not meshes:
        raise ValueError("No visible character meshes to give the XIYAG preset")
    names = _pmx_names(meshes, mapping, donor=bool(donor))
    stems = {obj.name: _diffuse_stem(obj.material_slots[0].material) for obj in meshes if obj.material_slots}
    folder = _texture_folder(rig, meshes) if donor else ""
    renamed = {material: material.name for material in names}
    for material, pmx in names.items():
        material.name = pmx
    before = set(bpy.data.objects)
    settings = getattr(scene, "cmb_settings", None)
    kept = None
    if donor and settings is not None:
        kept = (settings.restore_final_mesh, settings.transfer_source_uv)
        settings.restore_final_mesh = settings.transfer_source_uv = False
    try:
        if context.object is not None and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for obj in context.view_layer.objects:
            obj.select_set(obj in meshes)
        context.view_layer.objects.active = meshes[0]
        with context.temp_override(**_override(context)):
            bpy.ops.cmb.load_package(filepath=package)
            bpy.ops.cmb.preview()
            if mapping:
                bpy.ops.cmb.load_preset(filepath=mapping)
            try:
                bpy.ops.cmb.apply()
            except RuntimeError as error:
                # the character's own preset on an edited or re-exported model (B-38, Kyoushvi 4 Dec 2026): the
                # bridge cannot restore the preset's mesh corrections and asks to switch them off; it rolls the
                # failed apply back itself, so one more try without them and without the source UVs
                if settings is None or kept is not None or not _mesh_differs(error):
                    raise
                kept = (settings.restore_final_mesh, settings.transfer_source_uv)
                settings.restore_final_mesh = settings.transfer_source_uv = False
                print("[Animate] XIYAG: %s; applied without the preset's mesh corrections" % error)
                bpy.ops.cmb.apply()
    finally:
        for material, name in renamed.items():
            material.name = name
        if kept is not None:
            settings.restore_final_mesh, settings.transfer_source_uv = kept
    made = [obj for obj in bpy.data.objects if obj not in before]
    swapped = 0
    if donor:
        swapped = _own_textures([obj for obj in made if obj.type == "MESH"], stems, folder)
    if only is None:
        if donor:
            rig[DONOR] = donor
            rig[SWAPPED] = swapped
        else:
            for key in (DONOR, SWAPPED):
                if key in rig:
                    del rig[key]
    elif donor:
        rig[SWAPPED] = int(rig.get(SWAPPED, 0)) + swapped
        for key in (FILLED, SKIN):    # a new batch: new materials and parameter columns
            if key in rig:
                del rig[key]
    report = bpy.data.texts.get("CMB_Report.json")
    facts = json.loads(report.as_string()) if report else {}
    rig[APPLIED] = "XIYAG"
    earlier = json.loads(rig.get("ky_shader_parts", "[]")) if only is not None else []
    rig["ky_shader_parts"] = json.dumps(earlier + [obj.name for obj in made])
    # the bridge restores one transfer batch at a time ("Select objects from the same transfer-result batch")
    batches = json.loads(rig.get(BATCHES, "[]")) if only is not None else []
    rig[BATCHES] = json.dumps(batches + [[obj.name for obj in made]])
    xiyag_light.attach(scene, rig)      # B-41: the bridge's Sun follows the Light empty
    return {"parts": len(made), "applied": len(facts.get("applied", [])), "donor": donor, "swapped": swapped,
            "skipped": [entry.get("object") for entry in facts.get("skipped", [])]}


def remove_xiyag(context, rig):
    batches = json.loads(rig.get(BATCHES, "[]")) or [json.loads(rig.get("ky_shader_parts", "[]"))]
    for names in reversed(batches):     # a second donor's batch (X-09) first, then the first donor's
        parts = [obj for obj in (bpy.data.objects.get(name) for name in names) if obj is not None]
        if parts and bridge_available():
            for obj in context.view_layer.objects:
                obj.select_set(obj in parts)
            context.view_layer.objects.active = parts[0]
            with context.temp_override(**_override(context)):
                bpy.ops.cmb.restore()
    for key in (APPLIED, "ky_shader_parts", DONOR, FILLED, BATCHES, SKIN, SWAPPED):
        if key in rig:
            del rig[key]
    scene = context.scene
    if not any(r.get(APPLIED) == "XIYAG" for r in pm.find_characters(scene)):
        xiyag_light.detach(scene)       # B-41
    if "ky_shader_scene_look" in scene and not any(r.get(APPLIED) == "XIYAG" for r in pm.find_characters(scene)):
        _restore_look(scene, scene["ky_shader_scene_look"])
        del scene["ky_shader_scene_look"]


# ---------------------------------------------------------------- choosing
def wanted(scene, rig):
    """(shader to use, file(s), reason it cannot) for the rig's game and the scene's choice."""
    game = str(rig.get("gacha_game", ""))
    picked = choice(scene, game)
    if picked == "JONN":
        path = find_jonn(scene)
        return ("JONN", path, None) if path else ("BUILT_IN", None, "Jonn's shader file was not found")
    if picked == notables.KEY:
        path = notables.find(scene)
        return (notables.KEY, path, None) if path else ("BUILT_IN", None, notables.NOT_FOUND)
    if picked == "XIYAG":
        meshes = pm.character_meshes(scene, [rig])
        # with NoTables or XIYAG's file on, the slots hold 'NT ...' / 'XY ...' copies (X-11, X-25)
        if not any(obj.data.materials and obj.data.materials[0] and
                   obj.data.materials[0].name.removeprefix(notables.PREFIX).removeprefix(xiyag_file.PREFIX)
                   .startswith("Avatar_PMX_") for obj in meshes):
            if game == ENDFIELD:
                # X-25: a game (FBX) character gets XIYAG's own Goo render file
                path = xiyag_file.find(scene)
                return (xiyag_file.KEY, path, None) if path else ("BUILT_IN", None, xiyag_file.NOT_FOUND)
            return "BUILT_IN", None, "XIYAG presets are for PMX models"
        if not bridge_available():
            return "BUILT_IN", None, "the Character Material Bridge add-on is not enabled"
        found = find_xiyag(scene, rig)
        if found:
            return "XIYAG", found + (None,), None
        # the character's own meshes, not the bridge's copies (those hide the originals once XIYAG is applied)
        made = set(json.loads(rig.get("ky_shader_parts", "[]")))
        own = [obj for obj in meshes if obj.name not in made]
        donor = find_xiyag_donor(scene, rig, own, _picked(scene, rig, own))
        return ("XIYAG", donor, None) if donor else ("BUILT_IN", None, "no XIYAG preset for this character")
    return "BUILT_IN", None, None


def switch(context, rig):
    """Bring the rig to the scene's choice. Returns a message for the user. Afterwards the Goo Engine nodes in the
    file's AKE / NoTables groups get Animate's stand-ins in this Blender, or theirs back in Goo Engine (X-13)."""
    message = _switch(context, rig)
    goo_standins.sync()
    cast_shadow.sync(context.scene, rig)     # X-15: NoTables' shadow Sun on, or gone with another shader
    if goo_standins.in_use():
        try:
            goo_standins.update_ambient(context.scene)   # X-17: the world's light as Goo's Ambient Lighting
        except RuntimeError as error:
            message += "; ambient light not measured (%s)" % error
    return message


def _switch(context, rig):
    scene = context.scene
    target, files, reason = wanted(scene, rig)
    current = rig.get(APPLIED, "BUILT_IN")
    if current != target and pm.is_enabled(scene):
        raise ValueError("turn Performance Mode off first; it keeps its own copy of the materials")
    if current == target and not other_donor(rig, target, files):
        if current == "XIYAG":
            xiyag_light.attach(scene, rig)   # B-41: XIYAG applied before the Sun existed gets it on Apply
        return "Shader: %s%s" % (_label(rig, target), " (%s)" % reason if reason else "")
    if notables.KEY in (current, target) and any(obj.mode == "EDIT" for obj in pm.character_meshes(scene, [rig])):
        # X-28: NoTables' outline marks edges on the meshes; Edit Mode holds them elsewhere
        raise ValueError("leave Edit Mode first; NoTables' outline marks edges on the character's meshes")
    lost, outlines_lost, nodes_lost = 0, [], []
    if current == "JONN":
        lost = remove_jonn(scene, rig)
    elif current == "XIYAG":
        remove_xiyag(context, rig)
    elif current == notables.KEY:
        lost, outlines_lost, nodes_lost = notables.remove(scene, rig)
    elif current == xiyag_file.KEY:
        lost, outlines_lost = xiyag_file.remove(scene, rig)
    return _apply(context, rig, target, files, reason) + lost_text(lost) + outline_lost_text(outlines_lost) + \
        face_nodes_lost_text(nodes_lost)


_WORLD_TEXT = {   # X-23: what NoTables' Apply did with the scene's world
    "set": "; world from NoTables' file",
    "background": "; NoTables' world not used while the Shot background is Solid or Gradient",
}


def _meshes(count):
    return "%d mesh%s" % (count, "" if count == 1 else "es")


def _outline_text(outline, owner):
    """X-28: what NoTables' Apply did with the outlines, for the message."""
    outline = outline or {}
    text = ""
    if outline.get("outlined") or outline.get("without"):
        text += "; %s outline on %s, none on %d" % (owner, _meshes(outline["outlined"]), outline["without"])
    if outline.get("render_only"):
        # X-30: as the file, which shows the cloth's outline only in renders
        text += "; outline only in renders on %s, as in the file" % _meshes(outline["render_only"])
    if outline.get("kept"):
        text += "; Animate's outline kept: %s" % ", ".join("%s (%s)" % item for item in outline["kept"])
    return text


def _light_text(light, owner="NoTables'"):
    """X-21: where NoTables' (or XIYAG's, X-25) Apply aimed the character's light, for the message."""
    if not light:
        return ""
    if "error" in light:
        return "; the light of %s file could not be read (%s)" % (owner, light["error"])
    angles = "Turn %d°, Height %d°" % (round(light["turn"]), round(light["height"]))
    if not light["aimed"]:
        return "; the light is animated, so it was left as it is (%s file lights from %s)" % (owner, angles)
    text = "; light from %s file (%s)" % (owner, angles)
    if light["animated"]:
        text += "; animated, left as it is: %s" % ", ".join(light["animated"])
    return text


def _apply(context, rig, target, files, reason):
    scene = context.scene
    if target == notables.KEY:
        facts = notables.apply(scene, rig, files)
        normals, face_nodes = facts.get("normals"), facts.get("face_nodes")
        return "Shader: NoTables, %d materials%s%s%s%s%s%s%s" % (facts["materials"], "" if facts["rim"] else
                                                               " (its rim light needs Goo Engine)",
                                                               _outline_text(facts.get("outline"), "NoTables'"),
                                                               "; file normals on %s" % _meshes(normals) if normals
                                                               else "",
                                                               "; the file's face nodes on %d modifier%s"
                                                               % (face_nodes, "" if face_nodes == 1 else "s")
                                                               if face_nodes else "",
                                                               _face_normals_text(facts.get("face_normals")),
                                                               _light_text(facts["light"]),
                                                               _WORLD_TEXT.get(facts.get("world"), ""))
    if target == xiyag_file.KEY:
        facts = xiyag_file.apply(scene, rig, files)
        text = "Shader: %s, %d materials" % (xiyag_file.LABEL, facts["materials"])
        if facts["kept"]:
            text += "; AKE kept (no texture for the file's): %s" % ", ".join(facts["kept"])
        outline = facts.get("outline") or {}
        if outline.get("outlined") or outline.get("without"):
            text += "; XIYAG's outline on %d meshes, none on %d" % (outline["outlined"], outline["without"])
        if outline.get("kept"):
            text += "; Animate's outline kept: %s" % ", ".join("%s (%s)" % item for item in outline["kept"])
        if facts["view"]:
            text += "; colours from XIYAG's file"
        text += _light_text(facts["light"], "XIYAG's")
        world = _WORLD_TEXT.get(facts.get("world"), "")
        return text + world.replace("NoTables'", "XIYAG's")
    if target == "JONN":
        facts = apply_jonn(scene, rig, files)
        return "Shader: Jonn, %d materials" % facts["materials"]
    if target == "XIYAG":
        package, mapping, donor = files
        # donor only when borrowed: a character's own preset keeps the 4-argument call (x_07 stands in for it)
        facts = apply_xiyag(context, rig, package, mapping, donor) if donor else apply_xiyag(context, rig, package,
                                                                                             mapping)
        filled = _fill(context, rig, donor) if donor else 0
        if getattr(rig, "ky_xiyag_skin", 0.0):
            apply_skin_tone(rig)          # the character's Skin tone on the new materials
        if donor:
            return "Shader: XIYAG, %s on %d parts" % (donor_text(rig), facts["applied"] + filled)
        return "Shader: XIYAG preset on %d parts" % facts["applied"]
    return "Shader: %s%s" % (_label(rig, "BUILT_IN"), " (%s)" % reason if reason else "")


# ---------------------------------------------------------------- Skin tone (Kyoushvi, 1 Dec 2026)
# XIYAG's skin is warmer than AKE's ("tone wajah yellowish"): every preset shares the common skin colour LUT, so
# another donor does not change it. Skin tone scales the Ruri Uber '_BaseColor' of the skin materials (uber part
# 'Face': face and body skin) through the bridge's own parameter table: +1 is paler and cooler (AKE's blue/red
# ratio on 小刻), -1 warmer. XIYAG's own values are kept, so moving the slider never compounds.
_SKIN_SHIFT = (-0.20, -0.08, 0.15)   # _BaseColor per unit of Skin tone: red, green, blue (x 1 + tone * shift)
# The skin LUT damps _BaseColor (x 0.8/0.92/1.15 moved 小刻's skin blue/red only 0.783 -> 0.818), so the tone also
# uses the uber's colour adjustment: saturation down (1 - 0.5 x tone) and a little brighter for a paler skin.
_SKIN_PARAMS = ("_BaseColor", "_EnableVFXColorAdjustment", "_ColorAdjustmentSaturation", "_ColorAdjustmentBrightness")


def _skin_values(own, tone):
    """[(name, value)] for one skin material at Skin tone `tone` from XIYAG's own values."""
    base = own["_BaseColor"]
    values = [("_BaseColor", [max(0.0, base[i] * (1.0 + tone * _SKIN_SHIFT[i])) for i in range(3)]
               + list(base[3:4] or [1.0]))]
    if tone == 0.0:
        return values + [(name, own[name]) for name in _SKIN_PARAMS[1:]]
    saturation = own["_ColorAdjustmentSaturation"] * (1.0 - (0.5 if tone > 0 else 0.3) * tone)
    return values + [("_EnableVFXColorAdjustment", 1.0), ("_ColorAdjustmentSaturation", saturation),
                     ("_ColorAdjustmentBrightness", own["_ColorAdjustmentBrightness"] * (1.0 + 0.05 * tone))]


def _cmb_core():
    """The bridge's core module (parameter table helpers), or None when the add-on is not loaded."""
    import importlib
    import sys
    for name in ("character_material_bridge_user", "character_material_bridge"):
        if name in sys.modules:      # loaded by Blender as an add-on; never imported fresh from here
            return importlib.import_module(name + ".core")
    return None


def _skin_columns(rig, core):
    """[(parameter image, column)] of the skin materials on the character's XIYAG parts."""
    found = {}
    for name in json.loads(rig.get("ky_shader_parts", "[]")):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            material = slot.material
            if material is None or core.material_uber_part(material) != "Face":
                continue
            image, column = core.mat_param_image(material), core.material_param_col(material)
            if image is not None and column:
                found[(image.name, int(column))] = (image, int(column))
    return list(found.values())


def apply_skin_tone(rig):
    """Give the character's XIYAG skin its Skin tone. Returns the skin materials changed (0 without XIYAG)."""
    core = _cmb_core()
    if core is None or rig.get(APPLIED) != "XIYAG":
        return 0
    tone = float(getattr(rig, "ky_xiyag_skin", 0.0))
    own = json.loads(rig.get(SKIN, "{}"))
    changed = 0
    for image, column in _skin_columns(rig, core):
        key = "%s|%d" % (image.name, column)
        if key not in own:
            width, height = image.size
            pixels = [0.0] * (width * height * 4)
            image.pixels.foreach_get(pixels)
            own[key] = {name: core.read_param(pixels, width, column, "Face", name) for name in _SKIN_PARAMS}
        if any(value is None for value in own[key].values()):
            continue
        core.write_params(image, column, [("Face", name, value) for name, value in _skin_values(own[key], tone)])
        changed += 1
    rig[SKIN] = json.dumps(own)
    return changed


def _skin_changed(rig, context):
    try:
        changed = apply_skin_tone(rig)
    except (RuntimeError, ValueError) as error:
        activity.log(context, activity.ERROR, "Skin tone not changed: %s" % error)
        return
    if changed and context is not None:
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()


def other_donor(rig, target, files):
    """True when XIYAG is on through a donor and the user picked another one (X-09): Apply switches it."""
    return target == "XIYAG" and bool(files) and bool(files[2]) and rig.get(DONOR) != files[2]


def _fill(context, rig, donor):
    """Give the parts the first donor had nothing for (the tail) a second donor's preset. Returns the parts done."""
    scene = context.scene
    made = set(json.loads(rig.get("ky_shader_parts", "[]")))
    left = [obj for obj in pm.character_meshes(scene, [rig]) if obj.visible_get() and obj.name not in made]
    extra = fill_donor(scene, rig, left, {donor}) if left else None
    if extra is None:
        return 0
    names = _pmx_names(left, extra[1], donor=True)
    meshes = [obj for obj in left if any(slot.material in names for slot in obj.material_slots)]
    facts = apply_xiyag(context, rig, *extra, only=meshes)
    rig[FILLED] = json.dumps({extra[2]: [base_name(obj.name) for obj in meshes]}, ensure_ascii=False)
    return facts["applied"]


def donor_text(rig):
    """"Akekuri's preset with this character's textures (Part尾 from Mifu)" for the card and the Apply message."""
    if int(rig.get(SWAPPED, 1)) > 0:    # rigs from before the count was kept: as before
        text = "%s's preset with this character's textures" % rig.get(DONOR, "?")
    else:
        text = "%s's preset with its own textures (this character's texture files were not found)" % rig.get(DONOR, "?")
    filled = json.loads(rig.get(FILLED, "{}"))
    if filled:
        text += " (%s)" % "; ".join("%s from %s" % (", ".join(parts), name) for name, parts in filled.items())
    return text


def _label(rig, value):
    if value == xiyag_file.KEY:
        return xiyag_file.LABEL
    items = CHOICES.get(str(rig.get("gacha_game", "")), [])
    return next((label for key, label, _d in items if key == value), "built-in")


# Shaders switched to right after a setup. Jonn is left out until Kyoushvi has checked it in the viewport:
# in headless test renders (EEVEE and Cycles, Blender 5.2) it comes out black, Jonn's own demo file too.
_AUTOMATIC = ("XIYAG", "NOTABLES", xiyag_file.KEY)   # NoTables (X-11): only when chosen in the scene's Endfield
                                                     # dropdown; XIYAG's file (X-25): XIYAG for a game character
APPLYING_MESSAGE = "Applying XIYAG shader, about 20 s to 1 min..."
FILE_APPLYING_MESSAGE = "Applying XIYAG's file shader, about 5 to 20 s..."   # X-25: reads the file, no CMB
DEFER_SECONDS = 0.05   # one timer tick so Blender paints the 'about 20 s' message before CMB runs (X-07, PERF-13)
_PENDING = []          # queued deferred XIYAG timer callbacks (cancelled on load_pre / unregister)


def _can_defer(context):
    """True when Blender has a live GUI window event loop that can repaint before a timer tick (X-07, PERF-13)."""
    return (not bpy.app.background
            and getattr(context, "window_manager", None) is not None
            and bool(getattr(context.window_manager, "windows", ())))


def _set_status(context, text):
    """Show or clear `text` in the active window's status bar and tag areas for redraw."""
    wm = getattr(context, "window_manager", None)
    windows = list(wm.windows) if wm is not None else []
    window = getattr(context, "window", None) or (windows[0] if windows else None)
    if window is None:
        return
    workspace = getattr(window, "workspace", None)
    if workspace is not None:
        workspace.status_text_set(text)
    screen = getattr(window, "screen", None)
    if screen is not None:
        for area in screen.areas:
            area.tag_redraw()


def cancel_pending():
    """Cancel any queued deferred XIYAG shader timers and clear the status bar."""
    pending = list(_PENDING)
    _PENDING.clear()
    for callback in pending:
        if bpy.app.timers.is_registered(callback):
            bpy.app.timers.unregister(callback)
    if pending and getattr(bpy, "context", None) is not None:
        _set_status(bpy.context, None)


def _schedule_xiyag(context, scene, rig, notice=APPLYING_MESSAGE):
    """Show the visible 'about 20 s' notice (`notice`) now and run the blocking XIYAG switch on the next timer tick."""
    scene_name, rig_name = scene.name, rig.name
    from setup_wizard.kyoushvi import character
    char_label = character.display_name(rig)
    scene.ky_shader_message = notice
    activity.log(context, activity.INFO, "%s: %s" % (char_label, notice))
    _set_status(context, notice)

    def _run_deferred():
        if _run_deferred in _PENDING:
            _PENDING.remove(_run_deferred)
        ctx = bpy.context
        live_scene = bpy.data.scenes.get(scene_name)
        live_rig = bpy.data.objects.get(rig_name)
        if live_scene is None or live_rig is None:
            _set_status(ctx, None)
            return None
        fast = pm.is_enabled(live_scene)
        limit_textures = getattr(live_scene, "ky_perf_limit_textures", False)
        try:
            if fast:
                pm.disable(live_scene)
            message = switch(ctx, live_rig)
            live_scene.ky_shader_message = message
            from setup_wizard.kyoushvi import scene_guard
            scene_guard.reapply_background(live_scene)
            activity.log(ctx, activity.SUCCESS, "%s: %s" % (char_label, message))
            print("[Animate] %s: %s" % (live_rig.name, message))
        except Exception as error:  # noqa: BLE001 - deferred after setup: logged and shown on the card
            message = "Shader switch failed, built-in shader kept: %s: %s" % (type(error).__name__, error)
            live_scene.ky_shader_message = message
            activity.log_exception(ctx, "%s: %s" % (char_label, message), error)
            print("[Animate] %s: %s" % (live_rig.name, message))
        finally:
            if fast and not pm.is_enabled(live_scene):
                pm.enable(live_scene, limit_textures)
            _set_status(ctx, None)
        return None

    _PENDING.append(_run_deferred)
    bpy.app.timers.register(_run_deferred, first_interval=DEFER_SECONDS)
    return notice


def after_setup(context, rig):
    """Called when a setup finishes: switch to the game's default shader when it is available."""
    target, _files, _reason = wanted(context.scene, rig)
    if target not in _AUTOMATIC:
        return "Shader: %s (choose another one in the Character tab)" % _label(rig, rig.get(APPLIED, "BUILT_IN"))
    try:
        return switch(context, rig)
    except Exception as error:   # optional step after a finished setup: shown on the card, never swallowed
        return "Shader switch failed, built-in shader kept: %s: %s" % (type(error).__name__, error)


def after_setup_rigs(context, scene, rigs):
    """After a setup: switch the characters it added (`rigs`) and keep the last message for the card.
    In a window, a blocking XIYAG apply (bridge or XIYAG's file, X-25) is deferred by one timer tick so Blender
    draws the 'Applying' message first (X-07, PERF-13)."""
    invalidate_cache()
    message = ""
    defer = _can_defer(context)
    deferred_any = False
    for rig in rigs:
        target, _files, _reason = wanted(scene, rig)
        notice = {"XIYAG": APPLYING_MESSAGE, xiyag_file.KEY: FILE_APPLYING_MESSAGE}.get(target)
        if defer and notice and rig.get(APPLIED, "BUILT_IN") != target:
            message = _schedule_xiyag(context, scene, rig, notice)
            deferred_any = True
        else:
            message = after_setup(context, rig)
        print("[Animate] %s: %s" % (rig.name, message))
    goo_standins.sync()        # X-13: also when no switch ran (the shader the setup built in)
    for rig in rigs:
        cast_shadow.sync(scene, rig)   # X-15
    if rigs:
        scene.ky_shader_message = message
        if not deferred_any:
            from setup_wizard.kyoushvi import scene_guard
            scene_guard.reapply_background(scene)   # SETUP-16: a shader switch can undo an Alpha shot
    return message


def after_setup_scene(context, scene):
    """After a setup: switch the newest character (the last one found) and keep the message for the card."""
    return after_setup_rigs(context, scene, pm.find_characters(scene)[-1:])


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_SwitchShader(Operator):
    bl_idname = "kyoushvi.switch_shader"
    bl_label = "Apply Shader"
    bl_description = ("Give the character the shader chosen above. Jonn and XIYAG come from your own shader "
                      "folder; switching back to the built-in shader restores the materials the setup made")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(pm.find_characters(context.scene))

    def execute(self, context):
        invalidate_cache()
        rig = pm.current_rig(context)
        try:
            message = switch(context, rig)
        except (RuntimeError, ValueError, OSError) as error:
            # B-39: the card shows this Apply's result, not a failure saved from an earlier one
            context.scene.ky_shader_message = "Shader switch failed: %s: %s" % (type(error).__name__, error)
            self.report({"ERROR"}, "Could not switch the shader: %s" % error)
            return {"CANCELLED"}
        context.scene.ky_shader_message = message
        from setup_wizard.kyoushvi import scene_guard
        redone = scene_guard.reapply_background(context.scene)   # SETUP-16: the bridge can undo an Alpha shot
        self.report({"INFO"}, message + (" (%s set again)" % redone if redone else ""))
        return {"FINISHED"}


class KYOUSHVI_OT_PickXiyagFolder(Operator):
    bl_idname = "kyoushvi.pick_xiyag_folder"
    bl_label = "Find XIYAG Presets..."
    bl_description = ("Pick the folder that holds XIYAG's 'Endfield Preset' folder (or that folder itself). Animate "
                      "remembers it for every character, also ones you load from other folders")
    bl_options = {"REGISTER"}

    directory: bpy.props.StringProperty(subtype="DIR_PATH")

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        root = os.path.normpath(bpy.path.abspath(self.directory))
        found = next((folder for folder in (root, os.path.join(root, "Endfield Preset"),
                                            os.path.join(root, "CHARACTER", "Endfield Preset"),
                                            os.path.join(root, "ENDFIELD", "CHARACTER", "Endfield Preset"))
                      if os.path.basename(folder) == "Endfield Preset" and os.path.isdir(folder)), None)
        if found is None:
            self.report({"ERROR"}, "No 'Endfield Preset' folder in %s" % root)
            return {"CANCELLED"}
        try:
            remember_folder(found)
        except OSError as error:
            self.report({"ERROR"}, "Could not remember the folder: %s" % error)
            return {"CANCELLED"}
        self.report({"INFO"}, "XIYAG presets: %s. Press Apply to use them" % found)
        return {"FINISHED"}


def card_lines(scene, rig):
    """[(icon, text)] the Character card shows under the shader choice."""
    lines = []
    if scene.ky_shader_message.startswith("Shader switch failed"):
        lines.append(("ERROR", scene.ky_shader_message))
    elif scene.ky_shader_message.startswith("Applying XIYAG shader"):
        lines.append(("INFO", scene.ky_shader_message))
        return lines
    target, _files, reason = wanted(scene, rig)
    current = rig.get(APPLIED, "BUILT_IN")
    if reason:
        lines.append(("INFO", "Using %s: %s" % (_label(rig, "BUILT_IN"), reason)))
    elif current != target and target == "JONN":
        # No nudge towards Apply (D-9): Jonn is experimental and has rendered black in every automated test.
        lines.append(("INFO", "Jonn is experimental: after Apply, check the character in the viewport"))
    elif current != target:
        lines.append(("INFO", "Press Apply to switch this character"))
    elif other_donor(rig, target, _files):
        lines.append(("INFO", "Press Apply to use %s's look" % _files[2]))
    elif current == "XIYAG" and rig.get(DONOR):
        lines.append(("INFO", "No XIYAG preset of its own: " + donor_text(rig)))
    return lines


def draw(layout, context, rig):
    game = str(rig.get("gacha_game", ""))
    if game not in CHOICES:
        return
    scene = context.scene
    layout.label(text="Shader of this character")  # Setup options has the shader used at setup
    row = layout.row(align=True)
    row.prop(scene, "ky_shader_wuwa" if game == WUWA else "ky_shader_endfield", text="")
    row.operator(KYOUSHVI_OT_SwitchShader.bl_idname, text="Apply", icon="MATERIAL")
    if game == ENDFIELD and choice(scene, game) == "XIYAG" and hasattr(rig, "ky_xiyag_donor"):
        target, files, _reason = wanted(scene, rig)
        if target == "XIYAG" and files and len(files) > 2 and files[2]:   # X-25: XIYAG's file has a path
            layout.prop(rig, "ky_xiyag_donor")
    lines = card_lines(scene, rig)
    for icon, text in lines:
        activity.draw_wrapped(layout, context, icon, text)
    if any(text.endswith("no XIYAG preset for this character") for _icon, text in lines):
        layout.operator(KYOUSHVI_OT_PickXiyagFolder.bl_idname, icon="FILE_FOLDER")
    draw_notables(layout, scene, rig, lines)


def draw_notables(layout, scene, rig, lines):
    """NoTables' Dirt slider once it is on, or the file picker when its file was not found (X-11)."""
    if rig.get(APPLIED) == notables.KEY and choice(scene, ENDFIELD) == notables.KEY and             hasattr(rig, "ky_notables_dirt"):
        layout.prop(rig, "ky_notables_dirt", slider=True)
        _draw_cast(layout, rig)
    if rig.get(APPLIED) == xiyag_file.KEY and choice(scene, ENDFIELD) == "XIYAG":
        _draw_cast(layout, rig)          # X-25: XIYAG's file reads the cast shadows as NoTables does
    if any(text.endswith(notables.NOT_FOUND) for _icon, text in lines):
        layout.operator(notables.KYOUSHVI_OT_PickNotablesFile.bl_idname, icon="FILE_FOLDER")
    if any(text.endswith(xiyag_file.NOT_FOUND) for _icon, text in lines):
        layout.operator(xiyag_file.KYOUSHVI_OT_PickXiyagFile.bl_idname, icon="FILE_FOLDER")


def _draw_cast(layout, rig):
    if hasattr(rig, cast_shadow.PROP):
        layout.prop(rig, cast_shadow.PROP)
        if getattr(rig, cast_shadow.PROP) and not cast_shadow.has_sun(rig):
            layout.label(text="Cast shadows: this character has no Light empty", icon="INFO")


@persistent
def _on_load_pre(*_args):
    cancel_pending()


@persistent
def _on_load_post(*_args):
    invalidate_cache()


_CLASSES = (KYOUSHVI_OT_SwitchShader, KYOUSHVI_OT_PickXiyagFolder) + notables.CLASSES + xiyag_file.CLASSES
_HANDLERS = (("load_pre", _on_load_pre), ("load_post", _on_load_post))


def register():
    bpy.types.Scene.ky_shader_wuwa = bpy.props.EnumProperty(
        name="WuWa Shader", default="BUILT_IN", items=CHOICES[WUWA],
        description="Shader for Wuthering Waves characters. Gustling Waters is built in. Jonn is experimental and "
                    "only switched to when you press Apply")
    bpy.types.Scene.ky_shader_endfield = bpy.props.EnumProperty(
        name="Endfield Shader", default="XIYAG", items=CHOICES[ENDFIELD],
        description="Shader for Arknights: Endfield characters. XIYAG is used when this character has a preset "
                    "and the Character Material Bridge add-on is enabled. NoTables needs its .blend file")
    bpy.types.Scene.ky_shader_message = bpy.props.StringProperty(default="")
    bpy.types.Object.ky_xiyag_skin = bpy.props.FloatProperty(
        name="Skin tone", default=0.0, min=-1.0, max=1.0, update=_skin_changed,
        description="XIYAG skin colour of this character. 0 is XIYAG's own; towards 1 paler and cooler (like the AKE "
                    "shader), towards -1 warmer. Changes the face and body skin only")
    bpy.types.Object.ky_xiyag_donor = bpy.props.EnumProperty(
        name="Look from", items=_donor_items,
        description="This character has no XIYAG preset of its own: whose preset gives it the XIYAG look (with its own "
                    "textures). Press Apply after changing it")
    notables.register_props()
    cast_shadow.register_props()
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler not in handlers:
            handlers.append(handler)


def unregister():
    cancel_pending()
    invalidate_cache()
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler in handlers:
            handlers.remove(handler)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in ("ky_shader_wuwa", "ky_shader_endfield", "ky_shader_message"):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    if hasattr(bpy.types.Object, "ky_xiyag_donor"):
        del bpy.types.Object.ky_xiyag_donor
    if hasattr(bpy.types.Object, "ky_xiyag_skin"):
        del bpy.types.Object.ky_xiyag_skin
    notables.unregister_props()
    cast_shadow.unregister_props()
