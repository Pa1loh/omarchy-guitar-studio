"""Cube Baby family variants and their parameter maps.

All variants enumerate as USB 301a:5555 ("SmartlinkTechnology USB2.0 Device"), so the
variant is identified by the chip id read from bank 0 @ 0x2100 (offset 4, u32 LE).

Evidence levels used throughout the project:
  confirmed     - measured on the maintainer's own hardware
  third-party   - confirmed by a real-device capture published by another project
  inferred      - derived from static analysis / naming, not measured
  experimental  - partially observed, behaviour not fully understood
  unsupported   - not available or deliberately not implemented
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Param:
    key: str
    offset: int
    maximum: int
    label: str
    section: str | None = None  # key of the on/off switch that gates this param
    evidence: str = "third-party"
    note: str = ""
    kind: str = "knob"  # knob | switch | select

    def to_dict(self) -> dict:
        return {
            "key": self.key, "offset": self.offset, "min": 0, "max": self.maximum,
            "label": self.label, "section": self.section, "evidence": self.evidence,
            "note": self.note, "kind": self.kind,
        }


@dataclass(frozen=True)
class Variant:
    key: str
    name: str
    chip_id: int
    params: tuple[Param, ...]
    factory_presets: bytes | None = None
    evidence: str = "third-party"
    sources: tuple[str, ...] = field(default_factory=tuple)

    def param(self, key: str) -> Param:
        for p in self.params:
            if p.key == key:
                return p
        raise KeyError(f"{self.name} has no parameter '{key}' (known: {', '.join(p.key for p in self.params)})")

    def decode_slot(self, raw: bytes) -> dict:
        return {p.key: raw[p.offset] for p in self.params}

    def encode_slot(self, values: dict, base: bytes | None = None) -> bytes:
        out = bytearray(base or bytes(16))
        for k, v in values.items():
            p = self.param(k)
            out[p.offset] = clamp(p, v)
        return bytes(out)

    def to_dict(self) -> dict:
        return {
            "key": self.key, "name": self.name, "chip_id": f"0x{self.chip_id:04X}",
            "evidence": self.evidence, "sources": list(self.sources),
            "params": [p.to_dict() for p in self.params],
        }


def clamp(p: Param, value) -> int:
    v = int(round(float(value)))
    return max(0, min(p.maximum, v))


# --- Cube Baby (guitar) -----------------------------------------------------------
# Offsets/maxima: CubeSuite Android (wkonda, GPL-3), cubecontrol live.ts (MIT, experiments
# 004-038 on a real pedal), cuvave-midi (GPL-3).  Chip id 0x4F06 decoded from cubecontrol's
# real startup capture fixture 003-cubesuite-startup.
GUITAR = Variant(
    key="guitar",
    name="Cube Baby (Guitar)",
    chip_id=0x4F06,
    params=(
        Param("type", 0, 8, "Amp type", "amp_on", kind="select",
              note="9 amp models; vendor names not published in any open source - label them yourself"),
        Param("gain", 1, 7, "Gain", "amp_on"),
        Param("tone", 2, 15, "Tone", "amp_on"),
        Param("volume", 5, 127, "Volume"),
        Param("cabinet", 9, 8, "Cabinet / IR", "cab_on", kind="select",
              note="selects one of the IR slots; meaning of value 0 vs 8 not measured", evidence="inferred"),
        Param("reverb", 3, 15, "Reverb", "cab_on",
              note="CubeSuite groups reverb with the CAB module"),
        Param("modulation", 8, 15, "Modulation", "mod_on",
              note="bipolar: 0-6 chorus, 7-8 off, 9-15 phaser (manual / cubecontrol)"),
        Param("time", 6, 31, "Delay time", "mod_on"),
        Param("feedback", 4, 127, "Delay feedback", "mod_on"),
        Param("mix", 7, 118, "Delay mix", "mod_on"),
        Param("cab_on", 10, 1, "CAB / IR section", kind="switch"),
        Param("mod_on", 11, 1, "MOD / delay section", kind="switch"),
        Param("amp_on", 12, 1, "AMP / tone section", kind="switch"),
    ),
    sources=(
        "https://github.com/pferreir/cuvave-midi",
        "https://github.com/wkonda/CubeSuite",
        "https://github.com/MrGariZack/cubecontrol",
    ),
)

# --- Cube Baby AC (acoustic) ----------------------------------------------------------
# From walbertfreitas/cubebaby-editor (MIT), guided capture + Ghidra on CubeSuite 2.8.10.
AC = Variant(
    key="ac",
    name="Cube Baby AC (Acoustic)",
    chip_id=0x4FCE,
    params=(
        Param("treble", 0, 127, "Treble", "tone_on"),
        Param("mid", 1, 127, "Mid", "tone_on"),
        Param("bass", 2, 127, "Bass", "tone_on"),
        Param("anti_fb", 6, 8, "Anti feedback", "tone_on"),
        Param("comp", 8, 8, "Compressor", "tone_on"),
        Param("volume", 5, 127, "Volume"),
        Param("ir_cab", 9, 8, "IR cab", "ir_on", kind="select"),
        Param("time", 3, 127, "Time", "amb_on", note="ambience; exact DSP meaning inferred from name", evidence="inferred"),
        Param("space", 7, 31, "Space", "amb_on", evidence="inferred"),
        Param("mod", 4, 15, "Mod", "amb_on", evidence="inferred"),
        Param("ir_on", 10, 1, "IR section", kind="switch"),
        Param("amb_on", 11, 1, "Ambience section", kind="switch"),
        Param("tone_on", 12, 1, "Tone section", kind="switch"),
    ),
    factory_presets=bytes.fromhex(
        "09 04 32 50 07 64 04 0d 00 01 01 01 01 00 00 00"
        "08 06 60 00 05 64 04 0e 00 02 01 01 01 00 00 00"
        "1d 18 3f 00 07 64 04 0f 00 00 01 01 01 00 00 00"
    ),
    sources=("https://github.com/walbertfreitas/cubebaby-editor",),
)

VARIANTS = {v.chip_id: v for v in (GUITAR, AC)}
BY_KEY = {v.key: v for v in (GUITAR, AC)}


def by_chip(chip_id: int) -> Variant | None:
    return VARIANTS.get(chip_id)
