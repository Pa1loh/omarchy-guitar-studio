"""PipeWire graph queries through pw-dump / pw-cli / pw-link.

Nodes are always addressed by their persistent ``node.name``; numeric ids are resolved
at the moment of use and never stored.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass

CUBE_IDS = ("0x301a", "0x5555")
JBL_IDS = ("0x0ecb", "0x214e")
JBL_NAME_HINT = "boombox 4"
_MAC = re.compile(r"([0-9A-Fa-f]{2}[:_]){5}[0-9A-Fa-f]{2}")


def redact_name(name: str | None) -> str | None:
    """Node names of Bluetooth devices embed the MAC address; never show it."""
    return _MAC.sub("XX", name) if name else name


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
    def api(self) -> str | None:
        return self.props.get("device.api") or ("bluez5" if self.name.startswith("bluez_") else None)

    @property
    def role(self) -> str | None:
        vid = (self.device_vid or "").replace("bluetooth:", "0x").replace("usb:", "0x")
        ids = (vid, self.device_pid)
        if ids == CUBE_IDS:
            return "cubebaby"
        if ids == JBL_IDS:
            return "jbl"
        if self.api == "bluez5" and JBL_NAME_HINT in (self.description or "").lower():
            return "jbl"
        return None

    @property
    def transport(self) -> str | None:
        """'usb' / 'bluetooth' / other device.api, for the sink this node represents."""
        api = self.api
        if api == "bluez5":
            return "bluetooth"
        if api == "alsa":
            return "usb" if self.props.get("device.bus") == "usb" or self.role in ("jbl", "cubebaby") else "alsa"
        return api

    @property
    def codec(self) -> str | None:
        return self.props.get("api.bluez5.codec")

    def to_dict(self) -> dict:
        return {"name": self.name, "description": self.description, "class": self.media_class,
                "role": self.role, "state": self.state, "transport": self.transport, "codec": self.codec,
                "rate": self.props.get("audio.rate"), "channels": self.props.get("audio.channels"),
                "api": self.props.get("device.api") or self.props.get("factory.name")}


def nodes(objs: list[dict] | None = None) -> list[Node]:
    objs = objs if objs is not None else dump()
    devices = {}
    for o in objs:
        if o.get("type") == "PipeWire:Interface:Device":
            pr = (o.get("info") or {}).get("props") or {}
            devices[o["id"]] = (str(pr.get("device.vendor.id", "")).lower() or None,
                                str(pr.get("device.product.id", "")).lower() or None,
                                {k: pr[k] for k in ("device.bus", "device.api", "api.bluez5.codec") if k in pr})
    out = []
    for o in objs:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        info = o.get("info") or {}
        pr = info.get("props") or {}
        mc = pr.get("media.class", "")
        if not mc.startswith(("Audio/", "Stream/")):
            continue
        vid, pid, dprops = devices.get(pr.get("device.id"), (None, None, {}))
        pr = {**dprops, **pr}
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
    existing = set(link_pairs(src))
    for o, i in pairs:
        if (o, i) not in existing:  # never create duplicate links
            link(o, i)
    return pairs


def link_pairs(node_name: str) -> list[tuple[str, str]]:
    """(out_port, in_port) for every link leaving ``node_name``."""
    out = run(["pw-link", "-l"], check=False)
    res, cur = [], None
    for line in out.splitlines():
        if not line.startswith(" "):
            cur = line.strip()
        elif cur and cur.startswith(node_name + ":"):
            mark, _, peer = line.strip().partition(" ")
            if mark == "|->":
                res.append((cur, peer.strip()))
    return res


def unlink_all(node_name: str, keep: str | None = None) -> int:
    """Remove links leaving ``node_name`` (except those to ``keep``). Returns how many were removed."""
    n = 0
    for o, i in link_pairs(node_name):
        if keep and i.startswith(keep + ":"):
            continue
        run(["pw-link", "-d", o, i], check=False)
        n += 1
    return n


def link_targets(node_name: str) -> list[str]:
    """Names of the nodes ``node_name`` currently feeds (to confirm the route really in use)."""
    return sorted({i.split(":", 1)[0] for _, i in link_pairs(node_name)})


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
                        "busy": cols[5], "errors": _int(cols[8])}
    return best


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def xruns(node_names: list[str]) -> dict:
    """ERR counter (xruns/underruns as counted by the graph) per node, from pw-top."""
    objs = dump()
    ids = {str(n.id): n.name for n in nodes(objs) if n.name in node_names}
    try:
        out = run(["pw-top", "-b", "-n", "2"], timeout=6, check=False)
    except PipeWireError:
        return {}
    res = {}
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 9 and cols[1] in ids:
            res[ids[cols[1]]] = _int(cols[8])
    return res


def node_params(node_name: str, objs: list[dict] | None = None) -> dict:
    """Latency / ProcessLatency params a node reports (nominal, as declared by the node)."""
    objs = objs if objs is not None else dump()
    for o in objs:
        pr = ((o.get("info") or {}).get("props") or {})
        if o.get("type") == "PipeWire:Interface:Node" and pr.get("node.name") == node_name:
            params = (o.get("info") or {}).get("params") or {}
            return {"Latency": params.get("Latency"), "ProcessLatency": params.get("ProcessLatency"),
                    "node.latency": pr.get("node.latency")}
    return {}
