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
}

GAPS = {"none": (0, 0), "compact": (3, 5), "comfortable": (5, 10)}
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
    "^dev\\.aurora\\.Launchpad$": "Launchpad",
    "^com\\.saivert\\.pwvucontrol$": "Sound",
    "^nm-connection-editor$": "Network",
    "^blueman-manager$": "Bluetooth",
    "^nwg-displays$": "Displays",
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

def hyprland(s, t):
    c = t["colors"]
    gaps_in, gaps_out = GAPS.get(s["windows"]["gaps"], GAPS["comfortable"])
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
        },
    }
    _write(core.STATE / "settings.lua",
           "-- Written by aurora-desktop from settings.json. Edit that instead.\nreturn " + _lua(data) + "\n")


# --- Top bar --------------------------------------------------------------

def bar(s, t):
    tb = s["topBar"]
    cc = s["controlCenter"]["enabled"]
    panel = "aurora-desktop panel"
    settings_page = lambda page: f"aurora-settings --page {page}"

    left = ["custom/logo"]
    if tb["showAppName"]:
        left.append("hyprland/window")
    if tb["showDesktopDots"]:
        left.append("hyprland/workspaces")
    right = ["tray", "network", "bluetooth", "wireplumber", "battery"]
    if cc:
        right.append("custom/notifications")
    right.append("custom/clock")

    date = "%a %b %-d  " if tb["showDate"] else ""
    clock = ("%H:%M" if tb["clock24Hour"] else "%-I:%M") + (":%S" if tb["showSeconds"] else "") + \
        ("" if tb["clock24Hour"] else " %p")
    pct = "  {capacity}%" if tb["showBatteryPercent"] else ""

    config = {
        "layer": "top",
        "position": "top",
        "height": 37,  # fills the strip beside the notch at 2x
        "spacing": 4,
        "modules-left": left,
        "modules-center": [],
        "modules-right": right,
        "custom/logo": {
            "format": ICON["logo"],
            "tooltip": False,
            "menu": "on-click",
            "menu-file": str(core.STATE / "waybar" / "menu.xml"),
            "menu-actions": {
                "about": settings_page("about"),
                "settings": "aurora-settings",
                "launchpad": "aurora-launchpad",
                "files": "nautilus --new-window",
                "lock": "aurora-desktop lock",
                "restart": "aurora-desktop power restart",
                "shutdown": "aurora-desktop power shutdown",
                "logout": "aurora-desktop power logout",
            },
        },
        "hyprland/window": {"format": "{class}", "rewrite": APP_NAMES, "max-length": 24, "tooltip": False},
        "hyprland/workspaces": {"format": "{icon}", "format-icons": {"default": "●", "active": "●"}},
        "tray": {"icon-size": 16, "spacing": 10},
        "network": {
            "format-wifi": "{icon}", "format-icons": ICON["wifi"], "format-ethernet": ICON["wired"],
            "format-disconnected": ICON["wifiOff"], "format-disabled": ICON["wifiOff"], "tooltip": False,
            "on-click": panel if cc else settings_page("wifi"),
            "on-click-right": settings_page("wifi"),
        },
        "bluetooth": {
            "format": ICON["bt"], "format-off": ICON["btOff"], "format-disabled": ICON["btOff"],
            "format-connected": ICON["btConnected"], "tooltip": False,
            "on-click": panel if cc else settings_page("bluetooth"),
            "on-click-right": settings_page("bluetooth"),
        },
        "wireplumber": {
            "format": "{icon}", "format-icons": ICON["volume"], "format-muted": ICON["muted"], "tooltip": False,
            "on-click": panel if cc else settings_page("sound"),
            "on-click-right": "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle",
            "scroll-step": 5,
        },
        "battery": {
            "format": "{icon}" + pct, "format-icons": ICON["battery"],
            "format-charging": ICON["charging"] + pct, "format-plugged": ICON["charging"] + pct,
            "states": {"warning": 20, "critical": 10}, "tooltip": False,
            "on-click": settings_page("battery"),
        },
        "custom/notifications": {
            "exec": "swaync-client -swb", "return-type": "json", "escape": True, "tooltip": False,
            "format": "{icon}",
            "format-icons": {
                "notification": ICON["bellRing"], "none": ICON["bell"],
                "dnd-notification": ICON["bellOff"], "dnd-none": ICON["bellOff"],
                "inhibited-notification": ICON["bellRing"], "inhibited-none": ICON["bell"],
                "dnd-inhibited-notification": ICON["bellOff"], "dnd-inhibited-none": ICON["bellOff"],
            },
            "on-click": panel,
            "on-click-right": "swaync-client -d -sw",
        },
        "custom/clock": {
            "exec": f"date '+{date}{clock}'",
            "interval": 1 if tb["showSeconds"] else 5,
            "tooltip": False,
            "on-click": panel if cc else "",
        },
    }

    menu = """<?xml version="1.0" encoding="UTF-8"?>
<interface>
  <object class="GtkMenu" id="menu">
    <child><object class="GtkMenuItem" id="about"><property name="label">About This Mac</property></object></child>
    <child><object class="GtkSeparatorMenuItem"/></child>
    <child><object class="GtkMenuItem" id="settings"><property name="label">System Settings…</property></object></child>
    <child><object class="GtkMenuItem" id="launchpad"><property name="label">Launchpad</property></object></child>
    <child><object class="GtkMenuItem" id="files"><property name="label">Files</property></object></child>
    <child><object class="GtkSeparatorMenuItem"/></child>
    <child><object class="GtkMenuItem" id="lock"><property name="label">Lock Screen</property></object></child>
    <child><object class="GtkSeparatorMenuItem"/></child>
    <child><object class="GtkMenuItem" id="restart"><property name="label">Restart…</property></object></child>
    <child><object class="GtkMenuItem" id="shutdown"><property name="label">Shut Down…</property></object></child>
    <child><object class="GtkMenuItem" id="logout"><property name="label">Log Out…</property></object></child>
  </object>
</interface>
"""

    css = core.gtk_colors(t) + f"""
* {{
  font-family: "{t['font']}", "{t['iconFont']}", sans-serif;
  font-size: 13px;
  min-height: 0;
  border: none;
  border-radius: 0;
  box-shadow: none;
  transition: all {t['motion']['normal']} {t['motion']['curve']};
}}

window#waybar {{ background: @base; color: @text; }}

/* Every item is a soft pill that lights up under the pointer. */
#custom-logo, #window, #tray, #network, #bluetooth, #wireplumber,
#battery, #custom-notifications, #custom-clock {{
  padding: 0 10px;
  margin: 5px 0;
  border-radius: {t['radiusSmall']}px;
}}

#custom-logo:hover, #network:hover, #bluetooth:hover, #wireplumber:hover,
#battery:hover, #custom-notifications:hover, #custom-clock:hover {{
  background: @surface;
}}

#custom-logo {{ font-size: 17px; padding: 0 14px 0 12px; color: @accent; }}
#window {{ font-weight: 700; padding-left: 4px; }}
window#waybar.empty #window {{ padding: 0; margin: 0; }}

#network, #bluetooth, #wireplumber, #custom-notifications {{ font-size: 16px; padding: 0 8px; }}
#custom-notifications.notification, #custom-notifications.inhibited-notification {{ color: @accent; }}
#custom-notifications.dnd-none, #custom-notifications.dnd-notification {{ color: @overlay; }}

/* Desktops: a dot each; the current one is the accent colour. */
#workspaces {{ margin: 0 6px; }}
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

menu {{
  background: @base;
  border: 1px solid @surface;
  border-radius: {t['radius']}px;
  padding: 6px;
}}
menu menuitem {{ padding: 6px 14px; border-radius: 6px; color: @text; }}
menu menuitem:hover {{ background: @accent; color: @crust; }}
menu separator {{ background: @surface; min-height: 1px; margin: 4px 8px; }}
"""

    d = core.STATE / "waybar"
    _write(d / "config.json", json.dumps(config, indent=2, ensure_ascii=False))
    _write(d / "style.css", css)
    _write(d / "menu.xml", menu)


# --- Dock -------------------------------------------------------------------

def dock(s, t):
    c = t["colors"]
    d = s["dock"]
    css = core.gtk_colors(t) + f"""
window {{
  background: alpha(@base, 0.82);
  border: 1px solid alpha(@surfaceHigh, 0.6);
  border-radius: {t['radius'] + 6}px;
}}
#box {{ padding: 6px 8px; }}
button, image {{ background: none; border: none; box-shadow: none; }}
button {{
  padding: 4px;
  margin: 0 2px;
  border-radius: {t['radius']}px;
  transition: all {t['motion']['normal']} {t['motion']['curve']};
}}
button:hover {{ background: alpha(@text, 0.12); padding-bottom: 8px; margin-top: -4px; }}
button:active {{ background: alpha(@text, 0.2); }}
button:focus {{ box-shadow: none; }}
#active {{ border-bottom: 2px solid @accent; }}
"""
    cfg = core.HOME / ".config" / "nwg-dock-hyprland"
    _write(cfg / "aurora.css", css)
    _write(core.HOME / ".cache" / "nwg-dock-pinned", "\n".join(d["pinned"]) + "\n")


def dock_args(s):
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
    args += [margin, "8"]
    if d["autoHide"]:
        args += ["-d", "-hd", "30"]
    else:
        args += ["-x"]  # keep windows from going underneath
    return args


# --- Control Center and notifications ------------------------------------------

def notifications(s, t):
    c = t["colors"]
    # Quick toggles call aurora-desktop, which reads SWAYNC_TOGGLE_STATE itself.
    toggle = lambda what: {"type": "toggle", "active": True,
                           "command": f"aurora-desktop switch {what}",
                           "update-command": f"aurora-desktop status {what}"}
    config = {
        "positionX": "right",
        "positionY": "top",
        "layer": "overlay",
        "control-center-layer": "top",
        "layer-shell": True,
        "layer-shell-cover-screen": False,
        "cssPriority": "user",
        "control-center-margin-top": 8,
        "control-center-margin-right": 8,
        "control-center-margin-bottom": 8,
        "notification-window-width": 380,
        "control-center-width": 380,
        "fit-to-screen": False,
        "control-center-height": 640,
        "timeout": 6,
        "timeout-low": 4,
        "timeout-critical": 0,
        "transition-time": 220,
        "hide-on-clear": False,
        "hide-on-action": True,
        "relative-timestamps": True,
        "notification-grouping": True,
        "keyboard-shortcuts": True,
        "image-visibility": "when-available",
        "text-empty": "No Notifications",
        "widgets": ["buttons-grid", "volume", "backlight", "mpris", "title", "notifications"],
        "widget-config": {
            "buttons-grid": {
                "buttons-per-row": 4,
                "actions": [
                    {"label": ICON["wifi"][3], **toggle("wifi")},
                    {"label": ICON["bt"], **toggle("bluetooth")},
                    {"label": ICON["bellOff"], **toggle("dnd"), "active": False},
                    {"label": "\U000f0493", "command": "aurora-desktop settings"},
                ],
            },
            "volume": {"label": ICON["volume"][2], "show-per-app": False},
            "backlight": {"label": "\U000f00e0", "device": "apple-panel-bl"},
            "mpris": {"autohide": True, "show-album-art": "when-available"},
            "title": {"text": "Notifications", "clear-all-button": True, "button-text": "Clear"},
            "notifications": {"vexpand": True},
        },
    }

    r = t["radius"]
    css = core.gtk_colors(t) + f"""
* {{ font-family: "{t['font']}", "{t['iconFont']}", sans-serif; }}

.control-center {{
  background: alpha(@base, 0.94);
  border: 1px solid @surface;
  border-radius: {r + 4}px;
  color: @text;
  padding: 10px;
}}
.control-center-list, .control-center-list-placeholder {{ background: transparent; color: @subtext; }}

/* Quick toggles: tiles that fill with the accent colour when on. */
.widget-buttons-grid {{ padding: 4px; }}
.widget-buttons-grid > flowbox > flowboxchild > button {{
  background: @surface;
  color: @text;
  border-radius: {r}px;
  min-height: 52px;
  font-size: 20px;
  transition: all 220ms cubic-bezier(0.22, 1, 0.36, 1);
}}
.widget-buttons-grid > flowbox > flowboxchild > button:hover {{ background: @surfaceHigh; }}
.widget-buttons-grid .active, .widget-buttons-grid flowboxchild.active > button,
.widget-buttons-grid .toggle:checked, .widget-buttons-grid button:checked {{ background: @accent; color: @crust; }}

.widget-volume, .widget-backlight {{
  background: @surface;
  border-radius: {r}px;
  margin: 4px;
  padding: 6px 12px;
  font-size: 16px;
}}
.widget-volume trough, .widget-backlight trough {{ background: @surfaceHigh; border-radius: 99px; min-height: 6px; }}
.widget-volume highlight, .widget-backlight highlight {{ background: @accent; border-radius: 99px; }}
.widget-volume slider, .widget-backlight slider {{ background: @text; border-radius: 99px; min-width: 16px; min-height: 16px; }}

.widget-mpris-player {{ background: @surface; border-radius: {r}px; margin: 4px; padding: 8px; }}

.widget-title {{ margin: 10px 6px 4px; font-weight: 700; color: @text; }}
.widget-title > button {{
  background: @surface; color: @text; border-radius: 99px; padding: 2px 12px; font-weight: 400;
}}
.widget-title > button:hover {{ background: @surfaceHigh; }}

/* Notifications, in the panel and as pop-ups. */
.notification-row {{ outline: none; background: transparent; }}
.notification-row .notification-background {{ padding: 4px; background: transparent; box-shadow: none; }}
.notification-group, .notification-group.collapsed .notification-row .notification {{ background: transparent; box-shadow: none; }}
.notification-row .notification-background .notification {{
  background: alpha(@base, 0.96);
  border: 1px solid @surface;
  border-radius: {r}px;
  color: @text;
  padding: 10px;
}}
.control-center .notification-row .notification-background .notification {{ background: @surface; border: none; }}
.notification.critical {{ border-color: @red; }}
.notification .summary {{ font-weight: 700; color: @text; }}
.notification .body {{ color: @subtext; }}
.notification .time {{ color: @overlay; }}
.notification .close-button {{
  background: @surfaceHigh; color: @text; border-radius: 99px; min-width: 22px; min-height: 22px;
}}
.notification-action {{ background: @surfaceHigh; color: @text; border-radius: {t['radiusSmall']}px; }}
.notification-action:hover {{ background: @accent; color: @crust; }}
"""
    d = core.STATE / "swaync"
    _write(d / "config.json", json.dumps(config, indent=2, ensure_ascii=False))
    _write(d / "style.css", css)

    # Plain notifications for when the Control Center is turned off.
    mako = f"""font={t['font']} 11
background-color=#{c['base']}f2
text-color=#{c['text']}
border-color=#{c['surface']}
border-size=1
border-radius={t['radius']}
padding=14
margin=10
width=360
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
    c = t["colors"]
    _write(core.STATE / "fuzzel.ini", f"""[main]
font={t['font']}:size=12
icon-theme=Papirus-Dark
terminal=foot
prompt="  "
width=32
lines=8
horizontal-pad=20
vertical-pad=14
inner-pad=10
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
border={c['accent']}99

[border]
width=1
radius={t['radius']}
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
