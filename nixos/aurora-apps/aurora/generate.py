"""Turn settings.json into each desktop part's config, in ~/.local/state/aurora.

Every part gets the same colours, font, rounding and motion from the theme,
so they look like one system. Nothing here starts or stops anything; see
desktop.py for that.
"""

import json
import shutil
import subprocess

from . import core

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

BUTTON_LAYOUT = "close,minimize,maximize:"
MOTION_SCALE = {"slow": 1.5, "normal": 1.0, "fast": 0.65}

# libadwaita's own accent names, for apps like Files and Settings.
GNOME_ACCENTS = {
    "blue": (0x35, 0x84, 0xe4), "teal": (0x21, 0x90, 0xa4), "green": (0x3a, 0x94, 0x4a),
    "yellow": (0xc8, 0x88, 0x00), "orange": (0xed, 0x5b, 0x00), "red": (0xe6, 0x2d, 0x42),
    "pink": (0xd5, 0x61, 0x99), "purple": (0x91, 0x41, 0xac), "slate": (0x6f, 0x83, 0x96),
}

APP_NAMES = {
    "^google-chrome$": "Chrome",
    "^org\\.gnome\\.Nautilus$": "Files",
    "^foot$": "Terminal",
    "^firefox$": "Firefox",
    "^dev\\.aurora\\.Settings$": "Settings",
    "^dev\\.aurora\\.Launchpad$": "App Library",
}


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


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
        }
        if m.get("mirror"):
            spec["mirror"] = "eDP-1"
        out.append(spec)
    return out


def hyprland(s, t):
    c = t["colors"]
    gaps_in, gaps_out = _gaps(s, t)
    data = {
        "settings": s,
        "theme": {
            **{k: f"rgb({v})" for k, v in c.items()},
            "font": t["font"],
            "radius": t["radius"],
            "cursor": t["cursor"]["theme"],
            "cursor_size": t["cursor"]["size"],
        },
        "derived": {
            "gaps_in": gaps_in,
            "gaps_out": gaps_out,
            "motion_scale": MOTION_SCALE.get(s["motion"]["speed"], 1.0),
            "lock_command": f"swaylock -f -c {c['base']}",
            "external_monitors": _external_monitors(s),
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
    notifications = "swaync-client -t -sw"
    settings_page = lambda page: f"aurora-settings --page {page}"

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
            "format": ICON["logo"],
            "tooltip": False,
            "on-click": "aurora-controlcenter --menu",
        },
        "hyprland/window": {"format": "{class}", "rewrite": APP_NAMES, "max-length": 24, "tooltip": False},
        "hyprland/workspaces": {"format": "{icon}", "format-icons": {"default": "●", "active": "●"}},
        "tray": {"icon-size": 16, "spacing": sp["sm"]},
        "network": {
            "format-wifi": "{icon}", "format-icons": ICON["wifi"], "format-ethernet": ICON["wired"],
            "format-disconnected": ICON["wifiOff"], "format-disabled": ICON["wifiOff"], "tooltip": False,
            "on-click": controlcenter if cc else settings_page("wifi"),
            "on-click-right": settings_page("wifi"),
        },
        "bluetooth": {
            "format": ICON["bt"], "format-off": ICON["btOff"], "format-disabled": ICON["btOff"],
            "format-connected": ICON["btConnected"], "tooltip": False,
            "on-click": controlcenter if cc else settings_page("bluetooth"),
            "on-click-right": settings_page("bluetooth"),
        },
        "wireplumber": {
            "format": "{icon}", "format-icons": ICON["volume"], "format-muted": ICON["muted"], "tooltip": False,
            "on-click": controlcenter if cc else settings_page("sound"),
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
        "custom/notifications": {
            "exec": "swaync-client -swb", "return-type": "json", "escape": True, "tooltip": False,
            "format": "{icon}",
            "format-icons": {
                "notification": ICON["bellRing"], "none": "",
                "dnd-notification": ICON["bellOff"], "dnd-none": ICON["bellOff"],
                "inhibited-notification": ICON["bellRing"], "inhibited-none": "",
                "dnd-inhibited-notification": ICON["bellOff"], "dnd-inhibited-none": ICON["bellOff"],
            },
            "on-click": notifications,
            "on-click-right": "swaync-client -d -sw",
        },
        "custom/controlcenter": {
            "format": ICON["controlCenter"], "tooltip": False,
            "on-click": controlcenter,
        },
        "custom/clock": {
            "exec": f"date '+{date}{clock}'",
            "interval": 1 if tb["showSeconds"] else 5,
            "tooltip": False,
            "on-click": notifications if cc else "",
        },
    }

    pill_margin = (t["barHeight"] - t["control"]) // 2
    css = core.gtk_colors(t) + f"""
* {{
  font-family: "{t['font']}", "{t['iconFont']}", sans-serif;
  font-size: {t['fontSize']}px;
  min-height: 0;
  border: none;
  border-radius: 0;
  box-shadow: none;
  transition: background {t['motion']['fast']} {t['motion']['curve']}, color {t['motion']['fast']} {t['motion']['curve']};
}}

window#waybar {{ background: @base; color: @text; }}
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

#custom-logo:hover, #network:hover, #bluetooth:hover, #wireplumber:hover, #battery:hover,
#custom-notifications:hover, #custom-controlcenter:hover, #custom-clock:hover {{
  background: @surface;
}}

#custom-logo {{ font-size: 16px; padding: 0 {sp['md']}px; color: @accent; }}
#window {{ font-weight: 700; padding: 0 {sp['xs']}px; }}
window#waybar.empty #window {{ padding: 0; margin: 0; }}

#network, #bluetooth, #wireplumber, #custom-notifications, #custom-controlcenter {{ font-size: 15px; }}
#custom-notifications.notification, #custom-notifications.inhibited-notification {{ color: @accent; }}
#custom-notifications.dnd-none, #custom-notifications.dnd-notification {{ color: @overlay; }}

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
  background: @base;
  border: 1px solid @surface;
  border-radius: {t['radius']}px;
  padding: {sp['xs']}px;
}}
menu menuitem {{ min-height: {t['control']}px; padding: 0 {sp['md']}px; border-radius: {t['radius'] - sp['xs']}px; color: @text; }}
menu menuitem:hover {{ background: @accent; color: @crust; }}
menu separator {{ background: @surface; min-height: 1px; margin: {sp['xs']}px {sp['sm']}px; }}
tooltip {{ background: @base; border: 1px solid @surface; border-radius: {t['radiusSmall']}px; }}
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
    css = core.gtk_colors(t) + f"""
window {{
  background: alpha(@base, 0.82);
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
    _write(core.HOME / ".cache" / "nwg-dock-pinned", "\n".join(d["pinned"]) + "\n")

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
# swaync shows pop-ups and, from the clock, the notification list. Quick
# toggles and sliders live in Aurora's own Control Center (controlcenter.py).

def notifications(s, t):
    c = t["colors"]
    sp = t["space"]
    edge = t["edge"]
    width = t["panelWidth"]
    config = {
        "positionX": "right",
        "positionY": "top",
        "layer": "overlay",
        "control-center-layer": "top",
        "layer-shell": True,
        "layer-shell-cover-screen": False,
        "cssPriority": "user",
        "control-center-margin-top": edge,
        "control-center-margin-right": edge,
        "control-center-margin-bottom": edge,
        "notification-window-width": width,
        "control-center-width": width,
        "fit-to-screen": False,
        "control-center-height": 480,
        "timeout": 6,
        "timeout-low": 4,
        "timeout-critical": 0,
        "transition-time": 200,
        "hide-on-clear": True,
        "hide-on-action": True,
        "relative-timestamps": True,
        "notification-grouping": True,
        "keyboard-shortcuts": True,
        "image-visibility": "when-available",
        "text-empty": "No Notifications",
        "widgets": ["title", "dnd", "notifications"],
        "widget-config": {
            "title": {"text": "Notifications", "clear-all-button": True, "button-text": "Clear"},
            "dnd": {"text": "Do Not Disturb"},
            "notifications": {"vexpand": True},
        },
    }

    r = t["radius"]
    inner = r - sp["xs"]  # nested corners
    css = core.gtk_colors(t) + f"""
* {{ font-family: "{t['font']}", "{t['iconFont']}", sans-serif; font-size: {t['fontSize']}px; }}

.control-center {{
  background: alpha(@base, 0.94);
  border: 1px solid @surface;
  border-radius: {r}px;
  color: @text;
  padding: {sp['xs']}px;
}}
.control-center-list, .control-center-list-placeholder {{ background: transparent; color: @subtext; }}

.widget-title {{ margin: {sp['sm']}px {sp['sm']}px {sp['xs']}px; font-weight: 700; color: @text; }}
.widget-title > button {{
  background: @surface; color: @text; border-radius: 99px; padding: 0 {sp['md']}px;
  min-height: {t['control'] - sp['xs']}px; font-weight: 400;
}}
.widget-title > button:hover {{ background: @surfaceHigh; }}
.widget-dnd {{ margin: 0 {sp['sm']}px {sp['sm']}px; color: @subtext; }}
.widget-dnd > switch {{ background: @surface; border-radius: 99px; }}
.widget-dnd > switch:checked {{ background: @accent; }}
.widget-dnd > switch slider {{ background: @text; border-radius: 99px; }}

/* Notifications, in the list and as pop-ups. */
.notification-row {{ outline: none; background: transparent; }}
.notification-row .notification-background {{ padding: {sp['xs']}px; background: transparent; box-shadow: none; }}
.notification-group, .notification-group.collapsed .notification-row .notification {{ background: transparent; box-shadow: none; }}
.notification-row .notification-background .notification {{
  background: alpha(@base, 0.96);
  border: 1px solid @surface;
  border-radius: {r}px;
  color: @text;
  padding: {sp['md']}px;
}}
.control-center .notification-row .notification-background .notification {{
  background: @surface; border: none; border-radius: {inner}px;
}}
.notification.critical {{ border-color: @red; }}
.notification .summary {{ font-weight: 700; color: @text; }}
.notification .body {{ color: @subtext; }}
.notification .time {{ color: @overlay; font-size: {t['fontSize'] - 2}px; }}
.notification .close-button {{
  background: @surfaceHigh; color: @text; border-radius: 99px; min-width: 20px; min-height: 20px;
}}
.notification-action {{
  background: @surfaceHigh; color: @text; border-radius: {t['radiusSmall']}px;
  min-height: {t['control']}px; margin: {sp['xs']}px {sp['xs'] // 2}px 0;
}}
.notification-action:hover {{ background: @accent; color: @crust; }}
"""
    d = core.STATE / "swaync"
    _write(d / "config.json", json.dumps(config, indent=2, ensure_ascii=False))
    _write(d / "style.css", css)

    # Plain notifications for when the Control Center is turned off.
    mako = f"""font={t['font']} 10
background-color=#{c['base']}f2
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
"""
    _write(core.STATE / "mako.conf", mako)


# --- Wallpaper, app search -----------------------------------------------------

def wallpaper(s, t):
    path = core.wallpaper_path(s)
    text = "splash = false\nipc = true\n"
    if path:
        text += f"\nwallpaper {{\n    monitor =\n    path = {path}\n    fit_mode = cover\n}}\n"
    _write(core.STATE / "hyprpaper.conf", text)


def fuzzel(s, t):
    """⌘⇧Space search and "are you sure?" prompts, in the popup style."""
    c = t["colors"]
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
background={c['base']}f2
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


def gtk_accent(s, t):
    """Give GTK 4 apps (Files, Settings) the nearest built-in accent colour."""
    if not shutil.which("dconf"):
        return
    hexv = t["colors"]["accent"]
    rgb = tuple(int(hexv[i:i + 2], 16) for i in (0, 2, 4))
    name = min(GNOME_ACCENTS, key=lambda n: sum((a - b) ** 2 for a, b in zip(GNOME_ACCENTS[n], rgb)))
    subprocess.run(["dconf", "write", "/org/gnome/desktop/interface/accent-color", f"'{name}'"],
                   check=False, stderr=subprocess.DEVNULL)
    # Close, minimize and zoom on the left in apps that draw their own title
    # bar (Chrome, Files). Written here too because a value saved earlier in
    # the user's own dconf would hide the system default.
    subprocess.run(["dconf", "write", "/org/gnome/desktop/wm/preferences/button-layout", f"'{BUTTON_LAYOUT}'"],
                   check=False, stderr=subprocess.DEVNULL)


GENERATORS = {
    "hyprland": [hyprland],
    "bar": [bar, fuzzel],
    "dock": [dock],
    "notifications": [notifications],
    "wallpaper": [wallpaper],
    "idle": [],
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
