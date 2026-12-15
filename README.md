# aurora-mac-config

My NixOS setup for a 16-inch MacBook Pro (M4 Pro) running Aurora NixOS Minimal: a Mac-style desktop on Hyprland with a menu bar, Dock, App Library, Control Center and a Settings app, all sharing one look and all switchable on and off.

## Trying this checkout

On Aurora NixOS, run these commands from `~/aurora-mac-config` to build and try local changes.

```bash
./apply.sh build
./apply.sh
```

Log out and back in once to pick up per-display scaling and session variables. Check **Settings → Displays** for the resolution, refresh rate and workspace reported by Hyprland. The built-in panel prioritizes native resolution, then the fastest available refresh rate at that resolution. The default 2× scale gives a 1728 × 1117 workspace on a 3456 × 2234 panel.

**Settings → Animations** changes the response of window moves, desktop swipes, menus, alerts and media controls together. Dragging and resizing track the pointer directly. Reversing a popup keeps its momentum. Turning animations off makes transitions immediate while preserving the timing of deliberate holds and power confirmations.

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

- **Menu bar** in the notch strip with the system menu (About This Mac, System Settings, App Library, Force Quit, Sleep, Restart, Shut Down, Lock Screen, Log Out), the active app's name (click it for an App & Window menu with Hide, Minimize, Zoom, Move to Half, Full Screen, Quit and Force Quit), expanding desktop capsule indicators, icons for Wi-Fi, Bluetooth, volume and battery, the Control Center button, and the clock. The bell only shows when there are notifications (or Do Not Disturb is on).
- **Dock** with your pinned apps, a dot under each open app, and the App Library button at its start.
- **App Library** (⌘ Space or the Dock button): a card of every app that grows out of the Dock button. Type to search; rarely used tools are in the Utilities folder.
- **Control Center** (the button by the clock, or the clock itself): a small card that springs out of the corner with Wi-Fi, Bluetooth, Do Not Disturb, brightness, volume and what's playing, and your notifications underneath.
- **Wi-Fi, Bluetooth and Sound menus**: click those icons in the menu bar for a small menu like the Mac's: a switch, nearby networks or your devices or speakers, and a way to Settings.
- **Notifications** slide in under the menu bar's right end and wait in Control Center until you click or clear them. Do Not Disturb keeps them quiet.
- **The Mac's pointer** (black arrow, hand, text beam) everywhere.
- **Settings** (⌘ ,): Wi-Fi, Bluetooth, Sound, Displays, Desktop & Dock, Menu Bar, Date & Time, Appearance, Animations, Notifications, Keyboard & Trackpad, Lock Screen, Battery, Touch ID and About. Everything happens inside Settings: joining hidden networks, pairing Bluetooth devices, per-app volume, arranging external screens and adding fingerprints.
- **Windows** with red (close), yellow (minimize to the Dock) and green (zoom) buttons on one title bar, the same in every app (Chrome and Files use ours, because Hyprland ignores an app's own minimize button). Choose how windows behave in Settings → Desktop & Dock: **overlapping** like macOS (every window floats and can be dragged by its title bar; zoom fills the space between the menu bar and the Dock without going full screen, click again to go back), or **tiled** side by side (zoom gives the window its own desktop, so nothing hides behind it).
- **The clock follows your location**: the time zone is set from Wi-Fi location and changes when you travel.
- **One look**: the same colours, spacing, rounding, font (Inter) and motion everywhere. Windows and desktops move on springs; popups grow out of what you clicked.
- **Apps:** Chrome (the default browser), Files, Terminal, Image Viewer (pictures), Celluloid (videos and music), Text Editor, Claude Code, and the Claude desktop app (chat, Cowork and Claude Code in a window). A password keyring keeps apps signed in.

## Turning things on and off

Every choice lives in `nixos/settings.json`, and you can change it in three ways:

- **in Settings**, where it takes effect right away;
- **in a terminal**: `aurora-desktop set dock.enabled false`, and `aurora-desktop get` shows them all;
- **by asking an AI agent** to edit `nixos/settings.json`.

| Setting | What it does | Default |
|---|---|---|
| `dock.enabled`, `dock.autoHide`, `dock.position`, `dock.iconSize`, `dock.pinned` | The Dock | on, always shown, bottom, 44, Files / Chrome / Terminal / Settings |
| `topBar.showAppName`, `showDesktopDots`, `showBatteryPercent`, `showDate`, `clock24Hour`, `showSeconds` | What the menu bar shows | all on except 24-hour and seconds |
| `controlCenter.enabled` | Control Center, status menus and Aurora notifications. System and app menus stay available when it’s off. | on |
| `windows.style` | `overlapping` (like macOS) or `tiled` (side by side) | overlapping |
| `windows.titleBars`, `windows.gaps`, `windows.focusFollowsMouse` | Title bars, space between windows (`none`/`compact`/`comfortable`), focus follows the pointer | on, comfortable, on |
| `appearance.accent`, `wallpaper`, `blur`, `shadows`, `roundedCorners` | The look | blue, poppies, on, on, on |
| `appearance.colors.outline`, `outlineEnd`, `outlineTurning`, `outlineWidth` | The window outline: its colour, a second colour for a gradient, whether the gradient slowly turns, thickness 1–3 | the accent, none, off, 1 |
| `appearance.colors.titleBar`, `menuBar`, `dock`, `panels` | Backgrounds of title bars, the menu bar, the Dock, and menus / Control Center / notifications | the theme's (empty = automatic) |
| `motion.enabled`, `motion.speed` | Animations, and their speed (`slow`/`normal`/`fast`) | on, normal |
| `input.keyboardLayout`, `naturalScroll`, `tapToClick`, `pointerSpeed`, `threeFingerSwipe` | Keyboard and trackpad | us, on, on, 0, on |
| `lock.enabled`, `lock.afterMinutes`, `lock.beforeSleep` | Screen lock | on, 5, on |
| `display.scale` | Size of text and windows | 2 |
| `display.external` | External screens by name (`"DP-1": {"place": "right", "mode": "preferred", "scale": "auto", "mirror": false}`), set in Settings → Displays | none |
| `launchpad.hiddenApps` | Apps to leave out of the App Library, by desktop file name | none |
| `battery.chargeLimitPercent` | Stop charging at 80% (`null` = no limit). The only one that needs `./apply.sh` | no limit |

## Keys

The same as on a Mac: ⌘ is Command (Super), ⌥ Option, ⌃ Control, ⇧ Shift. Linux apps expect Ctrl where Mac apps expect ⌘, so `hyprland.lua` hands ⌘ + a key to the app as Ctrl + that key (Ctrl + Shift in the Terminal), and turns the Mac's text keys into Linux's.

| Keys | Does |
|---|---|
| ⌘ C, ⌘ V, ⌘ X, ⌘ Z, ⇧ ⌘ Z, ⌘ A, ⌘ S, ⌘ F, ⌘ T, ⌘ N, ⌘ L, ⌘ R, ⌘ P… | The app's own command: copy, paste, cut, undo, redo, select all, save, find, new tab, new window, address bar, reload, print… (⌘ Z also undoes typing in the Terminal) |
| ⌘ 1 to ⌘ 9, ⌘ + / ⌘ − / ⌘ 0 | Pick a tab; zoom in, out, back to normal |
| ⌘ [ / ⌘ ], ⇧ ⌘ [ / ⇧ ⌘ ] (or ⌥ ⌘ ← / →) | Back / forward; previous / next tab |
| ⌘ ← / → / ↑ / ↓ | Start or end of the line / of the document (add ⇧ to select) |
| ⌥ ← / →, ⌥ ⌫, ⌘ ⌫ | A word at a time (add ⇧ to select); delete a word; delete to the start of the line |
| ⌘ K | Clear the Terminal |
| ⌘ W | Close the tab or window |
| ⌘ Q (hold to Force Quit) | Request a normal quit immediately. Keep holding for 0.85 seconds to force quit any original windows still open. Release either key to cancel the force quit. |
| ⌘ H, ⌥ ⌘ H | Hide the app; hide the others |
| ⌘ M, ⌥ ⌘ D | Minimize to the Dock; toggle Dock auto-hide |
| ⌃ ⌘ F | Enter or exit full screen |
| ⌃ ⌥ Return | Zoom within the menu bar and Dock. Repeat to restore. |
| ⌃ ⌥ arrows | In overlapping mode, snap to the corresponding half. Repeat to restore the original window. In tiled mode, move focus. |
| ⌃ ⌥ C | Center the window while preserving its floating size |
| ⌘ Tab, ⇧ ⌘ Tab | Preview apps forward or backward. Release ⌘ to switch, or press Esc while holding ⌘ to cancel. |
| ⌘ \` | Next window of the same app. Add ⇧ to go backward. |
| ⌥ ⌘ Esc | Force Quit Applications window |
| ⌥ ⌘ I / J / C / U | Browser Web Inspector, Console, Inspect Element, View Source |
| ⌘ Space (or the 🔍 key) | App Library (⌥ ⌘ Space: quick search) |
| ⌘ , | Settings |
| 🌙 key | Do Not Disturb on or off (with OSD) |
| ⇧ ⌘ 3 / ⇧ ⌘ 4 / ⇧ ⌘ 5 | Screenshot of the screen / area / Screenshot menu & active window (add ⌃ to copy to clipboard) |
| ⌃ ← / ⌃ → | The desktop to the left / right |
| ⌃ 1 to ⌃ 0 | Go to desktop 1 to 10 (add ⇧ to take the window there) |
| ⌃ ⌘ + drag, ⌃ ⌘ + right-drag | Move a window from anywhere in it; resize it |
| ⌃ ⌘ Q | Lock |
| ⇧ ⌘ Q | Log out (asks first; ⌥ ⇧ ⌘ Q doesn't ask) |
| ⌃ ⌥ V, ⌃ ⌥ J | In tiled mode, toggle floating or change the split direction |

## Files

| File | What it is |
|---|---|
| `nixos/settings.json` | Your choices. Only what differs from the defaults needs to be here. |
| `nixos/aurora-apps/aurora/defaults.json` | Every setting's default, plus the shared look (colours, font, rounding, cursor, motion). |
| `nixos/aurora-apps/` | Aurora's own pieces, in Python with GTK 4: `aurora-desktop` (runs the desktop's parts from settings.json, and the window buttons), Settings, App Library (`launchpad.py`) and Control Center (`controlcenter.py`, also the system menu and the Wi-Fi, Bluetooth and Sound menus; `notifications.py` makes it the notification service), which share `ui.py` (styling and shared controls), `motion.py` (frame timing and springs) and `popup.py` (anchored cards). |
| `nixos/hyprland.lua` | Hyprland's config: displays, motion, title bars, keys, trackpad, window rules. Reads your settings each time it loads. |
| `nixos/desktop.nix` | Installs Hyprland, the apps, wallpapers, fonts (and which font websites get for Apple's) and app themes. |
| `nixos/default.nix` | Entry point; imports the others. |
| `nixos/unfree.nix` | The apps that aren't open source and are allowed in (Claude Code, the Claude app, Chrome). |
| `nixos/claude-code.nix` | Claude Code. |
| `nixos/claude-desktop.nix`, `claude-desktop-package.nix` | The Claude desktop app, unpacked from Anthropic's official arm64 .deb (update instructions inside). |
| `nixos/mac.nix` | Battery charge limit, and the time zone following your location. |
| `setup.sh` | The one-line setup: downloads or updates this repository, then runs `apply.sh`. |
| `apply.sh` | Puts the config in place, rebuilds, and refreshes the desktop. |
| `CLAUDE.md` | Notes for AI agents editing this repository. |
| `docs/DAY-ONE.md` | First-time setup on the Mac. |
| `docs/settings-app-plan.md` | How Settings is built, and what's next. |

## Desktop checks

Run `PYTHONPATH=nixos/aurora-apps python3 -m unittest discover -s tests -v` from this directory with Python 3.11 or newer. Install Lua 5.5 to include the compositor binding tests. These checks simulate display timing, GTK widgets and compositor events. They never close real apps or initiate power actions.

On a live Aurora session, check `hyprctl configerrors` after applying. Try reversing a menu mid-animation, cycling past a minimized app without releasing Command, snapping a window before zooming and restoring it, and dismissing a power sheet by clicking outside. Leave the power sheet closed for over a minute to check that the countdown was canceled.
