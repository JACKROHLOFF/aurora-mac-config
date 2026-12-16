"""Popups that grow out of the thing you clicked.

The App Library, Control Center and  menu are all a `Popup`: a transparent
layer over the whole screen holding one card. The card springs out of an
anchor point (the Dock icon, the menu bar corner) along a gentle curve, and
shrinks back into it when it closes. A click outside the card, or Esc,
closes it.

    popup = Popup(app, card_child)
    popup.show_at((x, y), "top-right")   # anchor in screen pixels; which card corner sits there

Origins: "top-left", "top-right", "bottom-left", "bottom-right",
"bottom-center", "top-center", "left-center", "right-center".
"""

from . import ui  # noqa: F401  (sets up gi and drops LD_PRELOAD first)

import gi  # noqa: E402

gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Adw, Gdk, Graphene, Gsk, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

from . import core  # noqa: E402

START_SCALE = 0.2  # how small the card starts, as a share of its size


def focused_monitor():
    """The (Gdk.Monitor, x, y) the pointer and keyboard are on."""
    name = next((m["name"] for m in core.hyprctl_json("monitors") or [] if m.get("focused")), None)
    monitors = Gdk.Display.get_default().get_monitors()
    for i in range(monitors.get_n_items()):
        m = monitors.get_item(i)
        if m.get_connector() == name:
            g = m.get_geometry()
            return m, g.x, g.y
    m = monitors.get_item(0)
    return m, 0, 0


class _Stage(Gtk.Widget):
    """Places the card against the anchor and draws it mid-animation."""

    def __init__(self, card):
        super().__init__()
        self.card = card
        card.set_parent(self)
        self.anchor = (0, 0)
        self.origin = "top-left"
        self.edge = 8
        self.progress = 1.0
        self.rect = (0, 0, 0, 0)

    def do_measure(self, orientation, for_size):
        return 0, 0, -1, -1

    def do_size_allocate(self, width, height, baseline):
        _, cw, _, _ = self.card.measure(Gtk.Orientation.HORIZONTAL, -1)
        cw = min(cw, width - 2 * self.edge)
        _, ch, _, _ = self.card.measure(Gtk.Orientation.VERTICAL, cw)
        ch = min(ch, height - 2 * self.edge)
        ax, ay = self.anchor
        vert, _, horiz = self.origin.partition("-")
        x = {"left": ax, "right": ax - cw, "center": ax - cw / 2}[horiz]
        if vert == "left":
            x, y = ax, ay - ch / 2
        elif vert == "right":
            x, y = ax - cw, ay - ch / 2
        else:
            y = ay if vert == "top" else ay - ch
        # Keep the whole card on screen, `edge` from every side.
        x = max(self.edge, min(x, width - self.edge - cw))
        y = max(self.edge, min(y, height - self.edge - ch))
        self.rect = (x, y, cw, ch)
        self.card.allocate(int(cw), int(ch), -1, Gsk.Transform.new().translate(Graphene.Point().init(x, y)))

    def do_snapshot(self, snapshot):
        p = self.progress
        if p >= 0.999:
            self.snapshot_child(self.card, snapshot)
            return
        x, y, w, h = self.rect
        ax, ay = self.anchor
        cx, cy = x + w / 2, y + h / 2
        # The card's centre travels from the anchor to its place along a
        # curve (a quadratic Bézier bending through the anchor's column),
        # so it swings out of the corner instead of sliding in a straight line.
        kx, ky = ax, cy
        q = max(0.0, p)
        px = (1 - q) ** 2 * ax + 2 * (1 - q) * q * kx + q * q * cx
        py = (1 - q) ** 2 * ay + 2 * (1 - q) * q * ky + q * q * cy
        if p > 1:  # spring overshoot: grow a touch past full size in place
            px, py = cx, cy
        scale = START_SCALE + (1 - START_SCALE) * p
        snapshot.save()
        snapshot.push_opacity(min(1.0, max(0.0, p * 1.6)))
        snapshot.translate(Graphene.Point().init(px, py))
        snapshot.scale(scale, scale)
        snapshot.translate(Graphene.Point().init(-cx, -cy))
        self.snapshot_child(self.card, snapshot)
        snapshot.pop()
        snapshot.restore()

    def inside_card(self, x, y):
        cx, cy, w, h = self.rect
        return cx <= x <= cx + w and cy <= y <= cy + h


class Popup(Gtk.ApplicationWindow):
    def __init__(self, app, child, width=None):
        super().__init__(application=app, decorated=False)
        self.add_css_class("aurora-popup")
        self.on_closed = None
        self.closing = False

        Layer.init_for_window(self)
        Layer.set_namespace(self, "aurora-popup")
        Layer.set_layer(self, Layer.Layer.OVERLAY)
        Layer.set_exclusive_zone(self, -1)  # cover the menu bar and Dock too
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.EXCLUSIVE)
        for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
            Layer.set_anchor(self, edge, True)

        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["popup-card"])
        if width:
            self.card.set_size_request(width, -1)
        self.card.append(child)
        self.stage = _Stage(self.card)
        self.set_child(self.stage)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("pressed", self._pressed)
        self.stage.add_controller(click)

        target = Adw.CallbackAnimationTarget.new(self._step)
        self.anim = Adw.SpringAnimation.new(self.stage, 0.0, 1.0, Adw.SpringParams.new(0.8, 1.0, 320.0), target)
        self.anim.connect("done", self._done)

    # -- opening and closing -------------------------------------------------

    def show_at(self, anchor, origin):
        """Grow the card out of `anchor` (x, y on the focused screen)."""
        s = core.load()
        t = core.theme(s)
        monitor, mx, my = focused_monitor()
        Layer.set_monitor(self, monitor)
        self.stage.anchor = (anchor[0] - mx, anchor[1] - my)
        self.stage.origin = origin
        self.stage.edge = t["edge"]
        self.card.set_css_classes(["popup-card"] + ([] if s["appearance"]["blur"] else ["solid"]))
        self.closing = False
        self.stage.queue_allocate()
        self.present()
        if s["motion"]["enabled"]:
            self.anim.set_spring_params(ui.spring(s, damping=0.78, stiffness=340.0))
            self.anim.set_value_from(self.stage.progress if self.get_visible() else 0.0)
            self.anim.set_value_to(1.0)
            self.anim.set_clamp(False)
            self.anim.play()
        else:
            self._step(1.0)

    def dismiss(self):
        if self.closing or not self.get_visible():
            return
        self.closing = True
        s = core.load()
        if s["motion"]["enabled"]:
            self.anim.set_spring_params(ui.spring(s, damping=1.0, stiffness=520.0))
            self.anim.set_value_from(self.stage.progress)
            self.anim.set_value_to(0.0)
            self.anim.set_clamp(True)
            self.anim.play()
        else:
            self._finish_close()

    def toggle_at(self, anchor, origin):
        if self.get_visible() and not self.closing:
            self.dismiss()
        else:
            self.show_at(anchor, origin)

    def _step(self, value):
        self.stage.progress = value
        self.stage.queue_draw()

    def _done(self, _anim):
        if self.closing:
            self._finish_close()

    def _finish_close(self):
        self.closing = False
        self.set_visible(False)
        self.stage.progress = 0.0
        if self.on_closed:
            self.on_closed()

    # -- input -------------------------------------------------------------------

    def _key(self, _ctrl, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.dismiss()
            return True
        return False

    def _pressed(self, gesture, _n, x, y):
        if not self.stage.inside_card(x, y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.dismiss()


def bar_corner():
    """Top-right corner just under the menu bar, `edge` in from the screen's side."""
    t = core.theme()
    m = next((m for m in core.hyprctl_json("monitors") or [] if m.get("focused")), None)
    if not m:
        return (1000, t["barHeight"] + t["edge"])
    width = round(m["width"] / m["scale"]) if m["transform"] % 2 == 0 else round(m["height"] / m["scale"])
    return (m["x"] + width - t["edge"], m["y"] + t["barHeight"] + t["edge"])


def bar_logo():
    """Top-left, under the  logo."""
    t = core.theme()
    m = next((m for m in core.hyprctl_json("monitors") or [] if m.get("focused")), None)
    x, y = (m["x"], m["y"]) if m else (0, 0)
    return (x + t["edge"], y + t["barHeight"] + t["space"]["xs"])


def bar_pointer():
    """Just under the menu bar, below the pointer (for the Wi-Fi, Bluetooth and Sound menus)."""
    t = core.theme()
    m = next((m for m in core.hyprctl_json("monitors") or [] if m.get("focused")), None)
    y = m["y"] if m else 0
    pos = core.run(["hyprctl", "cursorpos"]).replace(",", " ").split()
    x = float(pos[0]) if len(pos) == 2 else (m["x"] if m else 0)
    return (x, y + t["barHeight"] + t["space"]["xs"])


def dock_launcher():
    """Where the Dock's App Library button is, and which way to grow from it.

    The launcher is the Dock's first button (`-lp start`), so its centre is
    the Dock's inner padding plus half an icon in from the Dock's start.
    """
    s = core.load()
    t = core.theme(s)
    d = s["dock"]
    m = next((m for m in core.hyprctl_json("monitors") or [] if m.get("focused")), None)
    if not m:
        return (800, 900), "bottom-center"
    w_px, h_px = (m["height"], m["width"]) if m.get("transform", 0) % 2 else (m["width"], m["height"])
    sw, sh = round(w_px / m["scale"]), round(h_px / m["scale"])
    gap = t["space"]["xs"]
    dock = None
    layers = core.hyprctl_json("layers") or {}
    for level in (layers.get(m["name"], {}).get("levels") or {}).values():
        for surface in level:
            if surface.get("namespace") == "nwg-dock":
                dock = surface
    if not d["enabled"] or not dock or dock["w"] == 0:
        return (m["x"] + sw / 2, m["y"] + sh - t["edge"]), "bottom-center"
    x, y, w, h = dock["x"], dock["y"], dock["w"], dock["h"]
    offset = t["space"]["sm"] + d["iconSize"] / 2 + t["space"]["xs"]
    if d["position"] == "left":
        return (x + w + gap, y + offset), "left-center"
    if d["position"] == "right":
        return (x - gap, y + offset), "right-center"
    return (x + offset, y - gap), "bottom-center"

