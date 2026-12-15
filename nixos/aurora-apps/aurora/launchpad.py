"""App Library: every app in a card that grows out of the Dock's first button.

⌘ Space or the Dock's App Library button opens it; type to search, Enter
opens the first match, Esc (or a click outside) closes it. It stays running
in the background so it opens instantly the next time.
"""

import sys

from . import ui  # noqa: F401  (must come before Gtk: it sets up layer-shell)
from . import core, popup, retina  # noqa: E402

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "dev.aurora.Launchpad"

COLUMNS = 5
ROWS = 4
ICON = 56
TILE = 96  # each tile's width; the card is COLUMNS tiles wide

# Tools you rarely open yourself go in one folder, as on macOS.
UTILITIES = [
    "foot.desktop",
    "nixos-manual.desktop",
    "htop.desktop",
    "btop.desktop",
]
# Helpers that aren't apps you'd open yourself.
HIDDEN = {
    "footclient.desktop", "foot-server.desktop", "nm-applet.desktop",
    "org.freedesktop.Xwayland.desktop", "xdg-desktop-portal-gtk.desktop",
    "dev.aurora.Launchpad.desktop", "dev.aurora.ControlCenter.desktop",
    "fuzzel.desktop", "com.google.Chrome.desktop",
}


def css(t):
    sp = t["space"]
    inner = t["radius"] - sp["xs"]
    return f"""
.library entry.search {{
  min-height: {t['control']}px; border-radius: {inner}px; padding: 0 {sp['sm']}px;
  background: alpha(@text, 0.08); color: @text; margin: {sp['sm']}px {sp['sm']}px {sp['xs']}px;
}}
.library .tile {{
  background: none; border-radius: {inner}px; padding: {sp['sm']}px {sp['xs']}px;
  transition: background {t['motion']['fast']} ease-out;
}}
.library .tile:hover, .library .tile:focus-visible {{ background: alpha(@text, 0.1); }}
.library flowboxchild {{ background: none; padding: 0; }}
.library .tile label {{ color: @text; font-size: {t['fontSize'] - 1}px; }}
.library .folder-icon {{ background: alpha(@text, 0.12); border-radius: {inner}px; padding: {sp['xs']}px; }}
.library .folder-bar {{ margin: {sp['sm']}px {sp['sm']}px 0; }}
.library .folder-bar button {{ min-height: {t['control']}px; min-width: {t['control']}px; border-radius: {inner}px; }}
"""


class Library(Gtk.Box):
    def __init__(self, on_done):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["library"])
        self.on_done = on_done
        self.hidden = set(HIDDEN)
        self.flat = False

        self.search = Gtk.SearchEntry(placeholder_text="Search apps", css_classes=["search"])
        self.search.connect("search-changed", self._filter)
        self.search.connect("activate", self._open_first)
        self.append(self.search)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, transition_duration=200,
                               vhomogeneous=True, hhomogeneous=True)
        self.grid = self._flowbox()
        self.grid.set_filter_func(self._visible)
        self.stack.add_named(self._scrolled(self.grid), "apps")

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

    # -- building --------------------------------------------------------

    def _flowbox(self):
        return Gtk.FlowBox(
            homogeneous=True, max_children_per_line=COLUMNS, min_children_per_line=COLUMNS,
            selection_mode=Gtk.SelectionMode.NONE, row_spacing=2, column_spacing=2,
            valign=Gtk.Align.START, margin_start=4, margin_end=4, margin_bottom=4,
        )

    def _scrolled(self, child):
        # As tall as its apps, up to ROWS rows; then it scrolls.
        return Gtk.ScrolledWindow(child=child, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                  max_content_height=(ICON + 52) * ROWS,
                                  propagate_natural_width=True, propagate_natural_height=True)

    def _tile(self, label, icon_widget, on_click):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, width_request=TILE - 8)
        box.append(icon_widget)
        box.append(Gtk.Label(label=label, ellipsize=3, max_width_chars=11, justify=Gtk.Justification.CENTER))
        button = Gtk.Button(child=box, css_classes=["tile"], has_frame=False)
        button.connect("clicked", on_click)
        return button

    def _icon(self, info, size=ICON):
        icon = info.get_icon() or Gio.ThemedIcon.new("application-x-executable")
        return Gtk.Image(gicon=icon, pixel_size=size)

    def load(self, flat=False):
        self.flat = flat
        self.hidden = HIDDEN | set(core.load()["launchpad"]["hiddenApps"])
        for fb in (self.grid, self.folder):
            fb.remove_all()
        apps = [a for a in Gio.AppInfo.get_all() if a.should_show() and a.get_id() not in self.hidden]
        apps.sort(key=lambda a: a.get_display_name().lower())
        utilities = [a for a in apps if a.get_id() in UTILITIES]
        ids = {a.get_id() for a in utilities}

        for a in apps:
            tile = self._tile(a.get_display_name(), self._icon(a), lambda _b, a=a: self._launch(a))
            tile.app = a
            (self.folder if a.get_id() in ids and not flat else self.grid).append(tile)

        if utilities and not flat:
            mini = Gtk.Grid(row_spacing=2, column_spacing=2, halign=Gtk.Align.CENTER,
                            css_classes=["folder-icon"], width_request=ICON, height_request=ICON)
            for i, a in enumerate(utilities[:4]):
                mini.attach(self._icon(a, ICON // 2 - 6), i % 2, i // 2, 1, 1)
            folder = self._tile("Utilities", mini, lambda _b: self.stack.set_visible_child_name("folder"))
            folder.app = None
            self.grid.append(folder)

    def reset(self):
        self.search.set_text("")
        self.stack.set_visible_child_name("apps")
        self.load()
        self.search.grab_focus()

    # -- behaviour ---------------------------------------------------------

    def _visible(self, child):
        query = self.search.get_text().strip().lower()
        app = child.get_child().app
        if not query:
            return True
        if app is None:
            return False  # while searching, the folder's apps show on their own
        keywords = getattr(app, "get_keywords", lambda: [])() or []
        text = " ".join([app.get_display_name(), app.get_description() or "", *keywords])
        return query in text.lower()

    def _filter(self, *_):
        searching = bool(self.search.get_text().strip())
        if searching != self.flat:
            self.load(flat=searching)  # while searching, utilities sit in the main grid too
        if searching:
            self.stack.set_visible_child_name("apps")
        self.grid.invalidate_filter()

    def _open_first(self, *_):
        child = self.grid.get_first_child()
        while child is not None:
            if child.get_child_visible() and child.get_child().app is not None:
                self._launch(child.get_child().app)
                return
            child = child.get_next_sibling()

    def _launch(self, app):
        ctx = Gdk.Display.get_default().get_app_launch_context()
        try:
            retina.native_entry(app).launch([], ctx)
        except GLib.Error as e:
            print(f"app library: couldn't open {app.get_display_name()}: {e.message}", file=sys.stderr)
        self.on_done()

    def key(self, keyval):
        """Esc steps back: folder → apps, search → cleared, then closes."""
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

    def do_startup(self):
        Adw.Application.do_startup(self)
        ui.start_app("panels")
        ui.install_css(css(core.on(core.theme(), "panels")))
        self.hold()  # stay running so the next open is instant

    def do_activate(self):
        if self.popup is None:
            self.library = Library(on_done=lambda: self.popup.dismiss())
            self.popup = popup.Popup(self, self.library, width=COLUMNS * TILE + 16)
            keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
            keys.connect("key-pressed", lambda _c, kv, _k, _s: self.library.key(kv))
            self.popup.add_controller(keys)
        if self.popup.get_visible() and not self.popup.closing:
            self.popup.dismiss()  # ⌘ Space again closes it
            return
        self.library.reset()
        anchor, origin = popup.dock_launcher()
        self.popup.show_at(anchor, origin)


def main():
    sys.exit(LibraryApp().run(sys.argv))
