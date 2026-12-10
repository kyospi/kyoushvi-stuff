# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-46: the original materials a shader copy replaces are saved with the file (found by Claude, 6 Dec 2026).

After Apply NoTables (or Jonn) the character's own AKE / WuWa materials had no user left, so saving dropped them; back
to the built-in shader after reopening the file emptied the slots and the next Apply made 0 materials. Kyoushvi:
"Perbaiki B-46". Spec: docs/kyoushvi/specs/B-46.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b46_keep_originals_blender.py
"""
import importlib.util
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_11_notables_shader", HERE / "x_11_notables_shader_blender.py")
x11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x11)     # sets ANIMATE_CONFIG_DIR and the work folder; runs no X-11 checks of its own
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import notables_shader, shader_choice  # noqa: E402

KEPT = "ky_shader_kept"


def reopen(name):
    path = str(x11.WORK / name)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    return bpy.context.scene


def slot_names(rig_name):
    rig = bpy.data.objects[rig_name]
    return {obj.name: [s.material.name if s.material else None for s in obj.material_slots]
            for obj in sorted(shader_choice.pm.character_meshes(bpy.context.scene, [rig]), key=lambda o: o.name)}


def switch(scene, rig_name, choice):
    rig = bpy.data.objects[rig_name]
    bpy.context.view_layer.objects.active = rig
    scene.ky_shader_endfield = choice
    return shader_choice.switch(bpy.context, rig)


def jonn_character(scene):
    """A WuWa character with one plain material per part, and Jonn's template made in memory (no Jonn file here)."""
    rig = bpy.data.objects.new("Jiyan", bpy.data.armatures.new("Jiyan"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUWA"
    for part in ("Body", "Hair"):
        material = bpy.data.materials.new("WW - Jiyan_%s" % part)
        if material.node_tree is None:
            material.use_nodes = True
        obj = bpy.data.objects.new("Jiyan " + part, bpy.data.meshes.new("Jiyan " + part))
        obj.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        obj.data.materials.append(material)
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        scene.collection.objects.link(obj)
    template = bpy.data.materials.new("GW Template - Main")
    if template.node_tree is None:
        template.use_nodes = True
    template.use_fake_user = True
    templates = {kind: None for kind in ("Main", "Hair", "Bangs", "Face", "Eye", "ResonatorStar")}
    templates["Main"] = template
    objects = {name: bpy.data.objects.new("GW " + name, None) for name in shader_choice._JONN_OBJECTS}
    collection = bpy.data.collections.new(shader_choice._JONN_COLLECTION)
    for obj in objects.values():
        collection.objects.link(obj)
    shader_choice._jonn_templates = lambda _path: (templates, objects)
    shader_choice._gustling_kind = lambda _material: "Main"
    bpy.context.view_layer.update()     # the rig's pose (apply_jonn looks for the head bone)
    return rig


def main():
    shader_choice.register()
    scene = bpy.context.scene
    tt_file = x11.WORK / "assets" / "ENDFIELD" / "SHADER" / "Tangtang TO DISTRIBUTE.blend"
    x11.stand_in_file(tt_file)
    notables_shader.remember_file(str(tt_file))
    rig, meshes = x11.character()
    before = slot_names("Kilo")
    own = meshes["Brow"].material_slots[0].material.name
    bpy.data.materials[own].use_fake_user = True      # the user's own fake user: Animate must leave it as it is

    # ------------------------------------------------ NoTables: Apply, save, reopen, back to AKE
    message = switch(scene, "Kilo", "NOTABLES")
    check("B-46 Apply switches to NoTables", rig.get(shader_choice.APPLIED) == "NOTABLES", message)
    copies = [s.material for o in meshes.values() for s in o.material_slots]
    check("B-46 the NoTables copies have no fake user and no keep tag",
          not any(m.use_fake_user or KEPT in m for m in copies),
          [m.name for m in copies if m.use_fake_user or KEPT in m])
    scene = reopen("b46_notables.blend")
    lost = [name for names in before.values() for name in names if bpy.data.materials.get(name) is None]
    check("B-46 the AKE materials are saved with the file under NoTables", not lost, lost)
    message = switch(scene, "Kilo", "BUILT_IN")
    check("B-46 back to AKE after reopening gives every slot its AKE material", slot_names("Kilo") == before,
          (slot_names("Kilo"), message))
    originals = [bpy.data.materials.get(name) for names in before.values() for name in names]
    given = [m.name for m in originals if m is not None and m.name != own and (m.use_fake_user or KEPT in m)]
    check("B-46 back to AKE takes Animate's fake users back", not given, given)
    brow = bpy.data.materials.get(own)
    check("B-46 back to AKE leaves the user's own fake user",
          brow is not None and brow.use_fake_user and KEPT not in brow)
    message = switch(scene, "Kilo", "NOTABLES")
    made = [n for names in slot_names("Kilo").values() for n in names if n and n.startswith(notables_shader.PREFIX)]
    check("B-46 Apply NoTables again after reopening makes the copies", len(made) == len(before), (made, message))

    # ------------------------------------------------ Jonn: Apply, save, reopen, back to Gustling Waters
    scene = bpy.context.scene
    jiyan = jonn_character(scene)
    jonn_before = slot_names("Jiyan")
    facts = shader_choice.apply_jonn(scene, jiyan, "")
    check("B-46 Jonn's apply makes its copies", facts["materials"] == 2, facts)
    scene = reopen("b46_jonn.blend")
    lost = [name for names in jonn_before.values() for name in names if bpy.data.materials.get(name) is None]
    check("B-46 the WuWa materials are saved with the file under Jonn", not lost, lost)
    shader_choice.remove_jonn(scene, bpy.data.objects["Jiyan"])
    check("B-46 back from Jonn after reopening gives every slot its WuWa material",
          slot_names("Jiyan") == jonn_before, slot_names("Jiyan"))
    given = [n for names in jonn_before.values() for n in names
             if bpy.data.materials[n].use_fake_user or KEPT in bpy.data.materials[n]]
    check("B-46 back from Jonn takes Animate's fake users back", not given, given)

    # ------------------------------------------------ a file saved before the fix: the originals are gone
    for material in [m for m in bpy.data.materials if KEPT in m]:
        material.use_fake_user = False
        del material[KEPT]
    scene = reopen("b46_old.blend")
    message = switch(scene, "Kilo", "BUILT_IN")
    empty = [obj for obj, names in slot_names("Kilo").items() if None in names]
    check("B-46 back to AKE in an older file never empties a slot", not empty, empty)
    check("B-46 back to AKE in an older file says the AKE materials were not saved",
          "could not go back" in message, message)


main()
finish()
