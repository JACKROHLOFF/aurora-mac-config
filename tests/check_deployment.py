"""Fault injection with isolated config paths, fake rebuild and fake sysfs."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("charge", ROOT/"nixos/charge-limit.py")
charge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(charge)


class Deployment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = r = Path(self.tmp.name)
        self.etc = r / "etc"
        self.etc.mkdir()
        for name in ("owner.nix", "flake.nix", "machine.nix", "flake.lock"):
            (self.etc / name).write_text("unchanged")
        (r/"nixos").mkdir()
        (r/"nixos/new").touch()
        fake = r/"nixos-rebuild"
        fake.write_text("""#!/bin/sh
set -eu
test -e mac/new
grep -q owner-base owner.nix
grep -q unchanged owner-base.nix
test "$1" != "$FAIL"
""")
        fake.chmod(0o700)
        # Do not add root-path overrides to the deployed script.
        text = (ROOT/"deploy.sh").read_text()
        for old, new in {
            "etc=/etc/nixos": f"etc={self.etc}", "backup_root=/var/backups/poppyos": f"backup_root={r}/backups",
            "/run/poppyos-deploy.lock": f"{r}/lock", "/var/tmp/poppyos.": f"{r}/stage.",
            "/etc/.poppyos.": f"{r}/work.", "export PATH=/run/current-system/sw/bin": f"export PATH={r}:$PATH",
        }.items():
            self.assertIn(old, text)
            text = text.replace(old, new)
        (r/"deploy.sh").write_text(text)

    def deploy(self, mode, fail=""):
        result = subprocess.run(["bash", str(self.root/"deploy.sh"), mode],
                                env=dict(os.environ, FAIL=fail), capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, not fail, result.stderr)
        self.assertFalse(list(self.root.glob("stage.*")))

    def test_failed_first_install(self):
        for mode, failure in (("build", ""), ("test", "build"), ("test", "test")):
            self.deploy(mode, failure)
            self.assertFalse((self.etc/"mac").exists())
            self.assertFalse((self.etc/"owner-base.nix").exists())
            self.assertEqual((self.etc/"owner.nix").read_text(), "unchanged")

    def test_existing_install(self):
        self.deploy("test")
        (self.etc/"mac/old").touch()
        self.deploy("test", "test")
        self.assertTrue((self.etc/"mac/old").exists())
        self.deploy("test")
        self.assertFalse((self.etc/"mac/old").exists())
        self.assertTrue(list(self.root.glob("backups/*/nixos/mac/old")))
        self.assertEqual((self.etc/"owner-base.nix").read_text(), "unchanged")

    def test_charge_restore_and_failure(self):
        device = self.root/"fake_sysfs"
        device.write_text("100")
        for request, want in [("80", 80), ("restore", 80), ("100", 100)]:
            charge.apply(request, device, self.root)
            self.assertEqual(int(device.read_text()), want)
            self.assertEqual(int((self.root/"limit").read_text()), want)
            device.write_text("100")
        with self.assertRaises(ValueError):
            charge.apply("101", device, self.root)
        with patch.object(charge.os, "replace", side_effect=OSError), self.assertRaises(OSError):
            charge.apply("80", device, self.root)
        self.assertEqual(int(device.read_text()), 100)
        self.assertEqual(int((self.root/"limit").read_text()), 100)


if __name__ == "__main__":
    unittest.main()
