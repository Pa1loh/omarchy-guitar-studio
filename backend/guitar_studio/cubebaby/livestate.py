"""Session journal of live (volatile) edits, because the pedal's live RAM cannot be read back.

Real-hardware finding (Cube Baby Guitar, chip 0x4F06, 2026-12-02): reading bank 5 at 0x80000000
returns 48 zero bytes, also immediately after a live write that the pedal acknowledged.  The live
region is therefore treated as *write-only*:

    estimated live state = saved presets (bank 5, 0x00, readable) + edits this program sent and the
                           pedal acknowledged, since the pedal was last plugged in.

The estimate cannot see the pedal's own knobs/footswitches, and it is reset whenever the USB
instance changes (re-plug or power cycle reloads RAM from flash).  It is always labelled
"estimated" in the CLI and the panel.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .. import paths

FILE = paths.STATE / "live-journal.json"
SOURCE = ("estimated: saved presets + edits sent by Guitar Studio since the pedal was plugged in "
          "(the pedal does not report its live RAM; its own knobs are not visible)")


def _boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "unknown"


def instance_key(loc: dict | None) -> str:
    """Identity of this plug-in of the pedal: boot + USB bus/devnum (changes on every re-plug)."""
    if not loc or not loc.get("present"):
        return ""
    if loc.get("mock"):
        return "mock"
    u = loc.get("usb") or {}
    return f"{_boot_id()}:{u.get('bus')}:{u.get('devnum')}"


class Journal:
    def __init__(self, key: str, file: Path | None = None):
        self.key = key
        self.file = file or FILE
        self.slots: dict[str, dict[str, int]] = {}
        try:
            d = json.loads(self.file.read_text())
            if d.get("device") == key:
                self.slots = {s: {k: int(v) for k, v in vals.items()} for s, vals in d.get("slots", {}).items()}
        except (OSError, ValueError, AttributeError):
            pass

    def _store(self) -> None:
        paths.ensure(self.file.parent)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"device": self.key, "updated": time.time(), "slots": self.slots}))
        tmp.replace(self.file)

    def record(self, slot: str, key: str, value: int) -> None:
        self.slots.setdefault(slot.upper(), {})[key] = int(value)
        self._store()

    def clear(self, slot: str | None = None) -> None:
        if slot:
            self.slots.pop(slot.upper(), None)
        else:
            self.slots = {}
        self._store()

    def apply(self, saved: dict[str, dict]) -> dict[str, dict]:
        """Saved presets (decoded, per slot) overlaid with the journal."""
        return {s: {**vals, **self.slots.get(s, {})} for s, vals in saved.items()}

    def edited_slots(self, saved: dict[str, dict]) -> list[str]:
        est = self.apply(saved)
        return [s for s in saved if est[s] != saved[s]]
