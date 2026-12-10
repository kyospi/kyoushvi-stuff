# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-42: NoTables in Blender looked like AKE, not like the Tangtang file in Goo Engine (Kyoushvi 4 Dec 2026: "di
blender shader Notables malah seperti shader AKE"; "aku ingin shader sama persis").

Bug: B-42 (docs/kyoushvi/BUGS.md). Spec: docs/kyoushvi/specs/B-42.md. Related: X-11, X-12.

X-11 wrote only the settings where NoTables' material differs from AKE's sample, so on a character the setup had
already tuned, every setting NoTables left at AKE's value kept the setup's value. It also kept AKE's colour nodes
(RGB Curves, Hue/Saturation, Separate/Combine XYZ) that NoTables' file does not have, its links on sockets the file
leaves free, its blend mode, and one template per kind where the file has one per material. Now the NoTables copy
mirrors the file's material: every free setting, the free sockets, textures straight into the shader, the render
method, and the file's material of the same name before the kind's _01.

The stand-in file and character come from the X-11 test (nothing of the real file is in the repository).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b_42_notables_exact_blender.py
"""
import importlib.util
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish, main_group, d_link = x11.check, x11.finish, x11.main_group, x11.d_link

from setup_wizard.kyoushvi import notables_shader, shader_choice  # noqa: E402

COLOUR_NODES = {"CURVE_RGB", "HUE_SAT", "SEPXYZ", "COMBXYZ"}
CLOTH_02_NORMAL = 0.33
FACE_MIX = 0.2817


def by_id(sockets, identifier):
    return next(s for s in sockets if s.identifier == identifier)


def into(material, prefix):
    """The link into the main group's first input whose name starts with `prefix`."""
    group = main_group(material)
    return next((link for link in material.node_tree.links if link.to_node == group
                 and link.to_socket.name.startswith(prefix)), None)


def straight(material, link):
    """Make `link` come straight from the image texture behind the colour nodes; returns that texture node."""
    node = link.from_node
    while node.type != "TEX_IMAGE":
        node = next(s for s in node.inputs if s.is_linked).links[0].from_node
    material.node_tree.links.new(node.outputs["Color"], link.to_socket)
    return node


def exact_file(path):
    """A NoTables-like file that differs from AKE the way the real one does (B-42 dump, 4 Dec 2026)."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    by_name = {m.name: m for m in target.materials}
    hair, body, cloth, iris = (by_name["M_actor_stand_%s_01" % k] for k in ("hair", "body", "cloth", "iris"))
    # hair: _D straight from the texture into the dirt, _HN straight from the texture
    dirt = d_link(hair).from_node
    straight(hair, dirt.inputs["Socket"].links[0])
    straight(hair, into(hair, "_HN"))
    # skin: no normal map (the file leaves _N free)
    body.node_tree.links.remove(into(body, "_N"))
    # cloth: dithered; its _E texture read as Non-Color
    cloth.surface_render_method = "DITHERED"
    e_texture = into(cloth, "_E").from_node
    e_texture.image = bpy.data.images.new("T_actor_stand_cloth_01_E.png", 4, 4)
    e_texture.image.colorspace_settings.name = "Non-Color"
    # iris: the texture reads the plain UV (no parallax group) and goes straight in
    texture = straight(iris, into(iris, "D_RGB"))
    for link in list(texture.inputs["Vector"].links):
        iris.node_tree.links.remove(link)
    # face: the dirt mixed back with the plain texture, Mix(0.2817, A = dirt, B = texture), no RGB Curves
    face = by_name["M_actor_stand_face_01"]
    dirt = d_link(face).from_node
    texture = straight(face, dirt.inputs["Socket"].links[0])
    mix = face.node_tree.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MIX"
    by_id(mix.inputs, "Factor_Float").default_value = FACE_MIX
    face.node_tree.links.new(dirt.outputs["Color"], by_id(mix.inputs, "A_Color"))
    face.node_tree.links.new(texture.outputs["Color"], by_id(mix.inputs, "B_Color"))
    face.node_tree.links.new(by_id(mix.outputs, "Result_Color"), into(face, "_D(sRGB)R").to_socket)
    # a second cloth material with its own settings
    cloth_02 = cloth.copy()
    cloth_02.name = "M_actor_stand_cloth_02"
    main_group(cloth_02).inputs["NormalStrength"].default_value = CLOTH_02_NORMAL
    made = list(target.materials) + [cloth_02]
    bpy.data.libraries.write(str(path), set(made + list(target.node_groups)), fake_user=True)
    for material in made:
        bpy.data.materials.remove(material)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)
    for image in list(bpy.data.images):
        if image.users == 0:
            bpy.data.images.remove(image)


def upstream_types(material, link):
    """Node types between the image texture and the socket of `link` (the dirt group skipped)."""
    types, node = [], link.from_node
    while node.type != "TEX_IMAGE":
        types.append(node.type if not (node.type == "GROUP" and node.node_tree.name.startswith("Dirt")) else "DIRT")
        node = next(s for s in node.inputs if s.is_linked).links[0].from_node
    return types


def value(material, name):
    return round(main_group(material).inputs[name].default_value, 4)


def main():
    shader_choice.register()
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    exact_file(tt_file)
    with bpy.data.libraries.load(str(x11.AKE), link=True) as (_source, target):
        target.materials = ["body_01", "hair_01"]
    ake_smooth = round(main_group(target.materials[0]).inputs["SmoothnessMax"].default_value, 4)
    ake_hn = round(main_group(target.materials[1]).inputs["HNormalStrength"].default_value, 4)
    for material in list(target.materials):
        library = material.library
        bpy.data.materials.remove(material)
    bpy.data.libraries.remove(library)

    rig, meshes = x11.character()
    # the FBX setup tunes AKE's settings itself (Tangtang M2, 4 Dec 2026: SmoothnessMax 2.0, HNormalStrength 1.5)
    main_group(meshes["Skin"].material_slots[0].material).inputs["SmoothnessMax"].default_value = 2.0
    main_group(meshes["Hair"].material_slots[0].material).inputs["HNormalStrength"].default_value = 1.5
    meshes["PartCloth1"].material_slots[0].material.surface_render_method = "BLENDED"
    setup_e = bpy.data.images.new("T_actor_kilo_cloth_E.png", 4, 4)   # the FBX setup reads _E as sRGB
    into(meshes["PartCloth1"].material_slots[0].material, "_E").from_node.image = setup_e
    # the FBX setup names its materials as the game does: the file's material of that name is the template
    second = meshes["PartCloth1"].material_slots[0].material.copy()
    second.name = "M_actor_stand_cloth_02.001"
    obj = bpy.data.objects.new("Cloth2", bpy.data.meshes.new("Cloth2"))
    obj.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    obj.data.materials.append(second)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    scene.collection.objects.link(obj)
    meshes["Cloth2"] = obj
    check("B-42 the stand-in character has AKE's colour nodes on hair _D and _HN",
          set(upstream_types(meshes["Hair"].material_slots[0].material,
                             d_link(meshes["Hair"].material_slots[0].material))) & COLOUR_NODES and
          set(upstream_types(meshes["Hair"].material_slots[0].material,
                             into(meshes["Hair"].material_slots[0].material, "_HN"))) & COLOUR_NODES)

    notables_shader.remember_file(str(tt_file))
    scene.ky_shader_endfield = "NOTABLES"
    message = shader_choice.switch(bpy.context, rig)
    check("B-42 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    now = {part: o.material_slots[0].material for part, o in meshes.items()}

    check("B-42 a setting NoTables left at AKE's value is NoTables's, not the setup's (skin SmoothnessMax)",
          value(now["Skin"], "SmoothnessMax") == ake_smooth, (value(now["Skin"], "SmoothnessMax"), ake_smooth))
    check("B-42 same on hair (HNormalStrength)", value(now["Hair"], "HNormalStrength") == ake_hn,
          (value(now["Hair"], "HNormalStrength"), ake_hn))
    check("B-42 X-11's settings still arrive", value(now["PartCloth1"], "NormalStrength") == 1.2,
          value(now["PartCloth1"], "NormalStrength"))

    hair = now["Hair"]
    d_types = upstream_types(hair, d_link(hair)) if d_link(hair) else None
    check("B-42 hair _D: the texture goes straight into the dirt, no AKE colour nodes", d_types == ["DIRT"], d_types)
    hn = into(hair, "_HN")
    hn_types = upstream_types(hair, hn) if hn else None
    check("B-42 hair _HN: the texture goes straight in", hn_types == [], hn_types)
    check("B-42 hair _HN still reads the setup's own texture node",
          hn is not None and hn.from_node.type == "TEX_IMAGE" and hn.from_socket.name == "Color")

    face = now["Part面"]
    link = into(face, "_D(sRGB)R")
    mix = link.from_node if link else None
    ok = mix is not None and mix.type == "MIX"
    a = by_id(mix.inputs, "A_Color").links[0].from_node if ok and by_id(mix.inputs, "A_Color").is_linked else None
    b = by_id(mix.inputs, "B_Color").links[0].from_node if ok and by_id(mix.inputs, "B_Color").is_linked else None
    check("B-42 face _D: the file's dirt mix, its factor, dirt on A, the plain texture on B",
          ok and abs(by_id(mix.inputs, "Factor_Float").default_value - FACE_MIX) < 1e-4
          and a is not None and a.type == "GROUP" and a.node_tree.name.startswith("Dirt")
          and b is not None and b.type == "TEX_IMAGE"
          and a.inputs["Socket"].links and a.inputs["Socket"].links[0].from_node == b,
          (mix.type if mix else None, a.type if a else None, b.type if b else None))
    check("B-42 face: AKE's RGB Curves are gone", not any(n.type == "CURVE_RGB" for n in face.node_tree.nodes))

    skin = now["Skin"]
    check("B-42 skin: _N is free as in the file", into(skin, "_N") is None,
          into(skin, "_N").from_node.name if into(skin, "_N") else None)
    check("B-42 the setup's skin keeps its own _N", into(bpy.data.materials["Avatar_PMX_Skin.001"], "_N") is not None)

    check("B-42 cloth gets the file's render method", now["PartCloth1"].surface_render_method == "DITHERED",
          now["PartCloth1"].surface_render_method)
    check("B-42 the setup's cloth keeps its own render method",
          bpy.data.materials["Avatar_PMX_PartCloth1.001"].surface_render_method == "BLENDED")
    e_link = into(now["PartCloth1"], "_E")
    e_image = e_link.from_node.image if e_link and e_link.from_node.type == "TEX_IMAGE" else None
    check("B-42 cloth _E reads the setup's texture in the file's colour space (Non-Color)",
          e_image is not None and e_image.colorspace_settings.name == "Non-Color"
          and e_image.filepath == setup_e.filepath and e_image.name.startswith(setup_e.name),
          (e_image.name, e_image.colorspace_settings.name) if e_image else None)
    check("B-42 the setup's own _E image stays sRGB (AKE reads it)", setup_e.colorspace_settings.name == "sRGB",
          setup_e.colorspace_settings.name)

    iris = now["Pupil"]
    d_rgb = into(iris, "D_RGB")
    check("B-42 iris: the texture goes straight in", d_rgb is not None and d_rgb.from_node.type == "TEX_IMAGE",
          d_rgb.from_node.type if d_rgb else None)
    check("B-42 iris: no parallax on the texture, as in the file",
          d_rgb is not None and d_rgb.from_node.type == "TEX_IMAGE" and not d_rgb.from_node.inputs["Vector"].is_linked)

    check("B-42 a material named as the file's cloth_02 gets cloth_02's settings",
          now["Cloth2"].name.startswith("NT ") and value(now["Cloth2"], "NormalStrength") == CLOTH_02_NORMAL,
          (now["Cloth2"].name, value(now["Cloth2"], "NormalStrength")))
    check("B-42 a PMX cloth (no file name) keeps the kind's cloth_01",
          value(now["PartCloth1"], "NormalStrength") == 1.2)

    scene.ky_shader_endfield = "BUILT_IN"
    shader_choice.switch(bpy.context, rig)
    check("B-42 back to AKE restores the setup's materials", all(
        not o.material_slots[0].material.name.startswith("NT ") for o in meshes.values()))
    check("B-42 back to AKE removes the NoTables image copies", not any(" NT " in i.name for i in bpy.data.images),
          [i.name for i in bpy.data.images if " NT " in i.name])
    shader_choice.unregister()
    finish()


main()
