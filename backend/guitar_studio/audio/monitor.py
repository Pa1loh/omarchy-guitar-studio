"""Live monitoring: guitar source -> (optional Linux FX) -> selected sink.

Safety model (JBL safe mode, docs/SAFETY.md):
  * the playback stream is created with node.autoconnect=false, then muted at volume 0,
    and only then linked to the sink -> no transient on start;
  * volume changes are ramps (default 600 ms), never jumps;
  * the stream volume can never exceed ``volume_cap`` (default 20 %);
  * capture uses node.dont-fallback/dont-reconnect so that unplugging the pedal can never
    silently route the laptop microphone to the speaker;
  * ``panic`` mutes instantly and tears the stream down;
  * nothing is ever started automatically.

A small supervisor process owns pw-loopback.  The CLI talks to it through a state file
and signals (SIGHUP: re-read volume, SIGUSR1: panic, SIGTERM: ramp down and exit).
"""
from __future__ import annotations

import json
import math
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from .. import paths
from . import pipewire as pw

STATE = paths.RUNTIME / "monitor.json"
PLAYBACK = "ogs.monitor.playback"
CAPTURE = "ogs.monitor.capture"


class MonitorError(RuntimeError):
    pass


def read_state() -> dict | None:
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        return None
    try:
        os.kill(st["pid"], 0)
    except (OSError, KeyError, TypeError):
        STATE.unlink(missing_ok=True)
        return None
    return st


def _write_state(st: dict) -> None:
    paths.ensure(paths.RUNTIME)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st))
    tmp.replace(STATE)


def amplitude(percent: float) -> float:
    """Stream volume percent -> linear amplitude (100 % = unity)."""
    return max(0.0, min(1.0, percent / 100.0))


def capped(percent: float, cfg: dict) -> float:
    return max(0.0, min(float(percent), float(cfg.get("volume_cap", 20))))


def resolve(cfg: dict, input_name: str | None = None, output_name: str | None = None) -> tuple[pw.Node, pw.Node]:
    objs = pw.dump()
    src = pw.find(input_name or cfg.get("input") or "", objs) if (input_name or cfg.get("input")) else pw.auto_input(objs)
    if not src:
        raise MonitorError("guitar input not found (connect the Cube Baby or choose an input)")
    if output_name or cfg.get("output"):
        dst = pw.find(output_name or cfg["output"], objs)
    else:
        dst = pw.auto_output(objs)
        if not dst:
            name = pw.default_sink_name()
            dst = pw.find(name, objs) if name else None
    if not dst:
        raise MonitorError("no output found (connect the JBL in USB mode or choose an output)")
    if src.role == dst.role == "cubebaby":
        pass  # pedal headphone out is a valid sink
    return src, dst


# --------------------------------------------------------------------------- CLI side
def start(cfg: dict, input_name=None, output_name=None, volume=None, latency=None) -> dict:
    if read_state():
        raise MonitorError("monitoring is already running")
    if not pw.available():
        raise MonitorError("PipeWire tools (pw-dump, pw-cli, pw-link, pw-loopback) are missing")
    src, dst = resolve(cfg, input_name, output_name)
    vol = capped(volume if volume is not None else cfg.get("volume", 15), cfg)
    lat = int(latency or cfg.get("latency", 256))
    args = [sys.executable, "-m", "guitar_studio", "_supervise",
            "--input", src.name, "--output", dst.name, "--volume", str(vol), "--latency", str(lat)]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2]) + os.pathsep + env.get("PYTHONPATH", "")
    paths.ensure(paths.STATE)
    log = open(paths.STATE / "supervisor.log", "a")
    proc = subprocess.Popen(args, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        st = read_state()
        if st and st.get("phase") in ("running", "error"):
            if st["phase"] == "error":
                raise MonitorError(st.get("error", "supervisor failed"))
            return st
        if proc.poll() is not None:
            raise MonitorError("supervisor exited early; see `guitar-studio logs`")
        time.sleep(0.1)
    return read_state() or {"phase": "starting", "pid": proc.pid}


def set_volume(cfg: dict, percent: float) -> dict:
    vol = capped(percent, cfg)
    st = read_state()
    if not st:
        return {"running": False, "volume": vol}
    st["target_volume"] = vol
    _write_state(st)
    os.kill(st["pid"], signal.SIGHUP)
    return {"running": True, "volume": vol, "capped": vol < float(percent)}


def stop(panic: bool = False, wait: float = 5.0) -> dict:
    st = read_state()
    if not st:
        _kill_orphans()
        return {"running": False}
    os.kill(st["pid"], signal.SIGUSR1 if panic else signal.SIGTERM)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline and read_state():
        time.sleep(0.05)
    if read_state():
        os.kill(st["pid"], signal.SIGKILL)
        STATE.unlink(missing_ok=True)
    _kill_orphans()
    return {"running": False, "stopped": True, "panic": panic}


def _kill_orphans() -> None:
    subprocess.run(["pkill", "-f", "pw-loopback -n ogs.monitor"], capture_output=True)
    subprocess.run(["pkill", "-f", f"pipewire -c {paths.RUNTIME / 'fx.conf'}"], capture_output=True)


def status() -> dict:
    st = read_state()
    if not st:
        return {"running": False}
    st = dict(st)
    st["running"] = True
    try:
        st["links"] = pw.links_of(PLAYBACK)
        st["measured_latency"] = pw.node_latency(PLAYBACK)
    except pw.PipeWireError as e:
        st["warning"] = str(e)
    return st


# ---------------------------------------------------------------------- supervisor side
class Supervisor:
    def __init__(self, input_name: str, output_name: str, volume: float, latency: int, ramp_ms: int):
        self.input, self.output = input_name, output_name
        self.target = volume
        self.current = 0.0
        self.latency = latency
        self.ramp_ms = ramp_ms
        self.proc: subprocess.Popen | None = None
        self.linked = False
        self.flags = {"hup": False, "term": False, "panic": False}
        self.state = {"pid": os.getpid(), "input": input_name, "output": output_name,
                      "target_volume": volume, "volume": 0.0, "latency_requested": latency,
                      "phase": "starting", "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
                      "reconnects": 0}

    def save(self, **kw):
        self.state.update(kw)
        self.state["volume"] = round(self.current, 2)
        _write_state(self.state)

    def spawn(self):
        lat = f"{self.latency}/48000"
        cap = (f"node.name = {CAPTURE} node.description = \"Guitar Studio input\" target.object = \"{self.input}\" "
               f"node.dont-fallback = true node.dont-reconnect = true node.dont-move = true node.latency = {lat}")
        play = (f"node.name = {PLAYBACK} node.description = \"Guitar Studio monitor\" node.autoconnect = false "
                f"node.dont-reconnect = true node.dont-move = true node.latency = {lat} media.role = Music")
        cfg = paths.load_config()
        from ..dsp import chain
        if chain.any_enabled(cfg.get("fx", {})):
            conf = paths.RUNTIME / "fx.conf"
            paths.ensure(paths.RUNTIME)
            conf.write_text(chain.render(cfg.get("fx", {}), cap, play, self.latency))
            cmd = ["pipewire", "-c", str(conf)]
            self.state["fx"] = [k for k, v in chain.merged(cfg.get("fx", {})).items() if v["enabled"]]
        else:
            cmd = ["pw-loopback", "-n", "ogs.monitor", "-i", cap, "-o", play]
            self.state["fx"] = []
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if pw.find(PLAYBACK):
                pw.set_volume(PLAYBACK, 0.0, mute=True)
                self.current = 0.0
                return
            if self.proc.poll() is not None:
                raise MonitorError("pw-loopback exited: " + (self.proc.stderr.read().decode()[-300:] if self.proc.stderr else ""))
            time.sleep(0.05)
        raise MonitorError("pw-loopback did not create its playback node")

    def connect(self):
        pw.link_nodes(PLAYBACK, self.output)
        self.linked = True

    def ramp_to(self, target: float):
        steps = max(1, int(self.ramp_ms / 25))
        start = self.current
        # interpolate in dB-ish space (amplitude^2) to avoid a jump near zero
        for i in range(1, steps + 1):
            if self.flags["panic"]:
                return
            f = i / steps
            f = 0.5 - 0.5 * math.cos(math.pi * f)  # raised cosine
            self.current = start + (target - start) * f
            pw.set_volume(PLAYBACK, amplitude(self.current), mute=self.current <= 0.0)
            time.sleep(self.ramp_ms / 1000 / steps)
        self.current = target

    def teardown(self, panic: bool):
        try:
            if panic:
                pw.set_volume(PLAYBACK, 0.0, mute=True)
            elif self.linked:
                self.ramp_to(0.0)
        except pw.PipeWireError:
            pass
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.linked = False

    def devices_present(self) -> bool:
        objs = pw.dump()
        return pw.find(self.input, objs) is not None and pw.find(self.output, objs) is not None

    def run(self):
        signal.signal(signal.SIGHUP, lambda *_: self.flags.__setitem__("hup", True))
        signal.signal(signal.SIGTERM, lambda *_: self.flags.__setitem__("term", True))
        signal.signal(signal.SIGINT, lambda *_: self.flags.__setitem__("term", True))
        signal.signal(signal.SIGUSR1, lambda *_: self.flags.__setitem__("panic", True))
        try:
            self.spawn()
            self.connect()
            self.save(phase="running")
            paths.log("monitor.start", input=self.input, output=self.output, volume=self.target, latency=self.latency)
            self.ramp_to(self.target)
            self.save()
            last_check = 0.0
            while True:
                if self.flags["panic"]:
                    self.teardown(panic=True)
                    paths.log("monitor.panic")
                    break
                if self.flags["term"]:
                    self.teardown(panic=False)
                    paths.log("monitor.stop")
                    break
                if self.flags["hup"]:
                    self.flags["hup"] = False
                    try:
                        st = json.loads(STATE.read_text())
                        self.target = float(st.get("target_volume", self.target))
                    except (OSError, ValueError):
                        pass
                    self.ramp_to(self.target)
                    self.save(target_volume=self.target)
                now = time.monotonic()
                if now - last_check > 1.5:
                    last_check = now
                    self.watch()
                time.sleep(0.05)
        except Exception as e:  # noqa: BLE001 - report everything to the CLI
            paths.log("monitor.error", error=str(e))
            self.teardown(panic=True)
            self.save(phase="error", error=str(e))
            time.sleep(1)
        finally:
            STATE.unlink(missing_ok=True)

    def watch(self):
        """Hotplug: drop to silence when a device goes away, re-link (from 0, ramped) when it returns."""
        try:
            present = self.devices_present()
        except pw.PipeWireError:
            return
        alive = self.proc is not None and self.proc.poll() is None
        if self.linked and (not present or not alive):
            self.teardown(panic=True)
            self.current = 0.0
            self.save(phase="waiting-device")
            paths.log("monitor.device-lost")
        elif not self.linked and present:
            self.spawn()
            self.connect()
            self.state["reconnects"] += 1
            self.save(phase="running")
            paths.log("monitor.reconnected")
            self.ramp_to(self.target)
            self.save()


def supervise(input_name: str, output_name: str, volume: float, latency: int) -> int:
    cfg = paths.load_config()
    sup = Supervisor(input_name, output_name, capped(volume, cfg), latency, int(cfg.get("ramp_ms", 600)))
    sup.run()
    return 0
