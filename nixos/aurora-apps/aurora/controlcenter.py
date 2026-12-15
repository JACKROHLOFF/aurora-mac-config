"""Control Center and the  menu: small cards that grow out of the menu bar.

    aurora-controlcenter          open or close Control Center (top-right corner)
    aurora-controlcenter --menu   open or close the  menu (under the logo)

Control Center has Wi-Fi, Bluetooth and Do Not Disturb, the display and
sound sliders, and what's playing. It talks to the same services Settings
does (nmcli, bluetoothctl, wpctl, brightnessctl, playerctl, swaync-client).
It stays running in the background so it opens instantly.
"""

import re
import sys

from . import ui  # noqa: F401  (must come before Gtk: it sets up layer-shell)
from . import core, popup  # noqa: E402
from .core import ok, run, spawn  # noqa: E402

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

APP_ID = "dev.aurora.ControlCenter"


def css(t):
    sp = t["space"]
    inner = t["radius"] - sp["xs"]
    return f"""
.cc {{ padding: 0; }}
.cc .section {{ padding: {sp['sm']}px; }}
.cc .toggle {{
  background: none; box-shadow: none; border-radius: {inner - sp['xs']}px;
  padding: {sp['xs']}px; min-height: {t['control']}px;
}}
.cc .toggle:hover {{ background: alpha(@text, 0.06); }}
.cc .bubble {{
  min-width: {t['control']}px; min-height: {t['control']}px; border-radius: 99px;
  background: @surfaceHigh; color: @text;
}}
.cc .on .bubble {{ background: @accent; color: @crust; }}
.cc .name {{ font-weight: 600; }}
.cc .state {{ color: @subtext; font-size: {t['fontSize'] - 2}px; }}
.cc .focus {{ min-height: 0; }}
.cc scale {{ padding: 0; margin: 0 {sp['xs']}px; }}
.cc scale trough {{ background: @surfaceHigh; border-radius: 99px; min-height: 6px; }}
.cc scale highlight {{ background: @text; border-radius: 99px; }}
.cc scale slider {{ background: @text; border-radius: 99px; min-width: 16px; min-height: 16px; margin: -5px; box-shadow: none; }}
.cc .heading {{ font-weight: 600; margin: 0 {sp['xs']}px {sp['xs']}px; }}
.cc .media button {{ min-width: {t['control']}px; min-height: {t['control']}px; border-radius: 99px; }}
.menu .row label {{ font-weight: 400; }}
.menu .shortcut {{ color: @overlay; }}
.menu .row:hover .shortcut {{ color: @crust; }}
"""


# --- reading state (on a thread) --------------------------------------------------

def read_state():
    wifi_on = run(["nmcli", "radio", "wifi"]).strip() == "enabled"
    ssid = ""
    for line in run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"]).splitlines():
        if line.startswith("yes:"):
            ssid = line[4:].replace("\\:", ":")
            break
    bt = run(["bluetoothctl", "show"])
    bt_on = "Powered: yes" in bt
    bt_device = ""
    if bt_on:
        for line in run(["bluetoothctl", "devices", "Connected"]).splitlines():
            parts = line.split(" ", 2)
            if len(parts) == 3:
                bt_device = parts[2]
                break
    dnd = run(["swaync-client", "-D", "-sw"]).strip() == "true"
    b = run(["brightnessctl", "-m"]).strip().split(",")
    brightness = float(b[3].rstrip("%")) if len(b) > 3 else 50.0
    vol = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    m = re.search(r"Volume: ([\d.]+)", vol)
    volume = float(m.group(1)) * 100 if m else 50.0
    media = run(["playerctl", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}"]).strip().split("\t")
    playing = media if len(media) == 3 and media[1] else None
    return {
        "wifi": wifi_on, "ssid": ssid, "bt": bt_on, "btDevice": bt_device, "dnd": dnd,
        "brightness": brightness, "volume": min(volume, 100.0), "muted": "MUTED" in vol, "media": playing,
    }


# --- Control Center -----------------------------------------------------------------

class Toggle(Gtk.Button):
    """A round icon that fills with the accent when on, with a name and state."""

    def __init__(self, icon, name, on_click):
        super().__init__(css_classes=["toggle"], has_frame=False)
        box = Gtk.Box(spacing=10)
        self.bubble = Gtk.Image(icon_name=icon, css_classes=["bubble"], valign=Gtk.Align.CENTER)
        box.append(self.bubble)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        text.append(Gtk.Label(label=name, xalign=0, css_classes=["name"]))
        self.state = Gtk.Label(xalign=0, css_classes=["state"], ellipsize=3, max_width_chars=14)
        text.append(self.state)
        box.append(text)
        self.set_child(box)
        self.connect("clicked", lambda *_: on_click())

    def show(self, on, state):
        if on:
            self.add_css_class("on")
        else:
            self.remove_css_class("on")
        self.state.set_label(state)
        self.state.set_visible(bool(state))


def slider(icon, on_change):
    box = Gtk.Box(spacing=6)
    box.append(Gtk.Image(icon_name=icon))
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
    scale.set_hexpand(True)
    scale.set_draw_value(False)
    pending = {"id": 0, "quiet": False}

    def changed(sc):
        if pending["quiet"]:
            return
        if pending["id"]:
            GLib.source_remove(pending["id"])
        pending["id"] = GLib.timeout_add(60, lambda: (on_change(sc.get_value()), pending.update(id=0), False)[2])
    scale.connect("value-changed", changed)
    box.append(scale)

    def set_quietly(v):
        pending["quiet"] = True
        scale.set_value(v)
        pending["quiet"] = False
    box.set_value = set_quietly
    return box


class ControlCenter(Gtk.Box):
    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["cc"])
        self.close = close
        self.s = {}

        # Wi-Fi and Bluetooth on the left, Do Not Disturb on the right.
        top = Gtk.Box(spacing=4, homogeneous=True)
        net = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["section"])
        self.wifi = Toggle("network-wireless-symbolic", "Wi-Fi", lambda: self._switch("wifi"))
        self.bt = Toggle("bluetooth-symbolic", "Bluetooth", lambda: self._switch("bluetooth"))
        net.append(self.wifi)
        net.append(self.bt)
        top.append(net)
        focus = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["section"], valign=Gtk.Align.FILL)
        self.dnd = Toggle("notifications-disabled-symbolic", "Do Not Disturb", lambda: self._switch("dnd"))
        self.dnd.set_vexpand(True)
        focus.append(self.dnd)
        top.append(focus)
        self.append(top)

        self.brightness = slider("display-brightness-symbolic",
                                 lambda v: ok(["brightnessctl", "-e4", "-n2", "set", f"{max(1, int(v))}%"]))
        self.append(self._section("Display", self.brightness))
        self.volume = slider("audio-volume-high-symbolic",
                             lambda v: ok(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v / 100:.2f}"]))
        self.append(self._section("Sound", self.volume))

        # What's playing, only while something is.
        self.media = Gtk.Box(spacing=6, css_classes=["section", "media"])
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        self.title = Gtk.Label(xalign=0, ellipsize=3, css_classes=["name"])
        self.artist = Gtk.Label(xalign=0, ellipsize=3, css_classes=["state"])
        text.append(self.title)
        text.append(self.artist)
        self.media.append(text)
        self.play = None
        for icon, cmd in (("media-skip-backward-symbolic", "previous"), ("media-playback-start-symbolic", "play-pause"),
                          ("media-skip-forward-symbolic", "next")):
            b = Gtk.Button(icon_name=icon, has_frame=False, valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, c=cmd: (ok(["playerctl", c]), GLib.timeout_add(250, self._later)))
            self.media.append(b)
            if cmd == "play-pause":
                self.play = b
        self.media.set_visible(False)
        self.append(self.media)

        more = Gtk.Button(css_classes=["row"], has_frame=False)
        more.set_child(Gtk.Label(label="Settings…", xalign=0))
        more.connect("clicked", lambda *_: (spawn(["aurora-settings"]), self.close()))
        self.append(more)

    def _section(self, heading, child):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["section"])
        box.append(Gtk.Label(label=heading, xalign=0, css_classes=["heading"]))
        box.append(child)
        return box

    def _later(self):
        self.refresh()
        return False

    def refresh(self):
        ui.in_background(read_state, self._show)

    def _show(self, s):
        self.s = s
        self.wifi.show(s["wifi"], s["ssid"] if s["wifi"] else "Off")
        self.bt.show(s["bt"], s["btDevice"] or ("On" if s["bt"] else "Off"))
        self.dnd.show(s["dnd"], "On" if s["dnd"] else "")
        self.brightness.set_value(s["brightness"])
        self.volume.set_value(0 if s["muted"] else s["volume"])
        m = s["media"]
        self.media.set_visible(bool(m))
        if m:
            self.title.set_label(m[1])
            self.artist.set_label(m[2])
            self.artist.set_visible(bool(m[2]))
            self.play.set_icon_name("media-playback-pause-symbolic" if m[0] == "Playing" else "media-playback-start-symbolic")

    def _switch(self, what):
        key = {"wifi": "wifi", "bluetooth": "bt", "dnd": "dnd"}[what]
        on = not self.s.get(key, False)
        # Show the change at once; the service catches up in the background.
        self.s[key] = on
        self._show(self.s)
        ui.in_background(lambda: ok(["aurora-desktop", "switch", what], timeout=10) and None,
                         lambda _r: GLib.timeout_add(800, self._later))


# --- the  menu --------------------------------------------------------------------

MENU = [
    ("About This Mac", ["aurora-settings", "--page", "about"], ""),
    None,
    ("System Settings…", ["aurora-settings"], "⌘ ,"),
    ("App Library", ["aurora-launchpad"], "⌘ Space"),
    None,
    ("Lock Screen", ["aurora-desktop", "lock"], "⌘ L"),
    None,
    ("Restart…", ["aurora-desktop", "power", "restart"], ""),
    ("Shut Down…", ["aurora-desktop", "power", "shutdown"], ""),
    ("Log Out…", ["aurora-desktop", "power", "logout"], ""),
]


def apple_menu(close):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
    for item in MENU:
        if item is None:
            box.append(Gtk.Separator())
            continue
        label, cmd, keys = item
        row = Gtk.Button(css_classes=["row"], has_frame=False)
        inside = Gtk.Box(spacing=24)
        inside.append(Gtk.Label(label=label, xalign=0, hexpand=True))
        if keys:
            inside.append(Gtk.Label(label=keys, css_classes=["shortcut"]))
        row.set_child(inside)
        row.connect("clicked", lambda _b, c=cmd: (close(), spawn(c)))
        box.append(row)
    return box


# --- the app ------------------------------------------------------------------------

class ControlCenterApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.panel = None
        self.menu = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        ui.start_app()
        ui.install_css(css(core.theme()))
        self.hold()  # stay running so the next open is instant
        t = core.theme()
        self.cc = ControlCenter(close=lambda: self.panel.dismiss())
        self.panel = popup.Popup(self, self.cc, width=t["panelWidth"])
        self.menu = popup.Popup(self, apple_menu(close=lambda: self.menu.dismiss()), width=240)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--gapplication-service" in args:
            return 0
        if "--menu" in args:
            self.panel.dismiss()
            self.menu.toggle_at(popup.bar_logo(), "top-left")
        else:
            self.menu.dismiss()
            if not self.panel.get_visible():
                self.cc.refresh()
            self.panel.toggle_at(popup.bar_corner(), "top-right")
        return 0


def main():
    sys.exit(ControlCenterApp().run(sys.argv))
