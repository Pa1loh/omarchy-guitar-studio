"""JBL dual transport, performance profiles and Latency Lab analysis (no hardware, no sound)."""
import json
import os
import signal
import tempfile
import unittest

TMP = tempfile.mkdtemp()
for v in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
    os.environ[v] = os.path.join(TMP, v)
os.environ["OGS_TEST_JBL_SINKS"] = "usb=,bluetooth="  # no real sinks, never touches BlueZ

import numpy as np  # noqa: E402

from guitar_studio import cli, paths  # noqa: E402
from guitar_studio.audio import latencylab as L  # noqa: E402
from guitar_studio.audio import monitor, profiles  # noqa: E402
from guitar_studio.audio import pipewire as pw  # noqa: E402
from guitar_studio.jbl import bluetooth, transport  # noqa: E402


def node(name, api, vid=None, pid=None, desc="", codec=None, bus=None):
    props = {"device.api": api}
    if codec:
        props["api.bluez5.codec"] = codec
    if bus:
        props["device.bus"] = bus
    return pw.Node(1, name, desc, "Audio/Sink", vid, pid, props, "idle")


USB = node("alsa_output.usb-JBL_Boombox_4.analog-stereo", "alsa", "0x0ecb", "0x214e", "JBL Boombox 4", bus="usb")
BT = node("bluez_output.AA_BB_CC_DD_EE_FF.1", "bluez5", "bluetooth:0ecb", "0x214e", "JBL Boombox 4 de X", codec="aac")


class NodeIdentityTest(unittest.TestCase):
    def test_roles_and_transport(self):
        self.assertEqual((USB.role, USB.transport), ("jbl", "usb"))
        self.assertEqual((BT.role, BT.transport, BT.codec), ("jbl", "bluetooth", "aac"))

    def test_mac_redacted(self):
        self.assertNotIn("AA_BB", pw.redact_name(BT.name))
        self.assertEqual(transport.describe(BT)["node"], "bluez_output.XX.1")
        self.assertNotIn("AA_BB", json.dumps(cli.redact({"x": BT.name})))


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self._orig = transport.candidates

    def tearDown(self):
        transport.candidates = self._orig

    def fake(self, usb, bt):
        transport.candidates = lambda objs=None: {"usb": usb, "bluetooth": bt}

    def test_auto_prefers_usb(self):
        self.fake(USB, BT)
        self.assertEqual(transport.choose("auto", {})[0], "usb")

    def test_auto_falls_back_to_bluetooth(self):
        self.fake(None, BT)
        self.assertEqual(transport.choose("auto", {})[0], "bluetooth")
        self.assertEqual(transport.choose("auto", {"jbl_auto_bluetooth": False}), (None, None))

    def test_explicit_mode_never_substitutes(self):
        self.fake(None, BT)
        self.assertEqual(transport.choose("usb", {}), (None, None))
        self.fake(USB, None)
        self.assertEqual(transport.choose("bluetooth", {}), (None, None))

    def test_connect_persists_preference(self):
        c = paths.load_config()
        r = transport.connect("usb", c, bt_connect_if_needed=False)
        self.assertEqual(paths.load_config()["jbl_transport"], "usb")
        self.assertIn("error", r)  # nothing available: reported, not faked
        with self.assertRaises(ValueError):
            transport.connect("wifi", c)
        transport.connect("auto", c, bt_connect_if_needed=False)


class ProfileTest(unittest.TestCase):
    def test_quanta(self):
        self.assertEqual([profiles.PROFILES[k]["quantum"] for k in ("ultra", "performance", "balanced", "hq")],
                         [64, 128, 256, 512])
        self.assertEqual(profiles.resolve("Ultra-Low-Latency"), "ultra")
        with self.assertRaises(ValueError):
            profiles.resolve("turbo")

    def test_codec_never_guessed_or_forced(self):
        self.assertIsNone(profiles.bt_codec_for("ultra", {}, ["sbc", "aac"]))  # not measured -> unchanged
        self.assertEqual(profiles.bt_codec_for("ultra", {"bt_optimized": {"codec": "sbc"}}, ["sbc", "aac"]), "sbc")
        self.assertIsNone(profiles.bt_codec_for("ultra", {"bt_optimized": {"codec": "lc3"}}, ["sbc", "aac"]))
        self.assertEqual(profiles.bt_codec_for("hq", {}, ["sbc", "aac"]), "aac")
        self.assertIsNone(profiles.bt_codec_for("hq", {}, ["sbc"]))
        self.assertIsNone(profiles.bt_codec_for("balanced", {}, ["sbc", "aac"]))

    def test_profile_parsing(self):
        self.assertEqual(bluetooth._codec_of_profile("a2dp-sink-aac"), "aac")
        self.assertEqual(bluetooth._codec_of_profile("a2dp-sink-sbc_xq"), "sbc_xq")
        self.assertEqual(bluetooth._codec_of_profile("a2dp-sink"), "auto")
        self.assertIsNone(bluetooth._codec_of_profile("headset-head-unit"))


class LatencyAnalysisTest(unittest.TestCase):
    def synth(self, delay_ms, bursts=10, noise=0.002, gain=-0.05, lose_after=None):
        sig, starts = L.build_signal(bursts, 0.6)
        d = int(round(delay_ms * L.RATE / 1000))
        mic = np.zeros_like(sig)
        mic[d:] = sig[:-d] * gain if d else sig * gain  # attenuated, inverted polarity
        if lose_after is not None:
            mic[starts[lose_after]:] = 0
        mic += np.random.default_rng(1).normal(0, noise, mic.size)
        return sig, mic

    def test_recovers_known_delay(self):
        for ms in (4.0, 23.4, 180.0, 350.0):
            ref, mic = self.synth(ms)
            r = L.analyse(ref, mic, 10)
            self.assertEqual(r["detected"], 10, ms)
            self.assertAlmostEqual(r["latency_ms"]["median"], ms, delta=0.1)
            self.assertLess(r["latency_ms"]["jitter_std"], 0.1)

    def test_no_signal_is_not_a_number(self):
        ref, mic = self.synth(20, gain=0.0)
        r = L.analyse(ref, mic, 10)
        self.assertEqual(r["detected"], 0)
        self.assertIsNone(r["latency_ms"])

    def test_audio_loss_flagged(self):
        ref, mic = self.synth(20, lose_after=5)
        r = L.analyse(ref, mic, 10)
        self.assertTrue(r["audio_lost_suspected"])

    def test_stats_and_verdict(self):
        s = L.stats([10, 11, 12, 13, 40])
        self.assertEqual((s["median"], s["p95"], s["n"]), (12.0, 40.0, 5))
        self.assertEqual(L.verdict(15)["live_guitar"], "ok")
        self.assertEqual(L.verdict(28)["live_guitar"], "marginal")
        self.assertEqual(L.verdict(150)["live_guitar"], "not-recommended")
        self.assertEqual(L.verdict(None)["live_guitar"], "unknown")

    def test_stability_rule(self):
        good = {"latency_ms": {"jitter_std": 1.0, "jitter_p95_minus_median": 2.0}, "detected": 6, "xruns": {L.PLAY: 0}}
        self.assertTrue(L.is_stable(good, 6))
        self.assertFalse(L.is_stable({**good, "xruns": {L.REC: 2}}, 6))
        self.assertFalse(L.is_stable({**good, "detected": 3}, 6))

    def test_signal_is_low_level_and_tapered(self):
        sig, _ = L.build_signal(6, 0.6)
        self.assertLessEqual(np.max(np.abs(sig)), L.PEAK + 1e-9)
        c = L.chirp()
        self.assertLess(abs(c[0]) + abs(c[-1]), 1e-6)  # no clicks at burst edges

    def test_requires_consent(self):
        with self.assertRaises(L.LabError):
            L.measure("x", "y", confirmed=False)
        with self.assertRaises(L.LabError):
            L.optimize("y", confirmed=False, cfg={})


class SupervisorCommandsTest(unittest.TestCase):
    def test_commands_merge_and_are_consumed_once(self):
        st = {"pid": os.getpid()}
        monitor.send(st, 0, transport_mode="auto")
        monitor.send(st, 0, reroute="sink.b", target_volume=12)
        self.assertEqual(monitor.take_commands(), {"transport_mode": "auto", "reroute": "sink.b", "target_volume": 12})
        self.assertEqual(monitor.take_commands(), {})


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(list(args) + ["--json"])
        return rc, json.loads(buf.getvalue())

    def test_profile_list_and_apply(self):
        rc, out = self.run_cli("jbl", "profile")
        self.assertEqual(rc, 0)
        self.assertEqual(len(out["profiles"]), 4)

    def test_lab_refuses_without_device_or_consent(self):
        rc, out = self.run_cli("jbl", "latency", "--measure")
        self.assertEqual(rc, 2)
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
