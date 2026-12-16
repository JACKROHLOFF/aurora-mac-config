"""Unit tests for aurora-desktop doctor (privacy, classification, sleep parsing)."""
import json
import unittest
from unittest.mock import patch

from aurora import doctor


class DoctorTests(unittest.TestCase):
    def test_app_identity_ignores_shell_arguments(self):
        shell = "/nix/store/demo-bash/bin/bash"
        self.assertEqual(doctor._program_path(shell, ["bash", "-c", "hyprlock waybar"]), shell)
        wrapper = "/nix/store/demo-aurora-apps/bin/.aurora-icons-wrapped"
        self.assertEqual(doctor._program_path("/bin/python3", ["python3", wrapper]), wrapper)

    def test_parse_sleep_journal(self):
        lines = [
            "1797370000.000000 jOS kernel: PM: suspend entry (deep)",
            "1797370001.200000 jOS kernel: macsmc 50c600000.smc: wake record: MBSE 0x10650, MBSW 00 00 00 00 00 00 00 00",
            "1797370001.300000 jOS kernel: PM: suspend exit",
            "1797371000.000000 jOS kernel: PM: suspend entry (deep)",
            "1797371360.500000 jOS kernel: macsmc 50c600000.smc: wake record: MBSE 0x10050, MBSW 01 00: pwrbtn",
            "1797371360.600000 jOS kernel: PM: suspend exit",
        ]
        events = doctor.parse_sleep_journal(lines)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["mode"], "deep")
        self.assertEqual(events[0]["duration_seconds"], 1.3)
        self.assertEqual(events[1]["duration_seconds"], 360.6)
        self.assertIn("pwrbtn", events[1]["wake_record"])

    def test_privacy_excludes_window_titles_and_finger_names(self):
        fake_monitors = [{
            "id": 0, "name": "eDP-1", "disabled": False,
            "width": 3456, "height": 2234, "scale": 2, "refreshRate": 120.0,
            "vrr": True, "hardwareDetails": {"hdr": True},
            "colorManagementPreset": "srgb", "currentFormat": "XRGB8888",
        }]
        fake_clients = [{
            "mapped": True, "class": "google-chrome", "monitor": 0, "xwayland": False,
            "title": "TOP_SECRET_WINDOW_TITLE_DO_NOT_LEAK",
            "initialTitle": "ANOTHER_SECRET_TITLE",
        }]
        with patch.object(doctor.core, "hyprctl_json", side_effect=lambda q: fake_monitors if "monitors" in q else fake_clients):
            disp = doctor._display_info()
        serialized = json.dumps(disp)
        self.assertNotIn("TOP_SECRET_WINDOW_TITLE", serialized)
        self.assertNotIn("ANOTHER_SECRET_TITLE", serialized)
        self.assertEqual(disp["clients"], [{"class": "google-chrome", "output": "eDP-1", "backend": "Wayland"}])

    def test_summarize_buckets_flags_stale_polkit_and_hidden_cursor(self):
        sample = {
            "services": {
                "polkit.service": {"load": "loaded", "active": "active"},
                "fprintd.service": {"load": "loaded", "active": "active"},
                "broken.service": {"load": "loaded", "active": "failed"},
                "idle-unit.service": {"load": "loaded", "active": "inactive"},
            },
            "display": {
                "session_connected": True,
                "builtin": {"name": "eDP-1", "disabled": False, "width": 3456, "height": 2234, "refresh_hz": 120.0, "vrr": True},
                "external": [],
                "clients": [{"class": "ChatGPT", "output": "eDP-1", "backend": "XWayland"}],
                "xwayland_count": 1,
                "wayland_count": 0,
            },
            "auth": {
                "reader_present": True,
                "fingerprints_enrolled": False,
                "polkit_agent_active": True,
                "polkit_agent_stale": True,
            },
            "lock": {
                "hide_cursor": True,
                "pam_hyprlock_touchid_rearm": False,
            },
            "stale_processes": {
                "stale": [{"name": "aurora-launchpad", "pid": 1234, "running_package": "old", "current_package": "new"}],
                "checked": 3,
            },
            "hardware": {
                "power_mode": {"daemon_profile": "balanced", "services_agree": True},
                "ambient_sensor": {"available": True},
                "video": {"vaapi_driver_present": True},
                "camera": {"raw_available": True, "denoised_available": True},
            },
            "sleep": {
                "deep_selected": True,
                "recent_sleeps": [{"duration_seconds": 1.0, "mode": "deep", "boot": "-1"}],
            },
        }
        buckets = doctor.summarize_buckets(sample)
        self.assertTrue(any("hyprpolkitagent stale" in x for x in buckets["failed"]))
        self.assertTrue(any("hide_cursor is true" in x for x in buckets["failed"]))
        self.assertTrue(any("pam_aurora_touchid missing" in x for x in buckets["failed"]))
        self.assertTrue(any("XWayland" in x for x in buckets["failed"]))
        self.assertTrue(any("stale-process:aurora-launchpad" in x for x in buckets["failed"]))
        self.assertTrue(any("broken.service" in x for x in buckets["failed"]))
        self.assertTrue(any("no fingerprints enrolled" in x for x in buckets["untested"]))
        self.assertTrue(any("external-display" in x for x in buckets["untested"]))
        self.assertTrue(any("extended lid sleep" in x for x in buckets["untested"]))
        self.assertTrue(any("power-mode:balanced" in x for x in buckets["active"]))
        self.assertTrue(any("touchid:sensor" in x for x in buckets["available"]))


if __name__ == "__main__":
    unittest.main()
