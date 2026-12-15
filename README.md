# aurora-mac-config

My NixOS setup for a 16-inch MacBook Pro (M4 Pro) running Aurora NixOS Minimal: a Mac-style desktop on Hyprland with a menu bar, Dock, App Library, Control Center and a Settings app, all sharing one look and all switchable on and off.

## Setup

On the Mac, in Aurora NixOS, once you're online:

```bash
curl -fsSL https://raw.githubusercontent.com/JACKROHLOFF/aurora-mac-config/main/setup.sh | bash
```

It downloads this repository to `~/aurora-mac-config` and applies it until the next restart. Log out and back in to start Hyprland. When you're happy with it, keep it:

```bash
~/aurora-mac-config/apply.sh switch
```

Later changes refresh the desktop on their own. Full walkthrough: [docs/DAY-ONE.md](docs/DAY-ONE.md).

## What you get

- **Menu bar** in the notch strip: the  menu (About, System Settings, App Library, Lock, Restart, Shut Down, Log Out), the active app's name, desktop dots, icons for Wi-Fi, Bluetooth, volume and battery, the Control Center button, and the clock. The bell only shows when there are notifications (or Do Not Disturb is on).
- **Dock** with your pinned apps, a dot under each open app, and the App Library button at its start.
- **App Library** (⌘ Space or the Dock button): a card of every app that grows out of the Dock button. Type to search; rarely used tools are in the Utilities folder.
- **Control Center** (the button by the clock, the clock itself, or ⌘ N): a small card that springs out of the corner with Wi-Fi, Bluetooth, Do Not Disturb, brightness, volume and what's playing, and your notifications underneath.
- **Wi-Fi, Bluetooth and Sound menus**: click those icons in the menu bar for a small menu like the Mac's: a switch, nearby networks or your devices or speakers, and a way to Settings.
- **Notifications** slide in under the menu bar's right end and wait in Control Center until you click or clear them. Do Not Disturb keeps them quiet.
- **The Mac's pointer** (black arrow, hand, text beam) everywhere.
- **Settings** (⌘ ,): Wi-Fi, Bluetooth, Sound, Displays, Desktop & Dock, Menu Bar, Date & Time, Appearance, Animations, Notifications, Keyboard & Trackpad, Lock Screen, Battery, Touch ID and About. Everything happens inside Settings: joining hidden networks, pairing Bluetooth devices, per-app volume, arranging external screens and adding fingerprints.
- **Windows** with red (close), yellow (minimize to the Dock) and green (zoom) buttons, the same in Chrome and Files. Choose how windows behave in Settings → Desktop & Dock: **overlapping** like macOS (zoom fills the screen, click again to go back), or **tiled** side by side (zoom gives the window its own desktop, so nothing hides behind it).
- **The clock follows your location**: the time zone is set from Wi-Fi location and changes when you travel.
- **One look**: the same colours, spacing, rounding, font (Inter) and motion everywhere. Windows and desktops move on springs; popups grow out of what you clicked.
- **Apps:** Chrome (the default browser), Files, Terminal, Claude Code.

## Turning things on and off

Every choice lives in `nixos/settings.json`, and you can change it in three ways:

- **in Settings**, where it takes effect right away;
- **in a terminal**: `aurora-desktop set dock.enabled false`, and `aurora-desktop get` shows them all;
- **by asking an AI agent** to edit `nixos/settings.json`.

| Setting | What it does | Default |
|---|---|---|
| `dock.enabled`, `dock.autoHide`, `dock.position`, `dock.iconSize`, `dock.pinned` | The Dock | on, always shown, bottom, 44, Files / Chrome / Terminal / Settings |
| `topBar.showAppName`, `showDesktopDots`, `showBatteryPercent`, `showDate`, `clock24Hour`, `showSeconds` | What the menu bar shows | all on except 24-hour and seconds |
| `controlCenter.enabled` | Control Center, the menu-bar menus and Aurora's notifications (off: plain notifications) | on |
| `windows.style` | `overlapping` (like macOS) or `tiled` (side by side) | overlapping |
| `windows.titleBars`, `windows.gaps`, `windows.focusFollowsMouse` | Title bars, space between windows (`none`/`compact`/`comfortable`), focus follows the pointer | on, comfortable, on |
| `appearance.accent`, `wallpaper`, `blur`, `shadows`, `roundedCorners` | The look | blue, nineish-catppuccin-mocha, on, on, on |
| `motion.enabled`, `motion.speed` | Animations, and their speed (`slow`/`normal`/`fast`) | on, normal |
| `input.keyboardLayout`, `naturalScroll`, `tapToClick`, `pointerSpeed`, `threeFingerSwipe` | Keyboard and trackpad | us, on, on, 0, on |
| `lock.enabled`, `lock.afterMinutes`, `lock.beforeSleep` | Screen lock | on, 5, on |
| `display.scale` | Size of text and windows | 2 |
| `display.external` | External screens by name (`"DP-1": {"place": "right", "mode": "preferred", "scale": "auto", "mirror": false}`), set in Settings → Displays | none |
| `launchpad.hiddenApps` | Apps to leave out of the App Library, by desktop file name | none |
| `battery.chargeLimitPercent` | Stop charging at 80% (`null` = no limit). The only one that needs `./apply.sh` | no limit |

## Keys (⌘ = Super)

| Keys | Does |
|---|---|
| ⌘ Space | App Library (⌘ ⇧ Space: quick search) |
| ⌘ Return | Terminal |
| ⌘ B | Chrome |
| ⌘ E | Files |
| ⌘ , | Settings |
| ⌘ N | Control Center |
| ⌘ Q | Close window |
| ⌘ M | Minimize to the Dock |
| ⌘ Ctrl F | Zoom (again to go back) |
| ⌘ V | Float the window, or tile it again |
| ⌘ J | Switch side-by-side windows to stacked, or back |
| ⌘ L | Lock |
| ⌘ arrows | Move between windows |
| ⌘ 1 to 0 | Go to desktop 1 to 10 (add ⇧ to move the window there) |
| ⌘ ⇧ 3 / ⌘ ⇧ 4 | Screenshot of the screen / of an area, to the clipboard |
| ⌘ ⇧ M | Leave Hyprland (back to the text screen) |

## Files

| File | What it is |
|---|---|
| `nixos/settings.json` | Your choices. Only what differs from the defaults needs to be here. |
| `nixos/aurora-apps/aurora/defaults.json` | Every setting's default, plus the shared look (colours, font, rounding, cursor, motion). |
| `nixos/aurora-apps/` | Aurora's own pieces, in Python with GTK 4: `aurora-desktop` (runs the desktop's parts from settings.json, and the window buttons), Settings, App Library (`launchpad.py`) and Control Center (`controlcenter.py`, also the  menu and the Wi-Fi, Bluetooth and Sound menus; `notifications.py` makes it the notification service), which share `ui.py` (look and motion) and `popup.py` (cards that grow out of what you clicked). |
| `nixos/hyprland.lua` | Hyprland's config: displays, motion, title bars, keys, trackpad, window rules. Reads your settings each time it loads. |
| `nixos/desktop.nix` | Installs Hyprland, the apps, wallpapers, fonts (and which font websites get for Apple's) and app themes. |
| `nixos/default.nix` | Entry point; imports the others. |
| `nixos/unfree.nix` | The apps that aren't open source and are allowed in (Claude Code, Chrome). |
| `nixos/claude-code.nix` | Claude Code. |
| `nixos/mac.nix` | Battery charge limit, and the time zone following your location. |
| `setup.sh` | The one-line setup: downloads or updates this repository, then runs `apply.sh`. |
| `apply.sh` | Puts the config in place, rebuilds, and refreshes the desktop. |
| `CLAUDE.md` | Notes for AI agents editing this repository. |
| `docs/DAY-ONE.md` | First-time setup on the Mac. |
| `docs/settings-app-plan.md` | How Settings is built, and what's next. |
