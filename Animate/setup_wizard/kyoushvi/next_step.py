# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The Next step card (U-03): one line at the top of the Animate sidebar that says what to do next for the picked
character and the scene, with one button that does it.

The journey of a short, in order (STEPS): a character, the frame rate (asked once, right after the setup), the song,
a range that stays inside the song, a motion, a lipsync from the vocal, the character inside the camera, the file
saved, the video rendered. The card shows only the first step that is not met; a met step is never shown, and when
every step is met the card draws nothing. Each fix is an existing Animate (or Blender) button: Set Up Character,
shorts_ready.set_frame_rate through kyoushvi.next_step_fps, Add Song / Fit to Song (song.py), Make Dance, Lipsync,
Make Shot Ready, Save and Render Video, so each click is one operator and one undo step.

The checks run once per change, not per redraw: next_step() goes through animate_ui's draw memo (X-03), and every
piece of data that changes the answer without a depsgraph update (the fps choice, the frame range, the camera and
character placement, the file's saved state, a finished render) is part of the memo key.

Spec: docs/kyoushvi/specs/U-03.md. Findings: UX-06, UX-V3, PRODUCT-03. Decision D-6 (30 fps by default).
"""
import os
from collections import namedtuple

import bpy
from bpy.app.handlers import persistent
from bpy.props import IntProperty, StringProperty
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import character, results, song

FPS_MARK = "ky_fps_chosen"        # on the scene: the frame rate picked on the card (asked once per scene)
SKIPPED = "ky_next_skipped"       # on the scene: optional steps the user chose to skip (comma separated ids)
FPS_CHOICES = (24, 30, 60)
DEFAULT_FPS = 30                  # D-6: shorts are 30 fps
SKIPPABLE = ("LIPSYNC",)          # a dance-only short has no vocal

Step = namedtuple("Step", "id text icon")
STEPS = (
    Step("CHARACTER", "Next: set up a character", "USER"),
    Step("FPS", "Next: frame rate (fps)", "TIME"),
    Step("SONG", "Next: add the song", "SOUND"),
    Step("RANGE", "Next: fit the scene to the song", "ARROW_LEFTRIGHT"),
    Step("MOTION", "Next: make it dance", "ARMATURE_DATA"),
    Step("LIPSYNC", "Next: lipsync the vocal", "SPEAKER"),
    Step("FRAME", "Next: frame the character", "CAMERA_DATA"),
    Step("SAVE", "Next: save the file", "FILE_TICK"),
    Step("VIDEO", "Next: render the video", "RENDER_ANIMATION"),
)
_BY_ID = {step.id: step for step in STEPS}
_render_epoch = 0


# ---------------------------------------------------------------- the checks
def _skipped(scene):
    return set(filter(None, str(scene.get(SKIPPED, "")).split(",")))


def _has_motion(rig):
    return (results.has_result(rig, results.DANCE) or results.has_result(rig, results.WALK)
            or "ky_vmd" in rig)


def _fps_chosen(scene, rig):
    """Picked on the card, or already animated at this rate (fps comes before animating: no question after)."""
    return scene.get(FPS_MARK) is not None or _has_motion(rig) or results.has_result(rig, results.LIPSYNC)


def _range_in_song(scene):
    span = song.frame_range(scene)
    return span is not None and span[0] <= scene.frame_start and scene.frame_end <= span[1]


def _in_frame(context, scene, rig):
    """The character's meshes (their evaluated bounding boxes, at the current frame) inside the camera's picture."""
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    camera = scene.camera
    if camera is None:
        return False
    meshes = [obj for obj in scene.objects if obj.type == "MESH"
              and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers)] or [rig]
    depsgraph = context.evaluated_depsgraph_get()
    for obj in meshes:
        evaluated = obj.evaluated_get(depsgraph)
        for corner in evaluated.bound_box:
            x, y, z = world_to_camera_view(scene, camera, evaluated.matrix_world @ Vector(corner))
            if z <= 0.0 or not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                return False
    return True


def video_file(scene):
    """The file Render Video writes for this scene (the movie, or the first image of a sequence)."""
    return bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start))


def _rendered(scene):
    """A video for this file exists and is newer than the last save (a change saved after it needs a new one)."""
    movie = video_file(scene)
    blend = bpy.data.filepath
    return bool(blend) and os.path.isfile(movie) and os.path.getmtime(movie) >= os.path.getmtime(blend)


def _met(step_id, context, scene, rig):
    if step_id == "CHARACTER":
        return rig is not None
    if step_id == "FPS":
        return _fps_chosen(scene, rig)
    if step_id == "SONG":
        return song.strip(scene) is not None
    if step_id == "RANGE":
        return _range_in_song(scene)
    if step_id == "MOTION":
        return _has_motion(rig)
    if step_id == "LIPSYNC":
        return step_id in _skipped(scene) or results.has_result(rig, results.LIPSYNC)
    if step_id == "FRAME":
        return _in_frame(context, scene, rig)
    if step_id == "SAVE":
        return bool(bpy.data.filepath) and not bpy.data.is_dirty
    if step_id == "VIDEO":
        return _rendered(scene)
    raise ValueError("unknown step %r" % step_id)


def first_unmet(context, scene, rig):
    """The id of the first step not met, or "" when the short is done (uncached)."""
    for step in STEPS:
        if not _met(step.id, context, scene, rig):
            return step.id
    return ""


def _matrix_key(obj):
    return tuple(tuple(row) for row in obj.matrix_world) if obj is not None else ()


def _key(scene, rig):
    """Everything that changes the answer without a depsgraph update (X-03: the draw epoch covers the rest)."""
    from setup_wizard.kyoushvi import animate_ui
    render = scene.render
    camera = scene.camera
    editor = scene.sequence_editor
    return (
        "next_step", animate_ui._draw_epoch, character._epoch, _render_epoch, scene.as_pointer(),
        animate_ui._rig_signature(rig), _matrix_key(rig),
        scene.get(FPS_MARK), str(scene.get(SKIPPED, "")), render.fps, render.fps_base, render.filepath,
        scene.frame_start, scene.frame_end, len(editor.strips_all) if editor is not None else -1,
        camera.as_pointer() if camera is not None else 0, _matrix_key(camera),
        (camera.data.lens, camera.data.shift_x, camera.data.shift_y) if camera is not None else (),
        render.resolution_x, render.resolution_y, bpy.data.filepath, bpy.data.is_dirty,
    )


def next_step(context):
    """The step the card shows (a Step), or None when every step is met."""
    from setup_wizard.kyoushvi import animate_ui
    scene = getattr(context, "scene", None)
    if scene is None:
        return None
    rig = character.current(context)
    found = animate_ui._draw_memo(_key(scene, rig), lambda: first_unmet(context, scene, rig))
    return _BY_ID.get(found)


# ---------------------------------------------------------------- the card
def _draw_fix(layout, step):
    if step.id == "CHARACTER":
        layout.operator("kyoushvi.setup_character", text="Set Up Character...", icon="FILEBROWSER")
    elif step.id == "FPS":
        row = layout.row(align=True)
        for fps in FPS_CHOICES:   # 30 is lit: the default for shorts (D-6)
            row.operator(KYOUSHVI_OT_NextStepFps.bl_idname, text="%d" % fps, depress=fps == DEFAULT_FPS).fps = fps
    elif step.id == "SONG":
        layout.operator("kyoushvi.add_song", text="Add Song...", icon="SOUND")
    elif step.id == "RANGE":
        layout.operator("kyoushvi.fit_song", text="Fit to Song", icon="ARROW_LEFTRIGHT")
    elif step.id == "MOTION":
        layout.operator("kyoushvi.make_bounce", text="Make Dance", icon="ARMATURE_DATA")
    elif step.id == "LIPSYNC":
        row = layout.row(align=True)
        row.operator("kyoushvi.lipsync", text="Lipsync from Vocal...", icon="SPEAKER")
        row.operator(KYOUSHVI_OT_NextStepSkip.bl_idname, text="", icon="X").step = step.id
    elif step.id == "FRAME":
        layout.operator("kyoushvi.make_shot_ready", text="Make Shot Ready", icon="CAMERA_DATA")
    elif step.id == "SAVE":
        layout.operator("wm.save_mainfile", text="Save", icon="FILE_TICK")
    elif step.id == "VIDEO":
        layout.operator("render.render", text="Render Video", icon="RENDER_ANIMATION").animation = True


def draw_card(layout, context):
    """The Next step card: one short line and its one fix. Draws nothing when the short is done."""
    step = next_step(context)
    if step is None:
        return
    column = layout.box().column(align=True)
    column.label(text=step.text, icon=step.icon)
    _draw_fix(column, step)


# ---------------------------------------------------------------- operators
class KYOUSHVI_OT_NextStepFps(Operator):
    bl_idname = "kyoushvi.next_step_fps"
    bl_label = "Frame Rate"
    bl_description = ("Set how many pictures per second the short has, before you animate (30 is usual for "
                      "shorts). A scene as long as its song stays as long as the song. Change it later in Shot > "
                      "More > Shot options")
    bl_options = {"REGISTER", "UNDO"}

    fps: IntProperty(name="Frames per Second", default=DEFAULT_FPS, min=1, max=240)

    def execute(self, context):
        from setup_wizard.kyoushvi import shorts_ready
        scene = context.scene
        shorts_ready.set_frame_rate(scene, self.fps)   # the one place Animate sets the frame rate
        scene[FPS_MARK] = self.fps
        self.report({"INFO"}, "The short is %d fps" % self.fps)
        return {"FINISHED"}


class KYOUSHVI_OT_NextStepSkip(Operator):
    bl_idname = "kyoushvi.next_step_skip"
    bl_label = "Skip This Step"
    bl_description = "This short does not need this step: the Next card moves on to the step after it"
    bl_options = {"REGISTER", "UNDO"}

    step: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        if self.step not in SKIPPABLE:
            self.report({"WARNING"}, "This step cannot be skipped")
            return {"CANCELLED"}
        scene = context.scene
        scene[SKIPPED] = ",".join(sorted(_skipped(scene) | {self.step}))
        return {"FINISHED"}


@persistent
def _on_render_end(*_args):
    """A finished (or cancelled) render may have written the video: the card looks again."""
    global _render_epoch
    _render_epoch += 1


_CLASSES = (KYOUSHVI_OT_NextStepFps, KYOUSHVI_OT_NextStepSkip)
_HANDLERS = ("render_complete", "render_cancel")


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_render_end not in handlers:
            handlers.append(_on_render_end)


def unregister():
    for name in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_render_end in handlers:
            handlers.remove(_on_render_end)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
