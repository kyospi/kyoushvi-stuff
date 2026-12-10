# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16: give an Animate result file a shader through Animate (this checkout), as the Apply button does, then save a
copy for the Goo match renders. Runs inside Blender 5.2:

    blender --background --factory-startup <Name_result.blend> --python apply_shader.py -- <shader> <out.blend>

<shader> is NOTABLES or XIYAG (the Endfield choice). The result file itself is never overwritten.
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))


def main(argv):
    shader, out = argv[argv.index("--") + 1:][:2]
    if os.path.abspath(out) == os.path.abspath(bpy.data.filepath):
        raise SystemExit("apply_shader: write the copy somewhere else, not over the result file")
    sys.path.insert(0, REPO)
    import setup_wizard
    if not os.path.abspath(setup_wizard.__file__).startswith(os.path.abspath(REPO)):
        raise SystemExit("apply_shader: setup_wizard came from %s, not this checkout" % setup_wizard.__file__)
    setup_wizard.register()
    from setup_wizard.kyoushvi import shader_choice
    scene = bpy.context.scene
    rig = next((o for o in scene.objects if o.type == "ARMATURE" and o.get("gacha_game")), None)
    if rig is None:
        raise SystemExit("apply_shader: no Animate rig in this file")
    scene.ky_shader_endfield = shader
    message = shader_choice.switch(bpy.context, rig)
    print("APPLIED", rig.name, message, flush=True)
    bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
    print("SAVED", out, flush=True)


if __name__ == "__main__":
    main(sys.argv)
