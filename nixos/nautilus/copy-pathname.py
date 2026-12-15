"""Files: "Copy Pathname" in the right-click menu, like macOS's ⌥ menu.

Right-click files or folders and choose Copy Pathname to copy their full
paths (one per line). Right-click the empty space in a folder to copy the
folder's own path. Loaded by nautilus-python (desktop.nix).
"""

import subprocess

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GObject, Nautilus  # noqa: E402


def _copy(text):
    display = Gdk.Display.get_default()
    if display is not None:
        display.get_clipboard().set_text(text)
        return
    subprocess.Popen(["wl-copy", "--", text], start_new_session=True)


def _item(name, label, paths):
    item = Nautilus.MenuItem(name=f"PoppyOS::{name}", label=label)
    item.connect("activate", lambda *_: _copy("\n".join(paths)))
    return item


class CopyPathname(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, files):
        paths = [p for p in (f.get_location().get_path() for f in files) if p]
        if not paths:
            return []  # nothing with a real path (Trash, network places)
        label = "Copy Pathname" if len(paths) == 1 else f"Copy {len(paths)} Pathnames"
        return [_item("CopyPathname", label, paths)]

    def get_background_items(self, folder):
        path = folder.get_location().get_path()
        return [_item("CopyFolderPathname", "Copy Pathname of This Folder", [path])] if path else []
