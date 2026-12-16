"""Exercise the built watcher on a private bus, leaving system Polkit alone."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from gi.repository import Gio, GLib


def request(conn, method, name):
    params = GLib.Variant("(su)", (name, 0)) if method == "RequestName" else GLib.Variant("(s)", (name,))
    reply = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                           "org.freedesktop.DBus", method, params, None, Gio.DBusCallFlags.NONE, 1000)
    assert reply.unpack() == (1,)


def test(python, script):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fake = root/"systemctl"
        fake.write_text('#!/bin/sh\necho "$@" >> "$TEST_CALLS"\n')
        fake.chmod(0o700)
        calls = root/"calls"
        calls.touch()
        env = dict(os.environ, TEST_CALLS=str(calls),
                   DBUS_SYSTEM_BUS_ADDRESS=os.environ["DBUS_SESSION_BUS_ADDRESS"])
        watcher = subprocess.Popen([python, script, str(fake)], env=env)
        try:
            session = Gio.bus_get_sync(Gio.BusType.SESSION)
            time.sleep(0.5)
            request(session, "RequestName", "dev.aurora.Unrelated")
            time.sleep(0.6)
            assert not calls.read_text()
            name = "org.freedesktop.PolicyKit1"
            for _ in range(2):
                request(session, "RequestName", name)
                request(session, "ReleaseName", name)
            request(session, "RequestName", name)
            time.sleep(1)
            assert calls.read_text().splitlines() == ["--user restart hyprpolkitagent.service"]
            request(session, "ReleaseName", name)
            time.sleep(0.6)
            assert len(calls.read_text().splitlines()) == 1
            assert watcher.poll() is None
            print("Polkit watcher coalesced owner changes and ignored unrelated signals.")
        finally:
            watcher.terminate()
            watcher.wait(timeout=5)


if __name__ == "__main__":
    test(*sys.argv[1:])
