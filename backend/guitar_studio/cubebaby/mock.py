"""Simulated Cube Baby for CI and offline development.

Behaves like the documented protocol: identify, status, flash info at bank 0 @ 0x2100,
presets at bank 5, live RAM at bank 5 | 0x80000000 (write-only: reads return zeros, exactly
like the real pedal - see livestate.py), loopback at bank 0 @ 0x3000,
IR sectors at 0x69000 + n*0x1000.  It answers only documented commands.
"""
from __future__ import annotations

from . import protocol as p
from .variants import AC, GUITAR, Variant

IR_BASE = 0x69000


class MockPedal:
    def __init__(self, variant: Variant = GUITAR):
        self.variant = variant
        self.sent: list[p.Frame] = []
        self._queue: list[bytes] = []
        self.flash_info = (1).to_bytes(4, "little") + variant.chip_id.to_bytes(4, "little") + \
            (0x30000).to_bytes(4, "little") + (0x60000).to_bytes(4, "little") + IR_BASE.to_bytes(4, "little")
        if variant is AC:
            presets = bytearray(AC.factory_presets)
        else:
            presets = bytearray(bytes.fromhex(
                "05 03 03 06 05 63 05 07 08 08 01 01 01 00 00 00"
                "05 03 04 06 41 73 18 50 08 08 01 01 01 00 00 00"
                "06 00 03 0a 59 44 0b 0a 08 05 01 01 01 00 00 00"))
        self.persistent = presets
        self.live = bytearray(presets)
        self.loopback = 1
        self.irs = bytearray(b"\xFF" * 0x8000)
        self._load()
        if self.irs[:1] != b"\xFF":
            return
        for i in range(8):
            # factory-style header: presence 01 00 00 00, distance 0.6 (float32 LE)
            import struct
            decay = [((-1) ** n) * 0.9 * (0.97 ** n) for n in range(512)]  # synthetic test IR
            self.irs[i * 0x1000:i * 0x1000 + 0x808] = bytes([1, 0, 0, 0]) + struct.pack("<f", 0.6) + struct.pack("<512f", *decay)

    # persistence so separate CLI processes see the same simulated pedal -----------
    def _file(self):
        from .. import paths
        return paths.RUNTIME / f"mock-pedal-{self.variant.key}.json"

    def _load(self):
        import json
        try:
            j = json.loads(self._file().read_text())
        except (OSError, ValueError):
            return
        self.persistent, self.live = bytearray.fromhex(j["persistent"]), bytearray.fromhex(j["live"])
        self.loopback, self.irs = j["loopback"], bytearray.fromhex(j["irs"])

    def _store(self):
        import json
        from .. import paths
        paths.ensure(paths.RUNTIME)
        self._file().write_text(json.dumps({"persistent": self.persistent.hex(), "live": self.live.hex(),
                                            "loopback": self.loopback, "irs": self.irs.hex()}))

    # transport interface ------------------------------------------------------
    path = "mock://cubebaby"

    def close(self):
        pass

    def drain_input(self):
        self._queue.clear()

    def send(self, msg: bytes) -> None:
        fr = p.decode(msg)
        self.sent.append(fr)
        reply = self._handle(fr)
        if fr.cmd in (p.CMD_WRITE, p.CMD_ERASE):
            self._store()
        if reply is not None:
            self._queue.append(reply)

    def receive(self, timeout: float):
        return self._queue.pop(0) if self._queue else None

    # device model -------------------------------------------------------------
    def _mem(self, bank: int, addr: int):
        if bank == 0 and 0x2100 <= addr < 0x2114:
            return self.flash_info, 0x2100, False
        if bank == 0 and addr == 0x3000:
            return None, 0x3000, True
        if bank == 0 and IR_BASE <= addr < IR_BASE + 0x8000:
            return self.irs, IR_BASE, True
        if bank == 5 and addr & p.LIVE_BIT:
            return self.live, p.LIVE_BIT, True
        if bank == 5 and addr < 0x30:
            return self.persistent, 0, True
        return None, 0, False

    def _handle(self, fr: p.Frame) -> bytes | None:
        if fr.cmd == p.CMD_IDENTIFY:
            return p.encode(p.CMD_IDENTIFY, b"SINCO-CubeBaby     \x01\x13\x14\x15\x16\x17\x18\x19")
        if fr.cmd == p.CMD_STATUS:
            return p.encode(p.CMD_STATUS, bytes([1, 0, 0, 0, 0, 0]))
        if fr.cmd == p.CMD_READ:
            bank, addr, length = p.parse_mem_header(fr.data)
            if bank == 0 and addr == 0x3000:
                return p.encode(p.CMD_READ, fr.data[:8] + bytes([self.loopback]))
            buf, base, _ = self._mem(bank, addr)
            if buf is None:
                return p.encode(p.CMD_ACK, b"\x01")
            off = addr - base
            if buf is self.live:  # real hardware: the live region reads back as zeros
                return p.encode(p.CMD_READ, fr.data[:8] + bytes(length))
            return p.encode(p.CMD_READ, fr.data[:8] + bytes(buf[off:off + length]))
        if fr.cmd == p.CMD_WRITE:
            bank, addr, length = p.parse_mem_header(fr.data)
            payload = fr.data[8:]
            if bank == 0 and addr == 0x3000:
                self.loopback = payload[0]
                return p.encode(p.CMD_ACK, b"\x00")
            buf, base, writable = self._mem(bank, addr)
            if buf is None or not writable:
                return p.encode(p.CMD_ACK, b"\x01")
            off = addr - base
            buf[off:off + len(payload)] = payload
            if buf is self.persistent:
                self.live[off:off + len(payload)] = payload
            return p.encode(p.CMD_ACK, b"\x00")
        if fr.cmd == p.CMD_ERASE:
            addr = int.from_bytes(fr.data[1:5], "little")
            if IR_BASE <= addr < IR_BASE + 0x8000 and addr % 0x1000 == 0:
                off = addr - IR_BASE
                self.irs[off:off + 0x1000] = b"\xFF" * 0x1000
                return p.encode(p.CMD_ACK, b"\x00")
            return p.encode(p.CMD_ACK, b"\x01")
        return None
