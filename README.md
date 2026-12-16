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

For the J616 graphical login rollout, use [one attended boot](docs/ATTENDED-BOOT.md) to check Login, battery persistence and recovery.

See [recovery and deployment](docs/RECOVERY.md), the [first-day walkthrough](docs/DAY-ONE.md) and [hardware checks](docs/HARDWARE.md) for speaker protection, power modes, video decoding and battery benchmarks.

## What you get

- **Desktop icons** show files and folders from your Desktop folder on the built-in screen. Click to select, drag to rearrange, double-click to open, or right-click for more actions. Positions are saved. In Settings → Desktop & Dock, you can hide the icons, change their size or turn off Snap to grid.
- **Menu bar** in the notch strip: the  menu (About, System Settings, App Library, Lock, Restart, Shut Down, Log Out), the active app's name (click it for the app's menu, like macOS: New Window, Settings…, Hide, Hide Others, Show All, Minimize, Zoom, its windows, Quit and Force Quit), desktop dots, icons for Wi-Fi, Bluetooth, volume and battery, the Control Center button, and the clock. The bell only shows when there are notifications (or Do Not Disturb is on).
- **Dock** with your pinned apps, a dot under each open app, and the App Library button at its start.
- **App Library** (⌘ Space or the Dock button): a card of every app that grows out of the Dock button. Type to search; rarely used tools are in the Utilities folder.
- **Control Center** (the button by the clock, or the clock itself): a small card that springs out of the corner with Wi-Fi, Bluetooth, Do Not Disturb, brightness, volume and what's playing, and your notifications underneath.
- **Volume keys** show the current output level or mute state near the bottom of the active screen. The indicator disappears after 1.3 seconds and stays out of notification history.
- **Wi-Fi, Bluetooth and Sound menus**: click those icons in the menu bar for a small menu like the Mac's: a switch, nearby networks or your devices or speakers, and a way to Settings.
- **Notifications** slide in under the menu bar's right end and wait in Control Center until you click or clear them. Do Not Disturb keeps them quiet.
- **The Mac's pointer** (black arrow, hand, text beam) everywhere.
- **Lock screen**: your wallpaper, your name and a password field, nothing else (Touch ID works too once a finger is added). The name is set in Settings → Lock Screen.
- **Readable on any colour**: text on the title bars, menu bar, Dock, panels and accent turns dark on light colours and light on dark ones by itself.
- **Sharp on the Retina screen**: apps draw at 2x natively (`aurora-desktop display-check` lists any that don't).
- **Files** — Right-click a folder or empty space inside it and choose **Open Terminal** to start a shell there. **Copy Pathname** copies the full path of the selection or current folder.
- **Settings** (⌘ ,): Wi-Fi, Bluetooth, Sound, Displays, Desktop & Dock, Menu Bar, Date & Time, Appearance, Animations, Notifications, Keyboard & Trackpad, Lock Screen, Battery, Touch ID and About. Everything happens inside Settings: joining hidden networks, pairing Bluetooth devices, per-app volume, arranging external screens, adding and testing fingerprints, adaptive refresh, HDR, power modes and battery use.
- **Windows** with red (close), yellow (minimize to the Dock) and green (zoom) buttons on one title bar, the same in every app (Chrome and Files use ours, because Hyprland ignores an app's own minimize button). Choose how windows behave in Settings → Desktop & Dock: **overlapping** like macOS (every window floats and can be dragged by its title bar; zoom fills the space between the menu bar and the Dock without going full screen, click again to go back), or **tiled** side by side (zoom gives the window its own desktop, so nothing hides behind it).
- **The clock follows your location**: the time zone is set from Wi-Fi location and changes when you travel.
- **One look**: the same colours, spacing, rounding, font (Inter) and motion everywhere. Windows and desktops move on springs; popups grow out of what you clicked.
- **Apps:** Chrome (the default browser), Files, Terminal, Image Viewer (pictures), Celluloid (videos and music), Text Editor, Claude Code, and the Claude desktop app (chat, Cowork and Claude Code in a window). A password keyring keeps apps signed in.
- **Focus Stereo**: an optional output in Settings → Sound and the Sound menu. It softens muddy low mids and blends the speakers slightly, never louder than the speakers alone. Pick the speakers or headphones directly to hear the sound untouched.

## Turning things on and off

Personal changes are saved in `~/.config/aurora/settings.json` on first edit. The existing repository choices are imported automatically. You can change them in three ways:

- **in Settings**, where it takes effect right away;
- **in a terminal**: `aurora-desktop set dock.enabled false`, and `aurora-desktop get` shows them all;
- **by asking an AI agent** to edit `~/.config/aurora/settings.json`.

| Setting | What it does | Default |
|---|---|---|
| `dock.enabled`, `dock.autoHide`, `dock.position`, `dock.iconSize`, `dock.pinned` | The Dock | on, always shown, bottom, 44, Files / Chrome / Terminal / Settings |
| `desktopIcons.enabled`, `desktopIcons.size`, `desktopIcons.snapToGrid` | Show desktop files, icon size (48, 64 or 80), align to grid | on, 64, on |
| `topBar.showAppName`, `showDesktopDots`, `showBatteryPercent`, `showDate`, `clock24Hour`, `showSeconds` | What the menu bar shows | all on except 24-hour and seconds |
| `controlCenter.enabled` | Control Center, the menu-bar menus and Aurora's notifications (off: plain notifications) | on |
| `windows.style` | `overlapping` (like macOS) or `tiled` (side by side) | overlapping |
| `windows.titleBars`, `windows.gaps`, `windows.focusFollowsMouse` | Title bars, space between windows (`none`/`compact`/`comfortable`), focus follows the pointer | on, comfortable, on |
| `appearance.accent`, `wallpaper`, `blur`, `shadows`, `roundedCorners` | The look | blue, wildflowers, on, on, on |
| `appearance.colors.outline`, `outlineEnd`, `outlineTurning`, `outlineWidth` | The window outline: its colour, a second colour for a gradient, whether the gradient slowly turns, thickness 1–3 | the accent, none, off, 1 |
| `appearance.colors.titleBar`, `menuBar`, `dock`, `panels` | Backgrounds of title bars, the menu bar, the Dock, and menus / Control Center / notifications | the theme's (empty = automatic) |
| `motion.enabled`, `motion.speed` | Animations, and their speed (`slow`/`normal`/`fast`) | on, normal |
| `input.keyboardLayout`, `naturalScroll`, `tapToClick`, `pointerSpeed`, `threeFingerSwipe` | Keyboard and trackpad | us, on, on, 0, on |
| `input.acceleration`, `scrollSpeed`, `continuousSwipe` | Pointer acceleration (`adaptive` like macOS, or `flat`), trackpad scrolling speed (0.25–2), swiping past more than one desktop | adaptive, 1, off |
| `lock.enabled`, `lock.afterMinutes`, `lock.beforeSleep` | Screen lock | on, 5, on |
| `display.scale` | Size of text and windows | 2 |
| `display.panelVrr`, `display.autoHdr` | Adaptive refresh (ProMotion) on the built-in screen (`1` on, `2` only for full-screen apps, `0` off); HDR for full-screen videos and games | on, on |
| `display.external` | External screens by name (`"DP-1": {"place": "right", "mode": "preferred", "scale": "auto", "mirror": false}`), set in Settings → Displays | none |
| `launchpad.hiddenApps` | Apps to leave out of the App Library, by desktop file name | none |
| `battery.chargeLimitPercent` | Stop charging at 80% (`null` = no limit). Apply checks UPower and both controller thresholds before saving | no limit |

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
| ⌘ C / ⌘ V / ⌘ X in the Claude app | Copy, paste and cut in its chat and in its Terminal panel too (sent as Ctrl + Insert, Shift + Insert, Shift + Delete, so a terminal never gets ^C) |
| ⌘ W | Close the tab or window |
| ⌘ Q | Quit the app (all its windows) |
| ⌘ H, ⌥ ⌘ H | Hide the app; hide the others |
| ⌘ M | Minimize to the Dock |
| ⌃ ⌘ F | Zoom (again to go back) |
| ⌘ Tab, ⇧ ⌘ Tab | Switch apps (keep ⌘ down and press Tab again to go further) |
| ⌘ \` | Next window of the same app |
| ⌥ ⌘ Esc | Force quit the app in front |
| ⌘ Space (or the 🔍 key) | App Library (⌥ ⌘ Space: quick search) |
| ⌘ , | Settings |
| 🌙 key | Do Not Disturb on or off |
| ⇧ ⌘ 3 / ⇧ ⌘ 4 | Screenshot of the screen / of an area, saved in Downloads and copied, ready to paste (add ⌃ to only copy it) |
| ⌃ ← / ⌃ → | The desktop to the left / right |
| ⌃ 1 to ⌃ 0 | Go to desktop 1 to 10 (add ⇧ to take the window there) |
| ⌃ ⌘ + drag, ⌃ ⌘ + right-drag | Move a window from anywhere in it; resize it |
| ⌃ ⌘ Q | Lock |
| ⇧ ⌘ Q | Log out (asks first; ⌥ ⇧ ⌘ Q doesn't ask) |
| ⌃ ⌥ arrows, ⌃ ⌥ V, ⌃ ⌥ J | Not on a Mac, for tiled windows: move between windows; float a window or tile it again; stack side-by-side windows or put them back |

## Files

| File | What it is |
|---|---|
| `nixos/settings.json` | Initial preferences, imported on first edit. |
| `nixos/aurora-apps/aurora/defaults.json` | Every setting's default, plus the shared look (colours, font, rounding, cursor, motion). |
| `nixos/aurora-apps/` | Aurora's own pieces, in Python with GTK 4: `aurora-desktop` (runs the desktop's parts from settings.json, and the window buttons), Settings, App Library (`launchpad.py`) and Control Center (`controlcenter.py`, also the  menu and the Wi-Fi, Bluetooth and Sound menus; `notifications.py` makes it the notification service), which share `ui.py` (look and motion) and `popup.py` (cards that grow out of what you clicked). |
| `nixos/hyprland.lua` | Hyprland's config: displays, motion, title bars, keys, trackpad, window rules. Reads your settings each time it loads. |
| `nixos/desktop.nix` | Installs Hyprland, the apps, the wallpaper, fonts (and which font websites get for Apple's) and app themes. |
| `nixos/dock-aurora.go` | Our additions to the Dock: sharp icons, ChatGPT/Codex on Wayland, a faster Close All Windows. |
| `nixos/nautilus/` | Files' right-click additions (Copy Pathname and Open Terminal). |
| `nixos/branding.nix`, `nixos/branding/`, `nixos/wallpapers/` | PoppyOS: the name, the poppy (traced from the owner's drawing) and the Wildflowers wallpaper. |
| `nixos/aurora-stereo.json` | The Focus Stereo sound filter (PipeWire), loaded by `desktop.nix`. |
| `nixos/default.nix` | Entry point; imports the others. |
| `nixos/unfree.nix` | The apps that aren't open source and are allowed in (Claude Code, the Claude app, Chrome). |
| `nixos/claude-code.nix` | Claude Code. |
| `nixos/claude-desktop.nix`, `claude-desktop-package.nix` | The Claude desktop app, unpacked from Anthropic's official arm64 .deb (update instructions inside). |
| `nixos/mac.nix` | Power profiles, speaker upgrade support and automatic time zone. |
| `setup.sh` | The one-line setup: downloads or updates this repository, then runs `apply.sh`. |
| `apply.sh` | Puts the config in place, rebuilds, and refreshes the desktop. |
| `CLAUDE.md` | Notes for AI agents editing this repository. |
| `docs/DAY-ONE.md` | First-time setup on the Mac. |
| `docs/settings-app-plan.md` | How Settings is built, and what's next. |
