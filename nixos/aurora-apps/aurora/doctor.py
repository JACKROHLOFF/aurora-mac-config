"""Read-only system, desktop and hardware health check (`aurora-desktop doctor`).

Reports available, active, failed and untested items separately so both the
CLI and Settings → General → Hardware can reuse the same structured data.
Never includes window titles, credentials, or fingerprint template/name data.
"""

import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from . import core

SYSTEM_SERVICES = [
    "polkit.service",
    "fprintd.service",
    "speakerguardd-v2.service",
    "aurora-speaker-upgrade.service",
    "power-profiles-daemon.service",
    "aurora-power-budget.service",
    "aurora-power-modes.service",
    "aurora-kbd-light.service",
    "aurora-panel-nits.service",
    "aurora-sep.service",
    "aurora-sep-ready.service",
    "aurora-touchid-boot.service",
    "NetworkManager.service",
    "bluetooth.service",
    "upower.service",
]

USER_SERVICES = [
    "poppyos-idle.service", "poppyos-icons.service", "poppyos-wallpaper.service",
    "poppyos-notifications.service", "poppyos-bar.service", "poppyos-dock.service", "poppyos-launchpad.service",
    "hyprpolkitagent.service",
    "poppyos-polkit-watch.service",
    "aurora-display-light.service",
    "aurora-camera-denoise.service",
    "speakerguardd-v2-session.service",
    "pipewire.service",
    "wireplumber.service",
    "xdg-desktop-portal.service",
    "xdg-desktop-portal-hyprland.service",
    "xdg-desktop-portal-gtk.service",
]

TRACKED_PROCESSES = [
    "aurora-launchpad",
    "aurora-controlcenter",
    "aurora-icons",
    "aurora-settings",
    "aurora-volume",
    "codex-desktop",
    "claude-desktop",
    "waybar",
    "nwg-dock-hyprland",
    "hyprpaper",
    "hyprlock",
    "swayidle",
]


def _read_text(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def _resolve(path):
    try:
        p = Path(path)
        return str(p.resolve()) if p.exists() or p.is_symlink() else None
    except OSError:
        return None


def _run(cmd, timeout=5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def _service_info(unit, user=False):
    cmd = ["systemctl"] + (["--user"] if user else []) + [
        "show", unit,
        "-p", "LoadState", "-p", "ActiveState", "-p", "SubState",
        "-p", "NRestarts", "-p", "Result", "-p", "MainPID", "-p", "ActiveEnterTimestampMonotonic",
    ]
    res = _run(cmd, timeout=4)
    props = {}
    for line in res.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            props[k] = v
    mono = props.get("ActiveEnterTimestampMonotonic")
    try:
        mono_us = int(mono) if mono else 0
    except ValueError:
        mono_us = 0
    return {
        "restarts": int(props.get("NRestarts", "0") or 0),
        "unit": unit,
        "scope": "user" if user else "system",
        "load": props.get("LoadState", "unknown"),
        "active": props.get("ActiveState", "unknown"),
        "sub": props.get("SubState", "unknown"),
        "result": props.get("Result", "unknown"),
        "pid": int(props["MainPID"]) if (props.get("MainPID") or "").isdigit() else 0,
        "active_enter_monotonic_us": mono_us,
    }


def _store_pkg(path):
    if not path:
        return None
    m = re.search(r"/nix/store/([^/]+)", path)
    return m.group(1) if m else None


def _system_info():
    lock_rev = None
    lock_ref = None
    lock_raw = _read_text("/etc/nixos/flake.lock")
    if lock_raw:
        try:
            lock = json.loads(lock_raw)
            aurora = (lock.get("nodes") or {}).get("aurora") or {}
            lock_rev = (aurora.get("locked") or {}).get("rev")
            lock_ref = (aurora.get("original") or {}).get("ref")
        except json.JSONDecodeError:
            pass

    booted = _resolve("/run/booted-system")
    active = _resolve("/run/current-system")
    saved = _resolve("/nix/var/nix/profiles/system")
    saved_link = None
    try:
        saved_link = os.readlink("/nix/var/nix/profiles/system")
    except OSError:
        pass

    parity = {}
    parity_raw = _read_text("/etc/aurora/parity.json")
    if parity_raw:
        try:
            p = json.loads(parity_raw)
            parity = {
                "kernel": _store_pkg(p.get("kernel")),
                "mesa": _store_pkg(p.get("mesa")),
                "audio": _store_pkg(p.get("audio")),
                "avd_firmware": _store_pkg(p.get("avdFirmware")),
            }
        except json.JSONDecodeError:
            pass

    return {
        "aurora_lock_rev": lock_rev,
        "aurora_lock_ref": lock_ref,
        "booted_system": booted,
        "active_system": active,
        "saved_system": saved,
        "saved_profile": saved_link,
        "active_differs_from_booted": bool(booted and active and booted != active),
        "active_differs_from_saved": bool(active and saved and active != saved),
        "parity": parity,
    }


def _program_path(exe, argv):
    # Only the executable or the Python wrapper script identifies the app.
    # A shell, editor or search containing an app name is not that app.
    if (Path(exe).name.startswith("python") and len(argv) > 1
            and argv[1].startswith("/nix/store/") and argv[1].endswith("-wrapped")):
        return argv[1]
    return exe


def _stale_processes():
    """Find running tracked apps/daemons whose /nix/store package differs from /run/current-system/sw/bin."""
    sw_bin = Path("/run/current-system/sw/bin")
    expected = {}
    for name in TRACKED_PROCESSES:
        target = _resolve(sw_bin / name)
        pkg = _store_pkg(target)
        if pkg:
            expected[name] = pkg

    # Map command substring -> tracked binary name.
    matchers = {
        ".aurora-launchpad-wrapped": "aurora-launchpad",
        ".aurora-controlcenter-wrapped": "aurora-controlcenter",
        ".aurora-icons-wrapped": "aurora-icons",
        ".aurora-settings-wrapped": "aurora-settings",
        ".aurora-volume-wrapped": "aurora-volume",
        "/lib/chatgpt/ChatGPT": "codex-desktop",
        "/lib/claude-desktop/claude-desktop": "claude-desktop",
        "waybar": "waybar",
        "nwg-dock-hyprland": "nwg-dock-hyprland",
        "hyprpaper": "hyprpaper",
        "hyprlock": "hyprlock",
        "swayidle": "swayidle",
    }

    running = {}
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return {"stale": [], "checked": 0}
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == os.getpid():
            continue
        try:
            exe = str((entry / "exe").resolve())
            raw_cmd = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw_cmd:
            continue
        argv = [part.decode("utf-8", "replace") for part in raw_cmd.split(b"\0") if part]
        # Skip sub-processes of Electron (renderer/gpu/utility/zygote) so each app reports once.
        if any(a.startswith("--type=") for a in argv):
            continue
        program = _program_path(exe, argv)
        for needle, name in matchers.items():
            if program.endswith(needle) or Path(program).name == f".{needle}-wrapped":
                pkg = _store_pkg(program)
                if pkg:
                    running.setdefault(name, []).append({"pid": pid, "package": pkg})
                break

    stale = []
    for name, procs in sorted(running.items()):
        want = expected.get(name)
        if not want:
            continue
        for p in procs:
            if p["package"] != want:
                stale.append({
                    "name": name,
                    "pid": p["pid"],
                    "running_package": p["package"],
                    "current_package": want,
                })
    return {"stale": stale, "checked": len(running)}


def _display_info():
    monitors = core.hyprctl_json("monitors all") or []
    clients = core.hyprctl_json("clients") or []
    outputs = {m.get("id"): m.get("name") for m in monitors}
    panel = next((m for m in monitors if m.get("name") == "eDP-1"), None)
    panel_summary = None
    if panel:
        panel_summary = {
            "name": panel.get("name"),
            "disabled": bool(panel.get("disabled")),
            "width": panel.get("width"),
            "height": panel.get("height"),
            "scale": panel.get("scale"),
            "refresh_hz": round(float(panel.get("refreshRate") or 0), 2),
            "vrr": panel.get("vrr"),
            "hdr_capable": bool((panel.get("hardwareDetails") or {}).get("hdr")),
            "color_preset": panel.get("colorManagementPreset"),
            "format": panel.get("currentFormat"),
        }
    external = [
        {
            "name": m.get("name"),
            "width": m.get("width"),
            "height": m.get("height"),
            "scale": m.get("scale"),
            "refresh_hz": round(float(m.get("refreshRate") or 0), 2),
            "disabled": bool(m.get("disabled")),
        }
        for m in monitors if m.get("name") != "eDP-1"
    ]
    # Privacy: never include window titles or command lines, only class + backend + output.
    backends = []
    for c in clients:
        if not c.get("mapped", True):
            continue
        backends.append({
            "class": c.get("class") or "",
            "output": outputs.get(c.get("monitor"), "?"),
            "backend": {True: "XWayland", False: "Wayland"}.get(c.get("xwayland"), "unknown"),
        })
    return {
        "session_connected": bool(monitors),
        "builtin": panel_summary,
        "external": external,
        "clients": backends,
        "xwayland_count": sum(1 for b in backends if b["backend"] == "XWayland"),
        "wayland_count": sum(1 for b in backends if b["backend"] == "Wayland"),
    }


def _lock_info(settings):
    conf_path = core.STATE / "hyprlock.conf"
    conf = _read_text(conf_path) or ""
    hide_match = re.search(r"^\s*hide_cursor\s*=\s*(\S+)", conf, re.M)
    fp_block = re.search(r"fingerprint\s*\{([^}]*)\}", conf, re.S)
    fp_enabled = None
    if fp_block:
        m = re.search(r"enabled\s*=\s*(\S+)", fp_block.group(1))
        if m:
            fp_enabled = m.group(1).lower() == "true"

    pam_hyprlock = _read_text("/etc/pam.d/hyprlock") or ""
    cursor_opt = _run(["hyprctl", "getoption", "cursor:inactive_timeout"], timeout=3).stdout
    timeout_match = re.search(r"float:\s*([0-9.]+)", cursor_opt)
    swayidle_running = _run(["pgrep", "-f", r"(^|/)\.?swayidle(-wrapped)?( |$)"], timeout=3).returncode == 0
    pam = {}
    for name in ("hyprlock", "swaylock", "login", "greetd"):
        content = _read_text(f"/etc/pam.d/{name}")
        if content is None and name == "greetd":
            continue
        if name == "greetd" and "auth substack login" in content:
            pam[name] = pam["login"] and "session include login" in content
            continue
        lines = [line for line in (content or "").splitlines() if line.startswith("auth ")]
        pam[name] = any(
            "[success=ok new_authtok_reqd=ok default=2]" in a and "pam_unix.so" in a
            and "pam_aurora_touchid.so" in b and b.startswith("auth optional ")
            and "pam_permit.so" in c and c.startswith("auth sufficient ")
            and "pam_deny.so" in d and d.startswith("auth required ")
            for a, b, c, d in zip(lines, lines[1:], lines[2:], lines[3:])
        )
    return {
        "enabled": bool(settings["lock"]["enabled"]),
        "after_minutes": settings["lock"]["afterMinutes"],
        "before_sleep": bool(settings["lock"]["beforeSleep"]),
        "hyprlock_available": bool(shutil.which("hyprlock")),
        "swaylock_available": bool(shutil.which("swaylock")),
        "swayidle_active": swayidle_running,
        "currently_locked": core.session_locked(),
        "pam_rearm_order": pam,
        "hide_cursor": (hide_match.group(1).lower() == "true") if hide_match else None,
        "hyprlock_fingerprint_enabled": fp_enabled,
        "cursor_inactive_timeout": float(timeout_match.group(1)) if timeout_match else None,
        "pam_hyprlock_touchid_rearm": "pam_aurora_touchid.so" in pam_hyprlock,
    }


def _touchid_and_auth_info(services):
    # Privacy: never expose enrolled finger names or templates, only a boolean flag.
    reader_present = Path("/dev/sep-bio").exists()
    enrolled = core.enrolled_fingerprints()

    polkit = services.get("polkit.service") or {}
    agent = services.get("hyprpolkitagent.service") or {}
    polkit_ts = polkit.get("active_enter_monotonic_us") or 0
    agent_ts = agent.get("active_enter_monotonic_us") or 0
    agent_stale = bool(
        polkit.get("active") == "active"
        and agent.get("active") == "active"
        and polkit_ts > 0
        and agent_ts > 0
        and agent_ts < polkit_ts
    )

    keyring_locked = None
    keyring_label = None
    res_l = _run([
        "busctl", "--user", "get-property",
        "org.freedesktop.secrets", "/org/freedesktop/secrets/aliases/default",
        "org.freedesktop.Secret.Collection", "Locked",
    ], timeout=3)
    if res_l.returncode == 0:
        if "true" in res_l.stdout:
            keyring_locked = True
        elif "false" in res_l.stdout:
            keyring_locked = False
    res_n = _run([
        "busctl", "--user", "get-property",
        "org.freedesktop.secrets", "/org/freedesktop/secrets/aliases/default",
        "org.freedesktop.Secret.Collection", "Label",
    ], timeout=3)
    if res_n.returncode == 0:
        m = re.search(r'"([^"]*)"', res_n.stdout)
        if m:
            keyring_label = m.group(1)

    return {
        "reader_present": reader_present,
        "fingerprints_enrolled": enrolled,  # True / False / None (never finger names)
        "polkit_agent_active": agent.get("active") == "active",
        "polkit_agent_stale": agent_stale,
        "keyring_default_label": keyring_label,
        "keyring_locked": keyring_locked,
    }


def _hardware_info(settings):
    bat = Path("/sys/class/power_supply/macsmc-battery")
    battery = {
        "available": bat.is_dir(),
        "status": _read_text(bat / "status"),
        "capacity_percent": int(_read_text(bat / "capacity")) if (_read_text(bat / "capacity") or "").isdigit() else None,
        "cycle_count": int(_read_text(bat / "cycle_count")) if (_read_text(bat / "cycle_count") or "").isdigit() else None,
        "charge_limit_configured": settings["battery"]["chargeLimitPercent"],
        "charge_limit_readback": int(_read_text(bat / "charge_control_end_threshold"))
        if (_read_text(bat / "charge_control_end_threshold") or "").isdigit() else None,
    }

    ppd = _run(["powerprofilesctl", "get"], timeout=3)
    ppd_profile = ppd.stdout.strip() if ppd.returncode == 0 else None
    budget = None
    modes = None
    for var, path in (("budget", "/run/aurora-power-budget/status.json"), ("modes", "/run/aurora-power-modes/status.json")):
        raw = _read_text(path)
        if raw:
            try:
                parsed = json.loads(raw)
                if var == "budget":
                    budget = parsed
                else:
                    modes = parsed
            except json.JSONDecodeError:
                pass
    profiles_agree = bool(
        ppd_profile
        and budget and budget.get("profile") == ppd_profile
        and modes and modes.get("profile") == ppd_profile
    )

    # Ambient light & color-temperature IIO channels.
    als_lux = None
    als_colortemp = None
    iio_root = Path("/sys/bus/iio/devices")
    if iio_root.is_dir():
        for dev in sorted(iio_root.glob("iio:device*")):
            if _read_text(dev / "name") == "aop-sensors-als":
                lux = _read_text(dev / "in_illuminance_input")
                ct = _read_text(dev / "in_colortemp_input")
                try:
                    als_lux = round(float(lux), 2) if lux is not None else None
                except ValueError:
                    pass
                try:
                    als_colortemp = round(float(ct), 1) if ct is not None else None
                except ValueError:
                    pass
                break

    vaapi_driver = Path("/run/opengl-driver/lib/dri/asahi_drv_video.so").exists() or \
        Path("/run/opengl-driver/lib/dri/aurora_drv_video.so").exists()

    # PipeWire cameras: raw vs denoised.
    wp = _run(["wpctl", "status"], timeout=4).stdout
    video_section = wp.split("Video", 1)[1] if "Video" in wp else ""
    raw_cam = "FaceTime HD Camera (V4L2)" in video_section
    denoised_cam = bool(re.search(r"FaceTime HD Camera\s*$", video_section, re.M))

    speaker_stack = None
    st = _run(["aurora-speaker-stack", "status"], timeout=3)
    if st.returncode == 0:
        m = re.search(r"Selected stack:\s*(\S+)", st.stdout)
        if m:
            speaker_stack = m.group(1)

    return {
        "battery": battery,
        "power_mode": {
            "daemon_profile": ppd_profile,
            "budget_profile": budget.get("profile") if budget else None,
            "budget_capping": budget.get("capping") if budget else None,
            "modes_profile": modes.get("profile") if modes else None,
            "services_agree": profiles_agree,
        },
        "speakers": {
            "stack": speaker_stack,
        },
        "ambient_sensor": {
            "available": als_lux is not None or als_colortemp is not None,
            "illuminance_lux": als_lux,
            "color_temp_kelvin": als_colortemp,
        },
        "video": {
            "vaapi_driver_present": vaapi_driver,
            "avd_device_present": Path("/dev/video10").exists(),
        },
        "camera": {
            "raw_available": raw_cam,
            "denoised_available": denoised_cam,
        },
    }


def parse_sleep_journal(lines):
    """Parse kernel suspend entry/exit pairs and wake reasons from journalctl --output=short-unix lines."""
    events = []
    entry_ts = None
    entry_mode = None
    wake_reason = None
    for line in lines:
        m = re.match(r"^(\d+(?:\.\d+)?)\s+\S+\s+kernel:\s*(.+)$", line.strip())
        if not m:
            continue
        ts, msg = float(m.group(1)), m.group(2)
        me = re.search(r"PM: suspend entry \(([^)]+)\)", msg)
        if me:
            entry_ts = ts
            entry_mode = me.group(1)
            wake_reason = None
            continue
        mw = re.search(r"wake record:\s*(.+)$", msg)
        if mw and entry_ts is not None:
            wake_reason = mw.group(1).strip()
            continue
        if "PM: suspend exit" in msg and entry_ts is not None:
            events.append({
                "mode": entry_mode,
                "started_at": datetime.fromtimestamp(entry_ts).isoformat(timespec="seconds"),
                "duration_seconds": round(max(0.0, ts - entry_ts), 1),
                "wake_record": wake_reason,
            })
            entry_ts = None
            entry_mode = None
            wake_reason = None
    return events


def _sleep_info():
    mem_sleep = _read_text("/sys/power/mem_sleep")
    stats_dir = Path("/sys/power/suspend_stats")
    stats = {}
    for key in ("success", "fail"):
        raw = _read_text(stats_dir / key)
        if raw and raw.isdigit():
            stats[key] = int(raw)

    # Check current boot and previous boot for recent sleep durations.
    recent = []
    for boot in ("-1", "0"):
        res = _run([
            "journalctl", "-b", boot, "-k",
            "-g", "PM: suspend (entry|exit)|wake record:",
            "-o", "short-unix", "--no-pager",
        ], timeout=4)
        if res.returncode == 0 and res.stdout.strip():
            for ev in parse_sleep_journal(res.stdout.splitlines()):
                ev["boot"] = boot
                recent.append(ev)

    return {
        "mem_sleep": mem_sleep,
        "deep_selected": bool(mem_sleep and "[deep]" in mem_sleep),
        "current_boot_stats": stats,
        "recent_sleeps": recent[-10:],
    }


def summarize_buckets(report):
    """Classify findings into available, active, failed, and untested lists."""
    available, active, failed, untested = [], [], [], []

    svc = report["services"]
    for name, info in svc.items():
        if info["active"] == "active":
            active.append(name)
        elif info["active"] == "failed":
            failed.append(f"{name} (failed)")
        elif info["load"] == "loaded":
            available.append(name)

    # Display
    disp = report["display"]
    if disp["builtin"] and not disp["builtin"]["disabled"]:
        active.append(f"display:eDP-1 ({disp['builtin']['width']}x{disp['builtin']['height']}@{disp['builtin']['refresh_hz']}Hz, vrr={disp['builtin']['vrr']})")
    if not disp["external"]:
        untested.append("external-display (none connected)")
    if disp["xwayland_count"] > 0:
        failed.append(f"rendering:{disp['xwayland_count']} XWayland client(s)")
    elif disp["session_connected"]:
        active.append("rendering:all mapped clients native Wayland")

    # Auth & Touch ID
    auth = report["auth"]
    if auth["polkit_agent_stale"]:
        failed.append("auth:hyprpolkitagent stale after polkitd restart")
    elif auth["polkit_agent_active"]:
        active.append("auth:hyprpolkitagent running")
        untested.append("auth:interactive Polkit prompt requires verification")
    else:
        failed.append("auth:hyprpolkitagent inactive")

    if auth["reader_present"]:
        available.append("touchid:sensor")
        if auth["fingerprints_enrolled"] is True:
            active.append("touchid:enrolled")
        elif auth["fingerprints_enrolled"] is False:
            untested.append("touchid:no fingerprints enrolled")
        else:
            untested.append("touchid:enrollment state unknown (device busy or fprintd unavailable)")
    else:
        failed.append("touchid:sensor missing")

    # Lock
    lock = report["lock"]
    if lock["hide_cursor"] is True:
        failed.append("lock:hide_cursor is true (cursor hidden on lock screen)")
    elif lock["hide_cursor"] is False:
        active.append("lock:cursor visible")
    if not lock["pam_hyprlock_touchid_rearm"]:
        failed.append("lock:pam_aurora_touchid missing from /etc/pam.d/hyprlock")
    else:
        active.append("lock:pam_aurora_touchid configured in hyprlock")

    for name, valid in lock.get("pam_rearm_order", {}).items():
        if not valid and (name != "hyprlock" or lock["pam_hyprlock_touchid_rearm"]):
            failed.append(f"lock:missing or unexpected Touch ID PAM order in {name}")
    if lock.get("enabled") and disp["session_connected"] and not lock.get("swayidle_active"):
        failed.append("lock:idle locking configured but swayidle is absent")
    if disp["session_connected"]:
        for part in report.get("required_components", []):
            service = f"poppyos-{part}.service"
            if svc.get(service, {}).get("active") != "active":
                failed.append(f"{service} should be running")
    for name, info in svc.items():
        if info.get("restarts", 0) >= 3:
            failed.append(f"{name} restarted repeatedly")
        if name.startswith("xdg-desktop-portal") and info["load"] == "not-found":
            failed.append(f"{name} unavailable")
    for path, mb in report.get("free_mib", {}).items():
        if mb is None:
            untested.append(f"storage:cannot check {path}")
        elif mb < (128 if path == "/boot" else 1024):
            failed.append(f"storage:only {mb} MiB free on {path}")
    if report.get("system", {}).get("active_differs_from_saved"):
        active.append("generation:temporary or pending boot change")
    if report.get("preferences_invalid"):
        failed.append("settings:invalid preferences, using a backup or defaults")
    # Stale processes
    for sp in report["stale_processes"]["stale"]:
        failed.append(f"stale-process:{sp['name']} (pid {sp['pid']})")

    # Hardware
    hw = report["hardware"]
    bat = hw.get("battery", {})
    if bat.get("available"):
        limit = bat.get("charge_limit_readback")
        if limit is None:
            untested.append("battery:charge limit unavailable")
        elif limit != (bat.get("charge_limit_configured") or 100):
            failed.append("battery:requested and reported limits differ")
    if hw["power_mode"]["services_agree"]:
        active.append(f"power-mode:{hw['power_mode']['daemon_profile']} (ppd+budget+modes agree)")
    elif hw["power_mode"]["daemon_profile"]:
        failed.append("power-mode:services disagree")
    else:
        failed.append("power-mode:power-profiles-daemon unavailable")

    if hw["ambient_sensor"]["available"]:
        available.append("sensors:ambient-light-and-colortemp")
    if hw["video"]["vaapi_driver_present"]:
        available.append("video:vaapi-driver")
        untested.append("video:hardware-decode playback (requires clip test)")
    if hw["camera"]["denoised_available"]:
        active.append("camera:denoised")
    if hw["camera"]["raw_available"]:
        available.append("camera:raw")

    # Sleep
    sl = report["sleep"]
    if sl["deep_selected"]:
        available.append("sleep:deep")
    else:
        failed.append("sleep:deep mode not selected")
    if sl.get("current_boot_stats", {}).get("fail", 0):
        failed.append("sleep:suspend failures in current boot")
    if not any(e.get("duration_seconds", 0) >= 1800 and e.get("mode") == "deep" for e in sl["recent_sleeps"]):
        untested.append("sleep:extended lid sleep (>=30 min) not observed in recent logs")

    return {
        "available": available,
        "active": active,
        "failed": failed,
        "untested": untested,
    }


def collect():
    """Collect the full read-only diagnostic snapshot."""
    settings = core.load()
    services = {}
    for u in SYSTEM_SERVICES:
        services[u] = _service_info(u, user=False)
    for u in USER_SERVICES:
        services[u] = _service_info(u, user=True)

    free = {}
    for path in ("/", "/boot", "/nix/store"):
        try:
            free[path] = shutil.disk_usage(path).free // (1024 * 1024)
        except OSError:
            free[path] = None
    from . import desktop
    report = {
        "required_components": [part for part in desktop.PARTS if desktop._command(part, settings)],
        "free_mib": free,
        "preferences_invalid": core.read_preferences()[1],
        "system": _system_info(),
        "display": _display_info(),
        "services": services,
        "auth": _touchid_and_auth_info(services),
        "lock": _lock_info(settings),
        "stale_processes": _stale_processes(),
        "hardware": _hardware_info(settings),
        "sleep": _sleep_info(),
    }
    report["summary"] = summarize_buckets(report)
    return report


def format_text(report):
    lines = ["PoppyOS Doctor (read-only)", ""]
    sysinfo = report["system"]
    lines.append(f"Aurora lock:  {sysinfo.get('aurora_lock_rev') or 'unknown'} ({sysinfo.get('aurora_lock_ref') or '?'})")
    lines.append(f"Booted:       {sysinfo.get('booted_system') or 'unknown'}")
    lines.append(f"Active:       {sysinfo.get('active_system') or 'unknown'}")
    lines.append(f"Saved:        {sysinfo.get('saved_profile') or '?'} -> {sysinfo.get('saved_system') or 'unknown'}")

    disp = report["display"]
    b = disp.get("builtin")
    if b:
        lines.append(
            f"Display:      {b['name']} {b['width']}x{b['height']} @ {b['refresh_hz']} Hz "
            f"({b['scale']}x, VRR={'on' if b['vrr'] else 'off'}, HDR={'yes' if b['hdr_capable'] else 'no'}, {b['color_preset']})"
        )
    lines.append(f"Rendering:    {disp['wayland_count']} Wayland, {disp['xwayland_count']} XWayland")

    auth = report["auth"]
    enrolled = {True: "yes", False: "no"}.get(auth["fingerprints_enrolled"], "unknown")
    lines.append(
        f"Touch ID:     reader={'yes' if auth['reader_present'] else 'no'}, "
        f"enrolled={enrolled}, polkit_agent_stale={'YES' if auth['polkit_agent_stale'] else 'no'}"
    )
    lock = report["lock"]
    lines.append(
        f"Lock screen:  enabled={lock['enabled']}, before_sleep={lock['before_sleep']}, "
        f"hide_cursor={lock['hide_cursor']}, pam_touchid_rearm={lock['pam_hyprlock_touchid_rearm']}"
    )

    sl = report["sleep"]
    sleeps = ", ".join(
        f"{e['duration_seconds']}s ({e['mode']}, boot {e['boot']})" for e in sl["recent_sleeps"]
    ) or "none recorded"
    lines.append(f"Sleep:        {sl['mem_sleep'] or 'unknown'} | recent: {sleeps}")

    summary = report["summary"]
    for bucket in ("failed", "untested", "active", "available"):
        items = summary[bucket]
        lines.append("")
        lines.append(f"{bucket.upper()} ({len(items)}):")
        for item in items:
            lines.append(f"  - {item}")
    return "\n".join(lines)


def run(args=None):
    as_json = "--json" in (args or [])
    report = collect()
    if as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(format_text(report))
