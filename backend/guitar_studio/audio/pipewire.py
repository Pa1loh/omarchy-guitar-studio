"""PipeWire graph queries through pw-dump / pw-cli / pw-link.

Nodes are always addressed by their persistent ``node.name``; numeric ids are resolved
at the moment of use and never stored.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass

CUBE_IDS = ("0x301a", "0x5555")
JBL_IDS = ("0x0ecb", "0x214e")


class PipeWireError(RuntimeError):
    pass


def available() -> bool:
    return all(shutil.which(t) for t in ("pw-dump", "pw-cli", "pw-link", "pw-loopback"))


def run(args: list[str], timeout: float = 5.0, check: bool = True) -> str:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise PipeWireError(f"{args[0]} not installed") from e
    except subprocess.TimeoutExpired as e:
        raise PipeWireError(f"{args[0]} timed out") from e
    if check and r.returncode != 0:
        raise PipeWireError(f"{' '.join(args[:3])}: {r.stderr.strip() or r.returncode}")
    return r.stdout


def dump() -> list[dict]:
    return json.loads(run(["pw-dump"], timeout=8) or "[]")


@dataclass
class Node:
    id: int
    name: str
    description: str
    media_class: str
    device_vid: str | None
    device_pid: str | None
    props: dict
    state: str | None

    @property
    def role(self) -> str | None:
        ids = (self.device_vid, self.device_pid)
        if ids == CUBE_IDS:
            return "cubebaby"
        if ids == JBL_IDS:
            return "jbl"
        return None

    def to_dict(self) -> dict:
        return {"name": self.name, "description": self.description, "class": self.media_class,
                "role": self.role, "state": self.state,
                "rate": self.props.get("audio.rate"), "channels": self.props.get("audio.channels"),
                "api": self.props.get("device.api") or self.props.get("factory.name")}


def nodes(objs: list[dict] | None = None) -> list[Node]:
    objs = objs if objs is not None else dump()
    devices = {}
    for o in objs:
        if o.get("type") == "PipeWire:Interface:Device":
            pr = (o.get("info") or {}).get("props") or {}
            devices[o["id"]] = (str(pr.get("device.vendor.id", "")).lower() or None,
                                str(pr.get("device.product.id", "")).lower() or None)
    out = []
    for o in objs:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        info = o.get("info") or {}
        pr = info.get("props") or {}
        mc = pr.get("media.class", "")
        if not mc.startswith(("Audio/", "Stream/")):
            continue
        vid, pid = devices.get(pr.get("device.id"), (None, None))
        out.append(Node(o["id"], pr.get("node.name", ""), pr.get("node.description") or pr.get("node.nick") or "",
                        mc, vid, pid, pr, info.get("state")))
    return out


def default_sink_name() -> str | None:
    try:
        out = run(["pw-metadata", "-n", "default", "0", "default.audio.sink"], check=False)
    except PipeWireError:
        return None
    for line in out.splitlines():
        if "default.audio.sink" in line and "value:" in line:
            try:
                val = line.split("value:'", 1)[1].split("'", 1)[0]
                return json.loads(val).get("name")
            except (IndexError, ValueError):
                return None
    return None


def find(name: str, objs: list[dict] | None = None) -> Node | None:
    for n in nodes(objs):
        if n.name == name:
            return n
    return None


def sources(objs=None) -> list[Node]:
    return [n for n in nodes(objs) if n.media_class == "Audio/Source"]


def sinks(objs=None) -> list[Node]:
    return [n for n in nodes(objs) if n.media_class == "Audio/Sink"]


def auto_input(objs=None) -> Node | None:
    return next((n for n in sources(objs) if n.role == "cubebaby"), None)


def auto_output(objs=None) -> Node | None:
    return next((n for n in sinks(objs) if n.role == "jbl"), None)


def ports(node_name: str, direction: str) -> list[str]:
    """direction: 'out' or 'in'. Returns full 'node:port' names (no monitor ports)."""
    flag = "-o" if direction == "out" else "-i"
    out = run(["pw-link", flag], check=False)
    res = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith(node_name + ":") and "monitor" not in line.split(":", 1)[1]:
            res.append(line)
    return res


def link(out_port: str, in_port: str) -> None:
    run(["pw-link", out_port, in_port], check=False)


def link_nodes(src: str, dst: str) -> list[tuple[str, str]]:
    outs, ins = ports(src, "out"), ports(dst, "in")
    if not outs or not ins:
        raise PipeWireError(f"no ports to link {src} -> {dst}")
    pairs = []

    def suffix(p: str) -> str:
        return p.rsplit("_", 1)[-1]
    by_suffix = {suffix(i): i for i in ins}
    for o in outs:
        target = by_suffix.get(suffix(o))
        if target:
            pairs.append((o, target))
    if not pairs:  # mono <-> stereo: fan out
        pairs = [(outs[i % len(outs)], ins[i]) for i in range(len(ins))] if len(outs) < len(ins) else \
                [(outs[i], ins[i % len(ins)]) for i in range(len(outs))]
    for o, i in pairs:
        link(o, i)
    return pairs


def links_of(node_name: str) -> list[str]:
    out = run(["pw-link", "-l"], check=False)
    res, cur = [], None
    for line in out.splitlines():
        if not line.startswith(" "):
            cur = line.strip()
        elif cur and cur.startswith(node_name + ":"):
            res.append(f"{cur} {line.strip()}")
    return res


def set_volume(node_name: str, amplitude: float, mute: bool = False, channels: int = 2) -> None:
    n = find(node_name)
    if not n:
        raise PipeWireError(f"node {node_name} not found")
    vols = ", ".join(f"{amplitude:.5f}" for _ in range(channels))
    run(["pw-cli", "set-param", str(n.id), "Props",
         f'{{ "mute": {"true" if mute else "false"}, "channelVolumes": [ {vols} ] }}'])


def graph_settings() -> dict:
    out = run(["pw-metadata", "-n", "settings"], check=False)
    res = {}
    for line in out.splitlines():
        if "key:'" in line and "value:'" in line:
            k = line.split("key:'", 1)[1].split("'", 1)[0]
            v = line.split("value:'", 1)[1].split("'", 1)[0]
            res[k] = v
    return res


def node_latency(node_name: str) -> dict:
    """Quantum/rate the graph actually runs this node's driver at (from pw-top batch output)."""
    n = find(node_name)
    if not n:
        return {}
    try:
        out = run(["pw-top", "-b", "-n", "2"], timeout=6, check=False)
    except PipeWireError:
        return {}
    best = {}
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 9 and cols[1] == str(n.id):
            try:
                quant, rate = int(cols[2]), int(cols[3])
            except ValueError:
                continue
            if quant and rate:
                best = {"quantum": quant, "rate": rate, "ms": round(quant / rate * 1000, 2),
                        "busy": cols[5]}
    return best
