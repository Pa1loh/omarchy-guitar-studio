"""Recording, backing tracks and metronome (all opt-in, all capped)."""
from __future__ import annotations

import json
import math
import os
import signal
import struct
import subprocess
import time
import wave
from pathlib import Path

from .. import paths
from . import pipewire as pw

REC_STATE = paths.RUNTIME / "record.json"
BACK_STATE = paths.RUNTIME / "backing.json"
METRO_STATE = paths.RUNTIME / "metronome.json"


def _alive(state_file: Path) -> dict | None:
    try:
        st = json.loads(state_file.read_text())
        os.kill(st["pid"], 0)
        return st
    except (OSError, ValueError, KeyError):
        state_file.unlink(missing_ok=True)
        return None


def _save(state_file: Path, st: dict) -> None:
    paths.ensure(paths.RUNTIME)
    state_file.write_text(json.dumps(st))


def _stop(state_file: Path) -> dict:
    st = _alive(state_file)
    if not st:
        return {"running": False}
    try:
        os.kill(st["pid"], signal.SIGINT)  # pw-record finalises the file header on SIGINT
        for _ in range(40):
            time.sleep(0.05)
            os.kill(st["pid"], 0)
        os.kill(st["pid"], signal.SIGTERM)
    except OSError:
        pass
    state_file.unlink(missing_ok=True)
    st["running"] = False
    return st


# ------------------------------------------------------------------------ recording
def record_start(cfg: dict, fmt: str = "wav", source: str | None = None, name: str | None = None) -> dict:
    if _alive(REC_STATE):
        raise RuntimeError("already recording")
    if fmt not in ("wav", "flac"):
        raise ValueError("format must be wav or flac")
    src = source or cfg.get("input") or (pw.auto_input().name if pw.auto_input() else None)
    if not src:
        raise RuntimeError("no guitar input to record")
    paths.ensure(paths.RECORDINGS)
    out = paths.RECORDINGS / f"{name or 'take'}-{paths.stamp()}.{fmt}"
    proc = subprocess.Popen(["pw-record", "--target", src, "--rate", "48000", "--channels", "1",
                             "--format", "s24", str(out)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    st = {"pid": proc.pid, "file": str(out), "source": src, "started": time.time()}
    _save(REC_STATE, st)
    paths.log("record.start", file=str(out))
    return {"running": True, **st}


def record_stop() -> dict:
    st = _stop(REC_STATE)
    if st.get("file"):
        st["seconds"] = round(time.time() - st.get("started", time.time()), 1)
        paths.log("record.stop", file=st["file"])
    return st


def record_status() -> dict:
    st = _alive(REC_STATE)
    if not st:
        return {"running": False}
    return {"running": True, **st, "elapsed": round(time.time() - st["started"], 1)}


def recordings() -> list[dict]:
    if not paths.RECORDINGS.exists():
        return []
    return [{"file": str(p), "bytes": p.stat().st_size, "modified": int(p.stat().st_mtime)}
            for p in sorted(paths.RECORDINGS.glob("*.*"), reverse=True) if p.suffix in (".wav", ".flac")]


# ------------------------------------------------------------------------ backing tracks
def _output(cfg: dict, output: str | None) -> str | None:
    if output or cfg.get("output"):
        return output or cfg["output"]
    j = pw.auto_output()
    return j.name if j else None  # None -> PipeWire default sink (global output is not changed)


def _not_after_panic(started: float) -> None:
    """A PANIC that happened while this command was preparing (e.g. rendering the click track) wins."""
    from .. import jobs
    if jobs.cancel_epoch() >= started:
        raise jobs.Cancelled("playback not started: PANIC was pressed")


def backing_play(cfg: dict, file: str, volume: float | None = None, output: str | None = None) -> dict:
    started = time.time()
    if not Path(file).is_file():
        raise FileNotFoundError(file)
    backing_stop()
    vol = min(float(volume if volume is not None else cfg.get("backing_volume", 15)), float(cfg.get("backing_cap", 20)))
    args = ["pw-play", "--volume", f"{vol / 100:.3f}", "-P", "node.name=ogs.backing media.role=Music"]
    tgt = _output(cfg, output)
    if tgt:
        args += ["--target", tgt]
    _not_after_panic(started)
    proc = subprocess.Popen(args + [file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    st = {"pid": proc.pid, "file": file, "volume": vol, "output": tgt, "started": time.time()}
    _save(BACK_STATE, st)
    paths.log("backing.play", file=file, volume=vol)
    return {"running": True, **st}


def backing_stop() -> dict:
    st = _alive(BACK_STATE)
    if not st:
        return {"running": False}
    try:
        os.kill(st["pid"], signal.SIGTERM)
    except OSError:
        pass
    BACK_STATE.unlink(missing_ok=True)
    return {"running": False, "stopped": st.get("file")}


def backing_volume(cfg: dict, percent: float) -> dict:
    vol = min(float(percent), float(cfg.get("backing_cap", 20)))
    if _alive(BACK_STATE) and pw.find("ogs.backing"):
        pw.set_volume("ogs.backing", vol / 100)
    return {"volume": vol}


def backing_status() -> dict:
    st = _alive(BACK_STATE)
    if not st:
        return {"running": False}
    return {"running": True, **st, "position": round(time.time() - st["started"], 1)}


# ------------------------------------------------------------------------ metronome
def click_track(bpm: float, beats: int = 4, bars: int = 64, accent: bool = True) -> Path:
    rate = 48000
    spb = int(rate * 60 / bpm)
    out = paths.RUNTIME / f"metronome-{int(bpm)}-{beats}.wav"
    if out.exists():
        return out
    paths.ensure(paths.RUNTIME)
    click_len = int(rate * 0.03)

    def beat(f: float, amp: float) -> bytes:
        click = b"".join(struct.pack("<h", int(amp * (1 - i / click_len) ** 3 * math.sin(2 * math.pi * f * i / rate) * 32767))
                         for i in range(click_len))
        return click + b"\x00\x00" * (spb - click_len)
    hi_beat, lo_beat = beat(1760.0, 0.5), beat(1320.0, 0.35)
    bar = (hi_beat if accent else lo_beat) + lo_beat * (beats - 1)
    frames = bar * bars
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return out


def metronome_start(cfg: dict, bpm: float, beats: int = 4, volume: float | None = None, output=None) -> dict:
    started = time.time()
    if not 20 <= bpm <= 300:
        raise ValueError("bpm must be between 20 and 300")
    metronome_stop()
    wav = click_track(bpm, beats)
    vol = min(float(volume if volume is not None else cfg.get("backing_volume", 15)), float(cfg.get("backing_cap", 20)))
    args = ["pw-play", "--volume", f"{vol / 100:.3f}", "-P", "node.name=ogs.metronome"]
    tgt = _output(cfg, output)
    if tgt:
        args += ["--target", tgt]
    _not_after_panic(started)
    proc = subprocess.Popen(args + [str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    _save(METRO_STATE, {"pid": proc.pid, "bpm": bpm, "beats": beats, "volume": vol})
    return {"running": True, "bpm": bpm, "beats": beats, "volume": vol}


def metronome_status() -> dict:
    st = _alive(METRO_STATE)
    return {"running": bool(st), **(st or {})}


AUDIO_EXT = (".wav", ".flac", ".mp3", ".ogg", ".opus", ".m4a")


def backing_dirs() -> list[Path]:
    return [Path.home() / "Music" / "Backing", Path.home() / "Music" / "backing", paths.DATA / "backing"]


def backing_list(limit: int = 200) -> dict:
    """Audio files the user put in ~/Music/Backing (or the app's data dir). Never scans elsewhere."""
    files = []
    for d in backing_dirs():
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.suffix.lower() in AUDIO_EXT and p.is_file():
                    files.append({"file": str(p), "name": p.stem, "dir": str(d), "bytes": p.stat().st_size})
    return {"dirs": [str(d) for d in backing_dirs()], "files": files[:limit]}


def metronome_stop() -> dict:
    st = _alive(METRO_STATE)
    if st:
        try:
            os.kill(st["pid"], signal.SIGTERM)
        except OSError:
            pass
    METRO_STATE.unlink(missing_ok=True)
    return {"running": False}
