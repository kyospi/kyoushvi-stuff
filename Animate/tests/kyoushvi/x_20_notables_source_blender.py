# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-20: NoTables keeps its file's values, and Apply brings the file's colour-management Curves (Kyoushvi, 6 Dec 2026:
"terlihat pucat dibandingkan dengan yang asli di goo, dan juga rambutnya tidak akurat").

Upstream's AKE sync (`sync_ake_shader_properties`, on render_init and on every AKE slider) wrote the scene's AKE slider
values (Smoothness Max 2.0 / hair 1.0, Normal Strength 1.5) into the NoTables copies after Apply, and the copies kept
the AKE material's `ake_*` baselines (Eyes Brightness came back as AKE's). The file's Curves (an S-curve) were never
set. Spec: docs/kyoushvi/specs/X-20.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_20_notables_source_blender.py
"""
import importlib.util
import os
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish, main_group = x11.check, x11.finish, x11.main_group

from setup_wizard.kyoushvi import notables_shader, shader_choice, shader_settings  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402

CURVE_C = [(0.0, 0.0), (0.252, 0.225), (0.747, 0.775), (1.0, 1.0)]   # the Tangtang file's combined curve (6 Dec 2026)
CURVE_R = [(0.0, 0.0), (0.504, 0.506), (1.0, 1.0)]
IRIS_BRIGHTNESS = 1.5                                                # x11.TUNING["iris"]


def points(curve):
    return [(round(p.location[0], 3), round(p.location[1], 3)) for p in curve.points]


def set_curve(curve, wanted):
    while len(curve.points) > 2:
        curve.points.remove(curve.points[1])
    curve.points[0].location, curve.points[-1].location = wanted[0], wanted[-1]
    for x, y in wanted[1:-1]:
        curve.points.new(x, y)


def file_with_curves(path):
    """X-11's stand-in file plus a scene with the Tangtang file's Curves. Saved as a copy of this session (while it
    holds only the file's data): bpy.data.libraries.write crashes on a scene (Blender 5.2.3, view layer copy)."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for datablock in list(target.materials) + list(target.node_groups):
        datablock.use_fake_user = True
    view = bpy.context.scene.view_settings
    view.use_curve_mapping = True
    set_curve(view.curve_mapping.curves[3], CURVE_C)
    set_curve(view.curve_mapping.curves[0], CURVE_R)
    view.curve_mapping.update()
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)
    view.use_curve_mapping = False
    set_curve(view.curve_mapping.curves[3], [(0.0, 0.0), (1.0, 1.0)])
    set_curve(view.curve_mapping.curves[0], [(0.0, 0.0), (1.0, 1.0)])
    view.curve_mapping.update()
    for material in target.materials:
        bpy.data.materials.remove(material)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)


class Layout:
    """Records the scene properties a draw function shows."""
    def __init__(self, shown=None):
        self.shown = [] if shown is None else shown

    def prop(self, _data, name, **_kw):
        self.shown.append(name)

    def split(self, **_kw):
        return Layout(self.shown)

    def column(self, **_kw):
        return Layout(self.shown)

    def row(self, **_kw):
        return Layout(self.shown)

    def label(self, **_kw):
        self.shown.append("label")

    def operator(self, *_a, **_kw):
        self.shown.append("operator")


def value(material, name):
    return round(main_group(material).inputs[name].default_value, 4)


def main():
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    file_with_curves(tt_file)
    rig, meshes = x11.character()
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    # the card reads the character's AKE values into the sliders before Apply (AKE: 2.0 / hair 1.0 / 1.5)
    ake.pull_ake_panel_values(scene, bpy.context, force=True)
    ake.sync_ake_shader_properties(scene, context=bpy.context)   # first contact: AKE baselines on the AKE materials
    check("X-20 the AKE iris has an Eyes Brightness baseline before Apply",
          meshes["Pupil"].material_slots[0].material.get("ake_eye_base") is not None)
    check("X-20 the scene's Curves are off before Apply", not scene.view_settings.use_curve_mapping)

    notables_shader.remember_file(str(tt_file))
    scene.ky_shader_endfield = "NOTABLES"
    message = shader_choice.switch(bpy.context, rig)
    check("X-20 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    now = {part: o.material_slots[0].material for part, o in meshes.items()}
    check("X-20 Apply mirrors the file (hair Smoothness Max 0.0669)", value(now["Hair"], "SmoothnessMax") == 0.0669,
          value(now["Hair"], "SmoothnessMax"))
    check("X-20 the NoTables copies carry no AKE baselines",
          not any(k.startswith("ake_") for m in now.values() for k in m.keys()),
          {m.name: [k for k in m.keys() if k.startswith("ake_")] for m in now.values()})

    view = scene.view_settings
    check("X-20 Apply turns on the file's Curves", view.use_curve_mapping)
    check("X-20 the combined curve is the file's S-curve", points(view.curve_mapping.curves[3]) == CURVE_C,
          points(view.curve_mapping.curves[3]))
    check("X-20 the red curve is the file's", points(view.curve_mapping.curves[0]) == CURVE_R,
          points(view.curve_mapping.curves[0]))

    ake.ake_frame_change_handler(scene)   # what render_init runs (F12, headless renders)
    check("X-20 a render keeps NoTables' hair Smoothness Max", value(now["Hair"], "SmoothnessMax") == 0.0669,
          value(now["Hair"], "SmoothnessMax"))
    check("X-20 a render keeps NoTables' cloth Normal Strength", value(now["PartCloth1"], "NormalStrength") == 1.2,
          value(now["PartCloth1"], "NormalStrength"))

    bpy.context.view_layer.objects.active = None
    rig.select_set(False)
    scene.ake_normal_strength = 1.7           # an AKE slider with no character selected: upstream writes everything
    check("X-20 an AKE slider leaves NoTables' cloth Normal Strength",
          value(now["PartCloth1"], "NormalStrength") == 1.2, value(now["PartCloth1"], "NormalStrength"))
    scene.ake_hair_smoothness_max = 0.9
    check("X-20 the hair slider leaves NoTables' hair Smoothness Max", value(now["Hair"], "SmoothnessMax") == 0.0669,
          value(now["Hair"], "SmoothnessMax"))

    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    scene.ake_eyes_brightness = 2.0
    check("X-20 Eyes Brightness still works on NoTables, from NoTables' own value",
          value(now["Pupil"], "Eyes brightness") == round(IRIS_BRIGHTNESS * 2.0, 4), value(now["Pupil"], "Eyes brightness"))

    shown = Layout()
    shader_settings._draw_endfield(shown, scene, rig)
    check("X-20 the Shader card hides Smoothness Max and Normal Strength on a NoTables character",
          not {"ake_smoothness_max", "ake_normal_strength", "ake_hair_smoothness_max",
               "ake_hair_normal_strength"} & set(shown.shown) and "ake_eyes_brightness" in shown.shown, shown.shown)

    scene.ky_shader_endfield = "BUILT_IN"
    message = shader_choice.switch(bpy.context, rig)
    check("X-20 back to AKE", rig.get(shader_choice.APPLIED) != "NOTABLES", message)
    check("X-20 back to AKE turns the Curves off again", not view.use_curve_mapping)
    check("X-20 back to AKE puts the combined curve back", points(view.curve_mapping.curves[3]) == [(0.0, 0.0), (1.0, 1.0)],
          points(view.curve_mapping.curves[3]))
    shown = Layout()
    shader_settings._draw_endfield(shown, scene, rig)
    check("X-20 the AKE character's card shows the sliders again", "ake_smoothness_max" in shown.shown, shown.shown)

    # Curves the user changed after Apply stay theirs
    scene.ky_shader_endfield = "NOTABLES"
    shader_choice.switch(bpy.context, rig)
    view.curve_mapping.curves[3].points[1].location = (0.3, 0.2)
    view.curve_mapping.update()
    scene.ky_shader_endfield = "BUILT_IN"
    shader_choice.switch(bpy.context, rig)
    check("X-20 Curves the user changed after Apply stay", view.use_curve_mapping and
          points(view.curve_mapping.curves[3])[1] == (0.3, 0.2), points(view.curve_mapping.curves[3]))

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
