# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-24: NoTables gives the eye shadow the file's render method (Kyoushvi, 7 Dec 2026: "lanjut" after X-23).

Measured against Tangtang's file in Goo Engine: M_eyeshadow_common_03 has the same nodes in the file and in the FBX
setup, but the file renders it Dithered and the setup Blended (upstream's AKE defaults), which darkens the top of the
eye: eyes 9.99 -> 5.78 with the file's method. Spec: docs/kyoushvi/specs/X-24.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_24_notables_eyeshadow_blender.py
"""
import importlib.util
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


def plain(name, method):
    """A material without AKE's group, as the eye and hair shadows are."""
    material = bpy.data.materials.new(name)
    material.surface_render_method = method
    return material


def triangle(name, materials):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(i, 0, 0) for i in range(len(materials) + 2)], [],
                     [(i, i + 1, i + 2) for i in range(len(materials))])
    for index, material in enumerate(materials):
        mesh.materials.append(material)
        mesh.polygons[index].material_index = index
    return bpy.data.objects.new(name, mesh)


def stand_in_with_shadows(path):
    """X-11's stand-in file plus the file's shared shadow materials, both Dithered."""
    x11.stand_in_file(path)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.materials = list(source.materials)
        target.node_groups = list(source.node_groups)
    added = [plain("M_eyeshadow_common_03", "DITHERED"), plain("M_hairshadow_common_01", "DITHERED")]
    for datablock in list(target.materials) + list(target.node_groups) + added:
        datablock.use_fake_user = True
    staged = path.with_name("staged.blend")   # the appended data still names `path` as a library
    bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True)
    os.replace(staged, path)
    for material in list(target.materials) + added:
        bpy.data.materials.remove(material)
    for group in list(bpy.data.node_groups):
        if group.users == 0:
            bpy.data.node_groups.remove(group)
    for image in list(bpy.data.images):
        if image.users == 0:
            bpy.data.images.remove(image)


def fbx_character():
    """A character as the FBX setup makes it: the eye shadows Blended (upstream's AKE defaults), the hair shadow
    Dithered, one eye shadow numbered as the file's, one of the same family with another number."""
    rig = bpy.data.objects.new("Stand", bpy.data.armatures.new("Stand"))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    hair = x11.append_ake(["hair_01"])[0]
    hair.name = "M_actor_stand_hair_01.001"
    shadows = {"eye": plain("M_eyeshadow_common_03.001", "BLENDED"),
               "family": plain("M_eyeshadow_common_01.001", "BLENDED"),
               "hair": plain("M_hairshadow_common_01.001", "DITHERED")}
    meshes = {"face": triangle("S_actor_stand_face_01_lod0", [hair, shadows["eye"]]),
              "eyeshadow": triangle("S_actor_stand_eyeshadow_01_lod0", [shadows["family"]]),
              "hairshadow": triangle("S_actor_stand_hairshadow_01_lod0", [shadows["hair"]])}
    for obj in meshes.values():
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        bpy.context.scene.collection.objects.link(obj)
    return rig, meshes, shadows


def slots(meshes):
    return {part: [s.material.name if s.material else None for s in obj.material_slots]
            for part, obj in meshes.items()}


def main():
    shader_choice.register()
    ake.register_ake_properties()
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    stand_in_with_shadows(tt_file)
    rig, meshes, shadows = fbx_character()
    before = slots(meshes)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)

    notables_shader.remember_file(str(tt_file))
    for attempt in ("", " again"):
        scene.ky_shader_endfield = "NOTABLES"
        message = shader_choice.switch(bpy.context, rig)
        check("X-24 Apply%s switches to NoTables" % attempt, rig.get(shader_choice.APPLIED) == "NOTABLES", message)
        eye = meshes["face"].material_slots[1].material
        check("X-24 Apply%s gives the eye shadow a NoTables copy" % attempt,
              eye is not None and eye.name == "NT M_eyeshadow_common_03.001", eye.name if eye else None)
        check("X-24 ... rendered as the file renders it (Dithered)",
              eye is not None and eye.surface_render_method == "DITHERED", eye.surface_render_method if eye else None)
        family = meshes["eyeshadow"].material_slots[0].material
        check("X-24 an eye shadow of the same family with another number gets the file's method too",
              family is not None and family.name == "NT M_eyeshadow_common_01.001"
              and family.surface_render_method == "DITHERED",
              (family.name, family.surface_render_method) if family else None)
        hair = meshes["hairshadow"].material_slots[0].material
        check("X-24 the hair shadow, already as the file renders it, keeps its own material",
              hair == shadows["hair"], hair.name if hair else None)
        check("X-24 the eye shadows' own materials stay Blended (AKE's) and are kept with the file (B-46)",
              all(shadows[k].surface_render_method == "BLENDED" and shadows[k].use_fake_user
                  and shadows[k].get(shader_choice._KEPT) for k in ("eye", "family")),
              [(shadows[k].surface_render_method, shadows[k].use_fake_user) for k in ("eye", "family")])
        check("X-24 the hair shadow gets no fake user", not shadows["hair"].use_fake_user)

        scene.ky_shader_endfield = "BUILT_IN"
        message = shader_choice.switch(bpy.context, rig)
        after = slots(meshes)
        check("X-24 back to AKE%s gives every slot its own material again" % attempt, after == before, (after, before))
        copies = [m.name for m in bpy.data.materials if m.name.startswith("NT M_") and "shadow" in m.name]
        check("X-24 back to AKE%s removes the shadow copies" % attempt, not copies, copies)
        check("X-24 back to AKE%s takes the fake users back" % attempt,
              not any(s.use_fake_user or s.get(shader_choice._KEPT) for s in shadows.values()),
              [(s.name, s.use_fake_user) for s in shadows.values()])

    ake.unregister_ake_properties()
    shader_choice.unregister()
    finish()


main()
