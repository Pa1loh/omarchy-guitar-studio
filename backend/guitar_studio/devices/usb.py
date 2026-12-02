"""USB device discovery through sysfs (no libusb, no root).

Serial numbers are never read or reported.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

SYS_USB = Path(os.environ.get("OGS_SYSFS_USB", "/sys/bus/usb/devices"))
DEV_SND = Path(os.environ.get("OGS_DEV_SND", "/dev/snd"))

CUBE_BABY = (0x301A, 0x5555)
JBL_BOOMBOX4 = (0x0ECB, 0x214E)

KNOWN = {
    CUBE_BABY: "cubebaby",
    JBL_BOOMBOX4: "jbl-boombox4",
}


def _read(p: Path) -> str | None:
    try:
        return p.read_text().strip()
    except OSError:
        return None


@dataclass
class UsbDevice:
    path: str
    vid: int
    pid: int
    bus: int
    devnum: int
    product: str | None
    manufacturer: str | None
    bcd_device: str | None
    speed: str | None
    max_power: str | None
    interfaces: list[dict] = field(default_factory=list)
    cards: list[int] = field(default_factory=list)

    @property
    def kind(self) -> str | None:
        return KNOWN.get((self.vid, self.pid))

    @property
    def id(self) -> str:
        return f"{self.vid:04x}:{self.pid:04x}"

    def rawmidi_nodes(self) -> list[str]:
        out = []
        for c in self.cards:
            out += sorted(str(p) for p in DEV_SND.glob(f"midiC{c}D*"))
        return out

    def to_dict(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "product": self.product,
            "manufacturer": self.manufacturer, "bcdDevice": self.bcd_device,
            "bus": self.bus, "devnum": self.devnum, "speed_mbps": self.speed,
            "max_power": self.max_power, "interfaces": self.interfaces,
            "alsa_cards": self.cards, "rawmidi": self.rawmidi_nodes(),
        }


_CLASS = {"01": "audio", "03": "hid", "02": "cdc", "0a": "cdc-data", "fe": "app-specific", "ff": "vendor"}
_AUDIO_SUB = {"01": "control", "02": "streaming", "03": "midi"}


def _interfaces(dev: Path) -> tuple[list[dict], list[int]]:
    ifaces, cards = [], set()
    for itf in sorted(dev.glob(f"{dev.name}:*")):
        cls = _read(itf / "bInterfaceClass") or ""
        sub = _read(itf / "bInterfaceSubClass") or ""
        kind = _CLASS.get(cls, cls)
        if kind == "audio":
            kind = f"audio-{_AUDIO_SUB.get(sub, sub)}"
        eps = []
        for ep in sorted(itf.glob("ep_*")):
            eps.append({
                "address": _read(ep / "bEndpointAddress"),
                "type": _read(ep / "type"),
                "direction": _read(ep / "direction"),
                "max_packet": _read(ep / "wMaxPacketSize"),
            })
        ifaces.append({
            "number": _read(itf / "bInterfaceNumber"), "class": kind,
            "alt": _read(itf / "bAlternateSetting"), "driver": (os.path.basename(os.readlink(itf / "driver"))
                                                                  if (itf / "driver").exists() else None),
            "endpoints": eps,
        })
        for snd in itf.glob("sound/card*"):
            m = re.match(r"card(\d+)$", snd.name)
            if m:
                cards.add(int(m.group(1)))
    return ifaces, sorted(cards)


def scan(only_known: bool = False) -> list[UsbDevice]:
    out = []
    if not SYS_USB.exists():
        return out
    for dev in sorted(SYS_USB.iterdir()):
        if ":" in dev.name:
            continue
        vid, pid = _read(dev / "idVendor"), _read(dev / "idProduct")
        if not vid or not pid:
            continue
        key = (int(vid, 16), int(pid, 16))
        if only_known and key not in KNOWN:
            continue
        ifaces, cards = _interfaces(dev)
        out.append(UsbDevice(
            path=dev.name, vid=key[0], pid=key[1],
            bus=int(_read(dev / "busnum") or 0), devnum=int(_read(dev / "devnum") or 0),
            product=_read(dev / "product"), manufacturer=_read(dev / "manufacturer"),
            bcd_device=_read(dev / "bcdDevice"), speed=_read(dev / "speed"),
            max_power=_read(dev / "bMaxPower"), interfaces=ifaces, cards=cards,
        ))
    return out


def find(kind: str) -> UsbDevice | None:
    for d in scan(only_known=True):
        if d.kind == kind:
            return d
    return None
