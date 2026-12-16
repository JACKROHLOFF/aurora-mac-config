"""Measure one unplugged workload or deep sleep without triggering suspend."""
import argparse
import json
from pathlib import Path
import subprocess
import time


def read(path):
    return Path(path).read_text().strip()


DEVICE = "/org/freedesktop/UPower/devices/battery_macsmc_battery"
SERVICE = "org.freedesktop.UPower"
INTERFACE = SERVICE + ".Device"
BAT = Path("/sys/class/power_supply/macsmc-battery")
KEY = "battery.chargeLimitPercent"
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError)


def thresholds():
    """The advertised UPower thresholds can remain 75/80 while disabled."""
    data = {}
    try:
        for name in ("start", "end"):
            data[name] = int(read(BAT / f"charge_control_{name}_threshold"))
        raw = subprocess.check_output([
            "busctl", "--system", "--json=short", "call", SERVICE, DEVICE,
            "org.freedesktop.DBus.Properties", "GetAll", "s", INTERFACE,
        ], timeout=4, stderr=subprocess.DEVNULL)
        props = json.loads(raw)["data"][0]
        if props["NativePath"]["data"] != BAT.name:
            return data
        for key, field in (("supported", "Supported"), ("enabled", "Enabled")):
            data[key] = props["ChargeThreshold" + field]["data"]
        data["profile"] = [props["Charge" + key + "Threshold"]["data"] for key in ("Start", "End")]
    except ERRORS:
        pass
    return data


def matches(state, limit):
    if limit is not None and (type(limit) is not int or limit != 80):
        return False
    enabled = limit is not None
    return (state.get("supported") is True and state.get("enabled") is enabled
            and (not enabled or state.get("profile") == [75, 80])
            and [state.get("start"), state.get("end")] == ([75, 80] if enabled else [100, 100]))


def _request(limit):
    subprocess.run(["busctl", "--system", "--allow-interactive-authorization=yes", "call",
                    SERVICE, DEVICE, INTERFACE, "EnableChargeThreshold", "b",
                    "true" if limit is not None else "false"],
                   timeout=120, check=True, capture_output=True)
    for _ in range(12):
        if matches(thresholds(), limit):
            return
        time.sleep(0.25)
    raise ValueError("threshold readback failed")


def apply_limit(limit, *, reset=False, persist=True):
    from . import core, preferences
    if limit is not None and (type(limit) is not int or limit != 80):
        return "Choose 80 or null (No limit)."
    try:
        with preferences.locked(core.SETTINGS_PATH.with_name("charge-policy")):
            before = thresholds()
            if before.get("supported") is not True or type(before.get("enabled")) is not bool:
                return "UPower charge control is unavailable. Check Doctor."
            previous = 80 if before["enabled"] else None
            change = not matches(before, limit)
            try:
                if change:
                    _request(limit)
                if persist:
                    if reset:
                        core.reset_section("battery")
                    else:
                        core.set_value(KEY, limit)
            except ERRORS:
                if change and not matches(thresholds(), previous):
                    try:
                        _request(previous)
                    except ERRORS:
                        return "Could not restore the previous charging policy. Check Doctor now."
                return "Charge limit was not saved. Check authorization, hardware and settings, then retry."
    except OSError:
        return "Cannot lock battery preferences. Check settings directory permissions."
    return None


def charge_sample():
    state = thresholds()
    state.update(capacity=int(read(BAT / "capacity")), status=read(BAT / "status"),
                 ac=int(read(BAT.parent / "macsmc-ac/online")), suspend_count=counters()[0])
    return state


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
    parser.add_argument("mode", choices=["awake", "sleep", "charge"])
    parser.add_argument("--minutes", type=int, default=30)
    args = parser.parse_args()
    if args.mode == "charge":
        print(json.dumps(charge_sample(), sort_keys=True))
        return
    if args.minutes < 30:
        parser.error("Use at least 30 minutes for a meaningful reading.")
    measure(args.mode == "sleep", args.minutes)
