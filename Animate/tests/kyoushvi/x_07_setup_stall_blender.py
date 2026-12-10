# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-07: defer the blocking XIYAG shader call by one timer tick with a visible 'about 20 s' message
(ROADMAP-10 X-07; audit PERF-13). Spec: docs/kyoushvi/specs/X-07.md.

Synthetic characters + optional harness characters (Laevatain, Changli; skipped when R307_SKIP_HARNESS=1):
- S1: In windowed mode, after_setup_rigs for an Endfield PMX character with XIYAG defers apply_xiyag via
      bpy.app.timers.register, returns well under 2 s without calling apply_xiyag inline, and shows a visible
      'about 20 s' message in the return value, scene.ky_shader_message, Activity, card_lines, and status bar.
- S2: Firing the registered timer callback runs apply_xiyag once, sets APPLIED='XIYAG', updates the message and
      Activity, clears the status bar, and returns None (one-shot).
- S3: Fast preview enabled between setup return and the deferred tick is handled cleanly (disabled during XIYAG,
      re-enabled after).
- S4: Error inside the deferred apply_xiyag is reported in ky_shader_message and Activity (never swallowed);
      cancel_pending() cancels queued timers cleanly.
- S5: Non-XIYAG setups (WuWa, NTE, Endfield FBX without XIYAG's Goo file) complete inline in <= 2 s with 0 deferred
      timers. S5b (X-25): with the file found, the Endfield FBX XIYAG-file Apply is deferred with its own message.
- S6: Background mode keeps after_setup_rigs synchronous by default.
- S7 (harness, optional): Changli finishes <= 2 s; Laevatain defers <= 2 s with the visible 'about 20 s' message.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_07_setup_stall_blender.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x07_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
os.environ["USERPROFILE"] = str(WORK / "home")   # X-25: never the real Downloads (XIYAG's Goo file lives there)
TEST_RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
CHANGLI = TEST_RUNS / "WUTHERING_WAVES" / "Changli_result.blend"
LAEVATAIN = TEST_RUNS / "runs2" / "AKE_LAEVATAIN_PMX" / "Laevatain_result.blend"
SKIP_HARNESS = os.environ.get("R307_SKIP_HARNESS") == "1"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity, character, shader_choice  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("X-07 the add-on under test is this checkout", origin == (ROOT / "setup_wizard").resolve(), origin)


def make_char(name, game, char_name, mat_name):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(rig)
    rig["gacha_game"] = game
    rig["gacha_character"] = char_name
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.materials.append(bpy.data.materials.new(mat_name))
    obj = bpy.data.objects.new(name + "_Body", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    return rig


# Synthetic Endfield preset folder for Laevatain
ef_root = WORK / "ENDFIELD"
ef_preset = ef_root / "CHARACTER" / "Endfield Preset" / "Lae Vatain"
ef_preset.mkdir(parents=True)
(ef_root / "CHARACTER" / "Laevatain").mkdir(parents=True)
(ef_preset / "pack1.0.blend").write_bytes(b"")
(ef_preset / "pack1.0.blend.mapping.json").write_text(json.dumps({"by_material": {}}), encoding="utf-8")

bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
scene.ky_character_path = str(ef_root / "CHARACTER" / "Laevatain")
scene.ky_shader_endfield = "XIYAG"
laev = make_char("LaevatainRig", "ARKNIGHTS_ENDFIELD", "Laevatain", "Avatar_PMX_Hair")
wuwa = make_char("ChangliSynRig", "WUTHERING_WAVES", "Changli", "WW - Main Changli")
nte = make_char("NanallySynRig", "NEVERNESS_TO_EVERNESS", "Nanally", "M_Nanally_Body")
ef_fbx = make_char("YvonneSynRig", "ARKNIGHTS_ENDFIELD", "Yvonne", "AKE_Yvonne_Body")

# Capture timers and status bar text without needing a GUI window
registered_timers = []
status_history = []
apply_calls = []

orig_register = bpy.app.timers.register
orig_unregister = bpy.app.timers.unregister
orig_is_registered = bpy.app.timers.is_registered
orig_bridge = shader_choice.bridge_available
orig_apply_xiyag = shader_choice.apply_xiyag
orig_can_defer = getattr(shader_choice, "_can_defer", None)
orig_set_status = getattr(shader_choice, "_set_status", None)


def fake_register(fn, first_interval=0.0, persistent=False):
    registered_timers.append((fn, first_interval, persistent))


def fake_unregister(fn):
    registered_timers[:] = [t for t in registered_timers if t[0] is not fn]


def fake_is_registered(fn):
    return any(t[0] is fn for t in registered_timers)


def slow_fake_apply(context, rig, package, mapping):
    time.sleep(0.35)   # simulates the ~20 s blocking CMB call
    apply_calls.append((rig.name, package, mapping))
    rig[shader_choice.APPLIED] = "XIYAG"
    return {"parts": 4, "applied": 4, "skipped": []}


try:
    bpy.app.timers.register = fake_register
    bpy.app.timers.unregister = fake_unregister
    bpy.app.timers.is_registered = fake_is_registered
    shader_choice.bridge_available = lambda: True
    shader_choice.apply_xiyag = slow_fake_apply
    if orig_can_defer is not None:
        shader_choice._can_defer = lambda _context: True
    if orig_set_status is not None:
        shader_choice._set_status = lambda _context, text: status_history.append(text)

    # ---- S1: Windowed Laevatain setup defers XIYAG by one timer tick with visible 'about 20 s' message
    activity.clear()
    registered_timers.clear()
    status_history.clear()
    apply_calls.clear()
    t0 = time.perf_counter()
    msg = shader_choice.after_setup_rigs(bpy.context, scene, [laev])
    stall_s = time.perf_counter() - t0
    act_lines = [entry["text"] for entry in activity.entries()]
    cards = shader_choice.card_lines(scene, laev)

    check("S1 Laevatain after_setup_rigs returns without blocking (<= 2 s, 0 inline apply_xiyag calls; PERF-13)",
          stall_s <= 2.0 and stall_s < 0.25 and len(apply_calls) == 0,
          "took=%.3fs inline_calls=%d" % (stall_s, len(apply_calls)))
    check("S1 one timer tick registered via bpy.app.timers.register (ROADMAP X-07)",
          len(registered_timers) == 1 and registered_timers[0][1] > 0.0,
          "timers=%d" % len(registered_timers))
    check("S1 visible 'about 20 s' message in return, ky_shader_message, Activity, card_lines, and status bar",
          "about 20 s" in (msg or "")
          and "about 20 s" in scene.ky_shader_message
          and any("about 20 s" in text for text in act_lines)
          and any("about 20 s" in text for _icon, text in cards)
          and any(text and "about 20 s" in text for text in status_history),
          "msg=%r card=%r status=%r" % (msg, cards, status_history))

    # ---- S2: Firing the timer callback executes XIYAG and cleans up
    if registered_timers:
        cb = registered_timers[0][0]
        ret = cb()
        check("S2 timer tick runs apply_xiyag once and returns None (one-shot)",
              ret is None and len(apply_calls) == 1 and laev.get(shader_choice.APPLIED) == "XIYAG",
              (ret, apply_calls, laev.get(shader_choice.APPLIED)))
        check("S2 ky_shader_message updated and status bar cleared after XIYAG finishes",
              scene.ky_shader_message.startswith("Shader: XIYAG") and status_history and status_history[-1] is None,
              (scene.ky_shader_message, status_history[-2:]))
    else:
        check("S2 timer tick runs apply_xiyag once and returns None (one-shot)", False, "no timer was registered")
        check("S2 ky_shader_message updated and status bar cleared after XIYAG finishes", False, "no timer registered")

    # ---- S3: Fast preview enabled before timer tick does not break deferred XIYAG
    if shader_choice.APPLIED in laev:
        del laev[shader_choice.APPLIED]
    registered_timers.clear()
    status_history.clear()
    apply_calls.clear()
    shader_choice.after_setup_rigs(bpy.context, scene, [laev])
    pm.enable(scene)
    if registered_timers:
        registered_timers[0][0]()
    check("S3 deferred XIYAG succeeds when Fast preview is on and leaves Fast preview on",
          len(apply_calls) == 1 and laev.get(shader_choice.APPLIED) == "XIYAG" and pm.is_enabled(scene),
          (len(apply_calls), laev.get(shader_choice.APPLIED), pm.is_enabled(scene)))
    pm.disable(scene)

    # ---- S4: Error inside deferred XIYAG is reported (never swallowed) + cancel_pending works
    if shader_choice.APPLIED in laev:
        del laev[shader_choice.APPLIED]
    registered_timers.clear()
    status_history.clear()
    activity.clear()

    def failing_apply(_context, _rig, _pkg, _map):
        raise RuntimeError("synthetic bridge failure")

    shader_choice.apply_xiyag = failing_apply
    shader_choice.after_setup_rigs(bpy.context, scene, [laev])
    if registered_timers:
        registered_timers[0][0]()
    err_lines = [entry["text"] for entry in activity.entries()]
    check("S4 error in deferred XIYAG is logged and shown on the card, status bar cleared",
          scene.ky_shader_message.startswith("Shader switch failed")
          and any("synthetic bridge failure" in text for text in err_lines)
          and (not status_history or status_history[-1] is None),
          (scene.ky_shader_message, err_lines[:2]))

    shader_choice.apply_xiyag = slow_fake_apply
    registered_timers.clear()
    shader_choice.after_setup_rigs(bpy.context, scene, [laev])
    has_cancel = hasattr(shader_choice, "cancel_pending")
    if has_cancel:
        shader_choice.cancel_pending()
    check("S4 cancel_pending() cancels queued deferred XIYAG timers",
          has_cancel and len(registered_timers) == 0, (has_cancel, len(registered_timers)))

    # ---- S5: Non-XIYAG setups finish inline in <= 2 s with 0 deferred timers (ROADMAP X-07)
    registered_timers.clear()
    other_times = {}
    for label, rig_obj in (("WuWa", wuwa), ("NTE", nte), ("EndfieldFBX", ef_fbx)):
        t0 = time.perf_counter()
        shader_choice.after_setup_rigs(bpy.context, scene, [rig_obj])
        other_times[label] = time.perf_counter() - t0
    check("S5 non-XIYAG setups finish in <= 2.0 s with 0 timers (ROADMAP X-07)",
          max(other_times.values()) <= 2.0 and len(registered_timers) == 0,
          {k: round(v, 4) for k, v in other_times.items()})

    # ---- S5b (X-25): Endfield FBX + XIYAG with XIYAG's Goo file found: its Apply is deferred too, own message
    from setup_wizard.kyoushvi import xiyag_file
    orig_find = xiyag_file.find
    xiyag_file.find = lambda _scene: str(WORK / "xiyag.blend")
    try:
        registered_timers.clear()
        status_history.clear()
        t0 = time.perf_counter()
        file_msg = shader_choice.after_setup_rigs(bpy.context, scene, [ef_fbx])
        file_s = time.perf_counter() - t0
        check("S5b Endfield FBX defers the XIYAG file Apply with its own message (X-25)",
              file_s <= 2.0 and len(registered_timers) == 1 and file_msg == shader_choice.FILE_APPLYING_MESSAGE
              and scene.ky_shader_message == file_msg and file_msg in status_history,
              "%.4fs msg=%r timers=%d status=%r" % (file_s, file_msg, len(registered_timers), status_history))
        shader_choice.cancel_pending()
    finally:
        xiyag_file.find = orig_find

    # ---- S6: Background mode runs synchronously by default
    if orig_can_defer is not None:
        shader_choice._can_defer = orig_can_defer
    if shader_choice.APPLIED in laev:
        del laev[shader_choice.APPLIED]
    registered_timers.clear()
    apply_calls.clear()
    msg_bg = shader_choice.after_setup_rigs(bpy.context, scene, [laev])
    check("S6 background mode runs XIYAG synchronously (no dangling timer)",
          len(registered_timers) == 0 and len(apply_calls) == 1 and msg_bg.startswith("Shader: XIYAG"),
          (len(registered_timers), len(apply_calls), msg_bg))

    # ---- S7: Harness characters (Changli & Laevatain, read-only)
    if SKIP_HARNESS or not (CHANGLI.exists() and LAEVATAIN.exists()):
        print("SKIP S7: harness (%s)" % ("R307_SKIP_HARNESS=1" if SKIP_HARNESS else "missing blend"), flush=True)
    else:
        if orig_can_defer is not None:
            shader_choice._can_defer = lambda _context: True
        bpy.ops.wm.open_mainfile(filepath=str(CHANGLI), load_ui=False)
        ch_scene = bpy.context.scene
        ch_rig = character.all_rigs(ch_scene)[0]
        registered_timers.clear()
        t0 = time.perf_counter()
        shader_choice.after_setup_rigs(bpy.context, ch_scene, [ch_rig])
        ch_s = time.perf_counter() - t0
        check("S7 harness Changli setup shader step <= 2.0 s, 0 timers",
              ch_s <= 2.0 and len(registered_timers) == 0, "%.4fs" % ch_s)

        bpy.ops.wm.open_mainfile(filepath=str(LAEVATAIN), load_ui=False)
        lv_scene = bpy.context.scene
        lv_scene.ky_character_path = str(ef_root / "CHARACTER" / "Laevatain")
        lv_scene.ky_shader_endfield = "XIYAG"
        lv_rig = character.all_rigs(lv_scene)[0]
        if shader_choice.APPLIED in lv_rig:
            del lv_rig[shader_choice.APPLIED]
        registered_timers.clear()
        apply_calls.clear()
        status_history.clear()
        t0 = time.perf_counter()
        lv_msg = shader_choice.after_setup_rigs(bpy.context, lv_scene, [lv_rig])
        lv_s = time.perf_counter() - t0
        check("S7 harness Laevatain defers XIYAG in <= 2.0 s with visible 'about 20 s' message",
              lv_s <= 2.0 and len(registered_timers) == 1 and "about 20 s" in (lv_msg or ""),
              "%.4fs msg=%r timers=%d" % (lv_s, lv_msg, len(registered_timers)))
        if registered_timers:
            registered_timers[0][0]()
        check("S7 harness Laevatain timer tick completes XIYAG switch",
              len(apply_calls) == 1 and lv_rig.get(shader_choice.APPLIED) == "XIYAG")
finally:
    bpy.app.timers.register = orig_register
    bpy.app.timers.unregister = orig_unregister
    bpy.app.timers.is_registered = orig_is_registered
    shader_choice.bridge_available = orig_bridge
    shader_choice.apply_xiyag = orig_apply_xiyag
    if orig_can_defer is not None:
        shader_choice._can_defer = orig_can_defer
    if orig_set_status is not None:
        shader_choice._set_status = orig_set_status

failed = [name for name, ok in RESULTS if not ok]
print("X-07 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed[:5]))
