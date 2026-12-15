# Settings app plan

A settings app for the Hyprland desktop, built later on the Mac once Aurora is running.

## The one rule

Every lasting choice lives in `nixos/settings.json`. The app edits that file and then runs `./apply.sh switch`. Changes made by clicking and changes made by an AI agent go to the same place, so they never conflict.

Things that change all the time stay out of `settings.json`. The app talks directly to the services that already run them:

| Area | Lives in | Service the app talks to |
|---|---|---|
| Wi-Fi networks | NetworkManager | `nmcli` / D-Bus |
| Bluetooth pairing | BlueZ | `bluetoothctl` / D-Bus |
| Volume, output device | PipeWire | `wpctl` |
| Screen brightness | kernel backlight | `brightnessctl` |
| Power mode (right now) | Aurora's power-profiles service | `powerprofilesctl` / D-Bus |
| Touch ID fingers | fprintd (Aurora's) | `fprintd-enroll`, `fprintd-list`, `fprintd-delete` |

## First screens, in order

1. **Display:** scale for the built-in screen (`display.scale`), and external display arrangement (open `nwg-displays` until we build our own).
2. **Keyboard and trackpad:** layout (`input.keyboardLayout`), natural scrolling (`input.naturalScroll`).
3. **Battery:** charge limit (`battery.chargeLimitPercent`, null or 80) and power mode.
4. **Lock and sleep:** lock after N minutes (`lock.afterMinutes`).
5. **Touch ID:** add, list and remove fingerprints. Today this is command-line only on a minimal desktop.
6. **Appearance:** accent colour (`appearance.accent`). Later, wallpaper and themes.
7. **Wi-Fi, Bluetooth, sound:** at first, buttons that open `nm-connection-editor`, `blueman-manager` and `pwvucontrol`.

## How to build it

Decide on the Mac. Two good options:

- **GTK 4 with libadwaita**, in Python or Rust: looks like a normal app, easy for an agent to write and test.
- **Quickshell (QML)**: could also replace Waybar, so the bar and settings share one look.

Either way: read `settings.json`, show the screens, write `settings.json`, run `./apply.sh switch` in a terminal window so the password prompt and any error are visible, then commit the change to git.

## Not yet decided

- Whether the app can apply without a terminal (needs a polkit rule allowing `nixos-rebuild switch` for the owner).
- Whether Waybar's colours should follow `appearance.accent` (today `waybar.css` has its own copy).
