#!/usr/bin/env python3
"""Decode Cube Baby SysEx frames from a usbmon capture (pcap or pcapng, LINKTYPE_USB_LINUX[_MMAPPED]).

Standard library only.  Usage:
    sudo modprobe usbmon
    dumpcap -i usbmon<BUS> -w capture.pcapng      # or: reverse-engineering/capture.sh
    python3 reverse-engineering/tools/decode_capture.py capture.pcapng [--devnum N]
Prints one JSON object per decoded frame.  The capture never leaves your machine; captures
are git-ignored because they can contain serial numbers.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from guitar_studio.cubebaby import protocol as p  # noqa: E402


def packets(path):
    data = Path(path).read_bytes()
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4"):
        e = "<" if magic == b"\xd4\xc3\xb2\xa1" else ">"
        link = struct.unpack(e + "I", data[20:24])[0]
        off = 24
        while off + 16 <= len(data):
            ts, tus, incl, _ = struct.unpack(e + "IIII", data[off:off + 16])
            yield ts + tus / 1e6, link, data[off + 16:off + 16 + incl]
            off += 16 + incl
        return
    off, links, e = 0, [], "<"
    while off + 12 <= len(data):
        btype, blen = struct.unpack(e + "II", data[off:off + 8])
        if btype == 0x0A0D0D0A:
            e = "<" if data[off + 8:off + 12] == b"\x4d\x3c\x2b\x1a" else ">"
            btype, blen = struct.unpack(e + "II", data[off:off + 8])
        elif btype == 1:
            links.append(struct.unpack(e + "H", data[off + 8:off + 10])[0])
        elif btype == 6:
            iface, th, tl, cap = struct.unpack(e + "IIII", data[off + 8:off + 24])
            yield ((th << 32) | tl) / 1e6, links[iface] if iface < len(links) else 220, data[off + 28:off + 28 + cap]
        if blen < 12:
            break
        off += blen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capture")
    ap.add_argument("--devnum", type=int)
    a = ap.parse_args()
    buf = {}
    for ts, link, pkt in packets(a.capture):
        if link not in (189, 220) or len(pkt) < 48:
            continue
        hdr = 64 if link == 220 else 48
        ev, xfer, epnum, devnum = pkt[8], pkt[9], pkt[10], pkt[11]
        if xfer != 3 or (a.devnum and devnum != a.devnum):  # bulk only
            continue
        payload = pkt[hdr:]
        if not payload:
            continue
        direction = "rx" if epnum & 0x80 else "tx"
        b = buf.setdefault((devnum, direction), bytearray())
        for i in range(0, len(payload) - 3, 4):  # USB-MIDI event packets
            cin = payload[i] & 0x0F
            n = {4: 3, 5: 1, 6: 2, 7: 3}.get(cin, 0)
            if not n:
                continue
            b += payload[i + 1:i + 1 + n]
            if cin in (5, 6, 7) and b[:1] == b"\xf0":
                try:
                    fr = p.decode(bytes(b))
                    print(json.dumps({"t": round(ts, 6), "dev": devnum, "dir": direction, **fr.describe()}))
                except p.ProtocolError as err:
                    print(json.dumps({"t": round(ts, 6), "dir": direction, "error": str(err), "raw": b.hex(" ")}))
                b.clear()
        del ev


if __name__ == "__main__":
    main()
