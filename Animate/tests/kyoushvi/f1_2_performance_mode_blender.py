# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F1.2 Performance Mode on a synthetic scene (no game assets).

Spec: docs/kyoushvi/specs/F1.2.md, criteria K1-K6.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f1_2_performance_mode_blender.py
"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="f12_perf_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": []} if log is None else log

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# ---------------------------------------------------------------- scene
texture_path = work / "T_body_D.png"
writer = bpy.data.images.new("writer", 4, 4)
writer.generated_color = (0.9, 0.1, 0.1, 1.0)
writer.save(filepath=str(texture_path))
texture = bpy.data.images.load(str(texture_path))


def make_material(name, image=None, blended=False):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    if image is not None:
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    if blended:
        material.surface_render_method = "BLENDED"
    return material


textured = make_material("BodyMat", texture)
blended = make_material("ShadowMat", blended=True)
untextured = make_material("NoTexMat")


def make_character(name, stamped):
    armature = bpy.data.armatures.new(name + "Rig")
    rig = bpy.data.objects.new(name + "Rig", armature)
    scene.collection.objects.link(rig)
    if stamped:
        rig["gacha_game"] = "WUTHERING_WAVES"
    mesh = bpy.data.meshes.new(name)
    verts = [(x, 0.0, z) for z in (0, 1) for x in (0, 1, 2, 3)]
    mesh.from_pydata(verts, [], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6)])
    for material in (textured, blended, untextured):
        mesh.materials.append(material)
    for index, polygon in enumerate(mesh.polygons):
        polygon.material_index = index
    body = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    body.modifiers.new("Outline", "SOLIDIFY")
    body.modifiers.new("AlreadyOff", "SOLIDIFY").show_viewport = False
    group = bpy.data.node_groups.new(name + "Outlines", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    group.links.new(group.nodes.new("NodeGroupInput").outputs[0], group.nodes.new("NodeGroupOutput").inputs[0])
    body.modifiers.new("FakeOutline", "NODES").node_group = group
    body.modifiers.new("Subdivision", "SUBSURF")
    return rig, body


rig, body = make_character("Hero", stamped=True)
other_rig, other_body = make_character("Stranger", stamped=False)
driver_curve = body.driver_add('modifiers["FakeOutline"].show_viewport')
driver_curve.driver.expression = "1"

camera = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(camera)
camera.location = (1.5, -6.0, 0.5)
camera.rotation_euler = (1.5708, 0.0, 0.0)
scene.camera = camera
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene.collection.objects.link(sun)
sun.rotation_euler = (1.0, 0.0, 0.3)
# A wall right behind the character, so its shadow is visible in renders.
wall_mesh = bpy.data.meshes.new("Wall")
wall_mesh.from_pydata([(-6, 0.4, -4), (9, 0.4, -4), (9, 0.4, 5), (-6, 0.4, 5)], [], [(0, 1, 2, 3)])
scene.collection.objects.link(bpy.data.objects.new("Wall", wall_mesh))
scene.render.resolution_x = scene.render.resolution_y = 64
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
bpy.context.view_layer.update()


def modifier_flags(obj):
    return {m.name: (m.show_viewport, m.show_render) for m in obj.modifiers}


def scene_settings():
    render = scene.render
    return (render.use_simplify, render.simplify_subdivision, render.simplify_subdivision_render,
            round(render.simplify_child_particles, 3), round(render.simplify_child_particles_render, 3),
            scene.sync_mode, bpy.context.preferences.system.gl_texture_limit, scene.eevee.use_shadows)


def viewport_materials(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    shown = [mesh.materials[p.material_index] for p in mesh.polygons]
    return [material.original if material else None for material in shown]  # compare real datablocks


def render_pixels(name):
    scene.render.filepath = str(work / name)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(work / name))
    pixels = list(image.pixels)
    bpy.data.images.remove(image)
    return pixels


flags_before = modifier_flags(body)
other_flags_before = modifier_flags(other_body)
settings_before = scene_settings()
slots_before = [slot.material for slot in body.material_slots]
datablocks_before = (len(bpy.data.materials), len(bpy.data.node_groups))
render_off = render_pixels("off.png")
render_noise = max(abs(a - b) for a, b in zip(render_off, render_pixels("off_again.png")))
scene.eevee.use_shadows = False
shadow_effect = max(abs(a - b) for a, b in zip(render_off, render_pixels("no_shadows.png")))
scene.eevee.use_shadows = True
check("test scene: shadows are visible in a render", shadow_effect > 10 * max(render_noise, 1 / 255),
      "shadows change a pixel by %.3f" % shadow_effect)
shadows_during_render = []
bpy.app.handlers.render_pre.append(lambda *_args: shadows_during_render.append(scene.eevee.use_shadows))

# ---------------------------------------------------------------- enable
summary = pm.enable(scene)
bpy.context.view_layer.update()
check("K1 the mode is on for the scene", pm.is_enabled(scene) and scene.ky_perf_enabled)
check("K1 one stamped character is found", summary["characters"] == 1, summary)
check("K1 an unstamped character is left alone",
      modifier_flags(other_body) == other_flags_before and pm.MODIFIER_NAME not in other_body.modifiers)

flags_on = modifier_flags(body)
check("K2 heavy modifiers are off in the viewport",
      all(not flags_on[name][0] for name in ("Outline", "FakeOutline", "Subdivision")), flags_on)
check("K2 render visibility of every original modifier is untouched",
      all(flags_on[name][1] == flags_before[name][1] for name in flags_before))
check("K2 the armature modifier is untouched", flags_on["Armature"] == flags_before["Armature"])
check("K2 a driver on show_viewport is muted so it cannot switch the modifier back on", driver_curve.mute)

override = body.modifiers.get(pm.MODIFIER_NAME)
check("K3 the override modifier is last, viewport only",
      override is not None and body.modifiers[-1] == override and override.show_viewport
      and not override.show_render)
shown = viewport_materials(body)
low = shown[0]
check("K3 a textured material is replaced by its light version in the viewport",
      low is not None and low != textured and low.name.startswith(pm.LOW_PREFIX), low.name if low else None)
check("K3 the light version shows the same base texture",
      low is not None and any(n.type == "TEX_IMAGE" and n.image == texture for n in low.node_tree.nodes))
check("K3 a transparent material and an untextured one stay original",
      shown[1] == blended and shown[2] == untextured, [m.name if m else None for m in shown])
evaluated_list = [m.original for m in body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.materials if m]
check("K3 the replaced original is gone from the evaluated mesh (EEVEE would still process it: "
      "22 fps instead of 47 on an RTX 3050)", textured not in evaluated_list, [m.name for m in evaluated_list])
check("K3 the object's own material slots are unchanged",
      [slot.material for slot in body.material_slots] == slots_before)
check("K3 the summary counts light and kept materials",
      summary["lightened"] == 1 and summary["kept"] == 2, summary)
check("scene: simplify and frame dropping are on",
      scene.render.use_simplify and scene.render.simplify_subdivision == 0 and scene.sync_mode == "FRAME_DROP")
check("scene: render-side simplify stays neutral",
      scene.render.simplify_subdivision_render == 6 and scene.render.simplify_child_particles_render == 1.0)
check("texture limit is not touched unless asked",
      bpy.context.preferences.system.gl_texture_limit == settings_before[6])

check("viewport: EEVEE shadows are off while the mode is on (the main playback cost)",
      scene.eevee.use_shadows is False)
shadows_during_render.clear()
render_on = render_pixels("on.png")
check("K4 shadows are switched back on for the render itself", shadows_during_render == [True],
      shadows_during_render)
check("K4 and off again for the viewport once the render is done", scene.eevee.use_shadows is False)
saved_copy = work / "saved_while_on.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(saved_copy), copy=True)
with bpy.data.libraries.load(str(saved_copy)) as (source, target):
    target.scenes = list(source.scenes)
check("K4 a file saved while the mode is on keeps shadows on, so it renders right anywhere",
      all(loaded.eevee.use_shadows for loaded in target.scenes), [s.eevee.use_shadows for s in target.scenes])
check("K4 saving does not switch the viewport look back", scene.eevee.use_shadows is False)
for loaded in target.scenes:
    bpy.data.scenes.remove(loaded)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)  # drop the loaded copies
worst = max(abs(a - b) for a, b in zip(render_off, render_on))
check("K4 a render with the mode on equals a render with it off", worst <= render_noise + 1e-6,
      "max difference %.5f, two renders with the mode off differ by %.5f" % (worst, render_noise))

pm.enable(scene)
check("K6 enabling twice does not stack modifiers",
      sum(1 for m in body.modifiers if m.name.startswith(pm.MODIFIER_NAME)) == 1)

# ---------------------------------------------------------------- disable
problems = pm.disable(scene)
bpy.context.view_layer.update()
check("K5 disabling reports no problem", problems == [], problems)
check("K5 the mode is off", not pm.is_enabled(scene) and not scene.ky_perf_enabled)
check("K5 modifier flags are back", modifier_flags(body) == flags_before, modifier_flags(body))
check("K5 the driver is unmuted", not driver_curve.mute)
check("K5 scene settings are back", scene_settings() == settings_before, scene_settings())
check("K5 nothing the mode created is left behind",
      (len(bpy.data.materials), len(bpy.data.node_groups)) == datablocks_before
      and not any(m.name.startswith(pm.LOW_PREFIX) for m in bpy.data.materials),
      (len(bpy.data.materials), len(bpy.data.node_groups)))
check("K5 the viewport shows the original materials again", viewport_materials(body)[0] == textured)

# ---------------------------------------------------------------- options, operator, panel
pm.enable(scene, limit_textures=True)
check("texture limit option clamps textures to 1K", bpy.context.preferences.system.gl_texture_limit == "CLAMP_1024")
pm.disable(scene)
check("texture limit is restored", bpy.context.preferences.system.gl_texture_limit == settings_before[6])

check("operator switches the mode on", bpy.ops.kyoushvi.toggle_performance_mode() == {"FINISHED"} and pm.is_enabled(scene))
layout = FakeLayout()
performance_mode_ui.draw_toggle(layout, bpy.context)
performance_mode_ui.draw_options(layout, bpy.context)
check("panel offers the toggle, the fps measurement and the texture option",
      "ky_view_mode" in layout.log["props"]
      and "kyoushvi.measure_playback_fps" in layout.log["operators"]
      and "ky_perf_limit_textures" in layout.log["props"], layout.log)
check("operator switches the mode off", bpy.ops.kyoushvi.toggle_performance_mode() == {"FINISHED"}
      and not pm.is_enabled(scene) and modifier_flags(body) == flags_before)

# ---------------------------------------------------------------- object deleted while on
pm.enable(scene)
bpy.data.objects.remove(body, do_unlink=True)
try:
    problems = pm.disable(scene)
    raised = ""
except Exception as error:
    problems, raised = [], repr(error)
check("K6 disabling survives a deleted object", not raised, raised)
check("K6 the deleted object is reported", any("Hero" in problem for problem in problems), problems)
check("K6 the mode is off afterwards and scene settings are back",
      not pm.is_enabled(scene) and scene_settings() == settings_before)

failed = [name for name, ok in RESULTS if not ok]
print("F1.2 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
