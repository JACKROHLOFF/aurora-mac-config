import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from aurora import core, display_preview


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"config/settings.json"
        self.legacy = Path(tmp.name)/"old.json"
        self.legacy.write_text('{"display":{"scale":1.5}}')
        for ctx in (patch.object(core, "SETTINGS_PATH", self.path),
                    patch.object(core, "LEGACY_SETTINGS", self.legacy),
                    patch.dict(os.environ, XDG_RUNTIME_DIR=tmp.name, HYPRLAND_INSTANCE_SIGNATURE="test")):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_migration_recovery_and_reset(self):
        self.assertEqual(core.load()["display"]["scale"], 1.5)
        self.assertFalse(self.path.exists())
        core.set_value("dock.enabled", False)
        core.set_value("motion.enabled", False)
        self.path.write_text("{")
        self.assertTrue(core.read_preferences()[1])
        self.assertFalse(core.load()["dock"]["enabled"])
        core.reset_section("display")
        self.assertEqual(core.load()["display"]["scale"], 2)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.legacy.read_text()), {"display":{"scale":1.5}})

    def test_invalid_and_concurrent_edits(self):
        for key, value in [("display.scale", 0), ("battery.chargeLimitPercent", 200),
                           ("lock.enabled", None), ("lock.afterMinutes", False),
                           ("appearance.accent", "bad"), ("display.external.DP-1", {"scale": -1})]:
            with self.assertRaises(ValueError):
                core.set_value(key, value)
        keys = ["dock.enabled", "motion.enabled", "topBar.showDate", "lock.enabled"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda key: core.set_value(key, False), keys))
        self.assertFalse(any(core.get(core.load(), key) for key in keys))

    def test_display_confirmation(self):
        with patch.object(core, "spawn"), patch.object(display_preview.subprocess, "run"):
            first = display_preview.begin("display.scale", 2)
            self.assertFalse(self.path.exists())
            self.assertEqual(display_preview.current()["display"]["scale"], 2)
            with patch.object(display_preview, "now", return_value=1e12):
                self.assertFalse(display_preview.finish(first, True))
            self.assertEqual(core.load()["display"]["scale"], 1.5)
            second = display_preview.begin("display.scale", 2)
            self.assertFalse(display_preview.finish(first, False))
            self.assertTrue(display_preview.finish(second, True))
            self.assertEqual(core.load()["display"]["scale"], 2)


if __name__ == "__main__":
    unittest.main()
