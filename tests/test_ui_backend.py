"""Backend pieces the redesigned UI depends on: demo snapshots, slot names, backing list."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, env=None):
    e = dict(os.environ, PYTHONPATH=str(ROOT / "backend"), OGS_MOCK_PEDAL="guitar", **(env or {}))
    return subprocess.run([sys.executable, "-m", "guitar_studio", *args], capture_output=True, text=True, env=e, timeout=60)


class DemoSnapshotTest(unittest.TestCase):
    def test_every_scenario_is_labelled_and_has_the_ui_schema(self):
        from guitar_studio import demo
        for sc in demo.SCENARIOS:
            st = demo.snapshot(sc, {}, "0.0.0")
            self.assertEqual(st["demo"], sc)
            for key in ("monitor", "pedal", "transport", "jbl", "latency_results", "config", "demo_extras"):
                self.assertIn(key, st, f"{sc}: {key}")
            for r in st["latency_results"]:
                self.assertEqual(r["label"], "demo", "demo numbers must be marked")

    def test_unknown_scenario_falls_back(self):
        from guitar_studio import demo
        self.assertEqual(demo.snapshot("nope", {}, "x")["demo"], "studio")


class CliUiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {"XDG_CONFIG_HOME": self.tmp.name + "/c", "XDG_DATA_HOME": self.tmp.name + "/d",
                    "XDG_STATE_HOME": self.tmp.name + "/s", "XDG_RUNTIME_DIR": self.tmp.name + "/r", "HOME": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def test_ui_state_demo_flag(self):
        r = cli("ui-state", "--demo", "offline", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        st = json.loads(r.stdout)
        self.assertEqual(st["demo"], "offline")
        self.assertFalse(st["pedal"]["connected"])

    def test_preset_rename_is_stored_locally(self):
        r = cli("preset", "rename", "B", "--name", "Lead", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = cli("ui-state", env=self.env)
        self.assertEqual(json.loads(r.stdout)["config"]["slot_names"].get("B"), "Lead")

    def test_backing_list_finds_audio_only(self):
        d = Path(self.tmp.name) / "Music" / "Backing"
        d.mkdir(parents=True)
        (d / "groove.flac").write_bytes(b"x")
        (d / "notes.txt").write_text("x")
        r = cli("backing", "list", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        names = [f["name"] for f in json.loads(r.stdout)["files"]]
        self.assertEqual(names, ["groove"])


if __name__ == "__main__":
    unittest.main()
