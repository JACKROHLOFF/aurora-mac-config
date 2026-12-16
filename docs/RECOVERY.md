# PoppyOS recovery on the J616

## Get back to the desktop

Use Ctrl+Option+F2 (add fn if needed) for a password-protected text console. Sign in locally with your Linux username and password. The password stays invisible as you type. Use Ctrl+Option+F1 to return, or run `sudo chvt 1` from the console. Log out of any spare text console with `exit` when finished.

If you only switched consoles, you don't need to restart. Save open documents before restarting. The built-in keyboard may be unavailable in GRUB on this machine.

## Identify the active system

```sh
readlink -f /run/booted-system /run/current-system /nix/var/nix/profiles/system
readlink /nix/var/nix/profiles/system
/run/current-system/sw/bin/aurora-desktop doctor
```

The first command prints the booted, active and saved systems in order. Older generations may lack Doctor. A TTY has no desktop connection, so run desktop checks again from the graphical session.

- `./apply.sh build` stages and validates the candidate without publishing it.
- `./apply.sh test` activates the candidate until reboot and **does update** the files in `/etc/nixos`. Reboot to return to the saved boot entry, provided that entry is still the known-good one.
- `./apply.sh boot` changes the next boot. `./apply.sh switch` changes both the running system and the next boot.
- Every deployment past the build step saves a private copy under `/var/backups/poppyos`. Record the printed folder. It contains `nixos/`, `saved` and `active`. Keep the saved system generation until the candidate has passed a cold boot. Do not prune generations during testing.

## Recover from a broken boot candidate or graphical login

From the recovery terminal, inspect the saved generations and the backup taken **before** the failed change. Confirm the target path matches the backup's `saved` file. These commands use generation 11 as an example for this Mac. Substitute the verified generation if it has changed.

```sh
sudo nix-env --profile /nix/var/nix/profiles/system --list-generations
readlink -f /nix/var/nix/profiles/system-11-link
sudo nix-env --profile /nix/var/nix/profiles/system --switch-generation 11
sudo /nix/var/nix/profiles/system/bin/switch-to-configuration boot
```

Only after the boot entry has updated successfully, save work and run `sudo systemctl reboot`. This method avoids restarting a login manager underneath a running desktop. Do not use a blind rollback after a temporary test, which has no new saved generation.

## Recover configuration files

Restoring a generation does not restore edited files, firmware settings, keyrings or fingerprints. If a deployment fails, check its message and compare the backup against the live files before rebuilding. Replace BACKUP with the printed directory.

```sh
sudo diff -qr BACKUP/nixos /etc/nixos
```

The deployment script automatically restores its managed files on an ordinary activation error. If interrupted during publication, preserve the current tree first and restore the affected `mac/`, `owner.nix` and `owner-base.nix` from the same backup. Keep unrelated machine and flake changes. Do not share the owner file, keyrings or backups. A failed activation may have partially changed running services even if the files were restored.

## Recover desktop preferences

The first successful edit migrates the previous repository choices to `~/.config/aurora/settings.json`. The previous validated file is kept beside it as `settings.previous.json`. A malformed file is preserved as `settings.invalid.json` on the next edit. A failed display preview expires after 15 seconds. To reset just display settings from a recovery terminal, run `/run/current-system/sw/bin/aurora-desktop reset display` and sign back into the graphical session.

## Before trying graphical login

Keep the known-good console generation. Run `python3 tests/check_login.py` if Python is available to check collection consistency without reading any items. Check that password recovery works on tty2 and that the current login keyring can be unlocked. Back up keyrings to private protected storage first. Verify existing saved sign-ins. Changing the Secret Service default alone does not migrate their contents. Do not delete the original collection or change aliases until the new one has been verified.

Use `./apply.sh build --graphical-login` to build the separate candidate. Only after checking recovery and keyring readiness, use `./apply.sh boot --graphical-login` for an attended boot. The selected login mode persists in the deployed configuration. The script blocks live activation of this pending transition. If rolling back, restore the prior managed configuration before the next deployment.
