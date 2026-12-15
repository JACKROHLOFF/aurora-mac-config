# Aurora on this MacBook Pro: health report

Checked 15 December 2026, from the running system, without admin rights (nothing was changed).

## The machine

| | |
|---|---|
| Mac | MacBook Pro 16-inch, M4 Pro (board J616s, chip T6040), 24 GB memory, 512 GB SSD |
| System | Aurora NixOS 26.11, minimal profile, Hyprland desktop from `~/aurora-mac-config` |
| Kernel | linux-aurora 7.3.0, GPU driver `aurora` + Mesa 26.3 (OpenGL and Vulkan) |
| Boot chain | Apple iBoot → Aurora Stage 1 (aura 1.0.0b18) → Stage 2 → U-Boot 2026.07 → GRUB → Linux |
| macOS stub | 26.6.2, plus a separate 344 GB APFS container (most likely your full macOS) |
| Aurora version | pinned on 1 Dec 2026, "testing" channel, not updated since |
| Disk | Linux root is encrypted (LUKS); its password is your login password |

## What works

| Part | State |
|---|---|
| Built-in screen | Working (eDP-1), brightness shared with macOS |
| Graphics | Working, hardware-accelerated |
| Wi-Fi | Working, connected; networks and firmware copied from macOS |
| Bluetooth | Working, powered on; pairings copied from macOS |
| Keyboard, trackpad, haptics | Working |
| Keyboard backlight | Working (light sensor control on) |
| Camera | Working (FaceTime HD, with Aurora's noise reduction) |
| Microphones | Working (Aurora's tuned mic filter is active) |
| Video encode/decode | Hardware units present (H.264, VP9, ProRes, JPEG) |
| Battery | Good: 90% of original capacity, 235 cycles |
| Secure Enclave | Working: 20 of 22 checks pass, Touch ID sensor online |
| Thunderbolt / USB-C | Drivers loaded, ports shut down cleanly |
| SD card reader | Driver loaded |
| Services | No failed system or user services |

## What needs attention, most important first

### 1. Touch ID has no fingerprint yet
The sensor is ready, but nothing is enrolled, so the Enclave reports "matching unavailable" at every boot.
**Fix:** Settings → Touch ID → add a finger (or `fprintd-enroll` in a terminal). After that, sudo, the lock screen and password prompts accept your finger. As on a Mac, the first unlock after a restart still needs the password.

### 2. Speakers are quieter than on macOS
Aurora's speaker-protection program (speakerguardd v2) refused to start because its silent self-check failed on this kernel. Your speakers are safe: the kernel's own conservative limit is holding them. They just can't reach macOS loudness.
**Fix:** after the next update (item 6), run `sudo aurora-speaker-upgrade run` once. If it still fails, it is an Aurora bug to report, not something to force.

### 3. One external display controller doesn't start
Of the Mac's display controllers, one (`dcp@602e00000`) times out at every boot ("external display processor unusable"). The built-in screen and another external controller are fine. In practice, **one external monitor should work but a second probably won't** on Linux right now.
**Fix:** none on your side. Check again after updates; report it to Aurora if it persists.

### 4. Sleep has never been tried
Deep sleep is the default and the drivers are ready, but there isn't a single sleep/wake in your logs.
**Do:** close the lid for a few minutes, open it, and check that Wi-Fi, sound, Touch ID and the screen come back. Try it while plugged in and on battery.

### 5. No charge limit
The battery always charges to 100%. If the Mac is mostly plugged in, set `"chargeLimitPercent": 80` in `settings.json` and run `./apply.sh switch`.

### 6. Out of date
Aurora was installed from the 1 Dec snapshot. The fixes for items 2 and 3 will come through updates.
**Do:** `sudo aurora-update` every week or two. It keeps the previous boot files, so a bad update can be undone from the GRUB menu.

### 7. Secure boot is off (optional)
The boot chain is in "dev" mode and doesn't check signatures, which is normal for a test install. If you want macOS-level boot protection later, `aurora-secboot status` shows the next step. Not needed for everyday use.

### Harmless log noise (ignore)
`plymouth-start.service … Refusing` (no boot splash on the minimal profile), `Malformed early option 'earlycon'`, `gkr-pam: unable to locate daemon control file`, the `apple_soc_edac … ni3 source 63` lines, the "M5 Pro deep sleep … skipped" lines (meant for a different Mac), and the Bluetooth "LE Coded PHY" note.

## Booting, as it is today

1. Power on → Apple's startup goes straight to Aurora (no menu unless you hold the power button).
2. GRUB menu waits a few seconds (NixOS default 5 s; check with `sudo grep timeout /boot/grub/grub.cfg`).
3. **Disk password prompt.** The 38 s "initrd" time in the boot stats is mostly this prompt waiting for you; the machine itself boots in about 10 s.
4. **Text login: type your user name, then the same password again.** In the restart before this one, the user name was mistyped three times ("user unknown") and the Mac was forced off with the power button.
5. Hyprland starts.

So you type the same password twice, plus your user name, every boot.

## Easier booting

### A. One password, straight to the desktop (recommended)
This is what macOS does with FileVault: the disk password *is* the login. Your disk password already equals your login password, so the text login in step 4 adds nothing. Turning on automatic login on the first screen removes it:

```nix
# ~/aurora-mac-config/nixos/mac.nix
services.getty.autologinUser = "jrohloff";
```

then `~/aurora-mac-config/apply.sh switch`.

- Still protected: nobody gets in without the disk password, and the lock screen covers sleep and walking away.
- One catch: the password keyring (which keeps Chrome and Claude signed in) is unlocked by typing your password at login. With automatic login it will ask for that password once per boot. Giving the keyring an empty password avoids that and is reasonable here, since the whole disk is already encrypted.
- Optional extra: setting GRUB's wait to 1 second (`boot.loader.timeout = 1;`) shaves a few more seconds while keeping the menu for undoing a bad update.

### B. "Boot from a macOS profile": what's possible
- **Choosing between macOS and Aurora:** hold the power button at startup to get Apple's boot picker. To change which one starts by default, use macOS System Settings → General → Startup Disk, or from Aurora `sudo aurora-bless --list-volumes` and `sudo aurora-bless --set-boot <name>`. To restart into macOS just once: `sudo aurora-bless --set-boot-macos --next`, then restart.
- **Signing into Aurora with your macOS account or password:** not possible. macOS keeps its accounts inside its own encrypted volume, and Aurora can't use them. Aurora already copies your Wi-Fi networks, Bluetooth pairings and screen brightness from macOS. Option A gives you the same "one password and you're in" result.
- **Unlocking the disk with Touch ID, or tying it to the Mac's Secure Enclave:** Aurora has an opt-in feature for this (`aurora.sepLuks`, the FileVault model). Today it is experimental and adds risk to the disk unlock. Wait until it is on the stable channel; option A gives most of the benefit now.
- **Running Aurora inside macOS (in a virtual machine):** that would be a different install with none of the Mac hardware support above. Not recommended.
