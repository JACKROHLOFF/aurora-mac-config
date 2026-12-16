"""Control Center and the menu-bar menus: small cards that grow out of the menu bar.

    aurora-controlcenter              open or close Control Center (top-right corner)
    aurora-controlcenter --menu       open or close the  menu (under the logo)
    aurora-controlcenter --app-menu   the menu of the app you're using (under its name)
    aurora-controlcenter --wifi       the Wi-Fi menu, under the pointer
    aurora-controlcenter --bluetooth  the Bluetooth menu
    aurora-controlcenter --sound      the Sound menu
    aurora-controlcenter --dnd on|off Do Not Disturb

Control Center has Wi-Fi, Bluetooth and Do Not Disturb, the display and
sound sliders, what's playing, and your notifications underneath. With the
Control Center turned on in settings, this app is also the desktop's
notification service (notifications.py). It talks to the same services
Settings does (nmcli, bluetoothctl, wpctl, brightnessctl, playerctl) and
stays running in the background so everything opens instantly.
"""

import sys

from . import ui  # noqa: F401  (must come before Gtk: it sets up layer-shell)
from . import core, notifications, popup  # noqa: E402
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
.cc .on .bubble {{ background: @accent; color: @accentText; }}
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
.menu .app-title {{ min-height: {t['control']}px; padding: 0 {sp['sm']}px; }}
.menu .shortcut {{ color: @overlay; }}
.menu .row:hover .shortcut {{ color: @accentText; }}

/* Wi-Fi, Bluetooth and Sound menus, like macOS: a title with a switch,
   then rows with a round icon that's the accent colour when in use. */
.menu .header {{ min-height: {t['control']}px; padding: {sp['xs']}px {sp['sm']}px; }}
.menu .header label {{ font-weight: 600; }}
.menu .heading {{ color: @subtext; font-size: {t['fontSize'] - 2}px; font-weight: 600; margin: {sp['xs']}px {sp['sm']}px 0; }}
.menu .item {{ padding: {sp['xs'] // 2}px {sp['xs']}px; }}
.menu .item .bubble {{
  min-width: {t['control'] - sp['xs']}px; min-height: {t['control'] - sp['xs']}px; border-radius: 99px;
  background: @surfaceHigh; color: @text;
}}
.menu .item.on .bubble {{ background: @accent; color: @accentText; }}
.menu .item:hover .bubble {{ background: alpha(@accentText, 0.25); color: @accentText; }}
.menu .item .dim {{ color: @overlay; }}
.menu .item:hover .dim {{ color: @accentText; }}
.menu .quiet {{ color: @overlay; padding: {sp['xs']}px {sp['sm']}px; }}
.menu scale {{ margin: 0 {sp['xs']}px; }}
.menu scale trough {{ background: @surfaceHigh; border-radius: 99px; min-height: 6px; }}
.menu scale highlight {{ background: @text; border-radius: 99px; }}
.menu scale slider {{ background: @text; border-radius: 99px; min-width: 16px; min-height: 16px; margin: -5px; box-shadow: none; }}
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
    b = run(["brightnessctl", "-m"]).strip().split(",")
    brightness = float(b[3].rstrip("%")) if len(b) > 3 else 50.0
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
    def __init__(self, close, center):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["cc"])
        self.close = close
        self.center = center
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

        # Notifications, newest first, under the controls.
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
        ui.in_background(read_state, self._show)

    def _show(self, s):
        self.s = s
        s["dnd"] = self.center.dnd if self.center else False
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
        if what == "dnd":
            if self.center:
                self.center.set_dnd(on)
            self._show(self.s)
            return
        # Show the change at once; the service catches up in the background.
        self.s[key] = on
        self._show(self.s)
        ui.in_background(lambda: ok(["aurora-desktop", "switch", what, "on" if on else "off"], timeout=10) and None,
                         lambda _r: GLib.timeout_add(800, self._later))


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
        # Grows with the list up to a panel's width tall, then scrolls.
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                    max_content_height=t["panelWidth"])
        scroll.set_child(self.list)
        self.append(scroll)
        self.empty = Gtk.Label(label="No Notifications", css_classes=["empty"])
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
#
# Clicking one of these icons in the menu bar opens a small menu under it,
# like macOS: a switch at the top, what's nearby, and a way to Settings.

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
    """A row with a round icon (accent when `on`), a name and maybe a small icon after it."""
    row = Gtk.Button(css_classes=["row", "item"] + (["on"] if on else []), has_frame=False)
    box = Gtk.Box(spacing=8)
    box.append(Gtk.Image(icon_name=icon, css_classes=["bubble"]))
    box.append(Gtk.Label(label=label, xalign=0, hexpand=True, ellipsize=3))
    if suffix:
        box.append(Gtk.Image(icon_name=suffix, css_classes=["dim"]))
    row.set_child(box)
    row.connect("clicked", lambda *_: on_click())
    return row


def _settings_row(label, page, close):
    row = Gtk.Button(css_classes=["row"], has_frame=False)
    row.set_child(Gtk.Label(label=label, xalign=0))
    row.connect("clicked", lambda *_: (close(), spawn(["aurora-settings", "--page", page])))
    return row


class _Menu(Gtk.Box):
    """A menu that rebuilds its middle part from state read on a thread."""

    title = ""
    settings = ("", "")

    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
        self.close = close
        self.quiet = False  # True while we set the switch ourselves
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
        ui.in_background(self.read, self._fill)

    def _toggled(self, on):
        if not self.quiet:
            self.toggle(on)

    def _later(self, ms=1500):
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
            return self.note("Wi-Fi is off")
        if not s["nets"]:
            return self.note("Looking for networks…")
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
            # A new network with a password: Settings asks for it.
            self.close()
            spawn(["aurora-settings", "--page", "wifi"])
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
            return self.note("Bluetooth is off")
        if not s["devices"]:
            return self.note("No devices yet")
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
                             lambda v: ok(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v / 100:.2f}"]))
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
                                   lambda i=nid: (ok(["wpctl", "set-default", i]), self.refresh())))


# --- the  menu --------------------------------------------------------------------

MENU = [
    ("About PoppyOS", ["aurora-settings", "--page", "about"], ""),
    None,
    ("System Settings…", ["aurora-settings"], "⌘ ,"),
    ("App Library", ["aurora-launchpad"], "⌘ Space"),
    None,
    ("Sleep", ["aurora-desktop", "power", "sleep"], ""),
    ("Lock Screen", ["aurora-desktop", "lock"], "⌃ ⌘ Q"),
    None,
    ("Restart…", ["aurora-desktop", "power", "restart"], ""),
    ("Shut Down…", ["aurora-desktop", "power", "shutdown"], ""),
    ("Log Out…", ["aurora-desktop", "power", "logout"], "⇧ ⌘ Q"),
]


def _menu_row(label, keys, on_click, check=False):
    """A menu row: its name, a ✓ if it's the current one, and its shortcut."""
    row = Gtk.Button(css_classes=["row"], has_frame=False)
    inside = Gtk.Box(spacing=24)
    inside.append(Gtk.Label(label=("✓  " if check else "") + label, xalign=0, hexpand=True,
                            ellipsize=3, max_width_chars=32))
    if keys:
        inside.append(Gtk.Label(label=keys, css_classes=["shortcut"]))
    row.set_child(inside)
    row.connect("clicked", lambda *_: on_click())
    return row


def _fill_menu(box, items, close):
    """items: (label, command, shortcut), or None for a line between groups."""
    for item in items:
        if item is None:
            box.append(Gtk.Separator())
        else:
            label, cmd, keys = item
            box.append(_menu_row(label, keys, lambda c=cmd: (close(), spawn(c))))


def apple_menu(close):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
    _fill_menu(box, MENU, close)
    return box


class AppMenu(Gtk.Box):
    """The menu under the app's name in the menu bar, like macOS's app menu:
    the app's settings, hiding, its windows (to bring one forward) and quitting."""

    def __init__(self, close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
        self.close = close

    def fill(self, active):
        while child := self.get_first_child():
            self.remove(child)
        cls, addr = active.get("class") or "", active["address"]
        name = core.app_name(cls)
        app = lambda action: ["aurora-desktop", "app", action, addr]
        win = lambda action, a=addr: ["aurora-desktop", "window", action, a]
        title = Gtk.Label(label=name, xalign=0, css_classes=["title", "app-title"])
        self.append(title)
        _fill_menu(self, [
            ("New Window", app("new-window"), "⌘ N"),
            ("Settings…", app("settings"), "⌘ ,"),
            None,
            (f"Hide {name}", app("hide"), "⌘ H"),
            ("Hide Others", app("hide-others"), "⌥ ⌘ H"),
            ("Show All", app("show-all"), ""),
            None,
            ("Minimize", win("minimize"), "⌘ M"),
            ("Zoom", win("zoom"), "⌃ ⌘ F"),
            ("Close Window", win("close"), "⌘ W"),
        ], self.close)
        # Its windows, the current one ticked: click one to bring it forward.
        windows = [c for c in core.hyprctl_json("clients") or []
                   if c.get("class") == cls and c.get("mapped", True)]
        if len(windows) > 1:
            self.append(Gtk.Separator())
            for c in sorted(windows, key=lambda c: c.get("focusHistoryID", 0)):
                self.append(_menu_row(c.get("title") or name, "",
                                      lambda a=c["address"]: (self.close(), spawn(win("focus", a))),
                                      check=c["address"] == addr))
        self.append(Gtk.Separator())
        _fill_menu(self, [
            (f"Quit {name}", app("quit"), "⌘ Q"),
            (f"Force Quit {name}", app("force-quit"), "⌥ ⌘ Esc"),
        ], self.close)




# --- the app ------------------------------------------------------------------------

MENUS = {"--wifi": WifiMenu, "--bluetooth": BluetoothMenu, "--sound": SoundMenu}


class ControlCenterApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.popups = {}
        self.center = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        ui.start_app("panels")
        ui.install_css(css(core.on(core.theme(), "panels")))
        self.hold()  # stay running so the next open is instant
        t = core.theme()
        # Notifications are ours while Control Center is on; otherwise mako
        # shows them (aurora-desktop starts one or the other).
        if core.load()["controlCenter"]["enabled"]:
            self.center = notifications.Center(self)
        self.cc = ControlCenter(close=lambda: self.popups["cc"].dismiss(), center=self.center)
        self.popups["cc"] = popup.Popup(self, self.cc, width=t["panelWidth"])
        self.popups["--menu"] = popup.Popup(self, apple_menu(close=lambda: self.popups["--menu"].dismiss()), width=240)
        self.app_menu = AppMenu(close=lambda: self.popups["--app-menu"].dismiss())
        self.popups["--app-menu"] = popup.Popup(self, self.app_menu, width=t["panelWidth"] * 3 // 4)
        self.menus = {}
        for flag, kind in MENUS.items():
            menu = kind(close=lambda f=flag: self.popups[f].dismiss())
            self.menus[flag] = menu
            self.popups[flag] = popup.Popup(self, menu, width=t["panelWidth"])

    def _open(self, key, anchor, origin):
        for k, p in self.popups.items():
            if k != key:
                p.dismiss()
        p = self.popups[key]
        if not p.get_visible():
            if key == "cc":
                self.cc.refresh()
                if self.center:
                    for watch in self.center.watchers:
                        watch()  # "5m ago" stays true
            elif key in self.menus:
                self.menus[key].refresh()
        p.toggle_at(anchor, origin)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if "--gapplication-service" in args:
            return 0
        if "--dnd" in args:
            if self.center:
                want = args[args.index("--dnd") + 1] if len(args) > args.index("--dnd") + 1 else "toggle"
                self.center.set_dnd(not self.center.dnd if want == "toggle" else want == "on")
            return 0
        if "--menu" in args:
            self._open("--menu", popup.bar_logo(), "top-left")
        elif "--app-menu" in args:
            # Read the app before the menu takes the keyboard. No app in
            # front (an empty desktop): nothing to show.
            active = core.hyprctl_json("activewindow") or {}
            if not active.get("address") and not self.popups["--app-menu"].get_visible():
                return 0
            if active.get("address"):
                self.app_menu.fill(active)
            self._open("--app-menu", popup.bar_pointer(), "top-left")
        elif any(a in MENUS for a in args):
            self._open(next(a for a in args if a in MENUS), popup.bar_pointer(), "top-center")
        else:
            self._open("cc", popup.bar_corner(), "top-right")
        return 0


def main():
    sys.exit(ControlCenterApp().run(sys.argv))
