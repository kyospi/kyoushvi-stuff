# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-32: NoTables shades the character's face with the file face's own normals (Tangtang file by its author;
Kyoushvi 10 Dec 2026: "lanjut saja").

The Tangtang file's author edited the face and gave it custom normals of their own; the FBX setup's face keeps the
FBX's. The file's face has other faces than ours (our face holds the eye shadow), so Apply moves the file's normals
over by nearest face (Data Transfer), once, in the rest pose, and keeps ours to put back. Measured on Tangtang
(9 Dec 2026, face camera): face 2.46 to 2.16, eyes 2.07 to 1.94. Spec: docs/kyoushvi/specs/X-32.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_32_notables_face_normals_blender.py
"""
import importlib.util
import math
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

try:
    from setup_wizard.kyoushvi import notables_face_normals
except ImportError as error:
    check("X-32 notables_face_normals module exists", False, error)
    finish()

FACE, HAIR = "S_actor_stand_face_01_lod0", "S_actor_stand_hair_01_lod0"
FILE_TILT = (0.0, 0.6, 0.8)     # the file's face normals
OURS = (0.6, 0.0, 0.8)          # the FBX's


def triangles(name, count, material):
    """`count` triangles in a zigzag strip on the ground."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(i, i % 2, 0) for i in range(count + 2)], [], [(i, i + 1, i + 2) for i in range(count)])
    mesh.uv_layers.new(name="UV0")
    mesh.materials.append(material)
    return bpy.data.objects.new(name, mesh)


def tilted(obj, normal):
    obj.data.normals_split_custom_set([normal] * len(obj.data.loops))
    return obj


def build(path):
    """X-11's stand-in file plus a scene: the face (two triangles) with custom normals of its own, the hair without."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    for block in list(target.materials) + list(target.node_groups):
        block.use_fake_user = True
    material = bpy.data.materials["M_actor_stand_face_01"]
    for obj in (tilted(triangles(FACE, 2, material), FILE_TILT), triangles(HAIR, 1, material)):
        bpy.context.scene.collection.objects.link(obj)
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)


def character():
    """The FBX setup's face: the file's two triangles and one more (the eye shadow), the FBX's custom normals, an
    Armature modifier; the hair with the FBX's normals too."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    material = x11.append_ake(["face_01"])[0]
    material.name = "M_actor_stand_face_01.001"
    face, hair = tilted(triangles(FACE, 3, material), OURS), tilted(triangles(HAIR, 1, material), OURS)
    for obj in (face, hair):
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
    return rig, face, hair


def normals(obj):
    return [tuple(n.vector) for n in obj.data.corner_normals]


def apart(a, b):
    """The largest angle in degrees between two lists of corner normals."""
    if len(a) != len(b):
        return 180.0
    worst = 0.0
    for u, v in zip(a, b):
        dot = sum(x * y for x, y in zip(u, v)) / (math.sqrt(sum(x * x for x in u)) * math.sqrt(sum(y * y for y in v)))
        worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, dot)))))
    return worst


def unit(vector):
    length = math.sqrt(sum(x * x for x in vector))
    return tuple(x / length for x in vector)


def switch(scene, rig, key):
    scene.ky_shader_endfield = key
    return shader_choice.switch(bpy.context, rig)


def counts():
    return len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.libraries)


def main():
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    build(tt_file)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene

    found = (notables_shader._read_scene(str(tt_file)).get("normals") or {}).get(FACE) or {}
    check("X-32 reading the file: the face's mesh, with custom normals", found.get("custom") is True
          and found.get("mesh") == FACE, found)

    rig, face, hair = character()
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    notables_shader.remember_file(str(tt_file))
    before, hair_before = normals(face), normals(hair)
    message = switch(scene, rig, "NOTABLES")
    want = [unit(FILE_TILT)] * len(face.data.loops)
    check("X-32 Apply: the face takes the file's normals, the eye shadow's corners too",
          apart(normals(face), want) < 1.0, (round(apart(normals(face), want), 3), normals(face)[:3]))
    check("X-32 Apply says so", "the file's face normals on 1 mesh" in message, message)
    check("X-32 the hair's mesh keeps its normals (X-29 works by modifier)", apart(normals(hair), hair_before) < 0.01,
          apart(normals(hair), hair_before))
    applied = counts()
    check("X-32 nothing of the file stays behind (no object, mesh or library)",
          not any(Path(bpy.path.abspath(lib.filepath)).name == tt_file.name for lib in bpy.data.libraries)
          and applied[:2] == (3, 2) and not any(m.name.startswith(FACE) and m != face.data for m in bpy.data.meshes),
          ([m.name for m in bpy.data.meshes], [lib.filepath for lib in bpy.data.libraries]))
    check("X-32 the face remembers its own normals", notables_face_normals.STATE in face.data
          and face.data.attributes.get(notables_face_normals.SAVED) is not None, list(face.data.keys()))

    message = switch(scene, rig, "BUILT_IN")
    check("X-32 back to AKE: the face's own normals, nothing left", apart(normals(face), before) < 0.1
          and face.data.has_custom_normals and notables_face_normals.STATE not in face.data
          and face.data.attributes.get(notables_face_normals.SAVED) is None,
          (round(apart(normals(face), before), 3), message))

    for key in ("NOTABLES", "BUILT_IN", "NOTABLES"):
        message = switch(scene, rig, key)
    check("X-32 Apply again: the file's normals, the same counts", apart(normals(face), want) < 1.0
          and counts() == applied and "the file's face normals on 1 mesh" in message, (counts(), applied, message))
    switch(scene, rig, "NOTABLES")
    switch(scene, rig, "BUILT_IN")
    check("X-32 Apply while applied, then back: the face's own normals", apart(normals(face), before) < 0.1,
          round(apart(normals(face), before), 3))

    face.data.attributes.remove(face.data.attributes["custom_normal"])
    plain = normals(face)
    switch(scene, rig, "NOTABLES")
    check("X-32 a face without custom normals takes the file's too", apart(normals(face), want) < 1.0,
          round(apart(normals(face), want), 3))
    switch(scene, rig, "BUILT_IN")
    check("X-32 and back to none", not face.data.has_custom_normals and apart(normals(face), plain) < 0.01,
          face.data.has_custom_normals)

    for vertex in face.data.vertices:
        vertex.co.z += 0.05     # 5 cm off the file's face
    face.data.update()
    moved = normals(face)
    message = switch(scene, rig, "NOTABLES")
    check("X-32 a face not in line with the file's keeps its normals and is named", apart(normals(face), moved) < 0.01
          and "not in line with the file's" in message and FACE in message, message)
    switch(scene, rig, "BUILT_IN")
    for vertex in face.data.vertices:
        vertex.co.z -= 0.05
    face.data.update()

    found = notables_shader._read_scene(str(tt_file))
    bpy.context.view_layer.objects.active = face
    bpy.ops.object.mode_set(mode="EDIT")
    facts = notables_face_normals.apply(scene, rig, str(tt_file), found)
    bpy.ops.object.mode_set(mode="OBJECT")
    check("X-32 a face in Edit Mode keeps its normals and is named", facts.get("editing") == [FACE]
          and not facts.get("set") and notables_face_normals.STATE not in face.data
          and apart(normals(face), moved) < 0.01, facts)
    facts = notables_face_normals.apply(scene, rig, str(tt_file), found)
    bpy.ops.object.mode_set(mode="EDIT")
    lost = notables_face_normals.remove(scene, rig)
    bpy.ops.object.mode_set(mode="OBJECT")
    kept = notables_face_normals.STATE in face.data
    lost_after = notables_face_normals.remove(scene, rig)
    check("X-32 back to AKE in Edit Mode: named, and the next back to AKE restores", facts.get("set") == 1
          and lost == [FACE + ": its normals (in Edit Mode)"] and kept and not lost_after
          and apart(normals(face), moved) < 0.1, (facts, lost, kept, lost_after))

    twin = bpy.data.objects.new("Twin face", face.data)    # another object wearing the same mesh (Alt+D)
    scene.collection.objects.link(twin)
    message = switch(scene, rig, "NOTABLES")
    check("X-32 a face mesh other objects wear too keeps its normals and is named", apart(normals(face), moved) < 0.1
          and "its mesh is shared with other objects" in message and notables_face_normals.STATE not in face.data,
          message)
    switch(scene, rig, "BUILT_IN")
    bpy.data.objects.remove(twin)

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
