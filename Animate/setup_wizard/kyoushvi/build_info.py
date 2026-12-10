# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Which build of Animate is running: one id for About, the Setup Report and Copy Debug Info (ROADMAP-10 P0-01).

- A release zip made by tools/kyoushvi/release.py carries ``setup_wizard/_build.py`` (version, commit,
  ``git describe``, date). Its id is ``<version>-<short commit>``, the same text as the zip's name
  ``animate-<version>-<short commit>.zip``.
- A working copy (the junction install, a worktree) has no _build.py. Its id is ``dev <short commit>``, read
  from the .git folder's files (no git process is started), or plain ``dev`` when there is no git checkout.
  "dev" says the files on disk may differ from that commit.

No bpy here, so plain-Python tests can load this file on its own. Spec: docs/kyoushvi/specs/P0-01.md.
"""
import ast
import importlib.util
import os

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))   # .../setup_wizard
BUILD_FILE = "_build.py"
RELEASE, DEV = "release", "dev"
SHORT = 7   # characters of a commit id, as git prints them

_cached = None


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read().strip()


def version(package_dir=PACKAGE_DIR):
    """bl_info's version as "0.9.0", read from the package's __init__.py without importing it."""
    tree = ast.parse(_read(os.path.join(package_dir, "__init__.py")))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "bl_info" for t in node.targets):
            info = ast.literal_eval(node.value)
            return ".".join(str(part) for part in info["version"])
    raise ValueError("no bl_info in %s" % package_dir)


def git_dir(start):
    """The .git folder of the checkout holding `start` (a worktree's own folder for a worktree), or None."""
    folder = os.path.realpath(start)
    while True:
        dot_git = os.path.join(folder, ".git")
        if os.path.isdir(dot_git):
            return dot_git
        if os.path.isfile(dot_git):   # a worktree: "gitdir: <path>"
            text = _read(dot_git)
            if text.startswith("gitdir:"):
                target = text[len("gitdir:"):].strip()
                return os.path.realpath(os.path.join(folder, target))
            return None
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def _common_dir(gitdir):
    """Where refs live: the main .git folder (a worktree points to it in its 'commondir' file)."""
    path = os.path.join(gitdir, "commondir")
    if os.path.isfile(path):
        return os.path.realpath(os.path.join(gitdir, _read(path)))
    return gitdir


def _packed_ref(common, ref):
    path = os.path.join(common, "packed-refs")
    if not os.path.isfile(path):
        return None
    for line in _read(path).splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == ref and not line.startswith(("#", "^")):
            return parts[0]
    return None


def head_commit(start):
    """The full commit id checked out where `start` is, from git's files; None outside a git checkout.

    Raises OSError when the .git files are there but cannot be read.
    """
    gitdir = git_dir(start)
    if gitdir is None:
        return None
    head = _read(os.path.join(gitdir, "HEAD"))
    if not head.startswith("ref:"):
        return head or None   # a detached HEAD holds the commit itself
    ref = head[len("ref:"):].strip()
    common = _common_dir(gitdir)
    for folder in (gitdir, common):
        path = os.path.join(folder, *ref.split("/"))
        if os.path.isfile(path):
            return _read(path) or None
    return _packed_ref(common, ref)


def _load_stamp(package_dir):
    path = os.path.join(package_dir, BUILD_FILE)
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("animate_build_stamp", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stamp = getattr(module, "BUILD", None)
    if not isinstance(stamp, dict) or not stamp.get("commit"):
        raise ValueError("%s has no BUILD with a commit" % path)
    return stamp


def build(package_dir=PACKAGE_DIR):
    """Everything known about this build, as a dict (JSON-ready)."""
    stamp = _load_stamp(package_dir)
    if stamp is not None:
        info = dict(stamp)
        info["channel"] = RELEASE
        info["short"] = info.get("short") or info["commit"][:SHORT]
        info["id"] = "%s-%s" % (info.get("version") or version(package_dir), info["short"])
        return info
    info = {"channel": DEV, "version": version(package_dir), "folder": package_dir}
    try:
        commit = head_commit(package_dir)
    except OSError as error:   # .git is there but unreadable: the id says plain "dev", the reason stays here
        commit, info["git_error"] = None, str(error)
    info.update(commit=commit, short=commit[:SHORT] if commit else None,
                id="dev %s" % commit[:SHORT] if commit else "dev")
    return info


def current():
    """build() of the running add-on, read once per Blender session."""
    global _cached
    if _cached is None:
        _cached = build()
    return _cached


def build_id():
    """The one-line id shown in About, the Setup Report and the debug report: "0.9.0-1a2b3c4" or "dev 1a2b3c4"."""
    return current()["id"]


def stamp_source(info):
    """The text of a _build.py for `info` (release.py writes it into the zip)."""
    lines = [
        "# Written by tools/kyoushvi/release.py: which build this zip is. Not in git.",
        "BUILD = {",
    ]
    for key in sorted(info):
        lines.append("    %r: %r," % (key, info[key]))
    lines.append("}")
    return "\n".join(lines) + "\n"
