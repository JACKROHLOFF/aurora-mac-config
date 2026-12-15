"""Launchpad: every app in a grid, with the system tools in one folder.

⌘ Space or the Dock's first button opens it; type to search, Enter opens the
first match, Esc (or a click on empty space) closes it. It stays running in
the background so it opens instantly the next time.
"""

import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import core  # noqa: E402

APP_ID = "dev.aurora.Launchpad"

# The tools that stand in for parts of Settings, plus Terminal, as on macOS.
UTILITIES = [
    "foot.desktop",
    "com.saivert.pwvucontrol.desktop",
    "nm-connection-editor.desktop",
    "blueman-manager.desktop",
    "blueman-adapters.desktop",
    "nwg-displays.desktop",
    "nixos-manual.desktop",
]
# Helpers that aren't apps you'd open yourself.
HIDDEN = {
    "footclient.desktop", "foot-server.desktop", "nm-applet.desktop",
    "org.freedesktop.Xwayland.desktop", "xdg-desktop-portal-gtk.desktop",
    "dev.aurora.Launchpad.desktop", "fuzzel.desktop", "com.google.Chrome.desktop",
}


def css(t):
    c, r = t["colors"], t["radius"]
    return core.gtk_colors(t) + f"""
window.launchpad {{ background: alpha(@crust, 0.62); }}
window.launchpad.solid {{ background: alpha(@crust, 0.94); }}
.launchpad entry.search {{
  min-height: 34px; border-radius: 99px; padding: 0 14px;
  background: alpha(@text, 0.1); color: @text; font-size: 14px;
}}
.launchpad .tile {{
  background: none; border-radius: {r + 4}px; padding: 12px 6px;
  transition: background 120ms ease-out;
}}
.launchpad .tile:hover, .launchpad flowboxchild:selected .tile {{ background: alpha(@text, 0.1); }}
.launchpad flowboxchild {{ background: none; padding: 0; }}
.launchpad .tile label {{ color: @text; font-size: 13px; }}
.launchpad .folder-icon {{
  background: alpha(@text, 0.14); border-radius: {r + 6}px; padding: 8px;
}}
.launchpad .folder-title {{ font-size: 26px; font-weight: 700; color: @text; }}
.launchpad .hint {{ color: alpha(@text, 0.5); font-size: 12px; }}
"""


class Launchpad(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Launchpad")
        self.app = app
        self.add_css_class("launchpad")
        settings = core.load()
        if not settings["appearance"]["blur"]:
            self.add_css_class("solid")
        self.hidden = HIDDEN | set(settings["launchpad"]["hiddenApps"])

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=180)

        # Main page: search on top, all apps below.
        self.search = Gtk.SearchEntry(placeholder_text="Search", width_request=320, halign=Gtk.Align.CENTER)
        self.search.add_css_class("search")
        self.search.connect("search-changed", self._filter)
        self.search.connect("activate", self._open_first)
        self.grid = self._flowbox()
        self.grid.set_filter_func(self._visible)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=28, margin_top=56)
        main.append(self.search)
        main.append(self._scrolled(self.grid))
        self.stack.add_named(main, "apps")

        # The System Utilities folder.
        self.folder = self._flowbox()
        title = Gtk.Label(label="System Utilities", css_classes=["folder-title"])
        hint = Gtk.Label(label="Esc to go back", css_classes=["hint"])
        folder_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, margin_top=72)
        folder_page.append(title)
        folder_page.append(self._scrolled(self.folder))
        folder_page.append(hint)
        self.stack.add_named(folder_page, "folder")

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.content.append(self.stack)
        self.set_content(self.content)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("released", self._clicked_background)
        self.content.add_controller(click)

        self._load_apps()
        self.fullscreen()

        # Content rises into place on a spring when Launchpad opens.
        target = Adw.CallbackAnimationTarget.new(self._animate)
        self.anim = Adw.SpringAnimation.new(self.content, 0.0, 1.0, Adw.SpringParams.new(0.82, 1.0, 320.0), target)

    # -- building --------------------------------------------------------

    def _flowbox(self):
        fb = Gtk.FlowBox(
            homogeneous=True, max_children_per_line=7, min_children_per_line=3,
            selection_mode=Gtk.SelectionMode.NONE, row_spacing=18, column_spacing=18,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.START,
        )
        return fb

    def _scrolled(self, child):
        return Gtk.ScrolledWindow(child=child, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                  margin_start=80, margin_end=80, margin_bottom=40)

    def _tile(self, label, icon_widget, on_click):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=128)
        box.append(icon_widget)
        box.append(Gtk.Label(label=label, ellipsize=3, max_width_chars=14, justify=Gtk.Justification.CENTER))
        button = Gtk.Button(child=box, css_classes=["tile"], has_frame=False)
        button.connect("clicked", on_click)
        return button

    def _icon(self, info, size=72):
        icon = info.get_icon() or Gio.ThemedIcon.new("application-x-executable")
        return Gtk.Image(gicon=icon, pixel_size=size)

    def _load_apps(self, flat=False):
        self.flat = flat
        for fb in (self.grid, self.folder):
            while (child := fb.get_first_child()) is not None:
                fb.remove(child)
        apps = [a for a in Gio.AppInfo.get_all() if a.should_show() and a.get_id() not in self.hidden]
        apps.sort(key=lambda a: a.get_display_name().lower())
        utilities = [a for a in apps if a.get_id() in UTILITIES]
        self.utility_ids = {a.get_id() for a in utilities}

        for a in apps:
            tile = self._tile(a.get_display_name(), self._icon(a), lambda _b, a=a: self._launch(a))
            tile.app = a
            target = self.folder if a.get_id() in self.utility_ids and not flat else self.grid
            target.append(tile)

        if utilities and not flat:
            mini = Gtk.Grid(row_spacing=4, column_spacing=4, halign=Gtk.Align.CENTER,
                            css_classes=["folder-icon"], width_request=72, height_request=72)
            for i, a in enumerate(utilities[:4]):
                mini.attach(self._icon(a, 26), i % 2, i // 2, 1, 1)
            folder = self._tile("System Utilities", mini, lambda _b: self._open_folder())
            folder.app = None
            self.grid.append(folder)

    # -- behaviour ---------------------------------------------------------

    def _visible(self, child):
        query = self.search.get_text().strip().lower()
        app = child.get_child().app
        if not query:
            return True
        if app is None:
            return False  # while searching, the folder's apps show on their own
        text = " ".join(filter(None, [app.get_display_name(), app.get_description() or "",
                                      " ".join(getattr(app, "get_keywords", lambda: [])() or [])]))
        return query in text.lower()

    def _filter(self, *_):
        searching = bool(self.search.get_text().strip())
        if searching != self.flat:
            self._load_apps(flat=searching)  # while searching, utilities sit in the main grid too
        self.grid.invalidate_filter()

    def _first_visible(self):
        for child in _children(self.grid):
            if child.get_child_visible() and child.get_child().app is not None:
                return child.get_child().app
        return None

    def _open_first(self, *_):
        app = self._first_visible()
        if app:
            self._launch(app)

    def _launch(self, app):
        ctx = Gdk.Display.get_default().get_app_launch_context()
        try:
            app.launch([], ctx)
        except GLib.Error as e:
            print(f"launchpad: couldn't open {app.get_display_name()}: {e.message}", file=sys.stderr)
        self.close_launchpad()

    def _open_folder(self):
        self.stack.set_visible_child_name("folder")

    def _key(self, _ctrl, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() == "folder":
                self.stack.set_visible_child_name("apps")
            elif self.search.get_text():
                self.search.set_text("")
            else:
                self.close_launchpad()
            return True
        return False

    def _clicked_background(self, gesture, _n, x, y):
        picked = self.content.pick(x, y, Gtk.PickFlags.DEFAULT)
        while picked is not None and picked is not self.content:
            if isinstance(picked, (Gtk.Button, Gtk.Entry, Gtk.SearchEntry, Gtk.Text)):
                return
            picked = picked.get_parent()
        if self.stack.get_visible_child_name() == "folder":
            self.stack.set_visible_child_name("apps")
        else:
            self.close_launchpad()

    def _animate(self, value):
        self.content.set_opacity(min(1.0, max(0.0, value)))
        self.content.set_margin_top(int((1.0 - value) * 40))

    def open_launchpad(self):
        self.search.set_text("")
        self.stack.set_visible_child_name("apps")
        self._load_apps()
        self.present()
        self.search.grab_focus()
        self.anim.reset()
        self.anim.play()

    def close_launchpad(self):
        self.set_visible(False)


def _children(flowbox):
    child = flowbox.get_first_child()
    while child is not None:
        yield child
        child = child.get_next_sibling()


class LaunchpadApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        provider = Gtk.CssProvider()
        provider.load_from_string(css(core.theme()))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.hold()  # stay running so the next open is instant

    def do_activate(self):
        if self.window is None:
            self.window = Launchpad(self)
            self.window.connect("close-request", lambda w: (w.close_launchpad(), True)[1])
        if self.window.get_visible():
            self.window.close_launchpad()  # ⌘ Space again closes it
        else:
            self.window.open_launchpad()


def main():
    sys.exit(LaunchpadApp().run(sys.argv))
