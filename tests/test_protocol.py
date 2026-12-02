import unittest

from guitar_studio.cubebaby import protocol as p


class ProtocolTest(unittest.TestCase):
    def test_pack_vector_from_cuvave_midi(self):
        # Vector from pferreir/cuvave-midi parser tests (live write to bank 5, 0x80000009 = 1).
        raw = bytes([0x00, 0x59, 0x22, 0x09, 0x00, 0x00, 0x05, 0x09, 0x00, 0x00, 0x80, 0x01, 0x00, 0x00, 0x01, 0x6F])
        packed = bytes([0x0, 0x32, 0x9, 0x49, 0x0, 0x0, 0x40, 0x2, 0x9, 0x0, 0x0, 0x0, 0x18, 0x0, 0x0, 0x0, 0x1, 0x5E, 0x01])
        self.assertEqual(p.pack7(raw), packed)
        self.assertEqual(p.unpack7(packed)[:len(raw)], raw)

    def test_encode_matches_vector(self):
        sysex = p.write(5, 0x80000009, b"\x01")
        self.assertEqual(sysex[0], 0xF0)
        self.assertEqual(sysex[-1], 0xF7)
        self.assertEqual(p.unpack7(sysex[1:-1])[:16][-1], p.checksum(bytes.fromhex("05 09 00 00 80 01 00 00 01")))

    def test_roundtrip_all_commands(self):
        for msg in (p.identify(), p.status(), p.read(5, 0, 48), p.write(0, 0x3000, b"\x01"), p.erase(0, 0x69000)):
            fr = p.decode(msg)
            self.assertEqual(p.encode(fr.cmd, fr.data), msg)
            self.assertTrue(all(b < 0x80 for b in msg[1:-1]))

    def test_real_guitar_capture_identify_and_flash_info(self):
        # Device replies decoded from cubecontrol fixture 003-cubesuite-startup (real Cube Baby guitar).
        ident = p.encode(p.CMD_IDENTIFY, b"SINCO-CubeBaby     \x01\x13\x14\x15\x16\x17\x18\x19")
        self.assertEqual(p.decode(ident).describe()["text"], "SINCO-CubeBaby")
        info = bytes.fromhex("00 00 21 00 00 14 00 00 01 00 00 00 06 4f 00 00 00 00 03 00 00 00 06 00 00 90 06 00")
        fr = p.decode(p.encode(p.CMD_READ, info))
        self.assertEqual(int.from_bytes(fr.data[12:16], "little"), 0x4F06)
        self.assertEqual(int.from_bytes(fr.data[24:28], "little"), 0x69000)

    def test_bad_checksum_rejected(self):
        msg = bytearray(p.read(5, 0, 48))
        raw = bytearray(p.unpack7(bytes(msg[1:-1])))
        raw[14] ^= 0xFF
        bad = b"\xF0" + p.pack7(bytes(raw[:15])) + b"\xF7"
        with self.assertRaises(p.ProtocolError):
            p.decode(bad)

    def test_not_sysex(self):
        with self.assertRaises(p.ProtocolError):
            p.decode(b"\x90\x40\x7f")
