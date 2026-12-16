"""Installed in the Nix store. Only systemd supplies the requested threshold."""
import fcntl
import os
import sys
from pathlib import Path

DEVICE = Path("/sys/class/power_supply/macsmc-battery/charge_control_end_threshold")
STATE = Path("/var/lib/poppyos-charge")


def threshold(value):
    if value.isascii() and value.isdecimal() and 50 <= int(value) <= 100:
        return int(value)
    raise ValueError("Charge limit must be between 50 and 100")


def set_limit(device, value):
    device.write_text(f"{value}\n")
    if int(device.read_text()) != value:
        raise OSError("The battery controller did not accept this charge limit")


def apply(request, device=DEVICE, state=STATE):
    saved = state / "limit"
    with (state / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if request == "restore":
            if not saved.exists():
                return
            request = saved.read_text().strip()
        value = threshold(request)
        previous = threshold(device.read_text().strip())
        pending = state / "limit.new"
        try:
            pending.write_text(f"{value}\n")
            set_limit(device, value)
            os.replace(pending, saved)
        except OSError:
            set_limit(device, previous)
            raise
        finally:
            pending.unlink(missing_ok=True)


if __name__ == "__main__":
    apply(sys.argv[1])
