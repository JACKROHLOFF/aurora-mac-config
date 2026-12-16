# Notes for AI agents working on this repository

This is the owner's NixOS configuration for a 16-inch MacBook Pro (M4 Pro, board J616s) running Aurora NixOS, minimal profile. The owner isn't technical and makes every change through AI agents, so explain changes in plain words and keep them small.

## How it fits together

- Aurora writes `/etc/nixos/flake.nix`, `machine.nix` (generated: never edit) and `owner.nix`.
- `apply.sh` copies `nixos/` to `/etc/nixos/mac`. On first run it renames Aurora's `owner.nix` to `owner-base.nix` and writes a small `owner.nix` that imports both `./owner-base.nix` and `./mac`.
- Edit files in this repository only, never `/etc/nixos/mac`, which apply.sh overwrites.
- Nix installs things; **settings are applied at runtime**, without a rebuild:
  - `nixos/settings.json` seeds the user's private `~/.config/aurora/settings.json` on first edit. Use the CLI for updates.
  - `nixos/aurora-apps/aurora/defaults.json` lists every setting with its default, plus the shared theme.
  - `aurora-desktop` (`nixos/aurora-apps/aurora/desktop.py` + `generate.py`) turns them into each part's config in `~/.local/state/aurora/` and starts, stops or restarts the parts: `bar` (waybar), `dock` (nwg-dock-hyprland), `notifications` (the Control Center app, which is also the notification service, or mako when the Control Center is off), `wallpaper` (hyprpaper), `idle` (swayidle), and `hyprland` (reload).
  - `hyprland.lua` runs `aurora-desktop generate hyprland` and `dofile`s `settings.lua` each time it loads.
  - Settings (`settings.py`) and `aurora-desktop set KEY VALUE` write settings.json and refresh only the parts named in `core.PARTS_FOR`.
- To add a setting: add it with its default to `defaults.json`, use it in `generate.py` (or `hyprland.lua` via `S.*`), map its group in `core.PARTS_FOR`, add a control in `settings.py`, and list it in the README table.
- The battery limit uses Aurora UPower with enabled-state and start/end hardware readback. Never activate a system generation to apply a preference.
- Desktop components are supervised by poppyos-*.service user units. Settings never commits personal changes to Git.

## PoppyOS

The system is being rebranded as PoppyOS on top of Aurora; `docs/POPPYOS-PLAN.md` has the plan and progress.

- `nixos/branding.nix` holds the name (`system.nixos.distroName` and `/etc/os-release`), the bootloader logo (`boot.m1n1CustomLogo`), and Aurora's Plymouth theme with the poppy swapped in.
- Change Aurora only through options and overlays, never by copying or patching its files, so its updates keep applying.
- An overlay that replaces an Aurora package needs `lib.mkAfter`: Aurora's overlay from `/etc/nixos/flake.nix` is otherwise applied after ours and undoes it.
- Logo files are in `nixos/branding/`: `poppy-logo.svg` (orange poppy traced from the owner's drawing, `poppy-drawing-original.png`; every icon and the boot logo come from it), `poppy-logo.png` (1024 px), `poppy-glyph.svg` (one colour, the menu bar recolours its `#000000`). Apps find them at `core.BRANDING` (`/run/current-system/sw/share/poppyos`; `POPPYOS_BRANDING` overrides it for tests).
- Build check without the owner's `owner-base.nix` (root-only): copy `/etc/nixos` with `nixos/` as `mac` and a stand-in `owner-base.nix` (hostName `jOS`, user `jrohloff`), then build `.#nixosConfigurations.aurora.config.system.build.toplevel`.

## One system, not separate parts

- Text on a colour the owner can pick: `core.theme()` adds `titleBarText`, `menuBarText`, `dockText`, `panelsText` and `accentText` (dark or light by WCAG contrast), and `core.on(t, "menuBar")` gives a theme whose text and greys suit that surface. Use `@accentText` on `@accent`, never `@crust`; the popup apps start with `ui.start_app("panels")`.
- Colours, spacing, rounding, fonts, cursor and motion live in `defaults.json` → `theme`. Every part takes them from there: Hyprland through the `theme` Lua table, GTK stylesheets through `core.gtk_colors` (`@accent`, `@base`...), our own apps through `ui.base_css` (accent, Mac window buttons, popup cards). Don't hard-code a colour or a size in one part.
- Motion: Hyprland uses the springs in `hyprland.lua` (`spring`, `glide`), scaled by Settings → Animations; our apps use `ui.spring(settings)`, scaled the same way; CSS uses `theme.motion.curve`. Keep animations few and light.
- `hyprctl` reads `-c` and `-s` inside a quoted argument as its own flags. To start something with arguments, use `hl.exec_cmd` in Lua or `setsid -f` from a script, not `hyprctl dispatch`.
- `pkill -f PATTERN` also matches the shell running it if the pattern appears in its own command line. Use a pattern like `[.]name-wrapped`.

## Layout rules

So that edges line up and nothing overlaps by accident:

- Sizes come only from `theme.space` (`xs` 4, `sm` 8, `md` 12, `lg` 16, `xl` 24), `theme.edge` (8), `theme.barHeight` (37), `theme.control` (28: menu rows, bar pills, small buttons) and `theme.panelWidth` (320). Don't use other pixel values.
- Everything floating sits `edge` from the screen's sides and from the menu bar: windows (`gaps_out`), the Dock, Control Center, the notification list and pop-ups, the first and last menu-bar items. So the menu bar's last item, Control Center and notifications share one right edge.
- Nested corners: an inner radius is the outer radius minus the padding between them (`radius - space.xs`).
- Popups (App Library, Control Center, the  menu) are `popup.Popup`: a transparent full-screen layer (namespace `aurora-popup`, gtk4-layer-shell) with one card that grows out of an anchor point along a curve. Use it for any new popup; give it the point you clicked (`popup.bar_corner()`, `popup.bar_logo()`, `popup.dock_launcher()`).

## Windows

- `windows.style`: `overlapping` floats every window (centred, 70% × 75% of the screen; dialogs keep their size) and keeps it floating (`aurora-desktop window float` on reload); `tiled` uses dwindle.
- Hyprland 0.57 tells every app it is maximized (so they skip shadows) and ignores an app's own minimize request (xdg `set_minimized`). So every app except ours gets hyprbars, apps' own buttons are hidden (dconf `button-layout` `:`; Chrome's `browser.custom_chrome_frame` false, set at login while Chrome isn't running), and our apps' header bars answer the `window.*` actions themselves (`ui.header_bar`). An app's maximize request (Chrome reopens "maximized") is turned into our zoom by the `window.fullscreen` hook.
- All window buttons (hyprbars, and our apps' header bars) go through `aurora-desktop window close|minimize|zoom`. Minimized windows wait on the special desktop `minimized`; `hyprland.lua` brings one back when it's focused (from the Dock). Zoom resizes a floating window to fill the usable area (monitor minus `reserved`, minus the gap, minus the title bar) and stays an ordinary floating window, never Hyprland's maximized mode; zoom again restores the old size. A tiled one moves to a free desktop. Both are remembered in `~/.local/state/aurora/zoomed.json`.
- Only our apps (`core.OWN_TITLE_BAR`, `dev.aurora.*`) skip Hyprland's title bar (hyprbars `no_bar` rule). The bar is `theme.control` tall and sits above the window's reported position.

## Versions that matter

- NixOS packages are pinned by Aurora's flake (nixpkgs `1d060086d60c`, November 2026). Check option and package names against that revision, not current nixpkgs.
- Hyprland is 0.57, and its config is **Lua** (`hyprland.lua`, `hl.*` calls). The old `hyprland.conf` syntax doesn't work. Reference: the `example/hyprland.lua` file in the Hyprland v0.57.1 source, `share/hypr/stubs/hl.meta.lua` in the Hyprland package, and https://wiki.hypr.land/configuring/. `hyprctl eval '<lua>'` tries a change live and reports unknown keys; `Hyprland --verify-config --config FILE` checks a whole file (it doesn't load plugins, so hyprbars code is guarded by `has_bars`).
- Hyprland uses `/etc/xdg/hypr/hyprland.lua` only while `~/.config/hypr/hyprland.lua` doesn't exist. Don't create the user file unless the owner wants to leave this repository's config.
- Notifications are ours: `notifications.py` runs inside `aurora-controlcenter` as `org.freedesktop.Notifications`, shows banners (layer namespace `aurora-notification`) and keeps the list Control Center shows under its controls. Do Not Disturb and the count live in `~/.local/state/aurora/notifications.json`; the bar's bell re-reads it on SIGRTMIN+9. swaync is no longer used. `aurora-desktop` starts and stops the Control Center as the `notifications` part, so restarting that part clears the list.
- The app's name in the menu bar opens the app menu (`aurora-controlcenter --app-menu`, `controlcenter.AppMenu`); its actions are `aurora-desktop app new-window|settings|hide|hide-others|show-all|quit|force-quit`.
- The lock screen is hyprlock with `~/.local/state/aurora/hyprlock.conf` from `generate.lock_screen` (wallpaper, `lock.name`, password). `aurora-desktop lock` regenerates it, starts hyprlock and returns once it's up (swayidle's before-sleep waits for it). hyprlock sizes are in screen pixels, so they're multiplied by `display.scale`.
- Windows are never blurred (`no-window-blur` rule): only the Dock, notifications and popups, above `ignore_alpha` 0.5 so shadows aren't.
- The Dock is nwg-dock-hyprland plus `dock-aurora.go`, hooked in by `--replace-fail` substitutions in `desktop.nix`.
- Menu-bar icons open Mac-style menus (`aurora-controlcenter --wifi|--bluetooth|--sound`), anchored under the pointer (`popup.bar_pointer()`).
- The cursor is `apple-cursor` (theme `macOS`, unfree, allowed in `unfree.nix`). Hyprland only uses it after `hyprctl setcursor`, which `hyprland.lua` runs at start and on reload; without it Hyprland draws a blue placeholder.
- Aurora ships its own `aurora-*` commands; ours are `aurora-desktop`, `aurora-settings`, `aurora-launchpad` and `aurora-controlcenter`. Check for a clash before adding another.
- The apps' wrapper sets `LD_PRELOAD` to gtk4-layer-shell (it must load before Wayland). `core.py` removes it from the environment at once, so programs we start (the Dock, apps) don't inherit it; the Dock breaks if they do.
- A value in the user's own dconf hides the system default from `desktop.nix`, so `generate.gtk_accent` also writes the accent and button layout with `dconf write`.
- Fonts: the theme font is Inter. `desktop.nix` maps Apple and web system fonts (Helvetica, system-ui, SF Pro, -apple-system) to it, Menlo and SF Mono to JetBrains Mono, and leaves Arial on Liberation Sans so page layouts hold. Check with `fc-match Helvetica`.
- Settings never opens another app for a setting: Wi-Fi, Bluetooth pairing (a `bluetoothctl` helper process), per-app volume (`wpctl`), external displays (`display.external` → `hl.monitor`) and fingerprints (`fprintd-enroll`) are all inside it.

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

Follow `docs/RECOVERY.md` to select the verified saved generation and restore matching configuration files. The boot menu's keyboard doesn't work on this Mac yet, so don't rely on picking an older generation there.

Commit each working change to git with a short message saying what it does.
