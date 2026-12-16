"""Exercise the benchmark with synthetic clock and kernel readings."""
import io
import unittest
import subprocess
from contextlib import redirect_stdout
from unittest.mock import patch

from aurora import battery


class BatteryTest(unittest.TestCase):
    def sample(self, sleep=True, duration=3600, count=1, mode="deep", end=79, failed=0):
        output = io.StringIO()
        with (
            patch.object(battery, "energy", side_effect=[80, end]),
            patch.object(battery, "read", side_effect=["90000000", "[deep]"]),
            patch.object(battery, "counters", side_effect=[(0, 0), (count, failed)]),
            patch.object(battery, "time") as clock,
            patch.object(battery.subprocess, "check_output", return_value=f"PM: suspend entry ({mode})"),
            redirect_stdout(output),
        ):
            clock.clock_gettime.side_effect = [0, duration]
            clock.monotonic.side_effect = [0, 5 if sleep else duration]
            battery.measure(sleep, 30)
        return output.getvalue()

    off = dict(enabled=False, supported=True, start=100, end=100, profile=[75, 80])
    on = dict(enabled=True, supported=True, start=75, end=80, profile=[75, 80])

    def test_thresholds(self):
        self.assertTrue(battery.matches(self.off, None))
        self.assertTrue(battery.matches(self.on, 80))
        for state in [self.off, {}, dict(self.on, start=100), dict(self.on, enabled=False),
                      dict(self.on, supported=False), dict(self.on, profile=[70, 80])]:
            self.assertFalse(battery.matches(state, 80))
        for value in (True, 49, 75, 100, 101, "80", 80.0):
            self.assertTrue(battery.apply_limit(value))

    def test_policy_transaction(self):
        import tempfile
        from pathlib import Path
        from aurora import core
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(core, "SETTINGS_PATH", Path(tmp)/"prefs.json"),
              patch.object(core, "LEGACY_SETTINGS", None),
              patch.object(battery, "thresholds") as state,
              patch.object(battery.subprocess, "run") as call,
              patch.object(battery.time, "sleep")):
            state.side_effect = [self.off, self.off, self.on]
            self.assertIsNone(battery.apply_limit(80))
            self.assertEqual(call.call_args.args[0][-3:], ["EnableChargeThreshold", "b", "true"])
            self.assertEqual(core.load()["battery"]["chargeLimitPercent"], 80)
            state.side_effect = None
            state.return_value = self.on
            call.side_effect = subprocess.CalledProcessError(1, "busctl")
            self.assertTrue(battery.apply_limit(None))
            call.side_effect = None
            self.assertTrue(battery.apply_limit(None))
            state.side_effect = [self.on, self.off, self.off, self.on]
            with patch.object(core, "set_value", side_effect=OSError):
                self.assertTrue(battery.apply_limit(None))
            self.assertEqual(call.call_args.args[0][-1], "true")
            self.assertEqual(core.load()["battery"]["chargeLimitPercent"], 80)
            state.side_effect = [self.on, self.off]
            self.assertIsNone(battery.apply_limit(None, reset=True))
            self.assertIsNone(core.load()["battery"]["chargeLimitPercent"])

    def test_rates(self):
        self.assertIn("1.00 W average", self.sample())
        self.assertIn("10.00 W average", self.sample(sleep=False, count=0, end=70))

    def test_invalid_samples(self):
        for case in (dict(duration=10), dict(count=2), dict(failed=1), dict(mode="s2idle"),
                     dict(end=80), dict(sleep=False)):
            with self.subTest(case=case), self.assertRaises(SystemExit):
                self.sample(**case)

    def test_ac(self):
        with patch.object(battery, "read", side_effect=["Discharging", "1"]), self.assertRaises(SystemExit):
            battery.energy()


if __name__ == "__main__":
    unittest.main()
