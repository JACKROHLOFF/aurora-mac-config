"""Control Center, menu-bar menus, Power & Force Quit sheets, and live HUDs.

    aurora-controlcenter                     toggle Control Center (top-right)
    aurora-controlcenter --menu              toggle the Apple/System menu (top-left)
    aurora-controlcenter --app-menu          toggle the Active App menu (top-left)
    aurora-controlcenter --wifi              toggle the Wi-Fi menu
    aurora-controlcenter --bluetooth         toggle the Bluetooth menu
    aurora-controlcenter --sound             toggle the Sound menu
    aurora-controlcenter --screenshot        open the ⇧⌘5 Screenshot bar
    aurora-controlcenter --power ACTION      Restart / Shut Down / Log Out confirmation
    aurora-controlcenter --force-quit        ⌥⌘Esc Force Quit Applications window
    aurora-controlcenter --dnd [on|off]      toggle Do Not Disturb

Stays resident in the background (`--gapplication-service`) and also listens on
a fast UNIX domain socket (`core.CC_SOCKET`) so Hold-⌘Q Force Quit, ⌘Tab App
Switcher and Volume/Brightness OSD pills appear without stealing focus.
"""

import json
import math
import os
import socket
import sys
import threading
import time

from . import ui  # noqa: F401  (must come before Gtk: sets up layer-shell)

import gi  # noqa: E402

gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

from . import core, motion, notifications, popup  # noqa: E402
from .core import ok, run, spawn  # noqa: E402

APP_ID = "dev.aurora.ControlCenter"


def css(t):
    sp = t["space"]
    r = t["radius"]
    inner = max(4, r - sp["xs"])
    meter_end = "@outlineEnd" if t["outline"]["gradient"] else "@accent"
    return f"""
.cc {{ padding: 2px; }}
.cc .section {{ padding: {sp['sm'] + 2}px; }}
.cc .toggle {{
  background: none; box-shadow: none; border-radius: {max(4, inner - 2)}px;
  padding: {sp['xs'] + 1}px; min-height: {t['control'] + 2}px;
  transition: background {t['motion']['fast']} {t['motion']['curve']};
}}
.cc .toggle:hover {{ background: alpha(@text, 0.08); }}
.cc .bubble {{
  min-width: {t['control'] + 2}px; min-height: {t['control'] + 2}px; border-radius: 99px;
  background: alpha(@surfaceHigh, 0.85); color: @text;
  transition: transform {t['motion']['fast']} {t['motion']['curve']},
              background-color {t['motion']['fast']} {t['motion']['curve']},
              box-shadow {t['motion']['fast']} {t['motion']['curve']};
}}
.cc .toggle:active .bubble {{ transform: scale(0.92); }}
.cc .on .bubble {{
  background: @accent; color: @crust;
  box-shadow: 0 2px 12px alpha(@accent, 0.38);
}}
.cc .name {{ font-weight: 600; }}
.cc .state {{ color: @subtext; font-size: {t['fontSize'] - 2}px; }}
.cc .focus {{ min-height: 0; }}
.cc scale, .menu scale {{ padding: 0; margin: 2px {sp['xs']}px; }}
.cc scale trough, .menu scale trough {{
  background: alpha(@surfaceHigh, 0.78);
  border-radius: 99px;
  min-height: 7px;
}}
.cc scale highlight, .menu scale highlight {{
  background: linear-gradient(90deg, alpha(@accent, 0.92), {meter_end});
  border-radius: 99px;
}}
.cc scale slider, .menu scale slider {{
  background: #ffffff;
  border-radius: 99px;
  min-width: 17px;
  min-height: 17px;
  margin: -5px;
  box-shadow: 0 1px 5px rgba(0, 0, 0, 0.42);
}}
.cc .heading {{ font-weight: 600; font-size: {t['fontSize'] - 1}px; margin: 0 {sp['xs']}px {sp['xs']}px; }}
.cc .media button {{ min-width: {t['control']}px; min-height: {t['control']}px; border-radius: 99px; }}

.menu .row label {{ font-weight: 450; }}
.menu .row.bold label {{ font-weight: 600; }}
.menu .shortcut {{
  color: @subtext;
  font-size: {t['fontSize'] - 1}px;
  font-feature-settings: "tnum" 1;
}}
.menu .row:hover .shortcut, .menu .row:focus-visible .shortcut {{ color: alpha(@crust, 0.78); }}

.menu .header {{ min-height: {t['control'] + 2}px; padding: {sp['xs']}px {sp['sm']}px; }}
.menu .header label {{ font-weight: 600; }}
.menu .heading {{
  color: @subtext; font-size: {t['fontSize'] - 2}px; font-weight: 600;
  margin: {sp['xs'] + 2}px {sp['sm']}px 2px;
}}
.menu .item {{ padding: 3px {sp['xs'] + 2}px; }}
.menu .item .bubble {{
  min-width: {t['control'] - 2}px; min-height: {t['control'] - 2}px; border-radius: 99px;
  background: alpha(@surfaceHigh, 0.82); color: @text;
}}
.menu .item.on .bubble {{
  background: @accent; color: @crust;
  box-shadow: 0 2px 8px alpha(@accent, 0.32);
}}
.menu .item:hover .bubble {{ background: alpha(@crust, 0.22); color: @crust; box-shadow: none; }}
.menu .item .dim {{ color: @overlay; }}
.menu .item:hover .dim {{ color: @crust; }}
.menu .quiet {{ color: @overlay; padding: {sp['xs']}px {sp['sm']}px; }}

/* Force Quit list */
.fq-list {{
  background: alpha(@surface, 0.55);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: {inner}px;
  padding: {sp['xs']}px;
}}
.fq-row {{
  border-radius: {max(4, inner - 3)}px;
  padding: {sp['xs'] + 2}px {sp['sm']}px;
}}
.fq-row:selected {{
  background: @accent;
  color: @crust;
}}
.fq-row:selected .dim {{ color: alpha(@crust, 0.75); }}

/* Non-intrusive live HUD overlay (Hold-⌘Q, ⌘Tab Switcher, Volume/Brightness OSD) */
window.aurora-hud {{ background: transparent; }}
.hud-card {{
  background: alpha(@panels, 0.86);
  border: 1px solid alpha(@surfaceHigh, 0.75);
  border-radius: {r + 4}px;
  padding: {sp['md'] + 2}px {sp['lg'] + 2}px;
  color: @text;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.10),
    0 18px 46px rgba(0, 0, 0, 0.50);
}}
.hud-card.compact {{
  border-radius: 99px;
  padding: {sp['sm'] + 2}px {sp['lg']}px;
}}
.hud-title {{ font-weight: 600; font-size: {t['fontSize'] + 1}px; letter-spacing: -0.016em; }}
.hud-sub {{ color: @subtext; font-size: {t['fontSize'] - 1}px; font-feature-settings: "tnum" 1; }}
.hud-meter trough {{
  background: alpha(@surfaceHigh, 0.78);
  border-radius: 99px;
  min-height: 6px;
}}
.hud-meter progress {{
  background: linear-gradient(90deg, alpha(@accent, 0.92), {meter_end});
  border-radius: 99px;
  min-height: 6px;
}}
.hud-meter.danger progress {{
  background: @red;
}}
.switcher-tile {{
  border-radius: {inner + 2}px;
  padding: {sp['sm'] + 2}px;
  background: transparent;
  transition: background-color {t['motion']['fast']} {t['motion']['curve']},
              box-shadow {t['motion']['fast']} {t['motion']['curve']};
}}
.switcher-tile.selected {{
  background: alpha(@accent, 0.22);
  box-shadow: inset 0 0 0 1.5px @accent, 0 4px 14px alpha(@accent, 0.24);
}}
""" + notifications.css(t)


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
    brightness = core.brightness()
    volume, muted = core.volume()
    media = run(["playerctl", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}"]).strip().split("\t")
    playing = media if len(media) == 3 and media[1] else None
    return {
        "wifi": wifi_on, "ssid": ssid, "bt": bt_on, "btDevice": bt_device,
        "brightness": brightness, "volume": volume, "muted": muted, "media": playing,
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
    box = Gtk.Box(spacing=8)
    box.append(Gtk.Image(icon_name=icon, css_classes=["dim"]))
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
    scale.set_hexpand(True)
    scale.set_draw_value(False)
    box.append(scale)
    box.set_value = ui.bind_slider(scale, on_change)
    return box


class ControlCenter(Gtk.Box):
    def __init__(self, close, center):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["cc"])
        self.close = close
        self.center = center
        self.s = {}
        self.read_id = 0
        self.set_sensitive(False)

        top = Gtk.Box(spacing=6, homogeneous=True)
        net = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=["section"])
        self.wifi = Toggle("network-wireless-symbolic", "Wi-Fi", lambda: self._switch("wifi"))
        self.bt = Toggle("bluetooth-symbolic", "Bluetooth", lambda: self._switch("bluetooth"))
        net.append(self.wifi)
        net.append(self.bt)
        top.append(net)
        focus = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["section"], valign=Gtk.Align.FILL)
        self.dnd = Toggle("notifications-disabled-symbolic", "Focus", lambda: self._switch("dnd"))
        self.dnd.set_vexpand(True)
        focus.append(self.dnd)
        top.append(focus)
        self.append(top)

        self.brightness = slider("display-brightness-symbolic",
                                 lambda v: spawn(["brightnessctl", "-e4", "-n2", "set", f"{max(1, int(v))}%"]))
        self.append(self._section("Display", self.brightness))
        self.volume = slider("audio-volume-high-symbolic",
                             lambda v: spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v / 100:.2f}"]))
        self.append(self._section("Sound", self.volume))

        self.media = Gtk.Box(spacing=6, css_classes=["section", "media"])
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        self.title = Gtk.Label(xalign=0, ellipsize=3, css_classes=["name"])
        self.artist = Gtk.Label(xalign=0, ellipsize=3, css_classes=["state"])
        text.append(self.title)
        text.append(self.artist)
        self.media.append(text)
        self.play = None
        for icon, cmd in (("media-skip-backward-symbolic", "previous"),
                          ("media-playback-start-symbolic", "play-pause"),
                          ("media-skip-forward-symbolic", "next")):
            b = Gtk.Button(icon_name=icon, has_frame=False, valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, c=cmd: (spawn(["playerctl", c]), GLib.timeout_add(220, self._later)))
            self.media.append(b)
            if cmd == "play-pause":
                self.play = b
        self.media.set_visible(False)
        self.append(self.media)

        if center:
            self.append(NotificationList(center, close))

    def _section(self, heading, child):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["section"])
        box.append(Gtk.Label(label=heading, xalign=0, css_classes=["heading"]))
        box.append(child)
        return box

    def _later(self):
        self.refresh()
        return False

    def refresh(self):
        self.read_id += 1
        request = self.read_id
        ui.in_background(read_state, lambda state: self._show(state) if request == self.read_id else None)

    def _show(self, s):
        self.s = s
        self.set_sensitive(True)
        s["dnd"] = self.center.dnd if self.center else False
        self.wifi.show(s["wifi"], s["ssid"] if s["wifi"] else "Off")
        self.bt.show(s["bt"], s["btDevice"] or ("On" if s["bt"] else "Off"))
        self.dnd.show(s["dnd"], "Do Not Disturb" if s["dnd"] else "Off")
        self.brightness.set_value(s["brightness"])
        self.volume.set_value(0 if s["muted"] else s["volume"])
        m = s["media"]
        self.media.set_visible(bool(m))
        if m:
            self.title.set_label(m[1])
            self.artist.set_label(m[2])
            self.artist.set_visible(bool(m[2]))
            self.play.set_icon_name(
                "media-playback-pause-symbolic" if m[0] == "Playing" else "media-playback-start-symbolic"
            )

    def _switch(self, what):
        key = {"wifi": "wifi", "bluetooth": "bt", "dnd": "dnd"}[what]
        on = not self.s.get(key, False)
        if what == "dnd":
            if self.center:
                self.center.set_dnd(on)
            self._show(self.s)
            return
        self.read_id += 1
        self.s[key] = on
        self._show(self.s)
        ui.in_background(
            lambda: ok(["aurora-desktop", "switch", what, "on" if on else "off"], timeout=10) and None,
            lambda _r: GLib.timeout_add(700, self._later),
        )


class NotificationList(Gtk.Box):
    """Control Center's lower half: every notification you haven't cleared."""

    def __init__(self, center, close_panel):
        t = core.theme()
        sp = t["space"]
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=sp["xs"], margin_top=sp["xs"])
        self.center = center
        self.close_panel = close_panel
        head = Gtk.Box(margin_start=sp["xs"], margin_end=sp["xs"])
        head.append(Gtk.Label(label="Notifications", xalign=0, hexpand=True, css_classes=["heading"]))
        self.clear = Gtk.Button(label="Clear", css_classes=["clear"], valign=Gtk.Align.CENTER)
        self.clear.connect("clicked", lambda *_: center.clear())
        head.append(self.clear)
        self.append(head)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=sp["xs"])
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                    max_content_height=t["panelWidth"])
        scroll.set_child(self.list)
        self.append(scroll)
        self.empty = Gtk.Label(label="No Recent Notifications", css_classes=["empty"])
        self.append(self.empty)
        center.watchers.append(self.rebuild)
        self.rebuild()

    def rebuild(self):
        while (child := self.list.get_first_child()):
            self.list.remove(child)
        for n in self.center.items:
            self.list.append(notifications.card(n, self.center, after_click=self.close_panel))
        has = bool(self.center.items)
        self.empty.set_visible(not has)
        self.clear.set_visible(has)


# --- Wi-Fi, Bluetooth and Sound menus ------------------------------------------------

def _header(title, on_toggle=None):
    box = Gtk.Box(css_classes=["header"])
    box.append(Gtk.Label(label=title, xalign=0, hexpand=True))
    switch = None
    if on_toggle:
        switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        switch.connect("notify::active", lambda sw, _p: on_toggle(sw.get_active()))
        box.append(switch)
    box.switch = switch
    return box


def _heading(text):
    return Gtk.Label(label=text, xalign=0, css_classes=["heading"])


def _item(icon, label, on, on_click, suffix=None):
    row = Gtk.Button(css_classes=["row", "item"] + (["on"] if on else []), has_frame=False)
    box = Gtk.Box(spacing=8)
    box.append(Gtk.Image(icon_name=icon, css_classes=["bubble"]))
    box.append(Gtk.Label(label=label, xalign=0, hexpand=True, ellipsize=3))
    if suffix:
        box.append(Gtk.Image(icon_name=suffix, css_classes=["dim"]))
    row.set_child(box)
    row.connect("clicked", lambda *_: on_click())
    return row


def _menu_row(label, on_click, shortcut="", bold=False):
    row = Gtk.Button(css_classes=["row"] + (["bold"] if bold else []), has_frame=False)
    inside = Gtk.Box(spacing=22)
    inside.append(Gtk.Label(label=label, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
    if shortcut:
        inside.append(Gtk.Label(label=shortcut, css_classes=["shortcut"]))
    row.set_child(inside)
    row.connect("clicked", lambda *_: on_click())
    return row


def _settings_row(label, page, close):
    return _menu_row(label, lambda: close(after=lambda: spawn(["aurora-settings", "--page", page])))


class _Menu(Gtk.Box):
    title = ""
    settings = ("", "")

    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
        self.close = close
        self.quiet = False
        self.read_id = 0
        self.top = _header(self.title, self._toggled if self.has_switch() else None)
        self.append(self.top)
        self.append(Gtk.Separator())
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.append(self.body)
        self.append(Gtk.Separator())
        self.append(_settings_row(self.settings[0], self.settings[1], close))

    def has_switch(self):
        return True

    def refresh(self):
        self.read_id += 1
        request = self.read_id
        ui.in_background(self.read, lambda state: self._fill(state) if request == self.read_id else None)

    def _toggled(self, on):
        if not self.quiet:
            self.read_id += 1
            self.toggle(on)

    def _later(self, ms=1300):
        GLib.timeout_add(ms, lambda: (self.refresh(), False)[1])

    def _fill(self, state):
        if self.top.switch is not None:
            self.quiet = True
            self.top.switch.set_active(state["on"])
            self.quiet = False
        while (child := self.body.get_first_child()):
            self.body.remove(child)
        self.fill(state)

    def note(self, text):
        self.body.append(Gtk.Label(label=text, xalign=0, css_classes=["quiet"]))


class WifiMenu(_Menu):
    title = "Wi-Fi"
    settings = ("Wi-Fi Settings…", "wifi")

    def read(self):
        on = run(["nmcli", "radio", "wifi"]).strip() == "enabled"
        return {"on": on, "nets": core.wifi_networks() if on else [], "saved": core.wifi_saved() if on else set()}

    def toggle(self, on):
        ui.in_background(lambda: ok(["nmcli", "radio", "wifi", "on" if on else "off"]), lambda _r: self._later())

    def fill(self, s):
        if not s["on"]:
            return self.note("Wi-Fi is Off")
        if not s["nets"]:
            return self.note("Searching for networks…")
        here = [(k, n) for k, n in s["nets"] if n["inuse"]]
        known = [(k, n) for k, n in s["nets"] if not n["inuse"] and k in s["saved"]]
        other = [(k, n) for k, n in s["nets"] if not n["inuse"] and k not in s["saved"]]
        for title, nets in (("Known Network" if len(here + known) == 1 else "Known Networks", here + known),
                            ("Other Networks", other[:6])):
            if not nets:
                continue
            self.body.append(_heading(title))
            for ssid, n in nets:
                lock = "channel-secure-symbolic" if n["security"] else None
                self.body.append(_item(core.wifi_level(n["signal"]), ssid, n["inuse"],
                                       lambda name=ssid, n=n, known=ssid in s["saved"]: self._join(name, n, known),
                                       lock))

    def _join(self, ssid, n, known):
        if n["inuse"]:
            return
        if not known and n["security"]:
            self.close(after=lambda: spawn(["aurora-settings", "--page", "wifi"]))
            return
        cmd = ["nmcli", "connection", "up", "id", ssid] if known else ["nmcli", "dev", "wifi", "connect", ssid]
        self.close()
        ui.in_background(lambda: ok(cmd, timeout=30), lambda _r: None)


class BluetoothMenu(_Menu):
    title = "Bluetooth"
    settings = ("Bluetooth Settings…", "bluetooth")

    def read(self):
        on = "Powered: yes" in run(["bluetoothctl", "show"])
        devices = []
        if on:
            for line in run(["bluetoothctl", "devices", "Paired"]).splitlines():
                parts = line.split(" ", 2)
                if len(parts) == 3:
                    info = run(["bluetoothctl", "info", parts[1]])
                    icon = next((l.split(":", 1)[1].strip() for l in info.splitlines() if "Icon:" in l), "")
                    devices.append({"mac": parts[1], "name": parts[2], "icon": icon,
                                    "connected": "Connected: yes" in info})
        return {"on": on, "devices": devices}

    def toggle(self, on):
        ui.in_background(lambda: ok(["bluetoothctl", "power", "on" if on else "off"]), lambda _r: self._later())

    def fill(self, s):
        if not s["on"]:
            return self.note("Bluetooth is Off")
        if not s["devices"]:
            return self.note("No Paired Devices")
        self.body.append(_heading("Devices"))
        for d in s["devices"]:
            icon = f"{d['icon']}-symbolic" if d["icon"] else "bluetooth-symbolic"
            if not Gtk.IconTheme.get_for_display(self.get_display()).has_icon(icon):
                icon = "bluetooth-symbolic"
            action = "disconnect" if d["connected"] else "connect"
            self.body.append(_item(icon, d["name"], d["connected"],
                                   lambda m=d["mac"], a=action: self._do(a, m)))

    def _do(self, action, mac):
        ui.in_background(lambda: ok(["bluetoothctl", action, mac], timeout=20), lambda _r: self._later(200))


class SoundMenu(_Menu):
    title = "Sound"
    settings = ("Sound Settings…", "sound")

    def __init__(self, close):
        super().__init__(close)
        self.slider = slider("audio-volume-high-symbolic",
                             lambda v: spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v / 100:.2f}"]))
        sp = core.theme()["space"]
        self.slider.set_margin_start(sp["sm"])
        self.slider.set_margin_end(sp["sm"])
        self.slider.set_margin_bottom(sp["xs"])
        self.insert_child_after(self.slider, self.top)

    def has_switch(self):
        return False

    def read(self):
        vol, muted = core.volume()
        return {"on": True, "volume": 0 if muted else vol, "outputs": core.wpctl_nodes("Sinks")}

    def fill(self, s):
        self.slider.set_value(s["volume"])
        if s["outputs"]:
            self.body.append(_heading("Output"))
        for nid, name, default in s["outputs"]:
            self.body.append(_item("audio-volume-high-symbolic", name, default,
                                   lambda i=nid: ui.in_background(lambda: ok(["wpctl", "set-default", i]), lambda _: self.refresh())))


# --- Top-left System Menu, Active App Menu & Screenshot Menu ----------------------

def build_system_menu(app):
    """The top-left Apple/Aurora menu: every item works reliably."""
    close = lambda after=None: app.popups["--menu"].dismiss(after=after)
    entries = [
        ("About This Mac", lambda: close(lambda: spawn(["aurora-settings", "--page", "about"])), ""),
        None,
        ("System Settings…", lambda: close(lambda: spawn(["aurora-settings"])), "⌘ ,"),
        ("App Library…", lambda: close(lambda: spawn(["aurora-launchpad"])), "⌘ Space"),
        None,
        ("Force Quit…", lambda: app.open_force_quit(), "⌥ ⌘ ⎋"),
        None,
        ("Sleep", lambda: close(lambda: spawn(["aurora-desktop", "power", "sleep"])), ""),
        ("Restart…", lambda: app.open_power("restart"), ""),
        ("Shut Down…", lambda: app.open_power("shutdown"), ""),
        None,
        ("Lock Screen", lambda: close(lambda: spawn(["aurora-desktop", "lock"])), "⌃ ⌘ Q"),
        ("Log Out…", lambda: app.open_power("logout"), "⇧ ⌘ Q"),
    ]
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
    for item in entries:
        if item is None:
            box.append(Gtk.Separator())
            continue
        label, fn, keys = item
        box.append(_menu_row(label, fn, keys))
    return box


class ActiveAppMenu(Gtk.Box):
    """Mac-style Application & Window menu when clicking the active app name in the top-left."""

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
        self.app = app

    def rebuild(self):
        while (child := self.get_first_child()):
            self.remove(child)
        close = lambda after=None: self.app.popups["--app-menu"].dismiss(after=after)
        clients = [c for c in (core.hyprctl_json("clients") or []) if c.get("mapped")]
        active = core.hyprctl_json("activewindow") or {}
        has_active = bool(active.get("address"))
        cls = active.get("class") or ""
        addr = active.get("address") or ""
        name = core.friendly_app_name(cls, active.get("title") or "") if has_active else "Desktop"
        minimized_any = any((c.get("workspace") or {}).get("name") == "special:minimized" for c in clients)

        head = Gtk.Box(spacing=10, css_classes=["header"])
        head.append(ui.app_image(cls if has_active else "org.gnome.Nautilus", size=20))
        head.append(Gtk.Label(label=name, xalign=0, hexpand=True, css_classes=["title"]))
        self.append(head)
        self.append(Gtk.Separator())

        if not has_active:
            self.append(_menu_row("New Files Window", lambda: close(lambda: spawn(["nautilus", "--new-window"])), "⌘ N"))
            self.append(_menu_row("New Terminal Window", lambda: close(lambda: spawn(["foot"])), "⌘ ↵"))
            if minimized_any:
                self.append(Gtk.Separator())
                self.append(_menu_row("Show All Windows",
                                      lambda: close(lambda: spawn(["aurora-desktop", "window", "show-all"]))))
            self.append(Gtk.Separator())
            self.append(_menu_row("Desktop & Dock Settings…",
                                  lambda: close(lambda: spawn(["aurora-settings", "--page", "desktop"]))))
            return

        def command(title, action, keys):
            self.append(_menu_row(title, lambda: close(lambda: spawn(["aurora-desktop", "window", action, addr])), keys))

        command("Minimize", "minimize", "⌘ M")
        command("Zoom", "zoom", "⌃ ⌥ ↵")
        command("Exit Full Screen" if active.get("fullscreen") == 2 else "Enter Full Screen", "fullscreen", "⌃ ⌘ F")
        if core.load()["windows"]["style"] == "overlapping":
            command("Center Window", "center", "⌃ ⌥ C")
            for side, arrow in (("Left", "←"), ("Right", "→"), ("Top", "↑"), ("Bottom", "↓")):
                command(f"Move to {side} Half", side.lower(), f"⌃ ⌥ {arrow}")
        self.append(Gtk.Separator())
        self.append(_menu_row(f"Hide {name}",
                              lambda: close(lambda: spawn(["aurora-desktop", "window", "hide-app", addr])), "⌘ H"))
        self.append(_menu_row("Hide Others",
                              lambda: close(lambda: spawn(["aurora-desktop", "window", "hide-others", addr])), "⌥ ⌘ H"))
        if minimized_any:
            self.append(_menu_row("Show All",
                                  lambda: close(lambda: spawn(["aurora-desktop", "window", "show-all"]))))
        self.append(Gtk.Separator())
        self.append(_menu_row(f"Quit {name}",
                              lambda: close(lambda: spawn(["aurora-desktop", "window", "quit-app", addr])), "⌘ Q"))
        targets = [c for c in clients if (c.get("class") == cls if cls else c["address"] == addr)]
        self.append(_menu_row(f"Force Quit {name}",
                              lambda: close(lambda: core.force_kill_app(targets)), "Hold ⌘ Q"))


def build_screenshot_menu(app):
    """⇧⌘5 Screenshot toolbar popup."""
    close = lambda after=None: app.popups["--screenshot"].dismiss(after=after)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
    head = Gtk.Box(spacing=8, css_classes=["header"])
    head.append(Gtk.Image(icon_name="camera-photo-symbolic"))
    head.append(Gtk.Label(label="Screenshot", xalign=0, hexpand=True))
    box.append(head)
    box.append(Gtk.Separator())
    for entry in (
        ("Capture Entire Screen", "full", "⇧ ⌘ 3"),
        ("Capture Active Window", "window", ""),
        ("Capture Selected Area", "area", "⇧ ⌘ 4"),
        None,
        ("Copy Screen to Clipboard", "full-clip", "⌃ ⇧ ⌘ 3"),
        ("Copy Area to Clipboard", "area-clip", "⌃ ⇧ ⌘ 4"),
    ):
        if entry is None:
            box.append(Gtk.Separator())
            continue
        label, mode, keys = entry
        box.append(_menu_row(
            label,
            lambda m=mode: close(lambda: GLib.timeout_add(140, lambda: (spawn(["aurora-desktop", "screenshot", m]), False)[1])),
            keys,
        ))
    return box


# --- Native Power Confirmation & Force Quit Modal Sheets ---------------------------

POWER_SPECS = {
    "shutdown": (
        "system-shutdown-symbolic",
        "Shut down this Mac?",
        "shut down",
        "Shut Down",
        "destructive",
    ),
    "restart": (
        "system-reboot-symbolic",
        "Restart this Mac?",
        "restart",
        "Restart",
        "primary",
    ),
    "logout": (
        "system-log-out-symbolic",
        "Log out of Aurora NixOS?",
        "log out",
        "Log Out",
        "primary",
    ),
}


class PowerSheet(Gtk.Box):
    """Native macOS-style confirmation dialog with live 60s countdown."""

    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, css_classes=["dialog-sheet"])
        self.close = close
        self.action = "shutdown"
        self.remaining = 60
        self.timer_id = 0

        top = Gtk.Box(spacing=14)
        self.icon = Gtk.Image(pixel_size=40, valign=Gtk.Align.START)
        top.append(self.icon)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        self.heading = Gtk.Label(xalign=0, css_classes=["sheet-title"])
        self.body = Gtk.Label(xalign=0, wrap=True, max_width_chars=38,
                              css_classes=["sheet-body", "numeric"])
        text.append(self.heading)
        text.append(self.body)
        top.append(text)
        self.append(top)

        btns = Gtk.Box(spacing=8, halign=Gtk.Align.END, margin_top=4)
        self.cancel_btn = Gtk.Button(label="Cancel", css_classes=["dialog-btn"], has_frame=False)
        self.cancel_btn.connect("clicked", lambda *_: self.cancel())
        self.confirm_btn = Gtk.Button(label="Shut Down", css_classes=["dialog-btn", "destructive"], has_frame=False)
        self.confirm_btn.connect("clicked", lambda *_: self.confirm())
        btns.append(self.cancel_btn)
        btns.append(self.confirm_btn)
        self.append(btns)

    def configure(self, action):
        self._stop_timer()
        self.action = action
        icon_name, heading, _verb, btn_label, style = POWER_SPECS[self.action]
        self.icon.set_from_icon_name(icon_name)
        self.heading.set_label(heading)
        self.confirm_btn.set_label(btn_label)
        self.confirm_btn.set_css_classes(["dialog-btn", style])
        self.remaining = 60
        self._update_label()
        self.deadline = time.monotonic() + 60
        self.timer_id = GLib.timeout_add(1000, self._tick)

    def _update_label(self):
        verb = POWER_SPECS[self.action][2]
        s = "second" if self.remaining == 1 else "seconds"
        self.body.set_label(
            f"If you do nothing, this Mac will {verb} automatically in {self.remaining} {s}."
        )

    def _tick(self):
        self.remaining = math.ceil(self.deadline - time.monotonic())
        if self.remaining <= 0:
            self.timer_id = 0
            self.confirm()
            return False
        self._update_label()
        return True

    def _stop_timer(self):
        if self.timer_id:
            GLib.source_remove(self.timer_id)
            self.timer_id = 0

    def cancel(self):
        self._stop_timer()
        self.close()

    def confirm(self):
        self._stop_timer()
        act = self.action
        self.close(after=lambda: spawn(["aurora-desktop", "power", act, "--now"]))

    def on_key(self, keyval, _state):
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self.cancel_btn.has_focus():
                self.cancel()
            else:
                self.confirm()
            return True
        if keyval == Gdk.KEY_Escape:
            self.cancel()
            return True
        return False


class ForceQuitSheet(Gtk.Box):
    """macOS ⌥⌘Esc 'Force Quit Applications' dialog."""

    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["dialog-sheet"])
        self.close = close
        self.apps = []

        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        head.append(Gtk.Label(label="Force Quit Applications", xalign=0, css_classes=["sheet-title"]))
        head.append(Gtk.Label(
            label="If an app doesn’t respond for a while, select its name and click Force Quit.",
            xalign=0, wrap=True, max_width_chars=42, css_classes=["sheet-body"],
        ))
        self.append(head)

        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["fq-list"])
        self.listbox.connect("row-selected", lambda _lb, row: self.kill_btn.set_sensitive(row is not None))
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                    min_content_height=180, max_content_height=260,
                                    propagate_natural_height=True)
        scroll.set_child(self.listbox)
        self.append(scroll)

        btns = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        self.cancel_btn = Gtk.Button(label="Cancel", css_classes=["dialog-btn"], has_frame=False)
        self.cancel_btn.connect("clicked", lambda *_: self.close())
        self.kill_btn = Gtk.Button(label="Force Quit", css_classes=["dialog-btn", "destructive"],
                                   has_frame=False, sensitive=False)
        self.kill_btn.connect("clicked", lambda *_: self.force_selected())
        btns.append(self.cancel_btn)
        btns.append(self.kill_btn)
        self.append(btns)

    def refresh(self):
        while (child := self.listbox.get_first_child()):
            self.listbox.remove(child)
        clients = [c for c in (core.hyprctl_json("clients") or []) if c.get("mapped") and c.get("class")]
        clients.sort(key=lambda c: c.get("focusHistoryID", 9999))
        grouped = {}
        for c in clients:
            cls = c["class"]
            if cls in ("dev.aurora.ControlCenter", "dev.aurora.Launchpad"):
                continue
            g = grouped.setdefault(cls, {"cls": cls, "windows": [], "title": c.get("title") or ""})
            g["windows"].append(c)
        self.apps = list(grouped.values())
        if not self.apps:
            empty = Gtk.Label(label="No applications are currently open.", css_classes=["sheet-body"],
                              margin_top=24, margin_bottom=24)
            row = Gtk.ListBoxRow(child=empty, selectable=False, activatable=False)
            self.listbox.append(row)
            self.kill_btn.set_sensitive(False)
            return
        for entry in self.apps:
            box = Gtk.Box(spacing=10)
            box.append(ui.app_image(entry["cls"], size=28))
            name = core.friendly_app_name(entry["cls"], entry["title"])
            box.append(Gtk.Label(label=name, xalign=0, hexpand=True, css_classes=["title"]))
            if len(entry["windows"]) > 1:
                box.append(Gtk.Label(label=f"{len(entry['windows'])} windows", css_classes=["dim", "sheet-body"]))
            row = Gtk.ListBoxRow(child=box, css_classes=["fq-row"])
            row.app_entry = entry
            self.listbox.append(row)
        first = self.listbox.get_row_at_index(0)
        if first:
            self.listbox.select_row(first)

    def force_selected(self):
        row = self.listbox.get_selected_row()
        entry = getattr(row, "app_entry", None) if row else None
        if not entry:
            return
        self.close(after=lambda: core.force_kill_app(entry["windows"]))

    def on_key(self, keyval, _state):
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self.cancel_btn.has_focus():
                self.close()
            else:
                self.force_selected()
            return True
        return False


# --- Non-intrusive Live HUD Overlay (Hold-⌘Q, ⌘Tab Switcher, OSD) -----------------

class _HudStage(Gtk.Widget):
    """Scale and fade on the display frame clock, leaving room for shadows."""

    def __init__(self, card):
        super().__init__()
        self.card = card
        card.set_parent(self)
        self.progress = 0.0
        self.bottom = False
        self._w = 0
        self._h = 0

    def do_measure(self, orientation, for_size):
        return self.card.measure(orientation, for_size)

    def do_size_allocate(self, width, height, baseline):
        self._w, self._h = width, height
        self.card.allocate(width, height, baseline, None)

    def do_snapshot(self, snapshot):
        p = self.progress
        if p == 1:
            self.snapshot_child(self.card, snapshot)
            return
        sc = 0.95 + 0.05 * p
        rem = 1.0 - p
        dy = (8.0 if self.bottom else 4.0) * rem
        alpha = motion.opacity(p)
        cx, cy = self._w / 2, self._h / 2
        snapshot.save()
        snapshot.push_opacity(alpha)
        snapshot.translate(Graphene.Point().init(cx, cy + dy))
        snapshot.scale(max(0.1, sc), max(0.1, sc))
        snapshot.translate(Graphene.Point().init(-cx, -cy))
        self.snapshot_child(self.card, snapshot)
        snapshot.pop()
        snapshot.restore()


class LiveHud(Gtk.ApplicationWindow):
    """Focus-free, click-through overlay HUD for Hold-⌘Q, ⌘Tab Switcher and OSD pills."""

    def __init__(self, app):
        super().__init__(application=app, decorated=False, css_classes=["aurora-hud"])
        self.set_can_target(False)
        Layer.init_for_window(self)
        Layer.set_namespace(self, "aurora-notification")
        Layer.set_layer(self, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
        Layer.set_exclusive_zone(self, -1)

        # Margins around `.hud-card` keep the 46px elevation shadow from clipping at surface edges.
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                            margin_top=28, margin_bottom=36, margin_start=36, margin_end=36,
                            css_classes=["hud-card"])
        self.card.set_can_target(False)
        self.stage = _HudStage(self.card)
        self.set_child(self.stage)
        self.connect("map", self._make_click_through)

        self.anim = motion.Spring(self.stage, self._anim_step, self._anim_done)
        self.meter = None
        self.kind = None
        self.tiles = {}
        self.hide_timer = 0
        self.closing = False
        self.cmdq_press_seq = 0
        self.cmdq_released_seq = 0
        self.switcher_seq = 0
        self.switcher_hidden_seq = 0
        self.last_osd_ts = 0.0
        self.cmdq_tick = None

    def _make_click_through(self, *_):
        try:
            import cairo
            surf = self.get_surface()
            if surf:
                surf.set_input_region(cairo.Region())
        except Exception:
            pass

    def _anim_step(self, value):
        self.stage.progress = value
        self.stage.queue_draw()

    def _anim_done(self):
        if self.closing:
            self.closing = False
            self.set_visible(False)
            self._clear_card()

    def _clear_card(self):
        if self.meter:
            self.meter.stop()
            self.meter = None
        if self.cmdq_tick is not None:
            self.stage.remove_tick_callback(self.cmdq_tick)
            self.cmdq_tick = None
        self.tiles.clear()
        self.kind = None
        while (child := self.card.get_first_child()):
            self.card.remove(child)

    def _cancel_hide(self):
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
            self.hide_timer = 0

    def _present_at(self, bottom=False):
        s = core.load()
        monitor, _mx, _my = popup.focused_monitor()
        Layer.set_monitor(self, monitor)
        Layer.set_anchor(self, Layer.Edge.BOTTOM, bottom)
        Layer.set_anchor(self, Layer.Edge.TOP, False)
        Layer.set_anchor(self, Layer.Edge.LEFT, False)
        Layer.set_anchor(self, Layer.Edge.RIGHT, False)
        Layer.set_margin(self, Layer.Edge.BOTTOM, 64 if bottom else 0)
        self.stage.bottom = bottom
        self.closing = False
        if not self.get_visible():
            self.present()
            self._make_click_through()
        self.anim.move(1.0, ui.SPRINGS["hud"], s)

    def hide_after(self, ms=900):
        self._cancel_hide()
        self.hide_timer = GLib.timeout_add(ms, self._begin_fade_out)

    def _begin_fade_out(self):
        self.hide_timer = 0
        if not self.get_visible():
            return False
        self.closing = True
        self.anim.move(0.0, ui.SPRINGS["dismiss"], core.load())
        return False

    def cmdq_press(self, cls, seq):
        # Hyprland alone decides whether the chord stayed held. This is a
        # visual countdown, with no process lookup or IPC on each frame.
        if seq <= max(self.cmdq_released_seq, self.cmdq_press_seq):
            return
        self.cmdq_press_seq = seq
        self._clear_card()
        self.kind = "cmdq"
        self.card.set_css_classes(["hud-card"])
        row = Gtk.Box(spacing=12, valign=Gtk.Align.CENTER)
        row.append(ui.app_image(cls, size=36))
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        col.append(Gtk.Label(label=f"Hold ⌘Q to Force Quit {core.friendly_app_name(cls)}",
                             xalign=0, css_classes=["hud-title"]))
        col.append(Gtk.Label(label="Release to cancel force quit", xalign=0, css_classes=["hud-sub"]))
        row.append(col)
        self.card.append(row)
        bar = Gtk.ProgressBar(css_classes=["hud-meter", "danger"])
        bar.set_size_request(280, -1)
        self.card.append(bar)
        self._present_at()
        start = GLib.get_monotonic_time()

        def countdown(_widget, clock):
            fraction = (clock.get_frame_time() - start) / 670_000
            bar.set_fraction(max(0, min(1, fraction)))
            if fraction >= 1:
                self.cmdq_tick = None
                return False
            return True

        self.cmdq_tick = self.stage.add_tick_callback(countdown)
        self.hide_after(900)

    def cmdq_release(self, seq):
        self.cmdq_released_seq = max(self.cmdq_released_seq, seq)
        if self.kind == "cmdq" and seq >= self.cmdq_press_seq:
            self.hide_after(1)

    def show_switcher(self, items, selected_address, seq=0):
        if self.kind == "cmdq" or seq <= max(self.switcher_hidden_seq, self.switcher_seq):
            return
        self.switcher_seq = seq
        index = next((i for i, item in enumerate(items) if item["address"] == selected_address), None)
        if index is None:
            return
        # Keep the selected app visible even when the row has more than nine.
        start = max(0, min(index - 4, len(items) - 9))
        page = items[start:start + 9]
        if list(self.tiles) != [item["address"] for item in page]:
            self._clear_card()
            self.kind = "switcher"
            self.card.set_css_classes(["hud-card"])
            row = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
            for item in page:
                tile = Gtk.Box(css_classes=["switcher-tile"])
                tile.append(ui.app_image(item["class"], size=48))
                self.tiles[item["address"]] = tile
                row.append(tile)
            self.card.append(row)
            self.switcher_label = Gtk.Label(halign=Gtk.Align.CENTER, css_classes=["hud-title"],
                                            width_chars=16, max_width_chars=24, ellipsize=Pango.EllipsizeMode.END)
            self.card.append(self.switcher_label)
            self._present_at()
        elif self.closing:
            self._present_at()
        for addr, tile in self.tiles.items():
            if addr == selected_address:
                tile.add_css_class("selected")
            else:
                tile.remove_css_class("selected")
        self.switcher_label.set_label(core.friendly_app_name(items[index]["class"]))
        self.hide_after(5000)

    def hide_switcher(self, seq=0):
        self.switcher_hidden_seq = max(self.switcher_hidden_seq, seq)
        if self.kind == "switcher" and seq >= self.switcher_seq:
            self.hide_after(1)

    def show_osd(self, kind, value=0.0, muted=False, label="", ts=0.0):
        if self.kind in ("cmdq", "switcher") and not self.closing:
            return
        if ts and ts < self.last_osd_ts:
            return
        if ts:
            self.last_osd_ts = ts
        if kind == "volume":
            icon = ("audio-volume-muted-symbolic" if muted or value <= 0 else
                    "audio-volume-low-symbolic" if value < 34 else
                    "audio-volume-medium-symbolic" if value < 68 else "audio-volume-high-symbolic")
        elif kind == "brightness":
            icon = "display-brightness-symbolic"
        elif kind == "mic":
            icon = "microphone-sensitivity-muted-symbolic" if muted else "audio-input-microphone-symbolic"
        else:
            icon = "notifications-disabled-symbolic"
        fraction = 0 if muted else max(0, min(1, value / 100))
        # Keep the same row, digit width and in-flight velocity on key repeat.
        if self.kind != kind:
            self._clear_card()
            self.kind = kind
            self.card.set_css_classes(["hud-card", "compact"])
            row = Gtk.Box(spacing=12, valign=Gtk.Align.CENTER)
            self.osd_icon = Gtk.Image(pixel_size=20)
            row.append(self.osd_icon)
            if kind in ("volume", "brightness"):
                bar = Gtk.ProgressBar(css_classes=["hud-meter"], valign=Gtk.Align.CENTER)
                bar.set_size_request(150, -1)
                bar.set_fraction(fraction)
                row.append(bar)
                self.meter = motion.Spring(bar, lambda v: bar.set_fraction(max(0, min(1, v))), value=fraction)
            self.osd_label = Gtk.Label(width_chars=6, xalign=1, css_classes=["hud-sub"])
            row.append(self.osd_label)
            self.card.append(row)
            self._present_at(bottom=True)
        elif self.closing:
            self._present_at(bottom=True)
        self.osd_icon.set_from_icon_name(icon)
        if self.meter:
            self.meter.move(fraction, ui.SPRINGS["meter"], core.load())
            label = "Muted" if muted else f"{round(value)}%"
        self.osd_label.set_label(label or "Focus")
        self.hide_after(1050)


# --- the app ------------------------------------------------------------------------

MENUS = {"--wifi": WifiMenu, "--bluetooth": BluetoothMenu, "--sound": SoundMenu}


class ControlCenterApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.popups = {}
        self.center = None
        self.hud = None
        self._sock = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.style_monitor = ui.start_app(css)
        self.hold()  # stay running so every menu, dialog and HUD opens instantaneously
        t = core.theme()
        if core.load()["controlCenter"]["enabled"]:
            self.center = notifications.Center(self)
        self.hud = LiveHud(self)

        self.cc = ControlCenter(close=lambda after=None: self.popups["cc"].dismiss(after=after), center=self.center)
        self.popups["cc"] = popup.Popup(self, self.cc, width=t["panelWidth"])

        self.popups["--menu"] = popup.Popup(self, build_system_menu(self), width=246, menu_keys=True)

        self.app_menu = ActiveAppMenu(self)
        self.popups["--app-menu"] = popup.Popup(self, self.app_menu, width=264, menu_keys=True)

        self.popups["--screenshot"] = popup.Popup(self, build_screenshot_menu(self), width=264, menu_keys=True)

        self.power_sheet = PowerSheet(close=lambda after=None: self.popups["--power"].dismiss(after=after))
        self.popups["--power"] = popup.Popup(self, self.power_sheet, width=400,
                                              on_key=self.power_sheet.on_key, on_dismiss=self.power_sheet._stop_timer)

        self.fq_sheet = ForceQuitSheet(close=lambda after=None: self.popups["--force-quit"].dismiss(after=after))
        self.popups["--force-quit"] = popup.Popup(self, self.fq_sheet, width=420, on_key=self.fq_sheet.on_key)

        self.menus = {}
        for flag, kind in MENUS.items():
            menu = kind(close=lambda after=None, f=flag: self.popups[f].dismiss(after=after))
            self.menus[flag] = menu
            self.popups[flag] = popup.Popup(self, menu, width=t["panelWidth"])

        self._start_socket_server()

    def _start_socket_server(self):
        """Receive local key and HUD events without GApplication startup."""
        try:
            core.CC_SOCKET.parent.mkdir(parents=True, exist_ok=True)
            core.CC_SOCKET.unlink(missing_ok=True)
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(str(core.CC_SOCKET))
            os.chmod(core.CC_SOCKET, 0o600)
            srv.listen(16)
            self._sock = srv
        except OSError:
            return

        def loop():
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    break
                with conn:
                    conn.settimeout(0.35)
                    data = bytearray()
                    try:
                        while len(data) < 131072 and (chunk := conn.recv(4096)):
                            data.extend(chunk)
                            if data.endswith(b"\n"):
                                break
                    except OSError:
                        continue
                    for line in data.decode("utf-8", errors="replace").splitlines():
                        if not line.strip():
                            continue
                        try:
                            msg = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(msg, dict):
                            GLib.idle_add(lambda m=msg: (self._handle_ipc(m), False)[1])

        threading.Thread(target=loop, daemon=True).start()

    def _handle_ipc(self, msg):
        op = msg.get("op")
        if op == "cmdq_press":
            self.hud.cmdq_press(msg.get("class", ""), msg.get("seq", 0))
        elif op == "cmdq_release":
            self.hud.cmdq_release(msg.get("seq", 0))
        elif op == "switcher_show":
            self.hud.show_switcher(msg.get("items") or [], msg.get("selected") or "", msg.get("seq", 0))
        elif op == "switcher_hide":
            self.hud.hide_switcher(msg.get("seq", 0))
        elif op == "osd":
            self.hud.show_osd(msg.get("kind", ""), float(msg.get("value", 0)),
                              bool(msg.get("muted", False)), msg.get("label", ""),
                              float(msg.get("ts", 0)))
        elif op == "power":
            self.open_power(msg.get("action"))
        elif op == "force_quit":
            self.open_force_quit()
        elif op == "menu":
            self._open("--menu", popup.bar_logo(), "top-left")
        elif op == "app_menu":
            self._open("--app-menu", popup.bar_app(), "top-left")
        elif op == "screenshot":
            self._open("--screenshot", popup.screen_center(), "center")

    def _dismiss_others(self, keep):
        for k, p in self.popups.items():
            if k != keep:
                p.dismiss()

    def open_power(self, action):
        if action not in POWER_SPECS:
            return
        self._dismiss_others("--power")
        self.power_sheet.configure(action)
        self.popups["--power"].show_at(popup.screen_center(), "center")
        self.power_sheet.confirm_btn.grab_focus()

    def open_force_quit(self):
        self._dismiss_others("--force-quit")
        self.fq_sheet.refresh()
        self.popups["--force-quit"].show_at(popup.screen_center(), "center")
        self.fq_sheet.listbox.grab_focus()

    def _open(self, key, anchor, origin):
        self._dismiss_others(key)
        p = self.popups[key]
        if not p.get_visible() or p.closing:
            if key == "cc":
                self.cc.refresh()
                if self.center:
                    for watch in self.center.watchers:
                        watch()
            elif key == "--app-menu":
                self.app_menu.rebuild()
            elif key in self.menus:
                self.menus[key].refresh()
        p.toggle_at(anchor, origin)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--gapplication-service" in args:
            return 0
        if "--dnd" in args:
            if self.center:
                idx = args.index("--dnd")
                want = args[idx + 1] if len(args) > idx + 1 else "toggle"
                new_state = not self.center.dnd if want == "toggle" else want == "on"
                self.center.set_dnd(new_state)
                self.hud.show_osd("dnd", label="Do Not Disturb On" if new_state else "Do Not Disturb Off")
            return 0
        if "--power" in args:
            idx = args.index("--power")
            act = args[idx + 1] if len(args) > idx + 1 else None
            self.open_power(act)
            return 0
        if "--force-quit" in args:
            self.open_force_quit()
            return 0
        if "--app-menu" in args:
            self._open("--app-menu", popup.bar_app(), "top-left")
        elif "--screenshot" in args:
            self._open("--screenshot", popup.screen_center(), "center")
        elif "--menu" in args:
            self._open("--menu", popup.bar_logo(), "top-left")
        elif any(a in MENUS for a in args):
            self._open(next(a for a in args if a in MENUS), popup.bar_pointer(), "top-center")
        else:
            self._open("cc", popup.bar_corner(), "top-right")
        return 0


def main():
    sys.exit(ControlCenterApp().run(sys.argv))
