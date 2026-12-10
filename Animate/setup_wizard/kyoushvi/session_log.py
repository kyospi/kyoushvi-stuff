# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Animate's log file: one file per Blender session, rotated by size, the newest sessions kept (P0-13).

    <user config>/animate/logs/animate-20261120-153012-4242.log      this session (date, time, process id)
    <user config>/animate/logs/animate-20261120-153012-4242.1.log    the same session's older lines

One file per session, because two Blender windows open at once would otherwise fight over one file (Windows
cannot rename a file another process has open). A session file that grows past max_bytes is renamed to
``.1.log`` (replacing the previous one) and started again; when the first line is written, all but the
`keep` newest sessions are deleted. Only files this module names are ever deleted.

No bpy here, so plain-Python tests can load it on its own. Folders are made with paths.ensure_dir when
the caller passes it (a junction in the path would make Windows refuse a new folder otherwise).
"""
import datetime
import glob
import os
import re

MAX_BYTES = 1_000_000
KEEP_SESSIONS = 10
_NAME = re.compile(r"^animate-\d{8}-\d{6}-\d+(?:\.1)?\.log$")


class SessionLog:
    def __init__(self, folder, max_bytes=MAX_BYTES, keep=KEEP_SESSIONS, make_dir=None, started=None, pid=None):
        self.folder = folder
        self.max_bytes = max_bytes
        self.keep = keep
        self._make_dir = make_dir
        started = started or datetime.datetime.now()
        self.name = "animate-%s-%d" % (started.strftime("%Y%m%d-%H%M%S"), os.getpid() if pid is None else pid)
        self.path = None       # set once the folder exists
        self.error = ""        # why the last write failed, "" while all is well
        self._handle = None

    # ---- files
    def _open(self):
        if self._handle is not None:
            return self._handle
        folder = self._make_dir(self.folder) if self._make_dir else _plain_make_dir(self.folder)
        first = self.path is None
        self.path = os.path.join(folder, self.name + ".log")
        self._handle = open(self.path, "a", encoding="utf-8", newline="\n")
        if first:
            self.prune()
        return self._handle

    def _rotate(self):
        self.close()
        older = os.path.join(os.path.dirname(self.path), self.name + ".1.log")
        os.replace(self.path, older)

    def write(self, line):
        """Append one line. Returns True, or False with the reason in self.error (never raises)."""
        data = line.rstrip("\n") + "\n"
        try:
            handle = self._open()
            size = os.fstat(handle.fileno()).st_size
            if size and size + len(data.encode("utf-8")) > self.max_bytes:
                self._rotate()   # the line goes to a fresh file; the full one becomes .1.log
                handle = self._open()
            handle.write(data)
            handle.flush()
        except OSError as error:   # a full disk or a locked file must not stop Animate; diagnostics shows it
            self.error = "%s: %s" % (type(error).__name__, error)
            self.close()
            return False
        self.error = ""
        return True

    def close(self):
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def sessions(self):
        """Session names in the folder, newest first."""
        names = set()
        for path in glob.glob(os.path.join(glob.escape(self.folder), "animate-*.log")):
            base = os.path.basename(path)
            if _NAME.match(base):
                names.add(base.split(".")[0])
        return sorted(names, reverse=True)

    def prune(self):
        """Delete the files of all but the `keep` newest sessions (this one always stays). Returns them."""
        removed = []
        others = [name for name in self.sessions() if name != self.name]
        for name in others[max(self.keep - 1, 0):]:
            for suffix in (".log", ".1.log"):
                path = os.path.join(self.folder, name + suffix)
                if os.path.isfile(path):
                    os.remove(path)
                    removed.append(path)
        return removed

    def files(self):
        """This session's files, oldest lines first."""
        if self.path is None:
            return []
        older = os.path.join(os.path.dirname(self.path), self.name + ".1.log")
        return [path for path in (older, self.path) if os.path.isfile(path)]


def _plain_make_dir(folder):
    os.makedirs(folder, exist_ok=True)
    return folder


def format_record(record):
    """One history record (activity.history()) as log lines: time, level, text, then its details indented."""
    if record.get("repeat"):
        return "%s %-7s (again, x%d) %s" % (record["time"], record["level"], record["count"], record["text"])
    lines = ["%s %-7s %s%s" % (record["time"], record["level"], record["text"],
                               "" if record.get("kind", "entry") == "entry" else "  [%s]" % record["kind"])]
    for line in str(record.get("details") or "").splitlines():
        lines.append("    " + line)
    return "\n".join(lines)
