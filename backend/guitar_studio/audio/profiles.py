"""Performance profiles: per-stream quantum (node.latency) at 48 kHz, plus a Bluetooth codec policy.

Only the plugin's own nodes get node.latency; the global clock.quantum / clock.min-quantum
settings of PipeWire are never written.  The graph may still run at a larger quantum if another
node (or the Bluetooth sink) needs it - the real value is read back with pw-top.
"""
from __future__ import annotations

from .. import paths

RATE = 48000

PROFILES = {
    "ultra": {"label": "Ultra Low Latency", "quantum": 64,
              "bt_codec": "measured", "note": "highest CPU wake-up rate; watch for xruns"},
    "performance": {"label": "Performance", "quantum": 128, "bt_codec": "measured", "note": "live playing"},
    "balanced": {"label": "Balanced", "quantum": 256, "bt_codec": "keep", "note": "default"},
    "hq": {"label": "High Quality", "quantum": 512, "bt_codec": "aac",
           "note": "backing tracks and listening; not for live monitoring over Bluetooth"},
}
ALIASES = {"ultra-low-latency": "ultra", "ull": "ultra", "high-quality": "hq", "quality": "hq", "perf": "performance"}


def resolve(name: str) -> str:
    key = ALIASES.get(name.lower(), name.lower())
    if key not in PROFILES:
        raise ValueError(f"profile must be one of: {', '.join(PROFILES)}")
    return key


def describe(key: str) -> dict:
    p = PROFILES[key]
    return {"profile": key, **p, "rate": RATE, "nominal_ms": round(p["quantum"] / RATE * 1000, 2)}


def bt_codec_for(key: str, cfg: dict, offered: list[str]) -> str | None:
    """Codec the profile wants, only among codecs the speaker offered; None = leave as is."""
    policy = PROFILES[key]["bt_codec"]
    if policy == "keep":
        return None
    if policy == "measured":
        best = (cfg.get("bt_optimized") or {}).get("codec")
        return best if best in offered else None  # never guess which codec is faster: measure it
    return policy if policy in offered else None


def apply(key: str, cfg: dict) -> dict:
    cfg["perf_profile"] = key
    cfg["latency"] = PROFILES[key]["quantum"]
    paths.save_config(cfg)
    return describe(key)
