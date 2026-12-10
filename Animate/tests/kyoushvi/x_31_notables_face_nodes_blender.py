# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-31: NoTables sets the face's geometry nodes as the file does (Tangtang file by its author; Kyoushvi 9 Dec 2026:
"lanjut saja sampai jam 5").

The Tangtang file's face moves a copy of its iris and brows 10 cm towards the camera, in the file's ALPHA materials,
so the eyes show through the fringe ('眼透位移'). The FBX setup's face has the same group ('Face_ALPHA') moving them 10 m
(never seen), and after NoTables its material inputs named AKE's template materials, on no face. Apply points the
inputs at the face's NoTables materials and the file's ALPHA materials, and gives the modifier a copy of the group
with the file's values; back to AKE puts everything back. Measured on Tangtang (9 Dec 2026, face camera): eyes 4.17
to 2.02. Spec: docs/kyoushvi/specs/X-31.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_31_notables_face_nodes_blender.py
"""
import importlib.util
import json
import os
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_shader, shader_choice  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property  # noqa: E402

try:
    from setup_wizard.kyoushvi import notables_face_nodes
except ImportError:
    check("X-31 notables_face_nodes exists", False)
    finish()

FACE, PROP = "S_actor_stand_face_01_lod0", "S_actor_stand_prop_01_lod0"
EYE_INPUTS = ("irisMat", "browMat", "irisAlphaMat", "browAlphaMat")
SCALE_NODE = "Offset scale"
IRIS_ALPHA, BROW_ALPHA = "M_actor_stand_iris_01 ALPHA", "M_actor_stand_brow_01 ALPHA"
MATH_NODE = "Same name, other math"
IRIS_TEX, FACE_TEX = "T_actor_stand_iris_01_D.png", "T_actor_stand_face_01_D.png"


def group_with(name, materials, scale=None, math=None):
    """A geometry nodes group of the face's shape: Geometry in and out, `materials` inputs; with `scale`, a Vector
    Math Scale node holding it (the see-through group's offset); with `math` (operation, value), a Math node named
    MATH_NODE."""
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for material in materials:
        group.interface.new_socket(material, in_out="INPUT", socket_type="NodeSocketMaterial")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    given, out = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    group.links.new(given.outputs[0], out.inputs[0])
    if scale is not None:
        node = group.nodes.new("ShaderNodeVectorMath")
        node.name, node.operation = SCALE_NODE, "SCALE"
        node.inputs["Scale"].default_value = scale
    if math is not None:
        node = group.nodes.new("ShaderNodeMath")
        node.name, node.operation = MATH_NODE, math[0]
        node.inputs[1].default_value = math[1]
    return group


def put(obj, name, group, values):
    modifier = obj.modifiers.new(name, "NODES")
    modifier.node_group = group
    for item in group.interface.items_tree:
        if item.in_out == "INPUT" and item.name in values:
            set_modifier_property(modifier, item.identifier, values[item.name])
    return modifier


def read(modifier, name):
    item = next(i for i in modifier.node_group.interface.items_tree if i.in_out == "INPUT" and i.name == name)
    return get_modifier_property(modifier, item.identifier)


def alpha_material(name, image):
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    emission = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(node.outputs["Color"], emission.inputs["Color"])
    out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    tree.links.new(emission.outputs[0], out.inputs["Surface"])
    return material


def face_mesh(name, materials):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(i, i % 2, 0) for i in range(len(materials) + 2)], [],
                     [(i, i + 1, i + 2) for i in range(len(materials))])
    for index, material in enumerate(materials):
        mesh.materials.append(material)
        mesh.polygons[index].material_index = index
    return bpy.data.objects.new(name, mesh)


def build(path):
    """X-11's stand-in file plus the face of its scene: its own materials, a see-through modifier (offset 0.1, the
    face's iris and brow, the file's ALPHA materials) and a FaceMat modifier."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for block in list(target.materials) + list(target.node_groups):
        block.use_fake_user = True
    mats = bpy.data.materials
    for name, texture in ((IRIS_ALPHA, IRIS_TEX), (BROW_ALPHA, FACE_TEX)):
        image = bpy.data.images.new(texture, 4, 4)
        image.alpha_mode = "STRAIGHT"
        alpha_material(name, image).use_fake_user = True
    face = face_mesh(FACE, [mats["M_actor_stand_face_01"], mats["M_actor_stand_iris_01"],
                            mats["M_actor_stand_brow_01"]])
    bpy.context.scene.collection.objects.link(face)
    put(face, "GN eyes", group_with("Eye see-through file", EYE_INPUTS, 0.1, ("MULTIPLY", 2.0)),
        {"irisMat": mats["M_actor_stand_iris_01"], "browMat": mats["M_actor_stand_brow_01"],
         "irisAlphaMat": mats[IRIS_ALPHA], "browAlphaMat": mats[BROW_ALPHA]})
    put(face, "GN facemat", group_with("Face raycast file", ("FaceMat",)), {"FaceMat": mats["M_actor_stand_face_01"]})
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)


def character():
    """The FBX setup's face: AKE's face, iris and brow materials (their own D textures, Channel Packed), AKE's
    see-through group (offset 10) and FaceMat group naming AKE's template materials; a prop whose material modifier
    the file has nothing for."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    worn = []
    for ake_name, kind, texture in (("face_01", "face", FACE_TEX), ("iris_01", "iris", IRIS_TEX),
                                    ("eyebrow_01", "brow", None)):
        material = x11.append_ake([ake_name])[0]
        material.name = "M_actor_stand_%s_01.001" % kind
        link = x11.d_link(material)
        if texture and link is not None and link.from_node.type == "TEX_IMAGE":
            image = bpy.data.images.new(texture, 4, 4)
            image.alpha_mode = "CHANNEL_PACKED"
            link.from_node.image = image
        worn.append(material)
    templates = {name: bpy.data.materials.new(name) for name in
                 ("face_01", "iris_01", "eyebrow_01", "iris_01_ALPHA", "eyebrow_01_ALPHA")}
    face = face_mesh(FACE, worn)
    prop = face_mesh(PROP, [worn[0]])
    for obj in (face, prop):
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
    put(face, "Facemat", group_with("Facemat", ("FaceMat",)), {"FaceMat": templates["face_01"]})
    eyes = group_with("Face_ALPHA", EYE_INPUTS, 10.0, ("ADD", 0.5))
    eyes.use_fake_user = True     # another character uses it too
    put(face, "Face_ALPHA", eyes, {"irisMat": templates["iris_01"], "browMat": templates["eyebrow_01"],
                                   "irisAlphaMat": templates["iris_01_ALPHA"],
                                   "browAlphaMat": templates["eyebrow_01_ALPHA"]})
    put(prop, "Prop nodes", group_with("Prop nodes", ("propMat",)), {"propMat": templates["face_01"]})
    return rig, face, prop


def state(face, prop):
    """What the test watches: each face modifier's group and material inputs, the prop's input."""
    found = {}
    for modifier in face.modifiers:
        if modifier.type == "NODES":
            found[modifier.name] = (modifier.node_group.name, {item.name: getattr(read(modifier, item.name), "name",
                                                                                    None)
                                                               for item in modifier.node_group.interface.items_tree
                                                               if item.in_out == "INPUT"
                                                               and item.socket_type == "NodeSocketMaterial"})
    found["prop"] = read(prop.modifiers["Prop nodes"], "propMat").name
    return found


def scale_of(group):
    return round(group.nodes[SCALE_NODE].inputs["Scale"].default_value, 4)


def switch(scene, rig, key):
    scene.ky_shader_endfield = key
    return shader_choice.switch(bpy.context, rig)


def copies():
    """X-31's copies: the ALPHA materials and the groups it tags (X-29's 'NT File Normals' is not one)."""
    return sorted([m.name for m in bpy.data.materials if m.name.startswith("NT ") and "ALPHA" in m.name]
                  + [g.name for g in bpy.data.node_groups if g.name.startswith("NT ")
                     and g.get(notables_face_nodes.TAG)])


def main():
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    build(tt_file)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene

    specs = (notables_shader._read_scene(str(tt_file)).get("face_nodes") or {}).get(FACE) or []
    eyes_spec = next((s for s in specs if set(s.get("inputs", {})) == set(EYE_INPUTS)), None)
    check("X-31 reading the file: the face's two material modifiers", len(specs) == 2 and eyes_spec is not None,
          specs)
    check("X-31 reading the file: the see-through inputs' materials and its offset 0.1",
          eyes_spec is not None and eyes_spec["inputs"].get("irisAlphaMat") == IRIS_ALPHA
          and eyes_spec["inputs"].get("irisMat") == "M_actor_stand_iris_01"
          and abs(eyes_spec["values"][SCALE_NODE][1]["Scale"] - 0.1) < 1e-6, eyes_spec)

    rig, face, prop = character()
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    notables_shader.remember_file(str(tt_file))
    before = state(face, prop)
    message = switch(scene, rig, "NOTABLES")
    slots = {kind: next(s.material for s in face.material_slots if kind in s.material.name)
             for kind in ("face", "iris", "brow")}
    now = state(face, prop)
    check("X-31 Apply: the face wears NoTables copies", rig.get(shader_choice.APPLIED) == "NOTABLES"
          and all(m.name.startswith("NT ") for m in slots.values()), [m.name for m in slots.values()])
    check("X-31 FaceMat, irisMat and browMat name the face's NoTables materials",
          now["Facemat"][1] == {"FaceMat": slots["face"].name}
          and now["Face_ALPHA"][1]["irisMat"] == slots["iris"].name
          and now["Face_ALPHA"][1]["browMat"] == slots["brow"].name, now)
    check("X-31 the ALPHA inputs name NoTables copies of the file's ALPHA materials",
          now["Face_ALPHA"][1]["irisAlphaMat"] == "NT " + IRIS_ALPHA
          and now["Face_ALPHA"][1]["browAlphaMat"] == "NT " + BROW_ALPHA, now)
    iris_alpha = bpy.data.materials.get("NT " + IRIS_ALPHA)
    shown = [n.image for n in iris_alpha.node_tree.nodes if n.type == "TEX_IMAGE"] if iris_alpha else []
    check("X-31 the ALPHA copy shows the character's iris texture, read Straight as the file does",
          len(shown) == 1 and shown[0] is not None and shown[0].library is None
          and notables_shader._base(shown[0].name).startswith(IRIS_TEX) and shown[0].alpha_mode == "STRAIGHT"
          and IRIS_TEX + ".001" not in bpy.data.images, [(i.name, i.alpha_mode) for i in shown if i])
    eyes = face.modifiers["Face_ALPHA"].node_group
    check("X-31 the see-through modifier uses a copy of AKE's group with the file's offset 0.1; AKE's group keeps 10",
          eyes.name == "NT Face_ALPHA" and scale_of(eyes) == 0.1
          and scale_of(bpy.data.node_groups["Face_ALPHA"]) == 10.0, (eyes.name, scale_of(eyes)))
    decoy = eyes.nodes[MATH_NODE]
    check("X-31 a node of the file's name that does other math keeps its own value",
          decoy.operation == "ADD" and abs(decoy.inputs[1].default_value - 0.5) < 1e-6,
          (decoy.operation, decoy.inputs[1].default_value))
    check("X-31 FaceMat's group has the file's values already: no copy", now["Facemat"][0] == "Facemat", now)
    check("X-31 Apply says how many modifiers are set as the file's", "the file's face nodes on 2 modifiers"
          in message, message)
    check("X-31 the prop's modifier is not touched", now["prop"] == before["prop"], now["prop"])
    saved = json.loads(face.get(notables_face_nodes.STATE, "null"))
    check("X-31 the face remembers each modifier's group and material inputs",
          saved is not None and saved.get("Face_ALPHA", {}).get("group") == "Face_ALPHA", saved)
    template = bpy.data.materials["iris_01_ALPHA"]
    check("X-31 the template the input named keeps a fake user while the copy is in its place (as B-46)",
          template.use_fake_user and bpy.data.node_groups["Face_ALPHA"].use_fake_user,
          (template.use_fake_user, template.users))

    message = switch(scene, rig, "BUILT_IN")
    check("X-31 back to AKE: groups and inputs as before Apply, no mark", state(face, prop) == before
          and notables_face_nodes.STATE not in face, (state(face, prop), message))
    check("X-31 back to AKE: Animate's fake user taken back, the user's kept",
          not template.use_fake_user and notables_face_nodes.KEPT not in template
          and bpy.data.node_groups["Face_ALPHA"].use_fake_user, (template.use_fake_user, template.keys()))
    check("X-31 back to AKE: the NoTables copies are gone", copies() == [], copies())

    for key in ("NOTABLES", "BUILT_IN", "NOTABLES"):
        message = switch(scene, rig, key)
    check("X-31 Apply again: the same, one copy each", state(face, prop) == now
          and copies() == sorted(["NT " + IRIS_ALPHA, "NT " + BROW_ALPHA, "NT Face_ALPHA"])
          and "the file's face nodes on 2 modifiers" in message, (state(face, prop), copies(), message))
    message = switch(scene, rig, "NOTABLES")
    check("X-31 Apply while applied: still one copy each", copies() == sorted(["NT " + IRIS_ALPHA, "NT " + BROW_ALPHA,
                                                                               "NT Face_ALPHA"]), copies())
    switch(scene, rig, "BUILT_IN")
    check("X-31 and back to AKE once more", state(face, prop) == before and copies() == [], copies())

    switch(scene, rig, "NOTABLES")
    face.modifiers["Facemat"].name = "Facemat renamed"
    message = switch(scene, rig, "BUILT_IN")
    check("X-31 back to AKE says which modifier could not go back", "could not go back as before NoTables" in message
          and FACE + ": Facemat" in message and face.modifiers["Face_ALPHA"].node_group.name == "Face_ALPHA",
          message)

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
