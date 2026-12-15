"""Settings: the Mac-style settings app.

Choices that last (Dock, Menu Bar, Appearance, Trackpad...) go into
settings.json and apply right away through `aurora-desktop refresh`. Things
that change all the time (Wi-Fi, Bluetooth, volume, brightness) talk straight
to their services on background threads. When the window closes, changes to settings.json are committed to git.
"""

import os
import re
import shlex
import subprocess
import sys
import threading
from pathlib import Path

from . import ui  # noqa: F401  (sets up GTK)
from . import core, motion  # noqa: E402

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "dev.aurora.Settings"

from .core import ok, run, spawn  # noqa: E402
from .ui import in_background  # noqa: E402


def _scale_hex(hexv, factor):
    rgb = [max(0, min(255, round(int(hexv[i:i + 2], 16) * factor))) for i in (0, 2, 4)]
    return "".join(f"{v:02x}" for v in rgb)


def settings_css(t):
    c = t["colors"]
    accents = core.defaults()["accents"]
    badges = "".join(
        f".nav-badge-{name.lower()} {{ background: linear-gradient(180deg, #{hexv}, #{_scale_hex(hexv, 0.82)}); }}\n"
        for name, hexv in accents.items()
    )
    return f"""
.nav-badge {{
  min-width: 24px;
  min-height: 24px;
  border-radius: 7px;
  color: @crust;
  -gtk-icon-size: 14px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.34), 0 1px 3px rgba(0, 0, 0, 0.24);
}}
{badges}
.swatch {{
  min-width: 26px; min-height: 26px; border-radius: 99px; padding: 0;
  border: 2px solid rgba(255, 255, 255, 0.12);
  transition: border-color {t['motion']['fast']} {t['motion']['curve']},
              box-shadow {t['motion']['fast']} {t['motion']['curve']};
}}
.swatch:hover {{ border-color: rgba(255, 255, 255, 0.55); }}
.swatch:checked {{
  border-color: #ffffff;
  box-shadow: 0 0 0 2px alpha(@accent, 0.45);
}}
.vibe-pill {{
  border-radius: 99px;
  padding: 4px 12px;
  font-weight: 500;
  font-size: {t['fontSize'] - 1}px;
}}
.wallpaper {{
  border-radius: {t['radiusSmall'] + 2}px;
  padding: 3px;
  border: 2px solid transparent;
  background: none;
  transition: border-color {t['motion']['fast']} {t['motion']['curve']};
}}
.wallpaper:hover {{ border-color: alpha(@surfaceHigh, 0.9); }}
.wallpaper:checked {{
  border-color: #{c['accent']};
  box-shadow: 0 4px 14px alpha(@accent, 0.25);
}}
.wallpaper picture {{ border-radius: {t['radiusSmall']}px; }}
.about-hero {{
  padding: 18px 12px 10px;
}}
.about-title {{
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.025em;
}}
.about-sub {{
  color: @subtext;
  font-size: {t['fontSize']}px;
}}
"""


# Curated multi-colour border & accent presets ("fun color artifacts").
COLOR_VIBES = [
    ("California Sunset", "fab387", "fab387", "f38ba8", True),
    ("Aurora Borealis", "94e2d5", "94e2d5", "cba6f7", True),
    ("Oceanic Glow", "7aa2f7", "7aa2f7", "94e2d5", True),
    ("Neon Berry", "cba6f7", "cba6f7", "f5c2e7", True),
    ("Clean Accent", None, None, None, False),
]


PAGES = [
    ("wifi", "Wi-Fi", "network-wireless-symbolic", "Blue"),
    ("bluetooth", "Bluetooth", "bluetooth-symbolic", "Blue"),
    ("sound", "Sound", "audio-volume-high-symbolic", "Pink"),
    ("displays", "Displays", "video-display-symbolic", "Blue"),
    None,
    ("desktop", "Desktop & Dock", "user-desktop-symbolic", "Teal"),
    ("menubar", "Menu Bar", "view-continuous-symbolic", "Teal"),
    ("datetime", "Date & Time", "preferences-system-time-symbolic", "Graphite"),
    ("appearance", "Appearance", "applications-graphics-symbolic", "Purple"),
    ("motion", "Animations", "media-playlist-shuffle-symbolic", "Purple"),
    ("notifications", "Notifications", "preferences-system-notifications-symbolic", "Red"),
    None,
    ("input", "Keyboard & Trackpad", "input-keyboard-symbolic", "Graphite"),
    ("lock", "Lock Screen", "system-lock-screen-symbolic", "Orange"),
    ("battery", "Battery", "battery-good-symbolic", "Green"),
    ("touchid", "Touch ID", "auth-fingerprint-symbolic", "Orange"),
    None,
    ("about", "About", "computer-symbolic", "Graphite"),
]


class SettingsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="System Settings", default_width=980, default_height=680)
        self.app = app
        self.s = core.load()
        self.pending_parts = set()
        self.changed = []
        self.refresh_source = 0
        self.built = {}

        self.toasts = Adw.ToastOverlay()
        self.banner = Adw.Banner(title="The battery limit needs your password to take effect.",
                                 button_label="Apply…", revealed=False)
        self.banner.connect("button-clicked", lambda *_: self.apply_system())

        # Sidebar
        self.sidebar = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.sidebar.set_header_func(self._separator)
        self.rows = {}
        for entry in PAGES:
            if entry is None:
                self._next_separated = True
                continue
            pid, title, icon, badge_color = entry
            box = Gtk.Box(spacing=11, margin_top=5, margin_bottom=5, margin_start=4)
            badge = Gtk.Image(icon_name=icon, valign=Gtk.Align.CENTER,
                              css_classes=["nav-badge", f"nav-badge-{badge_color.lower()}"])
            box.append(badge)
            box.append(Gtk.Label(label=title, xalign=0, valign=Gtk.Align.CENTER))
            row = Gtk.ListBoxRow(child=box)
            row.page_id = pid
            row.separated = getattr(self, "_next_separated", False)
            self._next_separated = False
            self.sidebar.append(row)
            self.rows[pid] = row
        self.sidebar.connect("row-selected", lambda _lb, row: row and self.show_page(row.page_id))

        side_view = Adw.ToolbarView()
        side_view.add_top_bar(ui.header_bar(show_title=False))
        side_view.set_content(Gtk.ScrolledWindow(child=self.sidebar, vexpand=True))
        side_page = Adw.NavigationPage(title="Settings", child=side_view)

        # Content
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=motion.duration(self.s, 130))
        content_view = Adw.ToolbarView()
        content_view.add_top_bar(ui.header_bar())
        content_view.add_top_bar(self.banner)
        content_view.set_content(self.stack)
        self.content_page = Adw.NavigationPage(title="Settings", child=content_view)

        split = Adw.NavigationSplitView(sidebar=side_page, content=self.content_page,
                                        min_sidebar_width=225, max_sidebar_width=265)
        self.toasts.set_child(split)
        self.set_content(self.toasts)
        self.connect("close-request", self._on_close)

    def _separator(self, row, before):
        row.set_header(Gtk.Separator(margin_top=6, margin_bottom=6) if before and row.separated else None)

    # -- navigation ------------------------------------------------------------

    def show_page(self, pid):
        if pid not in self.rows:
            pid = "wifi"
        if self.sidebar.get_selected_row() is not self.rows[pid]:
            self.sidebar.select_row(self.rows[pid])
            return
        if pid not in self.built:
            page = Adw.PreferencesPage()
            getattr(self, f"page_{pid}")(page)
            self.built[pid] = page
            self.stack.add_named(page, pid)
        self.stack.set_visible_child_name(pid)
        if pid == "bluetooth":
            self._scan()
        self.content_page.set_title(next(e[1] for e in PAGES if e and e[0] == pid))

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=3))

    # -- settings.json bindings -------------------------------------------------------

    def change(self, key, value, label=None):
        try:
            if core.get(self.s, key) == value:
                return
        except (KeyError, TypeError):
            pass
        core.set_value(key, value)
        self.s = core.load()
        self.stack.set_transition_duration(motion.duration(self.s, 130))
        self.changed.append(label or key)
        parts = core.parts_for(key)
        if "system" in parts:
            self.banner.set_revealed(True)
        self.pending_parts.update(p for p in parts if p != "system")
        if self.refresh_source:
            GLib.source_remove(self.refresh_source)
        self.refresh_source = GLib.timeout_add(220, self._refresh_now)

    def _refresh_now(self):
        self.refresh_source = 0
        if self.pending_parts:
            spawn(["aurora-desktop", "refresh", "--quiet", *sorted(self.pending_parts)])
            self.pending_parts.clear()
        return False

    def switch(self, group, title, key, subtitle=None):
        row = Adw.SwitchRow(title=title, subtitle=subtitle or "", active=bool(core.get(self.s, key)))
        row.connect("notify::active", lambda r, _p: self.change(key, r.get_active(), title))
        group.add(row)
        return row

    def choice(self, group, title, key, options, subtitle=None):
        labels = [o[0] for o in options]
        values = [o[1] for o in options]
        current = core.get(self.s, key)
        row = Adw.ComboRow(title=title, subtitle=subtitle or "", model=Gtk.StringList.new(labels))
        if current in values:
            row.set_selected(values.index(current))
        row.connect("notify::selected", lambda r, _p: self.change(key, values[r.get_selected()], title))
        group.add(row)
        return row

    def action(self, group, title, on_activate, subtitle=None, icon="go-next-symbolic"):
        row = Adw.ActionRow(title=title, subtitle=subtitle or "", activatable=True)
        row.add_suffix(Gtk.Image(icon_name=icon))
        row.connect("activated", lambda *_: on_activate())
        group.add(row)
        return row

    def ask(self, heading, body, fields, answer, ok_label="OK"):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        entries = []
        for label, secret in fields:
            e = Gtk.PasswordEntry(show_peek_icon=True, activates_default=True, placeholder_text=label) if secret \
                else Gtk.Entry(activates_default=True, placeholder_text=label)
            box.append(e)
            entries.append(e)
        dialog.set_extra_child(box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("ok", ok_label)
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")
        dialog.connect("response", lambda _d, r: r == "ok" and answer(*[e.get_text() for e in entries]))
        dialog.present(self)

    def clear(self, group, rows):
        for r in rows:
            group.remove(r)
        rows.clear()

    def slider(self, group, title, lo, hi, value, on_change, step=1, icon=None):
        row = Adw.ActionRow(title=title)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.set_value(value)
        scale.set_hexpand(True)
        scale.set_size_request(260, -1)
        scale.set_valign(Gtk.Align.CENTER)
        ui.bind_slider(scale, on_change)
        if icon:
            row.add_prefix(Gtk.Image(icon_name=icon))
        row.add_suffix(scale)
        group.add(row)
        return scale

    def group(self, page, title=None, description=None):
        g = Adw.PreferencesGroup(title=title or "", description=description or "")
        page.add(g)
        return g

    # -- Wi-Fi ---------------------------------------------------------------------

    def page_wifi(self, page):
        g = self.group(page)
        power = Adw.SwitchRow(title="Wi-Fi", active=True)
        quiet = {"on": True}
        g.add(power)

        self.wifi_group = self.group(page, "Networks")
        rescan = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                            tooltip_text="Look for networks")
        rescan.connect("clicked", lambda *_: self._load_networks(rescan=True))
        self.wifi_group.set_header_suffix(rescan)
        self.wifi_rows = []

        def sync_power():
            return run(["nmcli", "radio", "wifi"]).strip() == "enabled"

        def apply_power(on):
            quiet["on"] = True
            power.set_active(on)
            quiet["on"] = False

        in_background(sync_power, apply_power)

        def toggled(row, _p):
            if quiet["on"]:
                return
            want = "on" if row.get_active() else "off"
            in_background(
                lambda: ok(["nmcli", "radio", "wifi", want]),
                lambda _r: GLib.timeout_add(1200, lambda: (self._load_networks(), False)[1]),
            )

        power.connect("notify::active", toggled)

        other = self.group(page)
        self.action(other, "Join Other Network…", self._join_hidden, "For networks that don't broadcast their name",
                    icon="list-add-symbolic")

        self.details_group = self.group(page, "This Connection")
        self.details_rows = []
        self.saved_group = self.group(page, "Known Networks", "Networks this Mac joins automatically.")
        self.saved_rows = []
        self._load_networks()
        self._load_saved()

    def _load_networks(self, rescan=False):
        def work():
            return core.wifi_networks(rescan)

        def done(nets):
            for r in self.wifi_rows:
                self.wifi_group.remove(r)
            self.wifi_rows = []
            if not nets:
                r = Adw.ActionRow(title="No networks found", subtitle="Wi-Fi may be off")
                self.wifi_group.add(r)
                self.wifi_rows.append(r)
            for ssid, n in nets:
                sub = "Connected" if n["inuse"] else ("Secured" if n["security"] else "Open")
                r = Adw.ActionRow(title=GLib.markup_escape_text(ssid), subtitle=sub, activatable=not n["inuse"])
                r.add_prefix(Gtk.Image(icon_name=core.wifi_level(n["signal"])))
                if n["inuse"]:
                    r.add_suffix(Gtk.Image(icon_name="object-select-symbolic"))
                elif n["security"]:
                    r.add_suffix(Gtk.Image(icon_name="channel-secure-symbolic"))
                r.connect("activated", lambda _r, s=ssid, sec=bool(n["security"]): self._join(s, sec))
                self.wifi_group.add(r)
                self.wifi_rows.append(r)
        in_background(work, done)

    def _load_saved(self):
        def work():
            saved = [l.rsplit(":", 1)[0].replace("\\:", ":") for l in
                     run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"]).splitlines()
                     if l.endswith(":802-11-wireless")]
            dev = next((l.split(":")[0] for l in run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"]).splitlines()
                        if l.split(":")[1:2] == ["wifi"]), None)
            info = {}
            if dev:
                for l in run(["nmcli", "-t", "-f", "GENERAL.CONNECTION,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,GENERAL.HWADDR",
                              "device", "show", dev]).splitlines():
                    k, _, v = l.partition(":")
                    info.setdefault(k.split("[")[0], v.replace("\\:", ":"))
            return sorted(saved, key=str.lower), info

        def done(result):
            saved, info = result
            self.clear(self.saved_group, self.saved_rows)
            self.clear(self.details_group, self.details_rows)
            for title, key in (("Network", "GENERAL.CONNECTION"), ("IP address", "IP4.ADDRESS"),
                               ("Router", "IP4.GATEWAY"), ("DNS", "IP4.DNS"), ("Wi-Fi address", "GENERAL.HWADDR")):
                if info.get(key):
                    r = Adw.ActionRow(title=title, subtitle=info[key].split("/")[0], subtitle_selectable=True,
                                      css_classes=["property"])
                    self.details_group.add(r)
                    self.details_rows.append(r)
            self.details_group.set_visible(bool(self.details_rows))
            for name in saved:
                r = Adw.ActionRow(title=GLib.markup_escape_text(name))
                forget = Gtk.Button(label="Forget", valign=Gtk.Align.CENTER, css_classes=["flat"])
                forget.connect("clicked", lambda _b, n=name: self._forget(n))
                r.add_suffix(forget)
                self.saved_group.add(r)
                self.saved_rows.append(r)
            if not saved:
                r = Adw.ActionRow(title="None yet")
                self.saved_group.add(r)
                self.saved_rows.append(r)
        in_background(work, done)

    def _forget(self, name):
        dialog = Adw.AlertDialog(heading=f"Forget “{name}”?",
                                 body="This Mac won't join it automatically any more, and you'll need the password again.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("forget", "Forget")
        dialog.set_response_appearance("forget", Adw.ResponseAppearance.DESTRUCTIVE)

        def answer(_d, r):
            if r == "forget":
                in_background(lambda: ok(["nmcli", "connection", "delete", "id", name]),
                              lambda _r: (self.toast(f"Forgot {name}"), self._load_saved(), self._load_networks()))
        dialog.connect("response", answer)
        dialog.present(self)

    def _join_hidden(self):
        def answer(ssid, password):
            if not ssid.strip():
                return
            self.toast(f"Joining {ssid}…")
            cmd = ["nmcli", "dev", "wifi", "connect", ssid.strip(), "hidden", "yes"] + \
                (["password", password] if password else [])
            in_background(lambda: ok(cmd, timeout=45),
                          lambda res: (self.toast(f"Connected to {ssid}" if res.returncode == 0 else f"Couldn't join {ssid}"),
                                       self._load_networks(), self._load_saved()))
        self.ask("Join Other Network", "Type the network's exact name, and its password if it has one.",
                 [("Network name", False), ("Password (if any)", True)], answer, "Join")

    def _join(self, ssid, secured, password=None):
        self.toast(f"Joining {ssid}…")
        cmd = ["nmcli", "dev", "wifi", "connect", ssid] + (["password", password] if password else [])

        def done(res):
            if res.returncode == 0:
                self.toast(f"Connected to {ssid}")
                self._load_networks()
                self._load_saved()
            elif secured and password is None:
                self._ask_password(ssid)
            else:
                self.toast(f"Couldn't join {ssid}" + (": wrong password?" if password else ""))
        in_background(lambda: ok(cmd, timeout=45), done)

    def _ask_password(self, ssid):
        dialog = Adw.AlertDialog(heading=f"Join “{ssid}”", body="Enter the network's password.")
        entry = Gtk.PasswordEntry(show_peek_icon=True, activates_default=True)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("join", "Join")
        dialog.set_response_appearance("join", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("join")
        dialog.connect("response", lambda _d, resp: resp == "join" and self._join(ssid, True, entry.get_text()))
        dialog.present(self)

    # -- Bluetooth -----------------------------------------------------------------

    def page_bluetooth(self, page):
        g = self.group(page)
        power = Adw.SwitchRow(title="Bluetooth", active=True)
        quiet = {"on": True}
        g.add(power)
        self.bt_group = self.group(page, "My Devices")
        self.bt_rows = []

        in_background(
            lambda: "Powered: yes" in run(["bluetoothctl", "show"]),
            lambda on: (quiet.update(on=True), power.set_active(on), quiet.update(on=False)),
        )

        def toggled(row, _p):
            if quiet["on"]:
                return
            want = "on" if row.get_active() else "off"
            in_background(lambda: ok(["bluetoothctl", "power", want]), lambda _r: self._load_devices())

        power.connect("notify::active", toggled)

        self.near_group = self.group(page, "Nearby Devices",
                                     "Put headphones, a keyboard or a mouse in pairing mode and it appears here.")
        spinner = Adw.Spinner(visible=False)
        self.near_group.set_header_suffix(spinner)
        self.near_spinner = spinner
        self.near_rows = []
        self.scanning = False
        self._load_devices()

    def _load_devices(self):
        def work():
            devices = []
            for line in run(["bluetoothctl", "devices", "Paired"]).splitlines():
                parts = line.split(" ", 2)
                if len(parts) == 3 and parts[0] == "Device":
                    info = run(["bluetoothctl", "info", parts[1]])
                    devices.append((parts[1], parts[2], "Connected: yes" in info,
                                    (re.search(r"Icon: (\S+)", info) or [None, "bluetooth"])[1]))
            return devices

        def done(devices):
            for r in self.bt_rows:
                self.bt_group.remove(r)
            self.bt_rows = []
            if not devices:
                r = Adw.ActionRow(title="No devices yet", subtitle="Pair one from Nearby Devices below")
                self.bt_group.add(r)
                self.bt_rows.append(r)
            for mac, name, connected, icon in devices:
                r = Adw.ActionRow(title=GLib.markup_escape_text(name),
                                  subtitle="Connected" if connected else "Not connected", activatable=True)
                r.add_prefix(Gtk.Image(icon_name=f"{icon}-symbolic"))
                action = "disconnect" if connected else "connect"
                r.add_suffix(Gtk.Label(label="Disconnect" if connected else "Connect", css_classes=["dim-label"]))
                forget = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                                    tooltip_text="Forget this device")
                forget.connect("clicked", lambda _b, m=mac, n=name: self._bt_forget(m, n))
                r.add_suffix(forget)
                r.connect("activated", lambda _r, m=mac, a=action, n=name: self._bt(a, m, n))
                self.bt_group.add(r)
                self.bt_rows.append(r)
        in_background(work, done)

    def _scan(self):
        if self.scanning or not self.get_visible() or self.stack.get_visible_child_name() != "bluetooth":
            return
        self.scanning = True
        self.near_spinner.set_visible(True)

        def work():
            run(["bluetoothctl", "--timeout", "8", "scan", "on"], timeout=12)
            paired = {l.split(" ", 2)[1] for l in run(["bluetoothctl", "devices", "Paired"]).splitlines()
                      if l.startswith("Device ")}
            found = []
            for line in run(["bluetoothctl", "devices"]).splitlines():
                parts = line.split(" ", 2)
                if len(parts) == 3 and parts[0] == "Device" and parts[1] not in paired:
                    name = parts[2]
                    if re.fullmatch(r"([0-9A-F]{2}-){5}[0-9A-F]{2}", name):
                        continue
                    info = run(["bluetoothctl", "info", parts[1]])
                    found.append((parts[1], name, (re.search(r"Icon: (\S+)", info) or [None, "bluetooth"])[1]))
            return found

        def done(found):
            self.scanning = False
            self.near_spinner.set_visible(False)
            self.clear(self.near_group, self.near_rows)
            for mac, name, icon in found:
                r = Adw.ActionRow(title=GLib.markup_escape_text(name), activatable=True)
                r.add_prefix(Gtk.Image(icon_name=f"{icon}-symbolic"))
                r.add_suffix(Gtk.Label(label="Pair", css_classes=["dim-label"]))
                r.connect("activated", lambda _r, m=mac, n=name: self._pair(m, n))
                self.near_group.add(r)
                self.near_rows.append(r)
            if not found:
                r = Adw.ActionRow(title="Looking…", subtitle="Nothing new nearby yet")
                self.near_group.add(r)
                self.near_rows.append(r)
            GLib.timeout_add_seconds(4, lambda: (self._scan(), False)[1])
        in_background(work, done)

    def _pair(self, mac, name):
        self.toast(f"Pairing with {name}…")
        proc = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1)

        def send(line):
            try:
                proc.stdin.write(line + "\n")
                proc.stdin.flush()
            except (BrokenPipeError, ValueError):
                pass

        def show_code(text):
            dialog = Adw.AlertDialog(heading=f"Pairing with {name}", body=text)
            dialog.add_response("done", "OK")
            dialog.present(self)
            return dialog

        def work():
            send("agent KeyboardDisplay")
            send("default-agent")
            send(f"pair {mac}")
            result, code_dialog = None, []
            clean = lambda l: re.sub(r"\x1b\[[0-9;]*m|\r", "", l)
            for raw in proc.stdout:
                line = clean(raw)
                if "Confirm passkey" in line or "Request confirmation" in line:
                    send("yes")
                m = re.search(r"Passkey: (\d+)|PIN code: (\d+)", line)
                if m:
                    code = m.group(1) or m.group(2)
                    GLib.idle_add(lambda c=code: (code_dialog.append(show_code(
                        f"Type {c} on {name}, then press Return.")), False)[1])
                if "Pairing successful" in line:
                    send(f"trust {mac}")
                    send(f"connect {mac}")
                if "Connection successful" in line or "Failed to connect" in line:
                    result = True
                    break
                if "Failed to pair" in line or "not available" in line:
                    result = False
                    break
            send("quit")
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            for d in code_dialog:
                GLib.idle_add(lambda d=d: (d.close(), False)[1])
            return result

        def done(result):
            self.toast(f"{name} is paired" if result else f"Couldn't pair {name}. Is it in pairing mode?")
            self._load_devices()

        threading.Timer(60, lambda: proc.poll() is None and proc.kill()).start()
        in_background(work, done)

    def _bt_forget(self, mac, name):
        in_background(lambda: ok(["bluetoothctl", "remove", mac]),
                      lambda _r: (self.toast(f"Forgot {name}"), self._load_devices()))

    def _bt(self, action, mac, name):
        self.toast(f"{'Connecting to' if action == 'connect' else 'Disconnecting'} {name}…")
        in_background(lambda: ok(["bluetoothctl", action, mac]),
                      lambda res: (self.toast(f"{name}: {'done' if res.returncode == 0 else 'didn’t work'}"),
                                   self._load_devices()))

    # -- Sound -----------------------------------------------------------------------

    def page_sound(self, page):
        out_g = self.group(page, "Output")
        in_g = self.group(page, "Input")
        apps_g = self.group(page, "Apps", "Volume for each app that's playing sound right now.")

        def read_sound():
            return (
                ("Sinks", "@DEFAULT_AUDIO_SINK@", "Output", out_g, core.wpctl_nodes("Sinks"), *core.volume("@DEFAULT_AUDIO_SINK@")),
                ("Sources", "@DEFAULT_AUDIO_SOURCE@", "Input", in_g, core.wpctl_nodes("Sources"), *core.volume("@DEFAULT_AUDIO_SOURCE@")),
                self._streams(),
            )

        def fill_sound(data):
            sinks, sources, streams = data
            for _kind, target, title, g, nodes, vol, muted in (sinks, sources):
                if nodes:
                    row = Adw.ComboRow(title=f"{title} device", model=Gtk.StringList.new([n[1] for n in nodes]))
                    row.set_selected(next((i for i, n in enumerate(nodes) if n[2]), 0))
                    row.connect("notify::selected",
                                lambda r, _p, nodes=nodes: spawn(["wpctl", "set-default", nodes[r.get_selected()][0]]))
                    g.add(row)
                self.slider(g, f"{title} volume", 0, 100, vol,
                            lambda v, t=target: spawn(["wpctl", "set-volume", t, f"{v / 100:.2f}"]),
                            icon="audio-volume-high-symbolic" if title == "Output" else "audio-input-microphone-symbolic")
                mute = Adw.SwitchRow(title="Mute", active=muted)
                mute.connect("notify::active",
                             lambda r, _p, t=target: spawn(["wpctl", "set-mute", t, "1" if r.get_active() else "0"]))
                g.add(mute)
            if not streams:
                apps_g.add(Adw.ActionRow(title="Nothing is playing"))
            for sid, name, svol in streams:
                self.slider(apps_g, name, 0, 100, svol,
                            lambda v, i=sid: spawn(["wpctl", "set-volume", i, f"{v / 100:.2f}"]),
                            icon="applications-multimedia-symbolic")

        in_background(read_sound, fill_sound)

    def _streams(self):
        audio = run(["wpctl", "status"]).split("Video")[0]
        m = re.search(r"Streams:\n(.*?)(?:\n\s*\n|\Z)", audio, re.S)
        found = []
        for line in (m.group(1).splitlines() if m else []):
            n = re.match(r"^[\s│]*(\d+)\.\s+(.+?)\s*$", line)
            if n and not re.search(r"[<>]", line):
                vol, _ = core.volume(n.group(1))
                found.append((n.group(1), n.group(2), vol))
        return found

    # -- Displays -------------------------------------------------------------------

    def page_displays(self, page):
        monitors = core.hyprctl_json("monitors all") or []
        g = self.group(page, "Built-in Liquid Retina XDR Display", core.panel_mode(monitors))
        level = core.brightness()
        self.slider(g, "Brightness", 1, 100, level,
                    lambda v: spawn(["brightnessctl", "-e4", "-n2", "set", f"{int(v)}%"]),
                    icon="display-brightness-symbolic")
        self.choice(g, "Size of text and windows", "display.scale",
                    [("More space (1×)", 1), ("1.25×", 1.25), ("1.5×", 1.5), ("1.6×", 1.6),
                     ("1.75×", 1.75), ("Retina Default (2×)", 2)])
        others = [m for m in monitors if m["name"] != "eDP-1"]
        if not others:
            self.group(page, "External Displays", "Connect a display and its arrangement options appear here.")
            return
        for m in others:
            name = m["name"]
            saved = (self.s["display"].get("external") or {}).get(name, {})
            title = " ".join(filter(None, [m.get("make"), m.get("model")])) or name
            eg = self.group(page, title, f"Connected to {name}")

            def set_field(field, value, name=name):
                current = dict((core.load()["display"].get("external") or {}).get(name, {}))
                current[field] = value
                self.change(f"display.external.{name}", current, "Displays")

            places = [("Right of the Mac", "right"), ("Left of the Mac", "left"),
                      ("Above the Mac", "above"), ("Below the Mac", "below")]
            self._combo(eg, "Position", places, saved.get("place", "right"), lambda v: set_field("place", v))
            modes = []
            for mode in m.get("availableModes", []):
                res, _, hz = mode.partition("@")
                label = f"{res.replace('x', ' × ')} at {float(hz.rstrip('Hz')):.0f} Hz"
                if label not in [x[0] for x in modes]:
                    modes.append((label, mode.replace("Hz", "")))
            self._combo(eg, "Resolution", [("Best for this display", "preferred")] + modes,
                        saved.get("mode", "preferred"), lambda v: set_field("mode", v))
            self._combo(eg, "Scale",
                        [("Automatic", "auto"), ("1×", 1), ("1.25×", 1.25), ("1.5×", 1.5), ("2×", 2)],
                        saved.get("scale", "auto"), lambda v: set_field("scale", v))
            mirror = Adw.SwitchRow(title="Mirror the built-in display", active=bool(saved.get("mirror")))
            mirror.connect("notify::active", lambda r, _p: set_field("mirror", r.get_active()))
            eg.add(mirror)

    def _combo(self, group, title, options, current, on_change):
        values = [o[1] for o in options]
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([o[0] for o in options]))
        if current in values:
            row.set_selected(values.index(current))
        row.connect("notify::selected", lambda r, _p: on_change(values[r.get_selected()]))
        group.add(row)
        return row

    # -- Desktop & Dock ---------------------------------------------------------------

    def page_desktop(self, page):
        d = self.group(page, "Dock")
        self.switch(d, "Show the Dock", "dock.enabled")
        self.switch(d, "Automatically hide and show the Dock", "dock.autoHide", "Or press ⌥ ⌘ D at any time")
        self.choice(d, "Position on screen", "dock.position", [("Bottom", "bottom"), ("Left", "left"), ("Right", "right")])
        self.choice(d, "Icon size", "dock.iconSize", [("Small", 36), ("Medium", 44), ("Large", 56), ("Extra large", 68)])

        w = self.group(page, "Windows & Stage")
        self.choice(w, "Window style", "windows.style",
                    [("Overlapping, like macOS", "overlapping"), ("Tiled, side by side", "tiled")],
                    "Overlapping: ⌃⌥← / ⌃⌥→ snap halves, green button zooms. Tiled: windows share the screen.")
        self.switch(w, "Mac title bars", "windows.titleBars", "Red, yellow and green buttons on top of every window")
        self.choice(w, "Space between windows", "windows.gaps",
                    [("None", "none"), ("Compact", "compact"), ("Comfortable", "comfortable")])
        self.switch(w, "Focus follows pointer", "windows.focusFollowsMouse",
                    "The window under the pointer becomes active without a click")

        c = self.group(page, "Control Center")
        self.switch(c, "Control Center & Menu Bar Menus", "controlCenter.enabled",
                    "Frosted-glass menus, notification banners, Hold-⌘Q Force Quit and OSD pills")

    # -- Menu Bar -------------------------------------------------------------------

    def page_menubar(self, page):
        g = self.group(page, "Show in the Menu Bar")
        self.switch(g, "Active application name & menu", "topBar.showAppName",
                    "Click the app name in the top-left for Window & Quit controls")
        self.switch(g, "Desktop capsule indicators", "topBar.showDesktopDots",
                    "Shown automatically when using two or more desktops")
        self.switch(g, "Battery percentage", "topBar.showBatteryPercent")

    # -- Date & Time ------------------------------------------------------------------

    def page_datetime(self, page):
        g = self.group(page, "Time Zone")
        tz_row = Adw.ActionRow(title="Time zone", subtitle="Checking…", css_classes=["property"])
        g.add(tz_row)
        in_background(
            lambda: run(["timedatectl", "show", "-p", "Timezone", "--value"]).strip() or "UTC",
            lambda z: tz_row.set_subtitle(z.replace("_", " ")),
        )
        auto = Adw.ActionRow(title="Set time zone automatically",
                             subtitle="Follows your Mac's Wi-Fi location when you travel")
        auto.add_suffix(Gtk.Label(label="On", css_classes=["dim-label"]))
        g.add(auto)
        clock = self.group(page, "Clock in the Menu Bar")
        self.switch(clock, "Show the date", "topBar.showDate")
        self.switch(clock, "Use 24-hour time", "topBar.clock24Hour")
        self.switch(clock, "Display the time with seconds", "topBar.showSeconds")

    # -- Appearance -----------------------------------------------------------------

    def page_appearance(self, page):
        accents = core.defaults()["accents"]
        g = self.group(page, "Accent Colour")
        row = Adw.ActionRow(title="Accent")
        box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        first = None
        current = self.s["appearance"]["accent"].lstrip("#").lower()
        provider = Gtk.CssProvider()
        provider.load_from_string("".join(f".swatch-{n.lower()} {{ background: #{h}; }}" for n, h in accents.items()))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for name, hexv in accents.items():
            b = Gtk.ToggleButton(css_classes=["swatch", f"swatch-{name.lower()}"], tooltip_text=name)
            if first:
                b.set_group(first)
            first = first or b
            b.set_active(hexv.lower() == current)
            b.connect("toggled", lambda btn, h=hexv, n=name: btn.get_active() and self.change("appearance.accent", h, f"Accent {n}"))
            box.append(b)
        row.add_suffix(box)
        g.add(row)

        self._page_colours(page)

        wg = self.group(page, "Wallpaper")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, min_children_per_line=2,
                           row_spacing=8, column_spacing=8, homogeneous=True, margin_top=6)
        first = None
        chosen = self.s["appearance"]["wallpaper"]
        for name, path in core.wallpapers().items():
            pic = Gtk.Picture.new_for_filename(str(path))
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.set_size_request(160, 100)
            b = Gtk.ToggleButton(child=pic, css_classes=["wallpaper"], tooltip_text=name.replace("-", " ").title())
            if first:
                b.set_group(first)
            first = first or b
            b.set_active(name == chosen or str(path) == chosen)
            b.connect("toggled", lambda btn, n=name: btn.get_active() and self.change("appearance.wallpaper", n, "Wallpaper"))
            flow.append(b)
        if flow.get_first_child() is None:
            wg.set_description("No wallpapers found yet. Add pictures to ~/Pictures/Wallpapers, or choose one below.")
        wg.add(flow)
        pick = Gtk.Button(label="Choose a Picture…", halign=Gtk.Align.START, margin_top=8)
        pick.connect("clicked", lambda *_: self._pick_wallpaper())
        wg.add(pick)

        fx = self.group(page, "Materials & Geometry")
        self.switch(fx, "Vibrant frosted glass", "appearance.blur", "Translucent blur behind Menu Bar, Dock, App Library and menus")
        self.switch(fx, "Window elevation shadows", "appearance.shadows")
        self.switch(fx, "Continuous squircle corners", "appearance.roundedCorners")

    def _apply_vibe(self, label, accent, outline, end, turning):
        if accent:
            self.change("appearance.accent", accent, label)
        self.change("appearance.colors.outline", outline, label)
        self.change("appearance.colors.outlineEnd", end, label)
        self.change("appearance.colors.outlineTurning", turning, label)
        self._rebuild_page("appearance")

    def _colour_row(self, group, title, key, subtitle=None, automatic=True):
        name = key.rsplit(".", 1)[1]
        row = Adw.ActionRow(title=title, subtitle=subtitle or "")
        button = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False, title=title),
                                       valign=Gtk.Align.CENTER)
        auto = Gtk.Button(label="Automatic", valign=Gtk.Align.CENTER, css_classes=["flat"])
        quiet = {"on": False}

        def show():
            quiet["on"] = True
            rgba = Gdk.RGBA()
            rgba.parse("#" + core.theme(self.s)["colors"][name])
            button.set_rgba(rgba)
            auto.set_sensitive(bool(core.get(self.s, key)))
            quiet["on"] = False

        def picked(b, _p):
            if quiet["on"]:
                return
            c = b.get_rgba()
            hexv = "".join(f"{round(v * 255):02x}" for v in (c.red, c.green, c.blue))
            self.change(key, hexv, title)
            auto.set_sensitive(True)

        def reset_auto(_b):
            self.change(key, None, f"{title}: automatic")
            show()

        button.connect("notify::rgba", picked)
        auto.connect("clicked", reset_auto)
        show()
        if automatic:
            row.add_suffix(auto)
        row.add_suffix(button)
        group.add(row)
        return row

    def _page_colours(self, page):
        k = "appearance.colors."
        g = self.group(page, "Window Outline & Colour Artifacts",
                       "Expressive multi-colour borders around the active window.")

        vibes_row = Adw.ActionRow(title="Quick presets", subtitle="Animated dual-colour gradients or clean single accent")
        vibes_box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        for v_label, v_acc, v_out, v_end, v_turn in COLOR_VIBES:
            short = v_label.split()[0]
            btn = Gtk.Button(label=short, tooltip_text=v_label, css_classes=["vibe-pill"])
            btn.connect("clicked", lambda _b, args=(v_label, v_acc, v_out, v_end, v_turn): self._apply_vibe(*args))
            vibes_box.append(btn)
        vibes_row.add_suffix(vibes_box)
        g.add(vibes_row)

        self._colour_row(g, "Primary outline colour", k + "outline")
        gradient = Adw.SwitchRow(title="Dual-colour gradient", subtitle="Blend smoothly into a second colour around the frame",
                                 active=bool(core.get(self.s, k + "outlineEnd")))
        g.add(gradient)
        end = self._colour_row(g, "Second gradient colour", k + "outlineEnd", automatic=False)
        turning = self.switch(g, "Slowly orbit around window", k + "outlineTurning", "Continuously rotates the gradient every 10 seconds")
        self.choice(g, "Outline thickness", k + "outlineWidth", [("Hairline (1 px)", 1), ("Medium (2 px)", 2), ("Bold (3 px)", 3)])

        def gradient_changed(r, _p):
            on = r.get_active()
            if on and not core.get(self.s, k + "outlineEnd"):
                first = core.theme(self.s)["colors"]["outline"]
                accents = [h for h in core.defaults()["accents"].values() if h != first]
                self.change(k + "outlineEnd", accents[0], "Outline gradient")
            elif not on:
                self.change(k + "outlineEnd", None, "Outline gradient off")
            self._rebuild_page("appearance")

        gradient.connect("notify::active", gradient_changed)
        end.set_visible(gradient.get_active())
        turning.set_visible(gradient.get_active())

        ui_g = self.group(page, "Surface Tints",
                          "Custom tints for surrounding chrome. Automatic uses the shared dark glass palette.")
        self._colour_row(ui_g, "Title bars", k + "titleBar")
        self._colour_row(ui_g, "Menu bar", k + "menuBar")
        self._colour_row(ui_g, "Dock", k + "dock")
        self._colour_row(ui_g, "Menus, Control Center & HUDs", k + "panels",
                         "Applies to notifications and App Library as well")

    def _pick_wallpaper(self):
        dialog = Gtk.FileDialog(title="Choose a Wallpaper")
        f = Gtk.FileFilter()
        f.set_name("Pictures")
        f.add_mime_type("image/*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        dialog.set_filters(filters)

        def done(d, res):
            try:
                file = d.open_finish(res)
            except GLib.Error:
                return
            self.change("appearance.wallpaper", file.get_path(), "Wallpaper")
            self.toast("Wallpaper changed")
        dialog.open(self, None, done)

    # -- Animations -----------------------------------------------------------------

    def page_motion(self, page):
        g = self.group(page, "Physics & Motion",
                       "Windows, menus and notifications follow the refresh rate of your display.")
        self.switch(g, "Spring animations", "motion.enabled", "Turn off for instantaneous transitions")
        self.choice(g, "Response speed", "motion.speed", [("Relaxed", "slow"), ("Natural", "normal"), ("Snappy", "fast")])

    # -- Notifications ------------------------------------------------------------------

    def page_notifications(self, page):
        g = self.group(page)
        if not self.s["controlCenter"]["enabled"]:
            g.set_description("Turn on Control Center (Desktop & Dock) for Focus / Do Not Disturb and notification history.")
            return
        dnd = core.notification_state()["dnd"]
        row = Adw.SwitchRow(title="Do Not Disturb", subtitle="Silence notification banners and collect them quietly in Control Center",
                            active=dnd)
        row.connect("notify::active",
                    lambda r, _p: spawn(["aurora-desktop", "switch", "dnd", "on" if r.get_active() else "off"]))
        g.add(row)

    # -- Keyboard & Trackpad ----------------------------------------------------------------

    def page_input(self, page):
        k = self.group(page, "Keyboard")
        self.choice(k, "Layout", "input.keyboardLayout",
                    [("English (US)", "us"), ("English (UK)", "gb"), ("German", "de"), ("French", "fr"),
                     ("Spanish", "es"), ("Italian", "it"), ("Portuguese", "pt"), ("Swedish", "se"),
                     ("Norwegian", "no"), ("Danish", "dk"), ("Dutch", "nl"), ("Japanese", "jp")])
        info = Adw.ActionRow(title="Mac Command shortcuts",
                             subtitle="⌘C/V/X/Z, ⌘Tab, ⌘Space, ⇧⌘3/4/5, ⌥⌘Esc, and Hold ⌘Q to Force Quit")
        info.add_suffix(Gtk.Label(label="Active", css_classes=["dim-label"]))
        k.add(info)

        t = self.group(page, "Trackpad")
        self.switch(t, "Natural scrolling", "input.naturalScroll", "Content tracks finger movement, as on macOS")
        self.switch(t, "Tap to click", "input.tapToClick")
        self.switch(t, "Three-finger desktop swipe", "input.threeFingerSwipe", "Swipe three fingers left or right between desktops")
        self.slider(t, "Tracking speed", -1, 1, self.s["input"]["pointerSpeed"],
                    lambda v: self.change("input.pointerSpeed", round(v, 2), "Pointer speed"), step=0.05)

    # -- Lock Screen ------------------------------------------------------------------

    def page_lock(self, page):
        g = self.group(page)
        self.switch(g, "Lock automatically when idle", "lock.enabled")
        self.choice(g, "Require password after", "lock.afterMinutes",
                    [("1 minute", 1), ("2 minutes", 2), ("5 minutes", 5), ("10 minutes", 10),
                     ("15 minutes", 15), ("30 minutes", 30), ("1 hour", 60)])
        self.switch(g, "Lock when closing lid / sleeping", "lock.beforeSleep")
        now = self.group(page)
        self.action(now, "Lock Screen Now", lambda: spawn(["aurora-desktop", "lock"]), "Or press ⌃ ⌘ Q",
                    icon="system-lock-screen-symbolic")

    # -- Battery ----------------------------------------------------------------------

    def page_battery(self, page):
        g = self.group(page, "Battery Status")
        placeholder = Adw.ActionRow(title="Reading battery status…")
        g.add(placeholder)

        def read_bat():
            dev = next((l.strip() for l in run(["upower", "-e"]).splitlines() if "battery" in l.lower()), None)
            return run(["upower", "-i", dev]) if dev else ""

        def fill_bat(info):
            g.remove(placeholder)
            field = lambda name: (re.search(rf"{name}:\s+(.+)", info) or [None, "—"])[1].strip()
            added = False
            for title, name in (("Charge level", "percentage"), ("State", "state"),
                                ("Time remaining", "time to empty"), ("Time until full", "time to full"),
                                ("Maximum capacity", "capacity")):
                value = field(name)
                if value.endswith("%"):
                    value = f"{float(value.rstrip('%')):.0f}%"
                if value != "—":
                    g.add(Adw.ActionRow(title=title, subtitle=value.replace("-", " ").capitalize(),
                                        css_classes=["property"]))
                    added = True
            if not added:
                g.add(Adw.ActionRow(title="Battery details unavailable"))

        in_background(read_bat, fill_bat)

        h = self.group(page, "Battery Health", "Limiting charge to 80% reduces long-term wear while plugged into power.")
        self.choice(h, "Charge limit", "battery.chargeLimitPercent", [("100% (No limit)", None), ("80% (Optimized)", 80)],
                    subtitle="Takes effect after clicking Apply (requires password)")

    def apply_system(self):
        script = core.REPO / "apply.sh"
        spawn(["foot", "--app-id=aurora-apply", "-e", "sh", "-c",
               f"{shlex.quote(str(script))} switch; echo; read -p 'Press Enter to close this window.' _"])
        self.banner.set_revealed(False)

    # -- Touch ID -----------------------------------------------------------------------

    def page_touchid(self, page):
        g = self.group(page, "Fingerprints", "Use Touch ID instead of typing your password for sudo and authentication.")
        user = os.environ.get("USER", "")
        loading = Adw.ActionRow(title="Checking saved fingerprints…")
        g.add(loading)
        actions = self.group(page)
        self.action(actions, "Add a Fingerprint…", lambda: self._enroll(user, page),
                    "Rest your finger repeatedly on the Touch ID sensor", icon="list-add-symbolic")

        def done(out):
            g.remove(loading)
            fingers = re.findall(r"- #\d+: (.+)", out)
            if fingers:
                for f in fingers:
                    g.add(Adw.ActionRow(title=f.replace("-", " ").title(), subtitle="Enrolled"))
                remove = Adw.ActionRow(title="Remove All Fingerprints", activatable=True, css_classes=["error"])
                remove.connect("activated", lambda *_: self._remove_fingers(user))
                actions.add(remove)
            else:
                g.add(Adw.ActionRow(title="No fingerprints enrolled yet"))

        in_background(lambda: run(["fprintd-list", user]), done)

    def _enroll(self, user, page):
        dialog = Adw.AlertDialog(heading="Add a Fingerprint", body="Touch the Touch ID ring lightly.")
        bar = Gtk.ProgressBar(margin_top=8)
        dialog.set_extra_child(bar)
        dialog.add_response("cancel", "Cancel")
        proc = subprocess.Popen(["fprintd-enroll", user], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1)
        dialog.connect("response", lambda _d, r: proc.poll() is None and proc.terminate())
        dialog.present(self)
        stages = {"n": 0}

        def update(text, fraction=None):
            dialog.set_body(text)
            if fraction is not None:
                bar.set_fraction(fraction)
            return False

        def work():
            done_ok = False
            for line in proc.stdout:
                if "enroll-stage-passed" in line:
                    stages["n"] += 1
                    GLib.idle_add(update, f"Lift your finger and touch again ({stages['n']} captured).",
                                  min(0.95, stages["n"] / 10))
                elif "enroll-retry-scan" in line or "enroll-swipe-too-short" in line or "enroll-finger-not-centered" in line:
                    GLib.idle_add(update, "Try again: rest your finger flat on the Touch ID ring.")
                elif "enroll-completed" in line:
                    done_ok = True
                elif "enroll-duplicate" in line:
                    GLib.idle_add(update, "That finger is already enrolled.")
            proc.wait()
            return done_ok

        def finished(done_ok):
            dialog.close()
            self.toast("Fingerprint added" if done_ok else "Enrollment cancelled")
            self._rebuild_page("touchid")
        in_background(work, finished)

    def _rebuild_page(self, pid):
        old = self.built.pop(pid, None)
        if old:
            self.stack.remove(old)
        self.show_page(pid)
        if old is not None and self.stack.get_visible_child_name() != pid:
            self.stack.set_visible_child_name(pid)

    def _remove_fingers(self, user):
        dialog = Adw.AlertDialog(heading="Remove all fingerprints?", body="You'll use your password until you enroll again.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("remove", "Remove")
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, r: r == "remove" and in_background(
            lambda: ok(["fprintd-delete", user]),
            lambda _r: (self.toast("Fingerprints removed"), self._rebuild_page("touchid")),
        ))
        dialog.present(self)

    # -- About This Mac -----------------------------------------------------------------

    def page_about(self, page):
        hero_group = self.group(page)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, halign=Gtk.Align.CENTER,
                       css_classes=["about-hero"])
        hero.append(Gtk.Image(icon_name="computer-symbolic", pixel_size=64, margin_bottom=6))
        self.about_title = Gtk.Label(label="MacBook Pro", css_classes=["about-title"])
        self.about_sub = Gtk.Label(label="16-inch, Nov 2024 · Apple M4 Pro", css_classes=["about-sub"])
        hero.append(self.about_title)
        hero.append(self.about_sub)
        hero_group.add(hero)

        specs = self.group(page, "Hardware & System")
        loading = Adw.ActionRow(title="Loading hardware profile…")
        specs.add(loading)

        def read_about():
            model_p = Path("/proc/device-tree/model")
            raw_model = model_p.read_text().strip("\x00 \n") if model_p.exists() else "Apple MacBook Pro (16-inch, M4 Pro)"
            osr = {}
            os_p = Path("/etc/os-release")
            if os_p.exists():
                osr = dict(l.split("=", 1) for l in os_p.read_text().splitlines() if "=" in l)
            mem_gb = 24
            mem_p = Path("/proc/meminfo")
            if mem_p.exists():
                m = re.search(r"MemTotal:\s+(\d+)", mem_p.read_text())
                if m:
                    raw_gb = int(m.group(1)) // (1024 * 1024)
                    mem_gb = next((x for x in (8, 16, 18, 24, 32, 36, 48, 64, 96, 128) if x >= raw_gb), raw_gb)
            df_lines = run(["df", "-h", "--output=size,avail", "/"]).splitlines()
            df = df_lines[-1].split() if df_lines else []
            display = core.panel_mode(core.hyprctl_json("monitors") or [])
            hv = (core.hypr_request("/version") or run(["hyprctl", "version"])).splitlines()
            desktop_ver = hv[0].split(" built")[0] if hv else "Hyprland"
            return raw_model, mem_gb, df, display, osr.get("PRETTY_NAME", "Aurora NixOS").strip('"'), desktop_ver

        def fill_about(data):
            raw_model, mem_gb, df, display, os_name, desktop_ver = data
            specs.remove(loading)
            rows = [
                ("Model", raw_model),
                ("Chip", "Apple M4 Pro"),
                ("Memory", f"{mem_gb} GB Unified Memory"),
                ("Display", display),
                ("Startup Disk", f"Aurora NixOS ({df[1]} available of {df[0]})" if len(df) == 2 else "Aurora NixOS"),
                ("Operating System", os_name),
                ("Compositor", desktop_ver),
            ]
            for title, value in rows:
                r = Adw.ActionRow(title=title, subtitle=value, subtitle_selectable=True, css_classes=["property"])
                specs.add(r)

        in_background(read_about, fill_about)

        files = self.group(page, "Configuration", "Every desktop setting lives in one clean JSON file.")
        self.action(files, str(core.SETTINGS_PATH).replace(str(core.HOME), "~"),
                    lambda: spawn(["nautilus", "--select", str(core.SETTINGS_PATH)]), "Reveal in Files",
                    icon="folder-open-symbolic")

    # -- closing --------------------------------------------------------------------

    def _on_close(self, *_):
        self._refresh_now()
        git_root = run(["git", "-C", str(core.REPO), "rev-parse", "--show-toplevel"]).strip()
        if self.changed and git_root:
            names = list(dict.fromkeys(self.changed))
            msg = "Settings: " + ", ".join(names[:6]) + ("…" if len(names) > 6 else "")
            rel = os.path.relpath(core.SETTINGS_PATH, git_root)
            ok(["git", "-C", git_root, "add", rel])
            ok(["git", "-C", git_root, "commit", "-q", "-m", msg, "--", rel])
        return False


class SettingsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.style_monitor = ui.start_app(settings_css)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        page = args[args.index("--page") + 1] if "--page" in args and args.index("--page") + 1 < len(args) else None
        if self.window is None:
            self.window = SettingsWindow(self)
            page = page or "wifi"
        self.window.present()
        if page:
            self.window.show_page(page)
        return 0


def main():
    sys.exit(SettingsApp().run(sys.argv))
