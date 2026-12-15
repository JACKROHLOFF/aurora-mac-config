"""Sharp apps on the Retina screen.

Apps drawn through XWayland are drawn at 1x and stretched, so they look
soft. This opens ChatGPT / Codex natively on Wayland (from the App Library,
the Dock and `aurora-desktop retina`), and `aurora-desktop display-check`
reports each screen's scale and which apps still go through XWayland.
"""

import os
import re
from pathlib import Path

from . import core

TARGET_NAMES = {"chatgpt", "chatgpt desktop", "codex", "codex desktop", "openai codex"}
TARGET_IDS = {"chatgpt.desktop", "chatgpt-desktop.desktop", "com.openai.chatgpt.desktop",
              "codex.desktop", "codex-desktop.desktop", "com.openai.codex.desktop"}
FLAG = "--ozone-platform=wayland"


def is_target(app):
    name = (app.get_name() or "").casefold()
    ident = (app.get_id() or "").casefold()
    return name in TARGET_NAMES or ident in TARGET_IDS


def wayland_exec(command):
    """The desktop entry's Exec line with Chromium's Wayland switch.

    Field codes (%U) and quoted paths stay intact, and a command run through
    a shell is left alone.
    """
    if not command or re.search(r'(?:^|\s)(?:\S*/)?(?:ba|da|z|fi)?sh\s+-', command):
        return command
    if any(ch in command for ch in ('"', "'")) and re.search(r'\b(?:bash|sh|zsh)\b', command):
        return command
    if re.search(r'(?:^|\s)--ozone-platform(?:-hint)?(?:\s|$)', command):
        return command  # the two-word form: too ambiguous to rewrite
    # A numeric scale override would pin the app at 1x; the screen decides.
    command = re.sub(r'\s+--force-device-scale-factor=[0-9.]+(?=\s|$)', '', command)
    command = re.sub(r'\s+--ozone-platform(?:-hint)?=[\w-]+(?=\s|$)', '', command)
    # The switch goes before any URL or file field and the end-of-options marker.
    split = re.search(r'\s+(?=(?:%[fFuUick]|@@u?|--)(?:\s|$))', command)
    pos = split.start() if split else len(command)
    return command[:pos].rstrip() + " " + FLAG + command[pos:]


def native_entry(app):
    """An in-memory copy of the app's entry that opens it on Wayland, or the
    app itself when it isn't one of ours to change."""
    if not os.getenv("WAYLAND_DISPLAY") or not is_target(app):
        return app
    from gi.repository import Gio, GLib

    if not isinstance(app, Gio.DesktopAppInfo) or not app.get_filename():
        return app
    group = "Desktop Entry"
    try:
        if app.get_boolean("Terminal"):
            return app
        key = GLib.KeyFile.new()
        key.load_from_file(app.get_filename(), GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        command = key.get_string(group, "Exec")
        new = wayland_exec(command)
        if new == command:
            return app
        key.set_string(group, "Exec", new)
        key.set_boolean(group, "DBusActivatable", False)
        return Gio.DesktopAppInfo.new_from_keyfile(key) or app
    except GLib.Error:
        return app


def launch(args):
    """aurora-desktop retina [ID]: open ChatGPT / Codex on Wayland."""
    from gi.repository import Gio, GLib

    apps = [a for a in Gio.AppInfo.get_all() if is_target(a) and (args or a.should_show())]
    if args:
        apps = [a for a in apps if a.get_id() == args[0]]
    if len(apps) != 1:
        ids = ", ".join(sorted(a.get_id() for a in apps))
        raise SystemExit(f"Choose aurora-desktop retina ID from {ids}" if ids
                         else "No ChatGPT or Codex app is installed.")
    app = apps[0]
    entry = native_entry(app)
    if entry is app:
        print("Opening it as installed. Run aurora-desktop display-check once it's open.")
    try:
        entry.launch([], None)
    except GLib.Error as exc:
        raise SystemExit(exc.message) from exc


def report():
    """aurora-desktop display-check: each screen's scale, and each window's
    backend (Wayland is sharp; XWayland is stretched from 1x)."""
    monitors = core.hyprctl_json("monitors")
    clients = core.hyprctl_json("clients")
    if not monitors or clients is None:
        raise SystemExit("Run display-check inside the desktop session.")
    outputs = {m["id"]: m["name"] for m in monitors}
    for m in monitors:
        size = f"{m['width']}x{m['height']}"
        print(f"{m['name']}  {size}  {m['scale']:g}x  {m.get('refreshRate', 0):.1f} Hz")
        if m["name"].startswith("eDP") and (size != "3456x2234" or m["scale"] != 2):
            print("  The 16-inch panel is sharpest at its own 3456x2234 at 2x (Settings → Displays).")
    # Never prints window titles, web addresses or whole command lines.
    for c in clients:
        if not c.get("mapped", True):
            continue
        backend = {True: "XWayland", False: "Wayland"}.get(c.get("xwayland"), "unknown")
        flags = []
        try:
            argv = Path(f"/proc/{int(c['pid'])}/cmdline").read_bytes().split(b"\0")
            for arg in argv:
                if re.fullmatch(rb"--(?:ozone-platform(?:-hint)?|force-device-scale-factor)=[\w.-]+", arg):
                    flags.append(arg.decode("ascii"))
        except (KeyError, OSError, ValueError, TypeError):
            pass
        print(outputs.get(c.get("monitor"), "?"), backend, repr(c.get("class")), *flags)
