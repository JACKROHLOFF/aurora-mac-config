"""aurora-desktop: run the desktop's parts from settings.json.

    aurora-desktop session          start everything (Hyprland runs this at login)
    aurora-desktop refresh [PART…]  rewrite configs and restart parts (all if none given)
    aurora-desktop set KEY VALUE    change a setting and apply it, e.g. set dock.enabled false
    aurora-desktop reset SECTION   restore a settings section to its defaults
    aurora-desktop get [KEY]        show a setting (or all of them)
    aurora-desktop display-report   what the built-in screen is doing (mode, adaptive refresh, HDR)
    aurora-desktop display-check    each screen's scale, and which apps are drawn sharp (Wayland)
    aurora-desktop doctor [--json]  read-only system, desktop and hardware health check
    aurora-desktop retina [ID]      open ChatGPT / Codex on Wayland, so it's sharp
    aurora-desktop generate         only rewrite the config files
    aurora-desktop start|stop PART  start or stop one part
    aurora-desktop panel            open or close the Control Center
    aurora-desktop window close|minimize|zoom|float|focus [ADDRESS]
                                    the red, yellow and green window buttons
    aurora-desktop app new-window|settings|hide|hide-others|show-all|quit|force-quit [ADDRESS]
                                    the app menu under the app's name in the menu bar
    aurora-desktop status wifi|bluetooth|dnd|notifications
    aurora-desktop switch wifi|bluetooth|dnd [on|off]
    aurora-desktop lock             lock the screen
    aurora-desktop power sleep|restart|shutdown|logout

Parts: hyprland, bar, dock, notifications, wallpaper, idle, icons, launchpad.
"""

import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import core, generate

PIDS = core.STATE / "pids"
PARTS = ["idle", "wallpaper", "bar", "dock", "notifications", "icons", "launchpad"]
# Old copies of a part started some other way (before aurora-desktop).
STRAYS = {
    "bar": r"(^|/)\.?waybar(-wrapped)?( |$)",
    "dock": r"(^|/)\.?nwg-dock-hyprland(-wrapped)?( |$)",
    # The Control Center is the notification service when it's turned on.
    "notifications": r"(^|/)(\.?swaync(-wrapped)?|mako|\.aurora-controlcenter-wrapped)( |$)",
    "wallpaper": r"(^|/)\.?hyprpaper(-wrapped)?( |$)",
    "idle": r"(^|/)\.?swayidle(-wrapped)?( |$)",
    "icons": r"/\.aurora-icons-wrapped( |$)",
}


def _command(part, s):
    st = core.STATE
    if part == "launchpad":
        return ["aurora-launchpad", "--gapplication-service"]
    if part == "bar":
        return ["waybar", "--config", str(st / "waybar/config.json"), "--style", str(st / "waybar/style.css")]
    if part == "wallpaper":
        return ["hyprpaper", "--config", str(st / "hyprpaper.conf")]
    if part == "dock":
        return ["nwg-dock-hyprland", *generate.dock_args(s, core.theme(s))] if s["dock"]["enabled"] else None
    if part == "notifications":
        if s["controlCenter"]["enabled"]:
            # Shows notifications and keeps the list; also waits in the
            # background so Control Center and the menu-bar menus open instantly.
            return ["aurora-controlcenter", "--gapplication-service"]
        return ["mako", "--config", str(st / "mako.conf")]
    if part == "icons":
        return ["aurora-icons"] if s["desktopIcons"]["enabled"] else None
    if part == "idle":
        lk = s["lock"]
        if not lk["enabled"]:
            return None
        lock = "/run/current-system/sw/bin/aurora-desktop lock"
        cmd = ["swayidle", "-w", "timeout", str(int(lk["afterMinutes"]) * 60), lock]
        if lk["beforeSleep"]:
            cmd += ["before-sleep", lock]
        return cmd
    raise SystemExit(f"Unknown part: {part}")


def _unit(part):
    if part not in PARTS:
        raise SystemExit(f"Unknown desktop component: {part}")
    return f"poppyos-{part}.service"


def run_part(part):
    _unit(part)
    command = _command(part, core.load())
    if not command:
        raise SystemExit(77)
    env = core.clean_env()
    env["PATH"] = "/run/wrappers/bin:/run/current-system/sw/bin:" + env.get("PATH", "")
    os.execve("/run/current-system/sw/bin/" + command[0], command, env)


def _migrate(part):
    # Retire only the previous launcher's recorded process. PIDs can be
    # recycled, so check the owner and executable before signalling it.
    pidfile = PIDS / part
    if not pidfile.exists() or part not in STRAYS:
        return
    try:
        pid = int(pidfile.read_text())
        proc = Path("/proc") / str(pid)
        if pid > 1 and proc.stat().st_uid == os.getuid():
            args = (proc / "cmdline").read_bytes().split(b"\0")
            if any(re.search(STRAYS[part], os.fsdecode(arg)) for arg in args[:2]):
                os.kill(pid, signal.SIGTERM)
                for _ in range(20):
                    if not proc.exists():
                        break
                    time.sleep(0.05)
    except (ValueError, ProcessLookupError, FileNotFoundError):
        pass
    pidfile.unlink(missing_ok=True)


def _manage(parts, settings, action):
    if not parts:
        return
    enabled, disabled = [], []
    for part in parts:
        unit = _unit(part)
        _migrate(part)
        if action == "stop" or not _command(part, settings):
            disabled.append(unit)
        else:
            enabled.append(unit)
    if disabled:
        subprocess.run(["systemctl", "--user", "stop", *disabled], check=True)
    if enabled:
        subprocess.run(["systemctl", "--user", action, *enabled], check=True)


def refresh(parts=None):
    parts = parts or ["hyprland", *PARTS]
    s = generate.generate(parts + (["gtk"] if "hyprland" in parts else []))
    if "hyprland" in parts and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        subprocess.run(["hyprctl", "reload"], check=True, stdout=subprocess.DEVNULL)
    if "notifications" in parts or "bar" in parts:
        subprocess.run(["pkill", "-u", str(os.getuid()), "-f", r"/\.aurora-volume-wrapped( |$)"], check=False)
    _manage([part for part in parts if part in PARTS], s, "restart")
    if "system" in parts:
        from . import battery
        error = battery.apply_limit(s["battery"]["chargeLimitPercent"], persist=False)
        if error:
            raise SystemExit(error)


def session():
    settings = generate.generate()
    subprocess.run(["systemctl", "--user", "import-environment", "WAYLAND_DISPLAY",
                    "HYPRLAND_INSTANCE_SIGNATURE", "XDG_CURRENT_DESKTOP"], check=True)
    _manage(PARTS, settings, "restart")


LOCK_TIMEOUT_S = 4.0
LOCK_READY_MARKER = "onLockLocked called"


def _run_swaylock_fallback(s, deadline):
    """Start swaylock -f and verify it is alive before returning."""
    try:
        res = subprocess.run(
            ["swaylock", "-f", "-c", core.theme(s)["colors"]["base"]],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=max(0.01, deadline - time.monotonic()),
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"aurora-desktop lock: swaylock fallback failed: {e}", file=sys.stderr)
        return False
    if res.returncode != 0:
        err = (res.stderr or "").strip()
        print(f"aurora-desktop lock: swaylock exited {res.returncode}" + (f": {err}" if err else ""), file=sys.stderr)
        return False
    return core.session_locked() is True


def lock(timeout=LOCK_TIMEOUT_S):
    """Lock the screen, and return once the compositor confirms lock acquisition.

    Serializes duplicate requests via a file lock, waits for hyprlock's
    compositor-confirmed `onLockLocked called` log entry (writing directly to
    lock.log so hyprlock never hits SIGPIPE after we exit), and falls back to
    swaylock if hyprlock is unavailable or exits before acquiring the lock.
    """
    core.STATE.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    core.STATE.chmod(0o700)
    with (core.STATE / "lock.lock").open("a") as guard:
        while True:
            try:
                fcntl.flock(guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise SystemExit("Lock request timed out.")
                time.sleep(0.025)

        for name in ("hyprlock", "swaylock"):
            if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", name],
                              stdout=subprocess.DEVNULL).returncode == 0:
                # Another invocation may have timed out while the locker is
                # still starting. Never treat its mere existence as readiness.
                while time.monotonic() < deadline:
                    if core.session_locked() is True:
                        return
                    time.sleep(0.05)
                raise SystemExit("Existing locker has no confirmed session lock.")
        s = core.load()
        try:
            generate.lock_screen(s, core.theme(s))
            log_path = core.STATE / "lock.log"
            with log_path.open("w") as log:
                proc = subprocess.Popen(
                    ["hyprlock", "--config", str(core.STATE / "hyprlock.conf")],
                    stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True,
                    env=core.clean_env(),
                )
        except OSError:
            if _run_swaylock_fallback(s, deadline):
                return
            raise SystemExit("No locker could acquire the session.")
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                if _run_swaylock_fallback(s, deadline):
                    return
                raise SystemExit("Both lockers failed to acquire the session.")
            try:
                if LOCK_READY_MARKER in log_path.read_text(errors="replace") and core.session_locked() is True:
                    return
            except OSError:
                pass
            time.sleep(0.025)
        raise SystemExit("Hyprlock did not confirm a lock before the deadline.")


def _parse(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value  # plain text, e.g. a wallpaper name


def power(action):
    if action == "sleep":
        lock()
        if core.session_locked() is not True:
            raise SystemExit("Sleep cancelled because the session lock could not be confirmed.")
        subprocess.run(["systemctl", "suspend"], check=True)
        return
    labels = {"restart": ("Restart now?", "Restart", ["systemctl", "reboot"]),
              "shutdown": ("Shut down now?", "Shut Down", ["systemctl", "poweroff"]),
              "logout": ("Log out now?", "Log Out", ["hyprctl", "dispatch", "hl.dsp.exit()"])}
    if action not in labels:
        raise SystemExit("Usage: aurora-desktop power sleep|restart|shutdown|logout")
    ask, yes, run = labels[action]
    # The  menu is still closing as this opens, which takes the keyboard from
    # it for a moment: fuzzel would otherwise quit at once, answering nothing.
    pick = subprocess.run(
        ["fuzzel", "--config", str(core.STATE / "fuzzel.ini"), "--dmenu", "--lines", "2", "--width", "18",
         "--no-exit-on-keyboard-focus-loss", "--prompt", ask + "  "],
        input=f"{yes}\nCancel\n", capture_output=True, text=True).stdout.strip()
    if pick == yes:
        os.execvp(run[0], run)


def _out(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _status(what):
    """Whether Wi-Fi, Bluetooth or Do Not Disturb is on (for the Control Center)."""
    if what == "wifi":
        return _out(["nmcli", "radio", "wifi"]).strip() == "enabled"
    if what == "bluetooth":
        return "Powered: yes" in _out(["bluetoothctl", "show"])
    if what == "dnd":
        if core.load()["controlCenter"]["enabled"]:
            return core.notification_state()["dnd"]
        return "do-not-disturb" in _out(["makoctl", "mode"]).split()
    raise SystemExit("Usage: aurora-desktop status|switch wifi|bluetooth|dnd")


def _bell():
    """The menu bar's bell, as waybar wants it: shown while notifications
    wait or Do Not Disturb is on."""
    n = core.notification_state()
    icon = generate.ICON
    if n["dnd"]:
        text, cls = icon["bellOff"], "dnd"
    elif n["count"]:
        text, cls = icon["bellRing"], "notification"
    else:
        text, cls = "", "none"
    return json.dumps({"text": text, "class": cls})


# --- window buttons ----------------------------------------------------------------
#
# Red, yellow and green, in our title bars, our apps' own, and the green
# (maximize) button of any app, all come here so they behave the same way:
#   close     closes the window.
#   minimize  hides it in the Dock (the special "minimized" desktop); clicking
#             it in the Dock brings it back (hyprland.lua calls `restore`).
#   zoom      overlapping windows: the window grows to fill the space between
#             the menu bar and the Dock, and stays an ordinary window (rounded,
#             with its title bar, and you can still drag it). Zoom again to
#             put it back where it was. Like macOS, not full screen.
#             tiled windows: it moves to a desktop of its own, so its
#             neighbours aren't hidden behind it. Zoom again to go back.
#   float     overlapping windows only: makes a window that ended up tiled
#             float again, centred at the usual size.

ZOOMED = core.STATE / "zoomed.json"


def _dispatch(*lua):
    """Run Hyprland dispatchers, in order, in one go."""
    code = "; ".join(f"hl.dispatch({d})" for d in lua)
    subprocess.run(["hyprctl", "eval", code], check=False, stdout=subprocess.DEVNULL)


def _window(address=None):
    clients = core.hyprctl_json("clients") or []
    if address:
        return next((c for c in clients if c["address"] == address), None)
    active = core.hyprctl_json("activewindow") or {}
    return active if active.get("address") else None


def _zoomed():
    try:
        return json.loads(ZOOMED.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _screen(w):
    """The monitor a window is on, in logical pixels: (x, y, width, height, reserved)."""
    monitors = core.hyprctl_json("monitors") or []
    m = next((m for m in monitors if m["id"] == w.get("monitor")), monitors[0] if monitors else None)
    if not m:
        return 0, 0, 1728, 1117, [0, 0, 0, 0]
    w_px, h_px = (m["height"], m["width"]) if m.get("transform", 0) % 2 else (m["width"], m["height"])
    return m["x"], m["y"], round(w_px / m["scale"]), round(h_px / m["scale"]), m["reserved"]


def _title_bar(w):
    """Height of the title bar Hyprland draws above the window (0 if none)."""
    s = core.load()
    if not s["windows"]["titleBars"] or re.match(core.OWN_TITLE_BAR, w.get("class") or ""):
        return 0
    return core.theme()["control"]


def _place(a, box):
    x, y, width, height = box
    # Resizing keeps the centre, so size first, then position.
    _dispatch(f"hl.dsp.window.float({{ action = 'enable', window = '{a}' }})",
              f"hl.dsp.window.resize({{ x = {width}, y = {height}, window = '{a}' }})",
              f"hl.dsp.window.move({{ x = {x}, y = {y}, window = '{a}' }})")


def _usable(w):
    """The space between the menu bar and the Dock, with the usual gap at every side."""
    mx, my, mw, mh, (left, top, right, bottom) = _screen(w)
    s, t = core.load(), core.theme()
    edge = generate._gaps(s, t)[1] + t["outline"]["width"]  # the gap, plus the outline
    bar = _title_bar(w)
    return [mx + left + edge, my + top + edge + bar,
            mw - left - right - 2 * edge, mh - top - bottom - 2 * edge - bar]


def _usual(w):
    """Where a new window opens: 70% x 75% of the screen (the same size as
    the `overlapping-window-size` rule in hyprland.lua), centred in the
    usable space."""
    x, y, width, height = _usable(w)
    _, _, mw, mh, _ = _screen(w)
    nw, nh = min(round(mw * 0.7), width), min(round(mh * 0.75), height)
    return [x + (width - nw) // 2, y + (height - nh) // 2, nw, nh]


def _zoom_floating(w, a, zoomed):
    if w.get("fullscreen"):
        # The app asked Hyprland to maximize it (its own green button, or
        # Chrome reopening "maximized"). Undo that; we zoom our own way.
        _dispatch(f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'unset', window = '{a}' }})")
        w = _window(w["address"]) or w
    here = [*w["at"], *w["size"]]
    full = _usable(w)
    entry = zoomed.get(w["address"])
    near = lambda p, q: all(abs(i - j) <= 2 for i, j in zip(p, q))
    if isinstance(entry, dict) and w["floating"] and near(here, entry.get("box", [])):
        zoomed.pop(w["address"])
        _place(a, entry.get("before") or _usual(w))
    else:
        before = here if w["floating"] and not near(here, full) else None
        zoomed[w["address"]] = {"box": full, "before": before}
        _place(a, full)


def _zoom_tiled(w, a, zoomed):
    if w["address"] in zoomed:
        # Back to the desktop it came from, beside its neighbours.
        back = zoomed.pop(w["address"])
        _dispatch(f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'unset', window = '{a}' }})",
                  f"hl.dsp.window.move({{ workspace = {back}, window = '{a}' }})")
    else:
        used = {ws["id"] for ws in core.hyprctl_json("workspaces") or [] if ws["id"] > 0}
        free = next(i for i in range(1, 100) if i not in used)
        zoomed[w["address"]] = w["workspace"]["id"]
        _dispatch(f"hl.dsp.window.move({{ workspace = {free}, window = '{a}' }})",
                  f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'set', window = '{a}' }})")


def window(action, address=None):
    w = _window(address)
    if not w:
        return
    a = f"address:{w['address']}"
    overlapping = core.load()["windows"]["style"] != "tiled"
    if action == "close":
        _dispatch(f"hl.dsp.window.close({{ window = '{a}' }})")
    elif action == "minimize":
        _dispatch(f"hl.dsp.window.move({{ workspace = 'special:minimized', window = '{a}', follow = false }})")
    elif action == "restore":
        here = (core.hyprctl_json("activeworkspace") or {}).get("id", 1)
        _dispatch(f"hl.dsp.window.move({{ workspace = {here}, window = '{a}' }})")
        for m in core.hyprctl_json("monitors") or []:
            if m.get("specialWorkspace", {}).get("name") == "special:minimized":
                _dispatch("hl.dsp.workspace.toggle_special('minimized')")
        _dispatch(f"hl.dsp.focus({{ window = '{a}' }})")
    elif action == "focus":
        # Bring a window forward (from the app menu's window list), even one
        # hidden in the Dock.
        if (w.get("workspace") or {}).get("name") == "special:minimized":
            window("restore", w["address"])
        _dispatch(f"hl.dsp.focus({{ window = '{a}' }})", "hl.dsp.window.bring_to_top()")
    elif action == "float":
        if overlapping and not w["floating"] and not w.get("fullscreen"):
            _place(a, _usual(w))
    elif action == "zoom":
        zoomed = _zoomed()
        if overlapping:
            _zoom_floating(w, a, zoomed)
        else:
            _zoom_tiled(w, a, zoomed)
        live = {c["address"] for c in core.hyprctl_json("clients") or []}
        ZOOMED.parent.mkdir(parents=True, exist_ok=True)
        tmp = ZOOMED.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({k: v for k, v in zoomed.items() if k in live}))
        tmp.replace(ZOOMED)
    else:
        raise SystemExit("Usage: aurora-desktop window close|minimize|zoom|float|focus [ADDRESS]")


# --- the app menu ----------------------------------------------------------------
#
# The menu under the app's name in the menu bar (aurora-controlcenter
# --app-menu) does what macOS's app menu does, through these:
#   new-window   ⌘N in the app (a terminal opens a new one itself)
#   settings     the app's own settings (⌘, in most apps)
#   hide         sends all its windows to the Dock, like ⌘H
#   hide-others  hides every other app's windows on this desktop, like ⌥⌘H
#   show-all     brings every hidden window back to this desktop
#   quit         closes all its windows at once, like ⌘Q
#   force-quit   stops it straight away, for an app that stopped answering

# Apps whose settings open some other way than ⌘, (Ctrl + comma).
APP_SETTINGS = {
    "google-chrome": ["google-chrome-stable", "chrome://settings"],
    "foot": ["gnome-text-editor", str(core.HOME / ".config" / "foot" / "foot.ini")],
}
NEW_WINDOW = {
    "foot": ["foot"],
    "google-chrome": ["google-chrome-stable", "--new-window"],
    "org.gnome.Nautilus": ["nautilus", "--new-window"],
}


def _visible(c):
    return c.get("mapped", True) and not (c.get("workspace") or {}).get("name", "").startswith("special:")


def _send(a, mods, key):
    """Press a shortcut in one window: bring it forward first, then send it."""
    _dispatch(f"hl.dsp.focus({{ window = '{a}' }})",
              f"hl.dsp.send_shortcut({{ mods = '{mods}', key = '{key}', window = '{a}' }})")


def app(action, address=None):
    w = _window(address)
    if not w:
        return
    cls, a = w.get("class") or "", f"address:{w['address']}"
    clients = core.hyprctl_json("clients") or []
    mine = [c for c in clients if c.get("class") == cls and c.get("mapped", True)]
    hide = lambda c: f"hl.dsp.window.move({{ workspace = 'special:minimized', window = 'address:{c['address']}', follow = false }})"
    if action in ("new-window", "settings"):
        time.sleep(0.15)  # let the menu close, so the shortcut reaches the app
    if action == "new-window":
        if cls in NEW_WINDOW:
            core.spawn(NEW_WINDOW[cls])
        else:
            _send(a, "CTRL", "n")
    elif action == "settings":
        if cls in APP_SETTINGS:
            path = Path(APP_SETTINGS[cls][-1])
            if path.is_absolute() and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# foot (Terminal) settings: https://codeberg.org/dnkl/foot\n")
            core.spawn(APP_SETTINGS[cls])
        elif re.match(core.OWN_TITLE_BAR, cls):
            core.spawn(["aurora-settings"])
        else:
            _send(a, "CTRL", "comma")
    elif action == "hide":
        if mine:
            _dispatch(*(hide(c) for c in mine if _visible(c)))
    elif action == "hide-others":
        ws = (w.get("workspace") or {}).get("id")
        others = [c for c in clients if c.get("class") != cls and _visible(c)
                  and (c.get("workspace") or {}).get("id") == ws]
        if others:
            _dispatch(*(hide(c) for c in others))
    elif action == "show-all":
        here = (core.hyprctl_json("activeworkspace") or {}).get("id", 1)
        hidden = [c for c in clients if (c.get("workspace") or {}).get("name") == "special:minimized"]
        if hidden:
            _dispatch(*(f"hl.dsp.window.move({{ workspace = {here}, window = 'address:{c['address']}', follow = false }})"
                        for c in hidden))
    elif action == "quit":
        _dispatch(*(f"hl.dsp.window.close({{ window = 'address:{c['address']}' }})" for c in mine))
    elif action == "force-quit":
        for pid in {c.get("pid") for c in mine if c.get("pid", 0) > 0}:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    else:
        raise SystemExit("Usage: aurora-desktop app new-window|settings|hide|hide-others|show-all|quit|force-quit [ADDRESS]")


def _switch(what, on):
    if what == "wifi":
        subprocess.run(["nmcli", "radio", "wifi", "on" if on else "off"], check=False)
    elif what == "bluetooth":
        subprocess.run(["bluetoothctl", "power", "on" if on else "off"], check=False, stdout=subprocess.DEVNULL)
    elif what == "dnd":
        if core.load()["controlCenter"]["enabled"]:
            subprocess.run(["aurora-controlcenter", "--dnd", "on" if on else "off"], check=False)
        else:
            subprocess.run(["makoctl", "mode", "-a" if on else "-r", "do-not-disturb"], check=False,
                           stdout=subprocess.DEVNULL)
    else:
        _status(what)  # prints usage


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    cmd, args = argv[0], argv[1:]
    quiet = "--quiet" in args
    args = [a for a in args if a != "--quiet"]

    if cmd == "display-report":
        print(core.display_report(core.hyprctl_json("monitors all")))
    elif cmd == "watch-display" and len(args) == 1:
        from . import display_preview
        display_preview.watch(args[0])
    elif cmd == "display-check":
        from . import retina
        retina.report()
    elif cmd == "doctor":
        from . import doctor
        doctor.run(args)
    elif cmd == "retina":
        from . import retina
        retina.launch(args)
    elif cmd == "generate":
        generate.generate(args or None)
    elif cmd == "session":
        session()
    elif cmd == "refresh":
        refresh(args or None)
        if not quiet:
            print("Desktop refreshed.")
    elif cmd == "run-part" and len(args) == 1:
        run_part(args[0])
    elif cmd in ("start", "stop"):
        if cmd == "start" and args:
            generate.generate(args)
        _manage(args, core.load(), cmd)
    elif cmd == "set":
        if len(args) != 2:
            raise SystemExit("Usage: aurora-desktop set KEY VALUE   (e.g. set dock.enabled false)")
        key, value = args[0], _parse(args[1])
        try:
            current = core.get(core.load(), key)
        except (KeyError, TypeError):
            raise SystemExit(f"There's no setting called {key}. `aurora-desktop get` lists them all.")
        numbers = (int, float)
        same_kind = (current is None or value is None or type(current) is type(value)
                     or (isinstance(current, numbers) and isinstance(value, numbers)
                         and not isinstance(value, bool) and not isinstance(current, bool)))
        if not same_kind:
            raise SystemExit(f"{key} should be like {json.dumps(current)}, not {json.dumps(value)}.")
        if key == "battery.chargeLimitPercent":
            from . import battery
            error = battery.apply_limit(value)
            if error:
                raise SystemExit(error)
            print(f"{key} = {json.dumps(value)}")
            return
        if key == "battery":
            raise SystemExit("Use battery.chargeLimitPercent.")
        try:
            core.set_value(key, value)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"Could not save {key}: {exc}")
        refresh(core.parts_for(key))
        print(f"{key} = {json.dumps(value)}")
    elif cmd == "reset":
        if len(args) != 1 or args[0] not in core.defaults()["settings"]:
            raise SystemExit("Usage: aurora-desktop reset SECTION")
        if args[0] == "battery":
            from . import battery
            error = battery.apply_limit(None, reset=True)
            if error:
                raise SystemExit(error)
            return
        core.reset_section(args[0])
        refresh(core.parts_for(args[0]))
    elif cmd == "get":
        s = core.load()
        print(json.dumps(core.get(s, args[0]) if args else s, indent=2))
    elif cmd == "panel":
        if core.load()["controlCenter"]["enabled"]:
            subprocess.Popen(["aurora-controlcenter"], start_new_session=True)
        else:
            subprocess.Popen(["aurora-settings"], start_new_session=True)
    elif cmd == "window":
        window(args[0] if args else "", args[1] if len(args) > 1 else None)
    elif cmd == "app":
        app(args[0] if args else "", args[1] if len(args) > 1 else None)
    elif cmd == "status":
        if args[:1] == ["notifications"]:
            print(_bell())
        else:
            print("true" if _status(args[0] if args else "") else "false")
    elif cmd == "switch":
        what = args[0] if args else ""
        on = args[1] == "on" if len(args) > 1 else not _status(what)
        _switch(what, on)
    elif cmd == "settings":
        subprocess.Popen(["aurora-settings", *args], start_new_session=True)
    elif cmd == "lock":
        lock()
    elif cmd == "power":
        power(args[0] if args else "")
    else:
        raise SystemExit(f"Unknown command: {cmd}\n\n{__doc__.strip()}")


if __name__ == "__main__":
    main()
