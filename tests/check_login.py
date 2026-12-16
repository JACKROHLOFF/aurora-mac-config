"""Read-only preflight. No item labels, attributes, credentials or aliases in output."""
import json
import subprocess
import sys


def query(*arguments):
    result = subprocess.run(["busctl", "--user", "--auto-start=no", "--json=short", *arguments],
                            check=True, capture_output=True, text=True, timeout=4)
    return json.loads(result.stdout)["data"]


def alias(name):
    return query("call", "org.freedesktop.secrets", "/org/freedesktop/secrets",
                 "org.freedesktop.Secret.Service", "ReadAlias", "s", name)[0]


def check():
    login, default = alias("login"), alias("default")
    if "/" in (login, default):
        print("Missing login or default keyring. Verify existing sign-ins before changing login.")
        return False
    if login != default:
        print("The login and default keyrings differ. Check both collections before switching login.")
        return False
    locked = query("get-property", "org.freedesktop.secrets", login,
                   "org.freedesktop.Secret.Collection", "Locked")
    if locked is not False:
        print("Login keyring is locked. Verify password unlock before proceeding.")
        return False
    print("Default keyring matches the unlocked login collection. Check app sign-ins after login.")
    return True


if __name__ == "__main__":
    try:
        sys.exit(0 if check() else 1)
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, IndexError, ValueError):
        sys.exit("Could not verify Secret Service in this session.")
