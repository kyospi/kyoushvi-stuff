# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-10 scene guard on append, on synthetic characters through the real Set Up Character host code.

Spec: docs/kyoushvi/specs/S1-10.md. Findings: SETUP-03, SETUP-07, RELIABILITY-V1, PRODUCT-V1, PERF-06, SETUP-16,
SETUP-V2.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_10_scene_guard_blender.py

Four finished setups, as the isolated worker leaves them (one collection: rig, skinned mesh with a toon material
fed by a base colour texture, an outline modifier, a light empty read by a geometry nodes modifier), are added to
a fresh scene through isolation_service._poll_job with a finished stand-in process, exactly as a real setup ends:
WuWa A first, then Endfield B, NTE C and WuWa D after Kyoushvi's Shot settings (Alpha, Night light from the left,
own colour, Fast preview). Upstream's real scene sync runs each time (the shader files of the add-on are used).
"""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import (ROOT, RESULTS, SHOT_FPS, activity_texts, character_facts, check, enable, light_turn,  # noqa: E402
                         make_result, run_setup, scene_facts, tint_of)


def main():
    results = {"Alpha": ("WUTHERING_WAVES",), "Bravo": ("ARKNIGHTS_ENDFIELD",), "Charlie": ("NEVERNESS_TO_EVERNESS",),
               "Delta": ("WUTHERING_WAVES",)}
    enable()
    import setup_wizard
    check("S1-10 the add-on under test is this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)
    paths = {name: make_result(name, game) for name, (game,) in results.items()}

    # ---- 1. the first character in a fresh scene
    bpy.ops.wm.read_homefile(use_empty=True)
    enable()
    from setup_wizard.kyoushvi import performance_mode_ui, scene_guard, setup_report_ui, timebase
    from setup_wizard.kyoushvi import performance_mode as pm
    scene = bpy.context.scene
    factory_rate = timebase.fps(scene)
    alpha = run_setup("Alpha", "WUTHERING_WAVES", paths["Alpha"])
    check("S1-10 the first character arrives", alpha is not None and alpha.name in scene.objects)
    check("S1-10 the first character's scene runs at the Shot frame rate (D-6), not upstream's 60",
          abs(timebase.fps(scene) - SHOT_FPS) < 1e-6 and abs(factory_rate - SHOT_FPS) > 1e-6,
          "%s -> %s fps" % (factory_rate, timebase.fps(scene)))
    seconds = timebase.duration(scene)
    check("S1-10 one second of the shot is %d frames" % SHOT_FPS,
          timebase.frame_count(1.0, scene) == SHOT_FPS and seconds > 0, seconds)
    first_look = scene_facts(scene)
    check("S1-10 the first character still gives the scene its game's colour and compositor",
          first_look["colour"][0] == "Standard" and first_look["compositor"][3] != "", first_look["colour"])
    check("S1-10 nothing is kept for a first character", scene_guard.kept(scene) is None, scene.ky_scene_kept)
    check("S1-10 Activity says the scene was set to the Shot frame rate",
          any("Scene set to %d fps" % SHOT_FPS in text for text in activity_texts()), activity_texts()[-3:])
    report = setup_report_ui.load_report(scene)
    check("S1-10 the first setup's report is clean", report and report["status"] == "SUCCESS",
          report and [(f["category"], f["name"]) for f in report["findings"]])

    # ---- 2. Kyoushvi's Shot and Look settings
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.1, 0.2, 0.3, 1.0)
    scene.world = world
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.3
    scene.ky_shot_background = "TRANSPARENT"
    scene.ky_look_preset = "NIGHT"
    from setup_wizard.kyoushvi import character
    character.pick(bpy.context, alpha)
    scene.ky_shot_light = "LEFT"
    changed, messages = performance_mode_ui.switch(scene, True)
    check("S1-10 Fast preview is on before the next setups", changed and pm.is_enabled(scene), messages)
    before = scene_facts(scene)
    alpha_before = character_facts(alpha)
    alpha_turn = light_turn(scene, alpha)
    alpha_tint = tint_of(alpha)
    check("S1-10 the Shot light preset turned the first character's light", abs(alpha_turn) > 30, alpha_turn)

    # ---- 3. Endfield, NTE and a second WuWa character join
    for name, game in (("Bravo", "ARKNIGHTS_ENDFIELD"), ("Charlie", "NEVERNESS_TO_EVERNESS"),
                       ("Delta", "WUTHERING_WAVES")):
        rig = run_setup(name, game, paths[name])
        check("S1-10 %s (%s) arrives" % (name, game), rig is not None and rig.name in scene.objects)
        after = scene_facts(scene)
        for key in before:
            check("S1-10 adding %s keeps the scene's %s" % (name, key), after[key] == before[key],
                  "%s -> %s" % (before[key], after[key]))
        record = scene_guard.kept(scene)
        check("S1-10 adding %s keeps a record of what its game would have changed" % name,
              record is not None and record["game"] == game and record["items"], record)
        if game in ("ARKNIGHTS_ENDFIELD", "WUTHERING_WAVES"):
            fps_item = next((i for i in (record or {}).get("items", []) if i["label"] == "fps"), None)
            check("S1-10 %s: the record says the scene keeps %d fps where the game sets another rate"
                  % (name, SHOT_FPS), fps_item is not None and fps_item["text"] == "%d fps"
                  % SHOT_FPS and fps_item["game"] != fps_item["text"], fps_item)
        if game == "NEVERNESS_TO_EVERNESS":
            check("S1-10 NTE would have turned the Alpha background off: kept",
                  any(i["label"] == "alpha" for i in record["items"]), record["items"])
        check("S1-10 %s gets the Night tint the panel shows" % name,
              tint_of(rig) is not None and tint_of(rig) == alpha_tint, (tint_of(rig), alpha_tint))
        check("S1-10 %s gets the Fast preview modifier" % name,
              any(m.name == pm.MODIFIER_NAME for o in pm.character_meshes(scene, [rig]) for m in o.modifiers))
        check("S1-10 %s's light is turned like the first character's" % name,
              abs(light_turn(scene, rig) - alpha_turn) < 0.01, (light_turn(scene, rig), alpha_turn))
        check("S1-10 the first character is unchanged after %s arrives" % name,
              character_facts(alpha) == alpha_before)
        report = setup_report_ui.load_report(scene)
        check("S1-10 %s's report notes the kept settings and is not FAILED" % name,
              report["status"] != "FAILED" and any(f["category"] == "scene_kept" for f in report["findings"]),
              report["headline"])
    check("S1-10 the decoy copies upstream edited are gone",
          not [b.name for b in list(bpy.data.worlds) + list(bpy.data.node_groups) if b.name.startswith("Animate guard")])
    check("S1-10 Activity names what was kept and the button",
          any("Kept this scene's look" in t and "Use Wuthering Waves Look" in t for t in activity_texts()),
          activity_texts()[-2:])
    check("S1-10 Fast preview is still on with its viewport look", pm.is_enabled(scene) and not scene.eevee.use_shadows)

    # ---- 4. Use <game> Look after all
    result = bpy.ops.kyoushvi.use_game_look()
    after = scene_facts(scene)
    check("S1-10 Use Wuthering Waves Look gives the scene that game's colour", result == {"FINISHED"}
          and after["colour"][0] == first_look["colour"][0], after["colour"])
    check("S1-10 ... and keeps the Shot frame rate and the Alpha background",
          after["fps"] == before["fps"] and after["alpha"] is True and after["output"] == before["output"])
    check("S1-10 ... and clears the record", scene_guard.kept(scene) is None)
    check("S1-10 ... with Fast preview still on", pm.is_enabled(scene) and not scene.eevee.use_shadows)

    # ---- 5. the same guard holds when append_result is called on its own (the invariants harness does)
    from setup_wizard.services.isolation import isolation_service
    shot = scene_facts(scene)
    isolation_service.append_result(str(paths["Delta"]), manifest_collections=["Delta"], target_scene=scene,
                                    game_type="WUTHERING_WAVES")
    check("S1-10 append_result alone keeps every scene setting",
          scene_facts(scene) == shot, {k: (shot[k], v) for k, v in scene_facts(scene).items() if shot[k] != v})

    failed = [name for name, ok in RESULTS if not ok]
    print("S1-10 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    if failed:
        raise SystemExit("FAILED: %s" % ", ".join(failed))


main()
