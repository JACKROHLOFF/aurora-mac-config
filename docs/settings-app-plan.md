# Settings app

Built in version 2: `nixos/aurora-apps/aurora/settings.py` (Python, GTK 4, libadwaita), opened with ⌘ , or from the menu bar's logo menu.

## The one rule

Settings and the CLI use `~/.config/aurora/settings.json`. The first edit imports existing choices from `nixos/settings.json`. Use `aurora-desktop set` for serialized and validated edits, or `aurora-desktop reset SECTION` to restore one section. Battery Apply calls UPower and saves only after verifying its enabled state and both controller thresholds. Display changes from Settings have a 15-second preview before saving.

Things that change all the time stay out of `settings.json`; Settings talks to the services that run them:

| Area | Service |
|---|---|
| Wi-Fi networks | `nmcli` |
| Bluetooth devices and pairing | `bluetoothctl` |
| Volume, devices, per-app volume | `wpctl` |
| Brightness | `brightnessctl` |
| External displays | `hyprctl monitors all` (choices saved in `display.external`) |
| Wi-Fi details, known networks | `nmcli` |
| Time zone | `timedatectl` (set automatically by `automatic-timezoned`) |
| Battery details | `upower` |
| Touch ID | `fprintd-list`, `fprintd-enroll`, `fprintd-delete` |
| Do Not Disturb | `aurora-desktop switch dnd` |

## Pages

Wi-Fi, Bluetooth, Sound, Displays, Desktop & Dock, Menu Bar, Date & Time, Appearance, Animations, Notifications, Keyboard & Trackpad, Lock Screen, Battery, Touch ID, About. `aurora-settings --page NAME` opens one directly.

## Next ideas

Settings never sends you to another app: the old helpers (Network Connections, Bluetooth Manager, pwvucontrol, nwg-displays) are gone.

- Edit the Dock's pinned apps by dragging.
- A light appearance (a second palette in `defaults.json`).
