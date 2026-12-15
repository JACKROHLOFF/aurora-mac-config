# Notes for AI agents working on this repository

This is the owner's NixOS configuration for a 16-inch MacBook Pro (M4 Pro, board J616s) running Aurora NixOS, minimal profile. The owner isn't technical and makes every change through AI agents, so explain changes in plain words and keep them small.

## How it fits together

- Aurora writes `/etc/nixos/flake.nix`, `machine.nix` (generated: never edit) and `owner.nix`.
- `apply.sh` copies `nixos/` to `/etc/nixos/mac`. On first run it renames Aurora's `owner.nix` to `owner-base.nix` and writes a small `owner.nix` that imports both `./owner-base.nix` and `./mac`.
- Edit files in this repository only, never `/etc/nixos/mac`, which apply.sh overwrites.
- `nixos/settings.json` holds the choices a future settings app will edit. Modules read it with `builtins.fromJSON`. Keep user-facing choices there rather than hard-coded.

## One system, not separate parts

- Colours, rounding, fonts, cursor and motion live in `nixos/theme.nix`. Every part takes them from there: Hyprland gets them through the `theme` Lua table (`desktop.nix` → `luaSettings`), GTK stylesheets through `theme.gtkColors` (`@accent`, `@base`...). Don't hard-code a colour in one part.
- Motion: Hyprland uses the springs in `hyprland.lua` (`spring`, `glide`); GTK can only use curves, so CSS uses `theme.motion.curve`. Keep animations few and light.
- Each desktop part starts from a small `aurora-*` command (`aurora-bar`, `aurora-wallpaper`, `aurora-notifications`). `aurora-refresh` restarts them, and `apply.sh` runs it, so changes show without logging out. A new part should get its own `aurora-*` starter and a line in `aurora-refresh`.
- `hyprctl` reads `-c` and `-s` inside a quoted argument as its own flags. To start something with arguments from `hyprctl dispatch`, wrap it in a script.

## Versions that matter

- NixOS packages are pinned by Aurora's flake (nixpkgs `1d060086d60c`, November 2026). Check option and package names against that revision, not current nixpkgs.
- Hyprland is 0.57, and its config is **Lua** (`hyprland.lua`, `hl.*` calls). The old `hyprland.conf` syntax doesn't work. Reference: the `example/hyprland.lua` file in the Hyprland v0.57.1 source, and https://wiki.hypr.land/configuring/.
- Hyprland uses `/etc/xdg/hypr/hyprland.lua` only while `~/.config/hypr/hyprland.lua` doesn't exist. Don't create the user file unless the owner wants to leave this repository's config.
- Waybar reads `/etc/xdg/waybar/config` and `style.css`, passed explicitly at startup.

## Aurora specifics

- Aurora options are documented in https://github.com/aurora-silicon/nixos-aurora/blob/main/docs/options.md.
- Touch ID for sudo, sleep, power modes, the keyboard backlight (`aurora-kbd-light`) and Wi-Fi copied from macOS are already handled by Aurora. Don't duplicate them.
- The built-in display is `eDP-1`, 3456x2234 at 120 Hz, including the notch. The top bar is 37 logical pixels so it fills the notch strip; keep the middle of the bar empty.
- The battery is `macsmc-battery`.
- Linux pages are 16 KiB. If a program crashes at start with a memory or page-size error, run it as `userpages 4k <program>`.

## Applying changes

`sudo` needs the owner's password, which you can't type. Ask the owner to run:

- `./apply.sh build` to check a change builds without changing the running system,
- `./apply.sh` to try it until the next restart,
- `./apply.sh switch` to keep it.

To undo a kept change: `sudo nixos-rebuild switch --rollback`. The boot menu's keyboard doesn't work on this Mac yet, so don't rely on picking an older generation there.

Commit each working change to git with a short message saying what it does.
