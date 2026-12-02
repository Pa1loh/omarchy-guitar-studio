"""Tone automation by timestamp.

Timeline file (plain text, one cue per line, '#' comments):

    # song: Example
    00:00  A
    00:45  tone:my-distortion
    02:10  B
    03:15  A

A cue target is a preset slot (A/B/C, applied as the live edit target) or ``tone:<id>``
from the library (applied as volatile live edits).  The clock is either the local monotonic
clock started with the backing track, or an MPRIS player's position (``playerctl``).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import time
from dataclasses import dataclass

CUE = re.compile(r"^\s*(?:(\d+):)?(\d{1,2}):(\d{2}(?:\.\d+)?)\s*[-—]?\s*(.+?)\s*$")


@dataclass
class Cue:
    at: float
    target: str
    label: str

    def to_dict(self):
        m, s = divmod(self.at, 60)
        return {"at": self.at, "time": f"{int(m):02d}:{s:05.2f}", "target": self.target, "label": self.label}


def parse(text: str) -> list[Cue]:
    cues = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = CUE.match(line)
        if not m:
            raise ValueError(f"line {n}: expected 'MM:SS target', got {line!r}")
        h, mi, s, rest = m.groups()
        at = int(h or 0) * 3600 + int(mi) * 60 + float(s)
        target = rest.split()[0]
        label = rest[len(target):].strip() or target
        if not (re.fullmatch(r"[ABCabc]", target) or target.startswith("tone:")):
            # free text like "Clean" maps to a library tone with that name
            target = "tone:" + target
        cues.append(Cue(at, target.upper() if len(target) == 1 else target, label))
    cues.sort(key=lambda c: c.at)
    return cues


def mpris_position(player: str | None = None) -> float | None:
    if not shutil.which("playerctl"):
        return None
    args = ["playerctl"] + (["-p", player] if player else []) + ["position"]
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=2)
        return float(out.stdout.strip()) if out.returncode == 0 else None
    except (ValueError, subprocess.SubprocessError):
        return None


def run(cues: list[Cue], apply, clock: str = "local", player: str | None = None, start_at: float = 0.0,
        on_event=None, stop=lambda: False) -> None:
    """Fire ``apply(cue)`` for every cue as the clock passes it. Seeks backwards re-apply the active cue."""
    t0 = time.monotonic() - start_at
    fired = -1
    while not stop():
        now = (mpris_position(player) if clock == "mpris" else time.monotonic() - t0)
        if now is None:
            time.sleep(0.5)
            continue
        idx = -1
        for i, c in enumerate(cues):
            if c.at <= now:
                idx = i
        if idx != fired and idx >= 0:
            apply(cues[idx])
            if on_event:
                on_event({"position": round(now, 2), **cues[idx].to_dict()})
            fired = idx
        if clock == "local" and idx == len(cues) - 1:
            return
        time.sleep(0.1)
