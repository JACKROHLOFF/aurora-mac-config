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

    def test_limit_is_not_a_rebuild(self):
        from aurora import core
        with patch.object(core, "ok", return_value=subprocess.CompletedProcess([], 0)) as run:
            for value in (True, 49, 101, "80", 80.5):
                self.assertTrue(battery.apply_limit(value))
            run.assert_not_called()
            for value, target in [(80, 80), (None, 100)]:
                with patch.object(battery, "read_limit", return_value=target):
                    self.assertIsNone(battery.apply_limit(value))
                run.assert_called_with(["/run/current-system/sw/bin/systemctl", "start",
                                        f"poppyos-charge@{target}.service"], timeout=120)
            with patch.object(battery, "read_limit", return_value=100):
                self.assertTrue(battery.apply_limit(80))
            run.return_value = subprocess.CompletedProcess([], 1)
            self.assertTrue(battery.apply_limit(None))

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
