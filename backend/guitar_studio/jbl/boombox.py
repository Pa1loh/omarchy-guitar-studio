"""JBL Boombox 4 status, read-only.

What is implemented (and why only this) is documented in docs/JBL.md:
  * USB: presence, firmware revision (bcdDevice), interfaces, PipeWire sink - from sysfs/pw-dump.
  * Bluetooth: connection state and battery level when BlueZ exposes org.bluez.Battery1
    (standard HFP/BAS reporting).  The proprietary JBL protocol is never spoken.
Nothing here writes to the speaker: no HID output reports, no BLE writes, no EQ, no power control.
"""
from __future__ import annotations

import re
import shutil
import subprocess

from ..audio import pipewire as pw
from ..devices import usb

NAME_HINT = "Boombox 4"


def _bt_devices() -> list[tuple[str, str]]:
    if not shutil.which("bluetoothctl"):
        return []
    out = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True, timeout=5).stdout
    res = []
    for line in out.splitlines():
        m = re.match(r"Device ([0-9A-F:]{17}) (.+)", line.strip())
        if m and NAME_HINT.lower() in m.group(2).lower():
            res.append((m.group(1), m.group(2)))
    return res


def bluetooth() -> dict:
    devs = _bt_devices()
    if not devs:
        return {"paired": False}
    mac, name = devs[0]
    info = subprocess.run(["bluetoothctl", "info", mac], capture_output=True, text=True, timeout=5).stdout
    connected = "Connected: yes" in info
    battery = None
    m = re.search(r"Battery Percentage: 0x[0-9a-fA-F]+ \((\d+)\)", info)
    if m:
        battery = int(m.group(1))
    # The MAC address is deliberately not returned.
    return {"paired": True, "name": "JBL Boombox 4", "connected": connected, "battery": battery,
            "battery_source": "bluez-battery1" if battery is not None else None}


def usb_status() -> dict:
    dev = usb.find("jbl-boombox4")
    if not dev:
        return {"present": False}
    sink = None
    try:
        sink = next((n.to_dict() for n in pw.sinks() if n.role == "jbl"), None)
    except pw.PipeWireError:
        pass
    bcd = dev.bcd_device or ""
    fw = f"{int(bcd[:2], 16)}.{bcd[2:]}" if len(bcd) == 4 else bcd
    return {"present": True, "usb_revision": fw, "interfaces": [i["class"] for i in dev.interfaces],
            "alsa_cards": dev.cards, "pipewire_sink": sink}


def status() -> dict:
    u = usb_status()
    b = bluetooth()
    return {
        "usb": u, "bluetooth": b,
        "mode": "usb-audio" if u.get("present") and u.get("pipewire_sink") else
                ("bluetooth" if b.get("connected") else "not-connected"),
        "safe_mode": True,
        "unsupported": ["eq", "power", "firmware-update", "volume-via-hid"],
    }


def battery() -> dict:
    b = bluetooth()
    if b.get("battery") is not None:
        return {"battery": b["battery"], "source": "bluez"}
    return {"battery": None, "reason": "BlueZ does not report a battery level for this speaker right now "
                                        "(needs a Bluetooth connection that exposes Battery1). USB does not carry it."}
