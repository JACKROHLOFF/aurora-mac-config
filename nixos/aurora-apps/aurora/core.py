"""Shared pieces: where settings live, reading and writing them, the theme.

Every choice lives in one file, ~/aurora-mac-config/nixos/settings.json. It
only needs the values that differ from defaults.json; anything missing falls
back to the default. The Settings app, the `aurora-desktop` command and AI
agents all edit that same file.
"""

import copy
import json
import os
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

WALLPAPER_DIRS = [
    Path("/run/current-system/sw/share/backgrounds/nixos"),
    Path("/run/current-system/sw/share/backgrounds"),
    HOME / "Pictures" / "Wallpapers",
]
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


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
    t["colors"]["accent"] = settings["appearance"]["accent"].lstrip("#")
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


# Which parts of the desktop each group of settings touches, so a change
# only restarts what it has to. "system" means it needs ./apply.sh.
PARTS_FOR = {
    "display": ["hyprland"],
    "input": ["hyprland"],
    "windows": ["hyprland"],
    "motion": ["hyprland"],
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
