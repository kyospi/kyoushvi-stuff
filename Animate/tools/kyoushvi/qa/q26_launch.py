# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-26 outcome measure: does Set Up Character start a setup job for a model whose game nobody picked?

Spec: docs/kyoushvi/specs/Q-26.md. Finding SETUP-17 (AUDIT-10.json); its verify text gives the check: "Choosing a
folder with no recognisable names opens the picker and no job starts until a game is picked."

How: synthetic models in a temporary folder (no real asset needed: the question is only which names the detection
reads): a folder whose file names no game uses, the same as a .zip, an MMD model (.pmx) beside textures with plain
names, and a WuWa-named folder as the control that must still start at once. Each is passed to the Set Up Character
operator the way its file browser does. The background Blender a job would start is replaced by a stand-in process
object (subprocess.Popen inside isolation_service is swapped for the run), so "a job started" means exactly what it
means for the user: isolation_service has an active job. Every started job is cancelled again. Nothing here reads
the add-on's detection rules, so an older checkout is measured the same way (BEFORE).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q26_launch.py -- \
        --root <checkout> [--out result.json]
"""
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82")


class StandInProcess:
    """What subprocess.Popen returns, for a job that never runs: still running until terminated."""

    def __init__(self, *_args, **_kwargs):
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 1

    def wait(self, timeout=None):
        return self.returncode


def make_models(root):
    """{case: path the user picks} for the synthetic models under `root`."""
    root = Path(root)
    plain = root / "Mystery character"
    plain.mkdir(parents=True)
    (plain / "body.fbx").write_bytes(b"Kaydara FBX Binary  \x00")
    (plain / "skin.png").write_bytes(PNG)
    archive = root / "Mystery character.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.write(plain / "body.fbx", "Mystery/body.fbx")
        handle.write(plain / "skin.png", "Mystery/skin.png")
    mmd = root / "MMD model"
    mmd.mkdir()
    (mmd / "Laevatain.pmx").write_bytes(b"PMX \x00\x00\x00\x40")
    (mmd / "tex_body.png").write_bytes(PNG)
    wuwa = root / "WuWa character"
    wuwa.mkdir()
    (wuwa / "R2T1ChangLiMd10011.fbx").write_bytes(b"Kaydara FBX Binary  \x00")
    (wuwa / "T_R2T1ChangLiMd10011Hair_D.png").write_bytes(PNG)
    return {"unknown_folder": plain, "unknown_zip": archive, "pmx_file": mmd / "Laevatain.pmx",
            "wuwa_folder": wuwa}


def press_setup(path):
    """Press Set Up Character for `path` as the file browser hands it over. Returns (operator result, job or None)."""
    import bpy
    from setup_wizard.services.isolation import isolation_service
    kwargs = {"directory": str(path) + os.sep} if Path(path).is_dir() else {"filepath": str(path)}
    try:
        result = sorted(bpy.ops.kyoushvi.setup_character("EXEC_DEFAULT", **kwargs))
    except RuntimeError as error:   # an operator that reports an error raises in background mode
        result = ["ERROR: %s" % str(error).strip().splitlines()[-1]]
    job = isolation_service._ACTIVE_JOB
    return result, (dict(job) if job else None)


def cancel_job():
    import bpy
    from setup_wizard.services.isolation import isolation_service
    if isolation_service._ACTIVE_JOB:
        isolation_service.cancel_job()
    if bpy.app.timers.is_registered(isolation_service._poll_job):
        bpy.app.timers.unregister(isolation_service._poll_job)
    isolation_service._POLL_TIMER_REGISTERED = False


def measure(work):
    """{case: {"result", "started", "game"}} plus the counts the acceptance check reads."""
    import bpy
    from setup_wizard.services.isolation import isolation_service
    models = make_models(Path(work) / "models")
    scene = bpy.context.scene
    real_popen = isolation_service.subprocess.Popen

    def safe_popen(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and "blender" in str(cmd[0]).lower():
            return StandInProcess(cmd, *args, **kwargs)
        return real_popen(cmd, *args, **kwargs)

    isolation_service.subprocess.Popen = safe_popen
    cases = {}
    try:
        for case, path in models.items():
            scene.game_type_dropdown = "GENSHIN_IMPACT"   # the list's first item: what an unpicked game falls to
            result, job = press_setup(path)
            cases[case] = {"result": result, "started": job is not None,
                           "game": job.get("game_type", "") if job else ""}
            cancel_job()
    finally:
        isolation_service.subprocess.Popen = real_popen
    unknown = [case for case in cases if case != "wuwa_folder"]
    return {"cases": cases, "unpicked": len(unknown),
            "started_without_pick": sum(1 for case in unknown if cases[case]["started"]),
            "control_started": cases["wuwa_folder"]["started"] and cases["wuwa_folder"]["game"] == "WUTHERING_WAVES"}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root = Path(argv[argv.index("--root") + 1]) if "--root" in argv else Path(__file__).resolve().parents[3]
    target = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    sys.path.insert(0, str(root))
    work = Path(tempfile.mkdtemp(prefix="q26_launch_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    import addon_utils

    def reraise(error):
        raise error
    addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
    import setup_wizard
    print("INFO add-on from %s" % Path(setup_wizard.__file__).resolve().parent, flush=True)
    found = measure(work)
    print("METRIC q26 %s" % json.dumps(found, sort_keys=True), flush=True)
    if target is not None:
        target.write_text(json.dumps(found, indent=1, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
