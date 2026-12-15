"""aurora-desktop: run the desktop's parts from settings.json.

    aurora-desktop session          start everything (Hyprland runs this at login)
    aurora-desktop refresh [PART…]  rewrite configs and restart parts (all if none given)
    aurora-desktop set KEY VALUE    change a setting and apply it, e.g. set dock.enabled false
    aurora-desktop get [KEY]        show a setting (or all of them)
    aurora-desktop generate         only rewrite the config files
    aurora-desktop start|stop PART  start or stop one part
    aurora-desktop panel            open or close the Control Center
    aurora-desktop status|switch wifi|bluetooth|dnd   (used by the Control Center)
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
    "notifications": r"(^|/)(\.?swaync(-wrapped)?|mako)( |$)",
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
        return ["nwg-dock-hyprland", *generate.dock_args(s)] if s["dock"]["enabled"] else None
    if part == "notifications":
        if s["controlCenter"]["enabled"]:
            return ["swaync", "--config", str(st / "swaync/config.json"), "--style", str(st / "swaync/style.css")]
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
        return _out(["swaync-client", "-D", "-sw"]).strip() == "true"
    raise SystemExit("Usage: aurora-desktop status|switch wifi|bluetooth|dnd")


def _switch(what, on):
    if what == "wifi":
        subprocess.run(["nmcli", "radio", "wifi", "on" if on else "off"], check=False)
    elif what == "bluetooth":
        subprocess.run(["bluetoothctl", "power", "on" if on else "off"], check=False, stdout=subprocess.DEVNULL)
    elif what == "dnd":
        subprocess.run(["swaync-client", "-dn" if on else "-df", "-sw"], check=False, stdout=subprocess.DEVNULL)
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
            subprocess.run(["swaync-client", "-t", "-sw"], check=False)
        else:
            subprocess.Popen(["aurora-settings"], start_new_session=True)
    elif cmd == "status":
        print("true" if _status(args[0] if args else "") else "false")
    elif cmd == "switch":
        what = args[0] if args else ""
        state = os.environ.get("SWAYNC_TOGGLE_STATE")
        on = state == "true" if state is not None else not _status(what)
        _switch(what, on)
    elif cmd == "settings":
        subprocess.run(["swaync-client", "-cp", "-sw"], check=False, stdout=subprocess.DEVNULL)
        subprocess.Popen(["aurora-settings", *args], start_new_session=True)
    elif cmd == "lock":
        os.execvp("swaylock", ["swaylock", "-f", "-c", core.theme()["colors"]["base"]])
    elif cmd == "power":
        power(args[0] if args else "")
    else:
        raise SystemExit(f"Unknown command: {cmd}\n\n{__doc__.strip()}")


if __name__ == "__main__":
    main()
