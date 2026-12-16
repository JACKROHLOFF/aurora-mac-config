"""Measure one unplugged workload or deep sleep without triggering suspend."""
import argparse
from pathlib import Path
import subprocess
import time


def read(path):
    return Path(path).read_text().strip()


LIMIT = Path("/sys/class/power_supply/macsmc-battery/charge_control_end_threshold")


def read_limit():
    try:
        return int(LIMIT.read_text())
    except (ValueError, OSError):
        return None


def apply_limit(limit):
    # The UI and CLI share this path. No shell, repository or rebuild involved.
    from . import core
    value = 100 if limit is None else limit
    if type(value) is not int or not 50 <= value <= 100:
        return "Choose a whole number between 50 and 100."
    result = core.ok(["/run/current-system/sw/bin/systemctl", "start",
                      f"poppyos-charge@{value}.service"], timeout=120)
    if result.returncode:
        return "Could not apply the limit. Check authorization and try again."
    if read_limit() != value:
        return "The battery did not report the requested limit."
    return None


def energy():
    battery = "/sys/class/power_supply/macsmc-battery/"
    if read(battery + "status") != "Discharging" or read("/sys/class/power_supply/macsmc-ac/online") != "0":
        raise SystemExit("Unplug the charger and wait for the battery to discharge.")
    return int(read(battery + "energy_now")) / 1e6


def counters():
    return tuple(int(read("/sys/power/suspend_stats/" + key)) for key in ("success", "fail"))


def measure(sleep, minutes):
    start = energy()
    full = int(read("/sys/class/power_supply/macsmc-battery/energy_full")) / 1e6
    success, failed = counters()
    if sleep and "[deep]" not in read("/sys/power/mem_sleep"):
        raise SystemExit("Deep sleep is not selected.")
    print(f"Starting at {start:.3f} Wh of {full:.3f} Wh.", flush=True)
    if sleep:
        print(f"Close the lid within one minute. Leave unplugged for at least {minutes} minutes.", flush=True)
    since = int(time.time())
    boot = time.clock_gettime(time.CLOCK_BOOTTIME)
    awake = time.monotonic()
    while True:
        time.sleep(2 if sleep else 10)
        end = energy()
        count, failures = counters()
        active = time.monotonic() - awake
        elapsed = time.clock_gettime(time.CLOCK_BOOTTIME) - boot
        # CLOCK_BOOTTIME includes suspend. CLOCK_MONOTONIC excludes it.
        asleep = elapsed - active
        if failures != failed or count - success > int(sleep):
            raise SystemExit("Unexpected suspend or failed attempt. Discarding sample.")
        if not sleep:
            if asleep > 1:
                raise SystemExit("Sleep interrupted the workload.")
            if elapsed >= minutes * 60:
                break
        elif active > 60:
            raise SystemExit("Too much awake time for a sleep measurement.")
        elif count == success + 1:
            print(f"Suspended for {asleep:.1f} seconds, awake for {active:.1f} seconds.")
            log = subprocess.check_output([
                "journalctl", "-b", "-k", "--since", f"@{since}", "-o", "cat",
                "--grep", "PM: suspend entry", "--no-pager"], text=True)
            if log.strip() != "PM: suspend entry (deep)":
                raise SystemExit("Cannot confirm one deep suspend in the kernel journal.")
            if asleep < minutes * 60:
                raise SystemExit("Sleep was too short to report a drain rate.")
            break
    used = start - end
    if used <= 0:
        raise SystemExit("No measurable energy loss. Try a longer interval.")
    watts = used * 3600 / elapsed
    print(f"{used:.3f} Wh over {elapsed / 60:.1f} minutes including transitions, "
          f"{watts:.2f} W average, {100 * watts / full:.2f} percentage points/hour.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["awake", "sleep"])
    parser.add_argument("--minutes", type=int, default=30)
    args = parser.parse_args()
    if args.minutes < 30:
        parser.error("Use at least 30 minutes for a meaningful reading.")
    measure(args.mode == "sleep", args.minutes)
