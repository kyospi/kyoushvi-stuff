# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-12 shader and Look correctness, on synthetic characters added through the real Set Up Character host code.

Spec: docs/kyoushvi/specs/S1-12.md. Findings: SETUP-02 (WuWa defaulted to Jonn), SETUP-V3 (a second WuWa character's
shader groups arrive as '.001' copies that Look and the shader switch never matched). Decision D-9.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_12_shader_look_blender.py

1. A fresh WuWa character: the card shows Gustling Waters and no info line; Jonn is labelled experimental and is never
   nudged with 'Press Apply'.
2. Two WuWa characters (the second one's groups are '.001'), then an Endfield one: Look Night changes the light of
   every one of them by the same amount, Eye Glow reaches both WuWa eyes, Reset Look puts all of it back, and a
   neutral Look adds no node to a character that arrives later.
3. Jonn on the second WuWa character converts its materials (its 'WW - Main.001' is recognised).
"""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import ROOT, RESULTS, WORK, check, enable, make_result, run_setup, tint_of  # noqa: E402


def jonn_stand_in(folder):
    """A file with Jonn's material, texture-node, node-group and object names (as r1_revision_blender.py makes)."""
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for kind in ("Main", "Hair", "Bangs", "Face", "Eye", "ResonatorStar"):
        material = bpy.data.materials.new("WW - %s" % kind)
        material.node_tree.nodes.new("ShaderNodeTexImage").name = "Base Color"
        made.append(material)
    for name in ("Head Controller", "Main Light"):
        made.append(bpy.data.objects.new(name, None))
    groups = []
    for name in ("[GW] Vectors", "[GW] Outlines"):
        group = bpy.data.node_groups.new(name, "GeometryNodeTree")
        group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        groups.append(group)
    path = folder / "JONN_WW_SHADER_1.4.blend"
    bpy.data.libraries.write(str(path), set(made + groups), fake_user=True)
    for block in made:
        (bpy.data.materials if isinstance(block, bpy.types.Material) else bpy.data.objects).remove(block)
    for group in groups:
        bpy.data.node_groups.remove(group)
    return path


def eye_strengths(scene):
    from setup_wizard.kyoushvi import look
    found = {}
    for material in look.eye_materials(scene):
        for node in material.node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and "Emission Strength" in node.inputs:
                found[material.name] = round(node.inputs["Emission Strength"].default_value, 4)
    return found


def main():
    enable()
    import setup_wizard
    check("S1-12 the add-on under test is this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
    assets = WORK / "3D Asset" / "WUWA"
    jonn = jonn_stand_in(assets / "SHADER")
    paths = {name: make_result(name, game, eye=game == "WUTHERING_WAVES") for name, game in
             (("India", "WUTHERING_WAVES"), ("Juliet", "WUTHERING_WAVES"), ("Kilo", "ARKNIGHTS_ENDFIELD"),
              ("Lima", "WUTHERING_WAVES"))}
    bpy.ops.wm.read_homefile(use_empty=True)
    enable()
    from setup_wizard.kyoushvi import look, shader_choice
    scene = bpy.context.scene
    (assets / "CHARACTER" / "India").mkdir(parents=True, exist_ok=True)
    scene.ky_character_path = str(assets / "CHARACTER" / "India")

    # ---- 1. a fresh WuWa card
    india = run_setup("India", "WUTHERING_WAVES", paths["India"])
    items = {item.identifier: item.name for item in bpy.types.Scene.bl_rna.properties["ky_shader_wuwa"].enum_items}
    check("S1-12 a fresh WuWa setup has Gustling Waters chosen",
          scene.ky_shader_wuwa == "BUILT_IN" and items[scene.ky_shader_wuwa] == "Gustling Waters", scene.ky_shader_wuwa)
    check("S1-12 ... the character still wears it", india.get(shader_choice.APPLIED, "BUILT_IN") == "BUILT_IN")
    check("S1-12 ... and the card shows no info line", shader_choice.card_lines(scene, india) == [],
          shader_choice.card_lines(scene, india))
    check("S1-12 Jonn is labelled experimental", "experimental" in items["JONN"].lower(), items["JONN"])
    check("S1-12 Jonn's file is found above the character", shader_choice.find_jonn(scene) == str(jonn),
          shader_choice.find_jonn(scene))
    scene.ky_shader_wuwa = "JONN"
    lines = shader_choice.card_lines(scene, india)
    check("S1-12 choosing Jonn gives a check-it note, not a 'Press Apply' nudge",
          lines and "experimental" in lines[0][1] and not any("Press Apply" in text for _icon, text in lines), lines)
    scene.ky_shader_wuwa = "BUILT_IN"

    # ---- 2. Look on two WuWa characters and an Endfield one
    juliet = run_setup("Juliet", "WUTHERING_WAVES", paths["Juliet"])
    kilo = run_setup("Kilo", "ARKNIGHTS_ENDFIELD", paths["Kilo"])
    groups = look.wuwa_light_groups(scene)
    check("S1-12 the second WuWa character has its own light group (a .001 copy)",
          len(groups) == 2 and len({look._base(g.name) for g in groups}) == 1, [g.name for g in groups])
    check("S1-12 before any Look change, no character has a tint", [tint_of(r) for r in (india, juliet, kilo)]
          == [None, None, None])
    scene.ky_look_preset = "NIGHT"
    tints = [tint_of(r) for r in (india, juliet, kilo)]
    check("S1-12 Look Night changes the light of both WuWa characters and the Endfield one alike",
          tints[0] is not None and tints[0] != (1.0, 1.0, 1.0) and tints.count(tints[0]) == 3, tints)
    colour, brightness = tuple(scene.ky_look_color), scene.ky_look_brightness
    expected = tuple(round(c * brightness, 4) for c in colour)
    check("S1-12 ... by the colour x brightness the panel shows", tints[0] == expected, (tints[0], expected))
    ambient = [round(g.nodes["KY Look Ambient Colour"].inputs[7].default_value[0], 4) for g in groups]
    check("S1-12 ... and both WuWa ambient lights follow the brightness", ambient == [round(brightness, 4)] * 2,
          ambient)
    scene.ky_look_eye_glow = 0.0
    strengths = eye_strengths(scene)
    check("S1-12 Eye Glow 0 turns off both WuWa eyes' own glow (WW - Eye and WW - Eye.001)",
          len(strengths) == 2 and set(strengths.values()) == {0.0}, strengths)
    bpy.ops.kyoushvi.reset_look()
    check("S1-12 Reset Look puts every character's light back",
          [tint_of(r) for r in (india, juliet, kilo)] == [(1.0, 1.0, 1.0)] * 3, [tint_of(r) for r in (india, juliet, kilo)])
    check("S1-12 ... and both eyes' glow", set(eye_strengths(scene).values()) == {2.0}, eye_strengths(scene))
    lima = run_setup("Lima", "WUTHERING_WAVES", paths["Lima"])
    newest = [g for g in look.wuwa_light_groups(scene) if g not in groups]
    check("S1-12 with the Look as set up, a character that arrives later gets no Look node",
          len(newest) == 1 and not any(n.name.startswith("KY Look") for n in newest[0].nodes) and tint_of(lima) is None,
          [g.name for g in newest])

    # ---- 3. Jonn on the second WuWa character
    from setup_wizard.kyoushvi import character
    character.pick(bpy.context, juliet)
    scene.ky_shader_wuwa = "JONN"
    result = bpy.ops.kyoushvi.switch_shader()
    body = bpy.data.objects["JulietBody"]
    names = [slot.material.name for slot in body.material_slots]
    base = next((n for n in body.material_slots[0].material.node_tree.nodes if n.name == "Base Color"), None)
    check("S1-12 Jonn converts the second WuWa character's materials (its WW - Main.001 is recognised)",
          result == {"FINISHED"} and names[0].startswith("GW ") and juliet.get(shader_choice.APPLIED) == "JONN", names)
    check("S1-12 ... keeping its own base colour texture",
          base is not None and base.image is not None and "T_Juliet_D" in base.image.name, base and base.image)
    scene.ky_shader_wuwa = "BUILT_IN"
    bpy.ops.kyoushvi.switch_shader()
    check("S1-12 switching back gives the second character its Gustling materials again",
          [slot.material.name for slot in body.material_slots] == ["M_Juliet_Body", "M_Juliet_Eye"],
          [slot.material.name for slot in body.material_slots])

    failed = [name for name, ok in RESULTS if not ok]
    print("S1-12 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    if failed:
        raise SystemExit("FAILED: %s" % ", ".join(failed))


main()
