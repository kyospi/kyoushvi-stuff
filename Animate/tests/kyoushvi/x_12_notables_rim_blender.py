# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-12: NoTables' rim light rebuilt with Blender's own nodes (Kyoushvi 4 Dec 2026: NoTables looked like AKE in
Blender 5.2, "di GooEngine hasilnya lebih bagus"). Spec: docs/kyoushvi/specs/X-12.md.

NoTables' 'Lit rimlight TANGTANG' is made of Goo Engine nodes (Shader Info, Curvature), undefined in Blender 5.2, so
X-11 left it out. In this Blender the character now gets Animate's 'NT Rim (Blender)' group at the same place: a
bright emission on the silhouette, only on the side the Light empty shines on (the 'LightDirection' attribute AKE's
Light modifier writes). The stand-in NoTables file and character come from the X-11 test; its rim stands in for the
Goo one by answering 'does not run here'.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_12_notables_rim_blender.py
"""
import importlib.util
import math
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_shader, shader_choice  # noqa: E402

NATIVE = getattr(notables_shader, "NATIVE_RIM", "NT Rim (Blender)")


def surface_node(material):
    out = next(n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    return out.inputs["Surface"].links[0].from_node if out.inputs["Surface"].links else None


def sphere_render(group, light):
    """A black sphere seen from the front with only the rim on it; light = the LightDirection attribute.
    Returns (left edge, centre, right edge) brightness of the middle row."""
    scene = bpy.data.scenes.new("x12 render")
    mesh = bpy.data.meshes.new("x12 sphere")
    import bmesh
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=48, v_segments=24, radius=1.0)
    shape.to_mesh(mesh)
    shape.free()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    attribute = mesh.attributes.new("LightDirection", "FLOAT_VECTOR", "POINT")
    for item in attribute.data:
        item.vector = light
    material = bpy.data.materials.new("x12 rim only")
    tree = material.node_tree
    black = tree.nodes.new("ShaderNodeEmission")
    black.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    rim = tree.nodes.new("ShaderNodeGroup")
    rim.node_tree = group
    rim.inputs["Strength"].default_value = 20.0
    out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    for node in [n for n in tree.nodes if n not in (black, rim, out)]:
        tree.nodes.remove(node)
    tree.links.new(black.outputs[0], rim.inputs["Shader"])
    tree.links.new(rim.outputs[0], out.inputs["Surface"])
    mesh.materials.append(material)
    obj = bpy.data.objects.new("x12 sphere", mesh)
    scene.collection.objects.link(obj)
    camera = bpy.data.objects.new("x12 camera", bpy.data.cameras.new("x12 camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 2.4
    camera.location, camera.rotation_euler = (0.0, -6.0, 0.0), (math.pi / 2, 0.0, 0.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.world = bpy.data.worlds.new("x12 black")
    scene.world.color = (0.0, 0.0, 0.0)
    for node in scene.world.node_tree.nodes if scene.world.node_tree else ():
        if node.type == "BACKGROUND":
            node.inputs["Strength"].default_value = 0.0
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = 64
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = str(x11.WORK / "x12_rim.png")
    window = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    with bpy.context.temp_override(**({"window": window} if window else {})):
        bpy.ops.render.render(write_still=True, scene=scene.name)
    image = bpy.data.images.load(scene.render.filepath)
    pixels = list(image.pixels)
    width = image.size[0]

    def brightness(x0, x1, y=32):
        return max(sum(pixels[(y * width + x) * 4:(y * width + x) * 4 + 3]) / 3.0 for x in range(x0, x1))
    return brightness(4, 14), brightness(26, 38), brightness(50, 60)


def main():
    shader_choice.register()
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    x11.stand_in_file(tt_file)
    notables_shader.remember_file(str(tt_file))
    rig, meshes = x11.character()
    real = notables_shader.runs_here
    # the real rim group holds Goo Engine nodes: in Blender 5.2 it does not run
    notables_shader.runs_here = lambda group: not group.name.startswith(notables_shader.RIM_GROUP) and real(group)
    scene.ky_shader_endfield = "NOTABLES"
    message = shader_choice.switch(bpy.context, rig)
    check("X-12 Apply NoTables does not say the rim needs Goo Engine", "Goo" not in message, message)
    for part in ("Skin", "PartCloth1", "Part面", "Hair"):
        material = meshes[part].material_slots[0].material
        rim = surface_node(material)
        check("X-12 %s: Animate's rim wraps the output" % part,
              rim is not None and rim.type == "GROUP" and rim.node_tree.name.startswith(NATIVE)
              and rim.inputs["Shader"].links and rim.inputs["Shader"].links[0].from_node == x11.main_group(material)
              and round(rim.inputs["Strength"].default_value, 1) == 20.0,
              rim.node_tree.name if rim is not None and rim.type == "GROUP" else rim)
    group = next((g for g in bpy.data.node_groups if g.name.startswith(NATIVE)), None)
    check("X-12 the rim group is built from nodes this Blender knows, without Shader to RGB",
          group is not None and not any(n.bl_idname in ("NodeUndefined", "ShaderNodeShaderToRGB") for n in group.nodes))
    check("X-12 the rim follows the Light empty (reads LightDirection)",
          group is not None and any(n.bl_idname == "ShaderNodeAttribute" and n.attribute_name == "LightDirection"
                                    for n in group.nodes))
    check("X-12 the Goo rim group is used by no material",
          not any(g.name.startswith(notables_shader.RIM_GROUP) and g.users for g in bpy.data.node_groups))
    if group is not None:
        # X-18: the Sun adds nothing to the rim, as in Goo; the rim's shape and side are checked with it lit
        for diffuse in [n for n in group.nodes if n.label == "Diffuse Shading"]:
            diffuse.inputs[1].default_value = 1.0
        left, centre, right = sphere_render(group, (1.0, 0.0, 0.0))
        check("X-12 render: the silhouette on the light's side is lit, the far side and the middle are not",
              right > 0.5 and left < 0.1 and centre < 0.1, (round(left, 3), round(centre, 3), round(right, 3)))
        left, centre, right = sphere_render(group, (-1.0, 0.0, 0.0))
        check("X-12 render: the light from the other side moves the rim there",
              left > 0.5 and right < 0.1, (round(left, 3), round(centre, 3), round(right, 3)))
    notables_shader.runs_here = real
    scene.ky_shader_endfield = "BUILT_IN"
    shader_choice.switch(bpy.context, rig)
    check("X-12 back to AKE: no material uses the rim",
          not any(n.type == "GROUP" and n.node_tree and n.node_tree.name.startswith(NATIVE)
                  for obj in meshes.values() for n in obj.material_slots[0].material.node_tree.nodes))
    shader_choice.unregister()
    finish()


main()
