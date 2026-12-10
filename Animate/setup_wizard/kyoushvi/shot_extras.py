# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shot step extras for Shorts Ready: light direction, background, and rendering several formats at once.

- Light: the toon shaders of these games take their light from an empty ("Light Direction",
  "Light"), not from Blender lamps. A preset turns that empty around the character; its
  original position is kept, so Front always means "as the setup left it".
- Background: Keep, Solid, Gradient (bottom to top of the frame) or Transparent. The colour
  is only seen by the camera; the light reaching the character stays what it was.
  Transparent writes a PNG sequence with alpha, for compositing in After Effects, plus audio.wav and markers.json
  beside it when After Effects Files is on (E-06, ae_bridge). While it is on, the game's
  compositor gets a small patch so it keeps the render's own matte without a dark fringe (Q-25, patch_alpha);
  any other background takes the patch out again (restore_alpha).
  Everything else is an MP4 with sound (S1-80, shorts_ready.apply_video_output).
- Batch render: one render per chosen format, each into its own file. A camera the user moved keeps its
  place in every format; only its lens and shift adapt, and they are back as before afterwards (S1-81).
- Two characters (Q-22, PRODUCT-V2): "In render: This character | All" hides the other characters' meshes from
  the render (only the ones that rendered, noted in SOLO_KEY) and All shows exactly those again; the shot then
  frames who is in the render. place_beside() moves a character that stands inside another one to its right
  (the others' width plus PLACE_GAP); Set Up Character calls it for the character it adds (kyoushvi/hooks.py).

Spec: docs/kyoushvi/specs/F1.3.md (section "Tambahan"), Q-22.md, Q-25.md.
"""
import json
import math
import os
import time

import bpy
from bpy.app.handlers import persistent
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Matrix, Vector

from setup_wizard.kyoushvi import activity, ae_bridge, character
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import shorts_ready
from setup_wizard.kyoushvi.anim_utils import action_fcurves

LIGHT_NAMES = ("Light Direction", "Light", "Main Light Direction")
_LIGHT_SOCKETS = {"light direction", "light", "main light direction", "光照方向"}
# Signs measured on Changli and Yvonne renders: a negative turn lights the left side of the frame.
LIGHT_TURNS = {"FRONT": 0.0, "LEFT": -60.0, "RIGHT": 60.0, "BACK": 160.0}
_REST_KEY = "ky_light_rest"
WORLD_NAME = "Animate Background"
_ORIGINAL_WORLD_KEY = "ky_original_world"


# ---------------------------------------------------------------- light
def _rig(scene):
    return pm.scene_rig(scene, bpy.context.view_layer)  # one resolver for every feature (spec R2)


def light_objects(scene, rig):
    """Light empties the character's shading reads, that live in this scene."""
    found = []
    for mesh in pm.character_meshes(scene, [rig]):
        for modifier in mesh.modifiers:
            group = modifier.node_group if modifier.type == "NODES" else None
            if group is None:
                continue
            for item in group.interface.items_tree:
                if getattr(item, "in_out", "") != "INPUT" or item.socket_type != "NodeSocketObject":
                    continue
                # Only the light's direction: "Highlight Top/Bottom" (eye highlights) must stay where they are.
                if item.name.lower() not in _LIGHT_SOCKETS:
                    continue
                from setup_wizard.utils.modifier_utils import get_modifier_property
                target = get_modifier_property(modifier, item.identifier)
                if isinstance(target, bpy.types.Object) and target not in found:
                    found.append(target)
    for collection in rig.users_collection:
        for obj in collection.all_objects:
            if obj.type == "EMPTY" and obj.name.split(".")[0] in LIGHT_NAMES and obj not in found:
                found.append(obj)
    return [obj for obj in found if obj.name in scene.objects]


def set_light(scene, preset):
    """Turn the character's light to a preset. Returns a message, or raises ValueError."""
    rig = _rig(scene)
    if rig is None:
        raise ValueError("No character set up by Animate was found in this scene")
    lights = light_objects(scene, rig)
    if not lights:
        raise ValueError("This character's shader has no light direction to turn (the setup did not keep one)")
    turn = math.radians(LIGHT_TURNS[preset])
    for light in lights:
        if _REST_KEY not in light:
            light[_REST_KEY] = [value for row in light.matrix_world for value in row]
        values = list(light[_REST_KEY])
        rest = Matrix([values[0:4], values[4:8], values[8:12], values[12:16]])
        pivot = rest.translation
        light.matrix_world = (Matrix.Translation(pivot) @ Matrix.Rotation(turn, 4, "Z")
                              @ Matrix.Translation(-pivot) @ rest)
    return "Light: %s (%s)" % (preset.title(), ", ".join(light.name for light in lights))


# ---------------------------------------------------------------- background
def _background_node(world):
    if world is None or world.node_tree is None:
        return None
    return next((node for node in world.node_tree.nodes if node.type == "BACKGROUND"), None)


def _lighting_of(world):
    """(colour, strength) of a world's plain background, used to keep the character's light unchanged."""
    node = _background_node(world)
    if node is None or node.inputs[0].is_linked:
        return (0.051, 0.051, 0.051, 1.0), 1.0
    return tuple(node.inputs[0].default_value), float(node.inputs[1].default_value)


def _build_world(world, mode, bottom, top, lighting):
    tree = world.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputWorld")
    seen = tree.nodes.new("ShaderNodeBackground")       # what the camera sees
    lit = tree.nodes.new("ShaderNodeBackground")        # what lights the character
    lit.inputs[0].default_value, lit.inputs[1].default_value = lighting
    path = tree.nodes.new("ShaderNodeLightPath")
    mix = tree.nodes.new("ShaderNodeMixShader")
    tree.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    tree.links.new(lit.outputs[0], mix.inputs[1])
    tree.links.new(seen.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], output.inputs["Surface"])
    if mode == "GRADIENT":
        coordinates = tree.nodes.new("ShaderNodeTexCoord")
        split = tree.nodes.new("ShaderNodeSeparateXYZ")
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = bottom
        ramp.color_ramp.elements[1].color = top
        tree.links.new(coordinates.outputs["Window"], split.inputs[0])
        tree.links.new(split.outputs["Y"], ramp.inputs["Fac"])
        tree.links.new(ramp.outputs["Color"], seen.inputs[0])
    else:
        seen.inputs[0].default_value = bottom
    seen.inputs[1].default_value = 1.0


def set_background(scene, mode, bottom=(0.9, 0.9, 0.92, 1.0), top=(0.55, 0.65, 0.85, 1.0)):
    """Set the background behind the character. Returns a message."""
    render = scene.render
    current = scene.world
    if current is not None and current.name != WORLD_NAME:
        scene[_ORIGINAL_WORLD_KEY] = current.name
    original = bpy.data.worlds.get(scene.get(_ORIGINAL_WORLD_KEY, ""))
    render.film_transparent = mode == "TRANSPARENT"
    if mode == "TRANSPARENT":
        patch_alpha(scene)    # Q-25: the game's compositor keeps the render's matte
    else:
        restore_alpha(scene)
    if mode in ("KEEP", "TRANSPARENT"):
        if original is not None:
            scene.world = original
        _apply_output(scene)
        return "Background: %s" % ("transparent, PNG sequence with alpha" if mode == "TRANSPARENT" else "as before")
    world = bpy.data.worlds.get(WORLD_NAME) or bpy.data.worlds.new(WORLD_NAME)
    world.use_fake_user = False
    _build_world(world, mode, bottom, top, _lighting_of(original))
    scene.world = world
    _apply_output(scene)
    return "Background: %s" % mode.title()


# ---------------------------------------------------------------- Alpha through the game's compositor (Q-25)
# Blender's compositor works on premultiplied pixels. The games' post-process trees were made for opaque renders:
# WuWa's GranTurismoWrapper tonemaps R, G and B one by one, Endfield's Color Correction grades by luminance, so a
# partly covered edge pixel (colour * alpha) is graded as a darker colour: a dark fringe in After Effects. NTE's tree
# also replaces the alpha with a 6 px blurred one, so the character turns see-through near its outline. While the
# Background is Alpha, the tree gets four nodes: the render goes in as opaque straight colour (what the tree was made
# for), and its output gets the render's own alpha back. Keep, Solid or Gradient take them out again and relink
# exactly what was there (ALPHA_PATCH_KEY on the tree records the links that were moved).
ALPHA_PATCH_KEY = "ky_alpha_patch"   # on the compositor tree: JSON {"links": [[from, socket id, to, socket id], ...]}
ALPHA_NODE_KEY = "ky_alpha_node"     # on each node the patch adds
_OUTPUT_TYPES = ("GROUP_OUTPUT", "COMPOSITE")


def _alpha_tree(scene):
    """The compositor tree an Alpha render goes through, or None when the render's own pixels reach the file."""
    from setup_wizard.kyoushvi import look
    if scene is None or not scene.render.use_compositing or not look.game_compositor(scene):
        return None
    return scene.compositing_node_group


def _patch_nodes(tree):
    return [node for node in tree.nodes if node.get(ALPHA_NODE_KEY)]


def alpha_patched(scene):
    """True when the scene's game compositor already keeps the render's matte (or there is no compositor to fix)."""
    tree = _alpha_tree(scene)
    return tree is None or (ALPHA_PATCH_KEY in tree and bool(_patch_nodes(tree)))


def _new(tree, kind, role, location, **inputs):
    node = tree.nodes.new(kind)
    node.name = node.label = "Animate Alpha: " + role
    node[ALPHA_NODE_KEY] = role
    node.location = location
    for name, value in inputs.items():
        node.inputs[name].default_value = value
    return node


def _socket(sockets, identifier):
    return next((socket for socket in sockets if socket.identifier == identifier), None)


def patch_alpha(scene):
    """Make the scene's game compositor keep the render's matte. Returns True when nodes were added."""
    tree = _alpha_tree(scene)
    if tree is None or alpha_patched(scene):
        return False
    if ALPHA_PATCH_KEY in tree:   # a setup rebuilt the tree: the record is about nodes that are gone
        del tree[ALPHA_PATCH_KEY]
    layers = sorted((node for node in tree.nodes if node.type == "R_LAYERS"), key=lambda node: node.name)
    outputs = [node for node in tree.nodes if node.type in _OUTPUT_TYPES and node.inputs and node.inputs[0].is_linked]
    if not layers or not outputs:
        return False
    moved = []
    for layer in layers:
        x, y = layer.location
        straight = _new(tree, "CompositorNodePremulKey", "straight " + layer.name, (x + 180, y + 220),
                        Type="To Straight")
        opaque = _new(tree, "CompositorNodeSetAlpha", "opaque " + layer.name, (x + 360, y + 220),
                      Type="Replace Alpha", Alpha=1.0)
        image_links = [link for link in tree.links if link.from_socket == layer.outputs["Image"]]
        alpha_links = [link for link in tree.links if link.from_socket == layer.outputs["Alpha"]]
        tree.links.new(layer.outputs["Image"], straight.inputs["Image"])
        tree.links.new(straight.outputs["Image"], opaque.inputs["Image"])
        sources = [(link, opaque.outputs["Image"]) for link in image_links]
        if alpha_links:   # the tree reads the render's alpha (NTE's soft edge): in an opaque render that is 1
            one = _new(tree, "CompositorNodeSeparateColor", "one " + layer.name, (x + 540, y + 220))
            tree.links.new(opaque.outputs["Image"], one.inputs["Image"])
            sources += [(link, one.outputs["Alpha"]) for link in alpha_links]
        for link, source in sources:
            target = link.to_socket
            moved.append([layer.name, link.from_socket.identifier, link.to_node.name, target.identifier])
            tree.links.remove(link)
            tree.links.new(source, target)
    matte = layers[0].outputs["Alpha"]
    for output in outputs:
        socket = output.inputs[0]
        link = socket.links[0]
        moved.append([link.from_node.name, link.from_socket.identifier, output.name, socket.identifier])
        source = link.from_socket
        tree.links.remove(link)
        x, y = output.location
        drop = _new(tree, "CompositorNodeSetAlpha", "drop " + output.name, (x - 360, y - 220),
                    Type="Replace Alpha", Alpha=1.0)
        keep = _new(tree, "CompositorNodeSetAlpha", "matte " + output.name, (x - 180, y - 220), Type="Apply Mask")
        tree.links.new(source, drop.inputs["Image"])
        tree.links.new(drop.outputs["Image"], keep.inputs["Image"])
        tree.links.new(matte, keep.inputs["Alpha"])
        tree.links.new(keep.outputs["Image"], socket)
    tree[ALPHA_PATCH_KEY] = json.dumps({"links": moved})
    return True


def restore_alpha(scene):
    """Take the patch out of the scene's compositor tree and relink what it moved. Returns True when nodes went.

    A tree a setup rebuilt meanwhile has no patch nodes: only the stale record goes (its links name the old nodes)."""
    tree = getattr(scene, "compositing_node_group", None)
    if tree is None or ALPHA_PATCH_KEY not in tree:
        return False
    nodes = _patch_nodes(tree)
    record = json.loads(tree[ALPHA_PATCH_KEY]).get("links", []) if nodes else []
    for node in nodes:
        tree.nodes.remove(node)
    for from_name, from_id, to_name, to_id in record:
        source, target = tree.nodes.get(from_name), tree.nodes.get(to_name)
        if source is None or target is None:
            continue   # the user deleted that node meanwhile: nothing to link back
        output, socket = _socket(source.outputs, from_id), _socket(target.inputs, to_id)
        if output is not None and socket is not None:
            tree.links.new(output, socket)
    del tree[ALPHA_PATCH_KEY]
    return bool(nodes)


def _apply_output(scene, ratio=None):
    """Transparent backgrounds need an image sequence with alpha; everything else is MP4."""
    render = scene.render
    base = "//renders/shot_" + (ratio or scene.ky_shot_format).replace(":", "x")
    if render.film_transparent:
        render.image_settings.media_type = "IMAGE"
        render.image_settings.file_format = "PNG"
        render.image_settings.color_mode = "RGBA"
        render.filepath = base + "_alpha/frame_"
    else:
        shorts_ready.apply_video_output(render)   # H.264 + AAC sound (S1-80)
        render.filepath = base + "_"  # Blender appends the frame range: shot_9x16_0001-0120.mp4


# ---------------------------------------------------------------- batch render (X-05)
_BATCH_TIMER_STEP = 0.05
_batch = None  # active queued batch render state, or None when idle


def batch_active():
    """True while a queued batch render is running."""
    return _batch is not None


def batch_status_text(index, total, ratio, stopping=False):
    """Status bar text for the running batch format (e.g. 'Batch render: Format 2 of 4 (4:5) · Esc to stop')."""
    if stopping:
        return "Batch render: stopping after Format %d of %d (%s) · press Esc to stop now" % (index + 1, total, ratio)
    return "Batch render: Format %d of %d (%s) · Esc to stop" % (index + 1, total, ratio)


def batch_status():
    """Copy of the active batch render state, or None when idle."""
    if _batch is None:
        return None
    idx = _batch["index"]
    total = len(_batch["formats"])
    ratio = _batch["formats"][idx] if 0 <= idx < total else ""
    return {
        "index": idx,
        "total": total,
        "format": ratio,
        "formats": list(_batch["formats"]),
        "finished": list(_batch["outputs"]),
        "cancel_requested": bool(_batch["cancel_requested"]),
        "status_text": batch_status_text(idx, total, ratio, stopping=bool(_batch["cancel_requested"])),
    }


def _set_status_bar(text):
    """Show `text` (or clear it when None) in every Blender window's status bar and redraw the 3D view."""
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return
    for window in wm.windows:
        try:
            workspace = window.workspace
            screen = window.screen
        except ReferenceError:
            workspace = screen = None
        if workspace is not None:
            workspace.status_text_set(text)
        if screen is not None:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()


def _schedule_on_main(callback):
    """Run `callback` on Blender's main thread once the previous render job has finished tearing down."""
    def _tick():
        if bpy.app.is_job_running("RENDER"):
            return _BATCH_TIMER_STEP
        callback()
        return None

    bpy.app.timers.register(_tick, first_interval=_BATCH_TIMER_STEP)


def _restore_keep_format(scene_name, keep_format):
    scene = bpy.data.scenes.get(scene_name)
    if scene is None:
        return
    shorts_ready.make_shot_ready(scene, keep_format, scene.ky_shot_framing,
                                 fast=scene.ky_shot_fast, show_safe_area=scene.ky_shot_safe_area)


def _finish_batch(cancelled=False, by_esc=False, reason=""):
    global _batch
    if _batch is None:
        return
    state = _batch
    _batch = None
    state["status_setter"](None)
    _restore_keep_format(state["scene_name"], state["keep_format"])
    finished = state["outputs"]
    total = len(state["formats"])
    idx = min(state["index"], max(total - 1, 0))
    ratio = state["formats"][idx] if state["formats"] else ""
    if reason:
        activity.log(bpy.context, activity.WARNING, reason)
    elif cancelled:
        kept = ("%d finished file%s kept" % (len(finished), "" if len(finished) == 1 else "s")
                if finished else "no files finished yet")
        how = " (Esc)" if by_esc else ""
        activity.log(bpy.context, activity.WARNING,
                     "Batch render stopped at Format %d of %d (%s)%s. %s" % (idx + 1, total, ratio, how, kept))
    else:
        folder = os.path.dirname(finished[0]) if finished else ""
        elapsed = max(0.0, time.perf_counter() - state["started"])
        activity.log(bpy.context, activity.SUCCESS,
                     "Batch render done: %d format%s in %s (%.1f s)" % (
                         len(finished), "" if len(finished) == 1 else "s", folder, elapsed))


def _launch_current():
    if _batch is None:
        return
    scene = bpy.data.scenes.get(_batch["scene_name"])
    if scene is None:
        _finish_batch(cancelled=True, reason="Batch render stopped: the scene no longer exists")
        return
    idx = _batch["index"]
    total = len(_batch["formats"])
    ratio = _batch["formats"][idx]
    shorts_ready.make_shot_ready(scene, ratio, scene.ky_shot_framing,
                                 fast=scene.ky_shot_fast, show_safe_area=scene.ky_shot_safe_area)
    _batch["current_output"] = bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start))
    _batch["pending"] = False
    _batch["status_setter"](batch_status_text(idx, total, ratio))
    activity.log(bpy.context, activity.INFO,
                 "Batch render: Format %d of %d (%s) started" % (idx + 1, total, ratio))
    result = _batch["render_call"]()
    if isinstance(result, set) and "CANCELLED" in result:
        _finish_batch(cancelled=True,
                      reason="Batch render stopped: Blender could not start Format %d of %d (%s)" % (
                          idx + 1, total, ratio))


def _step_next():
    if _batch is None:
        return
    if _batch["cancel_requested"]:
        _finish_batch(cancelled=True)
        return
    _launch_current()


@persistent
def _on_render_complete(scene, *_args):
    if _batch is None:
        return
    if scene is not None and scene.name != _batch["scene_name"]:
        return
    _batch["outputs"].append(_batch["current_output"])
    idx = _batch["index"]
    total = len(_batch["formats"])
    ratio = _batch["formats"][idx]
    activity.log(bpy.context, activity.INFO,
                 "Batch render: Format %d of %d (%s) done" % (idx + 1, total, ratio))
    _batch["pending"] = True
    if _batch["cancel_requested"]:
        _batch["schedule_next"](lambda: _finish_batch(cancelled=True))
    elif idx + 1 < total:
        _batch["index"] = idx + 1
        _batch["schedule_next"](_step_next)
    else:
        _batch["schedule_next"](lambda: _finish_batch(cancelled=False))


@persistent
def _on_render_cancel(scene, *_args):
    if _batch is None:
        return
    if scene is not None and scene.name != _batch["scene_name"]:
        return
    _batch["cancel_requested"] = True
    _batch["pending"] = True
    _batch["schedule_next"](lambda: _finish_batch(cancelled=True, by_esc=True))


@persistent
def _on_load_post(*_args):
    global _batch
    if _batch is None:
        return
    setter = _batch["status_setter"]
    _batch = None
    setter(None)


def start_batch_render(scene, formats, *, context=None, render_call=None, schedule_next=None, status_setter=None):
    """Start a non-blocking queued batch render across `formats`, chained via render_complete / render_cancel."""
    global _batch
    ordered = [ratio for ratio in shorts_ready.FORMATS if ratio in (formats or ())]
    if not ordered:
        raise ValueError("Tick at least one format to render")
    if _batch is not None:
        raise RuntimeError("A batch render is already running")
    _batch = {
        "scene_name": scene.name,
        "formats": ordered,
        "index": 0,
        "keep_format": scene.ky_shot_format,
        "outputs": [],
        "current_output": "",
        "cancel_requested": False,
        "pending": False,
        "started": time.perf_counter(),
        "render_call": render_call or (lambda: bpy.ops.render.render("INVOKE_DEFAULT", animation=True)),
        "schedule_next": schedule_next or _schedule_on_main,
        "status_setter": status_setter or _set_status_bar,
    }
    try:
        _launch_current()
    except BaseException:
        state = _batch
        _batch = None
        if state is not None:
            state["status_setter"](None)
            _restore_keep_format(state["scene_name"], state["keep_format"])
        raise
    return batch_status()


def cancel_batch(context=None):
    """Ask the running batch render to stop. Returns True when a batch was running."""
    if _batch is None:
        return False
    _batch["cancel_requested"] = True
    if _batch["pending"]:
        _finish_batch(cancelled=True)
        return True
    idx = _batch["index"]
    total = len(_batch["formats"])
    ratio = _batch["formats"][idx]
    _batch["status_setter"](batch_status_text(idx, total, ratio, stopping=True))
    activity.log(context or bpy.context, activity.INFO,
                 "Batch render will stop after Format %d of %d (%s). Press Esc in the render window to stop now" % (
                     idx + 1, total, ratio))
    return True


def batch_render(scene, formats, render_call=None):
    """Render the animation once per format synchronously. Returns the output paths. The chosen format is put back."""
    if not formats:
        raise ValueError("Tick at least one format to render")
    render_call = render_call or (lambda: bpy.ops.render.render(animation=True))
    keep_format = scene.ky_shot_format
    outputs = []
    try:
        for ratio in [ratio for ratio in shorts_ready.FORMATS if ratio in formats]:
            shorts_ready.make_shot_ready(scene, ratio, scene.ky_shot_framing,
                                         fast=scene.ky_shot_fast, show_safe_area=scene.ky_shot_safe_area)
            render_call()
            outputs.append(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start)))
    finally:
        shorts_ready.make_shot_ready(scene, keep_format, scene.ky_shot_framing,
                                     fast=scene.ky_shot_fast, show_safe_area=scene.ky_shot_safe_area)
    return outputs


# ---------------------------------------------------------------- who is in the render (Q-22)
SOLO_KEY = "ky_shot_solo"   # on the scene: JSON {"rig": name, "hidden": [names of meshes Animate hid from renders]}
PLACE_GAP = 0.3             # metres between a character placed beside the others and them


def _solo(scene):
    text = scene.get(SOLO_KEY)
    if not text:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        activity.log(bpy.context, activity.WARNING, "The 'In render' note could not be read: every character "
                     "is shown as it is now")
        del scene[SOLO_KEY]
        return None
    return value if isinstance(value, dict) else None


def cast(scene):
    """THIS when only one character is put in the render by Animate, else ALL."""
    return "THIS" if _solo(scene) else "ALL"


def _show_all(scene):
    record = _solo(scene)
    shown = 0
    for name in (record or {}).get("hidden", []):
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.hide_render:
            obj.hide_render = False
            shown += 1
    if SOLO_KEY in scene:
        del scene[SOLO_KEY]
    return shown


def set_cast(scene, mode, context=None):
    """In render: THIS (only the picked character renders) or ALL (the characters Animate hid render again).
    Returns a message. A shot already made is framed again for who is in the render now."""
    context = context or bpy.context
    if mode == "ALL":
        shown = _show_all(scene)
        message = "Every character is in the render again" if shown else "Every character is in the render"
    else:
        rig = pm.scene_rig(scene, context.view_layer)
        if rig is None:
            raise ValueError("No character set up by Animate was found in this scene")
        _show_all(scene)
        hidden = []
        for other in character.all_rigs(scene):
            if other == rig:
                continue
            for mesh in pm.character_meshes(scene, [other]):
                if not mesh.hide_render:
                    mesh.hide_render = True
                    hidden.append(mesh.name)
        scene[SOLO_KEY] = json.dumps({"rig": rig.name, "hidden": hidden})
        message = "Only %s is in the render (%d other mesh%s hidden from it)" % (
            character.display_name(rig), len(hidden), "" if len(hidden) == 1 else "es")
    if shorts_ready.shot_made(scene):
        shorts_ready._apply_from_scene(scene, context)
    return message


def _boxes(scene, rigs):
    """(low, high) of the rigs' meshes at the current frame (evaluated bounding boxes), or None."""
    points = [mesh.matrix_world @ Vector(corner) for mesh in pm.character_meshes(scene, rigs)
              for corner in mesh.bound_box]
    if not points:
        return None
    return (Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points))),
            Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points))))


def _own_objects(scene, rig, others):
    """The unparented objects that belong to this character only: the rig, its meshes and its own collections'
    loose objects (light direction empties and the like); nothing another character uses."""
    theirs = set(others) | set(pm.character_meshes(scene, others))
    own = {rig} | {mesh for mesh in pm.character_meshes(scene, [rig]) if mesh.parent is None}
    for collection in rig.users_collection:
        if collection == scene.collection or any(other.name in collection.all_objects for other in others):
            continue
        own |= {obj for obj in collection.all_objects if obj.parent is None}
    return [obj for obj in own if obj not in theirs]


def place_beside(scene, rig):
    """Move a character that stands inside the others to their right, PLACE_GAP apart. Returns a message, or ''
    when nothing needed to move (no other character, or already apart)."""
    others = [other for other in character.all_rigs(scene) if other != rig]
    if not others:
        return ""
    bpy.context.view_layer.update()
    mine, theirs = _boxes(scene, [rig]), _boxes(scene, others)
    if mine is None or theirs is None:
        return ""
    apart = (mine[0].x >= theirs[1].x or mine[1].x <= theirs[0].x
             or mine[0].y >= theirs[1].y or mine[1].y <= theirs[0].y)
    if apart:
        return ""
    objects = _own_objects(scene, rig, others)
    keyed = [obj.name for obj in objects if any(curve.data_path == "location" for curve in action_fcurves(obj))]
    if keyed:
        raise ValueError("%s has location keyframes, so Animate does not move it: move it by hand"
                         % ", ".join(keyed))
    step = theirs[1].x + PLACE_GAP - mine[0].x
    for obj in objects:
        obj.location.x += step
        if _REST_KEY in obj:
            values = list(obj[_REST_KEY])
            values[3] += step   # row 0, column 3 of the stored world matrix: its x translation
            obj[_REST_KEY] = values
    bpy.context.view_layer.update()
    return "%s placed beside the other character%s (%.2f m to the right)" % (
        character.display_name(rig), "" if len(others) == 1 else "s", step)


class KYOUSHVI_OT_PlaceBeside(Operator):
    bl_idname = "kyoushvi.place_beside"
    bl_label = "Side by Side"
    bl_description = ("Move the picked character to the right of the others when they stand inside each other, so "
                      "both show in the shot. Ctrl+Z puts it back")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if len(character.all_rigs(context.scene)) < 2:
            cls.poll_message_set("Only one character in this scene")
            return False
        return pm.scene_rig(context.scene, context.view_layer) is not None

    def execute(self, context):
        scene = context.scene
        rig = pm.scene_rig(scene, context.view_layer)
        try:
            message = place_beside(scene, rig)
        except ValueError as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        if not message:
            self.report({"INFO"}, "The characters already stand apart")
            return {"CANCELLED"}
        if shorts_ready.shot_made(scene):
            shorts_ready._apply_from_scene(scene, context)
        activity.log(context, activity.INFO, message + " · Ctrl+Z")
        self.report({"INFO"}, message)
        return {"FINISHED"}


def draw_cast(layout, context):
    """'In render: This character | All' and Side by Side, shown when the scene has two characters or more."""
    scene = context.scene
    if len(character.all_rigs(scene)) < 2:
        return
    row = layout.row(align=True)
    row.label(text="In render")
    row.prop(scene, "ky_shot_cast", expand=True)
    row.operator(KYOUSHVI_OT_PlaceBeside.bl_idname, text="", icon="ARROW_LEFTRIGHT")


def _get_cast(scene):
    return 0 if cast(scene) == "THIS" else 1


def _set_cast(scene, value):
    mode = "THIS" if value == 0 else "ALL"
    if mode == cast(scene) and mode == "ALL":
        return
    try:
        message = set_cast(scene, mode)
    except ValueError as error:
        activity.log(bpy.context, activity.WARNING, str(error))
        return
    activity.log(bpy.context, activity.INFO, message + " · Ctrl+Z")


# ---------------------------------------------------------------- Blender glue
def _light_update(scene, _context=None):
    try:
        set_light(scene, scene.ky_shot_light)
    except ValueError:
        pass  # the panel shows why the light cannot be turned; the button reports it too


def _background_update(scene, _context=None):
    set_background(scene, scene.ky_shot_background, tuple(scene.ky_shot_bg_bottom), tuple(scene.ky_shot_bg_top))


class KYOUSHVI_OT_BatchRender(Operator):
    bl_idname = "kyoushvi.batch_render"
    bl_label = "Render All Formats"
    bl_description = (
        "Render each ticked format one after another, each into its own file in the renders folder next to "
        "your .blend file. Shows progress for each format; press Esc once in the render window to stop the "
        "whole batch and keep the files already finished"
    )
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        if batch_active():
            cls.poll_message_set("A batch render is already running")
            return False
        return context.scene is not None

    def invoke(self, context, _event):
        if bpy.app.background or context.window is None:
            return self.execute(context)
        scene = context.scene
        if not bpy.data.filepath and scene.render.filepath.startswith("//"):
            self.report({"ERROR"}, "Save the .blend file first, so the videos have a folder to go into")
            return {"CANCELLED"}
        formats = set(scene.ky_batch_formats)
        try:
            status = start_batch_render(scene, formats, context=context)
        except (ValueError, RuntimeError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        if status is not None:
            self.report({"INFO"}, "Batch render started: %d format%s. Press Esc in the render window to stop all" % (
                status["total"], "" if status["total"] == 1 else "s"))
        return {"FINISHED"}

    def execute(self, context):
        scene = context.scene
        if not bpy.data.filepath and scene.render.filepath.startswith("//"):
            self.report({"ERROR"}, "Save the .blend file first, so the videos have a folder to go into")
            return {"CANCELLED"}
        try:
            outputs = batch_render(scene, set(scene.ky_batch_formats))
        except (ValueError, RuntimeError) as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        folder = os.path.dirname(outputs[0]) if outputs else ""
        self.report({"INFO"}, "%d format(s) rendered into %s" % (len(outputs), folder))
        return {"FINISHED"}


class KYOUSHVI_OT_CancelBatchRender(Operator):
    bl_idname = "kyoushvi.cancel_batch_render"
    bl_label = "Cancel Batch"
    bl_description = (
        "Stop the batch render queue after the format running now (finished files stay on disk). "
        "Press Esc in the render window to stop the current format right away"
    )
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, _context):
        return batch_active()

    def execute(self, context):
        if not cancel_batch(context):
            self.report({"INFO"}, "No batch render is running")
            return {"CANCELLED"}
        self.report({"INFO"}, "Batch render cancellation requested")
        return {"FINISHED"}


def draw(layout, context):
    """Light and background rows of the Shot step."""
    scene = context.scene
    # The light direction lives in Character > Look since revision R1.5.
    column = layout.column(align=True)
    column.label(text="Background")
    column.row(align=True).prop(scene, "ky_shot_background", expand=True)
    if scene.ky_shot_background in ("SOLID", "GRADIENT"):
        row = column.row(align=True)
        row.prop(scene, "ky_shot_bg_bottom", text="")
        if scene.ky_shot_background == "GRADIENT":
            row.prop(scene, "ky_shot_bg_top", text="")
    elif scene.ky_shot_background == "TRANSPARENT":
        activity.draw_wrapped(column, context, "IMAGE_RGB_ALPHA", "Transparent: saved as PNG frames with alpha")
        ae_bridge.draw(column, context)   # E-06: audio.wav + markers.json beside the frames


def draw_batch(layout, context, main_scale=1.25):
    """The Render several formats section: the formats to tick, then its one main button (or live progress)."""
    scene = context.scene
    status = batch_status()
    if status is not None:
        box = layout.box()
        box.label(text="Rendering Format %d of %d (%s)" % (status["index"] + 1, status["total"], status["format"]),
                  icon="RENDER_ANIMATION")
        if status["finished"]:
            box.label(text="%d of %d done" % (len(status["finished"]), status["total"]), icon="CHECKMARK")
        note = ("Stopping after this format · press Esc to stop now"
                if status["cancel_requested"] else "Press Esc in the render window to stop all")
        box.label(text=note, icon="INFO")
        row = layout.row()
        row.scale_y = main_scale
        row.operator(KYOUSHVI_OT_CancelBatchRender.bl_idname, icon="CANCEL")
        return
    layout.row(align=True).prop(scene, "ky_batch_formats")
    row = layout.row()
    row.scale_y = main_scale
    row.operator(KYOUSHVI_OT_BatchRender.bl_idname, icon="RENDER_ANIMATION")


_FORMAT_ITEMS = [(ratio, ratio, "%d x %d" % size) for ratio, size in shorts_ready.FORMATS.items()]
_SCENE_PROPERTIES = {
    "ky_shot_light": bpy.props.EnumProperty(
        name="Light", default="FRONT", update=_light_update,
        description="Where the light on the character comes from",
        items=[("FRONT", "Front", "The direction the setup gave it"),
               ("LEFT", "Left", "Light from the left side of the frame"),
               ("RIGHT", "Right", "Light from the right side of the frame"),
               ("BACK", "Back", "From behind, for a rim light look")]),
    "ky_shot_background": bpy.props.EnumProperty(
        name="Background", default="KEEP", update=_background_update,
        description="What is seen behind the character",
        items=[("KEEP", "Keep", "Leave the background as it was"),
               ("SOLID", "Solid", "One colour"),
               ("GRADIENT", "Gradient", "Two colours, bottom to top"),
               ("TRANSPARENT", "Alpha", "No background (transparent): PNG frames with alpha, for After Effects")]),
    "ky_shot_bg_bottom": bpy.props.FloatVectorProperty(
        name="Bottom Colour", subtype="COLOR", size=4, min=0.0, max=1.0, default=(0.9, 0.9, 0.92, 1.0),
        update=_background_update, description="Background colour (bottom of the frame for a gradient)"),
    "ky_shot_bg_top": bpy.props.FloatVectorProperty(
        name="Top Colour", subtype="COLOR", size=4, min=0.0, max=1.0, default=(0.55, 0.65, 0.85, 1.0),
        update=_background_update, description="Colour at the top of the frame for a gradient"),
    "ky_batch_formats": bpy.props.EnumProperty(
        name="Formats", options={"ENUM_FLAG"}, items=_FORMAT_ITEMS, default={"9:16", "4:5"},
        description="Formats Render All Formats makes"),
    "ky_shot_cast": bpy.props.EnumProperty(
        name="In Render", get=_get_cast, set=_set_cast, options=set(),
        description="Who is in the render (and in the shot): the picked character only, or every character",
        items=[("THIS", "This Character", "Only the picked character renders; the others stay in the viewport", 0),
               ("ALL", "All", "Every character renders and the shot frames them all", 1)]),
}

_CLASSES = (KYOUSHVI_OT_BatchRender, KYOUSHVI_OT_CancelBatchRender, KYOUSHVI_OT_PlaceBeside)
_HANDLERS = (
    ("render_complete", _on_render_complete),
    ("render_cancel", _on_render_cancel),
    ("load_post", _on_load_post),
)


def register():
    ae_bridge.register()
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for handler_list, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, handler_list)
        if function not in handlers:
            handlers.append(function)


def unregister():
    global _batch
    if _batch is not None:
        setter = _batch["status_setter"]
        _batch = None
        setter(None)
    for handler_list, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, handler_list)
        if function in handlers:
            handlers.remove(function)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    ae_bridge.unregister()
