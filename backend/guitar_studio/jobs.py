"""Cancellable long-running jobs (Latency Lab, benchmark, Bluetooth optimizer, playback starts).

PANIC must stop *everything* this app does with audio, including CLI processes that are in the
middle of a multi-step procedure and would otherwise start the next test burst a second later.

Mechanism (no daemon needed):
  * every long job registers ``$RUNTIME/jobs/<pid>.json`` and installs a SIGTERM handler that raises
    :class:`Cancelled`, so its ``finally`` blocks stop the players/recorders it spawned;
  * :func:`cancel_all` (called by ``guitar-studio panic``) writes a cancel epoch and SIGTERMs every
    registered job;
  * before spawning *any* new playback a job calls :meth:`Job.check`, which raises if a panic
    happened after the job started - so a cancelled job can never start a new sound, even if the
    signal was missed.
"""
from __future__ import annotations

import json
import os
import signal
import time
from contextlib import contextmanager

from . import paths

JOBS = paths.RUNTIME / "jobs"
CANCEL = paths.RUNTIME / "cancel-epoch"


class Cancelled(RuntimeError):
    """The job was cancelled by PANIC; nothing new may be played."""


def cancel_epoch() -> float:
    try:
        return float(CANCEL.read_text().strip() or 0)
    except (OSError, ValueError):
        return 0.0


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def running() -> list[dict]:
    out = []
    if not JOBS.exists():
        return out
    for f in JOBS.glob("*.json"):
        try:
            j = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if _alive(int(j.get("pid", 0))):
            out.append(j)
        else:
            f.unlink(missing_ok=True)
    return out


def cancel_all(reason: str = "panic") -> list[dict]:
    """Record the cancel epoch first (so nothing new starts), then signal every running job."""
    paths.ensure(paths.RUNTIME)
    CANCEL.write_text(f"{time.time():.6f}")
    stopped = []
    for j in running():
        pid = int(j["pid"])
        if pid == os.getpid():
            continue
        try:
            os.kill(pid, signal.SIGTERM)
            stopped.append({"kind": j.get("kind"), "pid": pid})
        except ProcessLookupError:
            pass
    paths.log("jobs.cancel", reason=reason, stopped=[s["kind"] for s in stopped])
    return stopped


class Job:
    def __init__(self, kind: str):
        self.kind = kind
        self.started = time.time()
        self.file = JOBS / f"{os.getpid()}.json"

    def cancelled(self) -> bool:
        return cancel_epoch() >= self.started

    def check(self) -> None:
        if self.cancelled():
            raise Cancelled(f"{self.kind} cancelled by PANIC")


@contextmanager
def job(kind: str):
    """Register the current process as a cancellable job for the duration of the block."""
    j = Job(kind)
    paths.ensure(JOBS)
    j.file.write_text(json.dumps({"pid": os.getpid(), "kind": kind, "started": j.started}))

    def on_term(signum, frame):
        raise Cancelled(f"{kind} cancelled by PANIC")
    prev = signal.signal(signal.SIGTERM, on_term) if _main_thread() else None
    try:
        yield j
    finally:
        if prev is not None:
            signal.signal(signal.SIGTERM, prev)
        j.file.unlink(missing_ok=True)


def _main_thread() -> bool:
    import threading
    return threading.current_thread() is threading.main_thread()
