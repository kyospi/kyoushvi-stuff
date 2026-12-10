# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-26: XIYAG's file on a game (FBX) Endfield character, closer to Goo (file by 新杨XIYAG).

B-48: the AKE sync kept one Eyes Brightness baseline per material, so the second irisBase node of XIYAG's iris (1.5)
got the first's (5.5); Default colours the same. Hair: in Goo the file's hair casts no shadow on the face, so a mesh
wearing the file's hair gets no shadow proxy for the Cast Sun. Measured on Fluorite (8 Dec 2026, character difference
against Goo): 4.47 to 4.19, eyes 20.2 to 6.8, face 4.4 to 1.4. Spec: docs/kyoushvi/specs/X-26.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_26_xiyag_hair_cast_blender.py
"""
import importlib.util
import os
import shutil
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("x_25_xiyag_file", HERE / "x_25_xiyag_file_blender.py")
x25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x25)     # its main() runs only when run itself; it sets up x11's work folder and Downloads
x11 = x25.x11
check, finish = x11.check, x11.finish

from setup_wizard.kyoushvi import cast_shadow, shader_choice, xiyag_file  # noqa: E402
from setup_wizard.ui import ake_ui_setup_wizard_menu as ake  # noqa: E402

EYES, HIGHLIGHT = "Eyes brightness", "Eyes HightLight brightness"
CLOSE = 1e-4
LONG = "虹膜高光亮度节点副本二号测试名称长度检查"   # 57 bytes: "<key>:<name>" would pass Blender's 63 byte limit
NO_PROXY = getattr(cast_shadow, "NO_PROXY_KEY", "ky_cast_no_proxy")


def twin(material, values):
    """A second node of the material's AKE group (XIYAG's iris has two irisBase nodes); `values` {input: (first,
    second)} go to the two nodes."""
    first = x11.main_group(material)
    second = material.node_tree.nodes.new("ShaderNodeGroup")
    second.node_tree = first.node_tree
    second.name = "x26 second"
    for name, (a, b) in values.items():
        first.inputs[name].default_value = a
        second.inputs[name].default_value = b
    return first, second


def value(node, name):
    socket = node.inputs[name].default_value
    return round(float(socket), 4) if isinstance(socket, float) else tuple(round(v, 4) for v in socket)


def sync(scene):
    ake.sync_ake_shader_properties(scene, bpy.context)


def eyes_and_colours():
    scene = bpy.context.scene
    scene.ake_light_mode = "0"                   # Default: the colours are each material's own
    iris = x11.append_ake(["iris_01"])[0]
    has_highlight = HIGHLIGHT in x11.main_group(iris).inputs
    values = {EYES: (5.5, 1.5)}
    if has_highlight:
        values[HIGHLIGHT] = (3.0, 1.0)
    first, second = twin(iris, values)
    second.name = LONG
    scene.ake_eyes_brightness = 2.0
    sync(scene)
    sync(scene)
    sync(scene)                                  # the frame change handler syncs again and again
    check("B-48 Eyes Brightness multiplies each irisBase node's own value (5.5 and 1.5 -> 11 and 3)",
          (value(first, EYES), value(second, EYES)) == (11.0, 3.0), (value(first, EYES), value(second, EYES)))
    if has_highlight:
        check("B-48 the highlight too (3 and 1 -> 6 and 2)", (value(first, HIGHLIGHT), value(second, HIGHLIGHT)) ==
              (6.0, 2.0), (value(first, HIGHLIGHT), value(second, HIGHLIGHT)))
    scene.ake_eyes_brightness = 1.0
    sync(scene)
    check("B-48 back to 1 gives each node its own value back", (value(first, EYES), value(second, EYES)) == (5.5, 1.5),
          (value(first, EYES), value(second, EYES)))
    check("B-48 the first node keeps the material key (the slider reads it, files saved before have it)",
          abs(float(iris["ake_eye_base"]) - 5.5) < CLOSE, dict(iris))

    cloth = x11.append_ake(["cloth_01"])[0]
    red, blue = (0.8, 0.1, 0.1, 1.0), (0.1, 0.2, 0.9, 1.0)
    one, two = twin(cloth, {"BaseColor": (red, blue)})
    sync(scene)
    sync(scene)
    check("B-48 Default keeps each AKE node's own Base Color", (value(one, "BaseColor"), value(two, "BaseColor")) ==
          (tuple(round(v, 4) for v in red), tuple(round(v, 4) for v in blue)),
          (value(one, "BaseColor"), value(two, "BaseColor")))

    from setup_wizard.kyoushvi import ake_bases
    ake_bases.forget(iris, ("ake_eye_base", "ake_eye_hl_base"))
    check("B-48 forgetting the baselines (texture import) drops the per node ones too",
          not [k for k in iris.keys() if k.startswith("ake_eye")], list(iris.keys()))
    from setup_wizard.texture_import_setup import material_default_value_setters as setters
    check("B-48 the texture import forgets through ake_bases", setters.forget_ake_bases is ake_bases.forget)
    for material in (iris, cloth):
        bpy.data.materials.remove(material)


def proxy_sources(key):
    return {cast_shadow.proxy_source(p) for p in cast_shadow.members(bpy.data.objects, key, cast_shadow.PROXY)}


def hair():
    staged = x11.WORK / "staged" / "萤石_stand.blend"
    x25.build_file(staged)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shader_choice.register()
    ake.register_ake_properties()
    bpy.types.Scene.ky_shot_format = bpy.props.StringProperty(default="9:16")   # shorts_ready's, for the world
    scene = bpy.context.scene
    eyes_and_colours()

    cloth = x25.own_material("cloth_01", "M_actor_flu_cloth_01", "T_actor_flu_cloth_01_D.png")
    hair_material = x25.own_material("hair_01", "M_actor_flu_hair_01", "T_actor_flu_hair_02_D.png")
    face = x25.own_material("face_01", "M_actor_flu_face_01", "T_actor_flu_face_01_D.png")
    rig, meshes = x25.character("Flu", {"S_actor_flu_cloth_01_lod0_20": [cloth],
                                        "S_actor_flu_hair_01_lod0": [hair_material],
                                        "S_actor_flu_face_01_lod0": [face]}, light=True)
    coat, hair_mesh = meshes["S_actor_flu_cloth_01_lod0_20"], meshes["S_actor_flu_hair_01_lod0"]
    face_mesh = meshes["S_actor_flu_face_01_lod0"]
    downloads = Path(os.path.expanduser("~")) / "Downloads" / "萤石_stand"
    downloads.mkdir(parents=True, exist_ok=True)
    shutil.copy(staged, downloads / "萤石_stand.blend")
    xiyag_file.clear_caches()

    x25.switch(scene, rig, "XIYAG")
    copy = hair_mesh.material_slots[0].material
    check("X-26 the hair wears the file's hair", xiyag_file.owns(copy), copy.name)
    key = rig.get(cast_shadow.RIG_KEY, rig.name)
    sources = proxy_sources(key)
    check("X-26 the file's hair is marked: no shadow proxy", hair_mesh.get(NO_PROXY), dict(hair_mesh))
    check("X-26 the hair has no shadow proxy (Goo: the file's hair casts no shadow on the face)",
          hair_mesh not in sources, sorted(s.name for s in sources if s))
    check("X-26 the face and the coat keep theirs (the face's chin on the neck)",
          face_mesh in sources and coat in sources and NO_PROXY not in coat and NO_PROXY not in face_mesh,
          sorted(s.name for s in sources if s))
    check("X-26 the hair still receives the shadows (and its own mesh shadows the specular)",
          hair_mesh.get(cast_shadow.MESH_FLAG) and hair_mesh.visible_shadow)
    cast_shadow.sync(scene, rig)
    check("X-26 a second sync adds no proxy for the hair", hair_mesh not in proxy_sources(key))

    x25.switch(scene, rig, "BUILT_IN")
    check("X-26 back to AKE: the hair is no longer marked", NO_PROXY not in hair_mesh, dict(hair_mesh))
    hair_mesh[NO_PROXY] = 1
    cast_shadow.attach_to(scene, "x26", None, None, [hair_mesh, face_mesh])
    check("X-26 cast_shadow leaves out any mesh marked (and keeps the rest)",
          proxy_sources("x26") == {face_mesh}, sorted(s.name for s in proxy_sources("x26") if s))
    del hair_mesh[NO_PROXY]
    cast_shadow.attach_to(scene, "x26", None, None, [hair_mesh, face_mesh])
    check("X-26 unmarked again: its proxy comes back", proxy_sources("x26") == {face_mesh, hair_mesh},
          sorted(s.name for s in proxy_sources("x26") if s))
    marked = [hair_mesh]
    hair_mesh[NO_PROXY] = 1
    cast_shadow.attach_to(scene, "x26", None, None, [hair_mesh, face_mesh])
    check("X-26 marking a mesh removes the proxy it had", proxy_sources("x26") == {face_mesh}
          and not [o for o in bpy.data.objects if o.name.startswith(cast_shadow.PROXY_NAME)
                   and cast_shadow.proxy_source(o) in marked])
    finish()


hair()
