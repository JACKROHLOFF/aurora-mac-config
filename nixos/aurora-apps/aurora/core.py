"""Shared pieces: where settings live, reading and writing them, the theme.

Every choice lives in one file, ~/aurora-mac-config/nixos/settings.json. It
only needs the values that differ from defaults.json; anything missing falls
back to the default. The Settings app, the `aurora-desktop` command and AI
agents all edit that same file.
"""

import copy
import json
import os
import re
import subprocess
from pathlib import Path

# Our apps' wrapper preloads gtk4-layer-shell for Aurora's popups. Nothing we
# start (the Dock, apps from the App Library) should inherit it: the Dock
# turns into a normal window if it does.
os.environ.pop("LD_PRELOAD", None)

HOME = Path.home()
REPO = Path(os.environ.get("AURORA_MAC_CONFIG_DIR", HOME / "aurora-mac-config"))
SETTINGS_PATH = Path(os.environ.get("AURORA_SETTINGS", REPO / "nixos" / "settings.json"))
STATE = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local" / "state")) / "aurora"
DEFAULTS_PATH = Path(__file__).with_name("defaults.json")
# The PoppyOS logo files (branding.nix).
BRANDING = Path(os.environ.get("POPPYOS_BRANDING", "/run/current-system/sw/share/poppyos"))

WALLPAPER_DIRS = [
    Path("/run/current-system/sw/share/backgrounds/nixos"),
    Path("/run/current-system/sw/share/backgrounds"),
    HOME / "Pictures" / "Wallpapers",
]
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

# Apps that keep their own title bar instead of Hyprland's: ours, whose
# buttons call `aurora-desktop window` themselves (ui.header_bar). Every other
# app gets Hyprland's bar, because Hyprland ignores an app's own minimize
# button.
OWN_TITLE_BAR = r"^dev\.aurora\..*$"

# Apps' names in the menu bar where their own entry's name isn't the one
# you'd expect (window class pattern -> name).
APP_NAMES = {
    "^google-chrome$": "Chrome",
    "^org\\.gnome\\.Nautilus$": "Files",
    "^foot$": "Terminal",
    "^firefox$": "Firefox",
    "^dev\\.aurora\\.Settings$": "Settings",
    "^dev\\.aurora\\.Launchpad$": "App Library",
}


def app_names():
    """{window class: app name} for every installed app, from its desktop entry."""
    try:
        from gi.repository import Gio
    except ImportError:
        return {}
    names = {}
    for a in Gio.AppInfo.get_all():
        if not isinstance(a, Gio.DesktopAppInfo) or not a.get_name():
            continue
        ident = (a.get_id() or "").removesuffix(".desktop")
        for key in (a.get_startup_wm_class(), ident):
            if key:
                names.setdefault(key, a.get_name())
    return names


def app_name(cls, names=None):
    """The name to show for a window's app, as macOS shows it in the menu bar."""
    cls = cls or ""
    for pattern, name in APP_NAMES.items():
        if re.match(pattern, cls):
            return name
    names = app_names() if names is None else names
    lower = {k.lower(): v for k, v in names.items()}
    return names.get(cls) or lower.get(cls.lower()) or cls[:1].upper() + cls[1:]


def defaults():
    with open(DEFAULTS_PATH) as f:
        return json.load(f)


def _merge(base, override):
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _read_user():
    try:
        with open(SETTINGS_PATH) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        # A broken file shouldn't take the desktop down: use the defaults
        # and say what's wrong.
        print(f"aurora: {SETTINGS_PATH} isn't valid JSON ({e}); using defaults.")
        return {}


def load():
    """All settings: defaults with the owner's choices on top."""
    return _merge(defaults()["settings"], _read_user())


def get(settings, dotted):
    node = settings
    for part in dotted.split("."):
        node = node[part]
    return node


def set_value(dotted, value):
    """Change one setting in settings.json, keeping everything else as is."""
    user = _read_user()
    node = user
    parts = dotted.split(".")
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_PATH.with_suffix(".json.tmp")
    with open(tmp, "w") as f:
        json.dump(user, f, indent=2)
        f.write("\n")
    tmp.replace(SETTINGS_PATH)


def theme(settings=None):
    """The shared look, with the owner's accent colour."""
    settings = settings or load()
    t = copy.deepcopy(defaults()["theme"])
    c = t["colors"]
    c["accent"] = settings["appearance"]["accent"].lstrip("#")
    # The owner's own colours (Settings → Appearance → Colours). Each one
    # left empty follows the theme: the outline the accent, the title bar
    # the darker mantle, the rest the base colour.
    own = settings["appearance"].get("colors") or {}

    def pick(key, fallback):
        v = own.get(key)
        return v.lstrip("#").lower() if isinstance(v, str) and v.strip("#") else fallback
    c["outline"] = pick("outline", c["accent"])
    c["outlineEnd"] = pick("outlineEnd", c["outline"])
    c["titleBar"] = pick("titleBar", c["mantle"])
    c["menuBar"] = pick("menuBar", c["base"])
    c["dock"] = pick("dock", c["base"])
    c["panels"] = pick("panels", c["base"])
    # Text on each colour the owner can pick: dark on light colours, light on
    # dark ones, whichever reads better (titleBarText, menuBarText...).
    for key in ("titleBar", "menuBar", "dock", "panels", "accent"):
        c[key + "Text"] = ink(c[key], c["text"], c["crust"])
    t["outline"] = {
        "width": max(1, min(3, int(own.get("outlineWidth") or 1))),
        "gradient": c["outlineEnd"] != c["outline"],
        "turning": bool(own.get("outlineTurning")),
    }
    if not settings["appearance"]["roundedCorners"]:
        t["radius"] = 0
        t["radiusSmall"] = 4
    return t


def _luminance(hexv):
    """How bright a colour looks (WCAG relative luminance, 0 to 1)."""
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexv[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    """WCAG contrast ratio between two colours: 1 (none) to 21 (black on white)."""
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def ink(background, light, dark):
    """The light or the dark text colour, whichever reads better on background."""
    return light if contrast(background, light) >= contrast(background, dark) else dark


def _mix(a, b, k):
    """Colour a moved k of the way towards colour b."""
    return "".join(f"{round(int(a[i:i + 2], 16) * (1 - k) + int(b[i:i + 2], 16) * k):02x}" for i in (0, 2, 4))


def on(t, surface):
    """The theme for things drawn on one of the theme's colours (\"menuBar\",
    \"dock\", \"panels\"...). On a light colour, text, dim text and the greys
    behind buttons turn dark, so everything on it stays readable. On a dark
    colour nothing changes."""
    c = t["colors"]
    bg = c[surface]
    if ink(bg, c["text"], c["crust"]) == c["text"]:
        return t
    t = copy.deepcopy(t)
    c = t["colors"]
    c.update(text=c["crust"], subtext=_mix(bg, c["crust"], 0.7), overlay=_mix(bg, c["crust"], 0.5),
             surface=_mix(bg, c["crust"], 0.1), surfaceHigh=_mix(bg, c["crust"], 0.2))
    return t


def gtk_colors(t):
    """GTK CSS colour names (@accent, @base...) for every stylesheet."""
    return "".join(f"@define-color {k} #{v};\n" for k, v in t["colors"].items())


def px(t, name):
    """A size from the theme's layout scale: "md" -> 12, "edge" -> 8."""
    return t["space"][name] if name in t["space"] else t[name]


# --- talking to system services --------------------------------------------------
# Settings and Control Center both use these, so they behave the same way.

def run(cmd, timeout=8):
    """A command's output, or "" if it failed."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ok(cmd, timeout=20):
    """Run a command and return the finished process (returncode, stdout, stderr)."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def spawn(cmd):
    """Start a program and forget about it."""
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def hyprctl_json(what):
    try:
        return json.loads(run(["hyprctl", *what.split(), "-j"]) or "null")
    except json.JSONDecodeError:
        return None


def wifi_networks(rescan=False):
    """Networks in range, the connected one first: [(ssid, {inuse, signal, security})]."""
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


def wifi_saved():
    """Names of Wi-Fi networks this Mac has joined before."""
    return {l.rsplit(":", 1)[0].replace("\\:", ":") for l in
            run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"]).splitlines()
            if l.endswith(":802-11-wireless")}


def wifi_level(signal):
    """The signal-strength icon for a 0-100 signal."""
    level = "excellent" if signal > 75 else "good" if signal > 50 else "ok" if signal > 25 else "weak"
    return f"network-wireless-signal-{level}-symbolic"


def wpctl_nodes(kind):
    """Sinks or Sources from `wpctl status`: [(id, name, is_default)].

    Filters count too: the Mac's tuned microphone and the Focus Stereo
    output are filter chains, which wpctl lists under "Filters", by their
    internal name, so their readable name comes from `wpctl inspect`.
    """
    audio = run(["wpctl", "status"]).split("Video")[0]
    nodes = []
    m = re.search(rf"{kind}:\n(.*?)(?:\n\s*[│├└]─|\n\n)", audio, re.S)
    if m:
        for line in m.group(1).splitlines():
            n = re.search(r"(\*)?\s+(\d+)\.\s+(.+?)\s+\[vol", line)
            if n:
                nodes.append((n.group(2), n.group(3).strip(), bool(n.group(1))))
    media_class = {"Sinks": "Audio/Sink", "Sources": "Audio/Source"}.get(kind)
    f = re.search(r"Filters:\n(.*?)(?:\n\s*[│├└]─|\n\n)", audio, re.S)
    if media_class and f:
        for line in f.group(1).splitlines():
            n = re.search(rf"(\*)?\s+(\d+)\.\s+(\S+)\s+\[{media_class}\]", line)
            if n:
                info = run(["wpctl", "inspect", n.group(2)])
                d = re.search(r'node\.description = "(.*)"', info)
                nodes.append((n.group(2), d.group(1) if d else n.group(3), bool(n.group(1))))
    return nodes


def display_report(monitors):
    """The built-in screen's mode and what Hyprland says about it, in one line each.

    The refresh rate is the mode's top rate. With adaptive refresh on, the
    panel goes slower when nothing moves, which Hyprland can't report.
    """
    panel = next((m for m in monitors or [] if m.get("name") == "eDP-1" and not m.get("disabled")), None)
    if not panel:
        return "The built-in display is off."
    scale = panel.get("scale") or 1
    w, h = panel.get("width", 0), panel.get("height", 0)
    mode = (f"{w} × {h} at {panel.get('refreshRate', 0):g} Hz · {scale:g}× · "
            f"looks like {round(w / scale)} × {round(h / scale)}")
    vrr = {True: "on", False: "off"}.get(panel.get("vrr"), "unknown")
    hdr = "HDR capable" if (panel.get("hardwareDetails") or {}).get("hdr") else "SDR"
    return f"{mode}\nAdaptive refresh {vrr} · {hdr} · colours {panel.get('colorManagementPreset') or 'unknown'}"


def volume(target="@DEFAULT_AUDIO_SINK@"):
    """(volume 0-100, muted) of a sink, source or app."""
    out = run(["wpctl", "get-volume", target])
    m = re.search(r"Volume: ([\d.]+)", out)
    return (min(float(m.group(1)) * 100, 100.0) if m else 50.0), "MUTED" in out


# Do Not Disturb and how many notifications are waiting. The Control Center
# writes it; the menu bar's bell and Settings read it.
NOTIFICATIONS = STATE / "notifications.json"


def notification_state():
    try:
        return {"count": 0, "dnd": False, **json.loads(NOTIFICATIONS.read_text())}
    except (OSError, json.JSONDecodeError):
        return {"count": 0, "dnd": False}


# Which parts of the desktop each group of settings touches, so a change
# only restarts what it has to. "system" means it needs ./apply.sh.
PARTS_FOR = {
    "display": ["hyprland"],
    "input": ["hyprland"],
    "windows": ["hyprland"],
    "motion": ["hyprland"],
    "appearance.wallpaper": ["wallpaper"],
    "appearance": ["hyprland", "bar", "dock", "notifications", "icons"],
    "topBar": ["bar"],
    "dock": ["dock"],
    "desktopIcons": ["icons"],
    "controlCenter": ["notifications", "bar"],
    "lock": ["idle"],
    "battery": ["system"],
    "launchpad": [],
}


def parts_for(dotted):
    best = ""
    for prefix in PARTS_FOR:
        if (dotted == prefix or dotted.startswith(prefix + ".")) and len(prefix) > len(best):
            best = prefix
    return PARTS_FOR.get(best, ["hyprland", "bar", "dock", "notifications", "wallpaper", "idle", "icons"])


def wallpapers():
    """Every wallpaper on the system and in ~/Pictures/Wallpapers, by name."""
    found = {}
    for d in WALLPAPER_DIRS:
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.suffix.lower() in IMAGE_SUFFIXES and p.is_file():
                name = p.stem
                for prefix in ("nix-wallpaper-", "nixos-wallpaper-"):
                    if name.startswith(prefix):
                        name = name[len(prefix):]
                found.setdefault(name, p)
    return found


def wallpaper_path(settings):
    choice = settings["appearance"]["wallpaper"]
    p = Path(os.path.expanduser(choice))
    if p.is_absolute() and p.is_file():
        return p
    found = wallpapers()
    if choice in found:
        return found[choice]
    return next(iter(found.values()), None)
