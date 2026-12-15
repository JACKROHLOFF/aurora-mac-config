# Settings app

Built in version 2: `nixos/aurora-apps/aurora/settings.py` (Python, GTK 4, libadwaita), opened with ⌘ , or from the menu bar's logo menu.

## The one rule

Every lasting choice lives in `nixos/settings.json` (defaults in `aurora-apps/aurora/defaults.json`). Settings, `aurora-desktop set`, and AI agents all edit that file, so they never conflict. Changes apply right away through `aurora-desktop refresh`. Only the battery charge limit needs `./apply.sh` (Settings shows an Apply button for it).

Things that change all the time stay out of `settings.json`; Settings talks to the services that run them:

| Area | Service |
|---|---|
| Wi-Fi networks | `nmcli` |
| Bluetooth devices | `bluetoothctl` (pairing new devices: Bluetooth Manager) |
| Volume, devices | `wpctl` |
| Brightness | `brightnessctl` |
| Battery details | `upower` |
| Touch ID | `fprintd-list`, `fprintd-enroll`, `fprintd-delete` |
| Do Not Disturb | `swaync-client` |

## Pages

Wi-Fi, Bluetooth, Sound, Displays, Desktop & Dock, Menu Bar, Appearance, Animations, Notifications, Keyboard & Trackpad, Lock Screen, Battery, Touch ID, About. `aurora-settings --page NAME` opens one directly.

## Next ideas

- Pair new Bluetooth devices inside Settings instead of Bluetooth Manager.
- Arrange external displays inside Settings instead of nwg-displays.
- Edit the Dock's pinned apps by dragging.
- A light appearance (a second palette in `defaults.json`).
- Power modes, once Aurora exposes them.
