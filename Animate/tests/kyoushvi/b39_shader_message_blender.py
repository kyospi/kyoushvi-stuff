# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-39: the Character card kept an old "Shader switch failed ..." line after Apply Shader worked (Kyoushvi 4 Dec
2026: NoTables chosen, card still showing the XIYAG "Face__面: mesh..." error of an earlier session, saved in the
file). Apply Shader now writes its result to the card message, success or failure.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b39_shader_message_blender.py
"""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from setup_wizard.kyoushvi import shader_choice  # noqa: E402

OLD = ("Shader switch failed, built-in shader kept: RuntimeError: Error: Face__面: mesh positions/topology order "
       "differ from the final package's reference mesh")
FAILED = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def main():
    shader_choice.register()
    scene = bpy.context.scene
    rig = bpy.data.objects.new("b39 rig", bpy.data.armatures.new("b39 rig"))
    scene.collection.objects.link(rig)
    real = shader_choice.switch, shader_choice.pm.find_characters, shader_choice.pm.current_rig
    shader_choice.pm.find_characters = lambda _scene: [rig]
    shader_choice.pm.current_rig = lambda _context: rig
    try:
        scene.ky_shader_message = OLD
        shader_choice.switch = lambda context, rig: "Shader: NoTables, 15 materials"
        bpy.ops.kyoushvi.switch_shader()
        check("B-39 a working Apply replaces the old failure on the card",
              scene.ky_shader_message == "Shader: NoTables, 15 materials", scene.ky_shader_message)
        check("B-39 the card shows no error line after it",
              not any(icon == "ERROR" for icon, _text in shader_choice.card_lines(scene, rig)),
              shader_choice.card_lines(scene, rig))

        def broken(context, rig):
            raise RuntimeError("Error: Face__面: mesh positions/topology order differ")
        shader_choice.switch = broken
        try:
            bpy.ops.kyoushvi.switch_shader()
        except RuntimeError as error:      # in the background an ERROR report comes back as an exception
            print("expected:", error)
        check("B-39 a failed Apply shows its own error on the card",
              scene.ky_shader_message.startswith("Shader switch failed") and "Face__" in scene.ky_shader_message,
              scene.ky_shader_message)
        check("B-39 ... and the card shows it as an error line",
              any(icon == "ERROR" for icon, _text in shader_choice.card_lines(scene, rig)))
    finally:
        shader_choice.switch, shader_choice.pm.find_characters, shader_choice.pm.current_rig = real
        shader_choice.unregister()
    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
