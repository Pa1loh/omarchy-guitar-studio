"""Minimal ALSA rawmidi transport (/dev/snd/midiCxDy), standard library only.

The kernel's snd-usb-audio driver turns USB-MIDI event packets into a plain MIDI byte
stream, so SysEx can be written and read directly.
"""
from __future__ import annotations

import os
import select
import time


class MidiStream:
    """Splits a raw MIDI byte stream into messages (SysEx kept whole)."""

    def __init__(self):
        self._sysex: bytearray | None = None
        self._running: list[int] = []
        self._status = 0

    def feed(self, data: bytes) -> list[bytes]:
        out = []
        for b in data:
            if b == 0xF0:
                self._sysex = bytearray([b])
                continue
            if self._sysex is not None:
                if b == 0xF7:
                    self._sysex.append(b)
                    out.append(bytes(self._sysex))
                    self._sysex = None
                    continue
                if b >= 0xF8:  # realtime bytes may interleave inside SysEx
                    out.append(bytes([b]))
                    continue
                if not b & 0x80:
                    self._sysex.append(b)
                    continue
                self._sysex = None  # any other status byte aborts the SysEx
            if b >= 0xF8:
                out.append(bytes([b]))
            elif b & 0x80:
                self._status = b
                self._running = [b]
                if _length(b) == 1:
                    out.append(bytes(self._running))
                    self._running = []
            elif self._status:
                if not self._running:
                    self._running = [self._status]
                self._running.append(b)
                if len(self._running) >= _length(self._status):
                    out.append(bytes(self._running))
                    self._running = []
        return out


def _length(status: int) -> int:
    hi = status & 0xF0
    if hi in (0xC0, 0xD0):
        return 2
    if hi < 0xF0:
        return 3
    return {0xF1: 2, 0xF2: 3, 0xF3: 2}.get(status, 1)


class RawMidi:
    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.stream = MidiStream()
        self._pending: list[bytes] = []

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def send(self, msg: bytes) -> None:
        view = memoryview(msg)
        deadline = time.monotonic() + 2.0
        while view:
            try:
                n = os.write(self.fd, view)
                view = view[n:]
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise TimeoutError("rawmidi write timed out")
                select.select([], [self.fd], [], 0.05)

    def drain_input(self) -> None:
        self._pending.clear()
        while True:
            try:
                if not os.read(self.fd, 4096):
                    break
            except BlockingIOError:
                break
        self.stream = MidiStream()

    def receive(self, timeout: float) -> bytes | None:
        """Next complete message, or None on timeout."""
        deadline = time.monotonic() + timeout
        while not self._pending:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            r, _, _ = select.select([self.fd], [], [], left)
            if not r:
                return None
            try:
                chunk = os.read(self.fd, 4096)
            except BlockingIOError:
                continue
            self._pending += self.stream.feed(chunk)
        return self._pending.pop(0)
