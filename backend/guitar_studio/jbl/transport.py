"""JBL dual transport: USB-C audio vs Bluetooth A2DP, with an Auto policy.

Rules (docs/JBL.md, docs/SEGURANCA.md):
  * only the plugin's own monitoring stream is moved; the system default output is never touched;
  * a switch is: ramp to 0 -> remove every old link -> link the new sink (no duplicates) -> ramp up;
  * the transport reported as "active" is read back from the real PipeWire links, not assumed;
  * MAC addresses never leave this module (node names are redacted in every result);
  * the preference ("usb" | "bluetooth" | "auto") is persisted in config.json.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time

from .. import paths
from ..audio import monitor
from ..audio import pipewire as pw

MODES = ("usb", "bluetooth", "auto")


def _bt_address() -> str | None:
    """MAC of the paired JBL (internal use only, never returned)."""
    if not shutil.which("bluetoothctl"):
        return None
    out = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True, timeout=5).stdout
    for line in out.splitlines():
        m = re.match(r"Device ([0-9A-F:]{17}) (.+)", line.strip())
        if m and "boombox 4" in m.group(2).lower():
            return m.group(1)
    return None


def _is_jbl_bt(node: pw.Node, mac: str | None) -> bool:
    if node.api != "bluez5" or node.media_class != "Audio/Sink":
        return False
    if mac and mac.replace(":", "_") in node.name:
        return True
    return node.role == "jbl"


def candidates(objs: list[dict] | None = None) -> dict:
    """{'usb': Node|None, 'bluetooth': Node|None} - the JBL sinks currently in the graph."""
    test = os.environ.get("OGS_TEST_JBL_SINKS")  # test hook: "usb=<node>,bluetooth=<node>" (virtual sinks)
    if test is not None:
        names = dict(kv.split("=", 1) for kv in test.split(",") if "=" in kv)
        if not any(names.values()):
            return {"usb": None, "bluetooth": None}
        objs = objs if objs is not None else pw.dump()
        return {k: pw.find(names[k], objs) if names.get(k) else None for k in ("usb", "bluetooth")}
    objs = objs if objs is not None else pw.dump()
    mac = _bt_address()
    sinks = pw.sinks(objs)
    usb = next((n for n in sinks if n.role == "jbl" and n.api == "alsa"), None)
    bt = next((n for n in sinks if _is_jbl_bt(n, mac)), None)
    return {"usb": usb, "bluetooth": bt}


def choose(mode: str, cfg: dict, objs: list[dict] | None = None) -> tuple[str | None, pw.Node | None]:
    """Apply the policy. Auto: USB-C first, Bluetooth as fallback if ``jbl_auto_bluetooth`` (default on)."""
    c = candidates(objs)
    if mode == "usb":
        return ("usb", c["usb"]) if c["usb"] else (None, None)
    if mode == "bluetooth":
        return ("bluetooth", c["bluetooth"]) if c["bluetooth"] else (None, None)
    if c["usb"]:
        return "usb", c["usb"]
    if c["bluetooth"] and cfg.get("jbl_auto_bluetooth", True):
        return "bluetooth", c["bluetooth"]
    return None, None


def describe(node: pw.Node | None) -> dict | None:
    if not node:
        return None
    return {"node": pw.redact_name(node.name), "description": node.description, "transport": node.transport,
            "codec": node.codec, "rate": node.props.get("audio.rate"), "state": node.state}


def bt_connect(timeout: float = 20.0) -> dict:
    """Ask BlueZ to connect the paired JBL (user-initiated only). Never pairs, never sends JBL commands."""
    mac = _bt_address()
    if not mac:
        return {"ok": False, "error": "JBL Boombox 4 is not paired (pair it once in the Bluetooth settings)"}
    info = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True, timeout=5).stdout
    if "Connected: yes" in info:
        return {"ok": True, "already": True}
    r = subprocess.run(["bluetoothctl", "--timeout", str(int(timeout)), "connect", mac],
                       capture_output=True, text=True, timeout=timeout + 5)
    ok = "Connection successful" in r.stdout
    paths.log("jbl.bt-connect", ok=ok)
    # WirePlumber needs a moment to create the A2DP sink node.
    deadline = time.monotonic() + 8
    while ok and time.monotonic() < deadline:
        if candidates()["bluetooth"]:
            break
        time.sleep(0.3)
    return {"ok": ok, "error": None if ok else "BlueZ could not connect (is the speaker on and in Bluetooth mode?)"}


def confirm(expected: str | None = None) -> dict:
    """What the monitoring stream is *really* feeding, read back from PipeWire links."""
    objs = pw.dump()
    targets = pw.link_targets(monitor.PLAYBACK)
    nodes = [pw.find(t, objs) for t in targets]
    nodes = [n for n in nodes if n]
    res = {"linked_to": [describe(n) for n in nodes], "duplicates": len(targets) > 1,
           "transport": nodes[0].transport if len(nodes) == 1 else None}
    if expected:
        res["matches_request"] = len(nodes) == 1 and nodes[0].name == expected
    return res


def status(cfg: dict | None = None) -> dict:
    cfg = cfg or paths.load_config()
    objs = pw.dump()
    c = candidates(objs)
    mode = cfg.get("jbl_transport", "auto")
    want, node = choose(mode, cfg, objs)
    st = monitor.read_state()
    active = None
    if st:
        try:
            active = confirm()
        except pw.PipeWireError:
            active = None
    return {"preference": mode, "auto_bluetooth_fallback": cfg.get("jbl_auto_bluetooth", True),
            "available": {k: describe(v) for k, v in c.items()},
            "selected": {"transport": want, "sink": describe(node)},
            "monitor_running": bool(st), "active": active,
            "profile": cfg.get("perf_profile", "balanced")}


def connect(mode: str, cfg: dict, bt_connect_if_needed: bool = True, wait: float = 6.0) -> dict:
    """Persist the preference and, if monitoring runs, move it to the chosen sink (ramped, no duplicates)."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    cfg["jbl_transport"] = mode
    paths.save_config(cfg)
    notes = []
    if mode == "bluetooth" and bt_connect_if_needed and not candidates()["bluetooth"]:
        r = bt_connect()
        notes.append("bluetooth: connected" if r["ok"] else f"bluetooth: {r['error']}")
    transport, node = choose(mode, cfg)
    res = {"preference": mode, "selected": transport, "sink": describe(node), "notes": notes}
    if not node:
        res["error"] = {"usb": "JBL not found as USB audio (set the speaker to USB mode and plug the USB-C cable)",
                        "bluetooth": "JBL Bluetooth sink not available (speaker off, out of range or not connected)",
                        "auto": "no JBL transport available right now"}[mode]
        return res
    st = monitor.read_state()
    if not st:
        res["monitor"] = "not running - the choice applies on the next start"
        return res
    if st.get("output") == node.name:
        monitor.send(st, signal.SIGUSR2, transport_mode=mode)
        res["monitor"] = "already on this output"
        res["confirmed"] = confirm(node.name)
        return res
    monitor.send(st, signal.SIGUSR2, transport_mode=mode, reroute=node.name)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        cur = monitor.read_state() or {}
        if cur.get("output") == node.name and cur.get("phase") == "running" and not monitor.COMMAND.exists():
            break
        time.sleep(0.1)
    res["confirmed"] = confirm(node.name)
    res["monitor"] = "moved" if res["confirmed"].get("matches_request") else "move not confirmed"
    paths.log("jbl.transport", mode=mode, transport=transport, confirmed=res["confirmed"].get("matches_request"))
    return res
