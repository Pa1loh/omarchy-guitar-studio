"""Linux effects chain rendered as a PipeWire filter-chain (native C DSP, no Python in the audio path).

Implemented with PipeWire's builtin filter-graph plugins only (no extra packages):
  gate    builtin noisegate
  drive   builtin linear (pre-gain) -> clamp (hard clip) -> bq_lowpass (tames fizz)
  eq      bq_lowshelf / bq_peaking / bq_highshelf   (cuts only: never above unity)
  cab     builtin convolver with a user IR (WAV)
  delay   builtin delay mixed with the dry signal (single echo, no feedback loop:
          filter graphs cannot contain cycles)
  reverb  builtin convolver with a synthetic, L1-normalised exponential-decay IR
  out     clamp at +-1.0 (final safety clip) feeding the monitored, volume-ramped stream

Not available natively (need LV2 plugins, e.g. x42, LSP, guitarix): compressor, chorus,
pitch shifter, neural amp models.  ``lv2_status()`` reports what is installed.

Gain safety: every stage has gain <= 1 except drive, whose output is hard-clipped to
full scale; the stream volume (capped) is applied after the chain.
"""
from __future__ import annotations

import math
import random
import shutil
import struct
import wave
from pathlib import Path

from .. import paths

RATE = 48000
FX_KEYS = ("gate", "drive", "eq", "cab", "delay", "reverb")

DEFAULTS = {
    "gate": {"enabled": False, "threshold_db": -50, "release_s": 0.08},
    "drive": {"enabled": False, "amount": 0.4, "tone_hz": 5500},
    "eq": {"enabled": False, "low_db": 0.0, "mid_db": 0.0, "mid_hz": 750, "high_db": 0.0},
    "cab": {"enabled": False, "ir": None},
    "delay": {"enabled": False, "time_ms": 380, "mix": 0.25},
    "reverb": {"enabled": False, "seconds": 1.6, "mix": 0.2},
}


def merged(cfg_fx: dict) -> dict:
    out = {}
    for k in FX_KEYS:
        out[k] = {**DEFAULTS[k], **(cfg_fx.get(k) or {})}
    return out


def any_enabled(fx: dict) -> bool:
    return any(merged(fx)[k]["enabled"] for k in FX_KEYS)


def db_to_lin(db: float) -> float:
    return 10 ** (db / 20)


def reverb_ir(seconds: float) -> Path:
    """Deterministic synthetic room: decorrelated noise with exponential decay, L1-normalised."""
    seconds = max(0.2, min(6.0, float(seconds)))
    out = paths.DATA / "ir" / f"reverb-{seconds:.1f}s.wav"
    if out.exists():
        return out
    paths.ensure(out.parent)
    rng = random.Random(1234)
    n = int(RATE * seconds)
    decay = math.log(1000) / n  # -60 dB at the end
    samples = [rng.uniform(-1, 1) * math.exp(-decay * i) for i in range(n)]
    for i in range(min(n, 240)):  # short fade-in removes the direct click
        samples[i] *= i / 240
    l1 = sum(abs(s) for s in samples) or 1.0
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(4)
        w.setframerate(RATE)
        # int32 PCM, scaled so that sum(|h|) == 1 after the convolver's gain is applied
        peak = max(abs(s) for s in samples) or 1.0
        w.writeframes(b"".join(struct.pack("<i", int(s / peak * 2147483000)) for s in samples))
    (out.with_suffix(".gain")).write_text(f"{peak / l1:.10f}\n")
    return out


def _gain_for(ir: Path) -> float:
    g = ir.with_suffix(".gain")
    return float(g.read_text()) if g.exists() else 1.0


def graph(cfg_fx: dict) -> tuple[list[str], list[str], str, str]:
    """Return (node lines, link lines, first input port, last output port)."""
    fx = merged(cfg_fx)
    nodes, links = [], []
    chain_in = chain_out = None

    def add(node: str, in_port: str, out_port: str):
        nonlocal chain_in, chain_out
        nodes.append(node)
        if chain_out:
            links.append(f'{{ output = "{chain_out}" input = "{in_port}" }}')
        else:
            chain_in = in_port
        chain_out = out_port

    if fx["gate"]["enabled"]:
        th = db_to_lin(float(fx["gate"]["threshold_db"]))
        add(f'{{ type = builtin name = gate label = noisegate control = {{ "Open Threshold" = {th:.6f} '
            f'"Close Threshold" = {th * 0.7:.6f} "Attack (s)" = 0.002 "Hold (s)" = 0.05 '
            f'"Release (s)" = {float(fx["gate"]["release_s"]):.3f} }} }}', "gate:In", "gate:Out")
    if fx["drive"]["enabled"]:
        amt = max(0.0, min(1.0, float(fx["drive"]["amount"])))
        pre = 1 + amt * 29  # up to ~+29.5 dB into the clipper
        add(f'{{ type = builtin name = drive_pre label = linear control = {{ "Mult" = {pre:.3f} "Add" = 0.0 }} }}',
            "drive_pre:In", "drive_pre:Out")
        add('{ type = builtin name = drive_clip label = clamp control = { "Min" = -0.5 "Max" = 0.5 } }',
            "drive_clip:In", "drive_clip:Out")
        add(f'{{ type = builtin name = drive_tone label = bq_lowpass control = {{ "Freq" = {float(fx["drive"]["tone_hz"]):.0f} "Q" = 0.707 }} }}',
            "drive_tone:In", "drive_tone:Out")
    if fx["eq"]["enabled"]:
        e = fx["eq"]
        low, mid, high = (min(0.0, float(e[k])) for k in ("low_db", "mid_db", "high_db"))
        add(f'{{ type = builtin name = eq_low label = bq_lowshelf control = {{ "Freq" = 120 "Q" = 0.707 "Gain" = {low:.1f} }} }}',
            "eq_low:In", "eq_low:Out")
        add(f'{{ type = builtin name = eq_mid label = bq_peaking control = {{ "Freq" = {float(e["mid_hz"]):.0f} "Q" = 0.9 "Gain" = {mid:.1f} }} }}',
            "eq_mid:In", "eq_mid:Out")
        add(f'{{ type = builtin name = eq_high label = bq_highshelf control = {{ "Freq" = 4500 "Q" = 0.707 "Gain" = {high:.1f} }} }}',
            "eq_high:In", "eq_high:Out")
    if fx["cab"]["enabled"] and fx["cab"].get("ir") and Path(fx["cab"]["ir"]).is_file():
        add(f'{{ type = builtin name = cab label = convolver config = {{ filename = "{fx["cab"]["ir"]}" gain = 0.7 }} }}',
            "cab:In", "cab:Out")
    for key, make in (("delay", _delay_nodes), ("reverb", _reverb_nodes)):
        if fx[key]["enabled"]:
            n, l, i, o = make(fx[key], chain_out)
            if chain_out:
                links.extend(l)
            else:
                chain_in = i
                links.extend(l)
            nodes.extend(n)
            chain_out = o
    add('{ type = builtin name = out label = clamp control = { "Min" = -1.0 "Max" = 1.0 } }', "out:In", "out:Out")
    if chain_in is None:
        chain_in = "out:In"
    return nodes, links, chain_in, chain_out


def _split(name: str, upstream: str | None):
    """A copy node fans the signal out to a dry and a wet path."""
    node = f'{{ type = builtin name = {name}_split label = copy }}'
    links = [f'{{ output = "{upstream}" input = "{name}_split:In" }}'] if upstream else []
    return node, links, f"{name}_split:In", f"{name}_split:Out"


def _delay_nodes(cfg: dict, upstream):
    mix = max(0.0, min(0.6, float(cfg["mix"])))
    t = max(0.02, min(2.0, float(cfg["time_ms"]) / 1000))
    split, links, inp, sp_out = _split("dly", upstream)
    nodes = [split,
             f'{{ type = builtin name = dly label = delay config = {{ "max-delay" = 2.0 }} control = {{ "Delay (s)" = {t:.3f} }} }}',
             f'{{ type = builtin name = dly_mix label = mixer control = {{ "Gain 1" = {1 - mix:.3f} "Gain 2" = {mix:.3f} }} }}']
    links += [f'{{ output = "{sp_out}" input = "dly:In" }}',
              f'{{ output = "{sp_out}" input = "dly_mix:In 1" }}',
              '{ output = "dly:Out" input = "dly_mix:In 2" }']
    return nodes, links, inp, "dly_mix:Out"


def _reverb_nodes(cfg: dict, upstream):
    mix = max(0.0, min(0.6, float(cfg["mix"])))
    ir = reverb_ir(float(cfg["seconds"]))
    split, links, inp, sp_out = _split("rev", upstream)
    nodes = [split,
             f'{{ type = builtin name = rev label = convolver config = {{ filename = "{ir}" gain = {_gain_for(ir):.10f} }} }}',
             f'{{ type = builtin name = rev_mix label = mixer control = {{ "Gain 1" = {1 - mix:.3f} "Gain 2" = {mix:.3f} }} }}']
    links += [f'{{ output = "{sp_out}" input = "rev:In" }}',
              f'{{ output = "{sp_out}" input = "rev_mix:In 1" }}',
              '{ output = "rev:Out" input = "rev_mix:In 2" }']
    return nodes, links, inp, "rev_mix:Out"


def render(cfg_fx: dict, capture_props: str, playback_props: str, latency: int) -> str:
    nodes, links, cin, cout = graph(cfg_fx)
    nl = "\n                ".join(nodes)
    ll = "\n                ".join(links)
    return f"""# generated by omarchy-guitar-studio - do not edit
context.properties = {{ log.level = 0 }}
context.spa-libs = {{
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}}
context.modules = [
    {{ name = libpipewire-module-rt args = {{ }} flags = [ ifexists nofail ] }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-filter-chain
        args = {{
            node.description = "Guitar Studio FX"
            media.name       = "Guitar Studio FX"
            node.latency     = {latency}/48000
            audio.channels   = 1
            audio.position   = [ MONO ]
            filter.graph = {{
                nodes = [
                {nl}
                ]
                links = [
                {ll}
                ]
                inputs  = [ "{cin}" ]
                outputs = [ "{cout}" ]
            }}
            capture.props  = {{ {capture_props} }}
            playback.props = {{ {playback_props} }}
        }}
    }}
]
"""


def lv2_status() -> dict:
    dirs = [Path("/usr/lib/lv2"), Path.home() / ".lv2"]
    bundles = sorted({p.name for d in dirs if d.exists() for p in d.glob("*.lv2")})
    known = {"compressor": ["x42-dpl", "lsp-plugins", "calf", "a-comp", "sc4"],
             "chorus": ["calf", "lsp-plugins", "a-chorus", "gx_chorus"],
             "pitch": ["x42-fat1", "rubberband", "gx_detune", "lsp-plugins"],
             "nam": ["neural_amp_modeler", "nam"],
             "guitarix": ["gx_", "guitarix"]}
    found = {k: sorted(b for b in bundles if any(h in b.lower() for h in hints)) for k, hints in known.items()}
    return {"lv2_bundles": len(bundles), "capabilities": found, "jalv": bool(shutil.which("jalv")),
            "guitarix": bool(shutil.which("guitarix"))}
