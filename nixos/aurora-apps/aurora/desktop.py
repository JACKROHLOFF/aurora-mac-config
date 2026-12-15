"""aurora-desktop: run the desktop's parts from settings.json.

    aurora-desktop session          start everything (Hyprland runs this at login)
    aurora-desktop refresh [PART…]  rewrite configs and restart parts (all if none given)
    aurora-desktop set KEY VALUE    change a setting and apply it, e.g. set dock.enabled false
    aurora-desktop get [KEY]        show a setting (or all of them)
    aurora-desktop generate         only rewrite the config files
    aurora-desktop start|stop PART  start or stop one part
    aurora-desktop panel            open or close the Control Center
    aurora-desktop window ACTION [ADDRESS]
                                    close|minimize|restore|zoom|fullscreen|float|center|left|right|top|bottom|
                                    hide-app|hide-others|show-all|quit-app
    aurora-desktop media ACTION     volume-up|volume-down|volume-mute|mic-mute|
                                    brightness-up|brightness-down
    aurora-desktop screenshot MODE  full|area|window|full-clip|area-clip
    aurora-desktop status wifi|bluetooth|dnd|notifications
    aurora-desktop switch wifi|bluetooth|dnd|dock [on|off]
    aurora-desktop lock             lock the screen with your wallpaper & theme
    aurora-desktop power restart|shutdown|logout|sleep [--now]
    aurora-desktop force-quit       open the Force Quit Applications dialog

Parts: hyprland, bar, dock, notifications, wallpaper, idle.
"""

import fcntl
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import core, generate

PIDS = core.STATE / "pids"
PARTS = ["wallpaper", "bar", "dock", "notifications", "idle"]
STRAYS = {
    "bar": r"(^|/)\.?waybar(-wrapped)?( |$)",
    "dock": r"(^|/)\.?nwg-dock-hyprland(-wrapped)?( |$)",
    "notifications": r"(^|/)(\.?swaync(-wrapped)?|mako|\.?aurora-controlcenter(-wrapped)?)( |$)",
    "wallpaper": r"(^|/)\.?hyprpaper(-wrapped)?( |$)",
    "idle": r"(^|/)\.?swayidle(-wrapped)?( |$)",
}


def _swaylock_args(s=None):
    """Themed lock screen showing the owner's active wallpaper and accent ring."""
    s = s or core.load()
    t = core.theme(s)
    c = t["colors"]
    wp = core.wallpaper_path(s)
    args = [
        "swaylock", "-f",
        "--color", c["crust"],
        "--inside-color", f"{c['panels']}cc",
        "--inside-clear-color", f"{c['surface']}dd",
        "--inside-ver-color", f"{c['panels']}dd",
        "--inside-wrong-color", f"{c['red']}33",
        "--ring-color", f"{c['surfaceHigh']}ee",
        "--ring-clear-color", c["yellow"],
        "--ring-ver-color", c["accent"],
        "--ring-wrong-color", c["red"],
        "--key-hl-color", c["accent"],
        "--bs-hl-color", c["yellow"],
        "--line-uses-inside",
        "--separator-color", "00000000",
        "--text-color", c["text"],
        "--text-clear-color", c["text"],
        "--text-ver-color", c["text"],
        "--text-wrong-color", c["red"],
        "--indicator-radius", "52",
        "--indicator-thickness", "6",
        "--font", t["font"],
    ]
    if wp and wp.is_file():
        args += ["-i", str(wp), "-s", "fill"]
    return args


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
            return ["aurora-controlcenter", "--gapplication-service"]
        return ["mako", "--config", str(st / "mako.conf")]
    if part == "idle":
        lk = s["lock"]
        if not lk["enabled"]:
            return None
        lock_cmd = " ".join(shlex.quote(a) for a in _swaylock_args(s))
        cmd = ["swayidle", "-w", "timeout", str(int(lk["afterMinutes"]) * 60), lock_cmd]
        if lk["beforeSleep"]:
            cmd += ["before-sleep", lock_cmd]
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
                    time.sleep(0.04)
        except (ValueError, OSError):
            pass
        pidfile.unlink(missing_ok=True)
    if part in STRAYS:
        subprocess.run(["pkill", "-f", STRAYS[part]], check=False)


def start(part, s=None):
    s = s or core.load()
    cmd = _command(part, s)
    if cmd is None:
        return
    PIDS.mkdir(parents=True, exist_ok=True)
    log = open(core.STATE / f"{part}.log", "w")
    try:
        proc = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        print(f"aurora-desktop: couldn't start {part} ({cmd[0]}): {e.strerror}", file=sys.stderr)
        log.write(f"couldn't start {cmd[0]}: {e}\n")
        return
    (PIDS / part).write_text(str(proc.pid))


def refresh(parts=None):
    parts = parts or ["hyprland", *PARTS]
    s = generate.generate(parts + (["gtk"] if "hyprland" in parts else []))
    if "hyprland" in parts and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        res = core.hypr_request("/reload")
        if res is None or res.strip() != "ok":
            subprocess.run(["hyprctl", "reload"], check=False, stdout=subprocess.DEVNULL)
    for part in parts:
        if part in PARTS:
            stop(part)
    time.sleep(0.12)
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
        return value


def power(action, now=False):
    if action not in ("restart", "shutdown", "logout", "sleep"):
        raise SystemExit("Usage: aurora-desktop power restart|shutdown|logout|sleep [--now]")
    if now or action == "sleep":
        core.execute_power(action)
        return
    # Prefer our native Mac confirmation sheet inside the resident Control Center service.
    if core.load()["controlCenter"]["enabled"]:
        if core.notify_cc({"op": "power", "action": action}):
            return
        core.spawn(["aurora-controlcenter", "--power", action])
        return
    # Fallback when Control Center is disabled in settings.json.
    labels = {
        "restart": ("Restart this Mac?", "Restart"),
        "shutdown": ("Shut down this Mac?", "Shut Down"),
        "logout": ("Log out now?", "Log Out"),
    }
    ask, yes = labels[action]
    pick = subprocess.run(
        ["fuzzel", "--config", str(core.STATE / "fuzzel.ini"), "--dmenu", "--lines", "2", "--width", "22",
         "--prompt", ask + "  "],
        input=f"{yes}\nCancel\n", capture_output=True, text=True,
    ).stdout.strip()
    if pick == yes:
        core.execute_power(action)


def _out(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _status(what):
    if what == "wifi":
        return _out(["nmcli", "radio", "wifi"]).strip() == "enabled"
    if what == "bluetooth":
        return "Powered: yes" in _out(["bluetoothctl", "show"])
    if what == "dnd":
        if core.load()["controlCenter"]["enabled"]:
            return core.notification_state()["dnd"]
        return "do-not-disturb" in _out(["makoctl", "mode"]).split()
    if what == "dock":
        return not core.load()["dock"]["autoHide"]
    raise SystemExit("Usage: aurora-desktop status|switch wifi|bluetooth|dnd|dock")


def _bell():
    n = core.notification_state()
    icon = generate.ICON
    if n["dnd"]:
        text, cls = icon["bellOff"], "dnd"
    elif n["count"]:
        text, cls = icon["bellRing"], "notification"
    else:
        text, cls = "", "none"
    return json.dumps({"text": text, "class": cls})


# --- hardware media keys + live OSD ------------------------------------------------

def media(action):
    ts = time.monotonic()
    if action == "volume-up":
        core.ok(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], timeout=3)
        core.ok(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "4%+"], timeout=3)
        vol, muted = core.volume()
        core.notify_cc({"op": "osd", "ts": ts, "kind": "volume", "value": vol, "muted": muted})
    elif action == "volume-down":
        core.ok(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "4%-"], timeout=3)
        vol, muted = core.volume()
        core.notify_cc({"op": "osd", "ts": ts, "kind": "volume", "value": vol, "muted": muted})
    elif action == "volume-mute":
        core.ok(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], timeout=3)
        vol, muted = core.volume()
        core.notify_cc({"op": "osd", "ts": ts, "kind": "volume", "value": vol, "muted": muted})
    elif action == "mic-mute":
        core.ok(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"], timeout=3)
        _vol, muted = core.volume("@DEFAULT_AUDIO_SOURCE@")
        core.notify_cc({"op": "osd", "ts": ts, "kind": "mic", "muted": muted, "label": "Microphone Muted" if muted else "Microphone On"})
    elif action == "brightness-up":
        core.ok(["brightnessctl", "-e4", "-n2", "set", "5%+"], timeout=3)
        core.notify_cc({"op": "osd", "ts": ts, "kind": "brightness", "value": core.brightness()})
    elif action == "brightness-down":
        core.ok(["brightnessctl", "-e4", "-n2", "set", "5%-"], timeout=3)
        core.notify_cc({"op": "osd", "ts": ts, "kind": "brightness", "value": core.brightness()})
    else:
        raise SystemExit("Usage: aurora-desktop media volume-up|volume-down|volume-mute|mic-mute|brightness-up|brightness-down")


# --- screenshots (⇧⌘3, ⇧⌘4, ⇧⌘5) ---------------------------------------------------

def screenshot(mode):
    clip = mode.endswith("-clip")
    base_mode = mode[:-5] if clip else mode
    geom = None
    if base_mode == "area":
        res = core.ok(["slurp"], timeout=60)
        geom = res.stdout.strip()
        if res.returncode != 0 or not geom:
            return
    elif base_mode == "window":
        w = _window()
        if not w:
            return
        bar = _title_bar(w)
        border = core.theme()["outline"]["width"]
        wx, wy = w["at"]
        ww, wh = w["size"]
        geom = f"{wx - border},{wy - bar - border} {ww + 2 * border}x{wh + bar + 2 * border}"

    if clip:
        cmd = ["grim", *(["-g", geom] if geom else []), "-"]
        p1 = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        p2 = subprocess.Popen(["wl-copy", "--type", "image/png"], stdin=p1.stdout)
        p1.stdout.close()
        p2.wait()
        core.spawn(["notify-send", "-a", "Screenshot", "-i", "camera-photo-symbolic",
                    "Screenshot Copied", "Saved to the clipboard"])
        return

    desk = core.HOME / "Desktop"
    desk.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d at %H.%M.%S")
    out = desk / f"Screenshot {stamp}.png"
    cmd = ["grim", *(["-g", geom] if geom else []), str(out)]
    if core.ok(cmd, timeout=10).returncode == 0:
        core.spawn(["notify-send", "-a", "Screenshot", "-i", str(out), "Screenshot", "Saved to Desktop"])


# --- window buttons & Mac window management ----------------------------------------

ZOOMED = core.STATE / "zoomed.json"


def _dispatch(*lua):
    """Run Hyprland Lua dispatchers in one atomic step."""
    return core.hypr_eval("; ".join(f"hl.dispatch({d})" for d in lua))


def _window(address=None):
    if address:
        clients = core.hyprctl_json("clients") or []
        clean = address.removeprefix("address:")
        return next((c for c in clients if c.get("address") == clean), None)
    active = core.hyprctl_json("activewindow") or {}
    return active if active.get("address") else None


def _zoomed():
    try:
        saved = json.loads(ZOOMED.read_text())
        return saved if isinstance(saved, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_zoomed(zoomed):
    clients = core.hyprctl_json("clients")
    if clients is not None:
        live = {c["address"] for c in clients if c.get("mapped") and c.get("address")}
        zoomed = {k: v for k, v in zoomed.items() if k in live}
    tmp = ZOOMED.with_suffix(".tmp")
    tmp.write_text(json.dumps(zoomed))
    tmp.replace(ZOOMED)


def _screen(w):
    """The monitor a window is on, in logical pixels: (x, y, width, height, reserved)."""
    monitors = core.hyprctl_json("monitors") or []
    m = next((m for m in monitors if m["id"] == w.get("monitor")), monitors[0] if monitors else None)
    if not m:
        return 0, 0, 1728, 1117, [0, 0, 0, 0]
    return m["x"], m["y"], *core.logical_size(m), m["reserved"]


def _title_bar(w, s=None):
    """Height of the title bar Hyprland draws above the window (0 if none)."""
    s = s or core.load()
    cls = w.get("class") or ""
    if not s["windows"]["titleBars"] or re.match(core.OWN_TITLE_BAR, cls) or cls == "hyprpolkitagent":
        return 0
    if re.fullmatch(r"Picture[- ]in[- ][Pp]icture", w.get("title") or ""):
        return 0
    return core.theme(s)["control"]


def _place(a, box):
    x, y, width, height = [round(v) for v in box]
    return _dispatch(
        f"hl.dsp.window.float({{ action = 'enable', window = '{a}' }})",
        f"hl.dsp.window.resize({{ x = {width}, y = {height}, window = '{a}' }})",
        f"hl.dsp.window.move({{ x = {x}, y = {y}, window = '{a}' }})",
    )


def _usable(w, screen, settings):
    """Content rectangle, inside the work area, outline and external title bar."""
    mx, my, mw, mh, (left, top, right, bottom) = screen
    t = core.theme(settings)
    edge = generate._gaps(settings, t)[1] + t["outline"]["width"]
    bar = _title_bar(w, settings)
    return [mx + left + edge, my + top + edge + bar,
            max(1, mw - left - right - 2 * edge), max(1, mh - top - bottom - 2 * edge - bar)]


def _fit(box, area, center=False):
    x, y, width, height = area
    bx, by, bw, bh = box
    bw, bh = min(width, bw), min(height, bh)
    if center:
        return [x + (width - bw) // 2, y + (height - bh) // 2, bw, bh]
    return [max(x, min(bx, x + width - bw)), max(y, min(by, y + height - bh)), bw, bh]


def _half(area, side, gap):
    axis = 0 if side in ("left", "right") else 1
    extent = area[axis + 2]
    gap = min(gap, max(0, extent - 2))
    first = max(1, (extent - gap) // 2)
    box = area.copy()
    if side in ("left", "top"):
        box[axis + 2] = first
    else:
        box[axis] += first + gap
        box[axis + 2] = max(1, extent - gap - first)
    return box


def _arrange(w, action, zoomed, settings):
    """Treat snap and zoom as one reversible sequence, even across outputs."""
    address = w["address"]
    a = "address:" + address
    if w.get("fullscreen"):
        mode = "maximized" if w["fullscreen"] == 1 else "fullscreen"
        _dispatch(f"hl.dsp.window.fullscreen({{ mode = '{mode}', action = 'unset', window = '{a}' }})")
        w = _window(address) or w
    screen = _screen(w)
    area = _usable(w, screen, settings)
    usual = _fit([0, 0, round(screen[2] * 0.72), round(screen[3] * 0.77)], area, center=True)
    here = [*w["at"], *w["size"]]
    entry = zoomed.get(address)
    if (not isinstance(entry, dict) or entry.get("pid") != w.get("pid")
            or any(not isinstance(entry.get(k), list) or len(entry[k]) != 4 for k in ("box", "area", "before"))):
        entry = None
    if entry and entry["area"] == area:
        # Allow terminal cell rounding and small movements. A manual resize
        # becomes the new restore point on the next snap.
        if any(abs(x - y) > 24 for x, y in zip(here[2:], entry["box"][2:])):
            entry = None
    before = here if w.get("floating") else usual
    if entry:
        before = entry["before"].copy()
        for i in (0, 1):
            before[i] += area[i] - entry["area"][i]
    if action in ("center", "float") or (entry and action == entry["kind"]):
        if _place(a, _fit(before, area, center=action in ("center", "float"))):
            zoomed.pop(address, None)
        return
    t = core.theme(settings)
    gap = 2 * (generate._gaps(settings, t)[0] + t["outline"]["width"])
    if action in ("top", "bottom"):
        gap += _title_bar(w, settings)
    box = area if action == "zoom" else _half(area, action, gap)
    if _place(a, box):
        zoomed[address] = {"kind": action, "box": box, "area": area, "before": before, "pid": w.get("pid")}


def _zoom_tiled(w, a, zoomed):
    entry = zoomed.get(w["address"])
    if isinstance(entry, int):  # legacy state
        entry = {"workspace": entry, "pid": w.get("pid")}
    if isinstance(entry, dict) and "workspace" in entry and entry.get("pid") == w.get("pid"):
        if _dispatch(
            f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'unset', window = '{a}' }})",
            f"hl.dsp.window.move({{ workspace = {int(entry['workspace'])}, window = '{a}' }})",
        ):
            zoomed.pop(w["address"], None)
    else:
        used = {ws["id"] for ws in (core.hyprctl_json("workspaces") or []) if ws["id"] > 0}
        used.add(w["workspace"]["id"])
        free = next(i for i in range(1, len(used) + 2) if i not in used)
        if _dispatch(
            f"hl.dsp.window.move({{ workspace = {free}, window = '{a}' }})",
            f"hl.dsp.window.fullscreen({{ mode = 'maximized', action = 'set', window = '{a}' }})",
        ):
            zoomed[w["address"]] = {"workspace": w["workspace"]["id"], "pid": w.get("pid")}


def _restore(clients):
    if not clients:
        return
    here = (core.hyprctl_json("activeworkspace") or {}).get("id")
    if not here or here < 1:
        return
    # Check after moving the windows. Hyprland may already have closed
    # the special workspace once its last window left.
    code = [
        f"hl.dispatch(hl.dsp.window.move({{ workspace = {here}, window = 'address:{c['address']}', follow = false }}))"
        for c in clients
    ]
    code += [
        "local ws = hl.get_active_special_workspace()",
        "if ws and ws.name == 'special:minimized' then hl.dispatch(hl.dsp.workspace.toggle_special('minimized')) end",
        f"hl.dispatch(hl.dsp.focus({{ window = 'address:{clients[-1]['address']}' }}))",
        "hl.dispatch(hl.dsp.window.bring_to_top())",
    ]
    core.hypr_eval("; ".join(code))


def window(action, address=None):
    if action == "show-all":
        _restore([c for c in core.hyprctl_json("clients") or []
                  if c.get("mapped") and (c.get("workspace") or {}).get("name") == "special:minimized"])
        return

    w = _window(address)
    if not w or not w.get("mapped"):
        return
    a = f"address:{w['address']}"
    settings = core.load()
    overlapping = settings["windows"]["style"] != "tiled"
    minimized = w["workspace"]["name"] == "special:minimized"

    if action == "close":
        _dispatch(f"hl.dsp.window.close({{ window = '{a}' }})")
    elif action == "minimize":
        if not minimized:
            _dispatch(f"hl.dsp.window.move({{ workspace = 'special:minimized', window = '{a}', follow = false }})")
    elif action == "restore":
        if minimized:
            _restore([w])
    elif action == "fullscreen":
        _dispatch(f"hl.dsp.window.fullscreen({{ mode = 'fullscreen', window = '{a}' }})")
    elif action in ("float", "center", "left", "right", "top", "bottom", "zoom"):
        if minimized or (action == "float" and (not overlapping or w["floating"] or w.get("fullscreen"))):
            return
        if not overlapping and action in ("left", "right", "top", "bottom"):
            direction = {"top": "up", "bottom": "down"}.get(action, action)
            _dispatch(f"hl.dsp.focus({{ direction = '{direction}' }})")
            return
        # Each keyboard shortcut starts a process. Serialize read/dispatch/write
        # so rapid shortcuts cannot overwrite another window's restore point.
        ZOOMED.parent.mkdir(parents=True, exist_ok=True)
        with ZOOMED.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            current = _window(w["address"])
            if not current or current.get("pid") != w.get("pid"):
                return
            zoomed = _zoomed()
            if not overlapping and action == "zoom":
                _zoom_tiled(current, a, zoomed)
            else:
                _arrange(current, action, zoomed, settings)
            _save_zoomed(zoomed)
    elif action == "hide-app":
        cls = w.get("class")
        cmds = [
            f"hl.dsp.window.move({{ workspace = 'special:minimized', window = 'address:{c['address']}', follow = false }})"
            for c in (core.hyprctl_json("clients") or [])
            if c.get("mapped") and (c.get("class") == cls if cls else c.get("address") == w["address"])
            and not (c.get("workspace") or {}).get("name", "").startswith("special:")
        ]
        if cmds:
            _dispatch(*cmds)
    elif action == "hide-others":
        cls = w.get("class")
        ws_id = (w.get("workspace") or {}).get("id")
        cmds = [
            f"hl.dsp.window.move({{ workspace = 'special:minimized', window = 'address:{c['address']}', follow = false }})"
            for c in (core.hyprctl_json("clients") or [])
            if c.get("mapped") and c.get("class") != cls and (c.get("workspace") or {}).get("id") == ws_id
        ]
        if cmds:
            _dispatch(*cmds)
    elif action == "quit-app":
        cls = w.get("class")
        cmds = [
            f"hl.dsp.window.close({{ window = 'address:{c['address']}' }})"
            for c in (core.hyprctl_json("clients") or [])
            if c.get("address") and (c.get("class") == cls if cls else c["address"] == w["address"])
        ]
        if cmds:
            _dispatch(*cmds)
    else:
        raise SystemExit("Usage: aurora-desktop window close|minimize|restore|zoom|fullscreen|float|center|left|right|top|bottom|hide-app|hide-others|show-all|quit-app [ADDRESS]")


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
    elif what == "dock":
        # ⌥⌘D toggles Dock auto-hide live, just like macOS.
        core.set_value("dock.autoHide", not on)
        refresh(["dock"])
    else:
        _status(what)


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
    elif cmd == "media":
        media(args[0] if args else "")
    elif cmd == "screenshot":
        screenshot(args[0] if args else "full")
    elif cmd == "force-quit":
        if not core.notify_cc({"op": "force_quit"}):
            core.spawn(["aurora-controlcenter", "--force-quit"])
    elif cmd == "ipc":
        if args:
            try:
                core.notify_cc(json.loads(args[0]))
            except json.JSONDecodeError:
                pass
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
        sw = _swaylock_args()
        os.execvp(sw[0], sw)
    elif cmd == "power":
        now = "--now" in args
        clean = [a for a in args if a != "--now"]
        power(clean[0] if clean else "", now=now)
    else:
        raise SystemExit(f"Unknown command: {cmd}\n\n{__doc__.strip()}")


if __name__ == "__main__":
    main()
