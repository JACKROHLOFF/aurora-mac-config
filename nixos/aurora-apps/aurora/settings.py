"""Settings: the Mac-style settings app.

Choices that last (Dock, Menu Bar, Appearance, Trackpad...) go into
settings.json and apply right away through `aurora-desktop refresh`. Things
that change all the time (Wi-Fi, Bluetooth, volume, brightness) talk straight
to the services that run them. When the window closes, changes to
settings.json are committed to git so they can be undone.

    aurora-settings [--page wifi|bluetooth|sound|displays|desktop|menubar|
                     appearance|motion|input|lock|notifications|battery|touchid|about]
"""

import os
import re
import shlex
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import core  # noqa: E402

APP_ID = "dev.aurora.Settings"


# --- helpers -------------------------------------------------------------------

def run(cmd, timeout=8):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ok(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def spawn(cmd):
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def in_background(work, done):
    """Run work() on a thread, then done(result) back on the GTK thread."""
    def go():
        result = work()
        GLib.idle_add(lambda: (done(result), False)[1])
    threading.Thread(target=go, daemon=True).start()


def app_css(t):
    """The look our own apps share: accent colour and macOS window buttons."""
    c = t["colors"]
    return core.gtk_colors(t) + f"""
:root {{
  --accent-bg-color: #{c['accent']};
  --accent-color: #{c['accent']};
  --accent-fg-color: #{c['crust']};
  --window-radius: {t['radius']}px;
}}
windowcontrols > button {{ min-width: 14px; min-height: 14px; padding: 0; margin: 0 4px; background: none; box-shadow: none; }}
windowcontrols > button > image {{
  min-width: 14px; min-height: 14px; padding: 0; border-radius: 99px;
  color: transparent; -gtk-icon-size: 9px;
  transition: color 120ms ease-out;
}}
windowcontrols > button.close > image {{ background: #{c['close']}; }}
windowcontrols > button.maximize > image {{ background: #{c['zoom']}; }}
windowcontrols > button.minimize > image {{ background: #febc2e; }}
windowcontrols:hover > button > image {{ color: rgba(0, 0, 0, 0.55); }}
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
        side_view.add_top_bar(Adw.HeaderBar(show_title=False))
        side_view.set_content(Gtk.ScrolledWindow(child=self.sidebar, vexpand=True))
        side_page = Adw.NavigationPage(title="Settings", child=side_view)

        # Content
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150)
        content_view = Adw.ToolbarView()
        content_view.add_top_bar(Adw.HeaderBar())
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
        self.content_page.set_title(next(e[1] for e in PAGES if e and e[0] == pid))

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=3))

    # -- settings.json bindings -------------------------------------------------------

    def change(self, key, value, label=None):
        if core.get(self.s, key) == value:
            return
        core.set_value(key, value)
        self.s = core.load()
        self.changed.append(label or key)
        parts = core.parts_for(key)
        if "system" in parts:
            self.banner.set_revealed(True)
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

    def link(self, group, title, cmd, subtitle=None, icon="adw-external-link-symbolic"):
        row = Adw.ActionRow(title=title, subtitle=subtitle or "", activatable=True)
        row.add_suffix(Gtk.Image(icon_name=icon))
        row.connect("activated", lambda *_: spawn(cmd))
        group.add(row)
        return row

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

        adv = self.group(page)
        self.link(adv, "Network Settings…", ["nm-connection-editor"], "Saved networks, VPN, wired and advanced options")
        self._load_networks()

    def _load_networks(self, rescan=False):
        def work():
            out = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list",
                       "--rescan", "yes" if rescan else "auto"], timeout=20)
            nets = {}
            for line in out.splitlines():
                fields = re.split(r"(?<!\\):", line)
                if len(fields) < 4:
                    continue
                inuse, ssid, signal, security = (f.replace("\\:", ":") for f in fields[:4])
                if not ssid:
                    continue
                sig = int(signal or 0)
                prev = nets.get(ssid)
                if not prev or inuse == "*" or (sig > prev["signal"] and not prev["inuse"]):
                    nets[ssid] = {"inuse": inuse == "*", "signal": sig, "security": security}
            return sorted(nets.items(), key=lambda kv: (not kv[1]["inuse"], -kv[1]["signal"]))

        def done(nets):
            for r in self.wifi_rows:
                self.wifi_group.remove(r)
            self.wifi_rows = []
            if not nets:
                r = Adw.ActionRow(title="No networks found", subtitle="Wi-Fi may be off")
                self.wifi_group.add(r)
                self.wifi_rows.append(r)
            for ssid, n in nets:
                level = "excellent" if n["signal"] > 75 else "good" if n["signal"] > 50 else "ok" if n["signal"] > 25 else "weak"
                sub = "Connected" if n["inuse"] else ("Secured" if n["security"] else "Open")
                r = Adw.ActionRow(title=GLib.markup_escape_text(ssid), subtitle=sub, activatable=not n["inuse"])
                r.add_prefix(Gtk.Image(icon_name=f"network-wireless-signal-{level}-symbolic"))
                if n["inuse"]:
                    r.add_suffix(Gtk.Image(icon_name="object-select-symbolic"))
                elif n["security"]:
                    r.add_suffix(Gtk.Image(icon_name="channel-secure-symbolic"))
                r.connect("activated", lambda _r, s=ssid, sec=bool(n["security"]): self._join(s, sec))
                self.wifi_group.add(r)
                self.wifi_rows.append(r)
        in_background(work, done)

    def _join(self, ssid, secured, password=None):
        self.toast(f"Joining {ssid}…")
        cmd = ["nmcli", "dev", "wifi", "connect", ssid] + (["password", password] if password else [])

        def done(res):
            if res.returncode == 0:
                self.toast(f"Connected to {ssid}")
                self._load_networks()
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
        more = self.group(page)
        self.link(more, "Add a Device…", ["blueman-manager"], "Pair headphones, keyboards, mice and more",
                  icon="list-add-symbolic")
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
                r = Adw.ActionRow(title="No devices yet", subtitle="Use “Add a Device…” to pair one")
                self.bt_group.add(r)
                self.bt_rows.append(r)
            for mac, name, connected, icon in devices:
                r = Adw.ActionRow(title=GLib.markup_escape_text(name), subtitle="Connected" if connected else "Not connected",
                                  activatable=True)
                r.add_prefix(Gtk.Image(icon_name=f"{icon}-symbolic"))
                action = "disconnect" if connected else "connect"
                r.add_suffix(Gtk.Label(label="Disconnect" if connected else "Connect", css_classes=["dim-label"]))
                r.connect("activated", lambda _r, m=mac, a=action, n=name: self._bt(a, m, n))
                self.bt_group.add(r)
                self.bt_rows.append(r)
        in_background(work, done)

    def _bt(self, action, mac, name):
        self.toast(f"{'Connecting to' if action == 'connect' else 'Disconnecting'} {name}…")
        in_background(lambda: ok(["bluetoothctl", action, mac]),
                      lambda res: (self.toast(f"{name}: {'done' if res.returncode == 0 else 'didn’t work'}"),
                                   self._load_devices()))

    # -- Sound -----------------------------------------------------------------------

    def _wpctl_nodes(self, kind):
        """Sinks or Sources from `wpctl status`: [(id, name, is_default)]."""
        out = run(["wpctl", "status"])
        audio = out.split("Video")[0]
        m = re.search(rf"{kind}:\n(.*?)(?:\n\s*[│├└]─|\n\n)", audio, re.S)
        nodes = []
        if m:
            for line in m.group(1).splitlines():
                n = re.search(r"(\*)?\s+(\d+)\.\s+(.+?)\s+\[vol", line)
                if n:
                    nodes.append((n.group(2), n.group(3).strip(), bool(n.group(1))))
        return nodes

    def _volume(self, target):
        out = run(["wpctl", "get-volume", target])
        m = re.search(r"Volume: ([\d.]+)", out)
        return (float(m.group(1)) * 100 if m else 50), "MUTED" in out

    def page_sound(self, page):
        for kind, target, title in (("Sinks", "@DEFAULT_AUDIO_SINK@", "Output"),
                                    ("Sources", "@DEFAULT_AUDIO_SOURCE@", "Input")):
            g = self.group(page, title)
            nodes = self._wpctl_nodes(kind)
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
        more = self.group(page)
        self.link(more, "Advanced Sound Settings…", ["pwvucontrol"], "Per-app volume and every device")

    # -- Displays -------------------------------------------------------------------

    def page_displays(self, page):
        g = self.group(page, "Built-in Display")
        parts = run(["brightnessctl", "-m"]).strip().split(",")
        level = float(parts[3].rstrip("%")) if len(parts) > 3 else 50
        self.slider(g, "Brightness", 1, 100, level, lambda v: ok(["brightnessctl", "-e4", "-n2", "set", f"{int(v)}%"]),
                    icon="display-brightness-symbolic")
        self.choice(g, "Size of text and windows", "display.scale",
                    [("More space (1×)", 1), ("1.25×", 1.25), ("1.5×", 1.5), ("1.6×", 1.6),
                     ("1.75×", 1.75), ("Default (2×)", 2)])
        more = self.group(page, "Other Displays")
        self.link(more, "Arrange Displays…", ["nwg-displays"], "Position, resolution and scale of external screens")

    # -- Desktop & Dock ---------------------------------------------------------------

    def page_desktop(self, page):
        d = self.group(page, "Dock")
        self.switch(d, "Show the Dock", "dock.enabled")
        self.switch(d, "Hide automatically", "dock.autoHide", "Shows when you move the pointer to its edge")
        self.choice(d, "Position", "dock.position", [("Bottom", "bottom"), ("Left", "left"), ("Right", "right")])
        self.choice(d, "Size", "dock.iconSize", [("Small", 36), ("Medium", 44), ("Large", 56), ("Extra large", 68)])

        w = self.group(page, "Windows")
        self.switch(w, "Title bars", "windows.titleBars", "Red and green buttons on top of every window")
        self.choice(w, "Space between windows", "windows.gaps",
                    [("None", "none"), ("Compact", "compact"), ("Comfortable", "comfortable")])
        self.switch(w, "Focus follows the pointer", "windows.focusFollowsMouse",
                    "The window under the pointer becomes active without a click")

        c = self.group(page, "Control Center")
        self.switch(c, "Control Center", "controlCenter.enabled",
                    "Quick toggles, sliders and notifications from the top right of the menu bar")

    # -- Menu Bar -------------------------------------------------------------------

    def page_menubar(self, page):
        g = self.group(page, "Show in the Menu Bar")
        self.switch(g, "Name of the active app", "topBar.showAppName")
        self.switch(g, "Desktop dots", "topBar.showDesktopDots", "Only when you use more than one desktop")
        self.switch(g, "Battery percentage", "topBar.showBatteryPercent")
        clock = self.group(page, "Clock")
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
        dnd = run(["swaync-client", "-D", "-sw"]).strip() == "true"
        row = Adw.SwitchRow(title="Do Not Disturb", subtitle="Keep notifications in the Control Center without showing them",
                            active=dnd)
        row.connect("notify::active", lambda r, _p: ok(["swaync-client", "-dn" if r.get_active() else "-df", "-sw"]))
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
        self.slider(t, "Pointer speed", -1, 1, self.s["input"]["pointerSpeed"],
                    lambda v: self.change("input.pointerSpeed", round(v, 2), "Pointer speed"), step=0.05)

    # -- Lock Screen ------------------------------------------------------------------

    def page_lock(self, page):
        g = self.group(page)
        self.switch(g, "Lock automatically", "lock.enabled")
        self.choice(g, "Lock after", "lock.afterMinutes",
                    [("1 minute", 1), ("2 minutes", 2), ("5 minutes", 5), ("10 minutes", 10),
                     ("15 minutes", 15), ("30 minutes", 30), ("1 hour", 60)])
        self.switch(g, "Lock before sleep", "lock.beforeSleep")
        now = self.group(page)
        self.link(now, "Lock Now", ["aurora-desktop", "lock"], "Or press ⌘ L", icon="system-lock-screen-symbolic")

    # -- Battery ----------------------------------------------------------------------

    def page_battery(self, page):
        g = self.group(page, "Battery")
        dev = next((l.strip() for l in run(["upower", "-e"]).splitlines() if "battery" in l.lower()), None)
        info = run(["upower", "-i", dev]) if dev else ""
        field = lambda name: (re.search(rf"{name}:\s+(.+)", info) or [None, "—"])[1].strip()
        for title, name in (("Level", "percentage"), ("State", "state"), ("Time to empty", "time to empty"),
                            ("Time to full", "time to full"), ("Health", "capacity")):
            value = field(name)
            if value.endswith("%"):
                value = f"{float(value.rstrip('%')):.0f}%"
            if value != "—":
                g.add(Adw.ActionRow(title=title, subtitle=value.replace("-", " ")))
        h = self.group(page, "Battery Health", "Stopping at 80% keeps the battery healthy when the Mac is usually plugged in.")
        self.choice(h, "Charge limit", "battery.chargeLimitPercent", [("No limit", None), ("80%", 80)],
                    subtitle="Takes effect after Apply (asks for your password)")

    def apply_system(self):
        script = core.REPO / "apply.sh"
        spawn(["foot", "--app-id=aurora-apply", "-e", "sh", "-c",
               f"{shlex.quote(str(script))} switch; echo; read -p 'Press Enter to close this window.' _"])
        self.banner.set_revealed(False)

    # -- Touch ID -----------------------------------------------------------------------

    def page_touchid(self, page):
        g = self.group(page, "Fingerprints", "Use Touch ID instead of your password for sudo and unlocking.")
        user = os.environ.get("USER", "")
        out = run(["fprintd-list", user])
        fingers = re.findall(r"- #\d+: (.+)", out)
        if fingers:
            for f in fingers:
                g.add(Adw.ActionRow(title=f.replace("-", " ").title(), subtitle="Saved"))
        else:
            g.add(Adw.ActionRow(title="No fingerprints yet"))
        actions = self.group(page)
        self.link(actions, "Add a Fingerprint…",
                  ["foot", "--app-id=aurora-touchid", "-e", "sh", "-c",
                   f"fprintd-enroll {shlex.quote(user)}; read -p 'Press Enter to close.' _"],
                  "Touch the sensor several times when asked", icon="list-add-symbolic")
        if fingers:
            remove = Adw.ActionRow(title="Remove All Fingerprints", activatable=True, css_classes=["error"])
            remove.connect("activated", lambda *_: self._remove_fingers(user))
            actions.add(remove)

    def _remove_fingers(self, user):
        dialog = Adw.AlertDialog(heading="Remove all fingerprints?", body="You'll use your password until you add one again.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("remove", "Remove")
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, r: r == "remove" and (ok(["fprintd-delete", user]), self.toast("Fingerprints removed")))
        dialog.present(self)

    # -- About ---------------------------------------------------------------------------

    def page_about(self, page):
        g = self.group(page)
        model = Path("/proc/device-tree/model")
        osr = dict(l.split("=", 1) for l in Path("/etc/os-release").read_text().splitlines() if "=" in l)
        mem = int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) // (1024 * 1024)
        df = run(["df", "-h", "--output=size,avail", "/"]).splitlines()[-1].split()
        rows = [
            ("Model", model.read_text().strip("\x00 \n") if model.exists() else "MacBook Pro"),
            ("Chip", "Apple M4 Pro"),
            ("Memory", f"{next((m for m in (8, 16, 18, 24, 32, 36, 48, 64, 96, 128) if m >= mem), mem)} GB"),
            ("Storage", f"{df[1]} free of {df[0]}" if len(df) == 2 else "—"),
            ("System", osr.get("PRETTY_NAME", "NixOS").strip('"')),
            ("Desktop", run(["hyprctl", "version"]).split("\n")[0].split(" built")[0] or "Hyprland"),
        ]
        for title, value in rows:
            r = Adw.ActionRow(title=title, subtitle=value, subtitle_selectable=True)
            r.add_css_class("property")
            g.add(r)
        files = self.group(page, "Your Settings File", "Every choice here lives in one file that AI agents can edit too.")
        self.link(files, str(core.SETTINGS_PATH).replace(str(core.HOME), "~"),
                  ["nautilus", "--select", str(core.SETTINGS_PATH)], icon="folder-open-symbolic")

    # -- closing --------------------------------------------------------------------

    def _on_close(self, *_):
        self._refresh_now()
        if self.changed and (core.REPO / ".git").exists():
            names = list(dict.fromkeys(self.changed))
            msg = "Settings: " + ", ".join(names[:6]) + ("…" if len(names) > 6 else "")
            rel = os.path.relpath(core.SETTINGS_PATH, core.REPO)
            ok(["git", "-C", str(core.REPO), "add", rel])
            ok(["git", "-C", str(core.REPO), "commit", "-q", "-m", msg, "--", rel])
        return False


class SettingsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        provider = Gtk.CssProvider()
        provider.load_from_string(app_css(core.theme()))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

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
