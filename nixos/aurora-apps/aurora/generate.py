"""Turn settings.json into each desktop part's config, in ~/.local/state/aurora.

Every part gets the same colours, font, rounding and motion from the theme,
so they look like one system. Nothing here starts or stops anything; see
desktop.py for that.
"""

import colorsys
import html
import json
import os
import re
import shutil
import subprocess

from . import core, preferences

# Nerd Font icons.
ICON = {
    "logo": "",
    "wifi": ["\U000f091f", "\U000f0922", "\U000f0925", "\U000f0928"],
    "wifiOff": "\U000f092d",
    "wired": "\U000f0200",
    "bt": "\U000f00af",
    "btOff": "\U000f00b2",
    "btConnected": "\U000f00b1",
    "volume": ["\U000f057f", "\U000f0580", "\U000f057e"],
    "muted": "\U000f075f",
    "battery": [
        "\U000f007a", "\U000f007b", "\U000f007c", "\U000f007d", "\U000f007e",
        "\U000f007f", "\U000f0080", "\U000f0081", "\U000f0082", "\U000f0079",
    ],
    "charging": "\U000f0084",
    "bell": "\U000f009a",
    "bellRing": "\U000f009e",
    "bellOff": "\U000f009b",
    "controlCenter": "\U000f1542",
}

# The buttons apps draw in their own title bar. With our title bars on, apps
# get Hyprland's bar instead, so they show none (otherwise there would be two
# sets). With them off, apps keep close and zoom; their own minimize button
# can't work, because Hyprland ignores it (⌘M still minimizes).
BUTTON_LAYOUT = {True: ":", False: "close,maximize:"}
MOTION_SCALE = {"slow": 1.5, "normal": 1.0, "fast": 0.65}

# libadwaita's own accent names, for apps like Files and Settings.
GNOME_ACCENTS = {
    "blue": (0x35, 0x84, 0xe4), "teal": (0x21, 0x90, 0xa4), "green": (0x3a, 0x94, 0x4a),
    "yellow": (0xc8, 0x88, 0x00), "orange": (0xed, 0x5b, 0x00), "red": (0xe6, 0x2d, 0x42),
    "pink": (0xd5, 0x61, 0x99), "purple": (0x91, 0x41, 0xac), "slate": (0x6f, 0x83, 0x96),
}

def _bar_names():
    """The menu bar's names for apps: ours first, then each app's own name."""
    rules = dict(core.APP_NAMES)
    for cls, name in core.app_names().items():
        for key in {cls, cls[:1].upper() + cls[1:]}:  # some apps capitalise their class
            rules.setdefault(f"^{re.escape(key)}$", name)
    return rules


def _write(path, text):
    preferences.atomic_write(path, text)


def _lua(value, indent=0):
    pad = "    " * indent
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "nil"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "{ " + ", ".join(_lua(v, indent) for v in value) + " }"
    items = [f'{pad}    ["{k}"] = {_lua(v, indent + 1)},' for k, v in value.items()]
    return "{\n" + "\n".join(items) + f"\n{pad}}}"


# --- Hyprland ------------------------------------------------------------

def _gaps(s, t):
    """Space between windows, and between windows and the screen's edge.

    "comfortable" uses the theme's edge, so windows line up with the Dock,
    the Control Center and the notification pop-ups.
    """
    sp = t["space"]
    return {
        "none": (0, 0),
        "compact": (sp["xs"] // 2, sp["xs"]),
        "comfortable": (sp["xs"], t["edge"]),
    }.get(s["windows"]["gaps"], (sp["xs"], t["edge"]))


def _external_monitors(s):
    """Settings → Displays choices as hl.monitor() specs."""
    places = {"right": "auto-right", "left": "auto-left", "above": "auto-up", "below": "auto-down"}
    out = []
    for name, m in (s["display"].get("external") or {}).items():
        spec = {
            "output": name,
            "mode": m.get("mode") or "preferred",
            "position": places.get(m.get("place"), "auto"),
            "scale": str(m.get("scale") or "auto"),
            "vrr": 0,  # adaptive refresh stays on the built-in screen
        }
        if m.get("mirror"):
            spec["mirror"] = "eDP-1"
        out.append(spec)
    return out


def hyprland(s, t):
    from . import display_preview
    if preview := display_preview.current():
        s = dict(s, display=preview["display"])
    c = t["colors"]
    gaps_in, gaps_out = _gaps(s, t)
    data = {
        "settings": s,
        "theme": {
            **{k: f"rgb({v})" for k, v in c.items()},
            "font": t["font"],
            "radius": t["radius"],
            "control": t["control"],
            "space": t["space"],
            "edge": t["edge"],
            "cursor": t["cursor"]["theme"],
            "cursor_size": t["cursor"]["size"],
        },
        "derived": {
            "gaps_in": gaps_in,
            "gaps_out": gaps_out,
            "own_title_bar": core.OWN_TITLE_BAR,
            "motion_scale": MOTION_SCALE.get(s["motion"]["speed"], 1.0),
            "external_monitors": _external_monitors(s),
            "outline_width": t["outline"]["width"],
            "outline_gradient": t["outline"]["gradient"],
            "outline_turning": t["outline"]["turning"],
        },
    }
    _write(core.STATE / "settings.lua",
           "-- Written by aurora-desktop from settings.json. Edit that instead.\nreturn " + _lua(data) + "\n")


# --- Top bar --------------------------------------------------------------
#
# Layout: the bar is `barHeight` tall with `edge` padding at both ends, so
# the first and last items line up with windows, the Dock and the popups
# below them. Every item is a pill `control` px tall.

def bar(s, t):
    tb = s["topBar"]
    cc = s["controlCenter"]["enabled"]
    sp = t["space"]
    controlcenter = "aurora-controlcenter"
    settings_page = lambda page: f"aurora-settings --page {page}"
    # Like macOS: Wi-Fi, Bluetooth and Sound each open their own small menu;
    # the Control Center icon and the clock open Control Center, with your
    # notifications under the controls.
    menu = lambda name, page: f"{controlcenter} --{name}" if cc else settings_page(page)

    # The PoppyOS poppy in the accent colour, where macOS has its Apple logo.
    # Without the logo files (outside PoppyOS) the bar keeps a font icon.
    glyph = core.BRANDING / "poppy-glyph.svg"
    poppy = core.STATE / "waybar" / "poppy.svg"
    if glyph.exists():
        _write(poppy, glyph.read_text().replace('fill="#000000"', f'fill="#{t["colors"]["accent"]}"'))

    left = ["custom/logo"]
    if tb["showAppName"]:
        left.append("hyprland/window")
    if tb["showDesktopDots"]:
        left.append("hyprland/workspaces")
    right = ["tray", "network", "bluetooth", "wireplumber", "battery"]
    if cc:
        right += ["custom/notifications", "custom/controlcenter"]
    right.append("custom/clock")

    date = "%a %b %-d  " if tb["showDate"] else ""
    clock = ("%H:%M" if tb["clock24Hour"] else "%-I:%M") + (":%S" if tb["showSeconds"] else "") + \
        ("" if tb["clock24Hour"] else " %p")
    pct = "  {capacity}%" if tb["showBatteryPercent"] else ""

    config = {
        "layer": "top",
        "position": "top",
        "height": t["barHeight"],  # fills the strip beside the notch at 2x
        "spacing": sp["xs"],
        "modules-left": left,
        "modules-center": [],
        "modules-right": right,
        "custom/logo": {
            "format": " " if glyph.exists() else ICON["logo"],
            "tooltip": False,
            "on-click": "aurora-controlcenter --menu",
        },
        # The app's name, bold, as on macOS. Clicking it opens the app's menu.
        "hyprland/window": {"format": "{class}", "rewrite": _bar_names(), "max-length": 24, "tooltip": False,
                            "on-click": "aurora-controlcenter --app-menu"},
        "hyprland/workspaces": {"format": "{icon}", "format-icons": {"default": "●", "active": "●"}},
        "tray": {"icon-size": 16, "spacing": sp["sm"]},
        "network": {
            "format-wifi": "{icon}", "format-icons": ICON["wifi"], "format-ethernet": ICON["wired"],
            "format-disconnected": ICON["wifiOff"], "format-disabled": ICON["wifiOff"], "tooltip": False,
            "on-click": menu("wifi", "wifi"),
            "on-click-right": settings_page("wifi"),
        },
        "bluetooth": {
            "format": ICON["bt"], "format-off": ICON["btOff"], "format-disabled": ICON["btOff"],
            "format-connected": ICON["btConnected"], "tooltip": False,
            "on-click": menu("bluetooth", "bluetooth"),
            "on-click-right": settings_page("bluetooth"),
        },
        "wireplumber": {
            "format": "{icon}", "format-icons": ICON["volume"], "format-muted": ICON["muted"], "tooltip": False,
            "on-click": menu("sound", "sound"),
            "on-click-right": "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle",
            "scroll-step": 5,
        },
        "battery": {
            "format": "{icon}" + pct, "format-icons": ICON["battery"],
            "format-charging": ICON["charging"] + pct, "format-plugged": ICON["charging"] + pct,
            "states": {"warning": 20, "critical": 10}, "tooltip": False,
            "on-click": settings_page("battery"),
        },
        # The bell only shows when there's something to see, or Do Not Disturb is on.
        # The Control Center nudges it (SIGRTMIN+9) when the count or Do Not Disturb changes.
        "custom/notifications": {
            "exec": "aurora-desktop status notifications", "return-type": "json", "tooltip": False,
            "interval": "once", "signal": 9,
            "on-click": controlcenter,
            "on-click-right": "aurora-desktop switch dnd",
        },
        "custom/controlcenter": {
            "format": ICON["controlCenter"], "tooltip": False,
            "on-click": controlcenter,
        },
        "custom/clock": {
            "exec": f"date '+{date}{clock}'",
            "interval": 1 if tb["showSeconds"] else 5,
            "tooltip": False,
            "on-click": controlcenter if cc else "",
        },
    }

    pill_margin = (t["barHeight"] - t["control"]) // 2
    # Text, dots and hover greys follow the bar's colour, so a light menu bar
    # gets dark text. Tray menus sit on the panels' colour instead.
    on_bar = core.on(t, "menuBar")
    css = core.gtk_colors(on_bar) + f"""
* {{
  font-family: "{t['font']}", "{t['iconFont']}", sans-serif;
  font-size: {t['fontSize']}px;
  min-height: 0;
  border: none;
  border-radius: 0;
  box-shadow: none;
  transition: background {t['motion']['fast']} {t['motion']['curve']}, color {t['motion']['fast']} {t['motion']['curve']};
}}

window#waybar {{ background: @menuBar; color: @text; }}
/* Both ends sit `edge` from the screen, like everything else. */
.modules-left {{ margin-left: {t['edge']}px; }}
.modules-right {{ margin-right: {t['edge']}px; }}

/* Every item is a pill, `control` px tall, that lights up under the pointer. */
#custom-logo, #window, #tray, #network, #bluetooth, #wireplumber, #battery,
#custom-notifications, #custom-controlcenter, #custom-clock {{
  padding: 0 {sp['sm']}px;
  margin: {pill_margin}px 0;
  border-radius: {t['radiusSmall']}px;
}}
#custom-clock {{ padding: 0 {sp['md'] - 2}px; }}

#custom-logo:hover, #window:hover, #network:hover, #bluetooth:hover, #wireplumber:hover, #battery:hover,
#custom-notifications:hover, #custom-controlcenter:hover, #custom-clock:hover {{
  background: @surface;
}}

#custom-logo {{ font-size: 16px; padding: 0 {sp['md']}px; color: @accent; }}
""" + (f"""#custom-logo, #custom-logo:hover {{
  background-image: url("file://{poppy}");
  background-size: auto {sp['lg']}px;
  background-repeat: no-repeat;
  background-position: center;
  min-width: {sp['lg']}px;
}}
""" if glyph.exists() else "") + f"""#window {{ font-weight: 700; padding: 0 {sp['sm']}px; }}
window#waybar.empty #window {{ padding: 0; margin: 0; }}

#network, #bluetooth, #wireplumber, #custom-notifications, #custom-controlcenter {{ font-size: 15px; }}
#custom-notifications.notification {{ color: @accent; }}
#custom-notifications.dnd {{ color: @overlay; }}

/* Desktops: a dot each; the current one is the accent colour. */
#workspaces {{ margin: 0 {sp['xs']}px; }}
#workspaces button {{
  padding: 0 3px; margin: 0; min-width: 0;
  color: @overlay; background: transparent; font-size: 9px;
}}
#workspaces button:hover {{ color: @text; background: transparent; }}
#workspaces button.active {{ color: @accent; font-size: 11px; }}
#workspaces button:only-child {{ font-size: 1px; color: transparent; padding: 0; }}

#battery.warning:not(.charging) {{ color: @yellow; }}
#battery.critical:not(.charging) {{ color: @red; }}

#bluetooth.off, #bluetooth.disabled, #network.disconnected,
#network.disabled, #wireplumber.muted {{ color: @overlay; }}

/* Tray menus (from other apps) in the same style as Aurora's popups. */
menu {{
  background: @panels;
  border: 1px solid @surface;
  border-radius: {t['radius']}px;
  padding: {sp['xs']}px;
}}
menu menuitem {{ min-height: {t['control']}px; padding: 0 {sp['md']}px; border-radius: {t['radius'] - sp['xs']}px; color: @panelsText; }}
menu menuitem:hover {{ background: @accent; color: @accentText; }}
menu separator {{ background: @surface; min-height: 1px; margin: {sp['xs']}px {sp['sm']}px; }}
tooltip {{ background: @panels; border: 1px solid @surface; border-radius: {t['radiusSmall']}px; }}
tooltip label {{ color: @panelsText; }}
"""

    d = core.STATE / "waybar"
    _write(d / "config.json", json.dumps(config, indent=2, ensure_ascii=False))
    _write(d / "style.css", css)
    (d / "menu.xml").unlink(missing_ok=True)  # the  menu is now an Aurora popup


# --- Dock -------------------------------------------------------------------
#
# Hovering highlights an icon without moving it or its neighbours. Open apps
# get a small accent dot underneath.

DOT = """<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{dots}</svg>"""


def _dots(n, color, vertical=False):
    r, gap = 2, 4
    span = n * 2 * r + (n - 1) * gap
    w, h = (8, 48) if vertical else (48, 8)
    dots = ""
    for i in range(n):
        along = (48 - span) / 2 + r + i * (2 * r + gap)
        cx, cy = (4, along) if vertical else (along, 4)
        dots += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#{color}"/>'
    return DOT.format(w=w, h=h, dots=dots)


def dock(s, t):
    c = t["colors"]
    sp = t["space"]
    d = s["dock"]
    outer = t["radius"] + sp["sm"]  # nested corners: icon radius + padding
    css = core.gtk_colors(core.on(t, "dock")) + f"""
window {{
  background: alpha(@dock, 0.82);
  border: 1px solid alpha(@surfaceHigh, 0.6);
  border-radius: {outer}px;
}}
#box {{ padding: {sp['xs']}px {sp['sm'] - sp['xs']}px; }}
button, image {{ background: none; border: none; box-shadow: none; outline: none; }}
button {{
  padding: {sp['xs']}px;
  margin: 0 {sp['xs'] // 2}px;
  border-radius: {t['radius']}px;
  transition: background {t['motion']['fast']} {t['motion']['curve']};
}}
button:hover {{ background: alpha(@text, 0.12); }}
button:active {{ background: alpha(@text, 0.2); }}
button:focus {{ box-shadow: none; }}
"""
    cfg = core.HOME / ".config" / "nwg-dock-hyprland"
    _write(cfg / "aurora.css", css)
    # The Dock's own Pin / Unpin menu edits this file. Write it only when
    # dock.pinned itself changed, so pins made in the Dock survive refreshes.
    pinned = "\n".join(d["pinned"]) + "\n"
    pin_file = core.HOME / ".cache" / "nwg-dock-pinned"
    last = core.STATE / "dock-pinned.last"
    if not pin_file.exists() or (last.exists() and last.read_text() != pinned):
        _write(pin_file, pinned)
    _write(last, pinned)

    # Running-app dots: the Dock looks for its pictures in ~/.local/share first.
    images = core.HOME / ".local" / "share" / "nwg-dock-hyprland" / "images"
    for name, n, vertical in (("task-single", 1, False), ("task-multiple", 2, False),
                              ("task-single-vertical", 1, True), ("task-multiple-vertical", 2, True)):
        _write(images / f"{name}.svg", _dots(n, c["accent"], vertical))
    for name in ("task-empty", "task-empty-vertical"):
        _write(images / f"{name}.svg", DOT.format(w=8, h=8, dots=""))
    for name in ("grid.svg", "icon-missing.svg"):
        src = _dock_data() / "images" / name
        if src.exists() and not (images / name).exists():
            shutil.copy(src, images / name)


def _dock_data():
    exe = shutil.which("nwg-dock-hyprland")
    from pathlib import Path
    return Path(exe).resolve().parent.parent / "share" / "nwg-dock-hyprland" if exe else Path("/nonexistent")


def dock_args(s, t=None):
    t = t or core.theme(s)
    d = s["dock"]
    args = [
        "-p", d["position"],
        "-i", str(int(d["iconSize"])),
        "-s", "aurora.css",
        "-c", "aurora-launchpad",
        "-ico", "view-app-grid-symbolic",
        "-lp", "start",
        "-g", "dev.aurora.Launchpad",
    ]
    margin = {"bottom": "-mb", "left": "-ml", "right": "-mr"}.get(d["position"], "-mb")
    args += [margin, str(t["edge"])]
    if d["autoHide"]:
        args += ["-d", "-hd", "30"]
    else:
        args += ["-x"]  # keep windows from going underneath
    return args


# --- Notifications ---------------------------------------------------------------
#
# With the Control Center on, it shows notifications itself (notifications.py):
# banners under the menu bar, and the list under its controls. mako is the
# plain fallback for when the Control Center is turned off.

def notifications(s, t):
    c = core.on(t, "panels")["colors"]
    sp = t["space"]
    edge = t["edge"]
    width = t["panelWidth"]
    r = t["radius"]
    # Plain notifications for when the Control Center is turned off.
    mako = f"""font={t['font']} 10
background-color=#{c['panels']}f2
text-color=#{c['text']}
border-color=#{c['surface']}
border-size=1
border-radius={r}
padding={sp['md']}
margin={edge}
outer-margin={edge - sp['xs']}
width={width}
max-icon-size=40
default-timeout=6000
anchor=top-right
layer=overlay

[urgency=critical]
border-color=#{c['red']}
default-timeout=0

[mode=do-not-disturb]
invisible=1
"""
    _write(core.STATE / "mako.conf", mako)


# --- Wallpaper, app search -----------------------------------------------------

def _image_width(path):
    """A PNG's or JPEG's width in pixels, read from its header (0 if unknown)."""
    try:
        with open(path, "rb") as f:
            data = f.read(65536)
    except OSError:
        return 0
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big")
    i = 2
    while data[:2] == b"\xff\xd8" and i + 9 < len(data):
        if data[i] != 0xFF:
            return 0
        marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):  # start of frame: height, then width
            return int.from_bytes(data[i + 7:i + 9], "big")
        i += 2 + length
    return 0


def wallpaper(s, t):
    path = core.wallpaper_path(s)
    text = "splash = false\nipc = true\n"
    if path:
        # A system wallpaper can come in a bigger @2x copy beside it. Screens
        # with more pixels than the picture get that copy, so they stay sharp;
        # the built-in screen gets the one made for it.
        sharp = path.parent / "@2x" / path.name
        if sharp.is_file():
            width = _image_width(path)
            for m in core.hyprctl_json("monitors") or []:
                if width and m.get("width", 0) > width:
                    text += f"\nwallpaper {{\n    monitor = {m['name']}\n    path = {sharp}\n    fit_mode = cover\n}}\n"
        text += f"\nwallpaper {{\n    monitor =\n    path = {path}\n    fit_mode = cover\n}}\n"
    _write(core.STATE / "hyprpaper.conf", text)


def lock_name(s):
    """The name on the lock screen: Settings → Lock Screen, else the account's
    full name, else the login name."""
    import pwd
    own = (s["lock"].get("name") or "").strip()
    if own:
        return own
    try:
        entry = pwd.getpwuid(os.getuid())
    except KeyError:
        return os.environ.get("USER", "")
    return entry.pw_gecos.split(",")[0].strip() or entry.pw_name


def lock_screen(s, t):
    """The lock screen (hyprlock): the wallpaper, your name and a password
    field, nothing else. hyprlock measures in screen pixels, so sizes are
    multiplied by the built-in screen's scale."""
    k = float(s["display"]["scale"] or 1)
    px = lambda n: round(n * k)
    sp = t["space"]
    path = core.wallpaper_path(s)
    # Text is markup, and "#" starts a comment in hyprlock's config.
    name = html.escape(lock_name(s)).replace("#", "##")
    motion = "true" if s["motion"]["enabled"] else "false"
    background = f"path = {path}" if path else f"color = rgb({t['colors']['base']})"
    # Skip fingerprint prompting when no print is enrolled so hyprlock doesn't
    # claim and hold the reader unnecessarily; keep password entry always on.
    fprint_on = "true" if core.enrolled_fingerprints() is True else "false"
    _write(core.STATE / "hyprlock.conf", f"""# Written by aurora-desktop. Edit settings.json instead.
general {{
    hide_cursor = false
    ignore_empty_input = true
}}

# Your password, or Touch ID once a finger is added in Settings.
auth {{
    pam {{
        enabled = true
    }}
    fingerprint {{
        enabled = {fprint_on}
        ready_message =
        present_message =
    }}
}}

animations {{
    enabled = {motion}
    bezier = out, 0.22, 1, 0.36, 1
    animation = fadeIn, 1, 3, out
    animation = fadeOut, 1, 3, out
    animation = inputFieldDots, 1, 2, out
    animation = inputFieldColors, 1, 3, out
}}

# The wallpaper, softened a little so the name reads on any picture.
background {{
    monitor =
    {background}
    blur_passes = 2
    blur_size = {px(4)}
    brightness = 0.82
    vibrancy = 0.12
}}

label {{
    monitor =
    text = <span weight="600">{name}</span>
    color = rgba(ffffffff)
    font_family = {t['font']}
    font_size = {px(t['fontSize'] + 4)}
    shadow_passes = 2
    shadow_size = {px(3)}
    shadow_color = rgba(00000059)
    position = 0, {px(sp['xl'] * 4 + t['control'] + sp['md'])}
    halign = center
    valign = bottom
}}

input-field {{
    monitor =
    size = {px(t['panelWidth'] * 3 // 4)}, {px(t['control'] + sp['sm'])}
    rounding = -1
    outline_thickness = 0
    inner_color = rgba(ffffff38)
    font_color = rgba(ffffffff)
    check_color = rgba(ffffff59)
    fail_color = rgba({t['colors']['close']}99)
    capslock_color = rgba(ffffff59)
    font_family = {t['font']}
    placeholder_text = Enter Password
    fail_text = Wrong password
    fade_on_empty = false
    dots_size = 0.22
    dots_spacing = 0.4
    dots_center = true
    shadow_passes = 0
    position = 0, {px(sp['xl'] * 4)}
    halign = center
    valign = bottom
}}
""")


def fuzzel(s, t):
    """⌥⌘Space search and "are you sure?" prompts, in the popup style."""
    c = core.on(t, "panels")["colors"]
    sp = t["space"]
    _write(core.STATE / "fuzzel.ini", f"""[main]
font={t['font']}:size=10
icon-theme=Papirus-Dark
terminal=foot
prompt="  "
width=36
lines=8
horizontal-pad={sp['md']}
vertical-pad={sp['md']}
inner-pad={sp['sm']}
line-height={t['control']}
layer=overlay

[colors]
background={c['panels']}f2
text={c['text']}ff
prompt={c['subtext']}ff
input={c['text']}ff
match={c['accent']}ff
selection={c['surface']}ff
selection-text={c['text']}ff
selection-match={c['accent']}ff
border={c['surface']}ff

[border]
width=1
radius={t['radius']}
selection-radius={t['radius'] - sp['xs']}
""")


def nearest_gnome_accent(hexv):
    """Map an RGB hex accent to the nearest libadwaita accent.

    Built-in palette presets map directly to their matching GNOME accent name;
    arbitrary custom colours match by hue (low-saturation -> slate) so warm
    pastels like #fab387 map to orange rather than pink.
    """
    hexv = core._valid_hex(hexv, "7aa2f7")
    preset_map = {v.lstrip("#").lower(): ("slate" if k == "Graphite" else k.lower())
                  for k, v in core.defaults().get("accents", {}).items()}
    if hexv in preset_map and preset_map[hexv] in GNOME_ACCENTS:
        return preset_map[hexv]
    r, g, b = (int(hexv[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.18:
        return "slate"

    def score(name):
        nr, ng, nb = (x / 255.0 for x in GNOME_ACCENTS[name])
        nh, ns, nv = colorsys.rgb_to_hsv(nr, ng, nb)
        if name == "slate":
            return 10.0  # only chosen when saturation is low above
        dh = min(abs(h - nh), 1.0 - abs(h - nh))
        return (dh * 6.0) ** 2 + (s - ns) ** 2 * 0.25 + (v - nv) ** 2 * 0.1

    return min(GNOME_ACCENTS, key=score)


def gtk_accent(s, t):
    """Give GTK 4 apps (Files, Settings) the nearest built-in accent colour."""
    if not shutil.which("dconf"):
        return
    name = nearest_gnome_accent(t["colors"]["accent"])
    subprocess.run(["dconf", "write", "/org/gnome/desktop/interface/accent-color", f"'{name}'"],
                   check=False, stderr=subprocess.DEVNULL)
    # Written here too because a value saved earlier in the user's own dconf
    # would hide the system default.
    layout = BUTTON_LAYOUT[bool(s["windows"]["titleBars"])]
    subprocess.run(["dconf", "write", "/org/gnome/desktop/wm/preferences/button-layout", f"'{layout}'"],
                   check=False, stderr=subprocess.DEVNULL)


CHROME_PREFS = core.HOME / ".config" / "google-chrome" / "Default" / "Preferences"


def chrome_title_bar(s, t):
    """Chrome draws its own title bar unless told to use the system's.

    With our title bars on, Chrome uses ours, so its minimize button works.
    Chrome rewrites this file when it quits, so it's only changed while
    Chrome isn't running (at login, before Chrome starts).
    """
    if not CHROME_PREFS.is_file() or subprocess.run(
            ["pgrep", "-f", "[/]chrome/chrome( |$)"], stdout=subprocess.DEVNULL).returncode == 0:
        return
    try:
        prefs = json.loads(CHROME_PREFS.read_text())
    except (OSError, json.JSONDecodeError):
        return
    browser = prefs.setdefault("browser", {})
    want = not s["windows"]["titleBars"]  # Chrome's own frame only without ours
    if browser.get("custom_chrome_frame") == want:
        return
    browser["custom_chrome_frame"] = want
    CHROME_PREFS.write_text(json.dumps(prefs, separators=(",", ":")))


GENERATORS = {
    "hyprland": [hyprland, chrome_title_bar],
    "bar": [bar, fuzzel],
    "dock": [dock],
    "notifications": [notifications],
    "wallpaper": [wallpaper],
    "idle": [lock_screen],
    "gtk": [gtk_accent],
}


def generate(parts=None):
    s = core.load()
    t = core.theme(s)
    for part in parts or GENERATORS:
        for fn in GENERATORS.get(part, []):
            fn(s, t)
    if parts is None or "hyprland" in parts:
        gtk_accent(s, t)
    return s
