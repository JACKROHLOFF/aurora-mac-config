"""App Library: every app in a card that unfolds from the Dock's first button.

⌘ Space or the Dock's App Library button opens it; type to search, arrow keys
or Enter open apps, Esc steps back and closes. Watch the installed app list
so a warm open or a search needs no desktop-file scan.
"""

import sys

from . import ui  # noqa: F401  (must come before Gtk: sets up layer-shell)
from . import core, motion, popup  # noqa: E402

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "dev.aurora.Launchpad"

COLUMNS = 5
ROWS = 4
ICON = 58
TILE = 98

UTILITIES = [
    "foot.desktop",
    "nixos-manual.desktop",
    "htop.desktop",
    "btop.desktop",
]
HIDDEN = {
    "footclient.desktop", "foot-server.desktop", "nm-applet.desktop",
    "org.freedesktop.Xwayland.desktop", "xdg-desktop-portal-gtk.desktop",
    "dev.aurora.Launchpad.desktop", "dev.aurora.ControlCenter.desktop",
    "fuzzel.desktop", "com.google.Chrome.desktop",
}


def css(t):
    sp = t["space"]
    inner = max(4, t["radius"] - sp["xs"])
    return f"""
.library entry.search {{
  min-height: {t['control'] + 4}px;
  border-radius: {inner}px;
  padding: 0 {sp['sm'] + 2}px;
  background: alpha(@text, 0.09);
  border: 1px solid rgba(255, 255, 255, 0.06);
  color: @text;
  margin: {sp['sm']}px {sp['sm']}px {sp['xs']}px;
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.16);
}}
.library entry.search:focus-within {{
  border-color: alpha(@accent, 0.75);
  box-shadow: 0 0 0 2px alpha(@accent, 0.22);
}}
.library .tile {{
  background: none;
  border-radius: {inner}px;
  padding: {sp['sm']}px {sp['xs']}px;
  transition: background-color {t['motion']['fast']} {t['motion']['curve']},
              transform {t['motion']['fast']} {t['motion']['curve']};
}}
.library .tile:hover, .library .tile:focus-visible {{
  background: alpha(@text, 0.11);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07);
}}
.library .tile:active {{
  background: alpha(@text, 0.18);
  transform: scale(0.97);
}}
.library flowboxchild {{ background: none; padding: 0; }}
.library .tile label {{
  color: @text;
  font-size: {t['fontSize'] - 1}px;
  font-weight: 500;
}}
.library .folder-icon {{
  background: alpha(@text, 0.11);
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: {inner + 2}px;
  padding: {sp['xs'] + 2}px;
}}
.library .folder-bar {{ margin: {sp['sm']}px {sp['sm']}px 0; }}
.library .folder-bar button {{
  min-height: {t['control']}px;
  min-width: {t['control']}px;
  border-radius: {inner}px;
}}
"""


class Library(Gtk.Box):
    def __init__(self, on_done):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["library"])
        self.on_done = on_done
        self.hidden = None
        self.dirty = True
        self.query = ""
        self.monitor = Gio.AppInfoMonitor.get()
        self.monitor.connect("changed", self._apps_changed)

        self.tiles = []
        self.search = Gtk.SearchEntry(placeholder_text="Search Applications", css_classes=["search"])
        self.search.connect("changed", self._filter)
        self.search.connect("activate", self._open_first)
        self.append(self.search)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT,
                               transition_duration=motion.duration(core.load(), 180), vhomogeneous=True, hhomogeneous=True)
        self.grid = self._flowbox()
        self.grid.set_filter_func(self._visible)
        self.scroll = self._scrolled(self.grid)
        self.stack.add_named(self.scroll, "apps")
        self.stack.add_named(Gtk.Label(label="No matching applications", css_classes=["dim"]), "empty")

        self.folder = self._flowbox()
        back = Gtk.Button(icon_name="go-previous-symbolic", has_frame=False, tooltip_text="Back")
        back.connect("clicked", lambda *_: self.stack.set_visible_child_name("apps"))
        bar = Gtk.Box(spacing=8, css_classes=["folder-bar"])
        bar.append(back)
        bar.append(Gtk.Label(label="Utilities", css_classes=["title"]))
        folder_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        folder_page.append(bar)
        folder_page.append(self._scrolled(self.folder))
        self.stack.add_named(folder_page, "folder")
        self.append(self.stack)

    def _flowbox(self):
        return Gtk.FlowBox(
            homogeneous=True, max_children_per_line=COLUMNS, min_children_per_line=COLUMNS,
            selection_mode=Gtk.SelectionMode.NONE, row_spacing=2, column_spacing=2,
            valign=Gtk.Align.START, margin_start=4, margin_end=4, margin_bottom=6,
        )

    def _scrolled(self, child):
        return Gtk.ScrolledWindow(child=child, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                  max_content_height=(ICON + 52) * ROWS,
                                  propagate_natural_width=True, propagate_natural_height=True)

    def _tile(self, label, icon_widget, on_click):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, width_request=TILE - 8)
        box.append(icon_widget)
        box.append(Gtk.Label(label=label, ellipsize=3, max_width_chars=12, justify=Gtk.Justification.CENTER))
        button = Gtk.Button(child=box, css_classes=["tile"], has_frame=False)
        button.connect("clicked", on_click)
        return button

    def _icon(self, info, size=ICON):
        icon = info.get_icon() or Gio.ThemedIcon.new("application-x-executable")
        return Gtk.Image(gicon=icon, pixel_size=size)

    def _apps_changed(self, *_):
        self.dirty = True
        if self.get_mapped():
            self.load()

    def load(self):
        hidden = HIDDEN | set(core.load()["launchpad"]["hiddenApps"])
        if not self.dirty and hidden == self.hidden:
            return
        self.dirty = False
        self.hidden = hidden
        apps = [a for a in Gio.AppInfo.get_all() if a.should_show() and a.get_id() not in hidden]
        for fb in (self.grid, self.folder):
            fb.remove_all()
        apps.sort(key=lambda a: a.get_display_name().casefold())
        utilities = []
        self.tiles = []

        def tile(app):
            button = self._tile(app.get_display_name(), self._icon(app), lambda _b: self._launch(app))
            button.app = app
            return button

        for a in apps:
            is_utility = a.get_id() in UTILITIES
            if is_utility:
                utilities.append(a)
                self.folder.append(tile(a))
            # Keep utilities in the grid's search index. Changing the query
            # only refilters existing tiles instead of rebuilding both pages.
            button = tile(a)
            button.utility = is_utility
            keywords = getattr(a, "get_keywords", lambda: [])() or []
            button.terms = " ".join([a.get_display_name(), a.get_description() or "", *keywords]).casefold()
            self.tiles.append(button)
            self.grid.append(button)

        if utilities:
            mini = Gtk.Grid(row_spacing=3, column_spacing=3, halign=Gtk.Align.CENTER,
                            css_classes=["folder-icon"], width_request=ICON, height_request=ICON)
            for i, a in enumerate(utilities[:4]):
                mini.attach(self._icon(a, ICON // 2 - 7), i % 2, i // 2, 1, 1)
            folder = self._tile("Utilities", mini, lambda _b: self.stack.set_visible_child_name("folder"))
            folder.app = None
            self.grid.append(folder)
        # Keep the search field still while the result count changes.
        count = len(apps) - len(utilities) + bool(utilities)
        rows = max(1, min(ROWS, (count + COLUMNS - 1) // COLUMNS))
        self.scroll.set_min_content_height(rows * (ICON + 52))
        self._filter()

    def reset(self):
        if self.search.get_text():
            self.search.set_text("")
        self.stack.set_transition_duration(motion.duration(core.load(), 180))
        self.stack.set_visible_child_name("apps")
        self.load()
        self.scroll.get_vadjustment().set_value(0)

    def _matches(self, tile):
        if tile.app is None:
            return not self.query
        return self.query in tile.terms if self.query else not tile.utility

    def _visible(self, child):
        return self._matches(child.get_child())

    def _filter(self, *_):
        self.query = self.search.get_text().strip().casefold()
        self.grid.invalidate_filter()
        self.scroll.get_vadjustment().set_value(0)
        empty = self.query and not any(self.query in t.terms for t in self.tiles)
        self.stack.set_visible_child_full("empty" if empty else "apps", Gtk.StackTransitionType.NONE)

    def _open_first(self, *_):
        if self.stack.get_visible_child_name() == "folder":
            first = self.folder.get_first_child()
            if first:
                self._launch(first.get_child().app)
            return
        for tile in self.tiles:
            if self._matches(tile):
                self._launch(tile.app)
                return

    def _launch(self, app):
        ctx = Gdk.Display.get_default().get_app_launch_context()
        try:
            app.launch([], ctx)
        except GLib.Error as e:
            print(f"app library: couldn't open {app.get_display_name()}: {e.message}", file=sys.stderr)
        self.on_done()

    def key(self, keyval):
        if keyval == Gdk.KEY_Down and (self.search.has_focus() or self.search.get_focus_child()):
            grid = self.folder if self.stack.get_visible_child_name() == "folder" else self.grid
            return grid.child_focus(Gtk.DirectionType.TAB_FORWARD)
        if keyval != Gdk.KEY_Escape:
            return False
        if self.stack.get_visible_child_name() == "folder":
            self.stack.set_visible_child_name("apps")
            return True
        if self.search.get_text():
            self.search.set_text("")
            return True
        return False


class LibraryApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.popup = None
        self.library = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.style_monitor = ui.start_app(css)
        self.hold()
        # Pre-warm widget tree at startup so the very first ⌘Space press is instant too.
        self.library = Library(on_done=lambda: self.popup and self.popup.dismiss())
        self.library.load()
        self.popup = popup.Popup(self, self.library, width=COLUMNS * TILE + 18,
                                 on_key=lambda key, _state: self.library.key(key))

    def do_activate(self):
        if self.popup.get_visible() and not self.popup.closing:
            self.popup.dismiss()
            return
        self.library.reset()
        anchor, origin = popup.dock_launcher()
        self.popup.show_at(anchor, origin)
        self.library.search.grab_focus()


def main():
    sys.exit(LibraryApp().run(sys.argv))
