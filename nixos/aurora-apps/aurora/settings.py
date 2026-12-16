"""Settings: the Mac-style settings app.

Choices that last (Dock, Menu Bar, Appearance, Trackpad...) go into
settings.json and apply right away through `aurora-desktop refresh`. Things
that change all the time (Wi-Fi, Bluetooth, volume, brightness) talk straight
to the services that run them. Preferences are private to this account.

    aurora-settings [--page wifi|bluetooth|sound|displays|desktop|menubar|datetime|
                     appearance|motion|input|lock|notifications|battery|touchid|about]

Everything happens inside this window: no page sends you to another app.
"""

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from . import ui  # noqa: F401  (sets up GTK)
from . import battery, core, display_preview, generate  # noqa: E402

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "dev.aurora.Settings"


# --- helpers -------------------------------------------------------------------

from .core import ok, run, spawn  # noqa: E402
from .ui import in_background  # noqa: E402


def settings_css(t):
    c = t["colors"]
    return f"""
.swatch {{ min-width: 26px; min-height: 26px; border-radius: 99px; padding: 0; border: 2px solid transparent; }}
.swatch:checked {{ border-color: @text; }}
.wallpaper {{ border-radius: {t['radiusSmall']}px; padding: 3px; border: 2px solid transparent; background: none; }}
.wallpaper:checked {{ border-color: #{c['accent']}; }}
.wallpaper picture {{ border-radius: {t['radiusSmall'] - 2}px; }}
"""


# --- pages ----------------------------------------------------------------------

PAGES = [
    # id, title, icon
    ("wifi", "Wi-Fi", "network-wireless-symbolic"),
    ("bluetooth", "Bluetooth", "bluetooth-symbolic"),
    ("sound", "Sound", "audio-volume-high-symbolic"),
    ("displays", "Displays", "video-display-symbolic"),
    None,
    ("desktop", "Desktop & Dock", "user-desktop-symbolic"),
    ("menubar", "Menu Bar", "view-continuous-symbolic"),
    ("datetime", "Date & Time", "preferences-system-time-symbolic"),
    ("appearance", "Appearance", "applications-graphics-symbolic"),
    ("motion", "Animations", "media-playlist-shuffle-symbolic"),
    ("notifications", "Notifications", "preferences-system-notifications-symbolic"),
    None,
    ("input", "Keyboard & Trackpad", "input-keyboard-symbolic"),
    ("lock", "Lock Screen", "system-lock-screen-symbolic"),
    ("battery", "Battery", "battery-good-symbolic"),
    ("touchid", "Touch ID", "auth-fingerprint-symbolic"),
    None,
    ("about", "About", "help-about-symbolic"),
]


class SettingsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Settings", default_width=980, default_height=680)
        self.app = app
        self.s = core.load()
        self.pending_parts = set()
        self.refresh_source = 0
        self.built = {}
        self._applying_limit = False
        self._fprint_busy = False

        self.toasts = Adw.ToastOverlay()
        self.banner = Adw.Banner(title="Apply the selected battery limit?",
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
            pid, title, icon = entry
            box = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6, margin_start=6)
            box.append(Gtk.Image(icon_name=icon))
            box.append(Gtk.Label(label=title, xalign=0))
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
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150)
        content_view = Adw.ToolbarView()
        content_view.add_top_bar(ui.header_bar())
        content_view.add_top_bar(self.banner)
        content_view.set_content(self.stack)
        self.content_page = Adw.NavigationPage(title="Settings", child=content_view)

        split = Adw.NavigationSplitView(sidebar=side_page, content=self.content_page,
                                        min_sidebar_width=220, max_sidebar_width=260)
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
        if key == battery.KEY:
            self.pending_limit = value
            self.banner.set_title("Apply the selected battery limit?")
            self.banner.set_revealed(True)
            return
        try:
            if core.get(self.s, key) == value:
                return
        except (KeyError, TypeError):
            pass  # a new entry, such as a newly connected display
        if key.startswith("display."):
            self.preview_display(key, value)
            return
        try:
            core.set_value(key, value)
        except (ValueError, OSError):
            self.toast("Could not save that setting. The previous value is still active.")
            return
        self.s = core.load()
        parts = core.parts_for(key)
        self.pending_parts.update(p for p in parts if p != "system")
        if self.refresh_source:
            GLib.source_remove(self.refresh_source)
        self.refresh_source = GLib.timeout_add(300, self._refresh_now)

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
        """options: list of (label, value)."""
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
        """A row that does something here, in this window."""
        row = Adw.ActionRow(title=title, subtitle=subtitle or "", activatable=True)
        row.add_suffix(Gtk.Image(icon_name=icon))
        row.connect("activated", lambda *_: on_activate())
        group.add(row)
        return row

    def ask(self, heading, body, fields, answer, ok_label="OK"):
        """A small dialog with text fields: fields = [(label, is_password)]."""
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
        pending = {"id": 0}

        def changed(sc):
            if pending["id"]:
                GLib.source_remove(pending["id"])
            pending["id"] = GLib.timeout_add(120, lambda: (on_change(sc.get_value()), pending.update(id=0), False)[2])
        scale.connect("value-changed", changed)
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
        on = run(["nmcli", "radio", "wifi"]).strip() == "enabled"
        power = Adw.SwitchRow(title="Wi-Fi", active=on)
        g.add(power)

        self.wifi_group = self.group(page, "Networks")
        rescan = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                            tooltip_text="Look for networks")
        rescan.connect("clicked", lambda *_: self._load_networks(rescan=True))
        self.wifi_group.set_header_suffix(rescan)
        self.wifi_rows = []

        def toggled(row, _p):
            ok(["nmcli", "radio", "wifi", "on" if row.get_active() else "off"])
            GLib.timeout_add(1500, lambda: (self._load_networks(), False)[1])
        power.connect("notify::active", toggled)

        other = self.group(page)
        self.action(other, "Join Other Network…", self._join_hidden, "For networks that don't show their name",
                    icon="list-add-symbolic")

        self.details_group = self.group(page, "This Connection")
        self.details_rows = []
        self.saved_group = self.group(page, "Known Networks", "Networks this Mac joins on its own.")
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
                                 body="This Mac won't join it on its own any more, and you'll need the password again.")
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
        powered = "Powered: yes" in run(["bluetoothctl", "show"])
        power = Adw.SwitchRow(title="Bluetooth", active=powered)
        g.add(power)
        self.bt_group = self.group(page, "My Devices")
        self.bt_rows = []

        def toggled(row, _p):
            ok(["bluetoothctl", "power", "on" if row.get_active() else "off"])
            self._load_devices()
        power.connect("notify::active", toggled)

        # New devices show up here while this page is open; click one to pair.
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
                r = Adw.ActionRow(title=GLib.markup_escape_text(name), subtitle="Connected" if connected else "Not connected",
                                  activatable=True)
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
        """Look for new devices for a few seconds, then list them."""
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
                        continue  # no name: usually not something you'd pair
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
        """Pair, trust and connect, answering the device's questions here.

        Keyboards show a code to type on them; others ask to confirm a code.
        bluetoothctl runs as a helper we talk to line by line.
        """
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
                    send("yes")  # the code is shown on the other device too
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

    def _wpctl_nodes(self, kind):
        return core.wpctl_nodes(kind)

    def _volume(self, target):
        return core.volume(target)

    def page_sound(self, page):
        for kind, target, title in (("Sinks", "@DEFAULT_AUDIO_SINK@", "Output"),
                                    ("Sources", "@DEFAULT_AUDIO_SOURCE@", "Input")):
            nodes = self._wpctl_nodes(kind)
            focus = title == "Output" and any(n[1] == "Focus Stereo" for n in nodes)
            g = self.group(page, title, "Focus Stereo softens muddy low mids and blends the speakers a "
                           "little, then plays through the speakers or headphones. Pick them directly to hear "
                           "the sound untouched." if focus else None)
            if nodes:
                row = Adw.ComboRow(title=f"{title} device", model=Gtk.StringList.new([n[1] for n in nodes]))
                row.set_selected(next((i for i, n in enumerate(nodes) if n[2]), 0))
                row.connect("notify::selected", lambda r, _p, nodes=nodes: ok(["wpctl", "set-default", nodes[r.get_selected()][0]]))
                g.add(row)
            vol, muted = self._volume(target)
            self.slider(g, f"{title} volume", 0, 100, vol,
                        lambda v, t=target: ok(["wpctl", "set-volume", t, f"{v / 100:.2f}"]),
                        icon="audio-volume-high-symbolic" if title == "Output" else "audio-input-microphone-symbolic")
            mute = Adw.SwitchRow(title="Mute", active=muted)
            mute.connect("notify::active", lambda r, _p, t=target: ok(["wpctl", "set-mute", t, "1" if r.get_active() else "0"]))
            g.add(mute)
        apps = self.group(page, "Apps", "Volume for each app that's playing sound right now.")
        streams = self._streams()
        if not streams:
            apps.add(Adw.ActionRow(title="Nothing is playing"))
        for sid, name in streams:
            vol, _muted = self._volume(sid)
            self.slider(apps, name, 0, 100, vol, lambda v, i=sid: ok(["wpctl", "set-volume", i, f"{v / 100:.2f}"]),
                        icon="applications-multimedia-symbolic")

    def _streams(self):
        """Apps playing sound: [(id, name)] from the Streams part of `wpctl status`."""
        audio = run(["wpctl", "status"]).split("Video")[0]
        m = re.search(r"Streams:\n(.*?)(?:\n\s*\n|\Z)", audio, re.S)
        found = []
        for line in (m.group(1).splitlines() if m else []):
            n = re.match(r"^[\s│]*(\d+)\.\s+(.+?)\s*$", line)
            if n and not re.search(r"[<>]", line):
                found.append((n.group(1), n.group(2)))
        return found

    # -- Displays -------------------------------------------------------------------

    def preview_display(self, key, value):
        try:
            token = display_preview.begin(key, value)
        except (OSError, KeyError, ValueError, subprocess.SubprocessError):
            self.toast("Display preview failed. The saved layout was kept.")
            self._rebuild_page("displays")
            return
        dialog = Adw.AlertDialog(heading="Keep these display settings?")
        dialog.add_response("revert", "Revert")
        dialog.add_response("keep", "Keep Changes")
        dialog.set_close_response("revert")
        dialog.set_default_response("revert")
        seconds = display_preview.TIMEOUT

        def tick():
            nonlocal seconds
            if seconds <= 0 or not display_preview.current():
                dialog.close()
                return False
            dialog.set_body(f"The previous layout returns in {seconds} seconds.")
            seconds -= 1
            return True

        def answer(_dialog, response):
            if GLib.MainContext.default().find_source_by_id(timer):
                GLib.source_remove(timer)
            try:
                display_preview.finish(token, response == "keep")
            except (ValueError, OSError):
                self.toast("Could not save the display change.")
            self.s = core.load()
            self._rebuild_page("displays")

        timer = GLib.timeout_add(1000, tick)
        dialog.connect("response", answer)
        dialog.present(self)
        tick()

    def page_displays(self, page):
        monitors = core.hyprctl_json("monitors all") or []
        g = self.group(page, "Built-in Display", core.display_report(monitors))
        parts = run(["brightnessctl", "-m"]).strip().split(",")
        level = float(parts[3].rstrip("%")) if len(parts) > 3 else 50
        self.slider(g, "Brightness", 1, 100, level, lambda v: ok(["brightnessctl", "-e4", "-n2", "set", f"{int(v)}%"]),
                    icon="display-brightness-symbolic")
        self.choice(g, "Size of text and windows", "display.scale",
                    [("More space (1×)", 1), ("1.25×", 1.25), ("1.5×", 1.5), ("1.6×", 1.6),
                     ("1.75×", 1.75), ("Default (2×)", 2)])
        self.choice(g, "Adaptive refresh (ProMotion)", "display.panelVrr",
                    [("On", 1), ("Only for full-screen apps", 2), ("Off", 0)],
                    "Slows the screen down when nothing moves, to save battery")
        self.switch(g, "HDR for videos and games", "display.autoHdr",
                    "Switches the screen to HDR while a full-screen app shows HDR")
        others = [m for m in monitors if m["name"] != "eDP-1"]
        if not others:
            g = self.group(page, "Other Displays", "Connect a screen and its options appear here.")
            return
        for m in others:
            name = m["name"]
            saved = (self.s["display"].get("external") or {}).get(name, {})
            title = " ".join(filter(None, [m.get("make"), m.get("model")])) or name
            g = self.group(page, title, f"Connected to {name}")

            def set_field(field, value, name=name):
                current = dict((core.load()["display"].get("external") or {}).get(name, {}))
                current[field] = value
                self.change(f"display.external.{name}", current, "Displays")

            places = [("Right of the Mac", "right"), ("Left of the Mac", "left"),
                      ("Above the Mac", "above"), ("Below the Mac", "below")]
            self._combo(g, "Position", places, saved.get("place", "right"), lambda v, set_field=set_field: set_field("place", v))
            modes = []
            for mode in m.get("availableModes", []):
                res, _, hz = mode.partition("@")
                label = f"{res.replace('x', ' × ')} at {float(hz.rstrip('Hz')):.0f} Hz"
                if label not in [x[0] for x in modes]:
                    modes.append((label, mode.replace("Hz", "")))
            self._combo(g, "Resolution", [("Best for this screen", "preferred")] + modes,
                        saved.get("mode", "preferred"), lambda v, set_field=set_field: set_field("mode", v))
            self._combo(g, "Size of text and windows",
                        [("Automatic", "auto"), ("1×", 1), ("1.25×", 1.25), ("1.5×", 1.5), ("2×", 2)],
                        saved.get("scale", "auto"), lambda v, set_field=set_field: set_field("scale", v))
            mirror = Adw.SwitchRow(title="Mirror the built-in display", active=bool(saved.get("mirror")))
            mirror.connect("notify::active", lambda r, _p, set_field=set_field: set_field("mirror", r.get_active()))
            g.add(mirror)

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
        self.switch(d, "Hide automatically", "dock.autoHide", "Shows when you move the pointer to its edge")
        self.choice(d, "Position", "dock.position", [("Bottom", "bottom"), ("Left", "left"), ("Right", "right")])
        self.choice(d, "Size", "dock.iconSize", [("Small", 36), ("Medium", 44), ("Large", 56), ("Extra large", 68)])

        f = self.group(page, "Desktop", "Files in your Desktop folder sit on the wallpaper.")
        self.switch(f, "Show files on the desktop", "desktopIcons.enabled")
        self.choice(f, "Icon size", "desktopIcons.size", [("Small", 48), ("Medium", 64), ("Large", 80)])
        self.switch(f, "Snap to grid", "desktopIcons.snapToGrid", "Icons line up in rows and columns")

        w = self.group(page, "Windows")
        self.choice(w, "Window style", "windows.style",
                    [("Overlapping, like macOS", "overlapping"), ("Tiled, side by side", "tiled")],
                    "Overlapping: zoom fills the screen. Tiled: zoom gives the window its own desktop.")
        self.switch(w, "Title bars", "windows.titleBars", "Red, yellow and green buttons on top of every window")
        self.choice(w, "Space between windows", "windows.gaps",
                    [("None", "none"), ("Compact", "compact"), ("Comfortable", "comfortable")])
        self.switch(w, "Focus follows the pointer", "windows.focusFollowsMouse",
                    "The window under the pointer becomes active without a click")

        c = self.group(page, "Control Center")
        self.switch(c, "Control Center", "controlCenter.enabled",
                    "Wi-Fi, Bluetooth, sound and brightness from the top right of the menu bar")

    # -- Menu Bar -------------------------------------------------------------------

    def page_menubar(self, page):
        g = self.group(page, "Show in the Menu Bar")
        self.switch(g, "Name of the active app", "topBar.showAppName")
        self.switch(g, "Desktop dots", "topBar.showDesktopDots", "Only when you use more than one desktop")
        self.switch(g, "Battery percentage", "topBar.showBatteryPercent")

    # -- Date & Time ------------------------------------------------------------------

    def page_datetime(self, page):
        g = self.group(page, "Time Zone")
        zone = run(["timedatectl", "show", "-p", "Timezone", "--value"]).strip() or "UTC"
        g.add(Adw.ActionRow(title="Time zone", subtitle=zone.replace("_", " "), css_classes=["property"]))
        auto = Adw.ActionRow(title="Set automatically", subtitle="From this Mac's location (Wi-Fi), so the clock "
                             "changes when you travel")
        auto.add_suffix(Gtk.Label(label="On", css_classes=["dim-label"]))
        g.add(auto)
        clock = self.group(page, "Clock in the Menu Bar")
        self.switch(clock, "Show the date", "topBar.showDate")
        self.switch(clock, "24-hour time", "topBar.clock24Hour")
        self.switch(clock, "Show seconds", "topBar.showSeconds")

    # -- Appearance -----------------------------------------------------------------

    def page_appearance(self, page):
        accents = core.defaults()["accents"]
        g = self.group(page, "Accent Colour")
        row = Adw.ActionRow(title="Colour")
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
            b = Gtk.ToggleButton(child=pic, css_classes=["wallpaper"], tooltip_text=name.replace("-", " "))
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

        fx = self.group(page, "Effects")
        self.switch(fx, "See-through blur", "appearance.blur", "Behind Launchpad and other see-through surfaces")
        self.switch(fx, "Window shadows", "appearance.shadows")
        self.switch(fx, "Rounded corners", "appearance.roundedCorners")

    def _colour_row(self, group, title, key, subtitle=None, automatic=True):
        """A colour of your own, or "Automatic" to follow the theme."""
        name = key.rsplit(".", 1)[1]
        row = Adw.ActionRow(title=title, subtitle=subtitle or "")
        button = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False, title=title),
                                       valign=Gtk.Align.CENTER)
        auto = Gtk.Button(label="Automatic", valign=Gtk.Align.CENTER, css_classes=["flat"])
        quiet = {"on": False}

        def show():
            # What it looks like now: your colour, or the theme's.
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
        g = self.group(page, "Window Outline",
                       "The line around the window you're using. Automatic follows the accent colour.")
        self._colour_row(g, "Colour", k + "outline")
        gradient = Adw.SwitchRow(title="Gradient", subtitle="Blend into a second colour around the window",
                                 active=bool(core.get(self.s, k + "outlineEnd")))
        g.add(gradient)
        end = self._colour_row(g, "Second colour", k + "outlineEnd", automatic=False)
        turning = self.switch(g, "Slowly turning", k + "outlineTurning", "The gradient circles the window")
        self.choice(g, "Thickness", k + "outlineWidth", [("Thin", 1), ("Medium", 2), ("Thick", 3)])

        def gradient_changed(r, _p):
            on = r.get_active()
            if on and not core.get(self.s, k + "outlineEnd"):
                # Start from a colour that differs from the first one.
                first = core.theme(self.s)["colors"]["outline"]
                accents = [h for h in core.defaults()["accents"].values() if h != first]
                self.change(k + "outlineEnd", accents[0], "Outline gradient")
            elif not on:
                self.change(k + "outlineEnd", None, "Outline gradient off")
            self._rebuild_page("appearance")
        gradient.connect("notify::active", gradient_changed)
        end.set_visible(gradient.get_active())
        turning.set_visible(gradient.get_active())

        ui_g = self.group(page, "Interface Colours",
                          "Backgrounds of the parts around your windows. Automatic keeps the theme's.")
        self._colour_row(ui_g, "Title bars", k + "titleBar")
        self._colour_row(ui_g, "Menu bar", k + "menuBar")
        self._colour_row(ui_g, "Dock", k + "dock")
        self._colour_row(ui_g, "Menus and Control Center", k + "panels",
                         "Also notifications and the App Library")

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
        g = self.group(page, "Animations", "Windows and desktops move on springs, so they speed up and settle naturally.")
        self.switch(g, "Animations", "motion.enabled", "Turn off for instant changes")
        self.choice(g, "Speed", "motion.speed", [("Relaxed", "slow"), ("Normal", "normal"), ("Quick", "fast")])

    # -- Notifications ------------------------------------------------------------------

    def page_notifications(self, page):
        g = self.group(page)
        if not self.s["controlCenter"]["enabled"]:
            g.set_description("Turn on the Control Center (Desktop & Dock) for Do Not Disturb and a notification list.")
            return
        dnd = core.notification_state()["dnd"]
        row = Adw.SwitchRow(title="Do Not Disturb", subtitle="Keep notifications in the Control Center without showing them",
                            active=dnd)
        row.connect("notify::active", lambda r, _p: ok(["aurora-desktop", "switch", "dnd", "on" if r.get_active() else "off"]))
        g.add(row)

    # -- Keyboard & Trackpad ----------------------------------------------------------------

    def page_input(self, page):
        k = self.group(page, "Keyboard")
        self.choice(k, "Layout", "input.keyboardLayout",
                    [("English (US)", "us"), ("English (UK)", "gb"), ("German", "de"), ("French", "fr"),
                     ("Spanish", "es"), ("Italian", "it"), ("Portuguese", "pt"), ("Swedish", "se"),
                     ("Norwegian", "no"), ("Danish", "dk"), ("Dutch", "nl"), ("Japanese", "jp")])
        t = self.group(page, "Trackpad")
        self.switch(t, "Natural scrolling", "input.naturalScroll", "Content follows your fingers, as on macOS")
        self.switch(t, "Tap to click", "input.tapToClick")
        self.switch(t, "Swipe between desktops", "input.threeFingerSwipe", "Three fingers, left or right")
        self.switch(t, "Swipe past several desktops", "input.continuousSwipe",
                    "Keep swiping to go further than the next desktop")
        self.slider(t, "Pointer speed", -1, 1, self.s["input"]["pointerSpeed"],
                    lambda v: self.change("input.pointerSpeed", round(v, 2), "Pointer speed"), step=0.05)
        self.choice(t, "Pointer acceleration", "input.acceleration",
                    [("On, as on macOS", "adaptive"), ("Off: the same speed however fast you move", "flat")],
                    "For the trackpad and any mouse")
        self.slider(t, "Scrolling speed", 0.25, 2, self.s["input"]["scrollSpeed"],
                    lambda v: self.change("input.scrollSpeed", round(v, 2), "Scrolling speed"), step=0.05)

    # -- Lock Screen ------------------------------------------------------------------

    def page_lock(self, page):
        g = self.group(page)
        self.switch(g, "Lock automatically", "lock.enabled")
        self.choice(g, "Lock after", "lock.afterMinutes",
                    [("1 minute", 1), ("2 minutes", 2), ("5 minutes", 5), ("10 minutes", 10),
                     ("15 minutes", 15), ("30 minutes", 30), ("1 hour", 60)])
        self.switch(g, "Lock before sleep", "lock.beforeSleep")
        who = self.group(page, description="The lock screen shows your wallpaper, this name and a password field.")
        name = Adw.EntryRow(title="Name", text=generate.lock_name(self.s), show_apply_button=True)
        name.connect("apply", lambda r: self.change("lock.name", r.get_text().strip() or None, "Lock screen name"))
        who.add(name)
        now = self.group(page)
        self.action(now, "Lock Now", lambda: spawn(["aurora-desktop", "lock"]), "Or press ⌃ ⌘ Q",
                    icon="system-lock-screen-symbolic")

    # -- Battery ----------------------------------------------------------------------

    def page_battery(self, page):
        g = self.group(page, "Battery")
        dev = next((l.strip() for l in run(["upower", "-e"]).splitlines() if "battery" in l.lower()), None)
        info = run(["upower", "-i", dev]) if dev else ""
        field = lambda name: (re.search(rf"{name}:\s+(.+)", info) or [None, "—"])[1].strip()
        charging = field("state") in ("charging", "pending-charge")
        for title, name in (("Level", "percentage"), ("State", "state"),
                            ("Charging at" if charging else "Using", "energy-rate"),
                            ("Time to empty", "time to empty"), ("Time to full", "time to full"),
                            ("Health", "capacity")):
            value = field(name)
            if value.endswith("%"):
                value = f"{float(value.rstrip('%')):.0f}%"
            elif value.endswith(" W"):
                try:
                    watts = float(value[:-2].replace(",", "."))
                except ValueError:
                    continue
                if not watts:
                    continue  # plugged in and full: nothing to show
                value = f"{watts:.1f} watts"
            if value != "—":
                g.add(Adw.ActionRow(title=title, subtitle=value.replace("-", " ")))
        self.power_profiles(g)
        h = self.group(page, "Battery Health", "Stopping at 80% keeps the battery healthy when the Mac is usually plugged in.")
        limit = self.pending_limit = self.s["battery"]["chargeLimitPercent"]
        options = [("No limit", None), ("80%", 80)]
        if limit not in (None, 80):
            options.append((f"Unsupported ({limit}%)", limit))
        self.limit_row = self.choice(h, "Charge limit", battery.KEY, options,
                                     subtitle="UPower resumes below 75% and stops at 80% when enabled.")
        self.limit_row.set_sensitive(not self._applying_limit)
        if not battery.matches(battery.thresholds(), limit):
            self.banner.set_title("Charge limit unverified. Choose 80% or No limit and apply.")
            self.banner.set_revealed(True)

    def power_profiles(self, group):
        # Read the daemon's actual choices. Performance is hardware dependent.
        name = "org.freedesktop.UPower.PowerProfiles"
        row = Adw.ComboRow(title="Power mode", sensitive=False)
        group.add(row)
        try:
            proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None, name,
                "/org/freedesktop/UPower/PowerProfiles", name, None)
        except GLib.Error:
            row.set_subtitle("Power profiles unavailable")
            return

        labels = {"power-saver": "Power Saver", "balanced": "Balanced", "performance": "Performance"}
        choices = []
        pending = False

        def refresh(*_):
            profiles = proxy.get_cached_property("Profiles")
            active = proxy.get_cached_property("ActiveProfile")
            values = [p["Profile"] for p in profiles.unpack()] if profiles else []
            available = bool(active and active.unpack() in values)
            with row.handler_block(handler):
                if values != choices:
                    choices[:] = values
                    row.set_model(Gtk.StringList.new([labels.get(v, v) for v in choices]))
                row.set_selected(values.index(active.unpack()) if available else Gtk.INVALID_LIST_POSITION)
                row.set_subtitle("" if available else "Power profiles unavailable")
                row.set_sensitive(available and not pending)

        def changed(*_):
            nonlocal pending
            index = row.get_selected()
            if pending or index >= len(choices):
                return
            value = choices[index]
            pending = True
            row.set_sensitive(False)

            def done(result):
                nonlocal pending
                pending = False
                refresh()
                if result.returncode:
                    self.toast("Couldn’t change power mode")

            in_background(lambda: ok(["powerprofilesctl", "set", value]), done)

        handler = row.connect("notify::selected", changed)
        proxy.connect("g-properties-changed", refresh)
        refresh()

    def apply_system(self):
        if self._applying_limit:
            return
        limit = self.pending_limit
        self._applying_limit = True
        self.limit_row.set_sensitive(False)
        self.banner.set_title("Applying battery limit…")
        self.banner.set_sensitive(False)

        def done(error):
            self._applying_limit = False
            self.limit_row.set_sensitive(True)
            self.banner.set_sensitive(True)
            if error:
                self.banner.set_title(error)
            elif self.pending_limit != limit:
                self.banner.set_title("Apply the new battery charge limit?")
            else:
                self.s = core.load()
                self.banner.set_revealed(False)
                self.toast("Battery limit verified.")

        in_background(lambda: battery.apply_limit(limit), done)

    # -- Touch ID -----------------------------------------------------------------------

    def page_touchid(self, page):
        g = self.group(page, "Fingerprints", "Use Touch ID instead of your password for sudo and unlocking.")
        user = os.environ.get("USER", "")
        loading = Adw.ActionRow(title="Looking for saved fingerprints…")
        g.add(loading)
        actions = self.group(page)
        self.action(actions, "Add a Fingerprint…", lambda: self._enroll(user, page),
                    "Touch the sensor several times when asked", icon="list-add-symbolic")

        def done(result):
            g.remove(loading)
            fingers = re.findall(r"- #\d+: (.+)", result.stdout)
            if result.returncode and not fingers:
                g.add(Adw.ActionRow(title="Couldn't read your fingerprints",
                                    subtitle="The Touch ID sensor didn't answer. Try again after a restart."))
                return
            if not fingers:
                g.add(Adw.ActionRow(title="No fingerprints yet"))
                return
            for f in fingers:
                g.add(Adw.ActionRow(title=f.replace("-", " ").title(), subtitle="Saved"))
            self.action(actions, "Test Touch ID…", lambda: self._test_finger(user),
                        "Check that a saved finger is recognised. Changes nothing.",
                        icon="security-high-symbolic")
            remove = Adw.ActionRow(title="Remove All Fingerprints", activatable=True, css_classes=["error"])
            remove.connect("activated", lambda *_: self._remove_fingers(user))
            actions.add(remove)
        in_background(lambda: ok(["fprintd-list", user]), done)

    def _test_finger(self, user):
        """Touch the sensor once and hear whether the finger is recognised."""
        if self._fprint_busy:
            self.toast("A Touch ID action is already in progress")
            return
        try:
            proc = subprocess.Popen(["fprintd-verify", user], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
        except OSError:
            self.toast("Touch ID isn't available right now")
            return
        self._fprint_busy = True
        cancelled = {"yes": False}
        dialog = Adw.AlertDialog(heading="Test Touch ID", body="Touch the sensor with a saved finger.")
        dialog.add_response("cancel", "Cancel")

        def on_response(*_):
            cancelled["yes"] = True
            if proc.poll() is None:
                proc.terminate()

        dialog.connect("response", on_response)
        dialog.present(self)

        def work():
            try:
                out, _ = proc.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                return "No finger touched the sensor"
            if cancelled["yes"] or proc.returncode < 0:
                return None  # cancelled
            if "verify-match" in out:
                return "Touch ID recognised your finger"
            if "verify-no-match" in out:
                return "That finger wasn't recognised"
            _kind, msg = core.classify_fprint_error(out, proc.returncode, cancelled["yes"])
            return msg

        def finished(message):
            self._fprint_busy = False
            dialog.close()
            if message:
                self.toast(message)
        in_background(work, finished)

    def _enroll(self, user, page):
        """Add a fingerprint, showing fprintd-enroll's progress in a dialog."""
        if self._fprint_busy:
            self.toast("A Touch ID action is already in progress")
            return
        self._fprint_busy = True
        cancelled = {"yes": False}
        proc_box = {"proc": None}
        dialog = Adw.AlertDialog(heading="Add a Fingerprint",
                                 body="Confirm with your password if asked, then touch the Touch ID sensor.")
        bar = Gtk.ProgressBar(margin_top=8)
        dialog.set_extra_child(bar)
        dialog.add_response("cancel", "Cancel")

        def on_response(*_):
            cancelled["yes"] = True
            p = proc_box["proc"]
            if p is not None and p.poll() is None:
                p.terminate()

        dialog.connect("response", on_response)
        dialog.present(self)
        stages = {"n": 0, "total": 10}

        def update(text, fraction=None):
            dialog.set_body(text)
            if fraction is not None:
                bar.set_fraction(fraction)
            return False

        def work():
            # Request interactive Polkit authorization first so stale-agent or
            # cancellation states surface cleanly before claiming the sensor.
            try:
                auth_proc = subprocess.Popen([
                    "pkcheck", "--allow-user-interaction",
                    "--action-id", "net.reactivated.fprint.device.enroll",
                    "--process", str(os.getpid()),
                ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            except OSError:
                auth_proc = None
            if auth_proc is not None:
                proc_box["proc"] = auth_proc
                if cancelled["yes"] and auth_proc.poll() is None:
                    auth_proc.terminate()
                try:
                    auth_out, _ = auth_proc.communicate(timeout=120)
                except subprocess.TimeoutExpired:
                    auth_proc.kill()
                    auth_proc.communicate()
                    return (False, "denied", "Authentication timed out.")
                if cancelled["yes"]:
                    return (False, "cancelled", "")
                if auth_proc.returncode != 0:
                    kind, msg = core.classify_fprint_error(auth_out, auth_proc.returncode, cancelled["yes"])
                    return (False, kind, msg)

            stages["total"] = core.fprint_enroll_stages(default=10)
            GLib.idle_add(update, "Rest your finger on the Touch ID sensor.", 0.0)
            try:
                proc = subprocess.Popen(["fprintd-enroll", user], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, bufsize=1)
            except OSError as e:
                return (False, "unavailable", f"Touch ID sensor is unavailable ({e.strerror}).")
            proc_box["proc"] = proc
            if cancelled["yes"] and proc.poll() is None:
                proc.terminate()

            done_ok = False
            lines = []
            for line in proc.stdout:
                lines.append(line)
                if "enroll-stage-passed" in line:
                    stages["n"] += 1
                    total = max(stages["total"], stages["n"])
                    GLib.idle_add(
                        update,
                        f"Lift your finger and touch again ({stages['n']} of {total}).",
                        min(0.95, stages["n"] / total),
                    )
                elif "enroll-retry-scan" in line or "enroll-swipe-too-short" in line or "enroll-finger-not-centered" in line:
                    GLib.idle_add(update, "Try again: rest your finger flat on the sensor.")
                elif "enroll-completed" in line:
                    done_ok = True
                    GLib.idle_add(update, "Fingerprint saved.", 1.0)
                elif "enroll-duplicate" in line:
                    GLib.idle_add(update, "That finger is already saved.")
                elif "enroll-data-full" in line:
                    GLib.idle_add(update, "Touch ID storage is full.")
            rc = proc.wait()
            if done_ok:
                return (True, "ok", "Fingerprint added")
            kind, msg = core.classify_fprint_error("".join(lines), rc, cancelled["yes"])
            return (False, kind, msg)

        def finished(result):
            self._fprint_busy = False
            done_ok, kind, msg = result
            dialog.close()
            if done_ok:
                spawn(["/run/current-system/sw/bin/aurora-desktop", "generate", "idle"])
                self.toast("Fingerprint added")
            elif kind != "cancelled":
                self.toast(msg or "No fingerprint added")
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
        if self._fprint_busy:
            self.toast("A Touch ID action is already in progress")
            return
        dialog = Adw.AlertDialog(heading="Remove all fingerprints?", body="You'll use your password until you add one again.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("remove", "Remove")
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)

        def answer(_d, r):
            if r != "remove":
                return
            self._fprint_busy = True

            def done(res):
                self._fprint_busy = False
                if res.returncode == 0:
                    spawn(["/run/current-system/sw/bin/aurora-desktop", "generate", "idle"])
                    self.toast("Fingerprints removed")
                else:
                    _kind, msg = core.classify_fprint_error(res.stdout + "\n" + res.stderr, res.returncode)
                    self.toast(msg or "Couldn't remove your fingerprints")
                self._rebuild_page("touchid")

            in_background(lambda: ok(["fprintd-delete", user]), done)

        dialog.connect("response", answer)
        dialog.present(self)

    # -- About ---------------------------------------------------------------------------

    def page_about(self, page):
        osr = {k: v.strip('"') for k, v in
               (l.split("=", 1) for l in Path("/etc/os-release").read_text().splitlines() if "=" in l)}
        # The system's logo, name and version, like the top of About This Mac.
        t = core.theme(self.s)
        head = self.group(page)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=t["space"]["xs"],
                      margin_bottom=t["space"]["lg"])
        logo = core.BRANDING / "poppy-logo.png"
        if logo.exists():
            pic = Gtk.Image.new_from_file(str(logo))
            pic.set_pixel_size(t["control"] * 4)
            pic.set_margin_bottom(t["space"]["sm"])
            box.append(pic)
        box.append(Gtk.Label(label=osr.get("NAME", "PoppyOS"), css_classes=["title-1"]))
        box.append(Gtk.Label(label=f"Version {osr.get('VERSION_ID', '')}".strip(), css_classes=["dim-label"]))
        box.append(Gtk.Label(label="Built on Aurora", css_classes=["caption", "dim-label"]))
        head.add(box)

        g = self.group(page)
        model = Path("/proc/device-tree/model")
        mem = int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) // (1024 * 1024)
        df_lines = run(["df", "-h", "--output=size,avail", "/"]).splitlines()
        df = df_lines[-1].split() if df_lines else []
        rows = [
            ("Model", model.read_text().strip("\x00 \n") if model.exists() else "MacBook Pro"),
            ("Chip", "Apple M4 Pro"),
            ("Memory", f"{next((m for m in (8, 16, 18, 24, 32, 36, 48, 64, 96, 128) if m >= mem), mem)} GB"),
            ("Storage", f"{df[1]} free of {df[0]}" if len(df) == 2 else "—"),
            ("System", osr.get("PRETTY_NAME", "PoppyOS")),
            ("Desktop", run(["hyprctl", "version"]).split("\n")[0].split(" built")[0] or "Hyprland"),
        ]
        for title, value in rows:
            r = Adw.ActionRow(title=title, subtitle=value, subtitle_selectable=True)
            r.add_css_class("property")
            g.add(r)
        files = self.group(page, "Your Settings File", "Every choice here lives in one file that AI agents can edit too.")
        self.action(files, str(core.SETTINGS_PATH).replace(str(core.HOME), "~"),
                    lambda: spawn(["nautilus", "--select", str(core.SETTINGS_PATH)]), "Show in Files",
                    icon="folder-open-symbolic")

    # -- closing --------------------------------------------------------------------

    def _on_close(self, *_):
        if self._applying_limit:
            self.toast("Waiting for battery verification…")
            return True
        self._refresh_now()
        return False


class SettingsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        ui.start_app()
        ui.install_css(settings_css(core.theme()))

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
