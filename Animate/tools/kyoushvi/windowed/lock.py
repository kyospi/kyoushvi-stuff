# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Shared atomic GPU lock (E:/Keshii/Dev/wt/.gpu.lock) for windowed and render runs.

One 4 GB RTX 3050 is shared by parallel lanes and Kyoushvi's own Blender session. Every windowed
Blender invocation must acquire this directory lock via os.mkdir before starting and remove it
via os.rmdir in a finally block. Locks older than 45 minutes are treated as stale and reclaimed;
long holds refresh the lock's mtime every 2 minutes on a daemon heartbeat thread.
"""
import os
import threading
import time
from pathlib import Path

DEFAULT_LOCK_PATH = Path(r"E:\Keshii\Dev\wt\.gpu.lock")
LOCK_ENV = "ANIMATE_GPU_LOCK"
DEFAULT_STALE_SECONDS = 45 * 60.0
DEFAULT_POLL_SECONDS = 10.0
DEFAULT_HEARTBEAT_SECONDS = 120.0


def default_lock_path(explicit=None):
    """Resolve the GPU lock path from an explicit argument, ANIMATE_GPU_LOCK, or the default path."""
    if explicit is not None and str(explicit).strip():
        return Path(explicit)
    env_path = os.environ.get(LOCK_ENV, "").strip()
    if env_path:
        return Path(env_path)
    return DEFAULT_LOCK_PATH


class GpuLock:
    """Context manager for the atomic directory-based GPU lock."""

    def __init__(
        self,
        lock_path=None,
        *,
        timeout_s=1800.0,
        poll_s=DEFAULT_POLL_SECONDS,
        stale_s=DEFAULT_STALE_SECONDS,
        heartbeat_s=DEFAULT_HEARTBEAT_SECONDS,
    ):
        self.path = default_lock_path(lock_path)
        self.timeout_s = float(timeout_s)
        self.poll_s = float(poll_s)
        self.stale_s = float(stale_s)
        self.heartbeat_s = float(heartbeat_s)
        self._held = False
        self._stop_event = threading.Event()
        self._heartbeat_thread = None

    @property
    def held(self):
        return self._held

    def _try_reclaim_stale(self):
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return
        age = time.time() - stat.st_mtime
        if age > self.stale_s:
            try:
                os.rmdir(self.path)
            except OSError:
                return

    def touch(self):
        """Refresh the lock directory's mtime so another lane never mistakes a long run for stale."""
        if self._held and self.path.is_dir():
            try:
                os.utime(self.path, None)
            except OSError as exc:
                print("gpu_lock: could not refresh %s: %s" % (self.path, exc), flush=True)

    def _heartbeat_loop(self):
        while not self._stop_event.wait(self.heartbeat_s):
            self.touch()

    def acquire(self):
        if self._held:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout_s
        while True:
            try:
                os.mkdir(self.path)
                self._held = True
                self._stop_event.clear()
                if self.heartbeat_s > 0:
                    self._heartbeat_thread = threading.Thread(
                        target=self._heartbeat_loop, name="animate-gpu-lock-heartbeat", daemon=True
                    )
                    self._heartbeat_thread.start()
                return self
            except FileExistsError:
                self._try_reclaim_stale()
                if time.monotonic() >= deadline:
                    raise TimeoutError("Timed out after %.1f s waiting for GPU lock %s" % (self.timeout_s, self.path))
                time.sleep(min(self.poll_s, max(0.01, deadline - time.monotonic())))

    def release(self):
        if not self._held:
            return
        self._stop_event.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=2.0)
            self._heartbeat_thread = None
        try:
            if self.path.is_dir():
                os.rmdir(self.path)
        finally:
            self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, _exc_type, _exc, _tb):
        self.release()
        return False
