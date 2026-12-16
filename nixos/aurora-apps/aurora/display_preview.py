"""Preview a display change in this compositor only, never in saved settings."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

from . import core, preferences

TIMEOUT = 15


def path():
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", core.STATE))
    return runtime / "aurora" / "display-preview.json"


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def current():
    try:
        data = json.loads(path().read_text())
        if (isinstance(data, dict) and data["session"] == os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
                and isinstance(data["token"], str) and 0 < data["expires"] - now() <= TIMEOUT):
            preferences.validate(data["display"], core.defaults()["settings"]["display"], "display")
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def begin(key, value):
    if not key.startswith("display."):
        raise ValueError(key)
    display = core.load()["display"]
    node = display
    fields = key.split(".")[1:]
    for part in fields[:-1]:
        node = node.setdefault(part, {})
    node[fields[-1]] = value
    preferences.validate(display, core.defaults()["settings"]["display"], "display")
    token = secrets.token_hex(16)
    with preferences.locked(path()):
        if current():
            raise ValueError("Another preview is active")
        preferences.atomic_write(path(), json.dumps(dict(
            key=key, value=value, display=display, token=token, expires=now() + TIMEOUT,
            session=os.environ["HYPRLAND_INSTANCE_SIGNATURE"])))
        try:
            # Separate process survives a Settings crash. Hyprland regenerates
            # its config on every reload, using this volatile overlay only.
            core.spawn(["/run/current-system/sw/bin/aurora-desktop", "watch-display", token])
            subprocess.run(["hyprctl", "reload"], check=True, timeout=3, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            path().unlink(missing_ok=True)
            core.ok(["hyprctl", "reload"], timeout=3)
            raise
    return token


def finish(token, keep):
    with preferences.locked(path()):
        try:
            data = json.loads(path().read_text())
        except (OSError, ValueError):
            return False
        if data.get("token") != token:
            return False
        try:
            if keep and current() and data["key"].startswith("display."):
                core.set_value(data["key"], data["value"])
                return True
            return False
        finally:
            path().unlink(missing_ok=True)
            core.ok(["hyprctl", "reload"], timeout=3)


def watch(token):
    while (data := current()) and data["token"] == token:
        time.sleep(0.25)
    finish(token, False)
