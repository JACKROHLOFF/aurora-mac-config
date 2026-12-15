"""Popups that unfold naturally from the control you clicked.

The App Library, Control Center, menu-bar menus, Power confirmation sheet and
Force Quit window are all `Popup`s: a transparent layer over the screen holding
one machined-glass card.

Progress drives the child's allocation transform, so painted and clickable
bounds agree during motion. Reversing a dismissal keeps the card's momentum.
"""

from . import ui  # noqa: F401  (sets up gi and drops LD_PRELOAD first)

import gi  # noqa: E402

gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, Graphene, Gsk, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Layer  # noqa: E402

from . import core, motion  # noqa: E402


def focused_monitor():
    """The (Gdk.Monitor, x, y) the pointer and keyboard are on."""
    output = _focused_mon_dict()
    monitors = Gdk.Display.get_default().get_monitors()
    for i in range(monitors.get_n_items()):
        m = monitors.get_item(i)
        if output and m.get_connector() == output["name"]:
            return m, output["x"], output["y"]
    m = monitors.get_item(0)
    return m, 0, 0


class _Stage(Gtk.Widget):
    """Places the card against the anchor and renders smooth origin-pinned spring transforms."""

    def __init__(self, card):
        super().__init__()
        self.card = card
        card.set_parent(self)
        self.anchor = (0, 0)
        self.origin = "top-left"
        self.edge = 8
        self.progress = 0.0
        self.rect = (0, 0, 0, 0)

    def do_measure(self, orientation, for_size):
        return 0, 0, -1, -1

    def do_size_allocate(self, width, height, baseline):
        _, cw, _, _ = self.card.measure(Gtk.Orientation.HORIZONTAL, -1)
        cw = max(1, min(cw, width - 2 * self.edge))
        _, ch, _, _ = self.card.measure(Gtk.Orientation.VERTICAL, cw)
        ch = max(1, min(ch, height - 2 * self.edge))
        ax, ay = self.anchor
        if self.origin == "center":
            x, y = (width - cw) / 2, (height - ch) * 0.44
        else:
            vert, _, horiz = self.origin.partition("-")
            x = {"left": ax, "right": ax - cw, "center": ax - cw / 2}.get(horiz, ax - cw / 2)
            if vert == "left":
                x, y = ax, ay - ch / 2
            elif vert == "right":
                x, y = ax - cw, ay - ch / 2
            else:
                y = ay if vert == "top" else ay - ch
        # Keep the whole card on screen, `edge` from every side.
        x = max(self.edge, min(x, width - self.edge - cw))
        y = max(self.edge, min(y, height - self.edge - ch))
        # Round only the resting position. Integer logical pixels are also
        # exact backing pixels on both 1x and 2x outputs.
        x, y = round(x), round(y)
        p = self.progress
        vert = self.origin.partition("-")[0]
        px = min(max(ax - x, 0), cw)
        py = min(max(ay - y, 0), ch)
        dx = dy = 0
        if vert == "center":
            px, py, dy = cw / 2, ch / 2, self.edge
        elif vert in ("left", "right"):
            px = 0 if vert == "left" else cw
            dx = -self.edge if vert == "left" else self.edge
        else:
            py = 0 if vert == "top" else ch
            dy = -self.edge if vert == "top" else self.edge

        # Cap travel for large cards. Uniform scaling keeps text and icons
        # in proportion even on the first frame of the App Library.
        shrink = min(0.09, 3 * self.edge / max(cw, ch)) * (1 - p)
        scale = 1 - shrink
        tx = x + px * shrink + dx * (1 - p)
        ty = y + py * shrink + dy * (1 - p)
        self.rect = (tx, ty, cw * scale, ch * scale)
        transform = Gsk.Transform.new().translate(Graphene.Point().init(tx, ty))
        if scale != 1:
            transform = transform.scale(scale, scale)
        self.card.allocate(cw, ch, -1, transform)

    def do_snapshot(self, snapshot):
        self.snapshot_child(self.card, snapshot)

    def inside_card(self, x, y):
        cx, cy, w, h = self.rect
        return cx <= x <= cx + w and cy <= y <= cy + h


class Popup(Gtk.ApplicationWindow):
    def __init__(self, app, child, width=None, on_key=None, on_dismiss=None, menu_keys=False):
        super().__init__(application=app, decorated=False)
        self.add_css_class("aurora-popup")
        self.on_closed = None
        self.on_dismiss = on_dismiss
        self.on_key = on_key
        self.menu = child if menu_keys else None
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

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        click = Gtk.GestureClick()
        click.connect("pressed", self._pressed)
        self.stage.add_controller(click)

        self.anim = motion.Spring(self.stage, self._step, self._done)
        self.connect("close-request", self._close_request)
        self.connect("unmap", self._unmapped)

    def _close_request(self, *_):
        self.dismiss()
        return True

    def _unmapped(self, *_):
        if self.on_dismiss:
            self.on_dismiss()
        self.anim.stop()

    # -- opening and closing -------------------------------------------------

    def show_at(self, anchor, origin):
        """Unfold the card from `anchor` (x, y on the focused screen)."""
        s = core.load()
        t = core.theme(s)
        monitor, mx, my = focused_monitor()
        Layer.set_monitor(self, monitor)
        self.stage.anchor = (anchor[0] - mx, anchor[1] - my)
        self.stage.origin = origin
        self.stage.edge = t["edge"]
        self.card.set_css_classes(["popup-card"] + ([] if s["appearance"]["blur"] else ["solid"]))
        self.closing = False
        self.on_closed = None
        self.card.set_can_target(True)
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.EXCLUSIVE)
        self._step(self.anim.value)
        self.present()
        self.anim.move(1.0, ui.SPRINGS["appear"], s)

    def dismiss(self, after=None):
        if self.closing or not self.get_visible():
            return
        self.closing = True
        if self.on_dismiss:
            self.on_dismiss()
        self.on_closed = after
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
        self.card.set_can_target(False)
        self.anim.move(0.0, ui.SPRINGS["dismiss"], core.load())

    def toggle_at(self, anchor, origin):
        if self.get_visible() and not self.closing:
            self.dismiss()
        else:
            self.show_at(anchor, origin)

    def _step(self, value):
        self.stage.progress = value
        self.card.set_opacity(motion.opacity(value))
        self.stage.queue_allocate()

    def _done(self):
        if self.closing:
            self.closing = False
            after, self.on_closed = self.on_closed, None
            self.set_visible(False)
            if after:
                after()

    # -- input -------------------------------------------------------------------

    def _key(self, _ctrl, keyval, _code, state):
        if self.closing:
            return True
        if self.on_key and self.on_key(keyval, state):
            return True
        if self.menu and keyval in (Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_Home, Gdk.KEY_End):
            rows = []
            row = self.menu.get_first_child()
            while row:
                if isinstance(row, Gtk.Button) and row.get_sensitive() and row.get_visible():
                    rows.append(row)
                row = row.get_next_sibling()
            if rows:
                focus = self.get_focus()
                if keyval == Gdk.KEY_Home or (focus not in rows and keyval == Gdk.KEY_Down):
                    index = 0
                elif keyval == Gdk.KEY_End or focus not in rows:
                    index = -1
                else:
                    index = (rows.index(focus) + (1 if keyval == Gdk.KEY_Down else -1)) % len(rows)
                rows[index].grab_focus()
                return True
        if keyval == Gdk.KEY_Escape:
            self.dismiss()
            return True
        return False

    def _pressed(self, gesture, _n, x, y):
        if not self.stage.inside_card(x, y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.dismiss()


def _focused_mon_dict():
    return next((m for m in core.hyprctl_json("monitors") or [] if m.get("focused")), None)


def bar_corner():
    """Top-right corner just under the menu bar, `edge` in from the screen's side."""
    t = core.theme()
    m = _focused_mon_dict()
    if not m:
        return (1000, t["barHeight"] + t["edge"])
    width, _ = core.logical_size(m)
    return (m["x"] + width - t["edge"], m["y"] + t["barHeight"] + t["edge"])


def bar_logo():
    """Top-left, directly under the Apple/Aurora menu icon."""
    t = core.theme()
    m = _focused_mon_dict()
    x, y = (m["x"], m["y"]) if m else (0, 0)
    return (x + t["edge"], y + t["barHeight"] + t["edge"])


def bar_app():
    """Top-left, directly under the active application name beside the logo."""
    t = core.theme()
    m = _focused_mon_dict()
    x, y = (m["x"], m["y"]) if m else (0, 0)
    return (x + t["edge"] + t["control"] + t["space"]["sm"], y + t["barHeight"] + t["edge"])


def bar_pointer():
    """Just under the menu bar, below the pointer (for Wi-Fi, Bluetooth and Sound menus)."""
    t = core.theme()
    m = _focused_mon_dict()
    y = m["y"] if m else 0
    pos = core.hypr_cursorpos()
    x = pos[0] if pos else (m["x"] if m else 0)
    return (x, y + t["barHeight"] + t["edge"])


def screen_center():
    """Center of the focused monitor, for modal confirmation and Force Quit sheets."""
    m = _focused_mon_dict()
    if not m:
        return (864, 520)
    sw, sh = core.logical_size(m)
    return (m["x"] + sw / 2, m["y"] + sh / 2)


def dock_launcher():
    """Where the Dock's App Library button is, and which way to grow from it."""
    s = core.load()
    t = core.theme(s)
    d = s["dock"]
    m = _focused_mon_dict()
    if not m:
        return (800, 900), "bottom-center"
    sw, sh = core.logical_size(m)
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
