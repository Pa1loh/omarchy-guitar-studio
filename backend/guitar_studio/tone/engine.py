"""AI Tone Studio - local, rule-based tone approximation.

Pipeline:  text -> characteristics -> pedal parameters (+ Linux FX suggestions)

* Characteristics describe *sound* (gain, brightness, mids, ambience...), never gear.
  The song profiles below are subjective listening descriptions written for this project;
  they do not claim what equipment the artists used.
* Only parameters that exist on the detected Cube Baby variant are produced, clamped to
  their documented ranges.
* The Cube Baby (guitar) amp TYPE values 0-8 have no published names.  The engine only
  changes TYPE when the user has labelled the types (``guitar-studio pedal label-type``).
* An external LLM can optionally produce the characteristics (``OGS_TONE_LLM_CMD``,
  e.g. ``claude -p``); its output is validated against the same schema and mapped by the
  same rules, so it cannot invent pedal features.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import unicodedata

from ..cubebaby.variants import BY_KEY, Variant, clamp

AMP_CLASSES = ("clean", "crunch", "high-gain", "lead")

BASE = {"gain": 0.3, "bright": 0.5, "mids": 0.5, "reverb": 0.2, "delay_ms": 0, "delay_mix": 0.0,
        "delay_fb": 0.2, "mod": "none", "mod_depth": 0.0, "gate": False, "comp": 0.0, "amp_class": "clean"}

# Subjective listening profiles (sound only).
SONGS = {
    ("metallica", "master of puppets"): {"gain": 0.85, "bright": 0.6, "mids": 0.2, "reverb": 0.05, "gate": True, "amp_class": "high-gain",
                                         "why": "tight high-gain rhythm, scooped mids, almost dry"},
    ("metallica", "enter sandman"): {"gain": 0.8, "bright": 0.55, "mids": 0.3, "reverb": 0.1, "gate": True, "amp_class": "high-gain",
                                     "why": "heavy palm-muted rhythm, slightly scooped, short room"},
    ("metallica", "nothing else matters"): {"gain": 0.05, "bright": 0.55, "mids": 0.5, "reverb": 0.35, "mod": "chorus", "mod_depth": 0.2,
                                            "amp_class": "clean", "why": "clean arpeggios with a gentle ambience"},
    ("pink floyd", "comfortably numb"): {"gain": 0.6, "bright": 0.45, "mids": 0.65, "reverb": 0.45, "delay_ms": 450, "delay_mix": 0.3,
                                         "delay_fb": 0.35, "comp": 0.4, "amp_class": "lead",
                                         "why": "singing sustained lead, warm mids, long delay and big reverb (solo)"},
    ("nirvana", "come as you are"): {"gain": 0.1, "bright": 0.4, "mids": 0.5, "reverb": 0.15, "mod": "chorus", "mod_depth": 0.6,
                                     "amp_class": "clean", "why": "murky clean riff with a thick, watery chorus"},
    ("guns n' roses", "sweet child o' mine"): {"gain": 0.55, "bright": 0.55, "mids": 0.7, "reverb": 0.25, "delay_ms": 300, "delay_mix": 0.12,
                                               "amp_class": "crunch", "why": "mid-forward crunch lead, light ambience"},
    ("ac/dc", "back in black"): {"gain": 0.45, "bright": 0.6, "mids": 0.65, "reverb": 0.1, "amp_class": "crunch",
                                 "why": "open-chord crunch, mid-heavy, dry"},
    ("dire straits", "sultans of swing"): {"gain": 0.1, "bright": 0.7, "mids": 0.45, "reverb": 0.2, "comp": 0.3, "amp_class": "clean",
                                           "why": "bright, articulate clean"},
}

KEYWORDS = {
    "metal": {"gain": 0.85, "mids": 0.25, "gate": True, "amp_class": "high-gain", "reverb": 0.08},
    "djent": {"gain": 0.8, "mids": 0.35, "bright": 0.7, "gate": True, "amp_class": "high-gain", "reverb": 0.03},
    "thrash": {"gain": 0.85, "mids": 0.2, "gate": True, "amp_class": "high-gain"},
    "high gain": {"gain": 0.85, "amp_class": "high-gain", "gate": True},
    "distortion": {"gain": 0.75, "amp_class": "high-gain"},
    "distorcao": {"gain": 0.75, "amp_class": "high-gain"},
    "crunch": {"gain": 0.5, "amp_class": "crunch", "mids": 0.6},
    "rock": {"gain": 0.5, "amp_class": "crunch", "mids": 0.6},
    "hard rock": {"gain": 0.6, "amp_class": "crunch", "mids": 0.65},
    "punk": {"gain": 0.65, "amp_class": "crunch", "bright": 0.6, "reverb": 0.05},
    "grunge": {"gain": 0.7, "amp_class": "high-gain", "mids": 0.45, "bright": 0.4},
    "blues": {"gain": 0.35, "amp_class": "crunch", "mids": 0.6, "bright": 0.45, "reverb": 0.25},
    "solo": {"gain": 0.65, "amp_class": "lead", "mids": 0.65, "delay_ms": 380, "delay_mix": 0.2, "comp": 0.3},
    "lead": {"gain": 0.65, "amp_class": "lead", "mids": 0.65, "delay_ms": 380, "delay_mix": 0.2},
    "clean": {"gain": 0.05, "amp_class": "clean", "reverb": 0.25},
    "limpo": {"gain": 0.05, "amp_class": "clean", "reverb": 0.25},
    "jazz": {"gain": 0.03, "amp_class": "clean", "bright": 0.3, "mids": 0.55, "reverb": 0.2},
    "funk": {"gain": 0.05, "amp_class": "clean", "bright": 0.7, "comp": 0.5, "reverb": 0.1},
    "country": {"gain": 0.15, "amp_class": "clean", "bright": 0.75, "comp": 0.5},
    "ambient": {"gain": 0.15, "reverb": 0.8, "delay_ms": 500, "delay_mix": 0.4, "delay_fb": 0.5},
    "shoegaze": {"gain": 0.7, "reverb": 0.85, "mod": "chorus", "mod_depth": 0.5, "delay_ms": 450, "delay_mix": 0.35},
    "80s": {"mod": "chorus", "mod_depth": 0.5, "reverb": 0.4, "delay_ms": 350, "delay_mix": 0.2},
    "chorus": {"mod": "chorus", "mod_depth": 0.55},
    "phaser": {"mod": "phaser", "mod_depth": 0.5},
    "reverb": {"reverb": 0.6},
    "delay": {"delay_ms": 400, "delay_mix": 0.3, "delay_fb": 0.35},
    "bright": {"bright": 0.75},
    "brilhante": {"bright": 0.75},
    "dark": {"bright": 0.25},
    "escuro": {"bright": 0.25},
    "warm": {"bright": 0.35, "mids": 0.6},
    "scooped": {"mids": 0.15},
    "dry": {"reverb": 0.0, "delay_mix": 0.0},
    "seco": {"reverb": 0.0, "delay_mix": 0.0},
}


def _norm(t: str) -> str:
    return " ".join(unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().replace("—", "-").split())


def characteristics(text: str) -> dict:
    q = _norm(text)
    ch = dict(BASE)
    matched = []
    for (artist, song), prof in SONGS.items():
        if song in q and (artist in q or len(song) > 8):
            ch.update({k: v for k, v in prof.items() if k != "why"})
            matched.append({"type": "song", "artist": artist, "song": song, "why": prof["why"]})
            break
    for kw, prof in KEYWORDS.items():
        if f" {kw} " in f" {q} ":
            if matched and matched[0]["type"] == "song" and kw in ("solo", "lead", "clean", "limpo"):
                ch.update(prof)  # section words refine a song profile
            elif not matched or matched[0]["type"] != "song":
                ch.update(prof)
            matched.append({"type": "keyword", "keyword": kw})
    return {"characteristics": ch, "matched": matched, "confidence": "profile" if any(
        m["type"] == "song" for m in matched) else ("keywords" if matched else "default")}


def llm_characteristics(text: str) -> dict | None:
    cmd = os.environ.get("OGS_TONE_LLM_CMD")
    if not cmd:
        return None
    prompt = ("Describe the guitar tone for the request below ONLY as JSON with these keys and ranges, no gear names: "
              + json.dumps({k: ("0..1" if isinstance(v, float) else v) for k, v in BASE.items()})
              + f' where mod is one of none|chorus|phaser, amp_class one of {"|".join(AMP_CLASSES)}, delay_ms 0..800.'
              + f"\nRequest: {text}\nJSON:")
    try:
        out = subprocess.run(shlex.split(cmd), input=prompt, capture_output=True, text=True, timeout=90).stdout
        j = json.loads(out[out.index("{"):out.rindex("}") + 1])
    except (ValueError, subprocess.SubprocessError, OSError):
        return None
    ch = dict(BASE)
    for k, v in j.items():
        if k not in BASE:
            continue
        if isinstance(BASE[k], bool):
            ch[k] = bool(v)
        elif isinstance(BASE[k], (int, float)) and isinstance(v, (int, float)):
            ch[k] = max(0.0, min(800.0 if k == "delay_ms" else 1.0, float(v)))
        elif k == "mod" and v in ("none", "chorus", "phaser"):
            ch[k] = v
        elif k == "amp_class" and v in AMP_CLASSES:
            ch[k] = v
    return ch


def map_guitar(ch: dict, v: Variant, labels: dict[str, str], current: dict | None) -> tuple[dict, list[str]]:
    notes = []
    p = {}
    p["gain"] = round(ch["gain"] * v.param("gain").maximum)
    # TONE is a single control: brightness, nudged down when mids are scooped (they share the knob).
    p["tone"] = round(ch["bright"] * v.param("tone").maximum)
    p["reverb"] = round(ch["reverb"] * v.param("reverb").maximum)
    if ch["mod"] == "chorus" and ch["mod_depth"] > 0:
        p["modulation"] = round(6 - ch["mod_depth"] * 6)       # 0-6 chorus (deeper toward 0: inferred)
    elif ch["mod"] == "phaser" and ch["mod_depth"] > 0:
        p["modulation"] = round(9 + ch["mod_depth"] * 6)       # 9-15 phaser (deeper toward 15: inferred)
    else:
        p["modulation"] = 8
    if ch["delay_mix"] > 0 and ch["delay_ms"] > 0:
        p["time"] = clamp(v.param("time"), ch["delay_ms"] / 800 * 31)
        p["mix"] = round(ch["delay_mix"] * v.param("mix").maximum)
        p["feedback"] = round(ch["delay_fb"] * v.param("feedback").maximum)
        notes.append("Pedal delay TIME scale is not calibrated in milliseconds yet; value is approximate.")
    else:
        p["mix"] = 0
    p["mod_on"] = 1 if (p["modulation"] != 8 or p.get("mix", 0) > 0) else 0
    p["cab_on"] = 1
    p["amp_on"] = 1
    want = ch["amp_class"]
    match = [k for k, lab in labels.items() if lab == want]
    if match:
        p["type"] = int(match[0])
    else:
        notes.append(f"Amp TYPE left unchanged: no TYPE value is labelled '{want}'. "
                     f"Label them after listening: guitar-studio pedal label-type <0-8> {want}")
    if ch["mids"] < 0.35 or ch["mids"] > 0.65:
        notes.append("The Cube Baby has no separate MID control; mid shaping is suggested as a Linux EQ.")
    if ch["comp"] > 0:
        notes.append("The Cube Baby (guitar) has no compressor; a Linux compressor needs an LV2 plugin.")
    return {k: clamp(v.param(k), val) for k, val in p.items()}, notes


def map_ac(ch: dict, v: Variant) -> tuple[dict, list[str]]:
    p = {
        "treble": ch["bright"] * 127, "bass": (1 - ch["bright"]) * 90 + 20, "mid": ch["mids"] * 127,
        "comp": ch["comp"] * 8, "space": ch["reverb"] * 31, "mod": ch["mod_depth"] * 15 if ch["mod"] != "none" else 0,
        "time": ch["delay_ms"] / 800 * 127 if ch["delay_mix"] > 0 else 0,
        "tone_on": 1, "amb_on": 1 if (ch["reverb"] > 0 or ch["delay_mix"] > 0 or ch["mod"] != "none") else 0, "ir_on": 1,
    }
    notes = ["Cube Baby AC is an acoustic processor: gain/drive is not available on the pedal."] if ch["gain"] > 0.3 else []
    return {k: clamp(v.param(k), val) for k, val in p.items()}, notes


def linux_fx(ch: dict, variant_key: str) -> dict:
    fx = {}
    if ch["gate"]:
        fx["gate"] = {"enabled": True, "threshold_db": -50}
    if variant_key == "guitar" and (ch["mids"] < 0.35 or ch["mids"] > 0.65):
        fx["eq"] = {"enabled": True, "mid_db": round((ch["mids"] - 0.5) * 12, 1) if ch["mids"] < 0.5 else 0.0,
                    "note": "only cuts are applied (gain never above unity)"}
    if variant_key == "ac" and ch["gain"] > 0.3:
        fx["drive"] = {"enabled": True, "amount": round(ch["gain"], 2)}
    return fx


def generate(text: str, variant_key: str = "guitar", labels: dict | None = None,
             current: dict | None = None, use_llm: bool = False) -> dict:
    base = characteristics(text)
    ch = base["characteristics"]
    source = "rules"
    if use_llm:
        llm = llm_characteristics(text)
        if llm:
            ch, source = llm, "llm+rules"
    v = BY_KEY[variant_key]
    if variant_key == "guitar":
        pedal, notes = map_guitar(ch, v, {str(k): val for k, val in (labels or {}).items()}, current)
    else:
        pedal, notes = map_ac(ch, v)
    return {"request": text, "variant": variant_key, "source": source, "confidence": base["confidence"],
            "matched": base["matched"], "characteristics": ch, "pedal": pedal,
            "linux_fx": linux_fx(ch, variant_key), "notes": notes,
            "disclaimer": "Approximation from a subjective sound profile; adjust by ear."}
