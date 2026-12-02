"""XDG locations and persisted preferences."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

APP = "omarchy-guitar-studio"


def _xdg(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / default)


DATA = _xdg("XDG_DATA_HOME", ".local/share") / APP
CONFIG = _xdg("XDG_CONFIG_HOME", ".config") / APP
STATE = _xdg("XDG_STATE_HOME", ".local/state") / APP
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{APP}-{os.getuid()}") / APP

BACKUPS = DATA / "backups"
TONES = DATA / "tones"
SETLISTS = DATA / "setlists"
TIMELINES = DATA / "timelines"
RECORDINGS = Path(os.environ.get("XDG_MUSIC_DIR") or Path.home() / "Music") / "GuitarStudio"
LOG = STATE / "guitar-studio.log"
HISTORY = STATE / "midi-history.jsonl"
CONFIG_FILE = CONFIG / "config.json"

DEFAULTS = {
    "input": None,            # PipeWire node.name of the guitar source (auto: Cube Baby)
    "output": None,           # PipeWire node.name of the sink (auto: JBL USB, else default sink)
    "volume": 15,             # monitoring volume, percent of unity gain
    "volume_cap": 20,         # hard ceiling for the plugin's stream; raise deliberately
    "backing_volume": 15,
    "backing_cap": 20,
    "latency": 256,           # requested quantum in frames at 48 kHz
    "ramp_ms": 600,
    "jbl_transport": "auto",  # "usb" | "bluetooth" | "auto" (USB-C first, Bluetooth fallback)
    "jbl_auto_bluetooth": True,  # may Auto fall back to Bluetooth?
    "perf_profile": "balanced",  # ultra | performance | balanced | hq
    "bt_optimized": None,     # result of `jbl optimize` (codec, quantum, measured latency)
    "slot": "A",              # preset slot being edited
    "fx": {},                 # Linux effect chain settings
    "amp_type_labels": {},    # user labels for Cube Baby TYPE values, e.g. {"3": "crunch"}
    "simulate_pedal": None,   # "guitar"/"ac": simulated pedal for demos/CI (shown as simulated)
    "slot_names": {},         # user names for preset slots A/B/C (the pedal stores no names)
    "ui_theme": "omarchy",    # "omarchy" (follow the Omarchy theme) | "studio" (purple demo theme)
    "demo_mode": None,        # None | "studio" | "offline" | "error" | "lab": labelled demo data, no hardware actions
    "mqtt": {"enabled": False, "host": "localhost", "topic": "omarchy/guitar-studio"},
}


def ensure(*dirs: Path) -> None:
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    ensure(CONFIG)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n")
    tmp.replace(CONFIG_FILE)


def log(event: str, **fields) -> None:
    ensure(STATE)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}
    with LOG.open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")
