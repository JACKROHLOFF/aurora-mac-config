"""Run from aurora-mac-config with PYTHONPATH=nixos/aurora-apps python3 -m unittest discover -s tests."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from aurora import core, desktop, generate, motion

ROOT = Path(__file__).resolve().parents[1]
SPRINGS = core.defaults()["theme"]["motion"]["springs"]


class Physics(unittest.TestCase):
    def test_frame_rate_and_lost_frames(self):
        for name, (omega, ratio) in SPRINGS.items():
            for hz in (30, 60, 90, 120, 144):
                with self.subTest(name=name, hz=hz):
                    state = (0, 0)
                    for i in range(hz):
                        state = motion.advance(*state, 1, 1 / hz, omega, ratio)
                        exact = motion.advance(0, 0, 1, (i + 1) / hz, omega, ratio)
                        self.assertAlmostEqual(state[0], exact[0], places=10)
                        self.assertAlmostEqual(state[1], exact[1], places=10)
                        self.assertLessEqual(state[0], 1 if ratio == 1 else 1.008)
                    self.assertAlmostEqual(state[0], 1, places=6)

    def test_irregular_frames_including_a_long_stall(self):
        for omega, ratio in SPRINGS.values():
            elapsed = (0.007, 0.016, 0.102, 0.005, 0.009)
            state = (0.35, -1.4)
            for dt in elapsed:
                state = motion.advance(*state, 1, dt, omega, ratio)
            exact = motion.advance(0.35, -1.4, 1, sum(elapsed), omega, ratio)
            self.assertAlmostEqual(state[0], exact[0])
            self.assertAlmostEqual(state[1], exact[1])

    def test_preset_time_scales_preserve_distance(self):
        for profile in SPRINGS.values():
            for speed in ("slow", "normal", "fast"):
                scale = motion.scale({"motion": {"speed": speed}})
                omega, ratio = profile
                value, v = motion.advance(0, 0, 1, 0.09, omega, ratio)
                actual, vel = motion.advance(0, 0, 1, 0.09 * scale, omega / scale, ratio)
                self.assertAlmostEqual(actual, value)
                self.assertAlmostEqual(vel * scale, v)

    def test_retarget_during_open_and_close(self):
        widget, update, done = Mock(), Mock(), Mock()
        clock = widget.get_frame_clock.return_value
        clock.get_frame_time.return_value = 0
        settings = core.defaults()["settings"]
        anim = motion.Spring(widget, update, done)
        anim.move(1, SPRINGS["appear"], settings)
        for t, target in ((60_000, 0), (90_000, 1)):
            clock.get_frame_time.return_value = t
            self.assertTrue(anim._frame(widget, clock))
            before = (anim.value, anim.velocity, motion.opacity(anim.value))
            anim.move(target, SPRINGS["appear" if target else "dismiss"], settings)
            self.assertEqual(before, (anim.value, anim.velocity, motion.opacity(anim.value)))
            self.assertNotEqual(anim.velocity, 0)
        widget.add_tick_callback.assert_called_once()
        clock.get_frame_time.return_value = 800_000
        self.assertFalse(anim._frame(widget, clock))
        self.assertEqual((anim.value, anim.velocity, anim.tick), (1, 0, None))
        done.assert_called_once()

    def test_disable_mid_animation(self):
        widget = Mock()
        anim = motion.Spring(widget, Mock(), Mock())
        settings = core.defaults()["settings"]
        anim.move(1, SPRINGS["banner"], settings)
        settings["motion"]["enabled"] = False
        anim.move(0, SPRINGS["dismiss"], settings)
        self.assertEqual(anim.value, 0)
        self.assertIsNone(anim.tick)
        widget.remove_tick_callback.assert_called_once()
        anim.done.assert_called_once()
        self.assertEqual(core.theme(settings)["motion"]["fast"], "0ms")


class Desktop(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.settings = core.defaults()["settings"]
        self.w = {"class": "foot", "pid": 731, "address": "0xabc", "monitor": 1, "mapped": True,
                  "at": [91, 140], "size": [700, 530], "floating": True, "fullscreen": 0,
                  "workspace": {"name": "1", "id": 1}}
        self.m = {"id": 1, "x": 0, "y": 0, "width": 3456, "height": 2234, "scale": 2,
                  "reserved": [0, 37, 0, 68], "transform": 0}
        self.ipc_original = core.hypr_eval
        self.ipc = Mock(return_value=True)
        data = {"activewindow": self.w, "clients": [self.w], "monitors": [self.m], "activeworkspace": {"id": 2}}
        for mock in (patch.multiple(core, HOME=self.home, STATE=self.home, load=lambda: self.settings,
                                    hyprctl_json=data.get, hypr_eval=self.ipc),
                     patch.object(desktop, "ZOOMED", self.home / "zoomed.json")):
            mock.start()
            self.addCleanup(mock.stop)

    def place(self, action):
        desktop.window(action)
        code = self.ipc.call_args.args[0]
        size, at = re.findall(r"x = (-?\d+), y = (-?\d+)", code)
        self.w.update(at=list(map(int, at)), size=list(map(int, size)))
        return [*self.w["at"], *self.w["size"]]

    def test_snap_switch_zoom_restore(self):
        self.assertEqual(self.place("left"), [9, 74, 850, 966])
        self.assertEqual(self.place("right"), [869, 74, 850, 966])
        self.assertEqual(self.place("zoom"), [9, 74, 1710, 966])
        self.assertEqual(self.place("zoom"), [91, 140, 700, 530])
        self.assertEqual(desktop._zoomed(), {})

    def test_vertical_tiles_leave_room_for_both_bars(self):
        top = self.place("top")
        bottom = self.place("bottom")
        self.assertEqual(bottom[1] - top[1] - top[3], 38)
        self.assertEqual(bottom[1] + bottom[3], 1040)
        self.assertEqual(self.place("bottom"), [91, 140, 700, 530])

    def test_odd_dimensions_and_no_gaps(self):
        a = [19, 1, 101, 97]
        left = desktop._half(a, "left", 2)
        right = desktop._half(a, "right", 2)
        self.assertEqual(left[2] + right[2] + 2, 101)
        self.assertEqual(right[0] + right[2], 120)

    def test_resized_window_becomes_next_restore_point(self):
        self.place("zoom")
        self.w.update(at=[100, 110], size=[800, 611])
        self.place("left")
        self.assertEqual(self.place("left"), [100, 110, 800, 611])
        self.assertEqual(self.place("center"), [464, 251, 800, 611])

    def test_restore_on_smaller_rotated_output(self):
        self.place("zoom")
        self.m.update(x=-600, width=1600, height=1200, transform=1, reserved=[60, 37, 0, 0])
        self.assertEqual(core.logical_size(self.m), (600, 800))
        self.assertEqual(self.place("zoom"), [-531, 140, 522, 530])

    def test_address_reuse_does_not_inherit_zoom(self):
        self.place("zoom")
        self.w.update(pid=742, at=[100, 120], size=[751, 540])
        self.assertEqual(self.place("zoom"), [9, 74, 1710, 966])
        self.assertEqual(self.place("zoom"), [100, 120, 751, 540])

    def test_restore_only_minimized_targets(self):
        desktop.window("restore")
        self.ipc.assert_not_called()
        self.w["workspace"]["name"] = "special:minimized"
        desktop.window("restore")
        self.assertIn("workspace = 2", self.ipc.call_args.args[0])
        self.assertIn("hl.get_active_special_workspace()", self.ipc.call_args.args[0])

    def test_failure_does_not_save_a_fictitious_zoom(self):
        self.ipc.return_value = False
        desktop.window("zoom")
        self.assertEqual(desktop._zoomed(), {})

    def test_force_quit_rechecks_identity(self):
        core.force_kill_app([self.w, dict(self.w, pid=1, address="0x111")])
        code = self.ipc.call_args.args[0]
        self.assertIn("w.pid == 731", code)
        self.assertNotIn("0x111", code)

    def test_power_denial_is_visible(self):
        with patch.object(core, "ok", return_value=subprocess.CompletedProcess([], 1, "", "Denied")) as run:
            self.assertFalse(core.execute_power("shutdown"))
            commands = [call.args[0] for call in run.call_args_list]
            self.assertIn("PowerOff", commands[0])
            self.assertEqual(commands[1], ["systemctl", "poweroff"])
            self.assertEqual(commands[-1][-1], "Denied")

    def test_panel_reports_negotiated_mode(self):
        self.m.update(name="eDP-1", refreshRate=59.94)
        self.assertEqual(core.panel_mode([self.m]), "3456 × 2234 at 59.94 Hz · 2× scale · 1728 × 1117 workspace")
        self.assertNotIn("120", core.panel_mode([]))

    def test_generate_compositor_has_no_app_side_effects(self):
        with patch.object(generate, "gtk_accent") as gtk, patch.object(generate, "chrome_title_bar") as chrome:
            generate.generate(["compositor"])
            gtk.assert_not_called()
            chrome.assert_not_called()
            self.assertEqual(list(self.home.iterdir()), [self.home / "settings.lua"])

    def test_no_duplicate_dispatch_on_timeout(self):
        with patch.object(core, "_hypr_socket_path", return_value="/test"), patch.object(
                core, "hypr_request", return_value=None) as request, patch.object(core, "ok") as command:
            self.assertFalse(self.ipc_original("toggle"))
            request.assert_called_once()
            command.assert_not_called()

    def test_bar_names_and_actions(self):
        self.settings["controlCenter"]["enabled"] = False
        self.settings["motion"]["enabled"] = False
        generate.bar(self.settings, core.theme(self.settings))
        bar = json.loads((self.home / "waybar/config.json").read_text())
        self.assertEqual(bar["custom/logo"]["on-click"], "aurora-controlcenter --menu")
        self.assertIn("--app-menu", bar["hyprland/window"]["on-click"])
        for cls, name in list(core.FRIENDLY_APP_NAMES.items()) + [("", "Desktop"), ("com.example.App", "App")]:
            value = cls
            for pattern, replacement in sorted(bar["hyprland/window"]["rewrite"].items()):
                value = re.sub(pattern, replacement.replace("$1", r"\1"), value, flags=re.I)
            self.assertEqual(value, name)
        css = (self.home / "waybar/style.css").read_text()
        self.assertNotRegex(css, r"\b[1-9]\d*ms\b")

    @unittest.skipUnless(shutil.which("lua"), "Lua interpreter unavailable")
    def test_compositor_interactions(self):
        for style, speed in (("overlapping", "normal"), ("tiled", "slow"), ("overlapping", "fast")):
            self.settings["windows"]["style"] = style
            self.settings["motion"]["speed"] = speed
            self.settings["appearance"]["wallpaper"] = 'California “Poppies” 🌼'
            self.settings["appearance"]["colors"].update(outlineTurning=True, outlineEnd="94e2d5")
            self.settings["motion"]["enabled"] = speed != "fast"
            generate.hyprland(self.settings, core.theme(self.settings))
            subprocess.run(["lua", str(ROOT / "tests/shortcuts.lua"), str(ROOT / "nixos/hyprland.lua"),
                            str(self.home / "settings.lua")], check=True,
                           env={**os.environ, "HOME": str(self.home), "XDG_STATE_HOME": str(self.home)})
