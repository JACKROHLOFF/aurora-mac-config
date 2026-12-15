"""Notifications, drawn by Aurora so they look like the rest of the desktop.

The Control Center app is the desktop's notification service (the standard
org.freedesktop.Notifications that every app talks to). A new notification
glides in from the right under the menu bar on a smooth spring (never cropping
text mid-line), then waits in Control Center until you clear it or click it.
"""

import html
import json
import re
import time

from . import ui  # noqa: F401  (must come before Gtk: sets up layer-shell)

import gi  # noqa: E402

gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

from . import core, motion, popup  # noqa: E402

PATH = "/org/freedesktop/Notifications"
IFACE = "org.freedesktop.Notifications"
BAR_SIGNAL = "-RTMIN+9"
MAX_BANNERS = 3
TIMEOUT_MS = {0: 4000, 1: 6000}
EXPIRED, DISMISSED, CLOSED = 1, 2, 3

XML = f"""<node><interface name="{IFACE}">
  <method name="Notify">
    <arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
    <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
    <arg type="a{{sv}}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/>
  </method>
  <method name="CloseNotification"><arg type="u" direction="in"/></method>
  <method name="GetCapabilities"><arg type="as" direction="out"/></method>
  <method name="GetServerInformation">
    <arg type="s" direction="out"/><arg type="s" direction="out"/>
    <arg type="s" direction="out"/><arg type="s" direction="out"/>
  </method>
  <signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
  <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
</interface></node>"""


def css(t):
    sp = t["space"]
    r = t["radius"]
    inner = max(4, r - sp["xs"])
    return f"""
window.aurora-banners {{ background: transparent; }}
.notice {{
  background: alpha(@panels, 0.88);
  border: 1px solid alpha(@surfaceHigh, 0.74);
  border-radius: {r}px;
  padding: {sp['md']}px;
  color: @text;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.09),
    0 12px 28px rgba(0, 0, 0, 0.38);
  transition: background {t['motion']['fast']} {t['motion']['curve']};
}}
.notice:hover {{
  background: alpha(@panels, 0.95);
}}
.notice.urgent {{ border-color: @red; }}
.cc .notice {{
  background: alpha(@surface, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.045);
  border-radius: {inner}px;
  box-shadow: none;
  padding: {sp['sm'] + 2}px;
}}
.cc .notice:hover {{ background: alpha(@surface, 0.88); }}
.notice .app, .notice .when {{
  color: @subtext;
  font-size: {t['fontSize'] - 2}px;
  font-feature-settings: "tnum" 1;
}}
.notice .summary {{ font-weight: 600; letter-spacing: -0.015em; }}
.notice .body {{ color: alpha(@text, 0.90); font-size: {t['fontSize'] - 1}px; }}
.notice .appicon {{ border-radius: {t['radiusSmall']}px; }}
.notice .thumb {{ border-radius: {t['radiusSmall']}px; }}
.notice .dismiss {{
  min-width: {t['control'] - sp['sm']}px; min-height: {t['control'] - sp['sm']}px; padding: 0;
  margin: -{sp['sm']}px 0 0 -{sp['sm']}px; -gtk-icon-size: {sp['md']}px;
  border-radius: 99px; background: @surfaceHigh; color: @text; opacity: 0;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
  transition: opacity {t['motion']['fast']} {t['motion']['curve']};
}}
.notice:hover .dismiss {{ opacity: 1; }}
.notice .actions button {{
  min-height: {t['control']}px; border-radius: {t['radiusSmall']}px;
  background: alpha(@text, 0.09); box-shadow: none; color: @text; font-weight: 500;
}}
.notice .actions button:hover {{ background: @accent; color: @crust; }}
.cc .clear {{
  min-height: {t['control'] - sp['xs']}px; padding: 0 {sp['md']}px; border-radius: 99px;
  background: alpha(@surface, 0.8); box-shadow: none; color: @text; font-weight: 500;
}}
.cc .clear:hover {{ background: @surfaceHigh; }}
.cc .empty {{ color: @overlay; margin: {sp['md']}px 0; }}
"""


# --- pictures --------------------------------------------------------------------

def _texture(data):
    try:
        w, h, stride, alpha, _bits, _channels, raw = data
        fmt = Gdk.MemoryFormat.R8G8B8A8 if alpha else Gdk.MemoryFormat.R8G8B8
        return Gdk.MemoryTexture.new(w, h, fmt, GLib.Bytes.new(bytes(raw)), stride)
    except (TypeError, ValueError, GLib.Error):
        return None


def _picture(value):
    if not value:
        return None
    if value.startswith("file://"):
        value = GLib.filename_from_uri(value)[0]
    if value.startswith("/"):
        return ("file", value)
    return ("icon", value)


def _app_icon(n_app, app_icon, entry):
    for name in filter(None, (entry, n_app.lower().replace(" ", "-"))):
        try:
            info = Gio.DesktopAppInfo.new(name if name.endswith(".desktop") else name + ".desktop")
        except TypeError:
            info = None
        if info and info.get_icon():
            return ("gicon", info.get_icon()), info.get_name()
    return _picture(app_icon), None


def image(pic, size, css_class):
    kind, value = pic
    if kind == "texture":
        img = Gtk.Image.new_from_paintable(value)
    elif kind == "file":
        img = Gtk.Image.new_from_file(value)
    elif kind == "gicon":
        img = Gtk.Image.new_from_gicon(value)
    else:
        img = Gtk.Image.new_from_icon_name(value)
    img.set_pixel_size(size)
    img.add_css_class(css_class)
    img.set_valign(Gtk.Align.START)
    return img


def when(t0):
    ago = time.time() - t0
    if ago < 60:
        return "now"
    if ago < 3600:
        return f"{int(ago // 60)}m ago"
    if ago < 12 * 3600:
        return f"{int(ago // 3600)}h ago"
    return time.strftime("%a %-I:%M %p", time.localtime(t0))


# --- one notification, as a card ------------------------------------------------------

def card(n, center, after_click=None):
    t = core.theme()
    sp = t["space"]
    box = Gtk.Box(spacing=sp["sm"] + 2)
    if n["icon"] or n["image"]:
        box.append(image(n["icon"] or n["image"], t["control"] + sp["xs"], "appicon"))

    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, spacing=2)
    top = Gtk.Box(spacing=sp["xs"])
    top.append(Gtk.Label(label=n["appName"], xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END,
                         css_classes=["app"]))
    stamp = Gtk.Label(label=when(n["time"]), css_classes=["when"])
    top.append(stamp)
    text.append(top)
    if n["summary"]:
        text.append(Gtk.Label(label=n["summary"], xalign=0, wrap=True, lines=2, max_width_chars=1,
                              wrap_mode=Pango.WrapMode.WORD_CHAR, ellipsize=Pango.EllipsizeMode.END,
                              css_classes=["summary"]))
    if n["body"]:
        text.append(Gtk.Label(label=n["body"], xalign=0, wrap=True, lines=3, max_width_chars=1,
                              wrap_mode=Pango.WrapMode.WORD_CHAR, ellipsize=Pango.EllipsizeMode.END,
                              css_classes=["body"]))
    buttons = [(k, label) for k, label in n["actions"] if k != "default" and label]
    if buttons:
        row = Gtk.Box(spacing=sp["xs"], homogeneous=True, css_classes=["actions"], margin_top=sp["xs"])
        for key, label in buttons[:3]:
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda _b, k=key: (center.invoke(n["id"], k), after_click and after_click()))
            row.append(b)
        text.append(row)
    box.append(text)

    if n["icon"] and n["image"]:
        box.append(image(n["image"], t["control"] + sp["md"], "thumb"))

    over = Gtk.Overlay(css_classes=["notice"] + (["urgent"] if n["urgency"] == 2 else []))
    over.set_child(box)
    dismiss = Gtk.Button(icon_name="window-close-symbolic", css_classes=["dismiss"],
                         halign=Gtk.Align.START, valign=Gtk.Align.START, tooltip_text="Clear")
    dismiss.connect("clicked", lambda *_: center.close(n["id"], DISMISSED))
    over.add_overlay(dismiss)

    click = Gtk.GestureClick()
    click.connect("released", lambda *_: (center.invoke(n["id"]), after_click and after_click()))
    box.add_controller(click)
    over.stamp = stamp
    return over


# --- smooth spring-gliding banner slot -----------------------------------------------

class _BannerSlot(Gtk.Widget):
    """Glides a notification banner in horizontally from the right edge on a spring."""

    def __init__(self, on_closed):
        super().__init__()
        self.child_widget = None
        self.progress = 0.0
        self.closing = False
        self.on_closed = on_closed
        self._alloc_w = 0
        self._alloc_h = 0

        self.anim = motion.Spring(self, self._step, self._done)

    def set_content(self, widget):
        if self.child_widget is not None:
            self.child_widget.unparent()
        self.child_widget = widget
        if widget is not None:
            widget.set_parent(self)

    def open(self):
        self.closing = False
        self.anim.move(1.0, ui.SPRINGS["banner"], core.load())

    def close(self):
        if not self.closing:
            self.closing = True
            self.anim.move(0.0, ui.SPRINGS["dismiss"], core.load())

    def _step(self, value):
        self.progress = value
        self.queue_resize()
        self.queue_draw()

    def _done(self):
        if self.closing:
            self.on_closed()

    def do_measure(self, orientation, for_size):
        if not self.child_widget:
            return 0, 0, -1, -1
        m, n, _b1, _b2 = self.child_widget.measure(orientation, for_size)
        if orientation == Gtk.Orientation.VERTICAL:
            # Make room progressively on arrival as well as on departure.
            factor = min(1.0, max(0.0, self.progress))
            lo = round(m * factor)
            return lo, max(lo, round(n * factor)), -1, -1
        return m, n, -1, -1

    def do_size_allocate(self, width, height, baseline):
        self._alloc_w, self._alloc_h = width, height
        if self.child_widget:
            _, nat_h, _, _ = self.child_widget.measure(Gtk.Orientation.VERTICAL, width)
            self.child_widget.allocate(width, max(height, nat_h), -1, None)

    def do_snapshot(self, snapshot):
        if not self.child_widget:
            return
        p = self.progress
        if p == 1:
            self.snapshot_child(self.child_widget, snapshot)
            return
        # Glide in from +44px on the right with subtle 0.95 -> 1.0 scale.
        dx = (1.0 - p) * 44.0
        sc = 0.95 + 0.05 * p
        cx, cy = self._alloc_w / 2, self._alloc_h / 2
        alpha = motion.opacity(p)
        snapshot.save()
        snapshot.push_opacity(alpha)
        snapshot.translate(Graphene.Point().init(cx + dx, cy))
        snapshot.scale(max(0.1, sc), max(0.1, sc))
        snapshot.translate(Graphene.Point().init(-cx, -cy))
        self.snapshot_child(self.child_widget, snapshot)
        snapshot.pop()
        snapshot.restore()


# --- the service -------------------------------------------------------------------

class Center:
    def __init__(self, app):
        self.items = []
        self.next_id = 1
        self.dnd = core.notification_state()["dnd"]
        self.conn = None
        self.watchers = []
        self.banners = Banners(app, self)
        self.node = Gio.DBusNodeInfo.new_for_xml(XML)
        Gio.bus_own_name(Gio.BusType.SESSION, IFACE, Gio.BusNameOwnerFlags.REPLACE,
                         self._got_bus, None, self._lost)
        self._changed()

    def _got_bus(self, conn, _name):
        self.conn = conn
        conn.register_object(PATH, self.node.interfaces[0], self._call, None, None)

    def _lost(self, _conn, _name):
        print("aurora-controlcenter: another program is showing notifications", flush=True)

    def _call(self, _conn, _sender, _path, _iface, method, params, invocation):
        if method == "Notify":
            nid = self.notify(*params.unpack())
            invocation.return_value(GLib.Variant("(u)", (nid,)))
        elif method == "CloseNotification":
            self.close(params.unpack()[0], CLOSED)
            invocation.return_value(None)
        elif method == "GetCapabilities":
            invocation.return_value(GLib.Variant("(as)", (["actions", "body", "icon-static", "persistence"],)))
        elif method == "GetServerInformation":
            invocation.return_value(GLib.Variant("(ssss)", ("Aurora", "Aurora", "1.0", "1.2")))

    def _emit(self, signal, fmt, values):
        if self.conn:
            self.conn.emit_signal(None, PATH, IFACE, signal, GLib.Variant(fmt, values))

    def notify(self, app_name, replaces_id, app_icon, summary, body, actions, hints, timeout):
        old = next((n for n in self.items if n["id"] == replaces_id), None) if replaces_id else None
        nid = old["id"] if old else self._new_id()
        if old:
            self.items.remove(old)
        entry = hints.get("desktop-entry") or ""
        icon, name = _app_icon(app_name, app_icon, entry)
        data = hints.get("image-data") or hints.get("image_data") or hints.get("icon_data")
        tex = _texture(data) if data else None
        pic = ("texture", tex) if tex else _picture(hints.get("image-path") or hints.get("image_path") or "")
        if icon == pic:
            pic = None
        n = {
            "id": nid,
            "appName": name or app_name or "Notification",
            "summary": _plain(summary),
            "body": _plain(body),
            "actions": list(zip(actions[0::2], actions[1::2])),
            "urgency": int(hints.get("urgency", 1)),
            "transient": bool(hints.get("transient")),
            "time": time.time(),
            "icon": icon,
            "image": pic,
            "timeout": timeout,
        }
        self.items.insert(0, n)
        if not self.dnd or n["urgency"] == 2:
            self.banners.show(n)
        self._changed()
        return nid

    def close(self, nid, reason):
        n = next((n for n in self.items if n["id"] == nid), None)
        self.banners.hide(nid)
        if n:
            self.items.remove(n)
            self._emit("NotificationClosed", "(uu)", (nid, reason))
            self._changed()

    def invoke(self, nid, key="default"):
        n = next((n for n in self.items if n["id"] == nid), None)
        if n and any(k == key for k, _ in n["actions"]):
            self._emit("ActionInvoked", "(us)", (nid, key))
        self.close(nid, DISMISSED)

    def clear(self):
        for n in list(self.items):
            self.close(n["id"], DISMISSED)

    def banner_done(self, nid):
        n = next((n for n in self.items if n["id"] == nid), None)
        if n and n["transient"]:
            self.close(nid, EXPIRED)

    def set_dnd(self, on):
        self.dnd = on
        if on:
            for n in self.items:
                if n["urgency"] != 2:
                    self.banners.hide(n["id"])
        self._changed()

    def _new_id(self):
        nid = self.next_id
        self.next_id += 1
        return nid

    def _changed(self):
        state = {"count": len(self.items), "dnd": self.dnd}
        if state != core.notification_state() or not core.NOTIFICATIONS.exists():
            core.NOTIFICATIONS.parent.mkdir(parents=True, exist_ok=True)
            tmp = core.NOTIFICATIONS.with_suffix(".tmp")
            tmp.write_text(json.dumps(state))
            tmp.replace(core.NOTIFICATIONS)
            core.spawn(["pkill", BAR_SIGNAL, "-x", r"(\.waybar-wrapped|waybar)"])
        for watch in self.watchers:
            watch()


def _plain(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


# --- banners -------------------------------------------------------------------

class Banners(Gtk.ApplicationWindow):
    """New notifications, stacked under the right end of the menu bar."""

    def __init__(self, app, center):
        super().__init__(application=app, decorated=False, css_classes=["aurora-banners"])
        self.center = center
        Layer.init_for_window(self)
        Layer.set_namespace(self, "aurora-notification")
        Layer.set_layer(self, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
        Layer.set_anchor(self, Layer.Edge.TOP, True)
        Layer.set_anchor(self, Layer.Edge.RIGHT, True)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                           margin_top=core.theme()["space"]["xs"],
                           margin_bottom=core.theme()["space"]["lg"])
        self.set_child(self.box)
        self.shown = {}  # id -> {"slot": _BannerSlot, "timer": source id}

    def _place(self):
        monitor, _x, _y = popup.focused_monitor()
        Layer.set_monitor(self, monitor)
        Layer.set_margin(self, Layer.Edge.TOP, 0)
        Layer.set_margin(self, Layer.Edge.RIGHT, 0)

    def show(self, n):
        t = core.theme()
        is_new = n["id"] not in self.shown
        if not is_new:
            self._stop_timer(n["id"])
            slot = self.shown[n["id"]]["slot"]
        else:
            slot = _BannerSlot(on_closed=lambda nid=n["id"]: self._removed(nid))
            self.box.prepend(slot)
            self.shown[n["id"]] = {"slot": slot, "timer": 0}
        c = card(n, self.center)
        c.set_size_request(t["panelWidth"], -1)
        # Left margin gives drop shadow breathing room; right & top sit `edge` (8px) from screen/menu bar.
        c.set_margin_start(t["space"]["xl"])
        c.set_margin_end(t["edge"])
        c.set_margin_top(t["space"]["xs"])
        c.set_margin_bottom(t["space"]["xs"])
        slot.set_content(c)

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self._stop_timer(n["id"]))
        motion.connect("leave", lambda *_: self._start_timer(n))
        c.add_controller(motion)

        if not self.get_visible():
            self._place()
            self.present()
        if is_new or slot.closing:
            slot.open()
        self._start_timer(n)

        live = [i for i, entry in self.shown.items() if not entry["slot"].closing and i != n["id"]]
        for old in live[:max(0, len(live) + 1 - MAX_BANNERS)]:
            self.hide(old)

    def _start_timer(self, n):
        entry = self.shown.get(n["id"])
        if not entry or entry["slot"].closing or n["urgency"] == 2 or n["timeout"] == 0:
            return
        self._stop_timer(n["id"])
        ms = n["timeout"] if n["timeout"] > 0 else TIMEOUT_MS.get(n["urgency"], 6000)
        self.shown[n["id"]]["timer"] = GLib.timeout_add(ms, self._expire, n["id"])

    def _stop_timer(self, nid):
        entry = self.shown.get(nid)
        if entry and entry["timer"]:
            GLib.source_remove(entry["timer"])
            entry["timer"] = 0

    def _expire(self, nid):
        if nid in self.shown:
            self.shown[nid]["timer"] = 0
        self.hide(nid)
        self.center.banner_done(nid)
        return False

    def hide(self, nid):
        entry = self.shown.get(nid)
        if not entry:
            return
        self._stop_timer(nid)
        entry["slot"].close()

    def _removed(self, nid):
        self._stop_timer(nid)
        entry = self.shown.pop(nid, None)
        if entry:
            slot = entry["slot"]
            slot.set_content(None)
            if slot.get_parent() is self.box:
                self.box.remove(slot)
        if not self.shown:
            self.set_visible(False)
