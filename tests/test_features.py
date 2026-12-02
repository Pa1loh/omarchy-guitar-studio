import json
import math
import os
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp()
for v in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
    os.environ[v] = os.path.join(TMP, v)
os.environ["OGS_MOCK_PEDAL"] = "guitar"

from guitar_studio import cli  # noqa: E402
from guitar_studio.automation import timeline  # noqa: E402
from guitar_studio.dsp import chain  # noqa: E402
from guitar_studio.midi.rawmidi import MidiStream  # noqa: E402
from guitar_studio.presets import library as lib  # noqa: E402
from guitar_studio.tone import engine  # noqa: E402


class ToneEngineTest(unittest.TestCase):
    def test_known_songs_match(self):
        for q in ("Metallica - Master of Puppets", "Metallica — Nothing Else Matters", "Pink Floyd - Comfortably Numb",
                  "Nirvana - Come As You Are", "Guns N' Roses - Sweet Child O' Mine", "Metallica - Enter Sandman"):
            r = engine.generate(q, "guitar")
            self.assertEqual(r["confidence"], "profile", q)

    def test_only_real_params_within_range(self):
        from guitar_studio.cubebaby.variants import BY_KEY
        for vk in ("guitar", "ac"):
            v = BY_KEY[vk]
            for q in ("djent ambient shoegaze solo", "jazz clean", "Pink Floyd Comfortably Numb"):
                for k, val in engine.generate(q, vk)["pedal"].items():
                    self.assertLessEqual(val, v.param(k).maximum)
                    self.assertGreaterEqual(val, 0)

    def test_type_untouched_without_labels(self):
        r = engine.generate("Master of Puppets", "guitar")
        self.assertNotIn("type", r["pedal"])
        r = engine.generate("Master of Puppets", "guitar", labels={"6": "high-gain"})
        self.assertEqual(r["pedal"]["type"], 6)


class LibraryTest(unittest.TestCase):
    def test_save_search_export_import(self):
        t = lib.save(lib.new_tone("Test Clean", {"gain": 1}, artist="Someone", tags=["clean"]))
        self.assertEqual(lib.search("someone")[0]["id"], t["id"])
        self.assertEqual(lib.search(tag="clean")[0]["id"], t["id"])
        f = Path(TMP) / "b.json"
        lib.export_bundle([t["id"]], f)
        lib.delete(t["id"])
        self.assertEqual(lib.import_file(f)["added"], [t["id"]])
        self.assertEqual(json.loads(f.read_text())["format"], "ogs-tone-bundle/1")

    def test_validation(self):
        with self.assertRaises(ValueError):
            lib.validate({"format": "nope", "name": "x"})


class TimelineTest(unittest.TestCase):
    def test_parse(self):
        cues = timeline.parse("00:00 A clean\n00:45 tone:dist\n# x\n02:10 Solo\n1:03:15 C")
        self.assertEqual([c.target for c in cues], ["A", "tone:dist", "tone:Solo", "C"])
        self.assertEqual(cues[-1].at, 3795)

    def test_run_local(self):
        fired = []
        timeline.run(timeline.parse("00:00 A\n00:00.2 B"), fired.append)
        self.assertEqual([c.target for c in fired], ["A", "B"])


class ChainTest(unittest.TestCase):
    def test_render_contains_enabled_only_and_cuts_only(self):
        fx = {"gate": {"enabled": True}, "eq": {"enabled": True, "high_db": 6, "mid_db": -4}, "reverb": {"enabled": True}}
        conf = chain.render(fx, "node.name = a", "node.name = b", 256)
        self.assertIn("noisegate", conf)
        self.assertNotIn("drive_clip", conf)
        self.assertIn('"Gain" = 0.0 } }', conf.split("eq_high")[1].split("\n")[0])
        self.assertIn('"Gain" = -4.0', conf)
        self.assertIn('outputs = [ "out:Out" ]', conf)

    def test_reverb_ir_is_l1_bounded(self):
        import struct
        import wave
        ir = chain.reverb_ir(0.5)
        g = chain._gain_for(ir)
        with wave.open(str(ir)) as w:
            data = w.readframes(w.getnframes())
        s = struct.unpack(f"<{len(data) // 4}i", data)
        l1 = sum(abs(x) / 2147483000 for x in s) * g
        self.assertLessEqual(l1, 1.0001)


class MidiStreamTest(unittest.TestCase):
    def test_split(self):
        s = MidiStream()
        out = s.feed(bytes([0x90, 0x40, 0x7F, 0xF0, 1, 2]))
        out += s.feed(bytes([0xF8, 3, 0xF7, 0x40, 0x00]))
        self.assertEqual(out, [bytes([0x90, 0x40, 0x7F]), bytes([0xF8]), bytes([0xF0, 1, 2, 3, 0xF7]), bytes([0x90, 0x40, 0x00])])


class AnalysisTest(unittest.TestCase):
    def test_pitch_detection(self):
        from guitar_studio.audio import analysis
        if analysis.np is None:
            self.skipTest("numpy not installed")
        for f in (82.41, 110.0, 196.0, 329.63):
            s = [int(8000 * (math.sin(2 * math.pi * f * i / 48000) + 0.3 * math.sin(4 * math.pi * f * i / 48000))) for i in range(4096)]
            got = analysis.detect_pitch(s)
            self.assertAlmostEqual(got, f, delta=f * 0.01)
        self.assertEqual(analysis.note_for(440.0)["note"], "A4")
        self.assertIsNone(analysis.detect_pitch([0] * 4096))

    def test_levels(self):
        from guitar_studio.audio import analysis
        self.assertTrue(analysis.levels([32767] * 100)["clip"])
        self.assertEqual(analysis.levels([0] * 100)["peak_db"], -120.0)


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(list(args) + ["--json"])
        return rc, json.loads(buf.getvalue())

    def test_pedal_info_and_set(self):
        rc, d = self.run_cli("pedal", "info")
        self.assertEqual(rc, 0)
        self.assertEqual(d["flash_info"]["chip_id"], "0x4F06")
        rc, d = self.run_cli("pedal", "set", "gain=3", "--slot", "C")
        self.assertEqual(d["applied_live"], {"gain": 3})

    def test_save_refused_without_yes(self):
        rc, d = self.run_cli("pedal", "save")
        self.assertEqual(rc, 2)
        self.assertFalse(d["ok"])

    def test_volume_is_capped(self):
        rc, d = self.run_cli("volume", "90")
        self.assertEqual(d["volume"], 20)

    def test_volume_cap_raise_needs_yes(self):
        rc, _ = self.run_cli("config", "volume_cap", "50")
        self.assertEqual(rc, 2)

    def test_tone_apply_and_undo(self):
        self.run_cli("tone", "generate", "Nirvana Come As You Are", "--save", "CAYA")
        rc, d = self.run_cli("tone", "apply", "caya")
        self.assertEqual(rc, 0)
        self.assertFalse(d["persisted"])
        rc, d = self.run_cli("tone", "undo")
        self.assertEqual(rc, 0)

    def test_backup(self):
        rc, d = self.run_cli("pedal", "backup")
        self.assertTrue(Path(d["backup"], "manifest.json").exists())
