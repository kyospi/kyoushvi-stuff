# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-26 game detection blocks the launch until a game is picked (headless Blender, synthetic models).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_26_launch_blender.py

Spec: docs/kyoushvi/specs/Q-26.md. Finding: SETUP-17 (AUDIT-10.json).
"""
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

work = Path(tempfile.mkdtemp(prefix="q26_launch_test_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(work / "config")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


class StandInProcess:
    def __init__(self, *_args, **_kwargs):
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 1

    def wait(self, timeout=None):
        return self.returncode


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": []} if log is None else log
        self.operator_context = "INVOKE_DEFAULT"

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def prop(self, _data, prop, **_kwargs):
        self.log["props"].append(prop)

    def operator(self, idname, text="", **_kwargs):
        self.log["operators"].append((idname, text))
        return SimpleNamespace(game="", cancel=False)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82")


def main():
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    check("Q-26 add-on loads from this checkout",
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)

    from setup_wizard.kyoushvi import game_detect, setup_report_ui
    from setup_wizard.services.isolation import isolation_service
    from qa import q26_launch   # the outcome measure (also run against kyoushvi/main for the BEFORE number)

    # 0. ROADMAP Q-26 / SETUP-17 verify, as the outcome measure counts it: a folder, a .zip and a .pmx whose names
    # tell no game start 0 jobs (kyoushvi/main 82ada9b: 3 of 3 started), and a WuWa folder still starts at once.
    found = q26_launch.measure(work / "measure")
    check("Q-26 outcome measure: 0 of %d unpicked models start a job, the WuWa control starts (SETUP-17 verify)"
          % found["unpicked"], found["unpicked"] == 3 and found["started_without_pick"] == 0
          and found["control_started"], found)
    game_detect.clear_pending(bpy.context.scene)

    # Build synthetic models
    models = work / "models"
    plain = models / "Mystery character"
    plain.mkdir(parents=True)
    (plain / "body.fbx").write_bytes(b"Kaydara FBX Binary  \x00")
    (plain / "skin.png").write_bytes(PNG)

    archive = models / "Mystery character.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.write(plain / "body.fbx", "Mystery/body.fbx")
        handle.write(plain / "skin.png", "Mystery/skin.png")

    mmd = models / "MMD model"
    mmd.mkdir()
    pmx = mmd / "Laevatain.pmx"
    pmx.write_bytes(b"PMX \x00\x00\x00\x40")
    (mmd / "tex_body.png").write_bytes(PNG)

    wuwa = models / "WuWa character"
    wuwa.mkdir()
    (wuwa / "R2T1ChangLiMd10011.fbx").write_bytes(b"Kaydara FBX Binary  \x00")
    (wuwa / "T_R2T1ChangLiMd10011Hair_D.png").write_bytes(PNG)

    scene = bpy.context.scene
    real_popen = isolation_service.subprocess.Popen

    def safe_popen(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and "blender" in str(cmd[0]).lower():
            return StandInProcess(cmd, *args, **kwargs)
        return real_popen(cmd, *args, **kwargs)

    def cancel_job():
        if isolation_service._ACTIVE_JOB:
            isolation_service.cancel_job()
        if bpy.app.timers.is_registered(isolation_service._poll_job):
            bpy.app.timers.unregister(isolation_service._poll_job)
        isolation_service._POLL_TIMER_REGISTERED = False

    isolation_service.subprocess.Popen = safe_popen
    try:
        # 0b. Set Up Character on a model whose game the names do not tell says only that it waits for a game: the
        # old "Game not recognised ...; setting up as <Game list>" warning contradicted the picker (no setup starts).
        from setup_wizard.kyoushvi import animate_ui
        reports = []
        fake = SimpleNamespace(bl_idname="kyoushvi.setup_character", filepath="", directory=str(plain) + os.sep,
                               again=False, report=lambda kind, text: reports.append((sorted(kind), text)))
        fake._chosen_path = lambda scene_: animate_ui.KYOUSHVI_OT_SetupCharacter._chosen_path(fake, scene_)
        scene.game_type_dropdown = "GENSHIN_IMPACT"
        result = animate_ui.KYOUSHVI_OT_SetupCharacter.execute(fake, bpy.context)
        hint = scene.ky_game_hint
        check("Q-26 an unknown model reports only that it waits for a game, no 'setting up as' warning",
              result == {"CANCELLED"} and isolation_service._ACTIVE_JOB is None and hint.startswith("Game not")
              and len(reports) == 1 and reports[0][1].startswith("Which game is this character from?")
              and not any("setting up as" in text for _kind, text in reports), (result, hint, reports))
        cancel_job()
        game_detect.clear_pending(scene)

        # 1. ROADMAP Q-26 / SETUP-17 verify: unknown folder, unknown zip, pmx file and pmx folder start 0 jobs
        started_without_pick = 0
        for label, target in (("unknown_folder", plain), ("unknown_zip", archive),
                              ("pmx_file", pmx), ("pmx_folder", mmd)):
            scene.game_type_dropdown = "GENSHIN_IMPACT"
            kwargs = {"directory": str(target) + os.sep} if target.is_dir() else {"filepath": str(target)}
            result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", **kwargs)
            job = isolation_service._ACTIVE_JOB
            if job is not None:
                started_without_pick += 1
            check("Q-26 %s blocks launch with 0 active jobs (ROADMAP Q-26)" % label,
                  result == {"CANCELLED"} and job is None and game_detect.pending(scene) is not None,
                  (result, job is not None, game_detect.pending(scene)))
            cancel_job()
        check("Q-26 0 jobs started without a game pick across all 4 unknown models (SETUP-17 verify)",
              started_without_pick == 0, started_without_pick)

        # 2. Panel summary draws the inline game picker even before any Setup Report exists
        layout = FakeLayout()
        setup_report_ui.draw_summary(layout, bpy.context)
        check("Q-26 game picker draws under setup status when pending (even with no Setup Report)",
              any(op == "kyoushvi.pick_game" for op, _t in layout.log["operators"])
              and "game_type_dropdown" in layout.log["props"], layout.log)

        def job_json_of(job):
            job_dir = job.get("job_dir", "")
            path = Path(job_dir) / "job.json" if job_dir else None
            return json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else {}

        # 3. Picking a game for the PMX folder starts the job with the picked game AND routes to the .pmx file
        result = bpy.ops.kyoushvi.pick_game("EXEC_DEFAULT", game="ARKNIGHTS_ENDFIELD")
        job = dict(isolation_service._ACTIVE_JOB or {})
        spec_json = job_json_of(job)
        check("Q-26 picking a game starts the job with the chosen game",
              result == {"FINISHED"} and job.get("game_type") == "ARKNIGHTS_ENDFIELD",
              (result, job.get("game_type")))
        check("Q-26 PMX folder routes to the .pmx file (ROADMAP Q-26)",
              Path(spec_json.get("selected_model_file", "")) == pmx, spec_json.get("selected_model_file"))
        check("Q-26 pending state clears after picking", game_detect.pending(scene) is None)
        cancel_job()

        # 4. Pressing Again / repeating setup for the same PMX folder or .pmx file remembers the pick
        scene.game_type_dropdown = "GENSHIN_IMPACT"
        result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(mmd) + os.sep)
        job = dict(isolation_service._ACTIVE_JOB or {})
        check("Q-26 remembered pick launches directly without asking again (folder)",
              result == {"FINISHED"} and job.get("game_type") == "ARKNIGHTS_ENDFIELD",
              (result, job.get("game_type")))
        cancel_job()

        scene.game_type_dropdown = "GENSHIN_IMPACT"
        result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", filepath=str(pmx))
        job = dict(isolation_service._ACTIVE_JOB or {})
        spec_json = job_json_of(job)
        check("Q-26 remembered pick launches directly without asking again (.pmx file)",
              result == {"FINISHED"} and job.get("game_type") == "ARKNIGHTS_ENDFIELD"
              and Path(spec_json.get("selected_model_file", "")) == pmx,
              (result, job.get("game_type"), spec_json.get("selected_model_file")))
        cancel_job()

        # 4b. A wrong pick is put right the way the panel says: another game in the Game list, then Again
        scene.game_type_dropdown = "NEVERNESS_TO_EVERNESS"
        result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", again=True)
        job = dict(isolation_service._ACTIVE_JOB or {})
        picks = game_detect.scene_picks(scene)
        check("Q-26 Again after choosing another game in the list sets up as that game and keeps it as the pick",
              result == {"FINISHED"} and job.get("game_type") == "NEVERNESS_TO_EVERNESS"
              and game_detect.picked_game(picks, str(pmx)) == "NEVERNESS_TO_EVERNESS"
              and game_detect.picked_game(picks, str(mmd)) == "NEVERNESS_TO_EVERNESS",
              (result, job.get("game_type"), picks))
        cancel_job()
        scene.game_type_dropdown = "GENSHIN_IMPACT"
        result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(mmd) + os.sep)
        job = dict(isolation_service._ACTIVE_JOB or {})
        check("Q-26 a new launch from the file browser keeps the corrected pick over the Game list",
              result == {"FINISHED"} and job.get("game_type") == "NEVERNESS_TO_EVERNESS",
              (result, job.get("game_type")))
        cancel_job()

        # 5. Dismiss / cancel clears pending without starting a job
        bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(plain) + os.sep)
        check("Q-26 unknown folder sets pending before dismiss", game_detect.pending(scene) is not None)
        dismiss = bpy.ops.kyoushvi.pick_game("EXEC_DEFAULT", cancel=True)
        check("Q-26 cancelling the picker clears pending and starts 0 jobs",
              dismiss == {"CANCELLED"} and game_detect.pending(scene) is None
              and isolation_service._ACTIVE_JOB is None, (dismiss, game_detect.pending(scene)))

        # 6. Control: detected WuWa folder launches immediately without asking
        scene.game_type_dropdown = "GENSHIN_IMPACT"
        result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(wuwa) + os.sep)
        job = dict(isolation_service._ACTIVE_JOB or {})
        check("Q-26 detected WuWa folder starts immediately as WUTHERING_WAVES",
              result == {"FINISHED"} and job.get("game_type") == "WUTHERING_WAVES"
              and game_detect.pending(scene) is None, (result, job.get("game_type")))
        cancel_job()

        # 7. Upstream operator is not blocked by Animate's launch gate
        upstream_op = SimpleNamespace(bl_idname="hoyoverse.setup_wizard_ui", report=lambda *_a: None)
        result = isolation_service.launch_job(bpy.context, upstream_op, str(plain), "", "GENSHIN_IMPACT")
        job = dict(isolation_service._ACTIVE_JOB or {})
        check("Q-26 upstream operator is not gated by Animate's picker",
              result == {"FINISHED"} and job.get("game_type") == "GENSHIN_IMPACT", (result, job.get("game_type")))
        cancel_job()

        # 8. hooks.before_launch with empty game_type falls back to the detected game
        from setup_wizard.kyoushvi import hooks
        gated_op = SimpleNamespace(bl_idname="kyoushvi.setup_character", report=lambda *_a: None)
        detected = hooks.before_launch(bpy.context, gated_op, str(wuwa), "", "")
        check("Q-26 hooks.before_launch returns detected game when game_type is empty",
              detected == "WUTHERING_WAVES", detected)

        # 9. A kept pick of a game the Game list does not have (an older or hand-edited .blend) is dropped, so the
        # picker asks instead of the launch failing on the Game list (merged review 26 Nov 2026, LOW 4)
        scene[game_detect.PICKS_KEY] = json.dumps({game_detect.path_key(str(plain)): "NOT_A_GAME",
                                                   game_detect.path_key(str(mmd)): "ARKNIGHTS_ENDFIELD"})
        scene.game_type_dropdown = "GENSHIN_IMPACT"
        try:
            result = bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", directory=str(plain) + os.sep)
        except (RuntimeError, TypeError) as error:   # the old launch set the Game list to the bad name and raised
            result = "%s: %s" % (type(error).__name__, error)
        check("Q-26 a kept pick of an unknown game is dropped: no job, the picker asks, the valid pick stays",
              result == {"CANCELLED"} and isolation_service._ACTIVE_JOB is None
              and game_detect.pending(scene) is not None
              and game_detect.scene_picks(scene) == {game_detect.path_key(str(mmd)): "ARKNIGHTS_ENDFIELD"},
              (result, isolation_service._ACTIVE_JOB is not None, game_detect.scene_picks(scene)))
        cancel_job()
        game_detect.clear_pending(scene)
        del scene[game_detect.PICKS_KEY]

        # 10. The X buttons of the waiting boxes say they stop waiting, not what Set Up does (LOW 12), and the hint
        # for an unknown folder points at the picker, not at the Game list (LOW 13)
        from setup_wizard.kyoushvi import texture_fix
        waits = {"game": (bpy.types.KYOUSHVI_OT_pick_game, {"cancel": True}, {"cancel": False}),
                 "outfit": (texture_fix.KYOUSHVI_OT_ChooseOutfit, {"cancel": True, "anyway": False, "outfit": ""},
                            {"cancel": False, "anyway": False, "outfit": ""})}
        for label, (cls, stop, go) in waits.items():
            describe = getattr(cls, "description", None)
            stop_text = describe(bpy.context, SimpleNamespace(**stop)) if describe else cls.bl_description
            go_text = describe(bpy.context, SimpleNamespace(**go)) if describe else cls.bl_description
            check("Q-26 the X of the %s box says it stops waiting; the other buttons keep their own text" % label,
                  stop_text.startswith("Stop waiting") and go_text == cls.bl_description, (stop_text, go_text))
        anyway = texture_fix.KYOUSHVI_OT_ChooseOutfit.description(
            bpy.context, SimpleNamespace(cancel=False, anyway=True, outfit="")) \
            if hasattr(texture_fix.KYOUSHVI_OT_ChooseOutfit, "description") else ""
        check("Q-26 Set Up Anyway says it sets up this outfit as it is", "as it is" in anyway, anyway)
        scene.ky_character_path = str(plain)
        check("Q-26 the hint for an unknown folder points at the picker of Set Up Character, not the Game list",
              "Set Up Character asks" in scene.ky_game_hint and "Game above" not in scene.ky_game_hint,
              scene.ky_game_hint)
    finally:
        cancel_job()
        isolation_service.subprocess.Popen = real_popen

    failed = [name for name, ok in RESULTS if not ok]
    print("Q-26 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    sys.exit(1 if failed else 0)


main()
