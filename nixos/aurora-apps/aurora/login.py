"""Attended login checks. Never query Secret Service items or credentials."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from . import battery, core, preferences

BACKUPS = Path.home() / ".local/state/poppyos/keyring-backups"
OLD = "/org/freedesktop/secrets/collection/Default_5fKeyring"
RECORD = core.STATE / "login-boot.json"


def query(*arguments):
    result = subprocess.run(["busctl", "--user", "--auto-start=no", "--json=short", *arguments],
                            check=True, capture_output=True, text=True, timeout=4)
    return json.loads(result.stdout)["data"]


def alias(name):
    return query("call", "org.freedesktop.secrets", "/org/freedesktop/secrets",
                 "org.freedesktop.Secret.Service", "ReadAlias", "s", name)[0]


def locked(path):
    return query("get-property", "org.freedesktop.secrets", path,
                 "org.freedesktop.Secret.Collection", "Locked")


def metadata():
    result = dict(keyring_login_default=None, keyring_locked=None, old_keyring_locked=None)
    try:
        login, default = alias("login"), alias("default")
        if "/" not in (login, default):
            result["keyring_login_default"] = login == default and login != OLD
            result["keyring_locked"] = locked(login)
            result["old_keyring_locked"] = locked(OLD)
    except battery.ERRORS:
        pass
    return result


def verified_backup():
    for directory in BACKUPS.glob("backup.*"):
        archive = directory / "keyrings.tar.age"
        receipt = directory / "verified.sha256"
        try:
            if any(p.is_symlink() or p.stat().st_uid != os.getuid() or p.stat().st_mode & 0o077
                   for p in (BACKUPS, directory, archive, receipt)):
                continue
            if not archive.is_file() or not receipt.is_file() or not archive.stat().st_size:
                continue
            with archive.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if receipt.read_text().strip() == digest + "  -":
                return True
        except (OSError, ValueError):
            continue
    return False


def problems(auth):
    errors = []
    if auth["keyring_login_default"] is not True:
        errors.append("Check that Login is the default in Passwords and Keys.")
    if auth["keyring_locked"] is not False:
        errors.append("Cannot confirm Login is unlocked.")
    if auth["old_keyring_locked"] is not True:
        errors.append("Cannot confirm the old Default Keyring is present and locked.")
    return errors


def boot_id():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def check(mode):
    errors = problems(metadata())
    if mode != "status":
        from . import doctor
        if not verified_backup():
            errors.append("Missing or changed private, verified backup.")
        report = doctor.collect()
        if not report["display"]["session_connected"] or report["summary"]["failed"]:
            errors.append("Run aurora-desktop doctor in Hyprland and resolve failures.")
        if core.load()["battery"]["chargeLimitPercent"] != 80 or not battery.matches(battery.thresholds(), 80):
            errors.append("Expected UPower enabled and hardware limits 75/80.")
        current = boot_id()
        if mode == "pre-boot" and not errors:
            preferences.atomic_write(RECORD, json.dumps({"boot_id": current}))
        if mode == "post-boot":
            if not RECORD.is_file() or json.loads(RECORD.read_text())["boot_id"] == current:
                raise SystemExit("Cannot verify a different boot since preflight.")
            systems = [Path(path).resolve(strict=True) for path in
                       ("/run/booted-system", "/run/current-system", "/nix/var/nix/profiles/system")]
            if len(set(systems)) != 1 or subprocess.run(
                    ["systemctl", "is-active", "--quiet", "greetd.service"], timeout=5).returncode:
                errors.append("Expected the saved system running with greetd.")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"{mode} passed. Login is unlocked and selected. The old collection is locked.")
    if mode != "status":
        print("Verified backup, desktop checks and active 75/80 limits. Physical checks remain manual.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="status", choices=["status", "pre-boot", "post-boot"])
    try:
        check(parser.parse_args().mode)
    except battery.ERRORS:
        raise SystemExit("Could not verify this session. Check Doctor and the recovery guide.")


if __name__ == "__main__":
    main()
