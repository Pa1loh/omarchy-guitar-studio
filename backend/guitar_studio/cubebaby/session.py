"""Opening the pedal, command history and backups."""
from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from .. import paths
from ..devices import usb
from . import protocol as p
from .pedal import SLOTS, CubeBaby, PedalError

MOCK_ENV = "OGS_MOCK_PEDAL"  # "guitar" or "ac" -> simulated pedal


class NotConnected(PedalError):
    pass


def _history_logger():
    paths.ensure(paths.STATE)
    f = paths.HISTORY.open("a")

    def log(direction: str, frame: p.Frame):
        rec = {"t": round(time.time(), 3), "dir": direction, **frame.describe()}
        f.write(json.dumps(rec) + "\n")
        f.flush()
    return log, f


def _mock_variant() -> str | None:
    """Simulated pedal: env OGS_MOCK_PEDAL, or config "simulate_pedal" (always labelled in the UI)."""
    if os.environ.get(MOCK_ENV):
        return os.environ[MOCK_ENV]
    return paths.load_config().get("simulate_pedal")


def locate() -> dict:
    """Where the pedal is, without talking to it."""
    if _mock_variant():
        return {"present": True, "mock": True, "rawmidi": "mock://cubebaby"}
    dev = usb.find("cubebaby")
    if not dev:
        return {"present": False}
    nodes = dev.rawmidi_nodes()
    return {"present": True, "mock": False, "usb": dev.to_dict(), "rawmidi": nodes[0] if nodes else None}


@contextmanager
def open_pedal(connect: bool = True):
    mock = _mock_variant()
    log, fh = _history_logger()
    loc = None
    if mock:
        from .mock import MockPedal
        from .variants import BY_KEY
        transport = MockPedal(BY_KEY.get(mock, BY_KEY["guitar"]))
    else:
        loc = locate()
        if not loc["present"]:
            fh.close()
            raise NotConnected("Cube Baby not found on USB (expected 301a:5555)")
        if not loc.get("rawmidi"):
            fh.close()
            raise NotConnected("Cube Baby is on USB but has no ALSA rawmidi node (is snd-usb-audio loaded?)")
        from ..midi.rawmidi import RawMidi
        try:
            transport = RawMidi(loc["rawmidi"])
        except PermissionError as e:
            fh.close()
            raise NotConnected(f"no permission to open {loc['rawmidi']}: {e}") from e
        except OSError as e:
            fh.close()
            raise NotConnected(f"cannot open {loc['rawmidi']} (in use by another program?): {e}") from e
    from .livestate import Journal, instance_key
    pedal = CubeBaby(transport, log=log, journal=Journal(instance_key(loc if not mock else {"present": True, "mock": True})))
    try:
        if connect:
            pedal.connect()
        yield pedal
    finally:
        transport.close()
        fh.close()


def backup(pedal: CubeBaby, include_irs: bool = True, label: str = "manual") -> Path:
    """Dump every documented, readable region. Never writes to the pedal."""
    stamp = paths.stamp()
    out = paths.BACKUPS / f"{stamp}-{label}"
    paths.ensure(out)
    files = {}

    def put(name: str, data: bytes):
        (out / name).write_bytes(data)
        files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    put("presets-persistent.bin", pedal.read_presets(live=False))
    put("live-ram-raw.bin", pedal.read_live_ram())  # zeros on real hardware (write-only region)
    put("presets-estimated-live.bin", pedal.read_presets(live=True))
    put("loopback.bin", bytes([1 if pedal.loopback() else 0]))
    if include_irs:
        put("irs.bin", b"".join(pedal.read_ir_slot(i) for i in range(8)))
    manifest = {
        "format": "ogs-pedal-backup/1",
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "label": label,
        "variant": pedal.variant.key if pedal.variant else None,
        "flash_info": pedal.info.to_dict() if pedal.info else None,
        "files": files,
    }
    if pedal.variant:
        raw = pedal.read_presets(live=False)
        manifest["presets"] = {s: pedal.variant.decode_slot(raw[i * 16:(i + 1) * 16]) for i, s in enumerate(SLOTS)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    paths.log("backup", dir=str(out), label=label)
    return out


def list_backups() -> list[dict]:
    if not paths.BACKUPS.exists():
        return []
    out = []
    for d in sorted(paths.BACKUPS.iterdir(), reverse=True):
        m = d / "manifest.json"
        if m.exists():
            try:
                j = json.loads(m.read_text())
            except ValueError:
                continue
            out.append({"path": str(d), "created": j.get("created"), "label": j.get("label"),
                        "variant": j.get("variant"), "files": sorted(j.get("files", {}))})
    return out


def load_backup_presets(path: str | Path) -> bytes:
    d = Path(path)
    m = json.loads((d / "manifest.json").read_text())
    data = (d / "presets-persistent.bin").read_bytes()
    if hashlib.sha256(data).hexdigest() != m["files"]["presets-persistent.bin"]["sha256"]:
        raise PedalError("backup checksum mismatch")
    return data
