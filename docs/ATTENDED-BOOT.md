# One attended boot on the J616

Start in the current Hyprland desktop. Keep the charger connected. The goal is to check the 80% policy across the same cold boot that first runs ReGreet, then restore **No limit**. This procedure leaves the original keyring available for recovery. Never paste passwords, backup phrases, keyring files or screenshots of saved entries into chat.

## 1. Keep a way back

Save work. Keep the [tty2 recovery instructions](RECOVERY.md) accessible on another device. Ctrl+Option+F2 and password login worked on this Mac. Check that generation 11 is still the known good console system. Record the recovery folder printed by each deployment. Keep these generations until the tests pass.

```bash
cd ~/aurora-mac-config
readlink -f /run/booted-system /run/current-system /nix/var/nix/profiles/system
readlink /nix/var/nix/profiles/system
./apply.sh test && ./apply.sh build --graphical-login
```

Run this pair only once per candidate. The first command updates the managed configuration and activates the console version temporarily. The second builds ReGreet using the real owner configuration. Neither changes the boot default. Stop on any error.

```bash
export PATH=/run/current-system/sw/bin:$PATH
aurora-desktop doctor
aurora-battery-bench charge
```

Resolve Doctor failures first. Separate keyrings are expected at this point. The baseline is AC connected, UPower disabled, hardware start/end 100/100. The profile field can show 75/80 even when disabled. If the starting policy differs, stop and check before changing it.

## 2. Protect the old keyring and select Login

1. Check access to recovery codes and account sign-ins first. Some locally encrypted browser data may still depend on the old collection. Keep the original browser profiles. Close apps using saved credentials, including Chrome, Claude, Antigravity and Codex. Keep this guide open in a terminal with `less ~/aurora-mac-config/docs/ATTENDED-BOOT.md`.
2. Run `/run/current-system/sw/bin/poppyos-keyring-backup` in a private terminal as your normal user. Use a strong, distinct [age](https://github.com/FiloSottile/age) passphrase and store it securely offline. Enter it again when asked to decrypt. Wait for **Verified encrypted backup**. The tool streams the complete keyring directory through encryption and compares the decrypted archive with a fresh snapshot. It saves only ciphertext and its checksum in a private folder under `~/.local/state/poppyos/keyring-backups/`. Keep a protected copy on separate storage if available. A failed attempt has no verification receipt. Stop if verification fails.
3. Open **Passwords and Keys** with `/run/current-system/sw/bin/seahorse`. Under Passwords, [lock](https://help.gnome.org/seahorse/keyring-lock.html) **Login** and unlock it with the Linux account password. If necessary, use [Change Password](https://help.gnome.org/seahorse/keyring-update-password.html) with the known existing keyring password and repeat the lock and unlock test. Stop if you cannot unlock it. Keep existing Login entries.
4. Protect **Default Keyring** with its own strong, separate password if currently unprotected. Verify you can lock and unlock it. In the sidebar, right-click **Login** and choose [Set as default](https://help.gnome.org/seahorse/keyring-change-default.html). Lock **Default Keyring** again. Leave **Login** unlocked. Close Passwords and Keys. Keep both collections. Do not copy entries or edit the files.
5. Run `/run/current-system/sw/bin/poppyos-login-check`. Stop if Login is not the unlocked default or the old collection is missing or unlocked. The check reads only alias and lock metadata. Leave the affected apps closed until after the boot.

## 3. Stage a single cold boot

Run from the active desktop, as the owner. The limit is temporary for this test but persists independently of NixOS generations. Use the restoration step below whenever abandoning or finishing the cycle.

```bash
cd ~/aurora-mac-config
export PATH=/run/current-system/sw/bin:$PATH
aurora-desktop set battery.chargeLimitPercent 80 &&
  aurora-battery-bench charge &&
  ./apply.sh boot --graphical-login
```

Expect enabled true and start/end 75/80. A full battery can remain above 80%. Do not force a discharge. Before sudo, the first graphical boot checks the encrypted backup receipt, keyrings, Doctor, saved setting and controller readings. It records the boot ID in the owner's state directory. If anything fails, stop, restore No limit and check the saved system and deployment backup. Do not reboot into an uncertain generation.

After success, record the new backup directory and save work. Shut down normally and power the Mac back on while present. The staged generation is already the boot default. No additional switch is needed.

## 4. Check login and persistence

- [ ] Disk unlock leads to ReGreet without showing the desktop. Check the pointer, try one incorrect password, then sign in with the correct Linux password and select Hyprland. Expect one desktop and no second keyring password prompt.
- [ ] Before manually unlocking any keyring or reopening apps, run the following. The check requires a changed boot ID, matching booted, active and saved generations, running greetd, the expected keyrings and 75/80. It cannot distinguish a warm restart from a cold boot or prove how Login unlocked.

```bash
/run/current-system/sw/bin/poppyos-login-check post-boot
/run/current-system/sw/bin/aurora-desktop doctor
/run/current-system/sw/bin/aurora-battery-bench charge
```

- [ ] Check password recovery on tty2 and return with Ctrl+Option+F1 or `sudo chvt 1`. Test manual lock with password, Touch ID after password rearm, idle lock and lid sleep. Confirm wake never exposes an unlocked frame. Check any external display again after wake.
- [ ] Open affected apps individually and sign in again. Cancel unexpected prompts for the old collection. If an app requires its old key, stop and use the recovery notes before changing any profile. Confirm sign-ins survive app relaunch and a logout and login. Recheck `poppyos-login-check`. Logout should return to ReGreet. Check session crash recovery separately in a disposable session with no unsaved work.

## 5. Observe the physical cycle and restore No limit

After the post-boot check passes, run the guided cycle in a terminal and follow its prompts.

```bash
cd ~/aurora-mac-config && ./tests/attended-charge.sh
```

It samples every 30 seconds. Wait for a reading after each power change. It restores No limit after five consecutive cutoff readings or if you press Ctrl+C during the limited phase. Keep the terminal open. If the initial check fails, the process is killed or power is lost, use the restoration commands below. The script cannot verify what you saw on the lock screen. Save the observations with their times in [HARDWARE.md](HARDWARE.md). For a single read-only sample, run `aurora-battery-bench charge`.

- [ ] Disconnect and reconnect AC. The ac field should go from 1 to 0 and back to 1. Check that UPower stays enabled and start/end stay 75/80.
- [ ] Compare readings before and after closing the lid and waking. Confirm suspend_count increased, the lock worked and 75/80 survived.
- [ ] Use the Mac normally on battery until below 75%. Reconnect AC and confirm Charging and rising capacity. Watch for charging to stop near 80% while AC stays connected. Confirm capacity levels off across repeated readings. An already-full battery, a stale percentage or a threshold readback alone cannot establish this.
- [ ] **Restore No limit** when done or if interrupted. Confirm enabled false, start/end 100/100 and the saved value null. Near 80%, confirm normal charging resumes and eventually exceeds the cap. At 100% the battery can remain Full.

```bash
/run/current-system/sw/bin/aurora-desktop set battery.chargeLimitPercent null
/run/current-system/sw/bin/aurora-desktop get battery.chargeLimitPercent
/run/current-system/sw/bin/aurora-battery-bench charge
```

## If a check fails

Keep the archive and both keyrings. For keyring rollback, close affected apps, unlock the old collection privately and set **Default Keyring** as default in Passwords and Keys. This preserves new entries in Login. A second unlock prompt can return. Leave the backup encrypted. If the live files are damaged, use an offline recovery session with the owner's keyring daemon stopped. Preserve the current directory, verify the chosen archive against its receipt, then decrypt into a new private staging directory before restoring the complete set. Avoid overwriting live files.

If the desktop command is unavailable, an active local session can request No limit directly through UPower. This fallback changes the controller policy only. Repeat the normal restoration above once the new desktop tools are available to sync preferences.

```bash
busctl --system call org.freedesktop.UPower /org/freedesktop/UPower/devices/battery_macsmc_battery org.freedesktop.UPower.Device EnableChargeThreshold b false
cat /sys/class/power_supply/macsmc-battery/charge_control_{start,end}_threshold
```

For a failed greeter use the [generation rollback](RECOVERY.md#recover-from-a-broken-boot-candidate-or-graphical-login) on tty2. Restore the managed config from the backup printed by the **boot** deployment before applying updates. Its console copy of `mac/` has no `graphical-login.enabled` marker. A generation rollback alone leaves the marker, keyring selection and UPower state in place.
