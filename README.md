# aurora-mac-config

My NixOS setup for a 16-inch MacBook Pro (M4 Pro) running Aurora NixOS Minimal: Hyprland, a top bar that sits in the notch strip, Claude Code, and the groundwork for a settings app.

## Setup

On the Mac, in Aurora NixOS, once you're online:

```bash
curl -fsSL https://raw.githubusercontent.com/JACKROHLOFF/aurora-mac-config/main/setup.sh | bash
```

It downloads this repository to `~/aurora-mac-config` and applies it until the next restart. Log out and back in to start Hyprland. When you're happy with it, keep it:

```bash
~/aurora-mac-config/apply.sh switch
```

Running the same line again updates your copy and applies it again. Full walkthrough: [docs/DAY-ONE.md](docs/DAY-ONE.md).

## What you get

- **Hyprland** desktop. It starts when you log in on the first text screen.
- **Top bar** (Waybar) beside the notch: workspaces and window title on the left; power mode, brightness, volume, Bluetooth, Wi-Fi, battery and clock on the right. Click volume, Bluetooth or Wi-Fi to open their settings.
- **Apps:** Firefox, the foot terminal, the fuzzel launcher, Claude Code.
- **Settings tools** until we build our own app: Wi-Fi menu, Bluetooth manager, sound settings, display arranger.
- **Mac touches:** two-finger click is right-click, natural scrolling, three-finger swipe between workspaces, brightness and volume keys, ⌘⇧3 and ⌘⇧4 screenshots to the clipboard, lock after 5 minutes and before sleep, optional battery charge limit.

## Keys (⌘ = Super)

| Keys | Does |
|---|---|
| ⌘ Return | Terminal |
| ⌘ Space | Launch an app |
| ⌘ B | Firefox |
| ⌘ Q | Close window |
| ⌘ V | Float or tile the window |
| ⌘ L | Lock |
| ⌘ arrows | Move between windows |
| ⌘ 1 to 0 | Go to workspace 1 to 10 (add ⇧ to move the window there) |
| ⌘ ⇧ 3 / ⌘ ⇧ 4 | Screenshot of the screen / of an area, to the clipboard |
| ⌘ ⇧ M | Leave Hyprland (back to the text screen) |

## Files

| File | What it is |
|---|---|
| `nixos/settings.json` | Your choices: display scale, keyboard layout, scrolling, lock time, battery limit, accent colour. The future settings app edits this. |
| `nixos/default.nix` | Entry point; imports the others. |
| `nixos/desktop.nix` | Hyprland, apps, tools, fonts, auto-start. |
| `nixos/hyprland.lua` | Hyprland's own config: displays, keys, trackpad, look. |
| `nixos/waybar.nix`, `nixos/waybar.css` | The top bar. |
| `nixos/claude-code.nix` | Claude Code. |
| `nixos/mac.nix` | Battery charge limit. |
| `setup.sh` | The one-line setup: downloads or updates this repository, then runs `apply.sh`. |
| `apply.sh` | Puts the config in place and rebuilds. |
| `CLAUDE.md` | Notes for AI agents editing this repository. |
| `docs/DAY-ONE.md` | First-time setup on the Mac. |
| `docs/settings-app-plan.md` | Plan for the settings app. |

## Changing things

Ask Claude to make the change here, then:

```bash
./apply.sh build
```

checks it builds without changing the running system,

```bash
./apply.sh
```

tries it until the next restart, and

```bash
./apply.sh switch
```

keeps it. To undo a kept change:

```bash
sudo nixos-rebuild switch --rollback
```

## Status

Written on macOS before Aurora was installed, against Aurora NixOS's pinned packages (nixpkgs `1d060086d60c`, Hyprland 0.57.1). It hasn't been built or run yet. The first `./apply.sh build` on the Mac is its first real test.
