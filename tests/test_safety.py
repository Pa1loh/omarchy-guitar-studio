"""Regression tests for the v0.3.0 safety/concurrency fixes (PANIC, early abort, CLI errors)."""
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from guitar_studio import jobs

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

ROOT = Path(__file__).resolve().parents[1]


class JobsTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(jobs, "JOBS", self.tmp / "jobs"),
                        mock.patch.object(jobs, "CANCEL", self.tmp / "cancel-epoch")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()


class PanicCancelsJobsTest(JobsTestBase):
    def test_job_started_before_panic_can_never_play_again(self):
        with jobs.job("latency-lab") as j:
            j.check()  # fine before panic
            time.sleep(0.01)
            jobs.cancel_all("test")
            self.assertTrue(j.cancelled())
            with self.assertRaises(jobs.Cancelled):
                j.check()

    def test_job_started_after_panic_is_not_cancelled(self):
        jobs.cancel_all("old panic")
        time.sleep(0.01)
        with jobs.job("latency-lab") as j:
            j.check()

    def test_panic_terminates_a_running_job_process_and_its_cleanup_runs(self):
        marker = self.tmp / "cleanup-ran"
        code = textwrap.dedent(f"""
            import sys, time
            sys.path.insert(0, {str(ROOT / 'backend')!r})
            from pathlib import Path
            from guitar_studio import jobs
            jobs.JOBS = Path({str(self.tmp / 'jobs')!r}); jobs.CANCEL = Path({str(self.tmp / 'cancel-epoch')!r})
            try:
                with jobs.job("bt-optimize"):
                    print("ready", flush=True)
                    time.sleep(30)
            except jobs.Cancelled:
                Path({str(marker)!r}).write_text("ok")
        """)
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.assertEqual(proc.stdout.readline().strip(), "ready")
        stopped = jobs.cancel_all("test")
        self.assertEqual([s["kind"] for s in stopped], ["bt-optimize"])
        proc.wait(5)
        self.assertTrue(marker.exists(), "the job's cleanup (finally/except) must run on PANIC")
        self.assertEqual(jobs.running(), [])

    def test_measure_refuses_to_start_after_panic(self):
        from guitar_studio.audio import latencylab
        if latencylab.np is None:
            self.skipTest("numpy")
        with jobs.job("latency-lab") as j:
            time.sleep(0.01)
            jobs.cancel_all("test")
            fake = mock.Mock(transport="usb", codec=None, description="x")
            fake.name = "sink"
            with mock.patch.object(latencylab.pw, "dump", return_value=[]), \
                    mock.patch.object(latencylab.pw, "find", return_value=fake), \
                    mock.patch.object(latencylab.subprocess, "Popen") as popen:
                with self.assertRaises(jobs.Cancelled):
                    latencylab.measure("sink", "mic", confirmed=True, job=j)
                popen.assert_not_called()

    def test_metronome_does_not_start_if_panic_happened_while_preparing(self):
        from guitar_studio.audio import media

        def slow_click(*a, **k):
            jobs.cancel_all("pressed while the click track renders")
            return self.tmp / "click.wav"
        with mock.patch.object(media, "click_track", side_effect=slow_click), \
                mock.patch.object(media, "metronome_stop"), \
                mock.patch.object(media, "_output", return_value=None), \
                mock.patch.object(media.subprocess, "Popen") as popen:
            with self.assertRaises(jobs.Cancelled):
                media.metronome_start({"backing_cap": 20}, 100)
            popen.assert_not_called()


@unittest.skipIf(np is None, "numpy")
class EarlyAcousticLossTest(unittest.TestCase):
    def _signals(self, heard):
        from guitar_studio.audio import latencylab as lab
        sig, starts = lab.build_signal(len(heard), 0.3)
        ref = sig.copy()
        mic = np.random.default_rng(1).normal(0, 0.002, sig.size)
        d = int(0.030 * lab.RATE)
        tpl = lab.chirp() * lab.PEAK * 0.5
        for ok, s in zip(heard, starts):
            if ok and s + d + tpl.size <= mic.size:
                mic[s + d:s + d + tpl.size] += tpl
        return ref, mic, starts

    def test_loss_detected_after_two_missed_bursts(self):
        from guitar_studio.audio import latencylab as lab
        ref, mic, _ = self._signals([True, True, True, False, False, False, False, False])
        self.assertEqual(lab.early_check(ref, mic, 8), "lost")

    def test_partial_recording_detects_loss_before_the_end(self):
        from guitar_studio.audio import latencylab as lab
        ref, mic, starts = self._signals([True, True, False, False, True, True, True, True, True, True])
        cut = starts[4]  # the 5th burst has not even started: the test is less than half-way through
        self.assertEqual(lab.early_check(ref[:cut], mic[:cut], 10), "lost")

    def test_silent_microphone_stops_after_three_bursts(self):
        from guitar_studio.audio import latencylab as lab
        ref, mic, _ = self._signals([False] * 6)
        self.assertEqual(lab.early_check(ref, mic, 6), "silent")

    def test_healthy_run_is_not_flagged(self):
        from guitar_studio.audio import latencylab as lab
        ref, mic, _ = self._signals([True] * 8)
        self.assertIsNone(lab.early_check(ref, mic, 8))


class CliErrorContractTest(unittest.TestCase):
    """The panel treats: exit 0 + valid JSON = success; anything else = failure with a message."""

    def run_cli(self, *argv):
        from guitar_studio import cli
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(list(argv))
        return rc, buf.getvalue()

    def test_os_error_becomes_json_error_not_traceback(self):
        from guitar_studio import cli
        with mock.patch.object(cli, "cmd_status", side_effect=OSError("device busy")):
            p = cli.build_parser()
            with mock.patch.object(cli, "build_parser", return_value=p):
                for sp in p._subparsers._group_actions[0].choices.values():
                    if sp.get_default("fn") is not None and sp.prog.endswith(" status"):
                        sp.set_defaults(fn=cli.cmd_status)
                rc, out = self.run_cli("status", "--json")
        self.assertNotEqual(rc, 0)
        d = json.loads(out)
        self.assertFalse(d["ok"])
        self.assertIn("device busy", d["error"])

    def test_cancelled_has_its_own_exit_code(self):
        from guitar_studio import cli
        with mock.patch.object(cli, "cmd_stop", side_effect=jobs.Cancelled("x cancelled by PANIC")):
            p = cli.build_parser()
            for sp in p._subparsers._group_actions[0].choices.values():
                if sp.prog.endswith(" stop"):
                    sp.set_defaults(fn=cli.cmd_stop)
            with mock.patch.object(cli, "build_parser", return_value=p):
                rc, out = self.run_cli("stop", "--json")
        self.assertEqual(rc, 3)
        self.assertTrue(json.loads(out)["cancelled"])


if __name__ == "__main__":
    unittest.main()
