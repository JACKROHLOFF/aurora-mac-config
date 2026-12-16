"""Unit tests for core, generate, and desktop fixes (runs offline without GTK)."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurora import core, desktop, generate


class CoreTests(unittest.TestCase):
    def test_clean_env_strips_wrapper_pollution(self):
        dirty = {
            "LD_PRELOAD": "/nix/store/abc-gtk4-layer-shell/lib/libgtk4-layer-shell.so",
            "GI_TYPELIB_PATH": "/nix/store/abc-gtk4/lib/girepository-1.0",
            "PYTHONPATH": "/nix/store/old-aurora-apps-0.3.0/lib/python3.14/site-packages",
            "GDK_PIXBUF_MODULE_FILE": "/nix/store/x-librsvg/loaders.cache",
            "GIO_EXTRA_MODULES": "/nix/store/x-glib/lib/gio/modules",
            "PATH": ":".join([
                "/home/jrohloff/.local/bin",
                "/nix/store/lq2-python3-3.14.8/bin",
                "/nix/store/3p0-aurora-apps-0.3.0/bin",
                "/nix/store/hkj-gobject-introspection-wrapped-1.86.0-dev/bin",
                "/nix/store/rz3-glib-2.88.3-dev/bin",
                "/nix/store/qh3-gettext-1.0/bin",
                "/run/wrappers/bin",
                "/run/current-system/sw/bin",
            ]),
            "XDG_DATA_DIRS": ":".join([
                "/nix/store/3p0-aurora-apps-0.3.0/share",
                "/nix/store/ax7-nwg-dock-hyprland-0.4.11/share",
                "/nix/store/jma-gtk4-4.22.4/share/gsettings-schemas/gtk4-4.22.4",
                "/run/current-system/sw/share",
            ]),
            "WAYLAND_DISPLAY": "wayland-1",
        }
        cleaned = core.clean_env(dirty)
        for dropped in ("LD_PRELOAD", "GI_TYPELIB_PATH", "PYTHONPATH", "GDK_PIXBUF_MODULE_FILE", "GIO_EXTRA_MODULES"):
            self.assertNotIn(dropped, cleaned)
        self.assertEqual(cleaned["PATH"], "/home/jrohloff/.local/bin:/run/wrappers/bin:/run/current-system/sw/bin")
        self.assertEqual(cleaned["XDG_DATA_DIRS"], "/run/current-system/sw/share")
        self.assertEqual(cleaned["WAYLAND_DISPLAY"], "wayland-1")

    def test_theme_tolerates_malformed_hex(self):
        s = core.defaults()["settings"]
        s["appearance"]["accent"] = "not-a-color"
        s["appearance"]["colors"]["titleBar"] = "#12"
        t = core.theme(s)
        self.assertEqual(t["colors"]["accent"], "7aa2f7")
        self.assertEqual(t["colors"]["titleBar"], t["colors"]["mantle"])

    def test_wpctl_nodes_filters_internal_speaker_hold_sink(self):
        fake_status = """Audio
 ├─ Sinks:
 │      40. MacBook Pro J616 speaker protection hold (no device) [vol: 1.00]
 │      42. USB-C Headphones [vol: 0.70]
 ├─ Sources:
 │      41. Microphone Array (raw channels) [vol: 1.00]
 ├─ Filters:
 │    - filter-chain-1
 │      50. aurora.focus [Audio/Sink]
 │    - filter-chain-2
 │  *   54. sgv2.voicing.j616 [Audio/Sink]

Video
"""
        inspect_map = {
            "42": 'media.class = "Audio/Sink"\nnode.name = "alsa_output.usb"\n',
            "50": 'node.description = "Focus Stereo"\n',
            "54": 'node.description = "MacBook Pro J616 speakers"\n',
        }

        def fake_run(cmd, timeout=8):
            if cmd[:2] == ["wpctl", "status"]:
                return fake_status
            if cmd[:2] == ["wpctl", "inspect"]:
                return inspect_map.get(cmd[2], "")
            return ""

        with patch.object(core, "run", side_effect=fake_run):
            sinks = core.wpctl_nodes("Sinks")
        self.assertEqual(
            sinks,
            [
                ("42", "USB-C Headphones", False),
                ("50", "Focus Stereo", False),
                ("54", "MacBook Pro J616 speakers", True),
            ],
        )

    def test_classify_fprint_errors(self):
        self.assertEqual(core.classify_fprint_error("", -15, cancelled=True)[0], "cancelled")
        self.assertEqual(
            core.classify_fprint_error("Authorization requires authentication but no agent is available.", 2)[0],
            "no-agent",
        )
        self.assertEqual(
            core.classify_fprint_error("GDBus.Error:net.reactivated.Fprint.Error.AlreadyInUse: Device was already claimed", 1)[0],
            "busy",
        )
        self.assertEqual(
            core.classify_fprint_error("net.reactivated.Fprint.Error.NoSuchDevice", 1)[0],
            "unavailable",
        )
        self.assertEqual(core.classify_fprint_error("Enroll result: enroll-duplicate", 1)[0], "duplicate")
        self.assertEqual(core.classify_fprint_error("Enroll result: enroll-data-full", 1)[0], "full")
        self.assertEqual(core.classify_fprint_error("Authorization denied", 1)[0], "denied")


class GenerateTests(unittest.TestCase):
    def test_gnome_accent_maps_poppy_orange_to_orange(self):
        for hexv, want in (
            ("fab387", "orange"),
            ("ff9050", "orange"),  # custom orange
            ("7aa2f7", "blue"),
            ("f38ba8", "red"),
            ("f5c2e7", "pink"),
            ("f9e2af", "yellow"),
            ("a6e3a1", "green"),
            ("94e2d5", "teal"),
            ("cba6f7", "purple"),
            ("9399b2", "slate"),
        ):
            self.assertEqual(generate.nearest_gnome_accent(hexv), want, hexv)

    def test_lock_screen_shows_cursor_and_gates_fingerprint(self):
        s = core.defaults()["settings"]
        t = core.theme(s)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            with patch.object(core, "STATE", state), patch.object(core, "enrolled_fingerprints", return_value=False):
                generate.lock_screen(s, t)
                conf = (state / "hyprlock.conf").read_text()
            self.assertIn("hide_cursor = false", conf)
            self.assertIn("fingerprint {\n        enabled = false", conf)

            with patch.object(core, "STATE", state), patch.object(core, "enrolled_fingerprints", return_value=True):
                generate.lock_screen(s, t)
                conf = (state / "hyprlock.conf").read_text()
            self.assertIn("hide_cursor = false", conf)
            self.assertIn("fingerprint {\n        enabled = true", conf)


class ServiceTests(unittest.TestCase):
    def test_desktop_starts_only_enabled_units(self):
        s = core.defaults()["settings"]
        s["dock"]["enabled"] = False
        s["lock"]["enabled"] = False
        with patch.object(desktop, "_migrate"), patch.object(subprocess, "run") as run:
            desktop._manage(["idle", "dock", "icons"], s, "restart")
            calls = [call.args[0] for call in run.call_args_list]
            self.assertEqual(calls, [
                ["systemctl", "--user", "stop", "poppyos-idle.service", "poppyos-dock.service"],
                ["systemctl", "--user", "restart", "poppyos-icons.service"],
            ])
        with self.assertRaises(SystemExit):
            desktop._unit("arbitrary")

    def test_lock_command_is_current_system(self):
        command = desktop._command("idle", core.defaults()["settings"])
        self.assertIn("/run/current-system/sw/bin/aurora-desktop lock", command)


class LockReadinessTests(unittest.TestCase):
    def test_lock_waits_for_compositor_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)

            class FakeProc:
                pid = 4242

                def __init__(self, log_file):
                    self.calls = 0
                    self.log_file = log_file

                def poll(self):
                    self.calls += 1
                    if self.calls == 2:
                        self.log_file.write_text("DEBUG ]: Locking session\nDEBUG ]: onLockLocked called\n")
                    return None

            def fake_popen(cmd, stdout=None, stderr=None, **kwargs):
                return FakeProc(state / "lock.log")

            def fake_run(cmd, **kwargs):
                return subprocess.CompletedProcess(cmd, 1, "", "")  # pidof -> not running

            with (
                patch.object(core, "STATE", state),
                patch.object(core, "enrolled_fingerprints", return_value=False),
                patch.object(core, "session_locked", return_value=True),
                patch.object(desktop.subprocess, "run", side_effect=fake_run),
                patch.object(desktop.subprocess, "Popen", side_effect=fake_popen),
            ):
                desktop.lock(timeout=1.0)
            self.assertTrue((state / "hyprlock.conf").exists())

    def test_lock_falls_back_to_swaylock_on_early_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)

            class CrashingProc:
                pid = 9999
                returncode = 1

                def poll(self):
                    return 1

            swaylock_called = []

            def fake_run(cmd, **kwargs):
                if cmd[:1] == ["swaylock"]:
                    swaylock_called.append(cmd)
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                if cmd == ["pidof", "swaylock"] and swaylock_called:
                    return subprocess.CompletedProcess(cmd, 0, "123\n", "")
                return subprocess.CompletedProcess(cmd, 1, "", "")

            with (
                patch.object(core, "STATE", state),
                patch.object(core, "enrolled_fingerprints", return_value=False),
                patch.object(core, "session_locked", return_value=True),
                patch.object(desktop.subprocess, "run", side_effect=fake_run),
                patch.object(desktop.subprocess, "Popen", return_value=CrashingProc()),
            ):
                desktop.lock(timeout=0.2)
            self.assertEqual(len(swaylock_called), 1)

    def test_lock_raises_when_both_lockers_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)

            def fake_run(cmd, **kwargs):
                return subprocess.CompletedProcess(cmd, 1, "", "boom")

            with (
                patch.object(core, "STATE", state),
                patch.object(core, "enrolled_fingerprints", return_value=False),
                patch.object(core, "session_locked", return_value=True),
                patch.object(desktop.subprocess, "run", side_effect=fake_run),
                patch.object(desktop.subprocess, "Popen", side_effect=FileNotFoundError("no hyprlock")),
            ):
                with self.assertRaises(SystemExit):
                    desktop.lock(timeout=0.2)

    def test_pid_does_not_prove_lock(self):
        with tempfile.TemporaryDirectory() as tmp, (
            patch.object(core, "STATE", Path(tmp))
        ), patch.object(core, "session_locked", return_value=False), patch.object(
                desktop.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            with self.assertRaises(SystemExit):
                desktop.lock(timeout=0.01)

    def test_sleep_requires_confirmed_lock(self):
        with patch.object(desktop, "lock"), patch.object(desktop.subprocess, "run") as run:
            for state in (None, False):
                with patch.object(core, "session_locked", return_value=state), self.assertRaises(SystemExit):
                    desktop.power("sleep")
            run.assert_not_called()
            with patch.object(core, "session_locked", return_value=True):
                desktop.power("sleep")
            run.assert_called_once_with(["systemctl", "suspend"], check=True)

    def test_rotated_monitor_dimensions(self):
        monitors = [{"id": 1, "x": 0, "y": 0, "width": 3840, "height": 2160, "scale": 2, "transform": 1, "reserved": [0, 37, 0, 0]}]
        with patch.object(core, "hyprctl_json", return_value=monitors):
            x, y, w, h, res = desktop._screen({"monitor": 1})
        self.assertEqual((x, y, w, h, res), (0, 0, 1080, 1920, [0, 37, 0, 0]))


if __name__ == "__main__":
    unittest.main()
