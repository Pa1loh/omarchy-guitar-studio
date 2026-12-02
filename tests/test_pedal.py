import os
import tempfile
import unittest

from guitar_studio.cubebaby import protocol as p
from guitar_studio.cubebaby.mock import MockPedal
from guitar_studio.cubebaby.pedal import CubeBaby, SafetyError
from guitar_studio.cubebaby.variants import AC, GUITAR


def pedal(variant=GUITAR):
    os.environ["XDG_RUNTIME_DIR"] = tempfile.mkdtemp()
    import importlib
    from guitar_studio import paths
    importlib.reload(paths)
    m = MockPedal(variant)
    m._store = lambda: None
    from guitar_studio.cubebaby.livestate import Journal
    ped = CubeBaby(m, journal=Journal("test", file=paths.RUNTIME / "journal.json"))
    ped.connect()
    return ped, m


class PedalTest(unittest.TestCase):
    def test_variant_detection(self):
        self.assertEqual(pedal(GUITAR)[0].variant.key, "guitar")
        self.assertEqual(pedal(AC)[0].variant.key, "ac")

    def test_presets_decode(self):
        ped, _ = pedal()
        pr = ped.presets(live=False)
        self.assertEqual(pr["A"]["volume"], 0x63)
        self.assertEqual(pr["B"]["time"], 24)
        self.assertEqual(set(pr), {"A", "B", "C"})

    def test_live_write_is_volatile_and_clamped(self):
        ped, m = pedal()
        self.assertEqual(ped.set_live("B", "gain", 99), 7)
        self.assertEqual(ped.presets(live=True)["B"]["gain"], 7)
        self.assertEqual(ped.presets(live=False)["B"]["gain"], 3)
        last = [f for f in m.sent if f.cmd == p.CMD_WRITE][-1]
        bank, addr, _ = p.parse_mem_header(last.data)
        self.assertEqual((bank, addr), (5, 0x80000000 + 16 + 1))

    def test_persistent_write_requires_confirmation(self):
        ped, _ = pedal()
        raw = ped.read_presets(live=True)
        with self.assertRaises(SafetyError):
            ped.save_presets(raw, confirmed=False)
        ped.save_presets(raw, confirmed=True)

    def test_firmware_region_is_unreachable(self):
        ped, m = pedal()
        n = len(m.sent)
        for bank, addr in ((0, 0x0), (0, 0x30000), (0, 0x68FFF), (0, 0x71000), (5, 0x30), (1, 0x0)):
            with self.assertRaises(SafetyError):
                ped.write(bank, addr, b"\x00", persistent_ok=True)
            with self.assertRaises(SafetyError):
                ped.read(bank, addr, 16)
        self.assertEqual(len(m.sent), n, "nothing may be sent for a refused request")

    def test_live_write_only_documented_offsets(self):
        ped, _ = pedal()
        with self.assertRaises(SafetyError):
            ped.write(5, 0x80000000 + 13, b"\x00")
        with self.assertRaises(SafetyError):
            ped.write(5, 0x80000000, b"\x00\x00")

    def test_ir_erase_needs_confirmation_and_stays_in_window(self):
        ped, _ = pedal()
        with self.assertRaises(SafetyError):
            ped.erase_ir_sector(0, confirmed=False)
        with self.assertRaises(SafetyError):
            ped.erase_ir_sector(8, confirmed=True)
        from guitar_studio.cubebaby import ir
        rec = ir.build_record([0.5, 0.25], 0.7)
        ped.write_ir_slot(2, rec, confirmed=True)
        self.assertAlmostEqual(ir.parse_record(ped.read_ir_slot(2))["distance"], 0.7, places=4)

    def test_loopback(self):
        ped, _ = pedal()
        ped.set_loopback(False)
        self.assertFalse(ped.loopback())
        ped.set_loopback(True)
        self.assertTrue(ped.loopback())

    def test_unknown_variant_is_read_only(self):
        ped, m = pedal()
        m.flash_info = m.flash_info[:4] + (0x1234).to_bytes(4, "little") + m.flash_info[8:]
        ped.connect()
        self.assertIsNone(ped.variant)
        with self.assertRaises(Exception):
            ped.set_live("A", "gain", 1)


class LiveStateRegressionTest(unittest.TestCase):
    """Real hardware (chip 0x4F06, 2026-12-02): the live RAM reads back as zeros."""

    def test_live_ram_reads_zero_but_estimate_tracks_edits(self):
        ped, _ = pedal()
        self.assertEqual(ped.read_live_ram(), bytes(48))
        self.assertEqual(ped.presets(live=True), ped.presets(live=False))  # no edits yet: estimate == saved
        ped.set_live("A", "tone", 2)
        est = ped.presets(live=True)
        self.assertEqual(est["A"]["tone"], 2)
        self.assertEqual(est["B"], ped.presets(live=False)["B"])

    def test_save_never_writes_zeros_from_live_ram(self):
        ped, m = pedal()
        saved_before = bytes(m.persistent)
        ped.set_live("C", "gain", 5)
        ped.save_presets(ped.read_presets(live=True), confirmed=True)
        self.assertNotEqual(bytes(m.persistent), bytes(48))
        self.assertEqual(m.persistent[32 + 1], 5)
        self.assertEqual(bytes(m.persistent[:32]), saved_before[:32])
        self.assertEqual(ped.journal.slots, {}, "journal cleared after save")

    def test_journal_resets_when_pedal_is_replugged(self):
        from guitar_studio.cubebaby.livestate import Journal
        f = pedal()[0].journal.file
        j = Journal("boot:1:10", file=f)
        j.record("A", "gain", 3)
        self.assertEqual(Journal("boot:1:10", file=f).slots, {"A": {"gain": 3}})
        self.assertEqual(Journal("boot:1:11", file=f).slots, {})

    def test_dropped_read_reply_is_retried(self):
        ped, m = pedal()
        orig, dropped = m.send, []

        def flaky(msg):
            fr = p.decode(msg)
            if fr.cmd == p.CMD_READ and not dropped:
                dropped.append(fr)  # swallow the first read: no reply, like the real pedal sometimes
                return
            orig(msg)
        m.send = flaky
        ped.read_ir_slot(0)
        self.assertEqual(len(dropped), 1)
        self.assertEqual(ped.retries, 1)

