"""Shared GTK pieces for Aurora's own apps: the look, motion and threads.

Settings, App Library and Control Center all import this, so they share one
stylesheet (accent colour, spacing, window buttons) and one feel of motion.
"""

import os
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

MOTION_SCALE = {"slow": 1.5, "normal": 1.0, "fast": 0.65}


def in_background(work, done):
    """Run work() on a thread, then done(result) back on the GTK thread."""
    def go():
        result = work()
        GLib.idle_add(lambda: (done(result), False)[1])
    threading.Thread(target=go, daemon=True).start()


def spring(settings, damping=0.82, stiffness=320.0):
    """Spring settings scaled by Settings → Animations → Speed.

    A spring that is `k` times slower needs 1/k² the stiffness.
    """
    k = MOTION_SCALE.get(settings["motion"]["speed"], 1.0)
    return Adw.SpringParams.new(damping, 1.0, stiffness / (k * k))


def base_css(t):
    """What every Aurora app shares: accent, sizes, Mac window buttons, popup cards."""
    c, sp = t["colors"], t["space"]
    r = t["radius"]
    inner = r - sp["xs"]  # nested corners: inner radius = outer radius - padding
    return core.gtk_colors(t) + f"""
:root {{
  --accent-bg-color: #{c['accent']};
  --accent-color: #{c['accent']};
  --accent-fg-color: #{c['accentText']};
  --window-radius: {r}px;
}}
window, popover, label, entry, button {{ font-family: "{t['font']}", sans-serif; }}

/* Window buttons: red, yellow, green circles that always show their symbol. */
windowcontrols {{ margin: 0 {sp['xs']}px; }}
windowcontrols > button {{ min-width: 14px; min-height: 14px; padding: 0; margin: 0 {sp['xs']}px; background: none; box-shadow: none; }}
windowcontrols > button > image {{
  min-width: 14px; min-height: 14px; padding: 0; border-radius: 99px;
  color: rgba(0, 0, 0, 0.5); -gtk-icon-size: 8px;
}}
windowcontrols > button.close > image {{ background: #{c['close']}; }}
windowcontrols > button.minimize > image {{ background: #{c['minimize']}; }}
windowcontrols > button.maximize > image {{ background: #{c['zoom']}; }}
window:backdrop windowcontrols > button > image {{ background: #{c['surfaceHigh']}; color: transparent; }}

/* Popups: a transparent full-screen layer holding one card. */
window.aurora-popup {{ background: transparent; }}
.popup-card {{
  background: alpha(@panels, 0.985);
  border: 1px solid alpha(@surfaceHigh, 0.7);
  border-radius: {r}px;
  padding: {sp['xs']}px;
  color: @text;
  box-shadow: 0 8px 28px alpha(black, 0.35);
}}
.popup-card.solid {{ background: @panels; }}
.popup-card .section {{ background: alpha(@surface, 0.7); border-radius: {inner}px; padding: {sp['sm']}px; }}
.popup-card .row {{
  min-height: {t['control']}px; padding: 0 {sp['sm']}px; border-radius: {inner - sp['xs']}px;
  background: none; box-shadow: none; color: @text;
}}
.popup-card .row:hover {{ background: @accent; color: @accentText; }}
.popup-card separator {{ background: @surface; min-height: 1px; margin: {sp['xs']}px {sp['sm']}px; }}
.popup-card .title {{ font-weight: 700; }}
.popup-card .dim {{ color: @subtext; }}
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


def start_app(surface=None):
    """Call from do_startup: dark style plus the shared stylesheet.

    surface: the colour the app's content sits on ("panels" for the popups),
    so its text is readable even when the owner picks a light colour.
    """
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-decoration-layout", "close,minimize,maximize:")
    # Text drawn like macOS and like the rest of the desktop (fontconfig in
    # desktop.nix): smooth, unhinted, no coloured fringes. GTK 4.16+ only;
    # each screen keeps its own scale.
    if settings.find_property("gtk-font-rendering") and hasattr(Gtk, "FontRendering"):
        settings.set_property("gtk-font-rendering", Gtk.FontRendering.MANUAL)
        settings.set_property("gtk-hint-font-metrics", False)
        settings.set_property("gtk-xft-antialias", 1)
        settings.set_property("gtk-xft-hinting", 0)
        settings.set_property("gtk-xft-hintstyle", "hintnone")
        settings.set_property("gtk-xft-rgba", "none")
    t = core.theme()
    install_css(base_css(core.on(t, surface) if surface else t))
