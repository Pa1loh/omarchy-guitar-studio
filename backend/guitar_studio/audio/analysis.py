"""Signal meter and chromatic tuner.

Audio is tapped read-only with ``pw-record --raw`` from the guitar source; nothing here sits
in the real-time monitoring path.  numpy is used when present (Arch: python-numpy).
"""
from __future__ import annotations

import array
import json
import math
import subprocess
import sys
import time

RATE = 48000
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
STANDARD = [("E2", 82.41), ("A2", 110.00), ("D3", 146.83), ("G3", 196.00), ("B3", 246.94), ("E4", 329.63)]

try:
    import numpy as np  # noqa: F401
except ImportError:  # pragma: no cover
    np = None


def tap(node_name: str) -> subprocess.Popen:
    return subprocess.Popen(
        ["pw-record", "--target", node_name, "--rate", str(RATE), "--channels", "1", "--format", "s16",
         "--raw", "-", "-P", "node.name=ogs.tap node.dont-fallback=true node.dont-reconnect=true"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def levels(samples) -> dict:
    if np is not None:
        x = np.asarray(samples, dtype=np.float64) / 32768.0
        peak = float(np.max(np.abs(x))) if x.size else 0.0
        rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
    else:
        peak = max((abs(s) for s in samples), default=0) / 32768.0
        rms = math.sqrt(sum(s * s for s in samples) / max(1, len(samples))) / 32768.0
    db = lambda v: round(20 * math.log10(v), 1) if v > 1e-6 else -120.0  # noqa: E731
    return {"peak": round(peak, 4), "peak_db": db(peak), "rms_db": db(rms), "clip": peak >= 0.989}


def note_for(freq: float, a4: float = 440.0) -> dict:
    n = 12 * math.log2(freq / a4) + 69
    m = int(round(n))
    cents = round((n - m) * 100, 1)
    name = NOTES[m % 12] + str(m // 12 - 1)
    nearest = min(STANDARD, key=lambda s: abs(1200 * math.log2(freq / s[1])))
    return {"freq": round(freq, 2), "note": name, "cents": cents, "in_tune": abs(cents) <= 5,
            "string": nearest[0], "string_cents": round(1200 * math.log2(freq / nearest[1]), 1)}


def detect_pitch(samples, rate: int = RATE, fmin: float = 60.0, fmax: float = 1400.0) -> float | None:
    """Normalised autocorrelation (YIN-style CMNDF) via FFT. Requires numpy."""
    if np is None:
        return None
    x = np.asarray(samples, dtype=np.float64)
    x = x - x.mean()
    if np.sqrt(np.mean(x * x)) < 120:  # ~ -50 dBFS: too quiet
        return None
    n = len(x)
    tau_min, tau_max = int(rate / fmax), min(int(rate / fmin), n // 2)
    f = np.fft.rfft(x, 2 * n)
    acf = np.fft.irfft(f * np.conj(f))[:n]
    energy = np.cumsum(x * x)
    e0 = energy[-1]
    taus = np.arange(1, tau_max + 1)
    # d(tau) = sum (x_j - x_{j+tau})^2 = E[0, n-tau) + E[tau, n) - 2 acf(tau)
    d = energy[n - taus - 1] + (e0 - energy[taus - 1]) - 2 * acf[taus]
    d = np.concatenate(([0.0], d))
    cmndf = np.ones_like(d)
    cs = np.cumsum(d[1:])
    cmndf[1:] = d[1:] * np.arange(1, len(d)) / np.where(cs == 0, 1, cs)
    tau = None
    for t in range(tau_min, tau_max):
        if cmndf[t] < 0.15:
            while t + 1 < tau_max and cmndf[t + 1] < cmndf[t]:
                t += 1
            tau = t
            break
    if tau is None:
        return None
    if 1 <= tau < len(cmndf) - 1:  # parabolic interpolation
        a, b, c = cmndf[tau - 1], cmndf[tau], cmndf[tau + 1]
        denom = a - 2 * b + c
        tau = tau + (0.5 * (a - c) / denom if denom else 0.0)
    return rate / tau


def _blocks(proc, frames: int):
    need = frames * 2
    while True:
        buf = proc.stdout.read(need)
        if not buf or len(buf) < need:
            return
        a = array.array("h")
        a.frombytes(buf)
        yield a


def stream(node_name: str, mode: str, seconds: float | None = None, interval: float = 0.1) -> int:
    """Print one JSON object per block on stdout (consumed by the QML panel)."""
    proc = tap(node_name)
    frames = int(RATE * interval) if mode == "meter" else 4096
    t0 = time.monotonic()
    held_clip = 0.0
    try:
        for block in _blocks(proc, frames):
            out = levels(block)
            if out["clip"]:
                held_clip = time.monotonic()
            out["clip_hold"] = time.monotonic() - held_clip < 1.5
            if mode == "tuner":
                f = detect_pitch(block)
                out["pitch"] = note_for(f) if f else None
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
            if seconds and time.monotonic() - t0 >= seconds:
                break
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        proc.terminate()
    return 0
