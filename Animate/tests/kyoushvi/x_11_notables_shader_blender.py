# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-11: a third Endfield shader, NoTables (Kyoushvi, 3 Dec 2026: "ini shader ke-3 untuk Endfield").

The 'Tangtang TO DISTRIBUTE.blend' file is the AKE shader (the same groups as setup_wizard/shaders/ake/AKE.blend) with
per-material settings, Layla3D's dirt noise on the base colour and a rim group around the output. Nothing of that file
goes into the repository: Animate reads Kyoushvi's own copy at Apply. This test makes a stand-in file from the bundled
AKE.blend (changed settings + the three helper groups) and a synthetic Endfield character with AKE materials.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_11_notables_shader_blender.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
AKE = ROOT / "setup_wizard" / "shaders" / "ake" / "AKE.blend"
WORK = Path(tempfile.mkdtemp(prefix="x11_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")
os.environ["USERPROFILE"] = os.environ["HOME"] = str(WORK / "home")   # never Kyoushvi's own Downloads

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (" - %s" % (detail,) if detail else ""))
    if not ok:
        failures.append(label)


def finish():
    print("SUMMARY %d failed" % len(failures))
    sys.exit(1 if failures else 0)


from setup_wizard.kyoushvi import shader_choice  # noqa: E402

keys = [key for key, _label, _desc in shader_choice.CHOICES[shader_choice.ENDFIELD]]
check("X-11 Endfield offers XIYAG, AKE and NoTables", keys[:2] == ["XIYAG", "BUILT_IN"] and "NOTABLES" in keys, keys)
try:
    from setup_wizard.kyoushvi import notables_shader
except ImportError as error:
    check("X-11 notables_shader module exists", False, error)
    finish()

KINDS = {"body": "body_01", "cloth": "cloth_01", "face": "face_01", "hair": "hair_01", "iris": "iris_01",
         "brow": "eyebrow_01"}
TUNING = {"cloth": {"NormalStrength": 1.2}, "body": {"ToonfresnelPow": 1.4}, "face": {"Face Final brightness": 1.47},
          "hair": {"SmoothnessMax": 0.0669}, "iris": {"Eyes brightness": 1.5}}
DIRT_AT = {"body": ((0.0, 0.57, 0.0), 6.5), "cloth": ((0.0, 0.0, 0.0), 6.5), "face": ((0.0, 0.0, 0.0), 6.5),
           "hair": ((0.0, 0.0, 0.0), 20.3)}


def append_ake(names):
    with bpy.data.libraries.load(str(AKE), link=False) as (source, target):
        target.materials = [name for name in names if name in source.materials]
    return list(target.materials)


def main_group(material):
    return next(n for n in material.node_tree.nodes if n.type == "GROUP" and n.node_tree
                and n.node_tree.name.startswith("Arknights: Endfield_PBRToon"))


def helper_groups():
    dirt = bpy.data.node_groups.new("Dirt effect by Layla3D", "ShaderNodeTree")
    dirt.interface.new_socket("Socket", in_out="INPUT", socket_type="NodeSocketColor")
    dirt.interface.new_socket("Location", in_out="INPUT", socket_type="NodeSocketVector")
    dirt.interface.new_socket("Scale", in_out="INPUT", socket_type="NodeSocketFloat")
    dirt.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    gin, gout = dirt.nodes.new("NodeGroupInput"), dirt.nodes.new("NodeGroupOutput")
    dirt.links.new(gin.outputs["Socket"], gout.inputs["Color"])
    rim = bpy.data.node_groups.new("Lit rimlight TANGTANG", "ShaderNodeTree")
    rim.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    rim.interface.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
    rim.interface.new_socket("Rim Light Colour", in_out="INPUT", socket_type="NodeSocketColor")
    rim.interface.new_socket("Strength", in_out="INPUT", socket_type="NodeSocketFloat")
    gin, gout = rim.nodes.new("NodeGroupInput"), rim.nodes.new("NodeGroupOutput")
    rim.links.new(gin.outputs[0], gout.inputs[0])
    soot = bpy.data.node_groups.new("TANGTANG Dirt and Soot", "GeometryNodeTree")
    soot.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    soot.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    soot.interface.new_socket("Dirt", in_out="INPUT", socket_type="NodeSocketFloat")
    gin, gout = soot.nodes.new("NodeGroupInput"), soot.nodes.new("NodeGroupOutput")
    store = soot.nodes.new("GeometryNodeStoreNamedAttribute")
    store.inputs["Name"].default_value = "TANGTANG Dirt"
    soot.links.new(gin.outputs["Geometry"], store.inputs["Geometry"])
    soot.links.new(gin.outputs["Dirt"], store.inputs["Value"])
    soot.links.new(store.outputs["Geometry"], gout.inputs["Geometry"])
    return dirt, rim, soot


def d_link(material):
    group = main_group(material)
    return next((link for link in material.node_tree.links if link.to_node == group
                 and link.to_socket.name.startswith("_D(sRGB)R")), None)


def stand_in_file(path):
    """The NoTables file's shape: M_actor_<name>_<kind>_01 materials on AKE groups, tuned, with dirt and rim."""
    path.parent.mkdir(parents=True, exist_ok=True)
    dirt, rim, soot = helper_groups()
    made = []
    for kind, ake_name in KINDS.items():
        material = append_ake([ake_name])[0]
        material.name = "M_actor_stand_%s_01" % kind
        group = main_group(material)
        for name, value in TUNING.get(kind, {}).items():
            group.inputs[name].default_value = value
        tree = material.node_tree
        if kind in DIRT_AT:
            node = tree.nodes.new("ShaderNodeGroup")
            node.node_tree = dirt
            node.inputs["Location"].default_value, node.inputs["Scale"].default_value = DIRT_AT[kind]
            link = d_link(material)
            if link is not None:
                source = link.from_socket
                tree.links.new(source, node.inputs["Socket"])
                tree.links.new(node.outputs["Color"], link.to_socket)
            node = tree.nodes.new("ShaderNodeGroup")
            node.node_tree = rim
            node.inputs["Strength"].default_value = 20.0
            out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
            surface = out.inputs["Surface"].links[0].from_socket
            tree.links.new(surface, node.inputs["Shader"])
            tree.links.new(node.outputs["Shader"], out.inputs["Surface"])
        made.append(material)
    # an unshaded copy, as the real file has: never a template
    made.append(bpy.data.materials.new("M_actor_stand_body_01 UNSHADED"))
    bpy.data.libraries.write(str(path), set(made + [soot]), fake_user=True)
    for material in made:
        bpy.data.materials.remove(material)
    for group in (dirt, rim, soot):
        bpy.data.node_groups.remove(group)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)
    for image in list(bpy.data.images):
        if image.users == 0:
            bpy.data.images.remove(image)


def character():
    """An Endfield PMX-like character: AKE materials named as the setup names them, its own D textures."""
    rig = bpy.data.objects.new("Kilo", bpy.data.armatures.new("Kilo"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    parts = {"Skin": "body_01", "PartCloth1": "cloth_01", "Part面": "face_01", "Hair": "hair_01",
             "Pupil": "iris_01", "Brow": "eyebrow_01"}
    meshes = {}
    for part, ake_name in parts.items():
        material = append_ake([ake_name])[0]
        material.name = "Avatar_PMX_%s.001" % part
        if part == "Skin":
            main_group(material).inputs["Is Skin?"].default_value = False   # as Kay's: the flag is not set
        link = d_link(material)
        if link is not None and link.from_node.type == "TEX_IMAGE":
            link.from_node.image = bpy.data.images.new("T_actor_kilo_%s_D.png" % part, 4, 4)
        obj = bpy.data.objects.new(part, bpy.data.meshes.new(part))
        obj.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        obj.data.materials.append(material)
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
        meshes[part] = obj
    return rig, meshes


def value(material, name):
    socket = main_group(material).inputs[name]
    return round(socket.default_value, 4)


def main():
    shader_choice.register()
    scene = bpy.context.scene
    tt_file = WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    stand_in_file(tt_file)
    rig, meshes = character()
    originals = {part: obj.material_slots[0].material for part, obj in meshes.items()}
    before = {part: value(m, "NormalStrength") if "NormalStrength" in main_group(m).inputs else None
              for part, m in originals.items()}
    images_before = set(bpy.data.images.keys())
    d_sources = {part: (d_link(m).from_node.name, d_link(m).from_socket.identifier) for part, m in originals.items()
                 if d_link(m) is not None}
    check("X-11 the stand-in character feeds _D on the parts that get dirt",
          all(p in d_sources for p in ("Skin", "PartCloth1", "Part面", "Hair")), d_sources)

    scene.ky_shader_endfield = "NOTABLES"
    target, files, reason = shader_choice.wanted(scene, rig)
    check("X-11 no NoTables file: AKE stays, with a reason", target == "BUILT_IN" and reason and "NoTables" in reason,
          (target, reason))
    lines = shader_choice.card_lines(scene, rig)
    check("X-11 the card says why", any("NoTables" in text for _icon, text in lines), lines)

    # Kyoushvi 4 Dec 2026: the file sat in Downloads, never picked, and the card said it was not found
    downloads = WORK / "home" / "Downloads"
    downloads.mkdir(parents=True)
    shutil.copy(tt_file, downloads / tt_file.name)
    target, files, reason = shader_choice.wanted(scene, rig)
    check("X-11 the file in Downloads is found without picking it",
          target == "NOTABLES" and files and os.path.samefile(files, downloads / tt_file.name), (target, files, reason))
    os.remove(downloads / tt_file.name)

    notables_shader.remember_file(str(tt_file))
    target, files, reason = shader_choice.wanted(scene, rig)
    check("X-11 the remembered file is found", target == "NOTABLES" and os.path.samefile(files, tt_file),
          (target, files, reason))
    message = shader_choice.switch(bpy.context, rig)
    check("X-11 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    now = {part: obj.material_slots[0].material for part, obj in meshes.items()}
    check("X-11 every AKE material became a NoTables copy",
          all(m.name.startswith("NT ") for m in now.values()), [m.name for m in now.values()])
    check("X-11 the setup's materials are untouched",
          all((value(m, "NormalStrength") if "NormalStrength" in main_group(m).inputs else None) == before[p]
              for p, m in originals.items()))
    check("X-11 cloth gets NoTables's NormalStrength", value(now["PartCloth1"], "NormalStrength") == 1.2,
          value(now["PartCloth1"], "NormalStrength"))
    check("X-11 PMX skin (flag off) gets the skin setting", value(now["Skin"], "ToonfresnelPow") == 1.4,
          value(now["Skin"], "ToonfresnelPow"))
    check("X-11 face gets NoTables's brightness", value(now["Part面"], "Face Final brightness") == 1.47)
    check("X-11 hair gets NoTables's smoothness", value(now["Hair"], "SmoothnessMax") == 0.0669)
    check("X-11 iris gets NoTables's brightness", value(now["Pupil"], "Eyes brightness") == 1.5)
    check("X-11 a setting NoTables left as AKE's is AKE's (B-42: the file's value, here the character's too)",
          value(now["Hair"], "Final brightness") == value(originals["Hair"], "Final brightness"))

    for part in ("Skin", "PartCloth1", "Part面", "Hair"):
        material = now[part]
        link = d_link(material)
        dirt = link.from_node if link else None
        ok = dirt is not None and dirt.type == "GROUP" and dirt.node_tree.name.startswith("Dirt effect by Layla3D")
        feed = dirt.inputs["Socket"].links[0] if ok and dirt.inputs["Socket"].links else None
        check("X-11 %s: dirt sits between the character's own colour and the shader" % part,
              feed is not None and (feed.from_node.name, feed.from_socket.identifier) == d_sources[part],
              (feed.from_node.name, d_sources[part]) if feed else link.from_node.name if link else None)
        if ok and part == "Skin":
            check("X-11 skin dirt keeps NoTables's place", tuple(round(v, 2) for v in dirt.inputs["Location"].
                                                                  default_value) == (0.0, 0.57, 0.0))
        out = next(n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL")
        rim = out.inputs["Surface"].links[0].from_node if out.inputs["Surface"].links else None
        check("X-11 %s: NoTables's rim wraps the output" % part,
              rim is not None and rim.type == "GROUP" and rim.node_tree.name.startswith("Lit rimlight TANGTANG")
              and rim.inputs["Shader"].links and rim.inputs["Shader"].links[0].from_node == main_group(material)
              and round(rim.inputs["Strength"].default_value, 1) == 20.0)
    check("X-11 no texture of the NoTables file came in", set(bpy.data.images.keys()) == images_before,
          sorted(set(bpy.data.images.keys()) - images_before))
    check("X-11 the NoTables file is not left linked",
          not any(Path(bpy.path.abspath(lib.filepath)).name == tt_file.name for lib in bpy.data.libraries)
          and not any(block.library for block in list(bpy.data.materials) + list(bpy.data.images)
                      + list(bpy.data.node_groups)), [lib.filepath for lib in bpy.data.libraries])

    # The real rim group is built from Goo Engine nodes (Shader Info, Curvature): in Blender 5.2 they are undefined
    # and the rim turns the whole character flat pink (render, 3 Dec 2026). AKE's own group has such a node too.
    with bpy.data.libraries.load(str(AKE), link=True) as (_source, target):
        target.node_groups = ["Arknights: Endfield_PBRToonBase"]
    goo = target.node_groups[0]
    check("X-11 a group with Goo Engine nodes does not run in this Blender",
          any(n.bl_idname == "NodeUndefined" for n in goo.nodes) and not notables_shader.runs_here(goo))
    rim_group = next(g for g in bpy.data.node_groups if g.name.startswith("Lit rimlight TANGTANG") and not g.library)
    check("X-11 the stand-in rim runs here", notables_shader.runs_here(rim_group))
    bpy.data.libraries.remove(goo.library)

    rig.ky_notables_dirt = 0.6
    dirt_mods = [obj.modifiers.get(notables_shader.DIRT_MODIFIER) for obj in meshes.values()]
    check("X-11 Dirt slider writes the dirt modifier", all(m is not None for m in dirt_mods[:4]) and
          all(abs(notables_shader.dirt_of(m) - 0.6) < 1e-4 for m in dirt_mods if m is not None),
          [(m.name, notables_shader.dirt_of(m)) if m else None for m in dirt_mods])

    real = shader_choice.bridge_available, shader_choice.find_xiyag
    shader_choice.bridge_available = lambda: True
    shader_choice.find_xiyag = lambda _scene, _rig: ("package.blend", "package.json")
    scene.ky_shader_endfield = "XIYAG"
    target, _files, reason = shader_choice.wanted(scene, rig)
    check("X-11 from NoTables, XIYAG still sees a PMX model ('NT ' copies)", target == "XIYAG", (target, reason))
    shader_choice.bridge_available, shader_choice.find_xiyag = real
    scene.ky_shader_endfield = "NOTABLES"
    shader_choice.switch(bpy.context, rig)
    check("X-11 Apply again changes nothing", all(not obj.material_slots[0].material.name.startswith("NT NT")
                                                  for obj in meshes.values()))
    scene.ky_shader_endfield = "BUILT_IN"
    shader_choice.switch(bpy.context, rig)
    check("X-11 back to AKE restores the materials",
          all(obj.material_slots[0].material == originals[p] for p, obj in meshes.items())
          and shader_choice.APPLIED not in rig)
    check("X-11 back to AKE removes the dirt modifier",
          not any(obj.modifiers.get(notables_shader.DIRT_MODIFIER) for obj in meshes.values()))
    check("X-11 back to AKE removes the NoTables copies",
          not any(m.name.startswith("NT ") for m in bpy.data.materials), [m.name for m in bpy.data.materials
                                                                       if m.name.startswith("NT ")])
    scene.ky_shader_endfield = "XIYAG"
    target, _files, _reason = shader_choice.wanted(scene, rig)
    check("X-11 XIYAG still answers (falls back to AKE without the bridge)", target == "BUILT_IN", target)
    shader_choice.unregister()
    check("X-11 unregister removes the Dirt slider", not hasattr(bpy.types.Object, "ky_notables_dirt"))
    finish()


if __name__ == "__main__":   # X-12 imports the stand-in file and character from here
    main()
