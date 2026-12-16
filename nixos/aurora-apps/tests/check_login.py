"""Only synthetic collection metadata is needed to test the boot gate."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aurora import doctor, login


class LoginTest(unittest.TestCase):
    def test_metadata(self):
        with patch.object(login, "query", side_effect=[["/login"], [login.OLD], False, False]) as query:
            self.assertEqual(len(login.problems(login.metadata())), 2)
            for call in query.call_args_list:
                self.assertIn(call.args[-1], ("default", "login", "Locked"))
        for values in ([["/login"], ["/login"], True, True], [["/"], ["/"]],
                       [["/login"], ["/login"], False, OSError()]):
            with patch.object(login, "query", side_effect=values):
                self.assertTrue(login.problems(login.metadata()))
        with patch.object(login, "query", side_effect=[["/login"], ["/login"], False, True]):
            self.assertFalse(login.problems(login.metadata()))

    def test_boot_gate(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(login, "RECORD", Path(tmp)/"boot.json"),
              patch.object(login, "metadata", return_value=dict(
                  keyring_login_default=True, keyring_locked=False, old_keyring_locked=True)),
              patch.object(login, "verified_backup", return_value=False) as backup,
              patch.object(doctor, "collect", return_value={
                  "display": {"session_connected": True}, "summary": {"failed": []}}) as report,
              patch.object(login.core, "load", return_value={"battery": {"chargeLimitPercent": 80}}),
              patch.object(login.battery, "thresholds", return_value=dict(
                  supported=True, enabled=True, start=75, end=80, profile=[75, 80])) as state,
              patch.object(login, "boot_id", return_value="original")):
            with self.assertRaises(SystemExit):
                login.check("pre-boot")
            backup.return_value = True
            report.return_value["summary"]["failed"].append("agent")
            with self.assertRaises(SystemExit):
                login.check("pre-boot")
            report.return_value["summary"]["failed"].clear()
            state.return_value["start"] = 100
            with self.assertRaises(SystemExit):
                login.check("pre-boot")
            self.assertFalse(login.RECORD.exists())
            state.return_value["start"] = 75
            login.check("pre-boot")
            self.assertTrue(login.RECORD.is_file())
            with self.assertRaisesRegex(SystemExit, "different boot"):
                login.check("post-boot")


if __name__ == "__main__":
    unittest.main()
