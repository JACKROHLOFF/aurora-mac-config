"""Shared GTK pieces for Aurora's own apps: the look, motion and threads.

Settings, App Library and Control Center all import this, so they share one
stylesheet (accent colour, spacing, window buttons, glass surfaces, Apple-like
typography) and one feel of motion.
"""

import os
from functools import lru_cache
import subprocess
import threading

# The wrapper preloads gtk4-layer-shell (it must load before Wayland does) for
# the popups. Apps we open from here shouldn't inherit that.
os.environ.pop("LD_PRELOAD", None)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import core  # noqa: E402

SPRINGS = core.defaults()["theme"]["motion"]["springs"]

# Fallback icon names when a window's class doesn't match its .desktop file name.
ICON_FALLBACKS = {
    "google-chrome": "google-chrome",
    "google-chrome-stable": "google-chrome",
    "firefox": "firefox",
    "org.gnome.nautilus": "org.gnome.Nautilus",
    "nautilus": "org.gnome.Nautilus",
    "foot": "foot",
    "footclient": "foot",
    "org.gnome.loupe": "org.gnome.Loupe",
    "loupe": "org.gnome.Loupe",
    "io.github.celluloid_player.celluloid": "io.github.celluloid_player.Celluloid",
    "celluloid": "io.github.celluloid_player.Celluloid",
    "org.gnome.texteditor": "org.gnome.TextEditor",
    "gnome-text-editor": "org.gnome.TextEditor",
    "com.anthropic.claude": "com.anthropic.Claude",
    "claude": "com.anthropic.Claude",
    "claude-desktop": "com.anthropic.Claude",
    "dev.aurora.settings": "dev.aurora.Settings",
    "dev.aurora.launchpad": "view-app-grid-symbolic",
}


def in_background(work, done):
    """Run work() on a thread, then done(result) back on the GTK thread."""
    def go():
        result = work()
        GLib.idle_add(lambda: (done(result), False)[1])
    threading.Thread(target=go, daemon=True).start()


def bind_slider(scale, on_change):
    """Coalesce rapid samples without delaying all feedback until release."""
    pending = None
    quiet = False

    def flush():
        nonlocal pending
        pending = None
        on_change(scale.get_value())
        return False

    def changed(_scale):
        nonlocal pending
        if not quiet and pending is None:
            pending = GLib.timeout_add(40, flush)

    def sync(value):
        nonlocal quiet
        if pending is None:
            quiet = True
            scale.set_value(value)
            quiet = False

    scale.connect("value-changed", changed)
    return sync


@lru_cache(maxsize=96)
def app_gicon(cls):
    """Best GIcon for a window class, matching installed .desktop entries."""
    raw = (cls or "").strip()
    low = raw.lower()
    candidates = [raw, low]
    if low in ICON_FALLBACKS:
        candidates.append(ICON_FALLBACKS[low])
    for name in candidates:
        if not name:
            continue
        desktop = name if name.endswith(".desktop") else f"{name}.desktop"
        try:
            info = Gio.DesktopAppInfo.new(desktop)
        except TypeError:
            info = None
        if info and info.get_icon():
            return info.get_icon()
    # Scan installed apps by StartupWMClass or binary name.
    try:
        for app in Gio.AppInfo.get_all():
            aid = (app.get_id() or "").lower()
            if low and (aid == f"{low}.desktop" or aid.endswith(f".{low}.desktop")):
                if app.get_icon():
                    return app.get_icon()
    except Exception:
        pass
    theme_obj = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    for icon_name in (ICON_FALLBACKS.get(low), low, raw, "application-x-executable"):
        if icon_name and theme_obj.has_icon(icon_name):
            return Gio.ThemedIcon.new(icon_name)
    return Gio.ThemedIcon.new("application-x-executable")


def app_image(cls, size=32, css_classes=None):
    """A crisp HiDPI Gtk.Image for a window class."""
    img = Gtk.Image.new_from_gicon(app_gicon(cls))
    img.set_pixel_size(size)
    if css_classes:
        for c in css_classes:
            img.add_css_class(c)
    return img


def base_css(t):
    """What every Aurora app shares: accent, typography, traffic lights, machined glass cards."""
    c, sp = t["colors"], t["space"]
    r = t["radius"]
    inner = max(4, r - sp["xs"])  # nested corners: inner radius = outer radius - padding
    row_r = max(4, inner - 2)
    font_stack = f'"SF Pro Text", "{t["font"]}", sans-serif'
    return core.gtk_colors(t) + f"""
:root {{
  --accent-bg-color: #{c['accent']};
  --accent-color: #{c['accent']};
  --accent-fg-color: #{c['crust']};
  --window-radius: {r}px;
}}

window, popover, dialog, label, entry, button {{
  font-family: {font_stack};
  letter-spacing: -0.011em;
}}

.numeric {{
  font-feature-settings: "tnum" 1;
}}

/* Window buttons: crisp macOS traffic lights with subtle inner rim. */
windowcontrols {{ margin: 0 {sp['xs']}px; }}
windowcontrols > button {{
  min-width: 14px; min-height: 14px; padding: 0; margin: 0 {sp['xs']}px;
  background: none; box-shadow: none;
}}
windowcontrols > button > image {{
  min-width: 14px; min-height: 14px; padding: 0; border-radius: 99px;
  color: rgba(0, 0, 0, 0.52); -gtk-icon-size: 8px;
  box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.22);
  transition: filter {t['motion']['fast']} {t['motion']['curve']},
              background {t['motion']['fast']} {t['motion']['curve']};
}}
windowcontrols > button:hover > image {{ filter: brightness(1.08); }}
windowcontrols > button:active > image {{ filter: brightness(0.88); }}
windowcontrols > button.close > image {{ background: #{c['close']}; }}
windowcontrols > button.minimize > image {{ background: #{c['minimize']}; }}
windowcontrols > button.maximize > image {{ background: #{c['zoom']}; }}
window:backdrop windowcontrols > button > image {{
  background: alpha(@surfaceHigh, 0.85); color: transparent; box-shadow: none;
}}

/* Popups: a transparent full-screen layer holding one machined-glass card. */
window.aurora-popup {{ background: transparent; }}
.popup-card {{
  background: alpha(@panels, 0.86);
  border: 1px solid alpha(@surfaceHigh, 0.72);
  border-radius: {r}px;
  padding: {sp['xs'] + 1}px;
  color: @text;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.09),
    0 18px 46px rgba(0, 0, 0, 0.48),
    0 3px 12px rgba(0, 0, 0, 0.24);
}}
.popup-card.solid {{ background: @panels; }}
.popup-card .section {{
  background: alpha(@surface, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.045);
  border-radius: {inner}px;
  padding: {sp['sm']}px;
}}
.popup-card .row {{
  min-height: {t['control']}px;
  padding: 0 {sp['sm'] + 2}px;
  border-radius: {row_r}px;
  background: none;
  box-shadow: none;
  color: @text;
  transition: background-color {t['motion']['fast']} {t['motion']['curve']},
              color {t['motion']['fast']} {t['motion']['curve']};
}}
.popup-card .row:hover, .popup-card .row:focus-visible {{
  background: @accent;
  color: @crust;
  box-shadow: 0 2px 10px alpha(@accent, 0.28);
}}
.popup-card .row:active {{
  filter: brightness(0.94);
}}
.popup-card separator {{
  background: alpha(@surfaceHigh, 0.55);
  min-height: 1px;
  margin: {sp['xs']}px {sp['sm']}px;
}}
.popup-card .title {{ font-weight: 600; letter-spacing: -0.018em; }}
.popup-card .dim {{ color: @subtext; }}

/* Centered macOS-style modal sheets (Shut Down, Restart, Force Quit). */
.dialog-sheet {{
  padding: {sp['lg']}px;
}}
.dialog-sheet .sheet-title {{
  font-size: {t['fontSize'] + 3}px;
  font-weight: 600;
  letter-spacing: -0.02em;
}}
.dialog-sheet .sheet-body {{
  color: @subtext;
  font-size: {t['fontSize'] - 1}px;
}}
.dialog-btn {{
  min-height: {t['control'] + 4}px;
  padding: 0 {sp['lg']}px;
  border-radius: {inner}px;
  background: alpha(@surfaceHigh, 0.72);
  color: @text;
  font-weight: 500;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
  transition: transform {t['motion']['fast']} {t['motion']['curve']},
              background-color {t['motion']['fast']} {t['motion']['curve']},
              box-shadow {t['motion']['fast']} {t['motion']['curve']};
}}
.dialog-btn:hover {{ background: @surfaceHigh; }}
.dialog-btn:active {{ transform: scale(0.97); }}
.dialog-btn.primary {{
  background: @accent;
  color: @crust;
  font-weight: 600;
  box-shadow: 0 3px 14px alpha(@accent, 0.35);
}}
.dialog-btn.primary:hover {{ filter: brightness(1.06); }}
.dialog-btn.destructive {{
  background: @red;
  color: @crust;
  font-weight: 600;
  box-shadow: 0 3px 14px alpha(@red, 0.35);
}}
.dialog-btn.destructive:hover {{ filter: brightness(1.06); }}
"""


def install_css(css):
    provider = Gtk.CssProvider()
    provider.load_from_string(css)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    return provider


def header_bar(**props):
    """An Adw.HeaderBar whose red, yellow and green buttons work like everyone else's.

    GTK's own buttons ask the compositor, and Hyprland ignores a minimize
    request. So the buttons' actions are answered here, before they reach the
    window, and go through `aurora-desktop window` like Hyprland's title bars.
    """
    bar = Adw.HeaderBar(**props)
    actions = Gio.SimpleActionGroup()
    for name, what in (("close", "close"), ("minimize", "minimize"), ("toggle-maximized", "zoom")):
        action = Gio.SimpleAction(name=name)
        if name == "close":
            action.connect("activate", lambda *_: bar.get_root().close())
        else:
            action.connect("activate", lambda *_, w=what: subprocess.Popen(
                ["aurora-desktop", "window", w], start_new_session=True))
        actions.add_action(action)
    bar.insert_action_group("window", actions)
    return bar


def start_app(stylesheet):
    """Call from do_startup: dark style plus the shared stylesheet."""
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    Gtk.Settings.get_default().set_property("gtk-decoration-layout", "close,minimize,maximize:")

    def render():
        theme = core.theme()
        return base_css(theme) + stylesheet(theme)

    provider = install_css(render())
    icons = Gio.AppInfoMonitor.get()
    icons.connect("changed", lambda *_: app_gicon.cache_clear())

    def reload_style(_monitor, file, other, _event):
        if any(f and f.get_path() == str(core.SETTINGS_PATH) for f in (file, other)):
            provider.load_from_string(render())

    # Watch the containing folder because Settings replaces the file atomically.
    folder = Gio.File.new_for_path(str(core.SETTINGS_PATH.parent))
    try:
        monitor = folder.monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
    except GLib.Error:
        return None
    monitor.connect("changed", reload_style)
    return monitor, icons
