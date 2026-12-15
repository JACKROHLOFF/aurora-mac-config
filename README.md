# aurora-mac-config

My NixOS setup for a 16-inch MacBook Pro (M4 Pro) running Aurora NixOS Minimal: Hyprland with Mac-style title bars, a menu bar in the notch strip, Chrome, Files, Claude Code, and the groundwork for a settings app.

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

- **One look everywhere:** windows, title bars, the top bar, menus, notifications and apps share the colours, rounding, font and motion in `nixos/theme.nix`.
- **Motion on springs:** windows pop in and settle, and desktops glide when you swipe.
- **Title bars** with red (close) and green (fill the screen) buttons.
- **Top bar** in the notch strip:
  - On the left: a logo menu (About, Files, Open an App, Refresh Desktop, Lock, Restart, Shut Down, Log Out), the name of the app you're using, and dots for your desktops.
  - On the right: icons for Wi-Fi, Bluetooth, volume and battery, then the clock. Click Wi-Fi, Bluetooth or volume to open its settings, and click again to close them.
- **Apps:** Chrome (the default browser), Files, the foot terminal, the fuzzel app search, Claude Code.
- **Mac touches:** the normal arrow cursor, a wallpaper, two-finger click for right-click, natural scrolling, three-finger swipe between desktops, brightness and volume keys, ⌘⇧3 and ⌘⇧4 screenshots to the clipboard, lock after 5 minutes and before sleep, and an optional battery charge limit.

## Keys (⌘ = Super)

| Keys | Does |
|---|---|
| ⌘ Return | Terminal |
| ⌘ Space | Open an app |
| ⌘ B | Chrome |
| ⌘ E | Files |
| ⌘ Q | Close window |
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
| `nixos/settings.json` | Your choices: display scale, keyboard layout, scrolling, lock time, battery limit, accent colour, wallpaper. The future settings app edits this. |
| `nixos/theme.nix` | The one look: colours, rounding, fonts, cursor, motion. |
| `nixos/default.nix` | Entry point; imports the others. |
| `nixos/desktop.nix` | Hyprland, apps, theme for apps, wallpaper, notifications, `aurora-refresh`. |
| `nixos/hyprland.lua` | Hyprland's own config: displays, motion, title bars, keys, trackpad. |
| `nixos/waybar.nix`, `nixos/waybar.css` | The top bar, its logo menu, and the app search's look. |
| `nixos/unfree.nix` | The apps that aren't open source and are allowed in (Claude Code, Chrome). |
| `nixos/claude-code.nix` | Claude Code. |
| `nixos/mac.nix` | Battery charge limit. |
| `setup.sh` | The one-line setup: downloads or updates this repository, then runs `apply.sh`. |
| `apply.sh` | Puts the config in place, rebuilds, and refreshes the desktop. |
| `CLAUDE.md` | Notes for AI agents editing this repository. |
| `docs/DAY-ONE.md` | First-time setup on the Mac. |
| `docs/settings-app-plan.md` | Plan for the settings app. |
