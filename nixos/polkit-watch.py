"""Observe only the system Polkit name, restart only our existing session unit."""
import subprocess
import sys

from gi.repository import Gio, GLib

NAME = "org.freedesktop.PolicyKit1"
pending = None


def restart():
    global pending
    pending = None
    subprocess.run([sys.argv[1], "--user", "restart", "hyprpolkitagent.service"],
                   timeout=12, check=True)
    return GLib.SOURCE_REMOVE


def changed(_bus, _sender, _path, _interface, _signal, params):
    global pending
    name, _old, owner = params.unpack()
    if name != NAME:
        return
    if pending is not None:
        GLib.source_remove(pending)
    pending = GLib.timeout_add(400, restart) if owner else None


if __name__ == "__main__":
    system = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    system.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                            "/org/freedesktop/DBus", NAME, Gio.DBusSignalFlags.NONE, changed)
    GLib.MainLoop().run()
