"""Labelled demo snapshots for visual QA without hardware.

Every snapshot carries ``"demo": <scenario>`` and the panel shows a DEMO badge and refuses to run
hardware actions while it is set.  Nothing here touches MIDI, PipeWire, BlueZ or the speaker; numbers
are illustrative and must never be quoted as measurements.
"""
from __future__ import annotations

import copy
import time

from .cubebaby.variants import BY_KEY

SCENARIOS = ("studio", "offline", "error", "lab")

_SAVED = {
    "A": {"type": 2, "gain": 3, "tone": 6, "volume": 60, "cabinet": 2, "reverb": 3, "modulation": 0, "time": 12,
          "feedback": 20, "mix": 15, "cab_on": 1, "mod_on": 0, "amp_on": 1},
    "B": {"type": 5, "gain": 6, "tone": 7, "volume": 58, "cabinet": 4, "reverb": 4, "modulation": 3, "time": 22,
          "feedback": 35, "mix": 25, "cab_on": 1, "mod_on": 1, "amp_on": 1},
    "C": {"type": 7, "gain": 7, "tone": 8, "volume": 55, "cabinet": 6, "reverb": 6, "modulation": 5, "time": 28,
          "feedback": 48, "mix": 32, "cab_on": 1, "mod_on": 1, "amp_on": 1},
}
_TONES = [
    ("Glass Clean", "", "", "clean", ["clean", "chords"], True, "A"),
    ("Sandman Rhythm", "Metallica", "Enter Sandman", "metal", ["rhythm", "palm-mute"], True, "C"),
    ("Numb Solo", "Pink Floyd", "Comfortably Numb", "classic rock", ["lead", "delay"], True, "B"),
    ("Blues Edge", "", "", "blues", ["crunch"], False, "B"),
    ("Ambient Swells", "", "", "ambient", ["reverb", "pad"], False, "A"),
    ("Back in Black", "AC/DC", "Back in Black", "hard rock", ["crunch", "rhythm"], False, "B"),
]


def _tones(variant: str) -> list[dict]:
    out = []
    for i, (name, artist, song, genre, tags, fav, base) in enumerate(_TONES):
        out.append({"format": "ogs-tone/1", "id": f"demo-{i}", "name": name, "artist": artist, "song": song,
                    "genre": genre, "tags": tags, "favorite": fav, "variant": variant, "source": "demo",
                    "pedal": dict(_SAVED[base]), "linux_fx": {}, "notes": "", "created": "2026-12-01T20:00:00",
                    "updated": "2026-12-01T20:00:00"})
    return out


def _fx(on: tuple[str, ...] = ()) -> dict:
    fx = {"gate": {"enabled": False, "threshold_db": -50, "release_s": 0.08},
          "drive": {"enabled": False, "amount": 0.4, "tone_hz": 5500},
          "eq": {"enabled": False, "low_db": 0.0, "mid_db": -2.0, "mid_hz": 750, "high_db": -1.0},
          "cab": {"enabled": False, "ir": None},
          "delay": {"enabled": False, "time_ms": 380, "mix": 0.25},
          "reverb": {"enabled": False, "seconds": 1.6, "mix": 0.2}}
    for k in on:
        fx[k]["enabled"] = True
    return fx


def _sink(desc: str, transport: str, codec: str | None, rate: int) -> dict:
    return {"node": f"demo.{transport}", "description": desc, "transport": transport, "codec": codec,
            "rate": rate, "state": "running"}


def _lat(median: float, p95: float, jitter: float, n: int = 10) -> dict:
    return {"mean": median, "median": median, "p95": p95, "min": round(median - jitter, 2), "max": p95,
            "jitter_std": jitter, "jitter_p95_minus_median": round(p95 - median, 2), "n": n}


def snapshot(scenario: str, cfg: dict, version: str) -> dict:
    if scenario not in SCENARIOS:
        scenario = "studio"
    v = BY_KEY["guitar"]
    live = copy.deepcopy(_SAVED)
    live["B"].update({"gain": 7, "mix": 30})
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    usb = _sink("JBL Boombox 4 (USB-C audio)", "usb", None, 48000)
    bt = _sink("JBL Boombox 4", "bluetooth", "aac", 44100)
    st = {
        "version": version, "demo": scenario, "errors": {},
        "config": {"volume": 14, "volume_cap": 20, "latency": 128, "slot": "B", "input": None, "output": None,
                   "backing_volume": 12, "backing_cap": 20, "amp_type_labels": {"2": "Clean", "5": "Crunch", "7": "High gain"},
                   "slot_names": {"A": "Glass Clean", "B": "Numb Solo", "C": "Sandman"},
                   "ui_theme": cfg.get("ui_theme", "omarchy"), "demo_mode": scenario, "simulate_pedal": None,
                   "jbl_auto_bluetooth": True},
        "monitor": {"running": True, "phase": "running", "volume": 14, "target_volume": 14,
                    "input": "Cube Baby (USB)", "output": "demo.usb",
                    "measured_latency": {"quantum": 128, "rate": 48000, "ms": 2.67, "busy": "11us", "errors": 0},
                    "fx": ["gate", "eq", "reverb"]},
        "jbl": {"usb": {"present": True, "usb_revision": "1.05"},
                "bluetooth": {"paired": True, "name": "JBL Boombox 4", "connected": True, "battery": 78,
                              "battery_source": "bluez"},
                "mode": "usb-audio", "safe_mode": True, "unsupported": []},
        "record": {"running": True, "file": "~/Music/Guitar Studio/take-demo.wav", "elapsed": 42.0},
        "metronome": {"running": True, "bpm": 96, "beats": 4, "volume": 10},
        "backing": {"running": False},
        "recordings": [{"file": f"~/Music/Guitar Studio/take-2026120{i}-demo.wav", "bytes": 4_800_000 * i,
                        "modified": 1796200000 - i * 3600} for i in (1, 2, 3)],
        "jobs": [],
        "transport": {"preference": "auto", "auto_bluetooth_fallback": True,
                      "available": {"usb": usb, "bluetooth": bt},
                      "selected": {"transport": "usb", "sink": usb}, "monitor_running": True,
                      "active": {"linked_to": [usb], "duplicates": False, "transport": "usb"},
                      "profile": "performance"},
        "profile": "performance",
        "bt_optimized": {"codec": "aac", "quantum": 256, "median_ms": 168.4, "p95_ms": 175.0, "when": now},
        "latency_results": [
            {"when": now, "transport": "usb", "codec": None, "quantum": 128, "latency_ms": _lat(9.8, 10.4, 0.3),
             "detected": 10, "bursts": 10, "label": "demo"},
            {"when": now, "transport": "bluetooth", "codec": "aac", "quantum": 256, "latency_ms": _lat(168.4, 175.0, 3.1),
             "detected": 10, "bursts": 10, "label": "demo"},
            {"when": now, "transport": "bluetooth", "codec": "sbc", "quantum": 256, "latency_ms": _lat(191.2, 204.9, 5.8),
             "detected": 9, "bursts": 10, "label": "demo"}],
        "lab_mic": "FIFINE K669 Microphone (demo)",
        "fx": _fx(("gate", "eq", "reverb")),
        "pedal": {"connected": True, "mock": False, "variant": v.to_dict(), "chip_id": "0x4F06", "loopback": True,
                  "live": live, "saved": copy.deepcopy(_SAVED), "live_source": "estimated", "modified": ["B"],
                  "read_retries": 0},
        "inputs": [{"name": "demo.cube", "description": "Cube Baby USB audio", "class": "Audio/Source", "role": "cubebaby",
                    "state": "running", "transport": "usb", "codec": None, "rate": 48000, "channels": 1, "api": "alsa"}],
        "outputs": [{"name": "demo.usb", "description": usb["description"], "class": "Audio/Sink", "role": "jbl",
                     "state": "running", "transport": "usb", "codec": None, "rate": 48000, "channels": 2, "api": "alsa"}],
        "auto_input": "demo.cube", "auto_output": "demo.usb",
        "tones": _tones("guitar"), "setlists": [],
        "demo_extras": {
            "codecs": {"pipewire_codec_plugins": ["aac", "aptx", "faststream", "lc3", "lc3plus", "ldac", "opus", "sbc"],
                       "connected": True, "active": "aac", "active_profile": "a2dp-sink-aac",
                       "offered_by_speaker": [{"codec": "sbc", "available": "yes"}, {"codec": "aac", "available": "yes"}],
                       "le_audio": {"host": {"chipset": "Intel AX211", "controller_cis_central": True,
                                             "bluez_version": "5.86", "bluez_bap_enabled": False},
                                    "lc3_unicast_possible": False,
                                    "blockers": ["BlueZ exposes no BAP/PACS endpoint (LE Audio not enabled in bluetoothd)",
                                                 "the JBL does not advertise any LE Audio service (PACS/ASCS)"]}},
            "irs": [{"slot": i, "empty": i > 5, "valid": i <= 5, "factory": i < 4, "distance": 0.52 + i * 0.04,
                     "peak": 0.9, "energy_ms": 4.1 + i * 0.3} for i in range(8)],
            "backing": {"dirs": ["~/Music/Backing"], "files": [
                {"file": "~/Music/Backing/blues-shuffle-A-90bpm.flac", "name": "blues-shuffle-A-90bpm"},
                {"file": "~/Music/Backing/rock-groove-E-120bpm.wav", "name": "rock-groove-E-120bpm"},
                {"file": "~/Music/Backing/ballad-D-70bpm.ogg", "name": "ballad-D-70bpm"}]},
        },
    }
    if scenario == "offline":
        st["monitor"] = {"running": False}
        st["record"] = {"running": False}
        st["metronome"] = {"running": False}
        st["jbl"] = {"usb": {"present": False}, "bluetooth": {"paired": True, "name": "JBL Boombox 4", "connected": False,
                                                              "battery": None}, "mode": "not-connected", "safe_mode": True}
        st["transport"].update({"available": {"usb": None, "bluetooth": None}, "selected": {"transport": None, "sink": None},
                                "monitor_running": False, "active": None})
        st["pedal"] = {"connected": False, "mock": False}
        st["lab_mic"] = None
        st["inputs"], st["outputs"] = [], []
        st["latency_results"] = []
        st["demo_extras"]["codecs"].update({"connected": False, "active": None, "offered_by_speaker": []})
    elif scenario == "error":
        st["monitor"] = {"running": True, "phase": "waiting-device", "volume": 0, "target_volume": 14,
                         "input": "Cube Baby (USB)", "output": "demo.usb"}
        st["pedal"] = {"connected": True, "mock": False, "error": "no reply from pedal for command 0x23 (after 2 retries)"}
        st["transport"]["active"] = {"linked_to": [usb, bt], "duplicates": True, "transport": None}
        st["record"] = {"running": False}
        st["metronome"] = {"running": False}
        st["latency_results"][0].update({"detected": 5, "aborted": "speaker stopped being heard - stopped early"})
    elif scenario == "lab":
        st["monitor"] = {"running": False}
        st["record"] = {"running": False}
        st["metronome"] = {"running": False}
        st["transport"].update({"preference": "bluetooth", "selected": {"transport": "bluetooth", "sink": bt},
                                "active": None, "monitor_running": False})
        st["jobs"] = [{"kind": "latency-lab", "pid": 0, "started": time.time() - 4}]
    return st
