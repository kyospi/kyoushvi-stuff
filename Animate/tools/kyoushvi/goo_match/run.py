# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16: run a list of Goo match renders, one headless Blender at a time, never while a run_all gate runs.

    python tools/kyoushvi/goo_match/run.py <jobs.json>

jobs.json: {"out_dir": <folder>, "blender": {"goo": <Goo Engine exe>, "van": <Blender 5.2 exe>},
"files": {"<key>": {"path": <.blend>, "face": <name/regex>, "character": <regex>, "regions": <json>}},
"samples": 64, "jobs": ["goo:<key>:face:f12", "van:<key>:body:vp+std", ...]}
Each job writes <out_dir>/<key>_<camera>_<engine>_<variant>.png (variant '+' and ':' made file-safe) and a log.
A job whose png already exists is skipped (delete it to render again). Spec: docs/kyoushvi/specs/X-16.md.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LOCK_STALE_S = 30 * 60
LOCK_WAIT_S = 15 * 60


def gate_running(self_pid=None):
    """True while a run_all.py gate runs on this machine (no headless Blender beside it: timing tests redden)."""
    command = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
               "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                             timeout=60).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("cannot list processes to look for a run_all gate: %s" % error) from error
    self_pid = os.getpid() if self_pid is None else self_pid
    for line in out.splitlines():
        pid, _, cmd = line.partition("\t")
        if pid.strip() != str(self_pid) and "run_all.py" in cmd:
            return True
    return False


def file_safe(variant):
    return re.sub(r"[^A-Za-z0-9_-]+", "-", variant).strip("-")


def parse_job(job):
    engine, key, camera, variant = job.split(":", 3)
    if engine not in ("goo", "van"):
        raise ValueError("job %r: engine must be goo or van" % job)
    if camera not in ("face", "body", "file"):
        raise ValueError("job %r: camera must be face, body or file" % job)
    return engine, key, camera, variant


def png_name(key, camera, engine, variant):
    return "%s_%s_%s_%s.png" % (key, camera, engine, file_safe(variant))


def command(cfg, job):
    engine, key, camera, variant = parse_job(job)
    f = cfg["files"][key]
    out = Path(cfg["out_dir"]) / png_name(key, camera, engine, variant)
    cmd = [cfg["blender"][engine], "--background", "--factory-startup", f["path"], "--python-exit-code", "1",
           "--python", str(HERE / "render.py"), "--", "--out", str(out), "--camera", camera, "--variant", variant,
           "--samples", str(cfg.get("samples", 64)), "--repo", str(REPO)]
    for opt in ("face", "character", "regions", "res", "notables"):
        if f.get(opt):
            cmd += ["--" + opt, str(f[opt])]
    return out, cmd


class Lock:
    """One headless Blender at a time: a folder made atomically, stale after LOCK_STALE_S."""

    def __init__(self, path, wait=LOCK_WAIT_S):
        self.path = Path(path)
        self.wait = wait

    def __enter__(self):
        start = time.time()
        while True:
            try:
                self.path.mkdir(parents=False)
                (self.path / "pid").write_text(str(os.getpid()))
                return self
            except FileExistsError:
                if time.time() - self.path.stat().st_mtime > LOCK_STALE_S:
                    for child in self.path.iterdir():
                        child.unlink()
                    self.path.rmdir()
                    continue
                if time.time() - start >= self.wait:
                    raise TimeoutError("another headless Blender holds %s" % self.path)
                time.sleep(10)

    def __exit__(self, *exc):
        for child in self.path.iterdir():
            child.unlink()
        self.path.rmdir()


def run(cfg, gate_check=gate_running, runner=subprocess.run):
    out_dir = Path(cfg["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for job in cfg["jobs"]:
        out, cmd = command(cfg, job)
        if out.exists():
            results.append((job, "kept"))
            continue
        if gate_check():
            results.append((job, "refused: a run_all gate is running"))
            continue
        with Lock(out_dir.parent / "blender.lock"):
            log = out.with_suffix(".log")
            with open(log, "w", encoding="utf-8", errors="replace") as handle:
                proc = runner(cmd, stdout=handle, stderr=subprocess.STDOUT, timeout=1800)
        ok = proc.returncode == 0 and out.exists()
        results.append((job, "ok" if ok else "failed (exit %s, see %s)" % (proc.returncode, log.name)))
        print(job, results[-1][1], flush=True)
    return results


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        config = json.load(f)
    done = run(config)
    failed = [r for r in done if r[1] not in ("ok", "kept")]
    for job, state in done:
        print("%-60s %s" % (job, state))
    sys.exit(1 if failed else 0)
