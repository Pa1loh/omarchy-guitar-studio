"""Cube Baby SysEx framing.

Wire format (see docs/PROTOCOL.md):

    F0 <7-bit packed payload> F7

The payload, once unpacked (LSB-first bit stream, 7 bits per MIDI byte), is

    00 59 | CMD u8 | LEN u24 LE | DATA[LEN] | CHK

with ``CHK = ~sum(DATA) & 0xFF``.  The framing was first published by
pferreir/cuvave-midi (GPL-3.0) and independently by walbertfreitas/cubebaby-editor
(MIT) and MrGariZack/cubecontrol (MIT).  This is a clean re-implementation.
"""
from __future__ import annotations

from dataclasses import dataclass

MAGIC = b"\x00\x59"

CMD_ACK = 0x00
CMD_IDENTIFY = 0x11
CMD_STATUS = 0x12
CMD_ERASE = 0x21
CMD_WRITE = 0x22
CMD_READ = 0x23
CMD_SUM = 0x24

COMMAND_NAMES = {
    CMD_ACK: "ack",
    CMD_IDENTIFY: "identify",
    CMD_STATUS: "status",
    CMD_ERASE: "erase",
    CMD_WRITE: "write",
    CMD_READ: "read",
    CMD_SUM: "sum16",
}

#: Address bit meaning "apply to RAM now, do not persist" (bank 5).
LIVE_BIT = 0x80000000

#: Bytes of framing overhead the vendor tool subtracts from a read block.
READ_OVERHEAD = 15


class ProtocolError(ValueError):
    pass


def pack7(data: bytes) -> bytes:
    out = bytearray()
    acc = nbits = 0
    for b in data:
        acc |= b << nbits
        nbits += 8
        while nbits >= 7:
            out.append(acc & 0x7F)
            acc >>= 7
            nbits -= 7
    if nbits:
        out.append(acc & 0x7F)
    return bytes(out)


def unpack7(data: bytes) -> bytes:
    out = bytearray()
    acc = nbits = 0
    for b in data:
        acc |= (b & 0x7F) << nbits
        nbits += 7
        while nbits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            nbits -= 8
    return bytes(out)


def checksum(data: bytes) -> int:
    return ~sum(data) & 0xFF


@dataclass(frozen=True)
class Frame:
    cmd: int
    data: bytes

    @property
    def name(self) -> str:
        return COMMAND_NAMES.get(self.cmd, f"0x{self.cmd:02x}")

    def to_sysex(self) -> bytes:
        return encode(self.cmd, self.data)

    def describe(self) -> dict:
        d: dict = {"cmd": self.name, "len": len(self.data)}
        if self.cmd in (CMD_READ, CMD_WRITE) and len(self.data) >= 8:
            bank, addr, length = parse_mem_header(self.data)
            d.update(bank=bank, addr=f"0x{addr:08x}", length=length,
                     live=bool(addr & LIVE_BIT), payload=self.data[8:].hex(" "))
        elif self.cmd == CMD_ERASE and len(self.data) >= 5:
            d.update(bank=self.data[0], addr=f"0x{int.from_bytes(self.data[1:5], 'little'):08x}")
        elif self.cmd == CMD_IDENTIFY and self.data:
            d.update(text=self.data[:19].decode("ascii", "replace").rstrip(), extra=self.data[19:].hex(" "))
        elif self.cmd == CMD_ACK:
            d.update(status=self.data[:1].hex() if self.data else None)
        else:
            d.update(data=self.data.hex(" "))
        return d


def encode(cmd: int, data: bytes = b"") -> bytes:
    if not 0 <= cmd <= 0xFF:
        raise ProtocolError("command out of range")
    if len(data) >= 1 << 24:
        raise ProtocolError("payload too large")
    raw = MAGIC + bytes([cmd]) + len(data).to_bytes(3, "little") + data + bytes([checksum(data)])
    return b"\xF0" + pack7(raw) + b"\xF7"


def decode(sysex: bytes) -> Frame:
    if len(sysex) < 3 or sysex[0] != 0xF0 or sysex[-1] != 0xF7:
        raise ProtocolError("not a SysEx message")
    raw = unpack7(sysex[1:-1])
    if len(raw) < 7 or raw[:2] != MAGIC:
        raise ProtocolError(f"bad header: {raw[:6].hex(' ')}")
    cmd = raw[2]
    length = int.from_bytes(raw[3:6], "little")
    if len(raw) < 7 + length:
        raise ProtocolError(f"truncated frame: want {length} bytes, have {len(raw) - 7}")
    data = raw[6:6 + length]
    if raw[6 + length] != checksum(data):
        raise ProtocolError("bad checksum")
    return Frame(cmd, bytes(data))


def mem_header(bank: int, addr: int, length: int) -> bytes:
    if not 0 <= bank <= 0xFF or not 0 <= addr <= 0xFFFFFFFF or not 0 <= length < 1 << 24:
        raise ProtocolError("memory header out of range")
    return bytes([bank]) + addr.to_bytes(4, "little") + length.to_bytes(3, "little")


def parse_mem_header(data: bytes) -> tuple[int, int, int]:
    return data[0], int.from_bytes(data[1:5], "little"), int.from_bytes(data[5:8], "little")


def identify() -> bytes:
    return encode(CMD_IDENTIFY)


def status() -> bytes:
    return encode(CMD_STATUS)


def read(bank: int, addr: int, length: int) -> bytes:
    return encode(CMD_READ, mem_header(bank, addr, length))


def write(bank: int, addr: int, payload: bytes) -> bytes:
    return encode(CMD_WRITE, mem_header(bank, addr, len(payload)) + payload)


def erase(bank: int, addr: int) -> bytes:
    return encode(CMD_ERASE, bytes([bank]) + addr.to_bytes(4, "little"))
