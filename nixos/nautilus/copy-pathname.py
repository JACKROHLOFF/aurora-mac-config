"""Files context menus for Copy Pathname and Open Terminal.

Right-click files or folders and choose Copy Pathname to copy their full
paths (one per line). Right-click the empty space in a folder to copy the
folder's own path. Open Terminal opens foot in the right-clicked folder, or
in the current folder when right-clicking empty space. Loaded by
nautilus-python (desktop.nix).
"""

import os
import shutil
import subprocess
import tempfile

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GObject, Nautilus  # noqa: E402


def _clean_env():
    return {k: v for k, v in os.environ.items() if k != "LD_PRELOAD"}


def _copy(text):
    if os.environ.get("WAYLAND_DISPLAY"):
        wl_copy = shutil.which("wl-copy") or "/run/current-system/sw/bin/wl-copy"
        try:
            with tempfile.TemporaryFile() as data:
                data.write(text.encode("utf-8"))
                data.seek(0)
                subprocess.Popen(
                    [wl_copy],
                    stdin=data,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                    env=_clean_env(),
                )
            return
        except OSError:
            pass
    display = Gdk.Display.get_default()
    if display is not None:
        display.get_clipboard().set(text)


def _path(file_info):
    location = file_info.get_location()
    path = location.get_path() if location is not None else None
    if path:
        return path
    uri = file_info.get_activation_uri()
    if uri:
        return Gio.File.new_for_uri(uri).get_path()
    return None


def _is_dir(file_info, path):
    return bool(path) and (file_info.is_directory() or os.path.isdir(path))


def _copy_item(name, label, paths):
    text = "\n".join(paths)
    item = Nautilus.MenuItem(name=f"PoppyOS::{name}", label=label)
    item.connect("activate", lambda *_, t=text: _copy(t))
    return item


def _open_terminal(path):
    if not path or not os.path.isdir(path):
        return
    foot = shutil.which("foot") or "/run/current-system/sw/bin/foot"
    subprocess.Popen(
        [foot, f"--working-directory={path}"],
        cwd=path,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=_clean_env(),
    )


def _terminal_items(name, folder):
    path = _path(folder)
    if not _is_dir(folder, path):
        return []
    item = Nautilus.MenuItem(name=f"PoppyOS::{name}", label="Open Terminal")
    item.connect("activate", lambda *_, p=path: _open_terminal(p))
    return [item]


class CopyPathname(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, files):
        paths = [p for p in (_path(f) for f in files) if p]
        if not paths:
            return []  # nothing with a real path (Trash, network places)
        label = "Copy Pathname" if len(paths) == 1 else f"Copy {len(paths)} Pathnames"
        return [_copy_item("CopyPathname", label, paths)]

    def get_background_items(self, folder):
        path = _path(folder)
        return [_copy_item("CopyFolderPathname", "Copy Pathname of This Folder", [path])] if path else []


class OpenTerminal(GObject.GObject, Nautilus.MenuProvider):
    # Selection and background menus share one GActionMap in Nautilus, so
    # their MenuItem names must be distinct or the background action
    # overwrites the selected folder's action.
    def get_file_items(self, files):
        if len(files) == 1:
            return _terminal_items("OpenFolderTerminal", files[0])
        return []

    def get_background_items(self, folder):
        return _terminal_items("OpenBackgroundTerminal", folder)
