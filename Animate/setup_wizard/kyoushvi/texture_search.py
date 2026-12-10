# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Find a character's files that a game rip left in other folders.

The NTE rip spreads one character over several outfit folders: the default outfit's folder
lacks the face texture (it sits in the swimsuit folder), some material JSON files (in
other outfits) and the ramp (under Prop/). Upstream only looks in the folder the user picked.

prepare() works out which files the character needs but its folder lacks, and where they
are. Nothing is copied or moved: the found paths are handed to the existing texture scans
through small hooks, and every borrowed file is recorded for the Setup Report.

Search order: the character's other folders (sibling outfits first), then the rip's shared
Texture/CoreMaterials. Shader images (matcaps) may also come from other characters, via
resolve_missing_images(). Spec: docs/kyoushvi/specs/F0.3.md.

Borrowing by the exact file name is safe (the game uses that very file for this character). A texture of another
outfit under another name is not: outfit meshes rarely share their UV layout, so that is only ever the user's choice
(texture_fix's Borrow, with a preview), never automatic.

Q-20 pre-flight (docs/kyoushvi/specs/Q-20.md, finding SETUP-01): outfit_check() reads the material names straight
from the model file (.uemodel, binary .fbx) and says, before any setup, which parts would come out without their
base colour; preflight() adds the character's other outfits that have every part. stop_for_preflight() is the
Blender side: Set Up Character stops once for an NTE outfit with such parts and offers the complete outfits.
Everything above stop_for_preflight is plain Python (no `bpy`).
"""
import json
import os
import re
import struct
import tempfile

IMAGE_EXTENSIONS = (".png", ".tga", ".dds", ".jpg", ".jpeg", ".webp", ".hdr")
_SHARED_FOLDER = os.path.join("Texture", "CoreMaterials")
_LEVELS_UP_TO_RIP_ROOT = 4
_MAX_SIBLING_FOLDERS = 40
_MAX_FILES_PER_INDEX = 20000

_prepared = {}  # normalized character folder -> state


def _key(folder):
    return os.path.normcase(os.path.abspath(folder))


def _stem(filename):
    return os.path.splitext(filename)[0].casefold()


def _clean_material_name(name):
    """'MI_eyelash.001' -> 'mi_eyelash' (Blender's duplicate suffix removed)."""
    return re.sub(r"\.\d{3}$", "", name.strip()).casefold()


# The first bytes every file of a format starts with (S1-11, ENG-V3). TGA has no signature: only its 18-byte
# header is required. A file that exists but fails this check decodes to a 0 x 0 image in Blender: pink.
_SIGNATURES = {
    ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",), ".dds": (b"DDS ",),
    ".bmp": (b"BM",), ".tif": (b"II*\x00", b"MM\x00*"), ".tiff": (b"II*\x00", b"MM\x00*"),
    ".exr": (b"\x76\x2f\x31\x01",), ".hdr": (b"#?",),
}
_MIN_BYTES = {".tga": 18}


def unreadable_reason(path):
    """'' when the texture file at `path` can be read as far as its header tells, else why not.

    A missing file is not this function's business (the caller reports it as missing): it returns ''.
    """
    try:
        size = os.path.getsize(path)
    except OSError:
        return ""
    if size == 0:
        return "the file is empty (0 bytes)"
    extension = os.path.splitext(path)[1].lower()
    if size < _MIN_BYTES.get(extension, 1):
        return "the file is too short for a %s image (%d bytes)" % (extension[1:].upper(), size)
    if extension == ".webp":
        head = _head(path, 12)
        if head is None:
            return "the file cannot be opened"
        return "" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else "the file is not a WEBP image"
    signatures = _SIGNATURES.get(extension)
    if not signatures:
        return ""
    head = _head(path, max(len(s) for s in signatures))
    if head is None:
        return "the file cannot be opened"
    if not any(head.startswith(signature) for signature in signatures):
        return "the file is not a %s image (damaged or renamed)" % extension[1:].upper()
    return ""


def _head(path, count):
    try:
        with open(path, "rb") as handle:
            return handle.read(count)
    except OSError:
        return None


def _walk(folder, skip=None):
    """Yield file paths under `folder`, shallow folders first, in a stable order."""
    skip = _key(skip) if skip else None
    pending = [folder]
    seen = 0
    while pending:
        current = pending.pop(0)
        try:
            entries = sorted(os.scandir(current), key=lambda entry: entry.name.casefold())
        except OSError:
            continue  # unreadable folder: nothing to borrow from it
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if skip is None or _key(entry.path) != skip:
                    pending.append(entry.path)
            else:
                seen += 1
                if seen > _MAX_FILES_PER_INDEX:
                    return
                yield entry.path


def _index(folder, skip=None):
    """Return ({image stem: path}, {image file name: path}, {json stem: path}); first hit wins."""
    by_stem, by_name, jsons = {}, {}, {}
    if folder and os.path.isdir(folder):
        for path in _walk(folder, skip):
            name = os.path.basename(path)
            extension = os.path.splitext(name)[1].lower()
            if extension in IMAGE_EXTENSIONS:
                by_stem.setdefault(_stem(name), path)
                by_name.setdefault(name.casefold(), path)
            elif extension == ".json":
                jsons.setdefault(_stem(name), path)
    return by_stem, by_name, jsons


def _texture_names(json_path):
    """Texture asset names a UE material JSON refers to, e.g. 'T_face_d'."""
    try:
        with open(json_path, encoding="utf-8") as handle:
            textures = json.load(handle).get("Textures", {})
    except (OSError, ValueError, AttributeError):
        return []  # unreadable material file: upstream's parser reports it
    if not isinstance(textures, dict):
        return []
    return [value.rsplit("/", 1)[-1].split(".")[0].strip()
            for value in textures.values() if isinstance(value, str)]


def _character_parent(folder):
    """The folder holding this character's outfits, or None when `folder` stands alone."""
    parent = os.path.dirname(folder)
    name = os.path.basename(folder).casefold()
    try:
        siblings = [entry.name.casefold() for entry in os.scandir(parent)
                    if entry.is_dir() and _key(entry.path) != _key(folder)]
    except OSError:
        return None
    # "Nanally/Nanally" next to "Nanally swimsuit": the siblings start with the chosen folder's name.
    # "Mint/Mint swimsuit" next to "Mint", "Mint fashion 1" (B-13): the chosen folder and a sibling both
    # start with the name of the character folder that holds them.
    character = os.path.basename(parent).casefold()
    looks_like_outfits = (any(sibling.startswith(name) for sibling in siblings)
                          or (bool(character) and name.startswith(character)
                              and any(sibling.startswith(character) for sibling in siblings)))
    return parent if looks_like_outfits and len(siblings) <= _MAX_SIBLING_FOLDERS else None


def _rip_root(folder):
    current = folder
    for _ in range(_LEVELS_UP_TO_RIP_ROOT):
        current = os.path.dirname(current)
        if os.path.isdir(os.path.join(current, _SHARED_FOLDER)):
            return current
    return None


def _origin(path, base):
    return os.path.relpath(os.path.dirname(path), base).replace("\\", "/")


def _borrow(state, path, base, kind):
    name = os.path.basename(path)
    if kind == "texture":
        state["images"][name] = path
    else:
        state["jsons"].append(path)
    state["records"].append({"name": name, "from": _origin(path, base), "kind": kind})


# B-16: a material whose JSON the rip lacks keeps the NTE shader's sample textures (another
# character's face). When its textures are there under the usual names (MI_x -> T_x_d, T_x_m,
# T_x_n, T_x_id), a stand-in JSON is written to the temp folder, never into the rip.
_MADE_FOLDER = os.path.join(tempfile.gettempdir(), "animate_made_materials")
_MADE_SLOTS = (("BaseColor", "_d"), ("LightMap", "_m"), ("NormalMap", "_n"), ("ID_Tex", "_id"))
_MADE_ORIGIN = "texture file names in the character's folders"


def _make_material(state, material, own_stems):
    """Write a stand-in material JSON from texture names. Returns its path, or None."""
    clean = material.casefold()
    if not clean.startswith("mi_"):
        return None
    base = "t_" + clean[3:]
    found = {}
    for slot, suffix in _MADE_SLOTS:
        stem = base + suffix
        if stem in own_stems:
            found[slot] = os.path.splitext(os.path.basename(own_stems[stem]))[0]
            continue
        for stems, _names, _base in state["sources"]:
            if stem in stems:
                found[slot] = os.path.splitext(os.path.basename(stems[stem]))[0]
                break
    if "BaseColor" not in found:
        return None  # without a colour texture a stand-in would not help; the report warns instead
    try:
        os.makedirs(_MADE_FOLDER, exist_ok=True)
        path = os.path.join(_MADE_FOLDER, material + ".json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"Textures": {slot: "/Game/Animate/%s.%s" % (name, name) for slot, name in found.items()},
                       "Animate": "made from texture file names"}, handle, indent=1)
    except OSError:
        return None  # the material then stays on the "without data" list the report shows
    state["jsons"].append(path)
    state["records"].append({"name": material, "from": _MADE_ORIGIN, "kind": "made"})
    return path


def prepare(character_dir, material_names):
    """Work out what `character_dir` lacks and where it can be borrowed from.

    Safe to call again for the same folder. Returns
    {"missing_textures": [...], "missing_materials": [...], "borrowed": [...]}.
    """
    key = _key(character_dir)
    if key in _prepared:
        return _prepared[key]["result"]
    state = _analyse(character_dir, material_names)
    _prepared[key] = state
    return state["result"]


def _analyse(character_dir, material_names, indexes=None):
    """prepare()'s work without keeping it: the state of one folder. `indexes` caches _index() results across
    calls (the pre-flight checks every outfit of a character, which share their parent and shared folders)."""
    indexes = {} if indexes is None else indexes

    def index(where, skip=None):
        key = (_key(where) if where else "", _key(skip) if skip else "")
        if key not in indexes:
            indexes[key] = _index(where, skip)
        return indexes[key]

    folder = os.path.abspath(character_dir)
    own_stems, own_names, own_jsons = index(folder)
    parent = _character_parent(folder)
    rip_root = _rip_root(folder)
    sibling_stems, sibling_names, sibling_jsons = index(parent, skip=folder) if parent else ({}, {}, {})
    shared_root = os.path.join(rip_root, _SHARED_FOLDER) if rip_root else None
    shared_stems, shared_names, _ = index(shared_root)

    state = {
        "folder": folder, "parent": parent, "rip_root": rip_root, "images": {}, "jsons": [],
        "records": [], "own_names": own_names, "own_stems": own_stems,
        "sources": [(sibling_stems, sibling_names, parent), (shared_stems, shared_names, rip_root)],
        "everyone": None,
    }

    originals = {_clean_material_name(name): re.sub(r"\.\d{3}$", "", name.strip()) for name in material_names}
    missing_materials = []
    json_paths = list(own_jsons.values())
    for material in sorted(originals):
        if material in own_jsons:
            continue
        if material in sibling_jsons:
            _borrow(state, sibling_jsons[material], parent, "material")
            json_paths.append(sibling_jsons[material])
            continue
        made = _make_material(state, originals[material], own_stems)
        if made:
            json_paths.append(made)
        else:
            missing_materials.append(material)

    missing_textures = {}
    for json_path in json_paths:
        for texture in _texture_names(json_path):
            stem = texture.casefold()
            if stem in own_stems or any(_stem(name) == stem for name in state["images"]):
                continue
            for stems, _names, base in state["sources"]:
                if stem in stems:
                    _borrow(state, stems[stem], base, "texture")
                    break
            else:
                missing_textures[stem] = texture

    state["result"] = {
        "missing_textures": sorted(missing_textures.values()),
        "missing_materials": sorted(originals[name] for name in missing_materials),
        "borrowed": state["records"],
    }
    state["json_paths"] = json_paths
    state["originals"] = originals
    return state


def resolve_missing_images(character_dir, filenames):
    """Find image files by exact name for images that are still missing (shader matcaps etc.).

    Looks in the character's other folders, the shared folder, then every character of the
    rip. Returns {file name: path} for the ones found; they also become borrowed images.
    """
    key = _key(character_dir)
    if key not in _prepared:
        prepare(character_dir, [])
    state = _prepared[key]
    found = {}
    for filename in filenames:
        name = re.sub(r"\.\d{3}$", "", os.path.basename(filename.strip()))
        lookup = name.casefold()
        if not name or lookup in state["own_names"]:
            continue
        if name in state["images"]:
            found[name] = state["images"][name]
            continue
        sources = list(state["sources"])
        if state["parent"]:
            if state["everyone"] is None:
                everyone = os.path.dirname(state["parent"])
                state["everyone"] = (_index(everyone, skip=state["folder"]), everyone)
            (_stems, names, _jsons), everyone = state["everyone"]
            sources.append((None, names, everyone))
        for _stems, names, base in sources:
            if lookup in names:
                _borrow(state, names[lookup], base, "texture")
                found[name] = names[lookup]
                break
    return found


def borrowed_images(character_dir):
    """{file name: full path} of images borrowed for a prepared folder ({} otherwise)."""
    state = _prepared.get(_key(character_dir)) if character_dir else None
    return dict(state["images"]) if state else {}


def borrowed_json_files(character_dir):
    state = _prepared.get(_key(character_dir)) if character_dir else None
    return list(state["jsons"]) if state else []


def prepared_folders():
    """Character folders prepared in this session, oldest first."""
    return [state["folder"] for state in _prepared.values()]


def materials_without_data():
    """Character materials (MI_...) with neither a JSON file nor textures to make one from."""
    names = set()
    for state in _prepared.values():
        names.update(name for name in state["result"]["missing_materials"] if name.casefold().startswith("mi_"))
    return sorted(names)


def records():
    """Every borrowed file of this session, for the Setup Report."""
    return [record for state in _prepared.values() for record in state["records"]]


# ---------------------------------------------------------------- Q-20 pre-flight (plain Python)
_MODEL_EXTENSIONS = (".uemodel", ".fbx")
_MAX_MODEL_BYTES = 400 * 1024 * 1024
_BASE_COLOUR_KEYS = ("basecolor", "pm_diffuse", "maintex", "diffuse")
# Part words in material names (NTE: MI_player_010_female_hair_a) -> what the user calls that part.
_PART_WORDS = (("eyelash", "eyelashes"), ("jiemao", "eyelashes"), ("gaoguang", "eye highlight"),
               ("eye", "eyes"), ("face", "face"), ("hair", "hair"), ("toufa", "hair"), ("bang", "hair"),
               ("cloth", "clothes"), ("swimsuit", "clothes"), ("fashion", "clothes"), ("nighty", "clothes"),
               ("dress", "clothes"), ("skirt", "clothes"), ("coat", "clothes"), ("body", "body"), ("skin", "body"))
BODY_AND_HAIR = ("hair", "clothes", "body", "outfit")


def part_name(material):
    """What the user calls a material's part: 'MI_player_010_female_hair_a' -> 'hair'; 'outfit' when unsure."""
    clean = _clean_material_name(material)
    return next((part for word, part in _PART_WORDS if word in clean), "outfit")


def short_name(material):
    """'MI_player_010_female_cloth_a.001' -> 'female_cloth_a' (what the report and the panel show)."""
    clean = re.sub(r"\.\d{3}$", "", material.strip())
    clean = re.sub(r"^MI_", "", clean, flags=re.IGNORECASE)
    return re.sub(r"^(player_)?\d{3}_", "", clean, flags=re.IGNORECASE)


def model_file(folder):
    """The character model in `folder` (not its subfolders), or ''."""
    try:
        names = sorted(entry.name for entry in os.scandir(folder) if entry.is_file())
    except OSError:
        return ""
    return next((os.path.join(folder, name) for name in names if name.lower().endswith(_MODEL_EXTENSIONS)), "")


def model_materials(path):
    """Material names stored in a model file, read without importing it: a .uemodel keeps them as length-prefixed
    strings, a binary .fbx as 'name\\0\\1Material', an ASCII .fbx as "Material::name". [] when none are found."""
    try:
        if os.path.getsize(path) > _MAX_MODEL_BYTES:
            return []
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return []
    names = set()
    if path.lower().endswith(".uemodel"):
        for match in re.finditer(rb"MI_", data):
            start = match.start()
            if start < 4:
                continue
            length = struct.unpack("<i", data[start - 4:start])[0]
            if 3 < length < 256:
                name = data[start:start + length]
                if re.fullmatch(rb"[ -~]+", name):
                    names.add(name.decode("ascii"))
    else:
        for match in re.finditer(rb"([ -~]{1,255})\x00\x01Material", data):
            names.add(match.group(1).decode("ascii"))
        for match in re.finditer(rb'"Material::([ -~]{1,255}?)"', data):
            names.add(match.group(1).decode("ascii"))
    return sorted(names)


def _base_colour_stem(json_path):
    """The base colour texture a material JSON names ('t_player_010_nanally_02_d'), '' when it names none."""
    try:
        with open(json_path, encoding="utf-8") as handle:
            textures = json.load(handle).get("Textures", {})
    except (OSError, ValueError, AttributeError):
        return ""
    if not isinstance(textures, dict):
        return ""
    for key, value in textures.items():
        if str(key).casefold() in _BASE_COLOUR_KEYS and isinstance(value, str) and value:
            return value.rsplit("/", 1)[-1].split(".")[0].strip().casefold()
    return ""


def _rip_stems(state, indexes):
    """{image stem: path} of every character of the rip (the late lookup's index), built once per check."""
    parent = state.get("parent")
    everyone = os.path.dirname(parent) if parent else ""
    if not everyone:
        return {}
    key = ("everyone", _key(everyone))
    if key not in indexes:
        indexes[key] = _index(everyone)
    return indexes[key][0]


def wanted_base_colours(character_dir, material_names):
    """{material name: the base colour texture stem its material file names ('t_player_010_nanally_hair_02_d')}
    for the materials of `character_dir` that have a material file naming one. Nothing is kept: the session's
    borrow records (prepare) stay as the setup left them."""
    if not character_dir or not os.path.isdir(character_dir) or not material_names:
        return {}
    state = _analyse(character_dir, material_names)
    jsons = {_stem(os.path.basename(path)): path for path in state["json_paths"]}
    found = {}
    for name in material_names:
        path = jsons.get(_clean_material_name(name))
        stem = _base_colour_stem(path) if path else ""
        if stem:
            found[name] = stem
    return found


def rip_index(character_dir, indexes=None):
    """[(source label, {image stem: path})] the whole rip offers a character folder, nearest first: the folder,
    the character's other outfits, the rip's shared folder, then every other character of the rip (Repair Look's
    exact-name search, the same reach as resolve_missing_images)."""
    indexes = {} if indexes is None else indexes

    def index(where, skip=None):
        key = (_key(where) if where else "", _key(skip) if skip else "")
        if key not in indexes:
            indexes[key] = _index(where, skip)
        return indexes[key][0]

    folder = os.path.abspath(character_dir)
    parent = _character_parent(folder)
    rip_root = _rip_root(folder)
    sources = [("this folder", index(folder))]
    if parent:
        sources.append(("the character's other outfits", index(parent, skip=folder)))
    if rip_root:
        sources.append(("the rip's shared textures", index(os.path.join(rip_root, _SHARED_FOLDER))))
    if parent:
        sources.append(("other characters of the rip", index(os.path.dirname(parent), skip=parent)))
    return sources


def find_in_rip(character_dir, stems, indexes=None):
    """(path, source label) of the first image named like one of `stems` (no extension, any case) anywhere the
    rip offers this folder, or ("", "")."""
    wanted = [stem.casefold() for stem in stems if stem]
    for label, stems_index in rip_index(character_dir, indexes):
        for stem in wanted:
            path = stems_index.get(stem)
            if path and not unreadable_reason(path):
                return path, label
    return "", ""


_COLOUR_SUFFIX = re.compile(r"_(d|diffuse|basecolor|albedo)(_?\d+)?$", re.IGNORECASE)


def colour_candidates(character_dir, material, used=()):
    """Base colour textures (the `_d` files) a part could borrow, best first: [(path, why)]. The outfit's own
    colour textures no material uses yet, then the character's other outfits' colour textures for the same part
    (hair for hair). They are only ever offered (Borrow, with a preview): another outfit's mesh rarely shares
    the UV layout, so none is applied on its own."""
    folder = os.path.abspath(character_dir)
    used = {os.path.normcase(os.path.abspath(path)) for path in used}
    part = part_name(material)
    found, seen = [], set()

    def offer(path, why):
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen and key not in used and not unreadable_reason(path):
            seen.add(key)
            found.append((path, why))

    own, _names, _jsons = _index(folder)
    for stem, path in sorted(own.items()):
        if _COLOUR_SUFFIX.search(stem) and part_name(stem) in (part, "outfit"):
            offer(path, "a colour texture of this outfit that no part uses")
    parent = _character_parent(folder)
    if parent:
        siblings, _names, _jsons = _index(parent, skip=folder)
        for stem, path in sorted(siblings.items()):
            if _COLOUR_SUFFIX.search(stem) and part_name(stem) == part and part != "outfit":
                offer(path, "the %s colour of %s" % (part, os.path.basename(os.path.dirname(path))))
    return found


def outfit_check(folder, indexes=None):
    """Which parts of the outfit in `folder` would come out without their base colour, read before any setup.

    Returns None when the folder holds no model whose materials can be read; else {"folder", "model", "parts":
    [{"material", "part", "why"}], "materials": n}. A part has no base colour when the rip has no material file
    for it and no texture named like it, or when its material file names a base colour texture that is nowhere
    in the rip (not in the folder, the character's other outfits, the shared folder or any other character)."""
    indexes = {} if indexes is None else indexes
    folder = os.path.abspath(folder)
    model = model_file(folder)
    materials = [name for name in model_materials(model) if name.casefold().startswith("mi_")] if model else []
    if not materials:
        return None
    state = _analyse(folder, materials, indexes)
    jsons = {_stem(os.path.basename(path)): path for path in state["json_paths"]}
    borrowed = {_stem(name) for name in state["images"]}
    rip = None
    parts = []
    for material in sorted(state["originals"]):
        name = state["originals"][material]
        if name in state["result"]["missing_materials"]:
            parts.append({"material": name, "part": part_name(name),
                          "why": "no material file and no texture named like it in the rip"})
            continue
        stem = _base_colour_stem(jsons[material]) if material in jsons else ""
        if not stem or stem in state["own_stems"] or stem in borrowed:
            continue
        rip = _rip_stems(state, indexes) if rip is None else rip
        if stem not in rip:
            parts.append({"material": name, "part": part_name(name),
                          "why": "its colour texture %s is not in the rip" % stem})
    return {"folder": folder, "model": model, "parts": parts, "materials": len(materials)}


def _outfit_folders(folder):
    """The character's other outfit folders that hold a model (Prop/ and Weapon/ hold none)."""
    parent = _character_parent(os.path.abspath(folder))
    if not parent:
        return []
    try:
        entries = sorted((entry.path for entry in os.scandir(parent) if entry.is_dir()), key=str.casefold)
    except OSError:
        return []
    return [path for path in entries if _key(path) != _key(folder) and model_file(path)]


def preflight(folder):
    """The pre-flight of a character folder: {"check": outfit_check(folder) or None, "complete": [folders of the
    character's other outfits without a broken part], "others": [(folder, broken part count)]}."""
    indexes = {}
    check = outfit_check(folder, indexes)
    if check is None or not check["parts"]:
        return {"check": check, "complete": [], "others": []}
    others = []
    for other in _outfit_folders(folder):
        result = outfit_check(other, indexes)
        if result is not None:
            others.append((other, len(result["parts"])))
    return {"check": check, "complete": [path for path, count in others if count == 0],
            "others": sorted(others, key=lambda item: (item[1], item[0].casefold()))}


def broken_text(parts):
    """'clothes (female_cloth_a, female_cloth_b), hair (female_hair_a)' for the user."""
    kinds = {}
    for part in parts:
        kinds.setdefault(part["part"], []).append(short_name(part["material"]))
    return ", ".join("%s (%s)" % (kind, ", ".join(names)) for kind, names in kinds.items())


# ---------------------------------------------------------------- Q-20 pre-flight in Blender
PREFLIGHT_KEY = "ky_preflight"     # scene ID property: the launch waiting for the outfit choice
ACCEPTED_KEY = "ky_preflight_ok"   # scene ID property: {folder key: 1} outfits the user chose to set up anyway
_PREFLIGHT_GAMES = ("NEVERNESS_TO_EVERNESS",)   # rips with one folder per outfit and material files per part


def preflight_waiting(scene):
    raw = scene.get(PREFLIGHT_KEY) if scene is not None else None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def clear_preflight(scene):
    if PREFLIGHT_KEY in scene:
        del scene[PREFLIGHT_KEY]


def _accepted_outfits(scene):
    """{folder key: 1} stored as JSON (IDProperty keys cap at 63 chars; Windows paths are longer)."""
    raw = scene.get(ACCEPTED_KEY) if scene is not None else None
    if not raw:
        return {}
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
        return {str(k): int(v) for k, v in data.items()} if isinstance(data, dict) else {}
    return {str(k): int(v) for k, v in raw.items()}


def accept_outfit(scene, folder):
    accepted = _accepted_outfits(scene)
    accepted[_key(folder)] = 1
    scene[ACCEPTED_KEY] = json.dumps(accepted)


def stop_for_preflight(context, operator, path, game):
    """Set Up Character's pre-flight (hooks.before_launch): True when the launch stops so the user can choose a
    complete outfit first. Only for an NTE outfit folder (or a model in one) with parts that would come out without
    their base colour, once per folder: 'Set up this outfit anyway' is remembered."""
    scene = context.scene
    if str(game).upper() not in _PREFLIGHT_GAMES or not path:
        return False
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if not os.path.isdir(folder) or path.lower().endswith((".zip", ".7z")):
        return False
    if _key(folder) in _accepted_outfits(scene):
        return False
    found = preflight(folder)
    check = found["check"]
    if check is None or not any(part["part"] in BODY_AND_HAIR for part in check["parts"]):
        return False
    scene[PREFLIGHT_KEY] = json.dumps({"path": path, "folder": folder, "parts": check["parts"],
                                       "complete": found["complete"], "others": found["others"][:6]})
    outfit = os.path.basename(folder)
    if operator is not None:
        operator.report({"WARNING"}, "%s has no textures for: %s. Choose a complete outfit or set this one up "
                        "anyway, in the box under Set Up Character" % (outfit, broken_text(check["parts"])))
    from setup_wizard.kyoushvi import activity
    activity.log(context, activity.WARNING, "%s has no textures for %s; the setup waits for your choice"
                 % (outfit, broken_text(check["parts"])))
    import bpy
    if not bpy.app.background:
        bpy.app.timers.register(_open_outfit_choice, first_interval=0.05)
    return True


def _open_outfit_choice():
    import bpy
    window_manager = bpy.context.window_manager
    window = window_manager.windows[0] if window_manager and len(window_manager.windows) else None
    if window is None:
        return None
    area = next((area for area in window.screen.areas if area.type == "VIEW_3D"), None)
    override = {"window": window, "area": area} if area is not None else {"window": window}
    with bpy.context.temp_override(**override):
        if preflight_waiting(bpy.context.scene):
            bpy.ops.kyoushvi.choose_outfit("INVOKE_DEFAULT")
    return None
