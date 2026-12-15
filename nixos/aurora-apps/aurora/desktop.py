"""aurora-desktop: run the desktop's parts from settings.json.

    aurora-desktop session          start everything (Hyprland runs this at login)
    aurora-desktop refresh [PART…]  rewrite configs and restart parts (all if none given)
    aurora-desktop set KEY VALUE    change a setting and apply it, e.g. set dock.enabled false
    aurora-desktop get [KEY]        show a setting (or all of them)
    aurora-desktop generate         only rewrite the config files
    aurora-desktop start|stop PART  start or stop one part
    aurora-desktop panel            open or close the Control Center
    aurora-desktop window close|minimize|zoom [ADDRESS]
                                    the red, yellow and green window buttons
    aurora-desktop status wifi|bluetooth|dnd|notifications
    aurora-desktop switch wifi|bluetooth|dnd [on|off]
    aurora-desktop lock             lock the screen
    aurora-desktop power restart|shutdown|logout

Parts: hyprland, bar, dock, notifications, wallpaper, idle.
"""

import json
import os
import signal
import subprocess
import sys
import time

from . import core, generate

PIDS = core.STATE / "pids"
PARTS = ["wallpaper", "bar", "dock", "notifications", "idle"]
# Old copies of a part started some other way (before aurora-desktop).
STRAYS = {
    "bar": r"(^|/)\.?waybar(-wrapped)?( |$)",
    "dock": r"(^|/)\.?nwg-dock-hyprland(-wrapped)?( |$)",
    # The Control Center is the notification service when it's turned on.
    "notifications": r"(^|/)(\.?swaync(-wrapped)?|mako|\.aurora-controlcenter-wrapped)( |$)",
    "wallpaper": r"(^|/)\.?hyprpaper(-wrapped)?( |$)",
    "idle": r"(^|/)\.?swayidle(-wrapped)?( |$)",
}


def _command(part, s):
    st = core.STATE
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
    if part == "idle":
        lk = s["lock"]
        if not lk["enabled"]:
            return None
        lock = f"swaylock -f -c {core.theme(s)['colors']['base']}"
        cmd = ["swayidle", "-w", "timeout", str(int(lk["afterMinutes"]) * 60), lock]
        if lk["beforeSleep"]:
            cmd += ["before-sleep", lock]
        return cmd
    raise SystemExit(f"Unknown part: {part}")


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop(part):
    pidfile = PIDS / part
    if pidfile.exists():
        try:
            pid = int(pidfile.read_text())
            if _alive(pid):
                os.kill(pid, signal.SIGTERM)
                for _ in range(20):
                    if not _alive(pid):
                        break
                    time.sleep(0.05)
        except (ValueError, OSError):
            pass
        pidfile.unlink(missing_ok=True)
    if part in STRAYS:
        subprocess.run(["pkill", "-f", STRAYS[part]], check=False)


def start(part, s=None):
    s = s or core.load()
    cmd = _command(part, s)
    if cmd is None:
        return  # turned off in settings
    PIDS.mkdir(parents=True, exist_ok=True)
    log = open(core.STATE / f"{part}.log", "w")
    try:
        proc = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        # One missing program shouldn't stop the rest of the desktop.
        print(f"aurora-desktop: couldn't start {part} ({cmd[0]}): {e.strerror}", file=sys.stderr)
        log.write(f"couldn't start {cmd[0]}: {e}\n")
        return
    (PIDS / part).write_text(str(proc.pid))


def refresh(parts=None):
    parts = parts or ["hyprland", *PARTS]
    s = generate.generate(parts + (["gtk"] if "hyprland" in parts else []))
    if "hyprland" in parts and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        subprocess.run(["hyprctl", "reload"], check=False, stdout=subprocess.DEVNULL)
    for part in parts:
        if part in PARTS:
            stop(part)
    time.sleep(0.2)
    for part in parts:
        if part in PARTS:
            start(part, s)
    if "system" in parts:
        print("This change needs ./apply.sh (it asks for your password).")


def session():
    s = generate.generate()
    for part in PARTS:
        stop(part)
        start(part, s)


def _parse(value):
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value  # plain text, e.g. a wallpaper name


def power(action):
    labels = {"restart": ("Restart now?", "Restart", ["systemctl", "reboot"]),
              "shutdown": ("Shut down now?", "Shut Down", ["systemctl", "poweroff"]),
              "logout": ("Log out now?", "Log Out", ["hyprctl", "dispatch", "hl.dsp.exit()"])}
    if action not in labels:
        raise SystemExit("Usage: aurora-desktop power restart|shutdown|logout")
    ask, yes, run = labels[action]
    pick = subprocess.run(
        ["fuzzel", "--config", str(core.STATE / "fuzzel.ini"), "--dmenu", "--lines", "2", "--width", "18",
         "--prompt", ask + "  "],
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
# Red, yellow and green, in our title bars and in apps' own (Chrome, Files),
# all come here so they behave the same way:
#   close     closes the window.
#   minimize  hides it in the Dock (the special "minimized" desktop); clicking
#             it in the Dock brings it back (hyprland.lua calls `restore`).
#   zoom      an overlapping window fills the space between the menu bar and
#             the Dock; a tiled window moves to a desktop of its own, so its
#             neighbours aren't hidden behind it. Zoom again to go back.

ZOOMED = core.STATE / "zoomed.json"


def _dispatch(lua):
    subprocess.run(["hyprctl", "dispatch", lua], check=False, stdout=subprocess.DEVNULL)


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


def window(action, address=None):
    w = _window(address)
    if not w:
        return
    a = f"address:{w['address']}"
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
    elif action == "zoom":
        zoomed = _zoomed()
        if w["floating"]:
            _dispatch(f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'toggle', window = '{a}' }})")
        elif w["address"] in zoomed:
            # Back to the desktop it came from, beside its neighbours.
            back = zoomed.pop(w["address"])
            _dispatch(f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'unset', window = '{a}' }})")
            _dispatch(f"hl.dsp.window.move({{ workspace = {back}, window = '{a}' }})")
        else:
            used = {ws["id"] for ws in core.hyprctl_json("workspaces") or [] if ws["id"] > 0}
            free = next(i for i in range(1, 100) if i not in used)
            zoomed[w["address"]] = w["workspace"]["id"]
            _dispatch(f"hl.dsp.window.move({{ workspace = {free}, window = '{a}' }})")
            _dispatch(f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'set', window = '{a}' }})")
        live = {c["address"] for c in core.hyprctl_json("clients") or []}
        ZOOMED.parent.mkdir(parents=True, exist_ok=True)
        ZOOMED.write_text(json.dumps({k: v for k, v in zoomed.items() if k in live}))
    else:
        raise SystemExit("Usage: aurora-desktop window close|minimize|zoom [ADDRESS]")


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

    if cmd == "generate":
        generate.generate(args or None)
    elif cmd == "session":
        session()
    elif cmd == "refresh":
        refresh(args or None)
        if not quiet:
            print("Desktop refreshed.")
    elif cmd == "start":
        for p in args:
            generate.generate([p])
            start(p)
    elif cmd == "stop":
        for p in args:
            stop(p)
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
        core.set_value(key, value)
        refresh(core.parts_for(key))
        print(f"{key} = {json.dumps(value)}")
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
        os.execvp("swaylock", ["swaylock", "-f", "-c", core.theme()["colors"]["base"]])
    elif cmd == "power":
        power(args[0] if args else "")
    else:
        raise SystemExit(f"Unknown command: {cmd}\n\n{__doc__.strip()}")


if __name__ == "__main__":
    main()
