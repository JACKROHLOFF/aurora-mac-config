# PoppyOS plan

PoppyOS is this repository's desktop, apps and tweaks, renamed and packaged so it
can be installed on its own, with Aurora still underneath doing the hardware work.

## The one rule that keeps Aurora updates safe

PoppyOS never edits or copies Aurora's files. It is a layer that sits on top:

```
Aurora (kernel, drivers, Touch ID, speakers, Wi-Fi, boot chain)   ← updates from Aurora
  └─ PoppyOS (name, logo, boot splash, desktop, apps, setup, lock screen)   ← updates from this repo
```

- This repository becomes the **PoppyOS flake**. It lists Aurora as an input and
  exports one module that switches the PoppyOS layer on.
- Every change to Aurora's behaviour goes through a NixOS setting (for example
  `system.nixos.distroName = "PoppyOS"` or `boot.plymouth.theme = "poppyos"`), never a patch to
  Aurora's source. When Aurora updates, our settings still apply on top.
- `poppy-update` updates both: PoppyOS from this repo, then Aurora through
  Aurora's own `aurora-update`. That keeps Aurora's safety check, which only accepts commits from
  Aurora's reviewed main branch.
- Before any update is offered, a check builds PoppyOS against Aurora's newest
  channel. If Aurora changed something we rely on, the check fails here, not on the Mac.

Aurora and its installer are MIT-licensed. Rebranding is allowed if the licence
and a "Built on Aurora" credit stay. That credit goes on the About page and in the README, not in the
everyday interface.

## What "no Nix, no minimal" means on screen

| Where you'd see it now | PoppyOS |
|---|---|
| About page, system info (`NixOS 26.11 (Zokor)`) | `PoppyOS 1.0`, poppy logo |
| Boot menu entries (`NixOS - Configuration 42`) | `PoppyOS` |
| Boot splash: Aurora logo plus NixOS snowflake at the bottom | Poppy logo only |
| Disk password screen | Poppy logo, password box under it |
| First-boot text wizard on a black screen ("minimal" profile) | A graphical **Welcome to PoppyOS** screen |
| `aurora-desktop`, `aurora-settings` and other app names | `poppy-desktop`, `poppy-settings`… |
| Apple logo in the menu bar, "About This Mac" | Poppy in the menu bar, "About PoppyOS" |

Commands like `nixos-rebuild` still run underneath; you just never see them.

## Phases

Each phase works on its own and is committed before the next starts.

1. **Rebrand this Mac.**
   - Name and system identity, PoppyOS logo files (menu-bar glyph, app icon, About), the new wallpaper and poppy accent colour.
   - A Plymouth boot splash and disk-unlock screen with the poppy.
   - The poppy logo in the bootloader's own logo (aura Stage 2), so the logo doesn't change between power-on and the splash.
2. **Rename the apps** from `aurora-*` to `poppy-*`. Saved settings move over by themselves.
3. **Mac-style lock screen**:
   - blurred wallpaper, big clock, your picture and name, a password box, and Touch ID;
   - it locks on sleep, on lid close, when idle, and with ⌃⌘Q;
   - it replaces today's plain swaylock and uses the same theme as everything else.
4. **Welcome to PoppyOS (first boot)**:
   - on a new install, the Mac starts straight into a full-screen setup: language and keyboard, Wi-Fi, your name and picture, admin password (Touch ID optional);
   - it plugs into Aurora's own first-boot step, so that password also unlocks the encrypted disk;
   - when you finish, it drops you straight into the desktop.
5. **The PoppyOS flake and `poppy-update`**. This repo turns into the installable flake described above, and this Mac switches to it.
6. **The installer.** It comes in two steps:
   - **6a. PoppyOS system image**, built from the flake with Aurora's own image script. Images go on GitHub Releases.
   - **6b. PoppyOS Installer app for macOS.** Aurora's installer supports "flavours": the same app with its own name, colours, artwork and list of systems. The Omarchy Mac Installer is made this way. A PoppyOS flavour shows only PoppyOS.

## Things that need you, or cost money

- **`sudo`**: phases 1 to 5 each end with you running `./apply.sh`.
- **The installer app (6b) is built on macOS** with Xcode and Swift 6.2, not from Linux. To run on other
  people's Macs without security warnings, and to install its disk helper, it must be signed and
  notarized. That needs an Apple Developer account ($99 a year).
- **The very first logo at power-on (aura Stage 1)** is written by the installer when the Mac is set up.
  On this Mac it stays the Aurora logo for under a second until a reinstall. Everything after that is the poppy.

## Branding files

`nixos/branding/` holds the logo, `nixos/wallpapers/wildflowers.jpg` the wallpaper (3456×2234, the screen's own size; `@2x/` has a 6912×4468 copy for bigger screens):

- `poppy-logo.svg`: the flat orange poppy, traced from the owner's drawing (`poppy-drawing-original.png`). Every icon and the boot logo come from it.
- `poppy-logo.png`: the same at 1024×1024, for About.
- `poppy-glyph.svg`: the same shape in one colour for the menu bar, which draws it in the accent colour.
- `poppy-logo-original.webp`, `poppyos-logo-wordmark.jpg`: the earlier gradient originals as supplied.

## Progress

- Phase 1 (rebrand this Mac): done in `nixos/branding.nix`.
  - Name and version: `/etc/os-release` says PoppyOS 1.0.
  - The poppy in the bootloader (Stage 2), on the boot splash and on the disk password screen.
  - The menu-bar poppy, the About header, "About PoppyOS" in the menu, and "Focus Stereo" (formerly "Aurora Focus Stereo").
  - The flat poppy redrawn from the owner's drawing, and Wildflowers as the only wallpaper.
- Phase 3 (lock screen): a first version is in: hyprlock with the wallpaper, the name and a password field (and Touch ID). Still to do: the clock, picture, and ⌃⌘Q / lid-close checks.
