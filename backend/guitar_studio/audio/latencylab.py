"""Bluetooth/USB Latency Lab: acoustic latency measured with a microphone (opt-in, low volume).

Method
------
One recorder node (``ogs.lab.rec``, 2 channels) captures in the *same graph cycle*:
  FL = the test stream as it leaves the player node (reference),
  FR = the microphone.
The player (``ogs.lab.play``) is linked to the speaker sink only after both recorder inputs are
linked, so both channels share one clock and one buffer.  The delay between a burst in FL and the
same burst in FR (matched filter, sub-sample peak) is the **acoustic output latency**:

    sink buffering + Bluetooth/USB transport + codec + speaker DSP + air (~2.9 ms/m)
    + microphone capture path

The microphone capture path cannot be separated acoustically; its nominal value (as declared by
PipeWire) is reported next to the measurement, never silently subtracted.

Safety: nothing plays without ``confirmed=True``; signal is 40 ms Hann-tapered chirps at -10 dBFS
peak, multiplied by a stream volume that never exceeds the plugin's cap (20 % by default), with
silence before and after; the test aborts at once if the sink disappears and the incident is logged.
"""
from __future__ import annotations

import json
import math
import statistics
import subprocess
import threading
import time
import wave

from .. import paths
from . import pipewire as pw

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

RATE = 48000
CHIRP_S = 0.040
PEAK = 0.316  # -10 dBFS before the stream volume
MAX_LAG_S = 0.400  # search window; bursts are spaced further apart than this
RESULTS = paths.DATA / "latency"
REC, PLAY = "ogs.lab.rec", "ogs.lab.play"
MIC_HINTS = ("fifine",)


class LabError(RuntimeError):
    pass


# ---------------------------------------------------------------------------- signal
def chirp(rate: int = RATE, dur: float = CHIRP_S, f0: float = 300.0, f1: float = 6000.0):
    n = int(rate * dur)
    t = np.arange(n) / rate
    k = math.log(f1 / f0)
    phase = 2 * math.pi * f0 * dur / k * (np.exp(t / dur * k) - 1)
    return np.sin(phase) * np.hanning(n)


def build_signal(bursts: int, lead_s: float, seed: int = 7):
    """Mono float signal + burst start indices. Irregular spacing avoids periodic ambiguity."""
    rng = np.random.default_rng(seed)
    tpl = chirp() * PEAK
    gaps = MAX_LAG_S + 0.08 + rng.uniform(0, 0.08, bursts)
    total = int(RATE * (lead_s + gaps.sum() + MAX_LAG_S + 0.3))
    sig = np.zeros(total)
    starts, pos = [], int(lead_s * RATE)
    for g in gaps:
        sig[pos:pos + tpl.size] += tpl
        starts.append(pos)
        pos += int(g * RATE)
    return sig, starts


def write_wav(path, sig) -> None:
    pcm = (np.clip(sig, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------------------- analysis
def _xcorr(x, tpl):
    """Valid-mode cross-correlation via FFT."""
    n = x.size + tpl.size
    size = 1 << (n - 1).bit_length()
    X = np.fft.rfft(x, size)
    T = np.fft.rfft(tpl[::-1], size)
    full = np.fft.irfft(X * T, size)[:n - 1]
    return full[tpl.size - 1:x.size]


def _peak(c) -> tuple[float, float]:
    a = np.abs(c)
    i = int(np.argmax(a))
    frac = 0.0
    if 0 < i < a.size - 1:
        y0, y1, y2 = a[i - 1], a[i], a[i + 1]
        den = y0 - 2 * y1 + y2
        frac = 0.5 * (y0 - y2) / den if den else 0.0
    noise = float(np.sqrt(np.mean(a * a))) or 1e-12
    return i + frac, float(a[i] / noise)


def onsets(ref, n_expected: int):
    tpl = chirp()
    c = np.abs(_xcorr(ref, tpl))
    if not c.size or c.max() <= 0:
        return []
    thr = 0.5 * c.max()
    found, i, guard = [], 0, int(0.2 * RATE)
    while i < c.size:
        if c[i] >= thr:
            j = i + int(np.argmax(c[i:i + guard]))
            found.append(j)
            i = j + guard
        else:
            i += 1
    return found[:n_expected]


def analyse(ref, mic, n_expected: int, min_conf: float = 8.0) -> dict:
    tpl = chirp()
    maxlag = int(MAX_LAG_S * RATE)
    on = onsets(ref, n_expected)
    lat, detected, confs = [], [], []
    for k, o in enumerate(on):
        end = o + maxlag + tpl.size
        if k + 1 < len(on):
            end = min(end, on[k + 1])  # never look into the next burst
        w = mic[o:end]
        if w.size < tpl.size + 10:
            detected.append(False)
            continue
        lag, conf = _peak(_xcorr(w, tpl))
        confs.append(round(conf, 1))
        ok = conf >= min_conf
        detected.append(ok)
        if ok:
            lat.append(lag / RATE * 1000)
    res = {"reference_bursts": len(on), "detected": sum(detected), "confidence": confs,
           "samples_ms": [round(x, 2) for x in lat]}
    res["latency_ms"] = stats(lat)
    # 'audio lost' heuristic: bursts were heard, then the last three were not
    res["audio_lost_suspected"] = bool(any(detected) and len(detected) >= 4 and not any(detected[-3:]))
    return res


def early_check(ref, mic, n_expected: int, min_conf: float = 8.0) -> str | None:
    """Look at the bursts whose search window is already complete, *while the test is running*.

    'lost'   - bursts were heard and then the two most recent complete ones were not: the speaker
               may have dropped audio -> stop now instead of playing the remaining bursts;
    'silent' - none of the first three bursts reached the microphone -> stop (nothing to measure;
               the volume is never raised to compensate).
    """
    tpl = chirp()
    maxlag = int(MAX_LAG_S * RATE)
    on = onsets(ref, n_expected)
    heard = []
    for k, o in enumerate(on):
        end = o + maxlag + tpl.size
        if k + 1 < len(on):
            end = min(end, on[k + 1])
        if end > mic.size:
            break  # window not complete yet
        w = mic[o:end]
        if w.size < tpl.size + 10:
            break
        heard.append(_peak(_xcorr(w, tpl))[1] >= min_conf)
    if len(heard) >= 3 and not any(heard[:3]):
        return "silent"
    if any(heard) and len(heard) >= 3 and not any(heard[-2:]) and heard.index(True) < len(heard) - 2:
        return "lost"
    return None


def stats(xs: list[float]) -> dict | None:
    if not xs:
        return None
    s = sorted(float(x) for x in xs)
    p95 = s[min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)]
    med = float(statistics.median(s))
    return {"mean": round(statistics.fmean(s), 2), "median": round(med, 2), "p95": round(p95, 2),
            "min": round(s[0], 2), "max": round(s[-1], 2),
            "jitter_std": round(statistics.pstdev(s), 2) if len(s) > 1 else 0.0,
            "jitter_p95_minus_median": round(p95 - med, 2), "n": len(s)}


# ---------------------------------------------------------------------------- devices
def find_mic(objs=None) -> pw.Node | None:
    for n in pw.sources(objs):
        text = f"{n.name} {n.description}".lower()
        if any(h in text for h in MIC_HINTS):
            return n
    return None


def _first_port(node: str, direction: str) -> str:
    ps = pw.ports(node, direction)
    if not ps:
        raise LabError(f"no {direction} ports on {pw.redact_name(node)}")
    return ps[0]


def _wait_node(name: str, proc: subprocess.Popen, timeout: float = 4.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pw.find(name) and pw.ports(name, "out" if name == PLAY else "in"):
            return
        if proc.poll() is not None:
            raise LabError(f"{name} exited early")
        time.sleep(0.05)
    raise LabError(f"{name} did not appear")


def _nominal(sink: pw.Node, mic: pw.Node, objs) -> dict:
    def ns(params, direction):
        for p in params or []:
            if p.get("direction") == direction:
                return {k: p.get(k) for k in ("minQuantum", "maxQuantum", "minRate", "maxRate", "minNs", "maxNs")}
        return None
    return {"sink_latency_param": ns(pw.node_params(sink.name, objs).get("Latency"), "Input"),
            "mic_latency_param": ns(pw.node_params(mic.name, objs).get("Latency"), "Output"),
            "meaning": "PipeWire's declared (nominal) latencies in quantum multiples + samples + ns; "
                       "not acoustic measurements"}


# ---------------------------------------------------------------------------- measurement
def measure(sink_name: str, mic_name: str, *, confirmed: bool, bursts: int = 10, volume: float = 15.0,
            quantum: int = 256, cfg: dict | None = None, save: bool = True, label: str | None = None,
            job=None) -> dict:
    if np is None:
        raise LabError("python-numpy is required for the Latency Lab")
    if not confirmed:
        raise LabError("the Latency Lab plays short test bursts: re-run with --yes (and keep the volume low)")
    cfg = cfg or paths.load_config()
    vol = max(1.0, min(float(volume), float(cfg.get("volume_cap", 20))))
    objs = pw.dump()
    sink, mic = pw.find(sink_name, objs), pw.find(mic_name, objs)
    if not sink:
        raise LabError("output not found")
    if not mic:
        raise LabError("microphone not found (connect the Fifine or pass --mic <node.name>)")
    bursts = max(4, min(int(bursts), 30))
    lead = 1.2 if sink.transport == "bluetooth" else 0.6  # A2DP stream start-up
    sig, _ = build_signal(bursts, lead)
    paths.ensure(paths.RUNTIME)
    wav = paths.RUNTIME / "lab-signal.wav"
    write_wav(wav, sig)
    if job:
        job.check()  # a cancelled job never starts a new recording/playback
    lat = f"{int(quantum)}/{RATE}"
    common = f"node.autoconnect=false node.dont-reconnect=true node.latency={lat}"
    rec = subprocess.Popen(["pw-record", "--raw", "--format", "f32", "--rate", str(RATE), "--channels", "2",
                            "-P", f"node.name={REC} {common}", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    chunks: list[bytes] = []
    reader = threading.Thread(target=lambda: [chunks.append(b) for b in iter(lambda: rec.stdout.read(4096), b"")],
                              daemon=True)
    reader.start()
    play = t = None
    aborted, probe, early = None, {}, None
    paths.log("lab.start", transport=sink.transport, codec=sink.codec, volume=vol, quantum=quantum, bursts=bursts)
    try:
        _wait_node(REC, rec)
        if job:
            job.check()
        play = subprocess.Popen(["pw-play", "--volume", f"{vol / 100:.3f}", "-P",
                                 f"node.name={PLAY} media.role=Music {common}", str(wav)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _wait_node(PLAY, play)
        rec_in = sorted(pw.ports(REC, "in"))
        fl = next(p for p in rec_in if p.endswith("FL"))
        fr = next(p for p in rec_in if p.endswith("FR"))
        pw.link(_first_port(PLAY, "out"), fl)
        pw.link(_first_port(mic.name, "out"), fr)
        pw.link_nodes(PLAY, sink.name)
        dur = sig.size / RATE

        def sample():
            probe["graph"] = pw.node_latency(PLAY)
            probe["xruns"] = pw.xruns([PLAY, REC, sink.name])
        t = threading.Timer(max(1.0, dur - 2.2), sample)
        t.daemon = True  # never keeps a cancelled process alive
        t.start()
        deadline = time.monotonic() + dur + 3
        next_check = time.monotonic() + 1.0
        while play.poll() is None and time.monotonic() < deadline:
            if job and job.cancelled():
                play.kill()
                aborted = "cancelled by PANIC"
                break
            if not pw.find(sink.name):
                aborted = "output disappeared during the test"
                play.kill()
                break
            if time.monotonic() >= next_check:  # acoustic loss: stop as early as possible
                next_check = time.monotonic() + 0.5
                data = b"".join(list(chunks))
                live = np.frombuffer(data[: len(data) // 8 * 8], dtype="<f4").reshape(-1, 2)
                state = early_check(live[:, 0].astype(float), live[:, 1].astype(float), bursts) if live.size else None
                if state:
                    play.kill()
                    early = state
                    aborted = ("speaker stopped being heard (two consecutive bursts missed) - stopped early"
                               if state == "lost" else
                               "the microphone did not hear the first bursts - stopped (move the mic closer or "
                               "raise its gain; the test volume is never raised automatically)")
                    break
            time.sleep(0.1)
        t.join(5)
        time.sleep(0.3)
    finally:
        if t is not None:
            t.cancel()
        for p in (play, rec):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(2)
                except subprocess.TimeoutExpired:
                    p.kill()
        reader.join(2)
    data = b"".join(chunks)
    raw = np.frombuffer(data[: len(data) // 8 * 8], dtype="<f4").reshape(-1, 2)
    ref, micsig = raw[:, 0].astype(float), raw[:, 1].astype(float)
    res = {"kind": "ogs-latency/1", "when": time.strftime("%Y-%m-%dT%H:%M:%S"), "label": label,
           "transport": sink.transport, "codec": sink.codec, "output": sink.description,
           "microphone": mic.description, "volume_percent": vol, "quantum_requested": quantum,
           "graph_measured": probe.get("graph"), "xruns": probe.get("xruns"), "bursts_sent": bursts,
           "aborted": aborted, "early_stop": early,
           "what_is_measured": "acoustic output latency: player node -> speaker -> air -> microphone -> graph "
                               "(includes the microphone capture path)"}
    if raw.shape[0]:
        res.update(analyse(ref, micsig, bursts))
        res["mic_peak_dbfs"] = round(20 * math.log10(max(1e-9, float(np.max(np.abs(micsig))))), 1)
    objs = pw.dump()
    res["nominal"] = _nominal(sink, mic, objs)
    res["cube_e2e_estimate"] = cube_estimate(res, quantum, objs)
    if early == "lost":
        res["audio_lost_suspected"] = True
    if res.get("audio_lost_suspected") or (aborted and early != "silent" and aborted != "cancelled by PANIC"):
        paths.log("jbl.incident", during="latency-lab", transport=sink.transport, codec=sink.codec,
                  reason=aborted or "bursts stopped being heard")
        res["incident"] = "test stopped/flagged: the speaker may have lost audio. Do not repeat; check the speaker."
    paths.log("lab.done", transport=sink.transport, codec=sink.codec,
              median=(res.get("latency_ms") or {}).get("median"), detected=res.get("detected"))
    if save:
        paths.ensure(RESULTS)
        out = RESULTS / f"{paths.stamp()}-{sink.transport}-{sink.codec or 'pcm'}-q{quantum}.json"
        out.write_text(json.dumps(res, indent=2))
        res["file"] = str(out)
    return res


def _param_ms(p: dict | None, quantum: int) -> float:
    if not p:
        return 0.0
    return (float(p.get("maxQuantum") or 0) * quantum + float(p.get("maxRate") or 0)) / RATE * 1000 \
        + float(p.get("maxNs") or 0) / 1e6


def cube_estimate(res: dict, quantum: int, objs) -> dict | None:
    """Guitar -> Cube Baby -> USB -> graph -> speaker, as an *estimate*: nominal capture + quantum + measured output."""
    cube = pw.auto_input(objs)
    med = (res.get("latency_ms") or {}).get("median")
    if not cube or med is None:
        return None
    cap = None
    for p in pw.node_params(cube.name, objs).get("Latency") or []:
        if p.get("direction") == "Output":
            cap = p
    cap_ms = _param_ms(cap, quantum)
    return {"ms": round(cap_ms + quantum / RATE * 1000 + med, 2), "capture_nominal_ms": round(cap_ms, 2),
            "monitor_quantum_ms": round(quantum / RATE * 1000, 2), "measured_output_ms": med,
            "kind": "estimate (nominal capture + quantum + acoustic output); the pedal's own DSP is not included"}


def is_stable(r: dict, bursts: int) -> bool:
    s = r.get("latency_ms")
    xr = r.get("xruns") or {}
    lab_xruns = sum(v or 0 for k, v in xr.items() if k in (PLAY, REC))
    return bool(s and not r.get("aborted") and not r.get("audio_lost_suspected")
                and r.get("detected", 0) >= bursts - 1 and lab_xruns == 0
                and s["jitter_std"] <= 3.0 and s["jitter_p95_minus_median"] <= 6.0)


def verdict(median_ms: float | None) -> dict:
    if median_ms is None:
        return {"live_guitar": "unknown", "text": "no valid measurement"}
    if median_ms < 20:
        return {"live_guitar": "ok", "text": "below the experimental 20 ms target"}
    if median_ms < 35:
        return {"live_guitar": "marginal", "text": "playable for some players, noticeably late for others; "
                                                    "USB-C recommended for live guitar"}
    return {"live_guitar": "not-recommended",
            "text": "too late for live guitar: use USB-C for playing, Bluetooth for backing tracks and listening"}


def results(limit: int = 20) -> list[dict]:
    if not RESULTS.exists():
        return []
    out = []
    for f in sorted(RESULTS.glob("*.json"), reverse=True)[:limit]:
        try:
            r = json.loads(f.read_text())
        except ValueError:
            continue
        out.append({"file": f.name, "when": r.get("when"), "transport": r.get("transport"), "codec": r.get("codec"),
                    "quantum": r.get("quantum_requested"), "latency_ms": r.get("latency_ms"),
                    "detected": r.get("detected"), "bursts": r.get("bursts_sent"), "label": r.get("label")})
    return out


# ---------------------------------------------------------------------------- optimizer / benchmark
QUANTA = (64, 128, 256, 512)


def optimize(mic_name: str, *, confirmed: bool, cfg: dict, bursts: int = 6, volume: float = 12.0,
             quanta=QUANTA, progress=None, job=None) -> dict:
    """Try every codec the JBL offered x every quantum; keep the fastest *stable* combination.

    Stable = all bursts heard (at most one miss), no xrun on the lab nodes, jitter std <= 3 ms and
    p95 - median <= 6 ms.  The winner is saved as cfg['bt_optimized']; the codec in use at the end
    is the winner's (the original is backed up and restorable with ``jbl restore-defaults``).
    """
    from ..jbl import bluetooth, transport
    if not confirmed:
        raise LabError("optimize plays short low-volume bursts for each combination: re-run with --yes")
    info = bluetooth.codecs()
    if not info["connected"]:
        raise LabError("connect the JBL over Bluetooth first (guitar-studio jbl connect bluetooth)")
    offered = [o["codec"] for o in info["offered_by_speaker"] if o.get("available") != "no"] or [info.get("active")]
    runs = []
    for codec in offered:
        if not codec:
            continue
        if job:
            job.check()
        if transport.candidates()["bluetooth"] and transport.candidates()["bluetooth"].codec != codec:
            sw = bluetooth.set_codec(codec)
            if not sw["confirmed"]:
                runs.append({"codec": codec, "skipped": f"codec switch not confirmed (active: {sw['active']})"})
                continue
            time.sleep(1.0)
        for q in quanta:
            bt = transport.candidates()["bluetooth"]
            if not bt:
                runs.append({"codec": codec, "quantum": q, "aborted": "Bluetooth sink disappeared"})
                paths.log("jbl.incident", during="optimize", reason="Bluetooth sink disappeared")
                return {"aborted": "Bluetooth sink disappeared - optimization stopped", "runs": runs}
            if progress:
                progress(f"{codec} @ {q}")
            if job:
                job.check()
            r = measure(bt.name, mic_name, confirmed=True, bursts=bursts, volume=volume, quantum=q, cfg=cfg,
                        label=f"optimize {codec} q{q}", job=job)
            r["stable"] = is_stable(r, bursts)
            runs.append({"codec": codec, "quantum": q, "stable": r["stable"], "latency_ms": r.get("latency_ms"),
                         "detected": r.get("detected"), "xruns": r.get("xruns"), "file": r.get("file"),
                         "graph_measured": r.get("graph_measured")})
            if r.get("aborted") or r.get("audio_lost_suspected"):
                return {"aborted": r.get("incident") or r.get("aborted"), "runs": runs}
    stable = [x for x in runs if x.get("stable")]
    best = min(stable, key=lambda x: (x["latency_ms"]["median"], x["latency_ms"]["p95"]), default=None)
    out = {"runs": runs, "best": best, "verdict": verdict(best["latency_ms"]["median"] if best else None)}
    if best:
        if transport.candidates()["bluetooth"] and transport.candidates()["bluetooth"].codec != best["codec"]:
            bluetooth.set_codec(best["codec"])
        cfg["bt_optimized"] = {"codec": best["codec"], "quantum": best["quantum"],
                               "median_ms": best["latency_ms"]["median"], "p95_ms": best["latency_ms"]["p95"],
                               "when": time.strftime("%Y-%m-%dT%H:%M:%S")}
        paths.save_config(cfg)
    paths.log("jbl.optimize", best=best and {k: best[k] for k in ("codec", "quantum")},
              verdict=out["verdict"]["live_guitar"])
    return out


def benchmark(mic_name: str, *, confirmed: bool, cfg: dict, bursts: int = 10, volume: float = 12.0,
              quantum: int | None = None, job=None) -> dict:
    """Same test on every JBL transport present right now (USB-C and/or Bluetooth)."""
    from ..jbl import transport
    if not confirmed:
        raise LabError("benchmark plays short low-volume bursts on each transport: re-run with --yes")
    q = int(quantum or cfg.get("latency", 256))
    out = {}
    for kind, node in transport.candidates().items():
        if not node:
            out[kind] = {"available": False}
            continue
        if job:
            job.check()
        r = measure(node.name, mic_name, confirmed=True, bursts=bursts, volume=volume, quantum=q, cfg=cfg,
                    label=f"benchmark {kind}", job=job)
        out[kind] = {"available": True, "codec": r.get("codec"), "latency_ms": r.get("latency_ms"),
                     "detected": r.get("detected"), "stable": is_stable(r, bursts), "file": r.get("file"),
                     "verdict": verdict((r.get("latency_ms") or {}).get("median"))}
        if r.get("aborted") or r.get("audio_lost_suspected"):
            out["aborted"] = r.get("incident") or r.get("aborted")
            break
    return {"quantum": q, "results": out}
