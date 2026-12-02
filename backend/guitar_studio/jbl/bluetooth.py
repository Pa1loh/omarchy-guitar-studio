"""Bluetooth codec inspection and selection for the JBL, plus an LE Audio readiness check.

Everything here uses standard, documented interfaces only:
  * BlueZ D-Bus / bluetoothctl / btmgmt (read-only queries);
  * PipeWire device params (EnumProfile/Profile) and ``pactl set-card-profile`` to choose among the
    A2DP codecs the speaker itself offered during AVDTP negotiation.
No proprietary JBL command is ever sent, no codec is forced that the speaker did not advertise,
and no global PipeWire/WirePlumber/BlueZ configuration file is written.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time

from .. import paths
from ..audio import pipewire as pw
from . import transport

BACKUP = paths.DATA / "bt-codec-backup.json"
WP_STATE = paths.Path.home() / ".local/state/wireplumber/default-profile"

# BAP / LE Audio GATT services (Bluetooth Assigned Numbers)
LE_AUDIO_UUIDS = {"0000184e": "ASCS (Audio Stream Control)", "00001850": "PACS (Published Audio Capabilities)",
                  "0000184f": "BASS (Broadcast Audio Scan)", "00001853": "CAS (Common Audio)",
                  "00001855": "TMAS (Telephony and Media Audio)", "00001858": "GMAS (Gaming Audio)"}


def _run(args: list[str], timeout: float = 6.0) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def _jbl_device(objs: list[dict]) -> dict | None:
    """The PipeWire bluez5 Device object of the JBL (card), if connected."""
    mac = transport._bt_address()
    if not mac:
        return None
    key = mac.replace(":", "_")
    for o in objs:
        pr = ((o.get("info") or {}).get("props") or {})
        if o.get("type") == "PipeWire:Interface:Device" and pr.get("device.api") == "bluez5" \
                and key in str(pr.get("device.name", "")):
            return o
    return None


def _codec_of_profile(name: str) -> str | None:
    m = re.match(r"a2dp-sink(?:-(.+))?$", name or "")
    if not m:
        return None
    return m.group(1) or "auto"


def codecs(objs: list[dict] | None = None) -> dict:
    """Codecs PipeWire can encode, codecs the JBL negotiated/offers, and the one in use."""
    objs = objs if objs is not None else pw.dump()
    plugins = sorted(p.name.removeprefix("libspa-codec-bluez5-").removesuffix(".so")
                     for p in paths.Path("/usr/lib/spa-0.2/bluez5").glob("libspa-codec-bluez5-*.so"))
    dev = _jbl_device(objs)
    res = {"pipewire_codec_plugins": plugins, "connected": dev is not None, "offered_by_speaker": [],
           "active": None, "card": None}
    bt = transport.candidates(objs)["bluetooth"]
    if dev:
        info = dev.get("info") or {}
        params = info.get("params") or {}
        res["card"] = pw.redact_name(info["props"].get("device.name"))
        for p in params.get("EnumProfile", []):
            c = _codec_of_profile(p.get("name"))
            if c and c != "auto":
                res["offered_by_speaker"].append({"codec": c, "profile": p.get("name"),
                                                  "available": p.get("available"), "description": p.get("description")})
        cur = (params.get("Profile") or [{}])[0]
        res["active_profile"] = cur.get("name")
    if bt:
        res["active"] = bt.codec
        res["sink_latency_param"] = pw.node_params(bt.name, objs).get("Latency")
    res["notes"] = [
        "A2DP codecs are negotiated per connection; only codecs the speaker advertised appear in 'offered_by_speaker'.",
        "LC3 is an LE Audio (BAP) codec, not an A2DP codec: it needs a working LE Audio link (see the le_audio section).",
    ]
    return res


def le_audio_readiness() -> dict:
    """Is a unicast LE Audio (BAP/CIS + LC3) link to the JBL possible on this machine right now?"""
    host = {}
    info = _run(["btmgmt", "info"], timeout=4)
    sup = re.search(r"supported settings: (.*)", info)
    cur = re.search(r"current settings: (.*)", info)
    host["controller_cis_central"] = bool(sup and "cis-central" in sup.group(1))
    host["controller_cis_enabled"] = bool(cur and "cis-central" in cur.group(1))
    usb = _run(["lsusb"])
    m = re.search(r"ID 8087:\w{4} Intel Corp\. (\S+) Bluetooth", usb)
    host["chipset"] = f"Intel {m.group(1)}" if m else None
    uuids = _run(["busctl", "get-property", "org.bluez", "/org/bluez/hci0", "org.bluez.Media1", "SupportedUUIDs"])
    host["bluez_media_uuids"] = re.findall(r'"([0-9a-f-]{36})"', uuids)
    host["bluez_bap_enabled"] = any(u[:8] in LE_AUDIO_UUIDS for u in host["bluez_media_uuids"])
    host["bluez_version"] = (_run(["bluetoothctl", "--version"]).strip().split() or [None])[-1]
    host["liblc3_codec_plugin"] = paths.Path("/usr/lib/spa-0.2/bluez5/libspa-codec-bluez5-lc3.so").exists()

    dev = {}
    mac = transport._bt_address()
    if mac:
        out = _run(["bluetoothctl", "info", mac])
        found = re.findall(r"UUID: .*\(([0-9a-f-]{36})\)", out)
        dev["le_audio_services"] = [LE_AUDIO_UUIDS[u[:8]] for u in found if u[:8] in LE_AUDIO_UUIDS]
        dev["a2dp_sink"] = any(u.startswith("0000110b") for u in found)
        dev["connected"] = "Connected: yes" in out
    blockers = []
    if not host["controller_cis_central"]:
        blockers.append("Bluetooth controller does not support CIS central")
    if not host["bluez_bap_enabled"]:
        blockers.append("BlueZ exposes no BAP/PACS endpoint (ISO sockets/LE Audio not enabled in bluetoothd; "
                        "it is an experimental, system-wide BlueZ setting, not changed by this project)")
    if mac and not dev.get("le_audio_services"):
        blockers.append("the JBL does not advertise any LE Audio service (PACS/ASCS) to this computer")
    if not mac:
        blockers.append("JBL not paired")
    return {"host": host, "speaker": dev, "lc3_unicast_possible": not blockers, "blockers": blockers}


# ------------------------------------------------------------------ codec selection (volatile + backed up)
def _backup_once(dev: dict) -> None:
    """Remember the original profile (and a copy of WirePlumber's state file) before the first change."""
    if BACKUP.exists():
        return
    paths.ensure(paths.DATA)
    params = (dev.get("info") or {}).get("params") or {}
    cur = (params.get("Profile") or [{}])[0].get("name")
    wp = WP_STATE.read_text() if WP_STATE.exists() else None
    BACKUP.write_text(json.dumps({"created": paths.stamp(), "profile": cur, "wireplumber_default_profile": wp}))


def set_codec(codec: str, wait: float = 10.0) -> dict:
    """Switch the JBL's A2DP codec among those it offered. Recreates the Bluetooth sink (brief dropout)."""
    objs = pw.dump()
    dev = _jbl_device(objs)
    if not dev:
        raise RuntimeError("JBL is not connected over Bluetooth")
    offered = {o["codec"]: o for o in codecs(objs)["offered_by_speaker"]}
    if codec not in offered:
        raise RuntimeError(f"codec {codec!r} was not offered by the speaker (offered: {', '.join(offered) or 'none'})")
    if offered[codec].get("available") == "no":
        raise RuntimeError(f"codec {codec!r} is listed but not available on this connection")
    _backup_once(dev)
    card = dev["info"]["props"]["device.name"]
    if not shutil.which("pactl"):
        raise RuntimeError("pactl (pipewire-pulse) is required to switch the card profile")
    subprocess.run(["pactl", "set-card-profile", card, offered[codec]["profile"]], capture_output=True, timeout=8)
    deadline = time.monotonic() + wait
    active = None
    while time.monotonic() < deadline:
        bt = transport.candidates()["bluetooth"]
        if bt and bt.codec:
            active = bt.codec
            if active == codec or (codec == "sbc_xq" and active == "sbc_xq"):
                break
        time.sleep(0.3)
    paths.log("jbl.codec", requested=codec, active=active)
    return {"requested": codec, "active": active, "confirmed": active == codec}


def restore_codec() -> dict:
    """Put the JBL back on the profile it had before Guitar Studio first changed it."""
    if not BACKUP.exists():
        return {"restored": False, "reason": "no codec change was ever made"}
    b = json.loads(BACKUP.read_text())
    objs = pw.dump()
    dev = _jbl_device(objs)
    if not dev:
        return {"restored": False, "reason": "JBL not connected over Bluetooth; backup kept for next time",
                "original_profile": b.get("profile")}
    if b.get("profile"):
        subprocess.run(["pactl", "set-card-profile", dev["info"]["props"]["device.name"], b["profile"]],
                       capture_output=True, timeout=8)
    BACKUP.unlink(missing_ok=True)
    paths.log("jbl.codec-restored", profile=b.get("profile"))
    return {"restored": True, "profile": b.get("profile")}
