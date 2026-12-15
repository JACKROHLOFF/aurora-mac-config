# Notes for AI agents working on this repository

This is the owner's NixOS configuration for a 16-inch MacBook Pro (M4 Pro, board J616s) running Aurora NixOS, minimal profile. The owner isn't technical and makes every change through AI agents, so explain changes in plain words and keep them small.

## How it fits together

- Aurora writes `/etc/nixos/flake.nix`, `machine.nix` (generated: never edit) and `owner.nix`.
- `apply.sh` copies `nixos/` to `/etc/nixos/mac`. On first run it renames Aurora's `owner.nix` to `owner-base.nix` and writes a small `owner.nix` that imports both `./owner-base.nix` and `./mac`.
- Edit files in this repository only, never `/etc/nixos/mac`, which apply.sh overwrites.
- Nix installs things; **settings are applied at runtime**, without a rebuild:
  - `nixos/settings.json` holds the owner's choices (only what differs from the defaults).
  - `nixos/aurora-apps/aurora/defaults.json` lists every setting with its default, plus the shared theme.
  - `aurora-desktop` (`nixos/aurora-apps/aurora/desktop.py` + `generate.py`) turns them into each part's config in `~/.local/state/aurora/` and starts, stops or restarts the parts: `bar` (waybar), `dock` (nwg-dock-hyprland), `notifications` (swaync, or mako when the Control Center is off), `wallpaper` (hyprpaper), `idle` (swayidle), and `hyprland` (reload).
  - `hyprland.lua` runs `aurora-desktop generate hyprland` and `dofile`s `settings.lua` each time it loads.
  - Settings (`settings.py`) and `aurora-desktop set KEY VALUE` write settings.json and refresh only the parts named in `core.PARTS_FOR`.
- To add a setting: add it with its default to `defaults.json`, use it in `generate.py` (or `hyprland.lua` via `S.*`), map its group in `core.PARTS_FOR`, add a control in `settings.py`, and list it in the README table.
- Only `battery.chargeLimitPercent` is read by Nix (`mac.nix`, a udev rule), so it needs `./apply.sh`. Avoid adding more Nix-only settings.
- Settings commits settings.json to git when its window closes ("Settings: …").

## One system, not separate parts

- Colours, rounding, fonts, cursor and motion live in `defaults.json` → `theme`. Every part takes them from there: Hyprland through the `theme` Lua table, GTK stylesheets through `core.gtk_colors` (`@accent`, `@base`...), our own apps through `settings.app_css` (accent, Mac window buttons). Don't hard-code a colour in one part.
- Motion: Hyprland uses the springs in `hyprland.lua` (`spring`, `glide`), scaled by Settings → Animations; Launchpad uses an `Adw.SpringAnimation`; CSS uses `theme.motion.curve`. Keep animations few and light.
- Apps that draw their own title bar (Chrome, Files, `dev.aurora.*`) skip Hyprland's (hyprbars `no_bar` rule) and put their buttons on the left (dconf `button-layout`).
- `hyprctl` reads `-c` and `-s` inside a quoted argument as its own flags. To start something with arguments, use `hl.exec_cmd` in Lua or `setsid -f` from a script, not `hyprctl dispatch`.
- `pkill -f PATTERN` also matches the shell running it if the pattern appears in its own command line. Use a pattern like `[.]name-wrapped`.

## Versions that matter

- NixOS packages are pinned by Aurora's flake (nixpkgs `1d060086d60c`, November 2026). Check option and package names against that revision, not current nixpkgs.
- Hyprland is 0.57, and its config is **Lua** (`hyprland.lua`, `hl.*` calls). The old `hyprland.conf` syntax doesn't work. Reference: the `example/hyprland.lua` file in the Hyprland v0.57.1 source, `share/hypr/stubs/hl.meta.lua` in the Hyprland package, and https://wiki.hypr.land/configuring/. `hyprctl eval '<lua>'` tries a change live and reports unknown keys; `Hyprland --verify-config --config FILE` checks a whole file (it doesn't load plugins, so hyprbars code is guarded by `has_bars`).
- Hyprland uses `/etc/xdg/hypr/hyprland.lua` only while `~/.config/hypr/hyprland.lua` doesn't exist. Don't create the user file unless the owner wants to leave this repository's config.
- swaync 0.12: toggle buttons get the `.active` CSS class (not `:checked`); its commands run more reliably as plain `aurora-desktop …` calls than as quoted `sh -c` strings.
- Aurora ships its own `aurora-*` commands; ours are `aurora-desktop`, `aurora-settings` and `aurora-launchpad`. Check for a clash before adding another.

## Aurora specifics

- Aurora options are documented in https://github.com/aurora-silicon/nixos-aurora/blob/main/docs/options.md.
- Touch ID for sudo, sleep, power modes, the keyboard backlight (`aurora-kbd-light`) and Wi-Fi copied from macOS are already handled by Aurora. Don't duplicate them.
- The built-in display is `eDP-1`, 3456x2234 at 120 Hz, including the notch. The menu bar is 37 logical pixels so it fills the notch strip; keep the middle of the bar empty. The backlight is `apple-panel-bl`.
- The battery is `macsmc-battery`.
- Linux pages are 16 KiB. If a program crashes at start with a memory or page-size error, run it as `userpages 4k <program>`.

## Applying changes

Changes to settings apply live (`aurora-desktop refresh`). Changes to Nix files or the Python apps need a rebuild. `sudo` needs the owner's password, which you can't type, so ask the owner to run:

- `./apply.sh build` to check a change builds without changing the running system,
- `./apply.sh` to try it until the next restart,
- `./apply.sh switch` to keep it.

Before asking, check what you can yourself: evaluate the system with the pinned nixpkgs, build `nixos/aurora-apps` with `callPackage`, and run the apps or `aurora-desktop` from that build on the live desktop.

To undo a kept change: `sudo nixos-rebuild switch --rollback`. The boot menu's keyboard doesn't work on this Mac yet, so don't rely on picking an older generation there.

Commit each working change to git with a short message saying what it does.
