# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Folder creation that is safe when the add-on is installed through a junction.

Kyoushvi's development install is a junction in Blender's user add-ons folder that points
at the repository. On that machine Windows refuses "create new" requests (a new folder, an
exclusive new file) whose path passes through a junction inside "%APPDATA%/Blender
Foundation": they fail with WinError 183 although nothing exists at the target. The same
target is fine through its real path (evidence: docs/kyoushvi/specs/F0.1.md), so anything
created inside the add-on folder has to be created on the real path.
"""
import os


def ensure_dir(path):
    """Create the folder `path` (and missing parents) on its real path; return that path.

    Raises OSError when the folder cannot be created, so the caller can report it.
    """
    real = os.path.realpath(path)
    os.makedirs(real, exist_ok=True)
    return real
