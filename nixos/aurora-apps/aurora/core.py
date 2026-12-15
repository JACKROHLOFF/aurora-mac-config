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
import socket
import subprocess
from pathlib import Path

from . import motion

# Our apps' wrapper preloads gtk4-layer-shell for Aurora's popups. Nothing we
# start (the Dock, apps from the App Library) should inherit it: the Dock
# turns into a normal window if it does.
os.environ.pop("LD_PRELOAD", None)

HOME = Path.home()
STATE = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local" / "state")) / "aurora"


def _find_repo():
    if env := os.environ.get("AURORA_MAC_CONFIG_DIR"):
        return Path(env)
    hint = STATE / "repo-path"
    try:
        if hint.is_file():
            p = Path(hint.read_text().strip())
            if (p / "nixos" / "settings.json").is_file():
                return p
    except OSError:
        pass
    for candidate in (HOME / "mac_linux" / "aurora-mac-config", HOME / "aurora-mac-config"):
        if (candidate / "nixos" / "settings.json").is_file():
            return candidate
    return HOME / "aurora-mac-config"


REPO = _find_repo()
SETTINGS_PATH = Path(os.environ.get("AURORA_SETTINGS", REPO / "nixos" / "settings.json"))
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or STATE)
CC_SOCKET = RUNTIME / "aurora-cc.sock"
DEFAULTS_PATH = Path(__file__).with_name("defaults.json")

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

# Friendly display names for window classes, shared by the menu bar, App Menu,
# Force Quit window, App Switcher and Hold-⌘Q HUD.
FRIENDLY_APP_NAMES = {
    "google-chrome": "Chrome",
    "google-chrome-stable": "Chrome",
    "com.google.chrome": "Chrome",
    "chromium": "Chromium",
    "chromium-browser": "Chromium",
    "firefox": "Firefox",
    "org.gnome.nautilus": "Files",
    "nautilus": "Files",
    "foot": "Terminal",
    "footclient": "Terminal",
    "org.gnome.loupe": "Preview",
    "loupe": "Preview",
    "io.github.celluloid_player.celluloid": "Videos",
    "celluloid": "Videos",
    "org.gnome.texteditor": "Text Editor",
    "gnome-text-editor": "Text Editor",
    "com.anthropic.claude": "Claude",
    "claude": "Claude",
    "claude-desktop": "Claude",
    "dev.aurora.settings": "Settings",
    "dev.aurora.launchpad": "App Library",
    "dev.aurora.controlcenter": "Control Center",
    "hyprpolkitagent": "Security",
    "xdg-desktop-portal-gtk": "File Dialog",
    "aurora-apply": "System Update",
}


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
    for name in ("fast", "normal"):
        ms = int(t["motion"][name].removesuffix("ms"))
        t["motion"][name] = f"{motion.duration(settings, ms)}ms"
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
    t["outline"] = {
        "width": max(1, min(3, int(own.get("outlineWidth") or 1))),
        "gradient": c["outlineEnd"] != c["outline"],
        "turning": bool(own.get("outlineTurning")),
    }
    if not settings["appearance"]["roundedCorners"]:
        t["radius"] = 0
        t["radiusSmall"] = 4
    return t


def gtk_colors(t):
    """GTK CSS colour names (@accent, @base...) for every stylesheet."""
    return "".join(f"@define-color {k} #{v};\n" for k, v in t["colors"].items())


def px(t, name):
    """A size from the theme's layout scale: "md" -> 12, "edge" -> 8."""
    return t["space"][name] if name in t["space"] else t[name]


def friendly_app_name(cls, title=""):
    """Clean, Mac-style human name for any window class."""
    raw = (cls or "").strip()
    if not raw:
        return "Desktop"
    low = raw.lower()
    if low in FRIENDLY_APP_NAMES:
        return FRIENDLY_APP_NAMES[low]
    # Try desktop entry metadata if Gio is handy or look up common patterns.
    try:
        from gi.repository import Gio
        for candidate in (f"{raw}.desktop", f"{low}.desktop"):
            info = Gio.DesktopAppInfo.new(candidate)
            if info and info.get_display_name():
                return info.get_display_name()
    except Exception:
        pass
    # Strip reverse-DNS prefixes like org.gnome.Something -> Something.
    tail = raw.rsplit(".", 1)[-1]
    tail = re.sub(r"[-_]+", " ", tail).strip()
    if tail and tail.islower():
        tail = tail.title()
    return tail or (title.strip()[:24] if title else "Application")


# --- talking to system services & Hyprland ---------------------------------------
# Use socket IPC to avoid launching hyprctl for every window operation.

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


def _hypr_socket_path():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig:
        return None
    for base in (os.environ.get("XDG_RUNTIME_DIR"), "/tmp"):
        if base:
            p = Path(base) / "hypr" / sig / ".socket.sock"
            if p.exists():
                return p
    return None


def hypr_request(payload, timeout=1.5):
    """Send a raw request directly to Hyprland's UNIX socket."""
    sock_path = _hypr_socket_path()
    if not sock_path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(sock_path))
            s.sendall(payload.encode("utf-8"))
            chunks = []
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            return b"".join(chunks).decode("utf-8", errors="replace")
    except OSError:
        return None


def hyprctl_json(what):
    """Read Hyprland state as JSON via direct socket, falling back to hyprctl."""
    raw = hypr_request(f"j/{what}")
    if raw:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
    try:
        return json.loads(run(["hyprctl", *what.split(), "-j"]) or "null")
    except json.JSONDecodeError:
        return None


def hypr_eval(code):
    """Execute Hyprland 0.57 Lua code via socket, falling back to hyprctl eval."""
    if _hypr_socket_path():
        # Never replay a toggle after a timeout. It may already have run.
        return (hypr_request(f"/eval {code}") or "").strip() == "ok"
    result = ok(["hyprctl", "eval", code], timeout=4)
    return result.returncode == 0 and result.stdout.strip() == "ok"


def _parse_xy(raw):
    parts = (raw or "").replace(",", " ").split()
    if len(parts) >= 2:
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            pass
    return None


def logical_size(monitor):
    """The output's width and height in desktop coordinates, after rotation."""
    w, h = monitor["width"], monitor["height"]
    if monitor.get("transform", 0) % 2:
        w, h = h, w
    return round(w / monitor["scale"]), round(h / monitor["scale"])


def panel_mode(monitors):
    """Report the actual mode, which can differ from the panel's capabilities."""
    m = next((m for m in monitors if m["name"] == "eDP-1" and not m.get("disabled")), None)
    if not m or not m.get("scale"):
        return "Built-in display mode unavailable"
    width, height = logical_size(m)
    rate = m.get("refreshRate", 0)
    hz = f" at {rate:.2f}".rstrip("0").rstrip(".") + " Hz" if rate else ""
    return (f'{m["width"]} × {m["height"]}{hz} · {m["scale"]:g}× scale · '
            f'{width} × {height} workspace')


def hypr_cursorpos():
    """Current pointer (x, y) in logical screen coordinates."""
    return _parse_xy(hypr_request("/cursorpos")) or _parse_xy(run(["hyprctl", "cursorpos"]))


def notify_cc(message, timeout=0.35):
    """Send an instant JSON message to the resident ControlCenter daemon.

    Returns True if delivered over the UNIX socket, False if the daemon isn't
    listening (so callers can fall back cleanly).
    """
    if not CC_SOCKET.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(CC_SOCKET))
            s.sendall((json.dumps(message) + "\n").encode("utf-8"))
        return True
    except OSError:
        return False


def force_kill_app(windows):
    """Only target windows that still belong to the process shown in the menu."""
    commands = []
    for w in windows:
        address, pid = w.get("address"), w.get("pid")
        if not re.fullmatch(r"0x[0-9a-fA-F]+", address or "") or type(pid) is not int or pid <= 1:
            continue
        if pid == os.getpid() or w.get("class") in ("dev.aurora.ControlCenter", "dev.aurora.Launchpad"):
            continue
        commands.append(
            f"do local w = hl.get_window('address:{address}'); "
            f"if w and w.mapped and w.pid == {pid} then "
            f"hl.dispatch(hl.dsp.window.kill({{ window = 'address:{address}' }})) end end"
        )
    return bool(commands) and hypr_eval("; ".join(commands))


def execute_power(action):
    """Request the confirmed action and report a refusal without bypassing inhibitors."""
    if action == "logout":
        if hypr_eval("hl.dispatch(hl.dsp.exit())"):
            return True
        sid = os.environ.get("XDG_SESSION_ID")
        result = ok(["loginctl", "terminate-session", sid]) if sid else None
    elif action in ("restart", "shutdown", "sleep"):
        method, verb = {
            "restart": ("Reboot", "reboot"), "shutdown": ("PowerOff", "poweroff"), "sleep": ("Suspend", "suspend"),
        }[action]
        result = ok([
            "busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager", method, "b", "true",
        ], timeout=35)
        if result.returncode != 0:
            result = ok(["systemctl", verb], timeout=35)
    else:
        return False
    if result and result.returncode == 0:
        return True
    detail = result.stderr.strip() if result else ""
    ok(["notify-send", "-u", "critical", "Aurora", detail or f"Could not complete {action}."])
    return False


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
    """Sinks or Sources from `wpctl status`: [(id, name, is_default)]."""
    audio = run(["wpctl", "status"]).split("Video")[0]
    m = re.search(rf"{kind}:\n(.*?)(?:\n\s*[│├└]─|\n\n)", audio, re.S)
    nodes = []
    if m:
        for line in m.group(1).splitlines():
            n = re.search(r"(\*)?\s+(\d+)\.\s+(.+?)\s+\[vol", line)
            if n:
                nodes.append((n.group(2), n.group(3).strip(), bool(n.group(1))))
    return nodes


def volume(target="@DEFAULT_AUDIO_SINK@"):
    """(volume 0-100, muted) of a sink, source or app."""
    out = run(["wpctl", "get-volume", target])
    m = re.search(r"Volume: ([\d.]+)", out)
    return (min(float(m.group(1)) * 100, 100.0) if m else 50.0), "MUTED" in out


def brightness():
    """Current screen brightness percentage (1-100)."""
    parts = run(["brightnessctl", "-m"]).strip().split(",")
    if len(parts) > 3:
        try:
            return float(parts[3].rstrip("%"))
        except ValueError:
            pass
    return 50.0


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
    "motion": ["hyprland", "bar", "dock"],
    "appearance.wallpaper": ["wallpaper"],
    "appearance": ["hyprland", "bar", "dock", "notifications"],
    "topBar": ["bar"],
    "dock": ["dock"],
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
    return PARTS_FOR.get(best, ["hyprland", "bar", "dock", "notifications", "wallpaper", "idle"])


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
