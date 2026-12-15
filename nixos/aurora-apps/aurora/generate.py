"""Turn settings.json into each desktop part's config, in ~/.local/state/aurora.

Every part gets the same colours, font, rounding and motion from the theme,
so they look like one system. Nothing here starts or stops anything; see
desktop.py for that.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import core, motion

# Nerd Font icons (Symbols Nerd Font).
ICON = {
    "logo": "\uf179",  # Apple / system mark in top-left menu bar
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

BUTTON_LAYOUT = {True: ":", False: "close,maximize:"}

GNOME_ACCENTS = {
    "blue": (0x35, 0x84, 0xe4), "teal": (0x21, 0x90, 0xa4), "green": (0x3a, 0x94, 0x4a),
    "yellow": (0xc8, 0x88, 0x00), "orange": (0xed, 0x5b, 0x00), "red": (0xe6, 0x2d, 0x42),
    "pink": (0xd5, 0x61, 0x99), "purple": (0x91, 0x41, 0xac), "slate": (0x6f, 0x83, 0x96),
}

# Waybar visits regexes in JSON key order. Keep the generic reverse-DNS
# fallback disjoint from known classes so e.g. org.gnome.Loupe stays Preview.
def _app_names():
    names = {f"^{re.escape(cls)}$": name for cls, name in core.FRIENDLY_APP_NAMES.items()}
    known = "|".join(re.escape(cls) for cls in core.FRIENDLY_APP_NAMES if "." in cls)
    names["^$"] = "Desktop"
    names[rf"^(?!(?:{known})$)(?:[A-Za-z0-9_-]+\.)+([A-Za-z0-9_-]+)$"] = "$1"
    return names


APP_NAMES = _app_names()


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
        # Lua source is UTF-8. JSON-style Unicode escapes are not valid Lua.
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "{ " + ", ".join(_lua(v, indent) for v in value) + " }"
    items = [f"{pad}    [{_lua(k)}] = {_lua(v, indent + 1)}," for k, v in value.items()]
    return "{\n" + "\n".join(items) + f"\n{pad}}}"


# --- Hyprland ------------------------------------------------------------

def _gaps(s, t):
    sp = t["space"]
    return {
        "none": (0, 0),
        "compact": (sp["xs"] // 2, sp["xs"]),
        "comfortable": (sp["xs"], t["edge"]),
    }.get(s["windows"]["gaps"], (sp["xs"], t["edge"]))


def _external_monitors(s):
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
            "motion_scale": motion.scale(s),
            "springs": t["motion"]["springs"],
            "external_monitors": _external_monitors(s),
            "outline_width": t["outline"]["width"],
            "outline_gradient": t["outline"]["gradient"],
            "outline_turning": t["outline"]["turning"],
        },
    }
    _write(core.STATE / "settings.lua",
           "-- Written by aurora-desktop from settings.json. Edit that instead.\nreturn " + _lua(data) + "\n")


# --- Top bar --------------------------------------------------------------

def bar(s, t):
    tb = s["topBar"]
    cc = s["controlCenter"]["enabled"]
    blur = s["appearance"]["blur"]
    sp = t["space"]
    controlcenter = "aurora-controlcenter"
    settings_page = lambda page: f"aurora-settings --page {page}"
    menu = lambda name, page: f"{controlcenter} --{name}" if cc else settings_page(page)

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
        "height": t["barHeight"],  # 37 logical px: fills the notch strip cleanly at 2x
        "spacing": 2,
        "modules-left": left,
        "modules-center": [],
        "modules-right": right,
        "custom/logo": {
            "format": ICON["logo"],
            "tooltip": False,
            "on-click": f"{controlcenter} --menu",
        },
        "hyprland/window": {
            "format": "{class}",
            "rewrite": APP_NAMES,
            "separate-outputs": True,
            "max-length": 26,
            "tooltip": False,
            "on-click": f"{controlcenter} --app-menu",
        },
        "hyprland/workspaces": {
            "format": "",
            "on-click": "activate",
            "disable-scroll": True,
            "show-special": False,
            "ignore-workspaces": ["special:.*", "-99"],
            "all-outputs": False,
        },
        "tray": {"icon-size": 15, "spacing": sp["sm"]},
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
            "on-click-right": "aurora-desktop media volume-mute",
            "scroll-step": 4,
        },
        "battery": {
            "format": "{icon}" + pct, "format-icons": ICON["battery"],
            "format-charging": ICON["charging"] + pct, "format-plugged": ICON["charging"] + pct,
            "states": {"warning": 20, "critical": 10}, "tooltip": False,
            "on-click": settings_page("battery"),
        },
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
    bar_bg = "alpha(@menuBar, 0.76)" if blur else "@menuBar"
    css = core.gtk_colors(t) + f"""
* {{
  font-family: "SF Pro Text", "{t['font']}", "{t['iconFont']}", sans-serif;
  font-size: {t['fontSize']}px;
  font-weight: 500;
  letter-spacing: -0.011em;
  min-height: 0;
  border: none;
  border-radius: 0;
  box-shadow: none;
  transition: background {t['motion']['fast']} {t['motion']['curve']},
              color {t['motion']['fast']} {t['motion']['curve']};
}}

window#waybar {{
  background: {bar_bg};
  color: @text;
  box-shadow: inset 0 -1px 0 alpha(@surfaceHigh, 0.44);
}}

.modules-left {{ margin-left: {t['edge']}px; }}
.modules-right {{ margin-right: {t['edge']}px; }}

#custom-logo, #window, #tray, #network, #bluetooth, #wireplumber, #battery,
#custom-notifications, #custom-controlcenter, #custom-clock {{
  padding: 0 {sp['sm'] + 1}px;
  margin: {pill_margin}px 0;
  border-radius: {t['radiusSmall']}px;
}}
#custom-clock, #battery {{
  font-feature-settings: "tnum" 1;
}}
#custom-clock {{ padding: 0 {sp['sm'] + 2}px; }}

#custom-logo:hover, #window:hover, #network:hover, #bluetooth:hover, #wireplumber:hover,
#battery:hover, #custom-notifications:hover, #custom-controlcenter:hover, #custom-clock:hover {{
  background: alpha(@text, 0.11);
}}
#custom-logo:active, #window:active, #network:active, #bluetooth:active, #wireplumber:active,
#battery:active, #custom-notifications:active, #custom-controlcenter:active, #custom-clock:active {{
  background: alpha(@text, 0.18);
}}

#custom-logo {{
  font-family: "{t['iconFont']}";
  font-size: 15px;
  padding: 0 {sp['sm'] + 3}px;
  color: @text;
}}
#window {{
  font-weight: 600;
  letter-spacing: -0.016em;
  padding: 0 {sp['sm'] + 1}px;
}}

#network, #bluetooth, #wireplumber, #custom-notifications, #custom-controlcenter {{
  font-size: 14px;
}}
#bluetooth.connected {{ color: @accent; }}
#custom-notifications.notification {{ color: @accent; }}
#custom-notifications.dnd {{ color: @overlay; }}

/* Desktops: smooth geometric capsule indicators; completely hidden when only 1 desktop exists. */
#workspaces {{
  margin: 0 {sp['xs']}px;
}}
#workspaces button {{
  min-width: 6px;
  min-height: 6px;
  padding: 0;
  /* Keep the indicator small and give it a full-height click target. */
  border: solid transparent;
  border-width: {(t['barHeight'] - 6) // 2}px {sp['xs']}px;
  background-image: none;
  background-clip: padding-box;
  margin: 0;
  border-radius: 99px;
  background-color: alpha(@text, 0.28);
  color: transparent;
  font-size: 0;
  transition: min-width {t['motion']['normal']} {t['motion']['curve']},
              background-color {t['motion']['fast']} {t['motion']['curve']};
}}
#workspaces button:hover {{
  background-color: alpha(@text, 0.52);
}}
#workspaces button.active {{
  min-width: 18px;
  background-color: @accent;
}}
#workspaces button:only-child {{
  border: none;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0;
  opacity: 0;
  background: transparent;
  box-shadow: none;
}}

#battery.charging, #battery.plugged {{ color: @green; }}
#battery.warning:not(.charging) {{ color: @yellow; }}
#battery.critical:not(.charging) {{ color: @red; }}

#bluetooth.off, #bluetooth.disabled, #network.disconnected,
#network.disabled, #wireplumber.muted {{ color: @overlay; }}

/* Tray menus in the same machined-glass style as Aurora's popups. */
menu {{
  background: alpha(@panels, 0.92);
  border: 1px solid alpha(@surfaceHigh, 0.72);
  border-radius: {t['radius']}px;
  padding: {sp['xs']}px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08), 0 14px 36px rgba(0, 0, 0, 0.45);
}}
menu menuitem {{
  min-height: {t['control']}px;
  padding: 0 {sp['md']}px;
  border-radius: {max(4, t['radius'] - sp['xs'])}px;
  color: @text;
}}
menu menuitem:hover {{ background: @accent; color: @crust; }}
menu separator {{ background: alpha(@surfaceHigh, 0.55); min-height: 1px; margin: {sp['xs']}px {sp['sm']}px; }}
tooltip {{ background: alpha(@panels, 0.94); border: 1px solid alpha(@surfaceHigh, 0.7); border-radius: {t['radiusSmall']}px; }}
"""

    d = core.STATE / "waybar"
    _write(d / "config.json", json.dumps(config, indent=2, ensure_ascii=False))
    _write(d / "style.css", css)
    (d / "menu.xml").unlink(missing_ok=True)


# --- Dock -------------------------------------------------------------------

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
    blur = s["appearance"]["blur"]
    outer = t["radius"] + sp["sm"]
    dock_bg = "alpha(@dock, 0.74)" if blur else "@dock"
    css = core.gtk_colors(t) + f"""
window {{
  background: {dock_bg};
  border: 1px solid alpha(@surfaceHigh, 0.68);
  border-radius: {outer}px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.10);
}}
#box {{ padding: {sp['xs'] + 1}px {sp['xs'] + 2}px; }}
button, image {{ background: none; border: none; box-shadow: none; outline: none; }}
button {{
  padding: {sp['xs']}px;
  margin: 0 2px;
  border-radius: {t['radius']}px;
  transition: background-color {t['motion']['fast']} {t['motion']['curve']},
              box-shadow {t['motion']['fast']} {t['motion']['curve']};
}}
button:hover {{
  background: alpha(@text, 0.13);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}}
button:active {{ background: alpha(@text, 0.22); }}
button:focus {{ box-shadow: none; }}
"""
    cfg = core.HOME / ".config" / "nwg-dock-hyprland"
    _write(cfg / "aurora.css", css)
    pinned = "\n".join(d["pinned"]) + "\n"
    pin_file = core.HOME / ".cache" / "nwg-dock-pinned"
    last = core.STATE / "dock-pinned.last"
    if not pin_file.exists() or (last.exists() and last.read_text() != pinned):
        _write(pin_file, pinned)
    _write(last, pinned)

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
        args += ["-d", "-hd", "25"]
    else:
        args += ["-x"]
    return args


# --- Terminal (foot) --------------------------------------------------------------

FOOT_MARKER = "# Generated by aurora-desktop from settings.json"


def foot_terminal(s, t):
    """Give the Terminal app the same crisp Retina typography, padding and colours."""
    cfg_path = core.HOME / ".config" / "foot" / "foot.ini"
    if cfg_path.exists():
        try:
            existing = cfg_path.read_text()
            if FOOT_MARKER not in existing:
                return  # owner wrote a custom foot.ini by hand; leave it intact
        except OSError:
            return
    c = t["colors"]
    alpha = "0.93" if s["appearance"]["blur"] else "1.0"
    ini = f"""{FOOT_MARKER}
[main]
font={t['fontMono']}:size=11.5
dpi-aware=no
pad=18x14 center
selection-target=clipboard

[scrollback]
lines=10000

[cursor]
style=beam
blink=yes
beam-thickness=1.6
color={c['crust']} {c['accent']}

[mouse]
hide-when-typing=yes

[colors-dark]
alpha={alpha}
background={c['mantle']}
foreground={c['text']}
selection-foreground={c['crust']}
selection-background={c['accent']}
urls={c['accent']}

regular0={c['surface']}
regular1={c['red']}
regular2={c['green']}
regular3={c['yellow']}
regular4=89b4fa
regular5=cba6f7
regular6=94e2d5
regular7={c['subtext']}

bright0={c['surfaceHigh']}
bright1={c['red']}
bright2={c['green']}
bright3={c['yellow']}
bright4=b4befe
bright5=f5c2e7
bright6=89dceb
bright7={c['text']}
"""
    _write(cfg_path, ini)


# --- Notifications ---------------------------------------------------------------

def notifications(s, t):
    c = t["colors"]
    sp = t["space"]
    edge = t["edge"]
    width = t["panelWidth"]
    r = t["radius"]
    mako = f"""font={t['font']} 10
background-color=#{c['panels']}ee
text-color=#{c['text']}
border-color=#{c['surfaceHigh']}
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


# --- Wallpaper, quick search -----------------------------------------------------

def wallpaper(s, t):
    path = core.wallpaper_path(s)
    text = "splash = false\nipc = true\n"
    if path:
        text += f"\nwallpaper {{\n    monitor =\n    path = {path}\n    fit_mode = cover\n}}\n"
    _write(core.STATE / "hyprpaper.conf", text)


def fuzzel(s, t):
    """⌥⌘Space quick search, styled like Aurora's machined-glass popups."""
    c = t["colors"]
    sp = t["space"]
    _write(core.STATE / "fuzzel.ini", f"""[main]
font={t['font']}:size=11
dpi-aware=no
icon-theme=Papirus-Dark
terminal=foot
prompt="⌕  "
width=38
lines=8
horizontal-pad={sp['md'] + 2}
vertical-pad={sp['md']}
inner-pad={sp['sm']}
line-height={t['control'] + 4}
layer=overlay

[colors]
background={c['panels']}eb
text={c['text']}ff
prompt={c['accent']}ff
input={c['text']}ff
match={c['accent']}ff
selection={c['accent']}ff
selection-text={c['crust']}ff
selection-match={c['crust']}ff
border={c['surfaceHigh']}cc

[border]
width=1
radius={t['radius']}
selection-radius={max(4, t['radius'] - sp['xs'])}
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
    subprocess.run(["dconf", "write", "/org/gnome/desktop/interface/font-hinting", "'none'"],
                   check=False, stderr=subprocess.DEVNULL)
    subprocess.run(["dconf", "write", "/org/gnome/desktop/interface/font-antialiasing", "'grayscale'"],
                   check=False, stderr=subprocess.DEVNULL)
    subprocess.run(["dconf", "write", "/org/gnome/desktop/interface/enable-animations",
                    "true" if s["motion"]["enabled"] else "false"], check=False, stderr=subprocess.DEVNULL)
    layout = BUTTON_LAYOUT[bool(s["windows"]["titleBars"])]
    subprocess.run(["dconf", "write", "/org/gnome/desktop/wm/preferences/button-layout", f"'{layout}'"],
                   check=False, stderr=subprocess.DEVNULL)


CHROME_PREFS = core.HOME / ".config" / "google-chrome" / "Default" / "Preferences"


def chrome_title_bar(s, t):
    if not CHROME_PREFS.is_file() or subprocess.run(
            ["pgrep", "-f", "[/]chrome/chrome( |$)"], stdout=subprocess.DEVNULL).returncode == 0:
        return
    try:
        prefs = json.loads(CHROME_PREFS.read_text())
    except (OSError, json.JSONDecodeError):
        return
    browser = prefs.setdefault("browser", {})
    want = not s["windows"]["titleBars"]
    if browser.get("custom_chrome_frame") == want:
        return
    browser["custom_chrome_frame"] = want
    CHROME_PREFS.write_text(json.dumps(prefs, separators=(",", ":")))


GENERATORS = {
    "hyprland": [hyprland, chrome_title_bar, foot_terminal],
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
    if parts == ["compositor"]:
        hyprland(s, t)
        return s
    for part in parts or GENERATORS:
        for fn in GENERATORS.get(part, []):
            fn(s, t)
    if parts and "hyprland" in parts and "gtk" not in parts:
        gtk_accent(s, t)
    return s
