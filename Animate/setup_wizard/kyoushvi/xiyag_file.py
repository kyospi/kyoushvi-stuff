# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""XIYAG's Goo shader file for game (FBX) Endfield characters (X-25, Kyoushvi 8 Dec 2026: path "1").
Shader and render project by 新杨XIYAG (credit given as the file's readme asks).

The "XIYAG Preset" choice reaches PMX models through the Character Material Bridge add-on. A game character set up
from FBX gets XIYAG's own Goo Engine render project instead (Kyoushvi's copy: '萤石_GooBlender4.2+_角色渲染工程2.0_
By 新杨XIYAG.blend'): the AKE groups with XIYAG's work per material (hue/sat on the colour, small Mip copies of the
textures, rain, the eye-white shadow group). Mirroring only the values (NoTables' way) left those out: character
difference against Goo 11.6, the file's own materials 5.4 (Fluorite, 8 Dec 2026).

The file carries no licence for redistribution, so nothing of it is in the repository: at Apply the materials the
character needs are appended from the user's own copy, copied per character material ('XY <name>') and given the
character's own textures. The scene gets the file's colour management, world and light direction (NoTables'
helpers, X-21/X-23). Spec: docs/kyoushvi/specs/X-25.md.
"""
import glob
import json
import os
import re

import bpy

from setup_wizard.kyoushvi import cast_shadow
from setup_wizard.kyoushvi import notables_shader as notables
from setup_wizard.kyoushvi import xiyag_outline
from setup_wizard.kyoushvi.activity import Operator

KEY = "XIYAG_FILE"
LABEL = "XIYAG (Goo file)"
PREFIX = "XY "                      # the character's copies of the file's materials
TAG = "ky_xiyag_file"               # on what Apply appended or made: the file's key
NO_SHADOW = "ky_xiyag_no_shadow"    # on a 'shadowless' mesh Apply stopped from casting a shadow
HIDDEN = "ky_xiyag_hidden"          # on a mesh Apply hid as the file hides its own: [hide_render, hide_viewport] before
NOT_FOUND = "XIYAG's Goo shader file was not found"
MAIN_GROUP = "Arknights: Endfield_PBRToonBase"
_FILES = ("萤石*.blend", "*XIYAG*.blend")   # the file as XIYAG shares it, or renamed
_REMEMBERED = "xiyag_shader_file.json"
_VIEW_KEY = "ky_xiyag_view"         # scene: {"before": colour management before the first Apply, "set": what it set}
_SHADOWLESS = "shadowless"          # game meshes that cast no shadow in Goo (Fluorite's hood on the face)
_SCALED = re.compile(r"_scaled_[0-9.]+")
_EXTENSION = re.compile(r"\.(png|tga|dds|jpe?g|bmp|exr|tiff?)$", re.IGNORECASE)
_APPENDED = ("materials", "node_groups", "images")
_ORIGIN = "ky_xiyag_name"           # on an appended group or image: its name in the file (its ID name)
_LOOKS_CACHE = {}                   # (path, mtime) -> looks_like_xiyag's answer
_FIND_CACHE = {}                    # (character path, preference folder) -> find's answer ("" for none)


def _key(path):
    return os.path.normcase(os.path.normpath(path))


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
        print("[Animate] XIYAG shader file not read: %s" % error)
        return None
    return path if isinstance(path, str) and os.path.isfile(path) else None


def remember_file(path):
    from setup_wizard.kyoushvi import paths
    target = _remembered_path()
    paths.ensure_dir(os.path.dirname(target))
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(os.path.normpath(path), handle, ensure_ascii=False)


def looks_like_xiyag(path):
    """True when the .blend has AKE's main group and a character material, and is not NoTables' file."""
    key = (_key(path), os.path.getmtime(path))
    if key not in _LOOKS_CACHE:
        with bpy.data.libraries.load(path, link=True) as (source, _target):
            groups, materials = set(source.node_groups), list(source.materials)
        _LOOKS_CACHE[key] = (MAIN_GROUP in groups and notables.RIM_GROUP not in groups
                             and any(notables._NAMED.match(m) for m in materials))
    return _LOOKS_CACHE[key]


def _first(folders):
    for folder in folders:
        found = sorted({f for pattern in _FILES for f in glob.glob(os.path.join(glob.escape(folder), pattern))})
        for path in reversed(found):   # the newest by name first, as NoTables
            try:
                if looks_like_xiyag(path):
                    return path
            except OSError as error:   # unreadable: the next one
                print("[Animate] XIYAG shader file %s not read: %s" % (path, error))
    return None


def find(scene):
    """XIYAG's Goo file: in the shader folders, else the file picked before, else the user's Downloads folder or a
    folder in it named as the file (it comes in a folder of its own). Kept until clear_caches (load, setup, Apply,
    the picker): the card asks on every redraw."""
    from setup_wizard.kyoushvi import shader_choice
    key = (bpy.path.abspath(getattr(scene, "ky_character_path", "") or ""), shader_choice._preference_folder())
    found = _FIND_CACHE.get(key)
    if found is None or (found and not os.path.isfile(found)):   # "" (none) too stays until clear_caches
        if len(_FIND_CACHE) >= 64:
            _FIND_CACHE.clear()
        found = _FIND_CACHE[key] = _find(scene) or ""
    return found or None


def _find(scene):
    from setup_wizard.kyoushvi import shader_choice
    roots = shader_choice.search_roots(scene)
    found = _first([folder for root in roots
                    for folder in (root, os.path.join(root, "SHADER"), os.path.join(root, "ENDFIELD", "SHADER"))])
    if found:
        return found
    remembered = remembered_file()
    if remembered:
        return remembered
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    inside = sorted({f for pattern in _FILES for f in glob.glob(os.path.join(glob.escape(downloads),
                                                                             pattern.removesuffix(".blend")))
                     if os.path.isdir(f)})
    return _first([downloads] + inside)


# ---------------------------------------------------------------- textures
def _stem(name):
    """'T_actor_bounda_cloth_01_D.png_scaled_0.25.001' -> 'T_actor_bounda_cloth_01_D'."""
    return _EXTENSION.sub("", re.sub(r"\.\d{3,}$", "", _SCALED.sub("", str(name))))


def _role(stem):
    """'T_actor_bounda_hair_01_HN' -> 'HN': which map of the character it is."""
    return stem.rsplit("_", 1)[-1] if "_" in stem else ""


def _textures(material):
    """{stem: image} of the textures in the character's own material."""
    if material is None or material.node_tree is None:
        return {}
    return {_stem(n.image.name): n.image for n in material.node_tree.nodes
            if n.type == "TEX_IMAGE" and n.image is not None and not n.image.get(TAG)}


def _as_file(image, model, key):
    """`image` read as the file reads `model`: itself when the colour space and alpha mode agree, else a copy."""
    space, alpha = model.colorspace_settings.name, model.alpha_mode
    if image.colorspace_settings.name == space and image.alpha_mode == alpha:
        return image
    name = "%s XY %s %s" % (image.name, space, alpha.title())
    copy = bpy.data.images.get(name)
    if copy is None:
        copy = image.copy()
        copy.name = name
        copy[TAG] = key
        _set_reading(copy, space, alpha)
    return copy


def _set_reading(image, space, alpha):
    for what, owner, attribute, value in (("colour space", image.colorspace_settings, "name", space),
                                          ("alpha", image, "alpha_mode", alpha)):
        try:
            setattr(owner, attribute, value)
        except TypeError as error:   # one refused setting must not skip the other
            print("[Animate] XIYAG %s %s not set on %s: %s" % (what, value, image.name, error))


def _scaled(image, model, key):
    """The character's texture at the size of the file's small Mip copy `model`, packed so a save keeps it."""
    width, height = (max(1, int(v)) for v in model.size)
    name = "%s XY %dx%d" % (image.name, width, height)
    copy = bpy.data.images.get(name)
    if copy is None:
        copy = image.copy()
        copy.name = name
        copy[TAG] = key
        copy.scale(width, height)
        copy.pack()
        _set_reading(copy, model.colorspace_settings.name, model.alpha_mode)
    return copy


def _retarget(material, own, every, key):
    """Give the copy of the file's material the character's textures. Returns the file textures it had none for."""
    missing = []
    for node in material.node_tree.nodes:
        image = node.image if node.type == "TEX_IMAGE" else None
        if image is None:
            continue
        stem = _stem(image.name)
        if not stem.startswith("T_actor_") or stem.startswith("T_actor_common_"):
            continue    # shared game textures, matcaps, LUTs: the file's own
        same = every.get(stem)
        target = same or next((own[s] for s in sorted(own) if _role(s) == _role(stem)), None)
        if target is None:
            missing.append(stem)
        elif _SCALED.search(image.name):
            if same is None:   # the same texture keeps the file's packed small copy
                node.image = _scaled(target, image, key)
        else:
            node.image = _as_file(target, image, key)
    return missing


# ---------------------------------------------------------------- appending the file's materials
def _tag(block, key, tag=TAG):
    block[tag] = key
    block.use_fake_user = False   # a fake user from the file would keep it after back to AKE


def _append(path, key, names, groups=(), tag=TAG):
    """({file material name: appended material} for `names`, {file group name: group} for `groups`), with their
    groups and images tagged (`tag`: NoTables' outline, X-28, marks its own). Groups and images a former Apply
    appended from this file are used again."""
    before = {kind: {b.as_pointer() for b in getattr(bpy.data, kind)} for kind in _APPENDED}
    libraries = {lib.as_pointer() for lib in bpy.data.libraries}
    with bpy.data.libraries.load(path, link=False) as (source, target):
        wanted = [name for name in names if name in source.materials]
        target.materials = list(wanted)
        wanted_groups = [name for name in groups if name in source.node_groups]
        target.node_groups = list(wanted_groups)
    got = {name: material for name, material in zip(wanted, target.materials) if material is not None}
    asked = {group.as_pointer(): name for name, group in zip(wanted_groups, target.node_groups) if group is not None}
    got_groups = {}
    notables.drop_empty_libraries(libraries)   # no trace of the file
    for kind in ("node_groups", "images"):
        data = getattr(bpy.data, kind)
        earlier = {}
        for block in data:
            if block.get(tag) == key and block.as_pointer() in before[kind] and block.library is None:
                earlier.setdefault(_reused_name(kind, block), block)
        for block in [b for b in data if b.as_pointer() not in before[kind]]:
            name = _reused_name(kind, block)
            old = earlier.get(name)
            asked_name = asked.get(block.as_pointer()) if kind == "node_groups" else None
            if old is not None:
                block.user_remap(old)
                data.remove(block)
            else:
                _tag(block, key, tag)
                block[_ORIGIN] = name    # the next append takes the weak reference over
            if asked_name is not None:
                got_groups[asked_name] = old if old is not None else block
    for material in [m for m in bpy.data.materials if m.as_pointer() not in before["materials"]]:
        _tag(material, key, tag)     # asked for, or one a group's node holds (the outline group's 'MB1')
    return got, got_groups


def _reused_name(kind, block):
    """What an appended block was called in the file: the append's weak reference, kept on the block at its first
    append because the next append takes the reference over. Two of the file's groups with one base name ('X',
    'X.001') so stay apart; without a reference, the local name without its suffix."""
    if block.get(_ORIGIN):
        return block[_ORIGIN]
    weak = block.library_weak_reference
    if weak is not None and weak.id_name:
        return weak.id_name
    return notables._base(block.name) if kind == "node_groups" else re.sub(r"\.\d{3}$", "", block.name)


def _plan(scene, rig, names):
    """[(mesh, slot index, character material, file material name)] for the character's slots."""
    from setup_wizard.kyoushvi import performance_mode as pm
    by_base = {notables._base(n): n for n in names}
    kinds, families = {}, {}
    for name in names:
        found = notables._TEMPLATE.match(name)
        if found:
            kinds.setdefault(notables._FILE_KINDS[found.group(1)], name)
        if notables._SHARED.match(name):
            families.setdefault(notables._family(name), name)
    plan = []
    for obj in pm.character_meshes(scene, [rig]):
        for index, slot in enumerate(obj.material_slots):
            material = slot.material
            if material is None or material.name.startswith((PREFIX, notables.PREFIX)):
                continue
            base, kind = notables._base(material.name), notables.kind_of(material)
            if kind is None:
                if not notables._SHARED.match(base):
                    continue
                template = by_base.get(base) or families.get(notables._family(base))
            else:
                template = (by_base.get(base) if notables._NAMED.match(base) else None) or kinds.get(kind)
            if template:
                plan.append((obj, index, material, template))
    return plan


def _has_group(material):
    return material.node_tree is not None and any(n.type == "GROUP" and n.node_tree for n in material.node_tree.nodes)


def _drop_unused(key, tag=TAG):
    """Remove what Apply appended or made from the file at `key` that nothing uses any more: no data block points
    at it. Not its user count: a save gives a block only a modifier input holds an extra user, which stays after
    the input lets go (X-27: the outline copies stayed after back to AKE)."""
    while True:     # a group frees its materials and images, a material its images
        tagged = [b for kind in ("materials", "node_groups", "images") for b in getattr(bpy.data, kind)
                  if b.get(tag) == key and b.library is None and not b.use_fake_user]
        users = bpy.data.user_map(subset=tagged) if tagged else {}
        unused = [b for b in tagged if not users[b]]
        if not unused:
            return
        bpy.data.batch_remove(unused)


# ---------------------------------------------------------------- the file's colour management
def _colour(view):
    return {"transform": view.view_transform, "look": view.look, "exposure": round(view.exposure, 5),
            "gamma": round(view.gamma, 5), "curves": notables._view_state(view)}


def _set_colour(view, state):
    for name, value in (("view_transform", state["transform"]), ("look", state["look"]),
                        ("exposure", state["exposure"]), ("gamma", state["gamma"])):
        try:
            setattr(view, name, value)
        except TypeError as error:   # a look this Blender does not have: the rest still applies
            print("[Animate] XIYAG view %s %s not set: %s" % (name, value, error))
    notables._set_view(view, state["curves"])


def _apply_view(scene, path):
    found = notables._read_scene(path)
    if not found.get("colour") or not found.get("view"):
        return False
    stored = json.loads(scene.get(_VIEW_KEY, "null")) or {"before": _colour(scene.view_settings)}
    _set_colour(scene.view_settings, dict(found["colour"], curves=found["view"]))
    stored["set"] = _colour(scene.view_settings)
    scene[_VIEW_KEY] = json.dumps(stored)
    return True


def _restore_view(scene, rig):
    """Back to the colour management before XIYAG's file once no character uses it, unless the user changed it."""
    from setup_wizard.kyoushvi.shader_choice import APPLIED
    stored = json.loads(scene.get(_VIEW_KEY, "null"))
    if stored is None or any(o != rig and o.get(APPLIED) == KEY for o in scene.objects):
        return
    if _colour(scene.view_settings) == stored.get("set"):
        _set_colour(scene.view_settings, stored["before"])
    del scene[_VIEW_KEY]


# ---------------------------------------------------------------- applying
def owns(material):
    """True for a copy of XIYAG's file: upstream's AKE sliders leave its Smoothness Max and Normal Strength alone."""
    return material is not None and material.name.startswith(PREFIX)


def apply(scene, rig, path):
    """Give the character the file's materials, its 'shadowless' meshes no shadow, the meshes the file does not render
    (by mesh key) hidden, its meshes with the file's 'Shadow Proxy' a farther shadow proxy, the meshes wearing the
    file's hair none (X-26), the file's outline (X-27), and the scene the file's colour management, world and light.
    Returns facts for the report."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi.shader_choice import APPLIED, _SLOTS, keep_original
    key = _key(path)
    with bpy.data.libraries.load(path, link=True) as (source, _target):
        names = sorted(m for m in source.materials if notables._NAMED.match(m) or notables._SHARED.match(m))
    plan = _plan(scene, rig, names)
    if not plan:
        raise ValueError("no material of %s fits this character" % os.path.basename(path))
    templates, _groups = _append(path, key, sorted({template for *_rest, template in plan}))
    every = {}
    for _obj, _index, material, _template in plan:
        every.update(_textures(material))
    made, kept = {}, []
    slots_before = {}
    for obj, index, material, name in plan:
        template = templates.get(name)
        if template is None or (notables.kind_of(material) is None and not _has_group(template)):
            continue    # a shared material the file shades without a group (its hidden hair shadow): the setup's
        if material.name not in made:
            copy = template.copy()
            copy.name = PREFIX + material.name
            _tag(copy, key)
            missing = _retarget(copy, _textures(material), every, key)
            if missing:
                bpy.data.materials.remove(copy)
                kept.append(material.name)
                made[material.name] = None
                print("[Animate] XIYAG: %s keeps AKE, no texture for %s" % (material.name, ", ".join(missing)))
            else:
                made[material.name] = copy
        if made[material.name] is None:
            continue
        slots_before.setdefault(obj.name, json.loads(obj.get(_SLOTS, "null")) or [
            s.material.name if s.material else None for s in obj.material_slots])
        obj.material_slots[index].material = made[material.name]
        keep_original(material)      # B-46: saved with the file while the copy holds its slots
    for name, slots in slots_before.items():
        bpy.data.objects[name][_SLOTS] = json.dumps(slots)
    for template in templates.values():
        if template.users == 0:
            bpy.data.materials.remove(template)
    _drop_unused(key)                # the file's textures the character's own replaced
    shadowless = 0
    found = notables._read_scene(path)
    offsets, unseen = found.get("proxies", {}), set(found.get("hidden", ()))
    proxies, hidden, uncast = 0, 0, 0
    for obj in pm.character_meshes(scene, [rig]):
        if _SHADOWLESS in obj.name.lower() and obj.visible_shadow:
            obj.visible_shadow = False
            obj[NO_SHADOW] = True
            shadowless += 1
        # a mesh the file does not render (Fluorite's hair shadow): hidden too; its shadow proxy follows
        if notables._mesh_key(obj.name) in unseen and HIDDEN not in obj:
            obj[HIDDEN] = [int(obj.hide_render), int(obj.hide_viewport)]
            obj.hide_render = obj.hide_viewport = True
            hidden += 1
        # the file's 'Shadow Proxy' on this mesh: its shadow falls farther, so the Cast Sun's proxy sits farther
        offset = offsets.get(notables._mesh_key(obj.name))
        if offset is not None:
            obj[cast_shadow.DISTANCE_KEY] = cast_shadow.BIAS - offset
            proxies += 1
        elif cast_shadow.DISTANCE_KEY in obj:
            del obj[cast_shadow.DISTANCE_KEY]
        # X-26: in Goo the file's hair casts no shadow on the character (the game draws the hair shadow with the mesh
        # the file hides), so a mesh wearing it gets no shadow proxy for the Cast Sun
        if any(owns(slot.material) and notables.kind_of(slot.material) == "Hair" for slot in obj.material_slots):
            obj[cast_shadow.NO_PROXY_KEY] = 1
            uncast += 1
        elif cast_shadow.NO_PROXY_KEY in obj:
            del obj[cast_shadow.NO_PROXY_KEY]
    outline = xiyag_outline.apply(scene, rig, path, key, found, plan)   # X-27: the file's outline
    rig[APPLIED] = KEY
    view = _apply_view(scene, path)
    light = notables._apply_light(scene, rig, path)
    world = notables._apply_world(scene, path)
    return {"materials": sum(1 for m in made.values() if m is not None), "kept": sorted(kept), "view": view,
            "light": light, "world": world, "shadowless": shadowless, "proxies": proxies, "hidden": hidden,
            "uncast": uncast, "outline": outline}


def remove(scene, rig):
    """Back to AKE. Returns (how many materials could not go back (B-46: a file saved before Animate kept them), the
    meshes whose outline could not all come back (X-27))."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi.shader_choice import APPLIED, _SLOTS, release_originals, restore_slots
    copies, lost = set(), 0
    keys, outlines_lost = xiyag_outline.remove(scene, rig)   # X-27: Animate's outline back
    for obj in pm.character_meshes(scene, [rig]):
        if obj.get(NO_SHADOW):
            obj.visible_shadow = True
            del obj[NO_SHADOW]
        for done in (cast_shadow.DISTANCE_KEY, cast_shadow.NO_PROXY_KEY):
            if done in obj:
                del obj[done]
        if HIDDEN in obj:
            render, viewport = obj[HIDDEN]
            obj.hide_render, obj.hide_viewport = bool(render), bool(viewport)
            del obj[HIDDEN]
        slots = json.loads(obj.get(_SLOTS, "null"))
        if slots is None:
            continue
        for slot in obj.material_slots:
            if slot.material is not None and slot.material.name.startswith(PREFIX):
                copies.add(slot.material.name)
                keys.add(slot.material.get(TAG))
        lost += restore_slots(obj, slots, PREFIX)
        del obj[_SLOTS]
    release_originals()
    for name in copies:
        material = bpy.data.materials.get(name)
        if material is not None and material.users == 0:
            bpy.data.materials.remove(material)
    for key in keys - {None}:
        _drop_unused(key)
    notables._restore_world(scene, rig)      # before the images: the world's own go with them
    for image in [i for i in bpy.data.images if i.get("ky_notables") and i.users == 0 and i.library is None]:
        bpy.data.images.remove(image)
    _restore_view(scene, rig)
    notables._restore_light(scene, rig)
    if APPLIED in rig:
        del rig[APPLIED]
    return lost, outlines_lost


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_PickXiyagFile(Operator):
    bl_idname = "kyoushvi.pick_xiyag_file"
    bl_label = "Find XIYAG File..."
    bl_description = ("Pick XIYAG's Goo render project for Endfield (by 新杨XIYAG, '萤石_GooBlender4.2+...blend'). "
                      "Animate remembers it for every game character and only reads it; the file itself is never "
                      "changed")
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
            if not looks_like_xiyag(path):
                self.report({"ERROR"}, "%s has no XIYAG Endfield shader in it" % os.path.basename(path))
                return {"CANCELLED"}
            remember_file(path)
        except OSError as error:
            self.report({"ERROR"}, "Could not use the file: %s" % error)
            return {"CANCELLED"}
        clear_caches()
        self.report({"INFO"}, "XIYAG shader: %s. Press Apply to use it" % os.path.basename(path))
        return {"FINISHED"}


CLASSES = (KYOUSHVI_OT_PickXiyagFile,)


def clear_caches():
    """Look for the file again on the next find (shader_choice.invalidate_cache)."""
    _FIND_CACHE.clear()
