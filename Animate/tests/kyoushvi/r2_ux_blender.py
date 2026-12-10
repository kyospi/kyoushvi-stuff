# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R2 step 1 (foundation): Activity log, one character picker for every feature, and the
Full look | Fast preview switch with its options popover. Step 2: the Animate tab's eight sections
(status headers, one Make/Update button each, Clear in the header, the empty-state card) and hair,
cloth and chest baked again by themselves after a new walk. Synthetic scene, no game assets.

Spec: docs/kyoushvi/specs/R2.md (plan R2, step 1).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/r2_ux_blender.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="r2_ux_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(work / "config")  # the pose library section reads it: keep it empty


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    """Records what a draw function asks for; any other layout call returns another FakeLayout."""

    def __init__(self, log=None):
        self.log = log if log is not None else {
            "labels": [], "operators": [], "props": [], "tabs": [], "popovers": [], "icons": []}

    def label(self, text="", icon="NONE", **_kwargs):
        self.log["labels"].append(text)
        self.log["icons"].append(icon)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def prop_enum(self, _data, name, value, text=None, icon="NONE", **_kwargs):
        if name not in self.log["props"]:
            self.log["props"].append(name)
        self.log["tabs"].append((value, text, icon))

    def popover(self, panel="", **_kwargs):
        self.log["popovers"].append(panel)

    def panel_prop(self, data, name):
        return FakeLayout(self.log), (FakeLayout(self.log) if getattr(data, name) else None)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


def draw_panel(panel, context=None, method="draw"):
    layout = FakeLayout()
    getattr(panel, method)(SimpleNamespace(layout=layout), context or bpy.context)
    return layout.log


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import activity, animate_ui  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui  # noqa: E402

scene = bpy.context.scene
view_layer = bpy.context.view_layer
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# ================================================================ Activity
activity.clear()
check("A1 every Animate operator is hooked so its reports reach Activity",
      all(activity.is_captured(cls) for cls in activity.operator_classes("setup_wizard.kyoushvi")),
      [cls.__name__ for cls in activity.operator_classes("setup_wizard.kyoushvi") if not activity.is_captured(cls)])
result = bpy.ops.kyoushvi.pose_character()  # no character yet: reports a warning and stops
latest = activity.entries()[0] if activity.entries() else {}
check("A2 an operator's warning report lands in Activity with the warning icon",
      result == {"CANCELLED"} and latest.get("level") == activity.WARNING and "No character" in latest.get("text", "")
      and activity.ICONS[latest.get("level")] == "ERROR", latest)
for number in range(9):
    activity.log(bpy.context, activity.SUCCESS, "step %d" % number)
texts = [entry["text"] for entry in activity.entries()]
check("A3 Activity keeps the last 6 entries, newest first", texts == ["step %d" % n for n in range(8, 2, -1)], texts)
activity.log(bpy.context, activity.SUCCESS, "step 8")
check("A3 the same message twice in a row becomes one line with a count",
      activity.entries()[0]["count"] == 2 and len(activity.entries()) == 6, activity.entries()[0])
check("A3 the four levels use the CHECKMARK, ERROR, INFO and CANCEL icons (S1-04 added a red ERROR level)",
      activity.ICONS == {activity.SUCCESS: "CHECKMARK", activity.WARNING: "ERROR", activity.INFO: "INFO",
                         activity.ERROR: "CANCEL"})
check("A3 report types map to levels",
      activity.level_for_report({"INFO"}) == activity.SUCCESS and activity.level_for_report({"ERROR"}) == activity.ERROR
      and activity.level_for_report({"WARNING"}) == activity.WARNING and activity.level_for_report({"DEBUG"}) is None)
marker = "R2 activity marker 7f3a"
activity.log(bpy.context, activity.INFO, marker)
saved = work / "saved.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(saved), copy=True, compress=False)
check("A4 Activity is not written to the .blend file", marker.encode() not in saved.read_bytes())
check("A4 Activity is a panel of its own that starts closed (U-02 B3; Blender keeps its fold state)",
      "DEFAULT_CLOSED" in getattr(animate_ui.KYOUSHVI_PT_AnimateActivity, "bl_options", set())
      and not hasattr(activity, "OPEN_PROP"))
bpy.ops.kyoushvi.clear_activity()
check("A5 Clear empties Activity", activity.entries() == [])

panel = animate_ui.KYOUSHVI_PT_AnimateActivity
siblings = [cls for cls in animate_ui._CLASSES
            if issubclass(cls, bpy.types.Panel) and cls is not panel and cls.bl_region_type == "UI"]
from setup_wizard.kyoushvi import ae_curve as _ae_curve, animate_sections as _sections  # noqa: E402
siblings += list(_sections.SECTIONS) + [_ae_curve.KYOUSHVI_PT_Easing]
shown_in = []
for tab, *_rest in animate_ui.TABS:
    scene.ky_tab = tab
    if not hasattr(panel, "poll") or panel.poll(bpy.context):
        shown_in.append(tab)
scene.ky_tab = "CHARACTER"
check("A6 Activity is the last top-level panel, on every tab, with a header of its own",
      panel.is_registered and shown_in == [tab[0] for tab in animate_ui.TABS] and not getattr(panel, "bl_parent_id", "")
      and "HIDE_HEADER" not in getattr(panel, "bl_options", set()) and all(panel.bl_order > cls.bl_order for cls in siblings),
      (shown_in, panel.bl_order))
empty = draw_panel(panel, method="draw_header_preset")
check("A6 while the list is empty its header has no greyed-out Clear, a blank keeps its place",
      empty["operators"] == [] and empty["icons"] == ["BLANK1"], empty)
activity.log(bpy.context, activity.INFO, "something")
filled = draw_panel(panel, method="draw_header_preset")
check("A6 with entries its header has the Clear button", filled["operators"] == ["kyoushvi.clear_activity"], filled)
activity.clear()
empty = draw_panel(panel)
check("A6 an empty Activity says what it is for", any("shows up here" in text for text in empty["labels"]), empty)

# ================================================================ synthetic characters
texture_path = work / "T_body_D.png"
writer = bpy.data.images.new("writer", 4, 4)
writer.generated_color = (0.9, 0.1, 0.1, 1.0)
writer.save(filepath=str(texture_path))
texture = bpy.data.images.load(str(texture_path))


def make_material(name, image=None):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    if image is not None:
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    return material


textured = make_material("BodyMat", texture)
untextured = make_material("NoTexMat")


def make_character(name, character):
    rig = bpy.data.objects.new(name + "Rig", bpy.data.armatures.new(name + "Rig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = character
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, 0.0, z) for z in (0, 1) for x in (0, 1, 2)], [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    for material in (textured, untextured):
        mesh.materials.append(material)
    for index, polygon in enumerate(mesh.polygons):
        polygon.material_index = index
    body = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    body.modifiers.new("Outline", "SOLIDIFY")
    return rig, body


def viewport_materials(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    return [mesh.materials[p.material_index].original if mesh.materials[p.material_index] else None
            for p in mesh.polygons]


def modifier_flags(obj):
    return {m.name: (m.show_viewport, m.show_render) for m in obj.modifiers}


def scene_settings():
    render = scene.render
    return (render.use_simplify, render.simplify_subdivision, render.simplify_subdivision_render,
            round(render.simplify_child_particles, 3), scene.sync_mode, scene.eevee.use_shadows)


# ---- the switch with no character: nothing to make light ----
activity.clear()
scene.ky_view_mode = "FAST"
check("P0 Fast preview without a character stays on Full look and says why",
      scene.ky_view_mode == "FULL" and not pm.is_enabled(scene)
      and activity.entries() and activity.entries()[0]["level"] == activity.WARNING, activity.entries())

hero_rig, hero_body = make_character("Hero", "Changli")
side_rig, side_body = make_character("Side", "Yvonne")

# ================================================================ one rig for every feature
from setup_wizard.kyoushvi import (anti_stiff, bounce, chest_bounce, face_sliders, magic, pose_library,  # noqa: E402
                                   ragdoll, shorts_ready, shot_extras, sway_spring, walk_generator)


def every_feature_rig():
    context = bpy.context
    subject = shorts_ready._subject(scene)
    return {
        "walk": walk_generator.find_rig(context), "bounce": bounce.find_rig(context),
        "chest": chest_bounce.find_rig(context), "magic": magic.find_rig(context),
        "spring": sway_spring.find_rig(context), "idle": anti_stiff.find_rig(context),
        "ragdoll": ragdoll.find_rig(context), "library": pose_library.find_rig(context),
        "face": face_sliders.current_rig(context), "light": shot_extras._rig(scene),
        "shot": subject[2] if subject else None,
    }


def all_are(rig):
    rigs = every_feature_rig()
    return all(value == rig for value in rigs.values()), {key: getattr(value, "name", None) for key, value in rigs.items()}


scene.ky_character = None
view_layer.objects.active = None
ok, detail = all_are(hero_rig)
check("C1 with nothing picked or active every feature uses the first character", ok, detail)
view_layer.objects.active = side_body
ok, detail = all_are(side_rig)
check("C1 selecting a character's mesh makes every feature use that character", ok, detail)
view_layer.objects.active = hero_rig
scene.ky_character = side_rig
ok, detail = all_are(side_rig)
check("C2 the picked character wins over the active one, for every feature", ok, detail)
check("C2 the Character tab names the picked character", animate_ui._character_line(bpy.context)[0] == "Yvonne",
      animate_ui._character_line(bpy.context))
check("C2 the dropdown shows the picked character", scene.ky_character_choice == side_rig.name,
      scene.ky_character_choice)
scene.ky_character_choice = hero_rig.name
check("C3 choosing in the dropdown picks that character",
      scene.ky_character == hero_rig and pm.current_rig(bpy.context) == hero_rig, scene.ky_character)
view_layer.objects.active = side_rig
for obj in bpy.context.selected_objects:
    obj.select_set(False)
scene.ky_character_choice = hero_rig.name  # unchanged pick: still makes it the active object
check("C3 in Object Mode the picked character also becomes the active, selected object",
      view_layer.objects.active == hero_rig and hero_rig.select_get(), view_layer.objects.active)
scene.ky_character = side_rig
scene.collection.objects.unlink(side_rig)
check("C4 a picked character that left the scene is ignored",
      pm.current_rig(bpy.context) in (hero_rig,) and pm.find_characters(scene) == [hero_rig])
scene.collection.objects.link(side_rig)
scene.ky_character = None

main = draw_panel(animate_ui.KYOUSHVI_PT_Animate)
check("C5 the picker shows under the tabs when the scene has two characters",
      "ky_character_choice" in main["props"]
      and main["props"].index("ky_character_choice") > main["props"].index("ky_tab"), main["props"])
scene.collection.objects.unlink(side_rig)
single = draw_panel(animate_ui.KYOUSHVI_PT_Animate)
check("C5 with one character there is no picker", "ky_character_choice" not in single["props"], single["props"])
scene.collection.objects.link(side_rig)

# ================================================================ header
check("H1 the header has the Full look | Fast preview switch, not the wide toggle button",
      main["props"][:1] == ["ky_view_mode"] and "kyoushvi.toggle_performance_mode" not in main["operators"],
      main)
check("H1 the switch has exactly the two looks",
      [item.identifier for item in bpy.types.Scene.bl_rna.properties["ky_view_mode"].enum_items] == ["FULL", "FAST"]
      and [item.name for item in bpy.types.Scene.bl_rna.properties["ky_view_mode"].enum_items]
      == ["Full look", "Fast preview"])
check("H2 small buttons next to the switch open Reference and Fast preview options (U-02 B3)",
      main["popovers"] == ["KYOUSHVI_PT_ReferencePopover", "KYOUSHVI_PT_FastPreviewOptions"], main["popovers"])
options = bpy.types.KYOUSHVI_PT_FastPreviewOptions
check("H2 the options popover is registered and never drawn as a sidebar section",
      options.is_registered and options.bl_region_type == "HEADER")
popover = draw_panel(options)
check("H2 the popover holds the texture limit and the fps measurement",
      "ky_perf_limit_textures" in popover["props"] and "kyoushvi.measure_playback_fps" in popover["operators"], popover)
icons = [tab[3] for tab in animate_ui.TABS]
check("H3 every tab has its own icon", len(set(icons)) == 5 and "NONE" not in icons, icons)
check("H3 the tabs are not oversized", animate_ui.TAB_SCALE_Y <= 1.2, animate_ui.TAB_SCALE_Y)
wide_tabs = [tab for tab in main["tabs"] if tab[0] in [t[0] for t in animate_ui.TABS]]
check("H3 a wide sidebar labels every tab", all(text for _value, text, _icon in wide_tabs) and len(wide_tabs) == 5,
      wide_tabs)
narrow_context = SimpleNamespace(scene=scene, view_layer=view_layer, preferences=bpy.context.preferences,
                                 region=SimpleNamespace(width=220), window_manager=bpy.context.window_manager)
scene.ky_tab = "SHOT"
narrow = draw_panel(animate_ui.KYOUSHVI_PT_Animate, narrow_context)
labelled = [value for value, text, _icon in narrow["tabs"] if text]
check("H3 a narrow sidebar shows icons and names only the open tab", labelled == ["SHOT"], narrow["tabs"])
# Blender keeps the clicked button from the last redraw; the open tab must be another property than the
# closed ones, or the clicked icon-only button keeps its centred icon under the new name.
check("H4 the closed tabs use their own property, the open tab ky_tab",
      "ky_tab" in narrow["props"] and "ky_tab_switch" in narrow["props"], narrow["props"])
scene.ky_tab_switch = "POLISH"
check("H4 a closed tab opens its tab", scene.ky_tab == "POLISH" and scene.ky_tab_switch == "POLISH", scene.ky_tab)
scene.ky_tab = "CHARACTER"

# ================================================================ the switch, both ways
flags_before = {obj.name: modifier_flags(obj) for obj in (hero_body, side_body)}
materials_before = {obj.name: viewport_materials(obj) for obj in (hero_body, side_body)}
settings_before = scene_settings()
datablocks_before = (len(bpy.data.materials), len(bpy.data.node_groups))
activity.clear()
scene.ky_view_mode = "FAST"
check("P1 Fast preview switches Performance Mode on", pm.is_enabled(scene) and scene.ky_view_mode == "FAST")
light = viewport_materials(hero_body)
check("P1 the viewport shows the light material", light[0] is not None and light[0].name.startswith(pm.LOW_PREFIX),
      [getattr(m, "name", None) for m in light])
check("P1 the switch reports to Activity",
      activity.entries() and activity.entries()[0]["level"] == activity.SUCCESS
      and "Fast preview on" in activity.entries()[0]["text"], activity.entries())
status = activity.performance_line(scene)
check("P2 Activity carries the Fast preview status line", "material" in status and "full look" in status, status)
header_on = draw_panel(animate_ui.KYOUSHVI_PT_Animate)
check("P2 the header no longer shows the counts", not any("material" in text for text in header_on["labels"]),
      header_on["labels"])
activity_on = draw_panel(animate_ui.KYOUSHVI_PT_AnimateActivity)
check("P2 the Activity section draws the status line and the entry",
      any(text.startswith("Fast preview:") for text in activity_on["labels"])
      and any("Fast preview on" in text for text in activity_on["labels"]), activity_on["labels"])
scene.ky_view_mode = "FAST"  # same value again: nothing happens
check("P3 choosing Fast preview again changes nothing", pm.is_enabled(scene) and len(activity.entries()) == 1)
scene.ky_view_mode = "FULL"
check("P4 Full look switches Performance Mode off", not pm.is_enabled(scene) and scene.ky_view_mode == "FULL")
check("P4 the original materials are back exactly",
      {obj.name: viewport_materials(obj) for obj in (hero_body, side_body)} == materials_before)
check("P4 modifiers and scene settings are back exactly",
      {obj.name: modifier_flags(obj) for obj in (hero_body, side_body)} == flags_before
      and scene_settings() == settings_before)
check("P4 no light material or node group is left behind",
      (len(bpy.data.materials), len(bpy.data.node_groups)) == datablocks_before
      and not any(m.name.startswith(pm.LOW_PREFIX) for m in bpy.data.materials))
check("P4 the status line is gone once the full look is back", activity.performance_line(scene) == "")
# The old toggle operator stays registered and runs the same code.
check("P5 the toggle operator still works (old files and shortcuts)",
      bpy.ops.kyoushvi.toggle_performance_mode() == {"FINISHED"} and scene.ky_view_mode == "FAST"
      and bpy.ops.kyoushvi.toggle_performance_mode() == {"FINISHED"} and scene.ky_view_mode == "FULL"
      and {obj.name: viewport_materials(obj) for obj in (hero_body, side_body)} == materials_before)
check("P5 the toggle operator's reports also land in Activity",
      activity.entries() and "Full look" in activity.entries()[0]["text"], activity.entries()[:2])

# ================================================================ step 2: the Animate tab's sections
from setup_wizard.kyoushvi import ae_curve, animate_sections, pose_library, results  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402


class Node:
    """A richer fake layout: every operator remembers its text, icon, and the scale_y / alert / enabled
    of the rows around it, so a test can tell the section's main button from the others."""

    def __init__(self, log, parent=None):
        self.__dict__.update(_log=log, _parent=parent)

    @staticmethod
    def new_log():
        return {"operators": [], "labels": [], "props": [], "enums": [], "folds": []}

    def _chain(self):
        node = self
        while node is not None:
            yield node.__dict__
            node = node.__dict__["_parent"]

    def _inherited(self, name, default):
        return next((values[name] for values in self._chain() if name in values), default)

    def operator(self, idname, text=None, icon="NONE", **_kwargs):
        props = SimpleNamespace()
        self._log["operators"].append({
            "idname": idname, "text": text, "icon": icon, "props": props,
            "scale_y": self._inherited("scale_y", 1.0), "alert": self._inherited("alert", False),
            "enabled": all(values.get("enabled", True) for values in self._chain())})
        return props

    def label(self, text="", icon="NONE", **_kwargs):
        self._log["labels"].append((text, icon))

    def prop(self, _data, name, icon="NONE", **_kwargs):
        self._log["props"].append((name, icon))

    def prop_enum(self, _data, name, value, text=None, icon="NONE", **_kwargs):
        self._log["enums"].append((name, value, text, icon))

    open_folds = set()  # folds a check opens, as if the user had clicked them

    def panel(self, idname, default_closed=False):
        self._log["folds"].append((idname, default_closed))
        closed = default_closed and idname not in Node.open_folds
        return Node(self._log, self), (None if closed else Node(self._log, self))

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Node(self._log, self)


def draw_section(cls, method="draw"):
    log = Node.new_log()
    getattr(cls, method)(SimpleNamespace(layout=Node(log)), bpy.context)
    return log


def main_buttons(log):
    return [op for op in log["operators"] if abs(op["scale_y"] - animate_sections.MAIN_SCALE_Y) < 1e-6]


def label_texts(log):
    return [text for text, _icon in log["labels"]]


def all_registered_subclasses(cls):
    for sub in cls.__subclasses__():
        if getattr(sub, "is_registered", False):
            yield sub
        yield from all_registered_subclasses(sub)


sections = [cls for cls in all_registered_subclasses(bpy.types.Panel)
            if cls.__module__.startswith("setup_wizard.kyoushvi.") and getattr(cls, "bl_space_type", "") == "VIEW_3D"
            and getattr(cls, "tab", "") in ("BODY", "FACE", "POLISH")] + [ae_curve.KYOUSHVI_PT_Easing]
expected = ["Motion", "Poses & library", "Hands", "Ragdoll (Beta)", "Expressions & eyes", "Lipsync",
            "Make it alive", "Hair & cloth", "Easing"]
check("S1 Body, Face and Polish hold the 9 task sections (U-02 B3)",
      len(sections) == 9 and sorted(cls.bl_label for cls in sections) == sorted(expected),
      sorted(cls.bl_label for cls in sections))
ordered = list(animate_sections.SECTIONS) + [ae_curve.KYOUSHVI_PT_Easing]
check("S1 they are top-level panels of the Animate sidebar tab, ordered by bl_order, Easing last on Polish",
      [cls.bl_label for cls in sorted(sections, key=lambda cls: cls.bl_order)] == expected
      and [cls.bl_order for cls in ordered] == sorted(cls.bl_order for cls in ordered)
      and all(not getattr(cls, "bl_parent_id", "") and cls.bl_category == "Animate" for cls in sections)
      and animate_ui.ORDER["shader"] < animate_ui.SECTION_ORDER and animate_sections.EASING_ORDER < animate_ui.ORDER["shot"],
      [(cls.bl_label, cls.bl_order) for cls in ordered])
scene.ky_tab = "CHARACTER"
check("S1 the Body/Face/Polish sections do not show on the Character tab",
      not any(cls.poll(bpy.context) for cls in sections))
gone = [name for name in ("KYOUSHVI_PT_AnimateWalk", "KYOUSHVI_PT_AnimateWalkAdjust", "KYOUSHVI_PT_AnimateBounce",
                          "KYOUSHVI_PT_AnimateIdle", "KYOUSHVI_PT_AnimateMagic", "KYOUSHVI_PT_AnimateAnimateAdvanced")
        if hasattr(bpy.types, name)]
check("S1 the old Walk, Adjust, Bounce, Idle, Magic Options and Advanced sub-panels are gone", not gone, gone)
check("S1 B3 default-open sections match the screenshots (Motion, Expressions & eyes, Lipsync, Make it alive, Hair & cloth)",
      [cls.bl_label for cls in animate_sections.SECTIONS if "DEFAULT_CLOSED" not in cls.bl_options]
      == ["Motion", "Expressions & eyes", "Lipsync", "Make it alive", "Hair & cloth"])

# ---- the empty state: no character, one card ----
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.ky_tab = "BODY"
check("E1 without a character the sections are hidden and the card shows",
      not any(cls.poll(bpy.context) for cls in sections) and animate_ui.KYOUSHVI_PT_AnimateEmpty.poll(bpy.context))
card = draw_section(animate_ui.KYOUSHVI_PT_AnimateEmpty)
check("E1 the card says it once: one short line under the No character yet header, one button to the Character tab",
      label_texts(card) == ["The Body tab needs a character"] and "INFO" not in [icon for _t, icon in card["labels"]]
      and animate_ui.KYOUSHVI_PT_AnimateEmpty.bl_label == "No character yet"
      and [(e[0], e[1]) for e in card["enums"]] == [("ky_tab", "CHARACTER")] and not card["operators"], card)


# ---- a synthetic character with walk controls, hair, a skirt and a chest ----
def make_dancer():
    rig = bpy.data.objects.new("DancerRig", bpy.data.armatures.new("DancerRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Dancer"
    view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
              ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"), ("head", (0, 0, 1.5), (0, 0, 1.7), "chest"),
              ("foot_ik.L", (0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
              ("foot_ik.R", (-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
              ("breast.L", (0.08, -0.08, 1.25), (0.09, -0.15, 1.23), "chest"),
              ("breast.R", (-0.08, -0.08, 1.25), (-0.09, -0.15, 1.23), "chest")]
    layout += [("hair.%d" % n, (0, 0.1, 1.6 - 0.15 * n), (0, 0.1, 1.45 - 0.15 * n), "head" if n == 0 else "hair.%d" % (n - 1))
               for n in range(4)]
    layout += [("skirt.%d" % n, (0.12, 0, 0.95 - 0.15 * n), (0.12, 0, 0.8 - 0.15 * n), "torso" if n == 0 else "skirt.0")
               for n in range(2)]
    for name, head_at, tail_at, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    hair, clothes = rig.data.collections.new("Hair"), rig.data.collections.new("Clothes")
    for number in range(4):
        hair.assign(rig.data.bones["hair.%d" % number])
    for number in range(2):
        clothes.assign(rig.data.bones["skirt.%d" % number])
    return rig


dancer = make_dancer()
scene.ky_character = dancer
scene.frame_start, scene.frame_end, scene.frame_current = 1, 60, 1
scene.ky_motion_kind = "WALK"
tab_poll_ok = True
for check_tab in ("BODY", "FACE", "POLISH"):
    scene.ky_tab = check_tab
    tab_secs = [cls for cls in sections if (getattr(cls, "tab", "") or "POLISH") == check_tab]
    if not all(cls.poll(bpy.context) for cls in tab_secs) or animate_ui.KYOUSHVI_PT_AnimateEmpty.poll(bpy.context):
        tab_poll_ok = False
scene.ky_tab = "BODY"
check("E2 with a character each task tab shows its sections and the card goes", tab_poll_ok)

# ---- default state: one main button per section, nothing to clear ----
fresh = {}
for cls in animate_sections.SECTIONS:
    log = draw_section(cls)
    fresh[cls.bl_label] = log
    mains = main_buttons(log)
    if cls is animate_sections.KYOUSHVI_PT_AnimateHands:   # the test rig has no Rigify fingers
        check("D1 Hands on a rig without finger controls says so, with no button",
              not mains and any("no finger controls" in text for text in label_texts(log)), label_texts(log))
        continue
    # W-09 (Kyoushvi: "buat 2 tombol ... physics dan damped tracking"): Hair & cloth has two, named by their method
    two = cls is animate_sections.KYOUSHVI_PT_AnimateHairCloth
    check("D1 %s has exactly %s" % (cls.bl_label, "two main buttons" if two else "one main button"),
          len(mains) == (2 if two else 1), [(op["idname"], op["text"], op["scale_y"]) for op in log["operators"]])
    if mains:
        verbs = ("Physics", "Damped") if two else ("Make", "Add", "Apply", "")
        check("D1 %s's main button is not lit up and says what it does" % cls.bl_label,
              not any(op["alert"] for op in mains) and all((op["text"] or "").split(" ")[0] in verbs for op in mains)
              and not {"PLAY", "CHECKMARK"} & {op["icon"] for op in mains}, mains)
    header = draw_section(cls, "draw_header_preset") if "draw_header_preset" in vars(cls) else Node.new_log()
    clears = header["operators"]
    no_clear = cls in (animate_sections.KYOUSHVI_PT_AnimateLibrary, animate_sections.KYOUSHVI_PT_AnimateFace)
    check("D2 %s's header shows no Clear/Undo with nothing made (no greyed-out button)" % cls.bl_label,
          not clears and (not header["labels"] or header["labels"][-1] == ("", "BLANK1") or no_clear),
          ([(op["idname"], op["enabled"]) for op in clears], header["labels"]))
pose_library._listing = ([{"kind": "pose"}, {"kind": "pose"}, {"kind": "motion"}], [])
try:
    header = draw_section(animate_sections.KYOUSHVI_PT_AnimateLibrary, "draw_header_preset")
finally:
    pose_library.refresh()
check("D2 the Poses & library header counts what the library holds, with no Clear",
      ("2 poses · 1 motion", "NONE") in header["labels"] and not header["operators"], header)
real_summary = ae_curve.selection_summary
try:
    ae_curve.selection_summary = lambda _context: (0, None, None)
    nothing = ae_curve.header_text(bpy.context)
    ae_curve.selection_summary = lambda _context: (3, 1.0, 9.0)
    # X-03 (PERF-07): while Easing is folded it skips scanning keyframes; once open its header shows the count.
    folded = draw_section(ae_curve.KYOUSHVI_PT_Easing, "draw_header_preset")
    draw_section(ae_curve.KYOUSHVI_PT_Easing, "draw")
    header = draw_section(ae_curve.KYOUSHVI_PT_Easing, "draw_header_preset")
finally:
    ae_curve.selection_summary = real_summary
check("D2 the Easing header says how many segments Edit Curve would change, nothing with no selection",
      nothing == "" and not folded["labels"] and ("3 segments", "NONE") in header["labels"] and not header["operators"],
      (nothing, folded, header))
mains = {label: main_buttons(log)[0] for label, log in fresh.items() if main_buttons(log)}
hair_mains = [op["text"] for op in main_buttons(fresh["Hair & cloth"])]
check("D1 the buttons use the Make verb (W-09: Hair & cloth has Physics and Damped Tracking)",
      mains["Motion"]["text"] == "Make Walk" and mains["Ragdoll (Beta)"]["text"] == "Make Ragdoll"
      # W-09 (Kyoushvi: "1 tombol itu ganti dengan physics dan damped tracking"): two buttons named by their method
      and hair_mains == ["Physics", "Damped Tracking"] and mains["Make it alive"]["text"] == "Make Magic"
      and mains["Expressions & eyes"]["text"] == "Make Face Sliders"
      and mains["Lipsync"]["text"] == "Make Lipsync...", ({k: v["text"] for k, v in mains.items()}, hair_mains))
check("D3 the frames are written under the main button",
      "from frame 1 · 4 cycles" in label_texts(fresh["Motion"])
      and any(t.startswith("frames 1–60") for t in label_texts(fresh["Hair & cloth"])),
      (label_texts(fresh["Motion"]), label_texts(fresh["Hair & cloth"])))
check("D3 every section with sliders has a closed More fold",
      all(any(closed for _name, closed in fresh[label]["folds"]) for label in ("Motion", "Make it alive", "Hair & cloth",
                                                                                "Ragdoll (Beta)", "Lipsync")),
      {label: log["folds"] for label, log in fresh.items()})
chest_toggles = {label: sum(1 for name, _icon in log["props"] if name == "ky_chest_bounce") for label, log in fresh.items()}
check("D4 the Chest Bounce toggle is drawn once, in Hair & cloth (U-02 D-4)",
      chest_toggles["Hair & cloth"] == 1 and sum(chest_toggles.values()) == 1,
      chest_toggles)
for kind in ("DANCE", "IDLE"):
    scene.ky_motion_kind = kind
    log = draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion)
    check("D4 %s has no duplicate Chest Bounce toggle and shows its own Make button" % kind.title(),
          sum(1 for name, _icon in log["props"] if name == "ky_chest_bounce") == 0
          and [op["text"] for op in main_buttons(log)] == ["Make %s" % kind.title()], main_buttons(log))
scene.ky_motion_kind = "WALK"
used_icons = {op["icon"] for log in fresh.values() for op in log["operators"]}
valid = {item.identifier for item in bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items}
check("D5 the sections use no PLAY or CHECKMARK icon, and every icon exists",
      not used_icons & {"PLAY", "CHECKMARK"}
      and set(animate_sections.ICONS.values()) | {m[3] for m in animate_sections.MOTION.values()} <= valid,
      used_icons)
alive = fresh["Make it alive"]
check("D6 Overlap Selected is not drawn while More is closed (choices, main button, frames, then More)",
      not any(op["idname"] == "kyoushvi.overlap_selected" for op in alive["operators"]), alive["operators"])
Node.open_folds.add("ky_more_alive")
alive = draw_section(animate_sections.KYOUSHVI_PT_AnimateAlive)
Node.open_folds.clear()
overlap = [op for op in alive["operators"] if op["idname"] == "kyoushvi.overlap_selected"]
check("D6 in More, Make Overlap is greyed out outside Pose Mode and says what it needs",
      overlap and not overlap[0]["enabled"] and overlap[0]["text"] == "Make Overlap"
      and "Needs Pose Mode" in " ".join(label_texts(alive)), overlap)
hair_ops = {op["idname"]: (op["text"], op["icon"]) for op in fresh["Hair & cloth"]["operators"]}
hair_props = dict(fresh["Hair & cloth"]["props"])
check("D7 Hair & cloth: Physics and Damped Tracking (W-09); Hair, Cloth and Chest toggles have their own icons",
      hair_ops.get("kyoushvi.make_hair_cloth") == ("Physics", animate_sections.ICONS["hair"])
      and hair_ops.get("kyoushvi.make_damped_track") == ("Damped Tracking", animate_sections.ICONS["damped_track"])
      and hair_props.get("ky_motion_hair_on") == "STRANDS" and hair_props.get("ky_motion_clothes_on") == "MATCLOTH"
      and hair_props.get("ky_chest_bounce") == animate_sections.ICONS["chest"]
      and not {"HIDE_ON", "HIDE_OFF", "FILE_REFRESH"} & {op["icon"] for log in fresh.values() for op in log["operators"]}
      # TRASH means one thing: deleting a saved library file (Clear is X)
      and all(op["idname"] == "kyoushvi.delete_library_item" for log in fresh.values() for op in log["operators"]
              if op["icon"] == "TRASH"),
      (hair_ops, hair_props))
Node.open_folds.add("ky_more_hair")
hair_more_log = draw_section(animate_sections.KYOUSHVI_PT_AnimateHairCloth)
hair_more = {op["idname"]: (op["text"], op["icon"]) for op in hair_more_log["operators"]}
Node.open_folds.clear()
check("D7 Breeze buttons in More say Make Breeze and Clear Breeze (D-4; Clear = X), Make Chest Only also in More",
      hair_more.get("kyoushvi.add_sway") == ("Make Breeze", "FORCE_WIND")
      and hair_more.get("kyoushvi.remove_sway") == ("Clear Breeze", "X")
      and hair_more.get("kyoushvi.bake_chest") == ("Make Chest Only", animate_sections.ICONS["chest"]), hair_more)
narrow_sidebar = SimpleNamespace(region=SimpleNamespace(width=280), preferences=bpy.context.preferences)
hint = "Needs Pose Mode with a bone and its children selected"
lines = activity.wrap(hint, narrow_sidebar)
room = activity.label_room(narrow_sidebar)
long_name = activity.wrap("T_player_010_nanally_hair_02_d_with_a_very_long_name.png", narrow_sidebar)
check("W1 at the default 280 px sidebar a hint wraps onto lines that each fit, nothing lost",
      len(lines) > 1 and " ".join(lines) == hint and all(activity.text_width(narrow_sidebar, l) <= room for l in lines)
      and len(long_name) > 1 and all(activity.text_width(narrow_sidebar, l) <= room for l in long_name), (lines, long_name))
too_long = activity.wrap("word " * 80, narrow_sidebar)
check("W1 a very long text stops at the line limit with ...",
      len(too_long) == activity.MAX_LINES and too_long[-1].endswith("..."), too_long[-1:])
hair_labels = label_texts(hair_more_log)
check("W2 Hair & cloth shows Feel on 1 row before More and Bones + Cloth feel inside More (B3 / B-24)",
      "Feel:" in label_texts(fresh["Hair & cloth"])
      and hair_labels.index("Feel:") < hair_labels.index("Bones") < hair_labels.index("Cloth feel"), hair_labels)
easing_header = draw_section(ae_curve.KYOUSHVI_PT_Easing, "draw_header")
check("W3 the Easing section has a header icon like the others, the editors' Easing panels none",
      easing_header["labels"] == [("", "IPO_EASE_IN_OUT")]
      and "draw_header" not in vars(ae_curve.KYOUSHVI_PT_EasingGraph) and "draw_header" not in vars(ae_curve._EasingPanel),
      easing_header["labels"])

# ---- Make, then Update after a change ----
spring_paths = {dancer.pose.bones["hair.%d" % n].path_from_id("rotation_quaternion") for n in range(4)}


def spring_values():
    # Q-12: Make Spring keys a layer of its own (sway_spring.LAYER_TRACK) over the rig's action: read both
    curves = list(action_fcurves(dancer))
    track = sway_spring.layer_track(dancer)
    if track is not None and len(track.strips):
        strip = track.strips[0]
        curves += [curve for layer in strip.action.layers for piece in layer.strips
                   for curve in piece.channelbag(strip.action_slot).fcurves]
    return [round(point.co.y, 5) for curve in curves if curve.data_path in spring_paths
            for point in curve.keyframe_points]


def spring_span():
    frames = [point.co.x for curve in action_fcurves(dancer) if curve.data_path in spring_paths
              for point in curve.keyframe_points]
    return (min(frames), max(frames)) if frames else None


scene.ky_spring_collide = False
scene.ky_spring_limit = False   # W-09: Limit Distance is a switch of its own; off too, so nothing collides (as before)
scene.ky_motion_target = "BOTH"
activity.clear()
check("M1 Make Spring works on the character", bpy.ops.kyoushvi.bake_spring() == {"FINISHED"})
recorded = results.spring_parts(dancer)
check("M1 the spring's settings and frames are noted on the rig",
      set(recorded) == {"HAIR", "CLOTHES"} and recorded["HAIR"]["settings"] == {"preset": "CALM", "collide": False}
      and recorded["CLOTHES"]["settings"] == {"preset": "HAIR", "collide": False}   # each part its Feel (B-24)
      and (recorded["HAIR"]["start"], recorded["HAIR"]["end"]) == (1, 60), recorded)
spring_before = spring_values()
span_before = spring_span()
check("M1 Bake Chest works on the character", bpy.ops.kyoushvi.bake_chest() == {"FINISHED"}
      and results.chest_span(dancer) == (1, 60), results.chest_span(dancer))
header = draw_section(animate_sections.KYOUSHVI_PT_AnimateHairCloth, "draw_header_preset")
check("M1 the Hair & cloth header says what is applied and its Clear works",
      any("Spring Calm/Lively" in text and "chest" in text for text in label_texts(header))   # U-04 Feel names
      and header["operators"] and header["operators"][0]["enabled"], header)

scene.ky_walk_cycles = 1
activity.clear()
started = time.perf_counter()
check("M2 Make Walk works", bpy.ops.kyoushvi.make_walk_cycle() == {"FINISHED"})
elapsed = time.perf_counter() - started
texts = [entry["text"] for entry in activity.entries()]
# D-5 (Q-06): Every-frame keys is off by default, so each bake keeps only the keys its swing needs (their number
# follows the motion); the re-bake covers the same frames with new values.
check("R1 after a new walk the baked spring is made again by itself", spring_values() != spring_before
      and spring_span() == span_before, (len(spring_values()), len(spring_before), spring_span(), span_before))
check("R1 ... with its own settings and frames", results.spring_parts(dancer) == recorded, results.spring_parts(dancer))
check("R1 ... and Activity says so", any("updated for the new walk" in text and "Hair & cloth" in text and "chest" in text
                                         for text in texts), texts)
walk_lines = [activity.line_text(entry) for entry in activity.entries() if entry["text"].startswith("Walk")]
check("A6 the walk's Activity line says how to undo it (... · Ctrl+Z)",
      walk_lines and walk_lines[0].endswith(activity.DOT + "Ctrl+Z"), [activity.line_text(e) for e in activity.entries()])
blocked = bpy.ops.kyoushvi.overlap_selected()  # not in Pose Mode: says what it needs and stops
newest = activity.entries()[0]
check("A6 a cancelled action's warning gets no undo hint",
      blocked == {"CANCELLED"} and newest["level"] == activity.WARNING and newest["undo"] == "", newest)
from setup_wizard.kyoushvi import curve_editor  # noqa: E402
check("A6 Magic's hint names its Undo button; the curve overlay and the Fast preview switch get none",
      activity.undo_hint(magic.KYOUSHVI_OT_Magic) == "Undo Magic in the header"
      and activity.undo_hint(curve_editor.KYOUSHVI_OT_EditCurve) == ""
      and activity.undo_hint(performance_mode_ui.KYOUSHVI_OT_TogglePerformanceMode) == "")
check("R1 the older chest keys past the walk are baked again in one go", results.chest_span(dancer) == (1, 60),
      results.chest_span(dancer))
print("auto re-bake after the walk: %.2f s" % elapsed, flush=True)

motion = draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion)
header = draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion, "draw_header_preset")
check("M2 the Motion header sums up the walk",
      any(text.startswith("Walk · Female · Casual · 1–") for text in label_texts(header)), header["labels"])
narrow_sidebar = SimpleNamespace(region=SimpleNamespace(width=280), preferences=bpy.context.preferences)
full = "Walk · Female · Casual · 1–27"
short = animate_sections.fit(full, "Motion", narrow_sidebar)
clip = animate_sections.fit("A very long reference clip name.mp4", "Reference", narrow_sidebar)
clip_room = 280 - animate_sections._HEADER_PX - animate_sections._title_width(narrow_sidebar, "Reference")
check("M2 in a narrow sidebar the header drops details instead of running over the section name",
      short.startswith("Walk") and short.endswith("1–27") and len(short) < len(full)
      and activity.text_width(narrow_sidebar, short) <= 280 - animate_sections._HEADER_PX
      - animate_sections._title_width(narrow_sidebar, "Motion")
      and animate_sections.fit(full, "Motion", SimpleNamespace(region=SimpleNamespace(width=600),
                                                                 preferences=bpy.context.preferences)) == full
      and clip.endswith("...") and activity.text_width(narrow_sidebar, clip) <= clip_room, (short, clip))
check("M2 ... and keeps what fits: the style stays next to the frames at 280 px",
      short == "Walk · Casual · 1–27" or short == "Walk · Female · Casual · 1–27", short)
check("M2 its Clear button now works (through its asking operator, S1-95)", header["operators"]
      and header["operators"][0]["idname"] == animate_sections.asking("kyoushvi.clear_walk")
      and header["operators"][0]["enabled"], header["operators"])
check("M2 with unchanged settings the button still says Make Walk",
      [(op["text"], op["alert"]) for op in main_buttons(motion)] == [("Make Walk", False)], main_buttons(motion))
scene.ky_walk_style = "HAPPY"
motion = draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion)
check("U1 after a setting changes the button says Update Walk and lights up",
      [(op["text"], op["alert"], op["icon"]) for op in main_buttons(motion)] == [("Update Walk", False, "FILE_REFRESH")],
      main_buttons(motion))  # U-09 / UX-17: a stale result has the refresh icon, not alert red
bpy.ops.kyoushvi.make_walk_cycle()
motion = draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion)
check("U1 after Update it is back to Make Walk", [(op["text"], op["alert"]) for op in main_buttons(motion)]
      == [("Make Walk", False)], main_buttons(motion))
scene.ky_spring_preset = "SOFT"
hair = draw_section(animate_sections.KYOUSHVI_PT_AnimateHairCloth)
check("U1 Hair & cloth lights up Physics (the method of its result) after its preset changes",
      [(op["text"], op["alert"], op["icon"]) for op in main_buttons(hair)]
      == [("Physics", False, "FILE_REFRESH"), ("Damped Tracking", False, "CON_TRACKTO")],
      main_buttons(hair))  # U-09: refresh icon, not red; W-09: the other method's button stays as it was
scene.ky_spring_preset = "HAIR"

# ---- Dance: header tempo, and Clear resets it ----
scene.ky_motion_kind = "DANCE"
scene.ky_bounce_follow, scene.ky_bounce_bpm = False, 120.0
chest_paths = {dancer.pose.bones[name].path_from_id(path) for name in ("breast.L", "breast.R")
               for path in ("rotation_quaternion", "rotation_euler")}


def chest_values():
    return [round(point.co.y, 5) for curve in action_fcurves(dancer) if curve.data_path in chest_paths
            for point in curve.keyframe_points]


chest_before, chest_record = chest_values(), results.record(dancer, "chest")
scene.ky_chest_bounce = True
activity.clear()
check("B1 Make Dance works", bpy.ops.kyoushvi.make_bounce() == {"FINISHED"} and scene.ky_bounce_info)
check("B3 the dance swings the chest in its own layer, the chest keys in the rig's action stay as they were",
      bounce.layer_chest(dancer) and chest_values() == chest_before and results.chest_span(dancer) == (1, 60)
      and results.record(dancer, "chest") == chest_record
      and not any("chest" in e["text"] and "updated" in e["text"] for e in activity.entries()),
      (bounce.layer_chest(dancer), results.chest_span(dancer), [e["text"] for e in activity.entries()]))
check("B3 the chest result's frames take in the dance's layer", results.frame_range(dancer, "chest") == (1, 60),
      results.frame_range(dancer, "chest"))
header = draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion, "draw_header_preset")
check("B1 the header shows the dance with its tempo and that the walk is there too",
      any(text.startswith("Dance · Groove · 120.0 BPM") and text.endswith("+ Walk")
          for text in label_texts(header)), header["labels"])
check("B2 Clear Bounce works", bpy.ops.kyoushvi.clear_bounce() == {"FINISHED"})
check("B2 Clear Bounce also clears the tempo line", scene.ky_bounce_info == "" and results.record(dancer, "dance") is None,
      scene.ky_bounce_info)
scene.ky_chest_bounce = False
activity.clear()
bpy.ops.kyoushvi.make_bounce()
check("B3 a dance made with Chest Bounce off leaves the baked chest keys alone",
      not bounce.layer_chest(dancer) and chest_values() == chest_before and results.chest_span(dancer) == (1, 60)
      and not any("chest" in e["text"].lower() and "Bounce at" not in e["text"] for e in activity.entries()),
      [e["text"] for e in activity.entries()])
bpy.ops.kyoushvi.clear_bounce()
scene.ky_chest_bounce = True
scene.ky_motion_kind = "WALK"

# ---- Clear Hair & cloth, then a walk no longer bakes anything for it ----
check("C1 Clear Hair & cloth removes spring and chest", bpy.ops.kyoushvi.clear_hair_cloth() == {"FINISHED"}
      and not results.spring_parts(dancer) and results.chest_span(dancer) is None)
activity.clear()
scene.ky_chest_bounce = False
bpy.ops.kyoushvi.make_walk_cycle()
check("C1 without baked hair or chest a new walk bakes nothing extra",
      not spring_values() and not any("updated for the new" in e["text"] for e in activity.entries()),
      [e["text"] for e in activity.entries()])
scene.ky_chest_bounce = True

# ---- a dance's chest taken away by a Clear: Motion offers Update Dance to swing it again ----
scene.ky_motion_kind = "DANCE"
for clear in ("clear_hair_cloth", "clear_chest"):
    bpy.ops.kyoushvi.make_bounce()
    before = [(op["text"], op["alert"]) for op in main_buttons(draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion))]
    done = getattr(bpy.ops.kyoushvi, clear)()
    after = [(op["text"], op["alert"], op["icon"])  # U-09: a stale result has the refresh icon, not alert red
             for op in main_buttons(draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion))]
    check("B4 after %s takes the chest out of the dance, the Motion button lights up Update Dance" % clear,
          done == {"FINISHED"} and not bounce.layer_chest(dancer) and before == [("Make Dance", False)]
          and after == [("Update Dance", False, "FILE_REFRESH")], (done, before, after))
    bpy.ops.kyoushvi.make_bounce()
    check("B4 ... and Update Dance swings the chest again", bounce.layer_chest(dancer)
          and [(op["text"], op["alert"]) for op in main_buttons(draw_section(animate_sections.KYOUSHVI_PT_AnimateMotion))]
          == [("Make Dance", False)])
    bpy.ops.kyoushvi.clear_bounce()
scene.ky_motion_kind = "WALK"

# ---- the hooks: every Make and Clear is noted, every motion refreshes hair and cloth ----
operators = {cls.bl_idname: cls for cls in activity.operator_classes("setup_wizard.kyoushvi")
             if getattr(cls, "bl_idname", "")}
untracked = [name for name in list(results.MAKERS) + list(results.CLEARERS)
             if name not in operators or not results.is_tracked(operators[name])]
check("H1 every Make and Clear operator of the Animate tab is tracked", not untracked, untracked)
from setup_wizard.kyoushvi import secondary  # noqa: E402
calls = []
real_refresh = secondary.refresh_after_motion
secondary.refresh_after_motion = lambda context, rig, motion, span, chest=None: calls.append((motion, chest))
try:
    for feature in (results.WALK, results.DANCE, results.IDLE, results.RAGDOLL, results.MAGIC, results.SPRING):
        results.made(bpy.context, feature)
finally:
    secondary.refresh_after_motion = real_refresh
check("H2 Walk, Dance, Idle and Ragdoll (only) refresh hair, cloth and chest",
      [motion for motion, _chest in calls] == [results.WALK, results.DANCE, results.IDLE, results.RAGDOLL]
      and calls[-1][1] is None, calls)
for feature in (results.WALK, results.DANCE, results.IDLE, results.RAGDOLL, results.MAGIC, results.SPRING):
    results.forget(dancer, feature)

# ================================================================ step 3: Character, Shot and Render tabs
from setup_wizard.kyoushvi import shorts_ready  # noqa: E402

character_panel = draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)
setup_button = [op for op in character_panel["operators"] if op["text"] == "Set Up Character..."]
check("C1 Set Up Character is the Character section's one main button, at the same size as every tab's",
      setup_button and abs(setup_button[0]["scale_y"] - animate_ui.MAIN_SCALE_Y) < 1e-6
      and len(main_buttons(character_panel)) == 1, [(op["text"], op["scale_y"]) for op in character_panel["operators"]])
mystery = work / "Mystery"
mystery.mkdir()
(mystery / "model.fbx").write_text("", encoding="utf-8")
scene.ky_character_path = str(mystery)
character_panel = draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)
# Since Q-26 an unknown game stops Set Up Character for the game picker (hooks.before_launch), whatever the Game list
# shows, so the hint points at the picker, not up at the Game list (LOW 13, review 26 Nov); the list stays in
# Character while the game is unknown.
Node.open_folds.add("ky_more_character")
character_more = draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)
Node.open_folds.clear()
check("C2 the game hint points at the picker Set Up Character opens (not at a list above or below), with the Game "
      "list in Character while the game is unknown",
      "Set Up Character asks" in scene.ky_game_hint
      and "above" not in scene.ky_game_hint and "below" not in scene.ky_game_hint
      and [name for name, _icon in character_panel["props"]].count("game_type_dropdown") == 1
      and [name for name, _icon in character_more["props"]].count("game_type_dropdown") == 1,
      scene.ky_game_hint)
scene.ky_character_path = ""
Node.open_folds.add("ky_more_character")
character_more = draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)
Node.open_folds.clear()
check("C2 with a character set up and its game known, Game moves to Character > More (Setup options)",
      "game_type_dropdown" not in [name for name, _icon in draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)["props"]]
      and "game_type_dropdown" in [name for name, _icon in character_more["props"]])
scene.game_type_dropdown = "GENSHIN_IMPACT"
scene.ky_shader_wuwa = "JONN"  # B3: Apply appears once choice differs from applied (BUILT_IN)
Node.open_folds.add("ky_more_character")
character_more = draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)
Node.open_folds.clear()
character_panel = draw_section(animate_ui.KYOUSHVI_PT_AnimateCharacter)
check("C3 Character > More holds Setup options and says its options are for the next setup",
      "Used by the next Set Up Character" in " ".join(label_texts(character_more)), label_texts(character_more))
setup_shader = [name for name, _icon in character_more["props"] if name.endswith("shader_type")]
card_shader = [name for name, _icon in character_panel["props"] if name.startswith("ky_shader_")]
check("C3 the setup's shader (in More) and the character's shader are separate; Apply appears when choice differs (B3)",
      setup_shader == ["gi_shader_type"] and card_shader == ["ky_shader_wuwa"]
      and any(op["text"] == "Apply" for op in character_panel["operators"] if op["idname"] == "kyoushvi.switch_shader"),
      (setup_shader, card_shader))
scene.ky_shader_wuwa = "BUILT_IN"
scene.game_type_dropdown = "WUTHERING_WAVES"

look_panel = animate_ui.KYOUSHVI_PT_AnimateLook
header = draw_section(look_panel, "draw_header_preset")
check("C4 Look starts closed; its header says the look is as set up, no Reset (a blank in its place)",
      "DEFAULT_CLOSED" in look_panel.bl_options and header["labels"] == [("As set up", "NONE"), ("", "BLANK1")]
      and not header["operators"], (header["labels"], header["operators"]))
scene.ky_look_outline = False
scene.ky_look_preset = "WARM"
header = draw_section(look_panel, "draw_header_preset")
check("C4 after a change the header says what changed and Reset lights up",
      label_texts(header) == ["No outline · Warm light"]
      and [(op["idname"], op["enabled"], op["icon"]) for op in header["operators"]] == [("kyoushvi.reset_look", True, "X")],
      label_texts(header))
bpy.ops.kyoushvi.reset_look()
check("C4 Reset Look puts it back", animate_ui.look_status(scene) == ("As set up", False), animate_ui.look_status(scene))
check("C4 Reset Look is no longer a second button in the Look body",
      not any(op["idname"] == "kyoushvi.reset_look" for op in draw_section(look_panel)["operators"]))

# ---- Shot: no camera and no new render size before the first Make Shot Ready ----
body_mesh = bpy.data.meshes.new("DancerBody")
body_mesh.from_pydata([(x, y, z) for x in (-0.2, 0.2) for y in (-0.1, 0.1) for z in (0.0, 1.7)], [],
                      [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
dancer_body = bpy.data.objects.new("DancerBody", body_mesh)
scene.collection.objects.link(dancer_body)
dancer_body.parent = dancer
dancer_body.modifiers.new("Armature", "ARMATURE").object = dancer
camera = bpy.data.objects.get(shorts_ready.CAMERA_NAME)
if camera is not None:
    bpy.data.objects.remove(camera, do_unlink=True)
scene.camera = None
render = scene.render
render.resolution_x, render.resolution_y, render.fps = 1920, 1080, 24
render.filepath = "//my_output_"
render.image_settings.file_format = "PNG"
before = (render.resolution_x, render.resolution_y, render.filepath, render.image_settings.file_format)
scene.ky_tab = "SHOT"
no_camera = draw_section(animate_ui.KYOUSHVI_PT_AnimateRender)
Node.open_folds.add("ky_more_render")
no_camera_more = draw_section(animate_ui.KYOUSHVI_PT_AnimateRender)
Node.open_folds.clear()
said = " ".join(label_texts(no_camera))
said_more = " ".join(label_texts(no_camera_more))
check("T0 Render without a camera says so and greys out Render Video (and Render Image in More)",
      "No camera yet: make the shot first" in said
      and [(op["text"], op["enabled"]) for op in main_buttons(no_camera)] == [("Render Video", False)]
      and any(op["text"] == "Render Image" and not op["enabled"] for op in no_camera_more["operators"]),
      (said, main_buttons(no_camera), no_camera_more["operators"]))
check("T0 in an unsaved file Render > More says to save the .blend first, since // files go next to it",
      not bpy.data.filepath and "Save the .blend file first: the frames go next to it" in said_more
      and "Image: saved as still_####.png" in said_more, said_more)  # U-08: Render Image saves the still itself
render.filepath = str(work / "frames") + os.sep
Node.open_folds.add("ky_more_render")
where = "".join(label_texts(draw_section(animate_ui.KYOUSHVI_PT_AnimateRender)))
Node.open_folds.clear()
check("T0 otherwise it says where the files go", "Frames:" in where and str(work / "frames") in where, where)
render.filepath = before[2]
scene.ky_tab = "SHOT"
for name, value in (("ky_shot_format", "1:1"), ("ky_shot_framing", "HALF"), ("ky_shot_fast", True),
                    ("ky_shot_safe_area", False)):
    setattr(scene, name, value)
check("T1 changing format, framing and options before Make Shot Ready creates no camera",
      bpy.data.objects.get(shorts_ready.CAMERA_NAME) is None and scene.camera is None and not shorts_ready.shot_made(scene))
check("T1 and leaves the render size and output alone",
      (render.resolution_x, render.resolution_y, render.filepath, render.image_settings.file_format) == before,
      (render.resolution_x, render.resolution_y, render.filepath))
scene.ky_shot_fps = "60"
check("T2 the frame rate is set at once from Shot > More (the one place), still without a camera",
      render.fps == 60 and bpy.data.objects.get(shorts_ready.CAMERA_NAME) is None, render.fps)
render.fps = 25  # e.g. the Reference section matched a 25 fps video
check("T2 Shot > More always shows the scene's own frame rate, also one it does not list",
      scene.ky_shot_fps == "25" and "25" in [item[0] for item in shorts_ready._list_fps(scene, None)],
      scene.ky_shot_fps)
scene.ky_shot_fps = "60"
shot_panel = draw_section(animate_ui.KYOUSHVI_PT_AnimateShot)
Node.open_folds.add("ky_more_shot")
shot_more = draw_section(animate_ui.KYOUSHVI_PT_AnimateShot)
Node.open_folds.clear()
shot_header = draw_section(animate_ui.KYOUSHVI_PT_AnimateShot, "draw_header_preset")
check("T3 the Shot section has one main button, Make Shot Ready, and says what it will do",
      [op["idname"] for op in main_buttons(shot_panel)] == ["kyoushvi.make_shot_ready"]
      and any("creates the camera" in text for text in label_texts(shot_panel)) and not label_texts(shot_header),
      (label_texts(shot_panel), label_texts(shot_header)))
check("T3 the frame rate is not before More in Shot, but lives inside Shot > More",
      "ky_shot_fps" not in [name for name, _icon in shot_panel["props"]]
      and "ky_shot_fps" in [name for name, _icon in shot_more["props"]])
check("T4 Make Shot Ready makes the camera and the size", bpy.ops.kyoushvi.make_shot_ready() == {"FINISHED"}
      and shorts_ready.shot_made(scene) and (render.resolution_x, render.resolution_y) == (540, 540),
      (render.resolution_x, render.resolution_y))
scene.ky_shot_format = "9:16"
check("T4 after it, a new format updates the shot at once", (render.resolution_x, render.resolution_y) == (540, 960),
      (render.resolution_x, render.resolution_y))
check("T4 the Shot header then says the format and framing",
      label_texts(draw_section(animate_ui.KYOUSHVI_PT_AnimateShot, "draw_header_preset")) == ["9:16 · Half Body"])
camera = scene.camera
camera.location.x += 0.5  # the user moved the camera and chose an own output name
nudged = camera.location.copy()
render.filepath = "//my_shot_"
scene.ky_shot_fps = "24"
check("T7 after the shot is made, a new frame rate changes only the frame rate",
      (render.fps, render.fps_base) == (24, 1.0) and camera.location == nudged and render.filepath == "//my_shot_",
      (render.fps, tuple(camera.location), render.filepath))
scene.ky_shot_safe_area = True
check("T7 Show Safe Area only shows or hides the camera's safe areas",
      camera.data.show_safe_areas and camera.location == nudged and render.filepath == "//my_shot_")
scene.ky_shot_safe_area = False
check("T7 ... and hides them again", not camera.data.show_safe_areas and camera.location == nudged)
scene.ky_shot_fast = False
check("T7 Fast Render only changes the render size",
      (render.resolution_x, render.resolution_y) == (1080, 1920) and camera.location == nudged
      and render.filepath == "//my_shot_", (render.resolution_x, render.resolution_y, render.filepath))
render.fps, render.fps_base = 24, 1.001  # NTSC 23.976, e.g. from a reference video
check("T8 Make Shot Ready keeps an NTSC frame rate (Shot > More owns it), and Render says 23.98",
      bpy.ops.kyoushvi.make_shot_ready() == {"FINISHED"} and (render.fps, round(render.fps_base, 3)) == (24, 1.001)
      and scene.ky_shot_fps == "23.98"
      and animate_ui.fps_text(render) == "23.98 fps", (render.fps, render.fps_base, scene.ky_shot_fps))
scene.ky_shot_fast, scene.ky_shot_safe_area, scene.ky_shot_framing, scene.ky_shot_fps = False, True, "FULL", "30"

# ---- Render: size and fps read only, one main button (Render Video) + Preview Video (50%) ----
scene.ky_tab = "SHOT"
render_panel = draw_section(animate_ui.KYOUSHVI_PT_AnimateRender)
check("T5 Render shows size and frame rate read-only right under Shot on the Shot tab",
      not {name for name, _icon in render_panel["props"]} & {"resolution_x", "resolution_y", "fps"}
      and any("1080 x 1920" in text and "30 fps" in text for text in label_texts(render_panel)),
      label_texts(render_panel))
check("T5 Render Video is the Render section's one main button (B3; Preview Video 50% below, Render Image in More)",
      [op["text"] for op in main_buttons(render_panel)] == ["Render Video"]
      and any(op["idname"] == "kyoushvi.render_preview_video" for op in render_panel["operators"]))
formats = draw_section(animate_ui.KYOUSHVI_PT_AnimateRenderFormats)
check("T5 Batch formats is its own section with one main button",
      [op["idname"] for op in main_buttons(formats)] == ["kyoushvi.batch_render"]
      and "Batch formats" not in label_texts(formats))
scene.ky_tab = "CHARACTER"

# ---- one meaning per icon on every tab ----
operators = []
for cls in [c for panels in animate_ui.TAB_PANELS.values() for c in panels] + list(animate_sections.SECTIONS) + [
        animate_ui.KYOUSHVI_PT_AnimateActivity, animate_ui.KYOUSHVI_PT_AnimateEmpty]:
    for method in ("draw", "draw_header_preset"):
        if method in vars(cls):
            operators += draw_section(cls, method)["operators"]
by_icon = {}
for op in operators:
    by_icon.setdefault(op["icon"], set()).add(op["idname"])
check("T6 no button uses CHECKMARK (success only) or PLAY", not by_icon.keys() & {"CHECKMARK", "PLAY"}, by_icon)
check("T6 LOOP_BACK is only Undo", by_icon.get("LOOP_BACK", set())
      <= {"kyoushvi.undo_magic", animate_sections.asking("kyoushvi.undo_magic")}, by_icon.get("LOOP_BACK"))

failed =[name for name, ok in RESULTS if not ok]
print("R2 UX %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
