"""High-level Cube Baby access with a hard safety boundary.

Write policy (enforced here, not in the UI):
  * bank 5, 0x80000000..0x8000002F : live RAM edits (volatile)          -> allowed
  * bank 5, 0x00..0x2F             : persistent presets                  -> needs confirm + backup
  * bank 0, 0x3000 (1 byte)        : USB loopback flag (documented)      -> allowed
  * bank 0, IR area (8 x 4 KiB)    : IR slots                            -> needs confirm + backup
  * anything else                                                         -> refused
Reads are limited to documented regions too, so no unknown command or address is ever
sent to the hardware.  Firmware lives in the same flash as the IRs (bank 0); erasing or
writing outside the IR window could brick the pedal.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from . import protocol as p
from .variants import Variant, by_chip

PRESET_BANK = 5
FLASH_BANK = 0
FLASH_INFO_ADDR = 0x2100
LOOPBACK_ADDR = 0x3000
SLOT_SIZE = 16
SLOTS = ("A", "B", "C")
IR_SLOTS = 8
IR_SECTOR = 0x1000
READ_RETRIES = 2
SMALL_BLOCK_CHIPS = {0x76DF, 0x4F06, 0x272E, 0x5032, 0x4FCE, 0x2792, 0x4E3E, 0x4EA2, 0x4F09, 0x272F, 0x4E3F}
MEDIUM_BLOCK_CHIPS = {0x2733, 0x29E5, 0x2A49}


class PedalError(RuntimeError):
    pass


class SafetyError(PedalError):
    pass


class NoResponse(PedalError):
    pass


def block_size(chip_id: int) -> int:
    if chip_id in SMALL_BLOCK_CHIPS:
        return 0x80
    if chip_id in MEDIUM_BLOCK_CHIPS:
        return 0x200
    return 0x400


def slot_index(slot: str | int) -> int:
    if isinstance(slot, int):
        if 0 <= slot < 3:
            return slot
    else:
        s = slot.strip().upper()
        if s in SLOTS:
            return SLOTS.index(s)
    raise ValueError(f"preset slot must be A, B or C (got {slot!r})")


@dataclass
class FlashInfo:
    version: int
    chip_id: int
    layout_a: int
    layout_b: int
    ir_base: int

    def to_dict(self):
        return {"version": self.version, "chip_id": f"0x{self.chip_id:04X}", "layout_a": f"0x{self.layout_a:X}",
                "layout_b": f"0x{self.layout_b:X}", "ir_base": f"0x{self.ir_base:X}"}


class CubeBaby:
    def __init__(self, transport, log=None, journal=None):
        self.t = transport
        self.journal = journal  # livestate.Journal: the live RAM is write-only on real hardware
        self.log = log  # callable(direction, frame) for the command history
        self.block = 0x80  # smallest block until the chip id is known
        self.info: FlashInfo | None = None
        self.variant: Variant | None = None
        self.retries = 0  # dropped read replies that were re-sent (diagnostics)

    # -- transport -----------------------------------------------------------------
    def transact(self, sysex: bytes, expect: int, timeout: float = 2.0) -> p.Frame:
        self.t.drain_input()
        self._log("tx", p.decode(sysex))
        self.t.send(sysex)
        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            msg = self.t.receive(left)
            if msg is None:
                break
            if not msg or msg[0] != 0xF0:
                continue
            try:
                fr = p.decode(msg)
            except p.ProtocolError:
                continue
            self._log("rx", fr)
            if fr.cmd == expect:
                return fr
            if fr.cmd == p.CMD_ACK and expect != p.CMD_ACK:
                raise PedalError(f"pedal rejected command (status {fr.data.hex()})")
        raise NoResponse(f"no reply from pedal for command 0x{expect:02x}")

    def _log(self, direction, frame):
        if self.log:
            self.log(direction, frame)

    # -- identification ------------------------------------------------------------
    def identify(self) -> dict:
        fr = self.transact(p.identify(), p.CMD_IDENTIFY)
        name = fr.data[:19].decode("ascii", "replace").rstrip()
        return {"name": name, "extra": fr.data[19:].hex(" ")}

    def status(self) -> bytes:
        return self.transact(p.status(), p.CMD_STATUS).data

    def connect(self) -> dict:
        ident = self.identify()
        raw = self._read_raw(FLASH_BANK, FLASH_INFO_ADDR, 20)
        u = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, 20, 4)]
        self.info = FlashInfo(*u)
        self.block = block_size(self.info.chip_id)
        self.variant = by_chip(self.info.chip_id)
        return {
            "identify": ident, "flash_info": self.info.to_dict(),
            "variant": self.variant.key if self.variant else None,
            "variant_name": self.variant.name if self.variant else f"unknown chip 0x{self.info.chip_id:04X}",
            "block_size": self.block, "status": self.status().hex(" "),
        }

    # -- memory primitives (guarded) ----------------------------------------------------
    def _ir_window(self) -> tuple[int, int]:
        if not self.info:
            raise PedalError("connect() first")
        return self.info.ir_base, self.info.ir_base + IR_SLOTS * IR_SECTOR

    def _check_read(self, bank: int, addr: int, length: int) -> None:
        end = addr + length
        if bank == FLASH_BANK and FLASH_INFO_ADDR <= addr and end <= FLASH_INFO_ADDR + 20:
            return
        if bank == FLASH_BANK and addr == LOOPBACK_ADDR and length == 1:
            return
        if bank == PRESET_BANK and 0 <= addr and end <= 3 * SLOT_SIZE:
            return
        if bank == PRESET_BANK and p.LIVE_BIT <= addr and end <= p.LIVE_BIT + 3 * SLOT_SIZE:
            return
        if bank == FLASH_BANK and self.info:
            lo, hi = self._ir_window()
            if lo <= addr and end <= hi:
                return
        raise SafetyError(f"read of bank {bank} 0x{addr:08X}+{length} is outside the documented regions")

    def _check_write(self, bank: int, addr: int, length: int, persistent_ok: bool) -> None:
        end = addr + length
        if bank == PRESET_BANK and p.LIVE_BIT <= addr and end <= p.LIVE_BIT + 3 * SLOT_SIZE:
            if length != 1 or (addr - p.LIVE_BIT) % SLOT_SIZE > 12:
                raise SafetyError("live writes must be one byte at a documented offset (0-12)")
            return
        if bank == FLASH_BANK and addr == LOOPBACK_ADDR and length == 1:
            return
        if not persistent_ok:
            raise SafetyError("persistent write requires explicit confirmation")
        if bank == PRESET_BANK and 0 <= addr and end <= 3 * SLOT_SIZE:
            return
        if bank == FLASH_BANK:
            lo, hi = self._ir_window()
            if lo <= addr and end <= hi:
                return
        raise SafetyError(f"write to bank {bank} 0x{addr:08X}+{length} is blocked (outside whitelist)")

    def _read_raw(self, bank: int, addr: int, length: int) -> bytes:
        out = bytearray()
        while length > 0:
            n = min(length, self.block - p.READ_OVERHEAD)
            fr = self._read_block(bank, addr, n)
            if fr.data[:8] != p.mem_header(bank, addr, n) or len(fr.data) - 8 != n:
                raise PedalError("unexpected read reply")
            out += fr.data[8:]
            addr += n
            length -= n
        return bytes(out)

    def _read_block(self, bank: int, addr: int, n: int) -> p.Frame:
        """One 0x23 read.  Reads are idempotent, so a dropped reply is retried (never writes).

        Observed on the real Cube Baby (chip 0x4F06, 2026-12-02): during long sequential IR reads a
        reply occasionally never arrives (twice at sector offset 0xA98); the same read succeeds
        immediately when re-sent."""
        for attempt in range(READ_RETRIES + 1):
            try:
                return self.transact(p.read(bank, addr, n), p.CMD_READ, timeout=1.0 if attempt < READ_RETRIES else 2.0)
            except NoResponse:
                if attempt == READ_RETRIES:
                    raise
                self.retries += 1
                time.sleep(0.05)
        raise NoResponse("unreachable")

    def read(self, bank: int, addr: int, length: int) -> bytes:
        self._check_read(bank, addr, length)
        return self._read_raw(bank, addr, length)

    def write(self, bank: int, addr: int, data: bytes, *, persistent_ok: bool = False) -> None:
        self._check_write(bank, addr, len(data), persistent_ok)
        for off in range(0, len(data), self.block):
            chunk = data[off:off + self.block]
            fr = self.transact(p.write(bank, addr + off, chunk), p.CMD_ACK)
            if fr.data[:1] != b"\x00":
                raise PedalError(f"pedal refused write (status {fr.data.hex()})")

    def erase_ir_sector(self, slot: int, *, confirmed: bool) -> None:
        if not confirmed:
            raise SafetyError("erasing an IR slot requires explicit confirmation")
        lo, _ = self._ir_window()
        if not 0 <= slot < IR_SLOTS:
            raise SafetyError("IR slot out of range")
        addr = lo + slot * IR_SECTOR
        fr = self.transact(p.erase(FLASH_BANK, addr), p.CMD_ACK, timeout=30.0)
        if fr.data[:1] != b"\x00":
            raise PedalError(f"erase failed at 0x{addr:X}")

    # -- presets ------------------------------------------------------------------
    def _need_variant(self) -> Variant:
        if not self.variant:
            raise PedalError("unknown pedal variant: parameter editing is disabled (read-only mode)")
        return self.variant

    def read_live_ram(self) -> bytes:
        """Raw read of the live region (diagnostics only: returns zeros on the real Cube Baby)."""
        return self.read(PRESET_BANK, p.LIVE_BIT, 3 * SLOT_SIZE)

    def read_presets(self, live: bool = False) -> bytes:
        """Persistent presets, or the *estimated* live image (saved + journal) when ``live``."""
        raw = self.read(PRESET_BANK, 0, 3 * SLOT_SIZE)
        if not live or not self.journal or not self.journal.slots:
            return raw
        v = self._need_variant()
        out = bytearray(raw)
        for i, s in enumerate(SLOTS):
            edits = self.journal.slots.get(s)
            if edits:
                out[i * SLOT_SIZE:(i + 1) * SLOT_SIZE] = v.encode_slot(edits, raw[i * SLOT_SIZE:(i + 1) * SLOT_SIZE])
        return bytes(out)

    def presets(self, live: bool = False) -> dict:
        v = self._need_variant()
        raw = self.read_presets(live)
        return {s: v.decode_slot(raw[i * SLOT_SIZE:(i + 1) * SLOT_SIZE]) for i, s in enumerate(SLOTS)}

    def set_live(self, slot, key: str, value) -> int:
        v = self._need_variant()
        prm = v.param(key)
        from .variants import clamp
        val = clamp(prm, value)
        self.write(PRESET_BANK, p.LIVE_BIT + slot_index(slot) * SLOT_SIZE + prm.offset, bytes([val]))
        if self.journal is not None:  # only after the pedal acknowledged the write
            self.journal.record(SLOTS[slot_index(slot)], key, val)
        return val

    def save_presets(self, raw: bytes, *, confirmed: bool) -> None:
        if len(raw) != 3 * SLOT_SIZE:
            raise ValueError("preset image must be 48 bytes")
        self.write(PRESET_BANK, 0, raw, persistent_ok=confirmed)
        if self.read(PRESET_BANK, 0, len(raw)) != raw:
            raise PedalError("read-back verification failed")
        if self.journal is not None:  # saved == live for every slot now
            self.journal.clear()

    # -- loopback -------------------------------------------------------------------
    def loopback(self) -> bool:
        return self.read(FLASH_BANK, LOOPBACK_ADDR, 1)[0] != 0

    def set_loopback(self, on: bool) -> None:
        self.write(FLASH_BANK, LOOPBACK_ADDR, bytes([1 if on else 0]))

    # -- IRs ------------------------------------------------------------------------------
    def read_ir_slot(self, slot: int) -> bytes:
        lo, _ = self._ir_window()
        return self.read(FLASH_BANK, lo + slot * IR_SECTOR, IR_SECTOR)

    def write_ir_slot(self, slot: int, record: bytes, *, confirmed: bool) -> None:
        if len(record) > IR_SECTOR:
            raise ValueError("IR record larger than one sector")
        lo, _ = self._ir_window()
        addr = lo + slot * IR_SECTOR
        self._check_write(FLASH_BANK, addr, len(record), confirmed)
        self.erase_ir_sector(slot, confirmed=confirmed)
        self.write(FLASH_BANK, addr, record, persistent_ok=confirmed)
        if self.read(FLASH_BANK, addr, len(record)) != record:
            raise PedalError("IR read-back verification failed")
