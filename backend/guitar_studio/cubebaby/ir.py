"""Impulse-response records for the Cube Baby IR slots.

Sector layout (cubebaby-editor, MIT; cubecontrol ir.ts, MIT):
  offset 0  u32   presence/flags (factory IRs: 01 00 00 00, uploads: 00 00 00 00)
  offset 4  f32   "distance" = dial / 100 (factory 0.52 - 0.80); DSP meaning unknown
  offset 8  512 x f32 LE samples at 48 kHz (rest of the 4 KiB sector erased to 0xFF)
"""
from __future__ import annotations

import struct
import wave
from pathlib import Path

SAMPLES = 512
RATE = 48000
RECORD_LEN = 8 + SAMPLES * 4


def parse_record(sector: bytes) -> dict:
    if len(sector) < RECORD_LEN:
        raise ValueError("sector too short")
    if sector[:RECORD_LEN] == b"\xFF" * RECORD_LEN:
        return {"empty": True}
    flags = int.from_bytes(sector[0:4], "little")
    distance = struct.unpack("<f", sector[4:8])[0]
    samples = list(struct.unpack(f"<{SAMPLES}f", sector[8:RECORD_LEN]))
    invalid = sum(1 for s in samples if s != s or abs(s) > 16)  # NaN (erased 0xFF) or absurd
    if invalid:
        return {"empty": False, "valid": False, "flags": flags, "distance": round(distance, 4),
                "invalid_samples": invalid, "samples": []}
    peak = max(abs(s) for s in samples) if samples else 0.0
    energy = sum(s * s for s in samples)
    return {"empty": False, "valid": True, "flags": flags, "factory_style": flags == 1, "distance": round(distance, 4),
            "peak": round(peak, 5), "energy": round(energy, 5), "samples": samples}


def build_record(samples: list[float], distance: float = 0.6, factory_style: bool = False) -> bytes:
    s = list(samples[:SAMPLES]) + [0.0] * max(0, SAMPLES - len(samples))
    return (1 if factory_style else 0).to_bytes(4, "little") + struct.pack("<f", distance) + struct.pack(f"<{SAMPLES}f", *s)


def read_wav(path: str | Path) -> tuple[list[float], int]:
    """First channel of a PCM16/24/32 WAV as floats (stdlib only). Float WAVs need numpy/soundfile."""
    with wave.open(str(path), "rb") as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    frame = ch * width
    out = []
    for i in range(0, len(raw) - frame + 1, frame):
        b = raw[i:i + width]
        if width == 2:
            v = int.from_bytes(b, "little", signed=True) / 32768.0
        elif width == 3:
            v = int.from_bytes(b, "little", signed=True) / 8388608.0
        elif width == 4:
            v = int.from_bytes(b, "little", signed=True) / 2147483648.0
        else:
            v = (b[0] - 128) / 128.0
        out.append(v)
    return out, rate


def resample_linear(samples: list[float], src: int, dst: int = RATE) -> list[float]:
    if src == dst or not samples:
        return list(samples)
    ratio = src / dst
    n = max(1, round(len(samples) / ratio))
    out = []
    for i in range(n):
        x = i * ratio
        i0 = int(x)
        i1 = min(i0 + 1, len(samples) - 1)
        f = x - i0
        out.append(samples[i0] + (samples[i1] - samples[i0]) * f)
    return out


def wav_to_record(path: str | Path, distance: float = 0.6) -> tuple[bytes, dict]:
    samples, rate = read_wav(path)
    s48 = resample_linear(samples, rate)
    total = sum(x * x for x in s48) or 1.0
    kept = sum(x * x for x in s48[:SAMPLES])
    info = {"source_rate": rate, "source_samples": len(samples), "resampled": rate != RATE,
            "kept_energy_pct": round(100 * kept / total, 1), "stored_ms": round(SAMPLES / RATE * 1000, 2)}
    return build_record(s48, distance), info


def record_to_wav(sector: bytes, path: str | Path) -> None:
    rec = parse_record(sector)
    if rec["empty"] or not rec.get("valid"):
        raise ValueError("IR slot is empty or not a valid IR record")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(RATE)
        frames = bytearray()
        for s in rec["samples"]:
            v = max(-1.0, min(1.0, s))
            frames += int(round(v * 8388607)).to_bytes(3, "little", signed=True)
        w.writeframes(bytes(frames))
