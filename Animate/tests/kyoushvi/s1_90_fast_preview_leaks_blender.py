# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-90 Fast preview leaks, on a synthetic scene (no game assets).

Spec: docs/kyoushvi/specs/S1-90.md. Findings SETUP-13, PERF-09, RELIABILITY-10 (docs/kyoushvi/AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/s1_90_fast_preview_leaks_blender.py

What it proves, with renders and real preference values rather than constants from the code:
- with Limit Textures to 1K on, an F12 render (still and animation) matches the mode-off render pixel for
  pixel, while the same scene with the limit left on renders blurred (the test is sensitive);
- EEVEE ray tracing and shadows are off in the viewport and on for every render and every saved file;
- the user's own texture size is back after Full look, undo, file load, unregister and quitting, comes back
  where a scene still asks for the limit (redo, re-register, opening a file saved with it), and a session
  that left the limit in saved preferences is repaired at the next start;
- the snapshot finds renamed and duplicated meshes and renamed modifiers, a failure while switching on
  leaves nothing changed, linked meshes are left alone, and snapshots from older versions still restore.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
work = Path(tempfile.mkdtemp(prefix="s1_90_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))  # never the user's own config folder
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402

print("setup_wizard loaded from", setup_wizard.__file__, flush=True)
check("the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)
system = bpy.context.preferences.system
OWN = "CLAMP_OFF"
system.gl_texture_limit = OWN


def scene_now():
    return bpy.context.scene


def ours(handler_list):
    return [h for h in getattr(bpy.app.handlers, handler_list)
            if getattr(h, "__module__", "") == pm_ui.__name__]


# ---------------------------------------------------------------- scene
scene = scene_now()
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

SIZE = 2048
noise = bpy.data.images.new("Noise", SIZE, SIZE, alpha=False)
pixels = np.random.default_rng(90).random(SIZE * SIZE * 4, dtype=np.float32)
pixels[3::4] = 1.0
noise.pixels.foreach_set(pixels)
noise.pack()


def textured_material(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = noise
    texture.interpolation = "Closest"
    tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    tree.links.new(texture.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 1.0
    return material


def plane(name, corners, material=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for loop, co in zip(uv.data, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        loop.uv = co
    if material is not None:
        mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
face = plane("Face", [(-1, 0, 0), (1, 0, 0), (1, 0, 2), (-1, 0, 2)], textured_material("FaceMat"))
body = plane("Body", [(5, 0, 0), (6, 0, 0), (6, 0, 1), (5, 0, 1)], textured_material("BodyMat"))
for obj in (face, body):
    obj.modifiers.new("Armature", "ARMATURE").object = rig
body.modifiers.new("Outline", "SOLIDIFY")
body.modifiers.new("Smooth", "SUBSURF")

mirror_material = bpy.data.materials.new("Mirror")
mirror_material.use_nodes = True
mirror_shader = next(n for n in mirror_material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
mirror_shader.inputs["Metallic"].default_value = 1.0
mirror_shader.inputs["Roughness"].default_value = 0.0
plane("Floor", [(-4, -4, 0), (4, -4, 0), (4, 4, 0), (-4, 4, 0)], mirror_material)

close = bpy.data.objects.new("CamTexture", bpy.data.cameras.new("CamTexture"))
close.data.type = "ORTHO"
close.data.ortho_scale = 2.0 * 128 / SIZE  # 128 texels across 128 pixels: the 1K limit shows
close.location = (0.03, -3.0, 1.03)
close.rotation_euler = (1.5708, 0.0, 0.0)
wide = bpy.data.objects.new("CamMirror", bpy.data.cameras.new("CamMirror"))
wide.location = (0.0, -5.0, 0.6)
wide.rotation_euler = (1.45, 0.0, 0.0)
for camera in (close, wide):
    scene.collection.objects.link(camera)
scene.render.resolution_x = scene.render.resolution_y = 128
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
scene.eevee.taa_render_samples = 4  # ray-traced reflections need more than one sample to show
scene.eevee.use_raytracing = True
scene.eevee.use_shadows = True
scene.render.use_lock_interface = False
scene.frame_start, scene.frame_end = 1, 2
bpy.context.view_layer.update()
clean_file = work / "clean.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(clean_file), copy=True)

captured = []


@bpy.app.handlers.persistent
def capture(*_args):
    current = scene_now()
    captured.append((system.gl_texture_limit, current.eevee.use_raytracing, current.eevee.use_shadows))


bpy.app.handlers.render_pre.append(capture)


def render(name, camera):
    current = scene_now()
    current.camera = bpy.data.objects[camera]
    current.render.filepath = str(work / name)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(work / name))
    values = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return values


def worst(a, b):
    return float(np.abs(a - b).max())


def settings(current=None):
    current = current or scene_now()
    return {"limit": system.gl_texture_limit, "raytracing": current.eevee.use_raytracing,
            "shadows": current.eevee.use_shadows, "lock": current.render.use_lock_interface,
            "simplify": current.render.use_simplify, "sync": current.sync_mode}


def switch(fast, limit=True):
    current = scene_now()
    current.ky_perf_limit_textures = limit
    return pm_ui.switch(current, fast)


def record():
    path = pm.record_path()
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    return None


before = settings()
base_tex = render("base_tex.png", "CamTexture")
noise_tex = worst(base_tex, render("base_tex2.png", "CamTexture"))
base_mirror = render("base_mirror.png", "CamMirror")
noise_mirror = worst(base_mirror, render("base_mirror2.png", "CamMirror"))
system.gl_texture_limit = pm.TEXTURE_LIMIT
blurred = render("limit_tex.png", "CamTexture")
system.gl_texture_limit = OWN
check("test scene: renders repeat exactly", noise_tex == 0.0, "two texture renders differ by %.5f" % noise_tex)
check("test scene: the 1K limit blurs an F12 render when nothing puts it back",
      float(np.abs(base_tex - blurred).mean()) > 0.05,
      "mean difference %.3f, max %.3f" % (float(np.abs(base_tex - blurred).mean()), worst(base_tex, blurred)))
scene.eevee.use_raytracing = False
no_rays = render("no_rays.png", "CamMirror")
scene.eevee.use_raytracing = True
check("test scene: ray tracing shows in a render (the floor mirrors the texture)",
      worst(base_mirror, no_rays) > 10 * max(noise_mirror, 1 / 255),
      "ray tracing changes a pixel by %.3f, two renders differ by %.4f" % (worst(base_mirror, no_rays), noise_mirror))

# ---------------------------------------------------------------- Fast preview with Limit Textures to 1K
changed, messages = switch(True)
on = settings()
check("L1 Fast preview on with the limit: the viewport gets 1K textures", changed and on["limit"] == pm.TEXTURE_LIMIT,
      (changed, messages, on))
saved_record = record()
check("L1 the user's own size is noted for the next session",
      saved_record is not None and saved_record.get("original") == OWN and saved_record.get("pid") == os.getpid(),
      saved_record)
check("L2 viewport: ray tracing and shadows off, Lock Interface on",
      on["raytracing"] is False and on["shadows"] is False and on["lock"] is True, on)
check("L2 the panel says textures are limited until Full look", pm.texture_limit_original() == OWN)

captured.clear()
on_tex = render("on_tex.png", "CamTexture")
check("L3 during the render: full-size textures, ray tracing and shadows on", captured == [(OWN, True, True)],
      captured)
check("L4 F12 with the limit on matches the mode-off render pixel for pixel", worst(base_tex, on_tex) == 0.0,
      "max difference %.5f (limit left on would give %.3f)" % (worst(base_tex, on_tex), worst(base_tex, blurred)))
check("L5 after the render: 1K textures and the light viewport again",
      settings()["limit"] == pm.TEXTURE_LIMIT and settings()["raytracing"] is False, settings())
captured.clear()
on_mirror = render("on_mirror.png", "CamMirror")
check("L4 the mirrored floor (ray tracing) matches the mode-off render",
      worst(base_mirror, on_mirror) <= noise_mirror, "max difference %.5f, noise %.5f"
      % (worst(base_mirror, on_mirror), noise_mirror))

captured.clear()
scene_now().camera = close
scene_now().render.filepath = str(work / "anim_")
bpy.ops.render.render(animation=True)
frames = sorted(work.glob("anim_*.png"))
anim = []
for path in frames:
    image = bpy.data.images.load(str(path))
    values = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    anim.append(worst(base_tex, values))
check("L6 an animation render: every frame full size and identical to the mode-off render",
      len(frames) == 2 and anim == [0.0, 0.0] and captured == [(OWN, True, True)] * 2, (anim, captured))
check("L6 and 1K again once it is done", system.gl_texture_limit == pm.TEXTURE_LIMIT)
pm.suspend_texture_limit()
for handler in ours("render_cancel"):
    handler(scene_now())
check("L7 a stopped render (render_cancel) gives the viewport its 1K limit back",
      ours("render_cancel") and system.gl_texture_limit == pm.TEXTURE_LIMIT, ours("render_cancel"))

# ---------------------------------------------------------------- saving
saves = []


@bpy.app.handlers.persistent
def capture_save(*_args):
    saves.append(system.gl_texture_limit)


bpy.app.handlers.save_pre.append(capture_save)
on_file = work / "saved_while_on.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(on_file), copy=True)
with bpy.data.libraries.load(str(on_file)) as (source, target):
    target.scenes = list(source.scenes)
loaded = [(s.eevee.use_raytracing, s.eevee.use_shadows) for s in target.scenes]
for copy in target.scenes:
    bpy.data.scenes.remove(copy)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
check("S1 a file saved during Fast preview keeps ray tracing and shadows on", loaded == [(True, True)], loaded)
check("S1 the save keeps the 1K limit (a .blend holds no preference; setting it reloads every texture), and the "
      "light viewport is back after it",
      saves == [pm.TEXTURE_LIMIT] and system.gl_texture_limit == pm.TEXTURE_LIMIT
      and not scene_now().eevee.use_raytracing, (saves, settings()))
saves.clear()
try:
    bpy.ops.wm.save_as_mainfile(filepath=str(work / "missing" / "folder" / "x.blend"), copy=True)
    failed = ""
except RuntimeError as error:
    failed = str(error).splitlines()[0]
check("S2 a save that fails also gives the limit and the light viewport back",
      failed and system.gl_texture_limit == pm.TEXTURE_LIMIT and not scene_now().eevee.use_raytracing
      and ours("save_post_fail"), (failed, saves, settings()))
bpy.app.handlers.save_pre.remove(capture_save)

# ---------------------------------------------------------------- undo and redo
changed, _messages = switch(False)
check("U0 Full look puts the user's own size back", changed and system.gl_texture_limit == OWN
      and settings() == before, settings())
bpy.ops.ed.undo_push(message="S1-90 full look")
switch(True)
bpy.ops.ed.undo_push(message="S1-90 fast preview")
bpy.ops.ed.undo()
check("U1 undo back to Full look: the user's own texture size", not pm.is_enabled(scene_now())
      and system.gl_texture_limit == OWN, settings())
bpy.ops.ed.redo()
check("U2 redo to Fast preview: the 1K limit again", pm.is_enabled(scene_now())
      and system.gl_texture_limit == pm.TEXTURE_LIMIT, settings())

# ---------------------------------------------------------------- quitting and unregistering
handlers = ours("exit_pre")
for handler in handlers:
    handler()
check("E1 quitting Blender (exit_pre, before it saves preferences): the user's own size",
      handlers and system.gl_texture_limit == OWN, settings())
check("E1 with Auto-Save Preferences on, the note for the next session goes too",
      bpy.context.preferences.use_preferences_save and record() is None, record())
pm.sync_texture_limit()
check("E2 the scene still asks for the limit, so it comes back", system.gl_texture_limit == pm.TEXTURE_LIMIT)
pm_ui.unregister()
check("E3 unregister puts the user's own size back", system.gl_texture_limit == OWN)
pm_ui.register()
check("E3 register again: the scene still has Fast preview with the limit, so 1K again",
      pm.is_enabled(scene_now()) and system.gl_texture_limit == pm.TEXTURE_LIMIT, settings())

# ---------------------------------------------------------------- file load
bpy.ops.wm.open_mainfile(filepath=str(clean_file))
check("F1 opening a file without Fast preview: the user's own size", system.gl_texture_limit == OWN
      and not pm.is_enabled(scene_now()), settings())
bpy.ops.wm.open_mainfile(filepath=str(on_file))
check("F2 opening a file saved with Fast preview and the limit: 1K again, light viewport",
      pm.is_enabled(scene_now()) and system.gl_texture_limit == pm.TEXTURE_LIMIT
      and not scene_now().eevee.use_raytracing and not scene_now().eevee.use_shadows, settings())
switch(False)
check("F3 Full look in the reopened file: everything as before", settings() == before, settings())
# An older version left the limit in the preferences of a file saved with the mode on.
for handler in ours("exit_pre"):
    handler()
system.gl_texture_limit = pm.TEXTURE_LIMIT
bpy.ops.wm.open_mainfile(filepath=str(on_file))
switch(False)
check("F4 a 1K limit left by an older version: Full look gives back the size the file noted",
      system.gl_texture_limit == OWN, settings())

# ---------------------------------------------------------------- the note for the next session
path = pm.record_path()
written = time.time() - 100.0


def plant(original, applied, when, pid):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"schema": 1, "original": original, "applied": applied, "written": when, "pid": pid}, handle)


plant(OWN, pm.TEXTURE_LIMIT, written, os.getpid() + 1)
system.gl_texture_limit = pm.TEXTURE_LIMIT  # as loaded from preferences saved while the limit was on
put_back = pm.recover_texture_limit(prefs_mtime=written + 50.0)
history = [entry["text"] for entry in activity.history()]
check("R1 a session that saved its preferences with the limit on is repaired at the next start",
      put_back == OWN and system.gl_texture_limit == OWN and record() is None, (put_back, settings(), record()))
check("R1 and Activity says so", any("your own setting is back" in text for text in history[-3:]), history[-3:])
plant(OWN, pm.TEXTURE_LIMIT, written, os.getpid() + 1)
system.gl_texture_limit = pm.TEXTURE_LIMIT  # chosen by the user after that session: preferences are older
put_back = pm.recover_texture_limit(prefs_mtime=written - 50.0)
check("R2 a note older than the saved preferences changes nothing and is dropped",
      put_back == "" and system.gl_texture_limit == pm.TEXTURE_LIMIT and record() is None, (put_back, settings()))
system.gl_texture_limit = OWN
plant(OWN, pm.TEXTURE_LIMIT, time.time(), os.getpid())
check("R3 this session's own note is left alone", pm.recover_texture_limit(prefs_mtime=time.time() + 50) == ""
      and record() is not None and system.gl_texture_limit == OWN)
with open(path, "w", encoding="utf-8") as handle:
    handle.write("{broken")
check("R4 a damaged note is reported and ignored", pm.read_record() is None
      and "could not read" in activity.history()[-1]["text"], activity.history()[-1]["text"])
os.remove(path)

# ---------------------------------------------------------------- the snapshot: renames, copies, failures
scene = scene_now()  # the file was reopened: fetch everything again
rig, face, body = bpy.data.objects["HeroRig"], bpy.data.objects["Face"], bpy.data.objects["Body"]


def flags(obj):
    return sorted((m.name, m.show_viewport, m.show_render) for m in obj.modifiers)


body_before = [(name, shown, render_flag) for name, shown, render_flag in flags(body)]
datablocks = (len(bpy.data.materials), len(bpy.data.node_groups))
switch(True, limit=False)
body.name = "Body renamed"
body.modifiers["Outline"].name = "Outline renamed"
duplicate = body.copy()
duplicate.name = "Body copy"
scene.collection.objects.link(duplicate)
changed, messages = switch(False)
expected = sorted(("Outline renamed" if n == "Outline" else n, s, r) for n, s, r in body_before)
check("O1 a mesh and a modifier renamed during Fast preview are restored", flags(body) == expected
      and [kind for kind, _text in messages] == [{"INFO"}], (flags(body), messages))
check("O1 a copy made during Fast preview is restored too", flags(duplicate) == expected, flags(duplicate))
check("O1 nothing left behind: no override, no id, no light material",
      not any(getattr(o, pm.ID_PROP, "") for o in bpy.data.objects)
      and not any(m.name.startswith(pm.MODIFIER_NAME) for o in (body, duplicate) for m in o.modifiers)
      and (len(bpy.data.materials), len(bpy.data.node_groups)) == datablocks,
      (len(bpy.data.materials), len(bpy.data.node_groups), datablocks))
bpy.data.objects.remove(duplicate, do_unlink=True)
body.name = "Body"
body.modifiers["Outline renamed"].name = "Outline"

calls = {"n": 0}
original_group = pm._make_override_group


def failing_group(pairs, owner):
    calls["n"] += 1
    if calls["n"] == 2:
        raise RuntimeError("forced failure while making the second override")
    return original_group(pairs, owner)


pm._make_override_group = failing_group
before_fail = (settings(), flags(face), flags(body), datablocks)
try:
    pm.enable(scene, limit_textures=True)
    raised = ""
except RuntimeError as error:
    raised = str(error)
finally:
    pm._make_override_group = original_group
after_fail = (settings(), flags(face), flags(body), (len(bpy.data.materials), len(bpy.data.node_groups)))
check("A1 a failure while switching on is raised", "forced failure" in raised, raised)
check("A1 and leaves the scene exactly as it was", after_fail == before_fail and not pm.is_enabled(scene)
      and not any(getattr(o, pm.ID_PROP, "") for o in bpy.data.objects), (after_fail, before_fail))

# A snapshot written before S1-90: keyed by object name, no ids, no ray tracing or Lock Interface.
switch(True, limit=False)
state = json.loads(scene.ky_perf_state)
legacy = {"scene": {k: v for k, v in state["scene"].items() if k != "use_lock_interface"},
          "sync_mode": state["sync_mode"], "eevee": {"use_shadows": state["eevee"]["use_shadows"]},
          "texture_limit": None, "summary": state["summary"],
          "objects": {saved["name"]: {"modifiers": saved["modifiers"], "muted_drivers": saved["muted_drivers"]}
                      for saved in state["objects"].values()}}
for obj in bpy.data.objects:
    if getattr(obj, pm.ID_PROP, ""):
        obj.property_unset(pm.ID_PROP)
for group in bpy.data.node_groups:
    if group.get("ky_perf_group") is not None:
        group["ky_perf_group"] = True
for material in bpy.data.materials:
    if material.get("ky_perf_owner") is not None:
        del material["ky_perf_owner"]
scene.render.use_lock_interface = False
scene.eevee.use_raytracing = True
scene.ky_perf_state = json.dumps(legacy)
pm_ui._after_load()
upgraded = json.loads(scene.ky_perf_state)
check("K1 an older snapshot gains ray tracing and Lock Interface when the file opens",
      upgraded["eevee"].get("use_raytracing") is True and upgraded["scene"].get("use_lock_interface") is False
      and scene.render.use_lock_interface and not scene.eevee.use_raytracing, upgraded["eevee"])
changed, messages = switch(False)
check("K1 and Full look restores it completely", settings() == before and flags(body) == body_before
      and (len(bpy.data.materials), len(bpy.data.node_groups)) == datablocks
      and [kind for kind, _text in messages] == [{"INFO"}], (settings(), messages))

# Two scenes sharing a character.
second = bpy.data.scenes.new("Second")
for obj in (rig, face, body):
    second.collection.objects.link(obj)
switch(True, limit=False)
counts = pm.enable(second)
check("M1 a mesh already light in another scene is not taken twice", counts["shared"] == 2 and counts["meshes"] == 0,
      counts)
problems = pm.disable(second)
check("M1 switching the second scene off keeps the first scene's light materials",
      not problems and any(m.name.startswith(pm.MODIFIER_NAME) for m in face.modifiers), problems)
switch(False)
bpy.data.scenes.remove(second)
check("M1 everything back afterwards", flags(body) == body_before
      and (len(bpy.data.materials), len(bpy.data.node_groups)) == datablocks)

# A mesh linked from another file.
library_file = work / "library.blend"
bpy.data.libraries.write(str(library_file), {bpy.data.objects["Face"], rig}, fake_user=True)
with bpy.data.libraries.load(str(library_file), link=True) as (source, target):
    target.objects = ["Face", "HeroRig"]
linked_objects = [obj for obj in target.objects if obj is not None]
library_collection = bpy.data.collections.new("Linked")
scene.collection.children.link(library_collection)
for obj in linked_objects:
    library_collection.objects.link(obj)
try:
    changed, messages = switch(True, limit=False)
    raised = ""
except Exception as error:  # the check below reports it
    changed, messages, raised = False, [], repr(error)
check("N1 a linked character mesh is left alone instead of stopping Fast preview",
      changed and not raised and pm.summary(scene).get("linked") == 1, (raised, pm.summary(scene)))
check("N1 and the user is told", any(kind == {"WARNING"} and "linked" in text for kind, text in messages), messages)
switch(False)
for obj in linked_objects:
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.collections.remove(library_collection)
check("N1 everything back afterwards", settings() == before and flags(body) == body_before)

failed = [name for name, ok in RESULTS if not ok]
print("S1-90 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
