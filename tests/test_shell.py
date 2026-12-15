"""Exercise shell construction and input sequencing without display or system side effects."""
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

from aurora import core


class Widget:
    """Minimal stand-in for GTK widgets. No drawing or native API validation."""

    def __init__(self, **kwargs):
        self.visible = False
        self.children = []
        self.classes = set(kwargs.get("css_classes", ()))

    def do_startup(self):
        pass

    def __getattr__(self, key):
        return Mock()

    def append(self, child):
        self.children.append(child)

    def remove(self, child):
        self.children.remove(child)

    def get_first_child(self):
        return self.children[0] if self.children else None

    def get_visible(self):
        return self.visible

    def set_visible(self, state):
        self.visible = state

    def present(self):
        self.visible = True

    def has_css_class(self, name):
        return name in self.classes

    def add_css_class(self, name):
        self.classes.add(name)

    def remove_css_class(self, name):
        self.classes.discard(name)


gi = MagicMock()
repo = gi.repository
repo.Adw.Application = repo.Gtk.Widget = repo.Gtk.ApplicationWindow = Widget
repo.Gtk.Box = repo.Gtk.Button = Widget
with patch.dict(sys.modules, {"gi": gi, "gi.repository": repo}):
    from aurora import controlcenter as cc, launchpad


class Shell(unittest.TestCase):
    def setUp(self):
        self.settings = core.defaults()["settings"]
        self.settings["motion"]["enabled"] = False
        self.spawn = Mock()
        for item in (patch.object(core, "load", lambda: self.settings),
                     patch.object(core, "hyprctl_json", return_value=None),
                     patch.object(cc, "spawn", self.spawn),
                     patch.object(cc.notifications.Center, "_changed"),
                     patch.object(cc.popup, "focused_monitor", return_value=(None, 0, 0)),
                     patch.object(cc.ui, "app_image", return_value=Widget()),
                     patch.object(cc.ControlCenterApp, "_start_socket_server")):
            item.start()
            self.addCleanup(item.stop)
        self.app = cc.ControlCenterApp()
        self.app.do_startup()

    def test_complete_startup(self):
        self.assertEqual(set(self.app.popups),
                         {"cc", "--menu", "--app-menu", "--screenshot", "--power", "--force-quit",
                          "--wifi", "--bluetooth", "--sound"})
        self.app._start_socket_server.assert_called_once()
        self.app._handle_ipc({"op": "menu"})
        self.assertTrue(self.app.popups["--menu"].visible)
        self.app._handle_ipc({"op": "app_menu"})
        self.assertTrue(self.app.popups["--app-menu"].visible)
        self.assertFalse(self.app.popups["--menu"].visible)

    def test_power_dismiss_does_not_execute(self):
        self.app.open_power("shutdown")
        self.assertTrue(self.app.power_sheet.timer_id)
        self.app.popups["--power"].dismiss()
        self.assertEqual(self.app.power_sheet.timer_id, 0)
        self.spawn.assert_not_called()
        self.app.open_power("invalid")
        self.assertFalse(self.app.popups["--power"].visible)

    def test_power_confirm_runs_once(self):
        self.app.open_power("restart")
        self.app.power_sheet.confirm()
        self.app.power_sheet.confirm()
        self.spawn.assert_called_once_with(["aurora-desktop", "power", "restart", "--now"])

    def test_search_uses_existing_tiles_and_finds_utilities(self):
        terminal, browser = Mock(), Mock()
        terminal.get_id.return_value = "foot.desktop"
        terminal.get_display_name.return_value = "Terminal"
        browser.get_id.return_value = "browser.desktop"
        browser.get_display_name.return_value = "Browser"
        for app in (terminal, browser):
            app.get_description.return_value = ""
            app.get_keywords.return_value = []
        with patch.object(launchpad.Gio.AppInfo, "get_all", return_value=[terminal, browser]) as scan:
            library = launchpad.Library(Mock())
            library._launch = Mock()
            library.search.get_text.return_value = ""
            library.load()
            library.load()
            library._open_first()
            library._launch.assert_called_once_with(browser)
            library.search.get_text.return_value = "TERm"
            library._filter()
            library._open_first()
            library._launch.assert_called_with(terminal)
            library.search.get_text.return_value = "missing"
            library._filter()
            library._open_first()
            self.assertEqual(library._launch.call_count, 2)
            scan.assert_called_once()

    def test_slider_delivers_last_value_while_dragging(self):
        scale, changed = Mock(), Mock()
        with patch.object(cc.GLib, "timeout_add") as schedule:
            sync = cc.ui.bind_slider(scale, changed)
            on_input = scale.connect.call_args.args[1]
            for value in (15, 20, 70):
                scale.get_value.return_value = value
                on_input(scale)
            sync(30)
            scale.set_value.assert_not_called()
            schedule.assert_called_once()
            schedule.call_args.args[1]()
            changed.assert_called_once_with(70)
            sync(88)
            scale.set_value.assert_called_once_with(88)

    def test_popup_transform_matches_clickable_bounds(self):
        stage = self.app.popups["--menu"].stage
        stage.card.measure = Mock(side_effect=[(0, 251, 0, 0), (0, 329, 0, 0)] * 2)
        stage.anchor = (8, 45)
        stage.progress = 0.4
        stage.do_size_allocate(1728, 1117, -1)
        x, y, width, height = stage.rect
        self.assertAlmostEqual(width / height, 251 / 329)
        self.assertTrue(stage.inside_card(x + width - 1, y + height - 1))
        self.assertFalse(stage.inside_card(x + width + 1, y + height - 1))
        stage.origin = "center"
        stage.progress = 1
        stage.do_size_allocate(1728, 1117, -1)
        self.assertTrue(all(v == round(v) for v in stage.rect))

    def test_hud_repeat_and_late_messages(self):
        hud = self.app.hud
        hud.show_osd("volume", 81, ts=2)
        bar = hud.meter
        hud.show_osd("volume", 55, ts=3)
        self.assertIs(bar, hud.meter)
        hud.show_osd("volume", 90, ts=1)
        self.assertEqual(hud.meter.value, 0.55)
        hud.cmdq_release(7)
        hud.cmdq_press("foot", 7)
        self.assertEqual(hud.kind, "volume")
        hud.hide_switcher(3)
        items = [{"class": "foot", "address": str(i)} for i in range(14)]
        hud.show_switcher(items, "13", 2)
        self.assertEqual(hud.kind, "volume")
        hud.show_switcher(items, "13", 4)
        self.assertEqual(len(hud.tiles), 9)
        self.assertIn("selected", hud.tiles["13"].classes)
        old = hud.tiles["12"]
        hud.show_switcher(items, "12", 5)
        self.assertIs(old, hud.tiles["12"])
        self.assertIn("selected", old.classes)
        self.assertNotIn("selected", hud.tiles["13"].classes)
