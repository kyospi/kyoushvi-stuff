# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Scene guard: adding a character to a scene that already has one never changes that scene (S1-10).

Upstream's last setup step (isolation_service.append_result) calls sync_scene_environment on every append. It
gives the scene the new character's game look: view transform (AgX for Endfield, Standard for the rest), 60 fps
for WuWa and Endfield, film_transparent off for NTE, EEVEE shadows and ray tracing on, and the game's compositor,
rebuilt inside the scene's own node tree, and for Endfield the scene's own world. That is right for the first
character of a scene and wrong for the second one: the first character's look, a 30 fps animation and an Alpha
shot changed without a word (SETUP-03, SETUP-07, RELIABILITY-V1, PRODUCT-V1, PERF-06).

The guard leaves upstream's code as it is and works around its call (hooks.py):
- First character: upstream's sync runs, then the scene gets the Shot frame rate (timebase.DEFAULT_FPS, D-6)
  instead of upstream's 60.
- Scene with a character already: the settings above are noted first; the world and the compositor tree are
  swapped for throwaway copies, so upstream edits the copies and never the scene's own data; afterwards every
  setting is put back, the copies are deleted, and what the game would have changed is kept on the scene
  (ky_scene_kept) with a 'Use <game> look' button (kyoushvi.use_game_look) and one Activity line.
After the append, hooks.after_append gives the new character what the panels already show for the others:
Look, light direction, Shot background / Alpha output and Fast preview (SETUP-V2, SETUP-16).
Spec: docs/kyoushvi/specs/S1-10.md.
"""
import contextlib
import datetime
import hashlib
import json
import math
import sys

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, game_detect, timebase

KEPT_PROP = "ky_scene_kept"
# (label, owner on the scene, attribute) in the order they are put back: the display device decides which view
# transforms exist, the view transform which looks.
SETTINGS = (
    ("colour", "display_settings", "display_device"),
    ("colour", "view_settings", "view_transform"),
    ("colour", "view_settings", "look"),
    ("colour", "view_settings", "exposure"),
    ("colour", "view_settings", "gamma"),
    ("fps", "render", "fps"),
    ("fps", "render", "fps_base"),
    ("alpha", "render", "film_transparent"),
    ("compositor", "render", "use_compositing"),
    ("compositor", "", "use_nodes"),
    ("eevee", "eevee", "use_raytracing"),
    ("eevee", "eevee", "ray_tracing_method"),
    ("eevee", "eevee", "use_shadows"),
)
LABELS = ("fps", "colour", "alpha", "eevee", "compositor", "world")
_DECOY = "Animate guard "


# ---------------------------------------------------------------- reading the scene
def _owner(scene, path):
    return scene if not path else getattr(scene, path, None)


def _plain(value):
    if isinstance(value, float):
        return round(value, 5)
    if isinstance(value, bpy.types.ID):
        return value.name
    if hasattr(value, "__len__") and not isinstance(value, str):
        return tuple(_plain(item) for item in value)
    return value


def values(scene):
    """{(owner, attribute): value} of every guarded setting the scene has."""
    found = {}
    for _label, path, name in SETTINGS:
        owner = _owner(scene, path)
        if owner is not None and hasattr(owner, name):
            found[(path, name)] = _plain(getattr(owner, name))
    return found


def tree_hash(tree):
    """12 hex digits over a node tree's nodes (type, group, input values) and links; '' for None."""
    if tree is None:
        return ""
    parts = []
    for node in sorted(tree.nodes, key=lambda n: n.name):
        group = getattr(node, "node_tree", None)
        inputs = tuple(_plain(getattr(socket, "default_value", None)) for socket in node.inputs)
        parts.append((node.name, node.bl_idname, group.name if group is not None else "", inputs))
    parts.extend(sorted((link.from_node.name, link.from_socket.identifier, link.to_node.name,
                         link.to_socket.identifier) for link in tree.links))
    return hashlib.sha1(repr(parts).encode("utf-8")).hexdigest()[:12]


def world_hash(world):
    if world is None:
        return ""
    return tree_hash(world.node_tree) + "|%s|%s" % (getattr(world, "use_nodes", None), _plain(tuple(world.color)))


def compositor(scene):
    return getattr(scene, "compositing_node_group", None)


# ---------------------------------------------------------------- capturing what upstream prints
class _Tee:
    """Passes everything on to the real stdout and keeps a copy (as direct_report does)."""

    def __init__(self, target):
        self.target = target
        self.parts = []

    def write(self, text):
        self.parts.append(text)
        return self.target.write(text)

    def flush(self):
        return self.target.flush()

    def text(self):
        return "".join(self.parts)

    def __getattr__(self, name):
        return getattr(self.target, name)


@contextlib.contextmanager
def capture():
    """with capture() as tee: ...  -> tee.text() is what was printed inside (still printed as usual)."""
    tee = _Tee(sys.stdout)
    sys.stdout = tee
    try:
        yield tee
    finally:
        if sys.stdout is tee:
            sys.stdout = tee.target


# ---------------------------------------------------------------- the guard of one append
class Guard:
    """What a scene was like right before a character was appended to it."""

    def __init__(self, scene, game):
        from setup_wizard.kyoushvi import character
        self.scene_name = scene.name
        self.game = str(game or "")
        self.rigs_before = [rig.name for rig in character.all_rigs(scene)]
        self.first = not self.rigs_before
        self.objects_before = {obj.as_pointer() for obj in bpy.data.objects}
        self.images_before = {image.as_pointer() for image in bpy.data.images}
        self.kept = []       # what the game would have changed and was put back: [{"label", "text", "game"}]
        self.changed = []    # what Animate changed itself (the first character's frame rate)
        self.problems = []   # [(what, error text)] of settings that could not be put back
        self.log = ""        # what the scene sync printed
        self.synced = False

    def new_objects(self, scene):
        return [obj for obj in scene.objects if obj.as_pointer() not in self.objects_before]

    def new_rigs(self, scene):
        from setup_wizard.kyoushvi import character
        return [rig for rig in character.all_rigs(scene) if rig.name not in self.rigs_before]

    def new_images(self):
        return [image for image in bpy.data.images if image.as_pointer() not in self.images_before]


def begin(scene, game):
    """Note what the scene is like before a character of `game` is appended to it."""
    return Guard(scene, game)


def _same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) < 1e-5
    return a == b


def _remove_new(collection, block, before):
    """Delete `block` from bpy.data when it was made during the sync and nothing uses it now."""
    if block is not None and block.as_pointer() not in before and block.users == 0:
        collection.remove(block)


def _fps_text(rate):
    return ("%d" % round(rate)) if abs(rate - round(rate)) < 1e-3 else ("%.2f" % rate)


def _colour_text(found):
    """'AgX colour', 'AgX colour (Punchy look, exposure 0.3)': the view transform and what differs from neutral."""
    parts = []
    look = found.get(("view_settings", "look"), "None")
    if look and look != "None":
        parts.append("%s look" % look)
    exposure = found.get(("view_settings", "exposure"), 0.0) or 0.0
    if abs(exposure) > 1e-4:
        parts.append("exposure %g" % round(exposure, 2))
    gamma = found.get(("view_settings", "gamma"), 1.0)
    if gamma is not None and abs(gamma - 1.0) > 1e-4:
        parts.append("gamma %g" % round(gamma, 2))
    text = "%s colour" % found.get(("view_settings", "view_transform"), "?")
    return "%s (%s)" % (text, ", ".join(parts)) if parts else text


def _describe(label, before, now, game):
    """One kept setting for the report: what the scene keeps and what the game would have given it."""
    name = game_detect.game_name(game)
    if label == "fps":
        old = before[("render", "fps")] / (before.get(("render", "fps_base")) or 1.0)
        new = now[("render", "fps")] / (now.get(("render", "fps_base")) or 1.0)
        return {"label": label, "text": "%s fps" % _fps_text(old), "game": "%s fps" % _fps_text(new)}
    if label == "colour":
        return {"label": label, "text": _colour_text(before), "game": _colour_text(now)}
    if label == "alpha":
        on = before.get(("render", "film_transparent"))
        return {"label": label, "text": "transparent background" if on else "solid background",
                "game": "transparent background" if not on else "solid background"}
    if label == "eevee":
        return {"label": label, "text": "your EEVEE shadow and ray tracing settings",
                "game": "%s's EEVEE settings" % name}
    if label == "compositor":
        return {"label": label, "text": "your compositor", "game": "%s's compositor" % name}
    return {"label": label, "text": "your world", "game": "%s's world" % name}


class Sync:
    """What one run of the scene sync did: kept (put back), applied (left as the game set it), problems, log."""

    def __init__(self):
        self.kept, self.applied, self.problems, self.log = [], [], [], ""


def run_sync(scene, game, sync_fn, keep, started=None):
    """Run upstream's sync_fn(target_scene=scene, game_type=game) and put back every setting whose label is in
    `keep` (LABELS). The world and the compositor tree are protected by giving upstream copies to edit.
    `started()` is called right before sync_fn: an error after that is upstream's own (raised after the put-back)."""
    result = Sync()
    before = values(scene)
    worlds_before = {block.as_pointer() for block in bpy.data.worlds}
    groups_before = {block.as_pointer() for block in bpy.data.node_groups}
    world, group = scene.world, compositor(scene)
    world_before, group_before = world_hash(world), tree_hash(group)
    world_decoy = group_decoy = tee = None
    try:
        if "world" in keep and world is not None:
            world_decoy = world.copy()
            world_decoy.use_fake_user = False
            world_decoy.name = _DECOY + world.name
            scene.world = world_decoy
        if "compositor" in keep and group is not None and hasattr(scene, "compositing_node_group"):
            group_decoy = group.copy()
            group_decoy.use_fake_user = False
            group_decoy.name = _DECOY + group.name
            scene.compositing_node_group = group_decoy
        with capture() as tee:
            if started is not None:
                started()
            sync_fn(target_scene=scene, game_type=game)
    finally:
        result.log = tee.text() if tee is not None else ""
        _settle(scene, game, keep, result, before, (world, world_decoy, world_before, worlds_before),
                (group, group_decoy, group_before, groups_before))
    return result


def _settle(scene, game, keep, result, before, worlds, groups):
    """After the sync: note what the game changed, put back what `keep` says, delete the copies upstream edited."""
    world, world_decoy, world_before, worlds_before = worlds
    group, group_decoy, group_before, groups_before = groups
    world_after, group_after = scene.world, compositor(scene)
    reference = world_decoy if world_decoy is not None else world
    world_changed = world_after != reference or world_hash(world_after) != world_before
    reference = group_decoy if group_decoy is not None else group
    group_changed = group_after != reference or tree_hash(group_after) != group_before
    now = values(scene)
    changed = [label for label in LABELS
               if any(not _same(now.get((p, n)), before[(p, n)])
                      for lab, p, n in SETTINGS if lab == label and (p, n) in before)]
    if world_changed:
        changed.append("world")
    if group_changed and "compositor" not in changed:
        changed.append("compositor")
    _put_back(scene, keep, before, now, result)
    if "world" in keep:
        made = [w for w in (world_after,) if w is not None and w != world and w != world_decoy]
        scene.world = world
        _remove_new(bpy.data.worlds, world_decoy, set())
        for block in made:
            _remove_new(bpy.data.worlds, block, worlds_before)
    if "compositor" in keep and hasattr(scene, "compositing_node_group"):
        made = [g for g in (group_after,) if g is not None and g != group and g != group_decoy]
        scene.compositing_node_group = group
        _remove_new(bpy.data.node_groups, group_decoy, set())
        for block in made:
            _remove_new(bpy.data.node_groups, block, groups_before)
    for label in changed:
        (result.kept if label in keep else result.applied).append(_describe(label, before, now, game))


def _put_back(scene, keep, before, now, result):
    from setup_wizard.kyoushvi import shorts_ready
    for label, path, name in SETTINGS:
        key = (path, name)
        if label not in keep or label == "fps" or key not in before or _same(now.get(key), before[key]):
            continue
        try:
            setattr(_owner(scene, path), name, before[key])
        except (TypeError, ValueError, AttributeError) as error:
            result.problems.append(("%s.%s" % (path or "scene", name), "%s: %s" % (type(error).__name__, error)))
    if "fps" in keep and any(not _same(now.get(k), before.get(k)) for k in (("render", "fps"), ("render", "fps_base"))):
        # The one place Animate sets the frame rate (spec R2), so Shot options shows it right away.
        shorts_ready.set_frame_rate(scene, before[("render", "fps")], before[("render", "fps_base")])


def sync(guard, sync_fn, scene, game):
    """The append's scene sync, guarded: hooks.sync_scene runs this instead of sync_scene_environment."""
    if guard.first:
        guard.synced = True
        with capture() as tee:
            sync_fn(target_scene=scene, game_type=game)
        guard.log += tee.text()
        rate = timebase.fps(scene)
        if abs(rate - timebase.DEFAULT_FPS) > 1e-6:
            from setup_wizard.kyoushvi import shorts_ready
            shorts_ready.set_frame_rate(scene, timebase.DEFAULT_FPS)
            guard.changed.append({"label": "fps", "text": "%s fps" % _fps_text(timebase.DEFAULT_FPS),
                                  "game": "%s fps" % _fps_text(rate)})
        set_kept(scene, None)
        return guard
    result = run_sync(scene, game, sync_fn, set(LABELS), started=lambda: setattr(guard, "synced", True))
    guard.log += result.log
    guard.kept, guard.problems = result.kept, result.problems
    set_kept(scene, {"game": guard.game, "items": result.kept} if result.kept else None)
    return guard


# ---------------------------------------------------------------- what was kept, and taking the game's look after all
def set_kept(scene, record):
    if not hasattr(scene, KEPT_PROP):
        return
    if record:
        record = dict(record, time=datetime.datetime.now().isoformat(timespec="seconds"))
    setattr(scene, KEPT_PROP, json.dumps(record) if record else "")


def kept(scene):
    """{"game", "items": [{"label", "text", "game"}], "time"} of the last guarded setup, or None."""
    raw = getattr(scene, KEPT_PROP, "")
    return json.loads(raw) if raw else None


def kept_text(record):
    """'30 fps, AgX colour and your compositor' for the panel and Activity."""
    texts = [item["text"] for item in record.get("items", [])]
    if len(texts) <= 1:
        return "".join(texts)
    return "%s and %s" % (", ".join(texts[:-1]), texts[-1])


def use_game_look(context, scene, game):
    """Give the scene `game`'s look after all. The frame rate stays (Shot options owns it, D-6), an Alpha shot stays
    transparent and a Shot background keeps its world. Returns the message for the user."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.services.isolation import isolation_service
    keep = {"fps"}
    background = getattr(scene, "ky_shot_background", "KEEP")
    if background == "TRANSPARENT":
        keep.add("alpha")
    if background in ("SOLID", "GRADIENT"):
        keep.add("world")
    name = game_detect.game_name(game)
    fast = pm.is_enabled(scene)
    # Fast preview keeps the real EEVEE values aside while it is on: switch it off first, so the game's values
    # become the real ones, and on again after.
    for problem in (pm.disable(scene) if fast else []):
        activity.log(context, activity.WARNING, "Use %s Look: Fast preview could not put back %s" % (name, problem))
    try:
        result = run_sync(scene, game, isolation_service.sync_scene_environment, keep)
    finally:
        if fast:
            pm.enable(scene, limit_textures=getattr(scene, "ky_perf_limit_textures", False))
    set_kept(scene, None)
    applied = ", ".join(item["game"] for item in result.applied) or "nothing to change"
    message = "Scene now has the %s look: %s" % (name, applied)
    if result.kept:
        message += ". Kept: %s" % ", ".join(item["text"] for item in result.kept)
    for what, error in result.problems:
        activity.log(context, activity.WARNING, "Use %s Look could not put back %s: %s" % (name, what, error))
    return message


class KYOUSHVI_OT_UseGameLook(Operator):
    bl_idname = "kyoushvi.use_game_look"
    bl_label = "Use Game Look"
    bl_description = ("Give this scene the colour, post-processing, world and render settings of the last character's "
                      "game, as its first character would have. The frame rate stays as set in Shot options, and an "
                      "Alpha background stays transparent")
    bl_options = {"REGISTER", "UNDO"}

    game: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        if kept(context.scene) is None:
            cls.poll_message_set("No setup kept this scene's look")
            return False
        return True

    def execute(self, context):
        scene = context.scene
        game = self.game or kept(scene).get("game", "")
        activity.report(self, activity.SUCCESS, use_game_look(context, scene, game))
        return {"FINISHED"}


def draw_kept(layout, context):
    """The 'Kept this scene's look' note with its Use <game> Look button (Character tab, under the report)."""
    record = kept(context.scene)
    if not record:
        return
    box = layout.box()
    activity.draw_wrapped(box, context, "INFO", "Kept this scene's look: %s" % kept_text(record))
    button = box.operator(KYOUSHVI_OT_UseGameLook.bl_idname,
                          text="Use %s Look" % game_detect.game_name(record.get("game")), icon="WORLD")
    button.game = record.get("game", "")


# ---------------------------------------------------------------- the new character gets what the panels show
def turn_light(scene, rig, preset):
    """Turn `rig`'s light empties to a Shot light preset, from their rest, as shot_extras.set_light does for the
    current character. Returns the light names (none: this character's shader has no light direction)."""
    from mathutils import Matrix

    from setup_wizard.kyoushvi import shot_extras
    lights = shot_extras.light_objects(scene, rig)
    turn = math.radians(shot_extras.LIGHT_TURNS[preset])
    rest_key = shot_extras._REST_KEY   # the same rest as shot_extras.set_light, so Front still means "as set up"
    for light in lights:
        if rest_key not in light:
            light[rest_key] = [value for row in light.matrix_world for value in row]
        stored = list(light[rest_key])
        rest = Matrix([stored[0:4], stored[4:8], stored[8:12], stored[12:16]])
        pivot = rest.translation
        light.matrix_world = (Matrix.Translation(pivot) @ Matrix.Rotation(turn, 4, "Z")
                              @ Matrix.Translation(-pivot) @ rest)
    return [light.name for light in lights]


def reapply_background(scene):
    """Put the Shot background back when a setup or a shader switch undid it. Returns what was redone, or ''."""
    from setup_wizard.kyoushvi import shot_extras
    mode = getattr(scene, "ky_shot_background", "KEEP")
    render = scene.render
    if mode == "TRANSPARENT":
        image = render.image_settings
        if (render.film_transparent and image.file_format == "PNG" and image.color_mode == "RGBA"
                and shot_extras.alpha_patched(scene)):   # Q-25: a rebuilt game compositor needs its matte patch
            return ""
        shot_extras.set_background(scene, mode, tuple(scene.ky_shot_bg_bottom), tuple(scene.ky_shot_bg_top))
        return "Alpha output"
    if mode in ("SOLID", "GRADIENT"):
        if scene.world is not None and scene.world.name == shot_extras.WORLD_NAME:
            return ""
        shot_extras.set_background(scene, mode, tuple(scene.ky_shot_bg_bottom), tuple(scene.ky_shot_bg_top))
        return "%s background" % mode.title()
    return ""


# ---------------------------------------------------------------- Blender glue
def register():
    bpy.types.Scene.ky_scene_kept = bpy.props.StringProperty(
        name="Kept Scene Look", default="", options={"HIDDEN"},
        description="What the last character setup would have changed in this scene and was kept, as JSON")
    if not KYOUSHVI_OT_UseGameLook.is_registered:
        bpy.utils.register_class(KYOUSHVI_OT_UseGameLook)


def unregister():
    if KYOUSHVI_OT_UseGameLook.is_registered:
        bpy.utils.unregister_class(KYOUSHVI_OT_UseGameLook)
    if hasattr(bpy.types.Scene, KEPT_PROP):
        delattr(bpy.types.Scene, KEPT_PROP)
