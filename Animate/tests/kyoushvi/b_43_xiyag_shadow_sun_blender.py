# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-43: a XIYAG character next to a NoTables character with Cast shadows on looked washed out (Kyoushvi 5 Dec
2026, screenshot: "sekarang kalau pakai XIYAG dan ada 2 karakter jadi begini").

XIYAG's Character Material Bridge packs every visible lamp into its light table, light linking or not, so X-15's
shadow Sun (energy 10, light-linked to the NoTables character only) lit the XIYAG character too. cast_shadow leaves
its Suns out of the bridge's lamp list (lighting._visible_lights).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b_43_xiyag_shadow_sun_blender.py
"""
import os
import sys
import types
from pathlib import Path

import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from setup_wizard.kyoushvi import cast_shadow, xiyag_light  # noqa: E402

FAILED = []
ADDONS = Path(os.environ.get("APPDATA", "")) / "Blender Foundation" / "Blender" / "5.2" / "scripts" / "addons"


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  (%s)" % (detail,)))
    if not ok:
        FAILED.append(name)


def build(scene):
    """A NoTables character's shadow Sun and the XIYAG Sun, both from one Light empty. Returns (shadow, xiyag)."""
    mesh = bpy.data.objects.new("b43 body", bpy.data.meshes.new("b43 body"))
    scene.collection.objects.link(mesh)
    light = bpy.data.objects.new("Light", None)
    lc, lf = bpy.data.objects.new("LC", None), bpy.data.objects.new("LF", None)
    for obj in (light, lc, lf):
        scene.collection.objects.link(obj)
    lc.parent = lf.parent = light
    lc.location, lf.location = (0.0, -2.0, 3.0), (0.0, 0.0, 1.0)
    shadow = cast_shadow.attach_to(scene, "b43 rig", lc, lf, [mesh])
    data = bpy.data.lights.new(xiyag_light.SUN_NAME, "SUN")
    xiyag = bpy.data.objects.new(xiyag_light.SUN_NAME, data)
    xiyag[xiyag_light.FLAG] = True
    scene.collection.objects.link(xiyag)
    return shadow, xiyag


def fake_bridge(name):
    """A bridge whose sync reads its lamp list through the module global, as the real lighting.sync_scene does."""
    package = types.ModuleType(name)
    lighting = types.ModuleType(name + ".lighting")

    def _visible_lights(scene, depsgraph, for_render, candidates=None):
        return sorted([o for o in scene.objects if o.type == "LIGHT"], key=lambda o: o.name)

    def sync_scene(scene):
        return lighting._visible_lights(scene, None, False)
    lighting._visible_lights = _visible_lights
    lighting.sync_scene = sync_scene
    package.lighting = lighting
    sys.modules[name], sys.modules[name + ".lighting"] = package, lighting
    return lighting


def real_bridge():
    """The installed bridge's lighting module, or None."""
    if not (ADDONS / cast_shadow.BRIDGES[0] / "lighting.py").is_file():
        return None
    sys.path.insert(0, str(ADDONS))
    try:
        import importlib
        return importlib.import_module(cast_shadow.BRIDGES[0] + ".lighting")
    except ImportError as error:
        print("SKIP B-43 real bridge: import failed (%s)" % error)
        return None


def main():
    scene = bpy.context.scene
    shadow, xiyag = build(scene)

    real = real_bridge()
    if real is None:
        print("SKIP B-43 real bridge: %s is not installed" % cast_shadow.BRIDGES[0])
    else:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        before = real._visible_lights(scene, depsgraph, False)
        check("B-43 sanity: the installed bridge counts the shadow Sun as a lamp", shadow in before,
              [o.name for o in before])
        cast_shadow.hide_from_bridge()
        for for_render in (False, True):
            after = real._visible_lights(scene, depsgraph, for_render)
            check("B-43 installed bridge (%s): the shadow Sun is left out, the XIYAG Sun stays"
                  % ("render" if for_render else "viewport"), shadow not in after and xiyag in after,
                  [o.name for o in after])
        cast_shadow.show_to_bridge()
        check("B-43 show_to_bridge restores the installed bridge's lamp list",
              shadow in real._visible_lights(scene, depsgraph, False))
        for name in [n for n in list(sys.modules) if n.startswith(cast_shadow.BRIDGES[0])]:
            del sys.modules[name]

    lighting = fake_bridge(cast_shadow.BRIDGES[1])
    original = lighting._visible_lights
    check("B-43 sanity: before, the bridge's light table gets the shadow Sun", shadow in lighting.sync_scene(scene))
    missed = cast_shadow.hide_from_bridge()
    lamps = lighting.sync_scene(scene)
    check("B-43 the bridge's light table leaves the shadow Sun out", shadow not in lamps, [o.name for o in lamps])
    check("B-43 the XIYAG Sun stays in the bridge's light table", xiyag in lamps, [o.name for o in lamps])
    check("B-43 nothing missed with a known bridge", missed == [], missed)
    wrapped = lighting._visible_lights
    cast_shadow.hide_from_bridge()
    check("B-43 a second hide does not wrap twice", lighting._visible_lights is wrapped)

    cast_shadow.show_to_bridge()
    check("B-43 show_to_bridge restores the lamp list", lighting._visible_lights is original)
    cast_shadow.register_props()
    check("B-43 register hides the shadow Sun from a loaded bridge",
          shadow not in lighting.sync_scene(scene))
    check("B-43 register adds the load handler", cast_shadow._on_load_post in bpy.app.handlers.load_post)
    cast_shadow.show_to_bridge()
    cast_shadow._on_load_post()
    check("B-43 opening a file with a shadow Sun hides it from the bridge", shadow not in lighting.sync_scene(scene))
    cast_shadow.unregister_props()
    check("B-43 unregister removes the handler and restores the lamp list",
          cast_shadow._on_load_post not in bpy.app.handlers.load_post and lighting._visible_lights is original)

    cast_shadow.show_to_bridge()
    cast_shadow.detach_from(scene, "b43 rig", [])
    cast_shadow.attach_to(scene, "b43 rig", bpy.data.objects["LC"], bpy.data.objects["LF"],
                          [bpy.data.objects["b43 body"]])
    check("B-43 adding a shadow Sun hides it from a loaded bridge",
          not any(o.get(cast_shadow.FLAG) for o in lighting.sync_scene(scene)))

    del lighting._visible_lights
    check("B-43 a bridge without a lamp list is reported", cast_shadow.hide_from_bridge() == [cast_shadow.BRIDGES[1]])

    print("RESULT %d failed" % len(FAILED))
    if FAILED:
        sys.exit(1)


main()
