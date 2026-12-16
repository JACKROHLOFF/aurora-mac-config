"""Transient, click-through volume feedback for the Mac's media keys."""
import re
import sys

from . import ui, core, popup  # Load the layer-shell bindings before GTK starts.

import cairo
from gi.repository import Adw, GLib, Gtk
from gi.repository import Gtk4LayerShell as Layer


class VolumeApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="dev.aurora.Volume")
        self.timer = 0

    def do_startup(self):
        Adw.Application.do_startup(self)
        ui.start_app("panels")
        ui.install_css("""
        window.volume-osd { background: transparent; }
        .volume-osd .meter {
          background: alpha(@panels, 0.96);
          border: 1px solid alpha(@text, 0.14);
          border-radius: 28px; padding: 14px 20px; color: @text;
        }
        .volume-osd label { font-weight: 600; font-feature-settings: "tnum"; }
        .volume-osd trough, .volume-osd progress {
          min-height: 7px; border-radius: 8px; border: none;
        }
        .volume-osd trough { background: alpha(@text, 0.2); }
        .volume-osd progress { background: @accent; }
        """)
        self.window = Gtk.ApplicationWindow(application=self, decorated=False, css_classes=["volume-osd"])
        Layer.init_for_window(self.window)
        Layer.set_namespace(self.window, "aurora-volume")
        Layer.set_layer(self.window, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(self.window, Layer.KeyboardMode.NONE)
        Layer.set_anchor(self.window, Layer.Edge.BOTTOM, True)
        Layer.set_margin(self.window, Layer.Edge.BOTTOM, 100)
        self.window.connect("realize", lambda w: w.get_surface().set_input_region(cairo.Region()))
        box = Gtk.Box(spacing=14, css_classes=["meter"])
        self.icon = Gtk.Image(pixel_size=22)
        self.bar = Gtk.ProgressBar(width_request=168, valign=Gtk.Align.CENTER)
        self.label = Gtk.Label(width_chars=5, xalign=1)
        for widget in (self.icon, self.bar, self.label):
            box.append(widget)
        self.window.set_child(box)

    def do_activate(self):
        # The key already changed PipeWire. Always follow its current output,
        # including a switch between the protected speakers and headphones.
        state = core.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], timeout=1)
        match = re.search(r"Volume: ([\d.]+)", state)
        if not match:
            return
        level = round(float(match[1]) * 100)
        muted = "MUTED" in state
        value = 0 if muted else level
        icon = "muted" if not value else "low" if value < 34 else "medium" if value < 67 else "high"
        self.icon.set_from_icon_name(f"audio-volume-{icon}-symbolic")
        self.bar.set_fraction(min(value / 100, 1))
        self.label.set_label("Muted" if muted else f"{level}%")
        if self.timer:
            GLib.source_remove(self.timer)
        else:
            monitor = popup.focused_monitor()[0]
            if monitor is not None:
                Layer.set_monitor(self.window, monitor)
            self.window.set_visible(True)
        self.timer = GLib.timeout_add(1300, self.hide)

    def hide(self):
        self.window.set_visible(False)
        self.timer = 0
        return GLib.SOURCE_REMOVE


def main():
    sys.exit(VolumeApp().run(sys.argv))
