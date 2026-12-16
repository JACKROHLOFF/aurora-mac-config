# PoppyOS integration and verification plan

Target the 16-inch M4 Pro MacBook Pro (J616), Aurora NixOS Minimal, Hyprland 0.57.1 and the existing Aurora desktop tools. This is a living plan updated with real-world debug findings and groundwork from the December 15 verification passes. Repeat the relevant check on the candidate system before closing each issue.

## Rollout status after the security test

The [recovery guide](RECOVERY.md) supersedes the old rollback notes below. The investigation that follows describes the pre-activation system.

| Milestone | Evidence and remaining work |
|---|---|
| Recovery | Verified console login on tty2 and reboot back to saved generation 11. Full backup created before testing. |
| Safe activation | The real test build succeeded. The staging, failure recovery and battery tests pass against disposable files. Verify charge changes on the battery controller separately. |
| Polkit and PAM | The watcher ran and the generated locker PAM rules passed verification on the J616. A private D-Bus test verified recovery from rapid owner changes. Exercise an independent Polkit restart on the Mac. |
| Session lock | Confirmed a lock and successful authentication. Enrollment is present. Record password fallback, fingerprint unlock and lid tests separately. |
| Login | Separate opt-in ReGreet build. The pinned greetd PAM stack delegates to login. Demo uses a simulated account. Test keyring recovery before any attended boot. |
| Reliability | Seven desktop units are running on the J616. Launchpad recovered automatically and the 15-second display timeout worked at the existing scale. Test an external layout and a real preference change. |
| Later work | Keep hardware baselines, rendering changes, Settings redesign, package installation, Overview and upstream updates separate from these tests. |

Run `bash tests/check_system.sh` to exercise both candidate configurations using a stand-in owner. The deployment script uses the actual owner configuration on the Mac. Record any physical test in [HARDWARE.md](HARDWARE.md).

## 0. Verified Dec 15 debug baseline & groundwork completed

### Live system snapshot (before applying groundwork)
- **Aurora flake lock**: `29260732233e99bac1af5b49495b5e1391c05371` (`channel-testing`; 10 commits ahead of `channel-testing` `7c56fed1`, 348 commits behind `main` `ff102eb8`).
- **Generations**: Booted & saved `system-11-link` (`/nix/store/3599n4nmvk0s48rc27rdx2836qvsgdi2-nixos-system-jOS-26.11.20261103.1d06008`); active via `./apply.sh test` (`/nix/store/aw91fnmy01fjja4sq5d95s79zgv2rlr3-nixos-system-jOS-26.11.20261103.1d06008`).
- **Recovery note**: The GRUB boot menu keyboard does not yet work on J616; recovery relies on a working TTY (`Ctrl+Alt+F2`) + `sudo nixos-rebuild switch --rollback` and keeping a known-good saved generation before any `boot`/`switch`.

### Groundwork & obvious bugs already fixed and tested in `~/aurora-mac-config` (needs `./apply.sh` to activate)
1. **Added `aurora-desktop doctor [--json]`** (`nixos/aurora-apps/aurora/doctor.py`, wired in `desktop.py`, tested in `tests/check_doctor.py` and verified live). Reports `available`, `active`, `failed`, and `untested` separately, detects stale running apps/daemons and stale `hyprpolkitagent` registrations, parses sleep durations/wake records, and strictly excludes window titles, credentials, and fingerprint names/templates.
2. **Fixed Nix wrapper environment pollution & stale `aurora-launchpad`** (`core.py`, `desktop.py`, `launchpad.py`, `icons.py`, `apply.sh`). Previously, apps launched from Launchpad/Dock/Settings inherited stale `/nix/store/<old-aurora-apps>/bin`, `XDG_DATA_DIRS`, `PYTHONPATH`, and mixed GTK3/GTK4 `GI_TYPELIB_PATH` before `/run/current-system/sw/bin`, causing `apply.sh` to respawn an older `aurora-launchpad` (`3p0x3c...` instead of `sjp2gs...`). Added `core.clean_env()` and `core.launch_context()`, and updated `apply.sh` to wait for exit and launch `/run/current-system/sw/bin/aurora-launchpad` explicitly (plus stop stale `aurora-volume` and restart `hyprpolkitagent.service`).
3. **Fixed `apply.sh build` mutating `/etc/nixos` & `0600` asset permission** (`apply.sh`, `nixos/branding/poppy-drawing-original.png`). `build` mode now stages in a temporary root-owned directory (cleaned on exit) without touching `/etc/nixos`, strips `__pycache__`, and ensures world-readable permissions on `mac/`; `poppy-drawing-original.png` was fixed from `0600` to `0644` (previously broke non-root `nix eval /etc/nixos`).
4. **Fixed lock cursor, empty-enrollment fprintd claim, and compositor-confirmed lock readiness** (`generate.py`, `desktop.py`). Set `hide_cursor = false`, gated `hyprlock`'s `fingerprint.enabled` on `core.enrolled_fingerprints() is True` (fixing `hyprlock` claiming and holding `/net/reactivated/Fprint/Device/0` with `NoEnrolledPrints`), serialized `aurora-desktop lock` with `fcntl.flock`, and replaced the fixed 600 ms sleep with a bounded wait (4 s) on `hyprlock`'s compositor-confirmed `onLockLocked called` (`ext_session_lock_v1.locked`, written to `lock.log` to avoid `SIGPIPE`) plus verified `swaylock` fallback.
5. **Hardened Touch ID Settings UI** (`settings.py`, `core.py`). Serialized fingerprint operations (`_fprint_busy`), added cancellable interactive `pkcheck` pre-auth before claiming the sensor, replaced hardcoded `/ 10` progress with dynamic `num-enroll-stages` from `fprintd` D-Bus (**37 stages on J616**), and classified `cancelled`, `no-agent`, `busy`, `unavailable`, `duplicate`, `full`, and `denied` without ever deleting prints on error.
6. **Fixed desktop/audio/theme bugs**:
   - Filtered internal PipeWire dummy hold sink (`Audio/Sink/Internal` / `sgv2.hold.j616` `"speaker protection hold"`) out of `core.wpctl_nodes("Sinks")` so Sound Settings and the Sound Menu cannot route audio to `/dev/null`.
   - Fixed `generate.py:gtk_accent()` mapping Poppy Orange `#fab387` to GNOME `pink` instead of `orange` (now maps built-in presets directly and custom hex colors by HSV hue).
   - Fixed `settings.py:_colour_row()` parameter shadowing bug (`def automatic(_b):` hid `automatic=False` on `"Second colour"`), defensive `df` parsing in `page_about`, rotated monitor dimensions in `desktop._screen()` / `popup.dock_launcher()`, atomic `zoomed.json` writes, null-safe `hide-others`, `volume.py` `None` monitor guard, and stopping stale `aurora-volume` on theme refresh.

### Aurora Minimal vs KDE vs GNOME parity matrix (audited from locked `29260732` modules & `/etc/aurora/parity.json`)
Shared across all three profiles (`aurora.nix` / `platform.nix`): `sep`, `fprintd`, `speakerguardd-v2`, `aurora-speaker-upgrade`, `kbd-light` + `aurora-display-light`, `panel-nits`, `camera-denoise`, `aurora-power-defaults`, `libvaV4l2RequestAvd`, `flatpak-gl`, `fex-mesa`, `btsync`, `wifisync`, `wake-for-network`, `alsa-utils` skip-locked-controls, `aurora-pipewire`.

| Difference in Minimal vs KDE/GNOME | Type | Status / Action |
|---|---|---|
| `services.power-profiles-daemon.enable` omitted | Service | **Fixed in pending `mac.nix` & live-verified** (`ppd`, `aurora-power-budget`, `aurora-power-modes` all active and agreeing). |
| `aurora-speaker-upgrade.path` lacked `speakerguardd-v2` + `pipewire` | Service | **Fixed in pending `mac.nix` & live-verified** (`speakerguardd-v2` + session helper active with AID35 tuning). |
| `pam_aurora_touchid.so` only injected into `sudo`, `polkit-1`, `login`, `kde` (`modules/sep.nix`) | OS auth / PAM | **Open (OS-level)** — missing from `/etc/pam.d/hyprlock`, `swaylock`, and future `greetd`. Must be added so password unlock/login re-arms Touch ID after boot or lockout. |
| `aurora-display-light` user service (`modules/kbd-light.nix`) | Service + UI | **Already active in Minimal** (reads `~/.config/aurora-display-lightrc`). Expose Settings controls for it instead of writing a competing auto-brightness daemon. |
| Plasma `powerdevilrc` / GNOME `XF86LaunchA` overview binding | Desktop control | Map `XF86LaunchA` (F3 Mission Control) to PoppyOS Overview in `hyprland.lua`; keep logind `HandlePowerKey=suspend`. |
| `programs.firefox.enable` omitted | App | Intentional (PoppyOS ships Google Chrome). |
| `gnome-initial-setup` / `plasma-setup` omitted | First-boot UI | Deferred to PoppyOS Phase 4 graphical welcome flow. |

---

## 1. Establish a repeatable baseline

- Preserve the working tree, including the pending battery, audio, packaging, hardware, and groundwork changes. Record `aurora-desktop doctor --json` before and after every rollout gate.
- Reuse `aurora.doctor.collect()` directly in Settings → General → Hardware. Keep window titles, credentials, and fingerprint data excluded.
- Keep the existing Aurora pin (`29260732`) while fixing session and boot issues. Recheck the [upstream comparison](https://github.com/aurora-silicon/nixos-aurora/compare/29260732233e99bac1af5b49495b5e1391c05371...ff102eb81ea22b6bb57c04ef8780392dfcc89022) before a separate hardware update candidate.
- Work in small reversible changes. Run the built-in `nix-build` checks (`check_retina`, `check_deskfiles`, `check_battery`, `check_desktop`, `check_doctor`) plus offline NixOS evaluation (`owner-base.nix` stand-in) before asking the owner to run `./apply.sh`. Back up `/etc/nixos` and `/etc/nixos/flake.lock` before rollout stage 1. A generation rollback alone does not restore edited files or persistent device state.

## 2. Repair authentication and startup first

### Touch ID enrollment

**Root cause confirmed live (Dec 15)**: Every `nixos-rebuild test`/`switch` changes `system-path` in `polkit.service`'s `X-Restart-Triggers` and restarts `polkitd`. `hyprpolkitagent` v0.2.0 (`src/core/Agent.cpp` / `PolkitListener.cpp`) registers once at startup and never watches D-Bus `NameOwnerChanged` for `org.freedesktop.PolicyKit1`, leaving the session with no registered agent (`pkcheck --allow-user-interaction` failed with `Authorization requires authentication but no agent is available.`, exit 2). Restarting `hyprpolkitagent.service` immediately restored registration (`registered polkit agent for session 1`). Additionally, `hyprlock` was claiming and holding `/net/reactivated/Fprint/Device/0` even with 0 prints enrolled (`AlreadyInUse`), and J616 requires **37** enroll stages (`num-enroll-stages = 37`), not 10.

1. **Apply groundwork & verify prompt**: After `./apply.sh`, run one interactive `pkcheck --allow-user-interaction --action-id net.reactivated.fprint.device.enroll --process $$` and enroll via Settings → Touch ID. Test cancellation without a retry loop.
2. **Permanent OS-level Polkit re-registration fix**: `apply.sh` now restarts `hyprpolkitagent.service` as an immediate workaround, and `aurora-desktop doctor` detects stale agents. For a permanent fix (covering any `polkit.service` restart outside `apply.sh`), either patch `hyprpolkitagent` v0.2.0 (`PolkitListener.cpp`) via `overrideAttrs` to subscribe to `org.freedesktop.DBus` `NameOwnerChanged` for `org.freedesktop.PolicyKit1` and re-register when `new_owner` is non-empty, or add a lightweight `graphical-session.target` D-Bus monitor that restarts `hyprpolkitagent.service` on owner change. Keep a single agent per graphical session. Test after a rebuild and fresh login.
3. **Verify enrollment & individual removal**: Settings now runs a cancellable interactive `pkcheck` pre-auth before claiming the sensor, serializes operations, reads `num-enroll-stages` dynamically (37), and distinguishes error states without deleting prints. Verify whether Aurora's patched `fprintd` supports `.DeleteEnrolledFinger` (method is exposed on `/net/reactivated/Fprint/Device/0`) cleanly with SEP before adding per-finger removal to Settings. Retain self-authentication policy and Aurora's patched fingerprint stack (`auroraNoEnrollGc`).

**Pass when** the owner can add and verify a print (37 stages), cancel and retry, unlock with the enrolled finger, and use a password after a failed scan. Repeat after a rebuild and reboot. The owner performs biometric and password input.

### Session lock and cold boot

**Verified live (Dec 15)**: `cursor:inactive_timeout` is `0.0` (no independent Hyprland cursor timeout); `hide_cursor = true` in `generate.py` was the sole cause of the invisible cursor and is now patched to `false`. `hyprlock` v0.9.7 logs `onLockLocked called` on `ext_session_lock_v1.locked` (~120 ms), which `desktop.py:lock()` now waits on with `fcntl.flock` serialization and verified `swaylock` fallback. **Two critical OS-level findings must be handled by the heavier agent**:
- `/etc/pam.d/hyprlock` (and `swaylock`, and future `greetd`) **lack `pam_aurora_touchid.so`** (`aurora-touchid-rearm`), so password unlock/login cannot satisfy `require_password_after_boot = yes` or clear Touch ID lockout.
- `~/.local/share/keyrings/default` currently selects `"Default Keyring"` (unencrypted) alongside `login.keyring`; migrating to `greetd` + `pam_gnome_keyring` must reconcile existing Chrome/Claude/Antigravity secrets without breaking sign-ins.

- **PAM Touch ID rearm (OS-level)**: Wire `pam_aurora_touchid.so` (same `unix.control` + `aurora-touchid-rearm` + `aurora-touchid-rearm-done` rule structure as `aurora/modules/sep.nix` lines 66–85) into `security.pam.services.hyprlock`, `swaylock`, and `greetd`. Keep `security.pam.services.hyprlock.fprintAuth = false` so Hyprlock's direct D-Bus fingerprint path stays parallel to PAM password entry. Test password-based recovery from post-boot lock and Aurora fingerprint lockout.
- **Lock screen visual polish**: Share a visual specification (wallpaper with packaged `wildflowers.jpg` fallback, name, avatar, clock, password field, visible cursor) between Hyprlock and the graphical greeter. Test `swayidle` + logind lid-close inhibitor deadline separately; cancel desktop-initiated sleep if `aurora-desktop lock` exits non-zero. (Optionally upgrade from log polling to Hyprland's native `hyprland_lock_notifier_v1` protocol if desired.)
- **Graphical login (`greetd`, separate boot stage)**: Replace `services.getty.autologinUser` + `environment.loginShellInit` `start-hyprland` together with `greetd` (pinned nixpkgs ships `greetd 0.10.3`, `regreet`, `gtkgreet`, `wlgreet`, `tuigreet`, `greetd-mini-wl-greeter`), an unprivileged Wayland greeter, and one authenticated Hyprland session. Configure `security.pam.services.greetd.enableGnomeKeyring = true` + `pam_aurora_touchid.so`, migrate/verify `login.keyring` vs `Default_Keyring.keyring`, publish greeter assets explicitly (no `/home` read), and retain a password-protected recovery TTY (`tty2`–`tty6`).
- Test the greeter in isolation before changing boot. Stage with `./apply.sh boot` only after verifying rollback access and retaining the previous working boot entry (`system-11-link` or newer verified generation).

**Pass when** a cold boot shows disk unlock followed by graphical login without exposing the desktop. Verify wrong password, correct password, keyring unlock, Touch ID rearm after cold boot, logout, session crash, manual lock, idle lock, lid close, resume and external monitor reconnect. The pointer must be visible and usable, and no unlocked frame may appear on wake.

## 3. Fix rendering and window controls together

### Establish a native rendering baseline

- **Verified live (Dec 15)**: Codex (`class='chatgpt'`, `/nix/store/b24283vi...-codex-desktop-26.1212.32238`) is now running on **native Wayland** (`4 Wayland, 0 XWayland`: `chatgpt`, `org.gnome.Nautilus`, `google-chrome`, `antigravity`), with GPU `/dev/dri/renderD128`.
- **Remaining polish**:
  - `chatgpt.desktop` lacks `StartupWMClass=chatgpt` (add in `codex-desktop-package.nix` so Dock/Launchpad/app-name matching stays reliable, and add `--enable-wayland-ime` to match `claude-desktop-package.nix`).
  - Launching Codex from the Dock passes `--ozone-platform=wayland` twice (`dock-aurora.go` -> `aurora-desktop retina` plus `codex-desktop`'s own wrapper); skip adding the flag in `retina.py` when the wrapper already pins it or keep idempotent.
  - Verify text sharpness, zoom, GPU process, and font rendering on built-in 2× and an external display across Dock, Launchpad, and file associations. Keep hardware acceleration and sandboxing enabled.
  - `aurora-desktop doctor` already reports stale running apps/daemons after activation (`stale_processes`); surface this in a non-intrusive post-apply summary or Settings notice offering a controlled restart without auto-closing apps.

### One set of controls per window

- **Remove shipped orange override**: Change `"appearance.colors.titleBar"` in `nixos/settings.json` from `"ffbe6f"` to `null` (preserving unrelated custom colors like accent `fab387`), restoring the compact theme-derived `mantle` (`#181825`) bar. Use one shared decoration policy for both overlapping and tiled windows.
- **Confirmed duplicate-control root cause (Screenshot 2)**: Chrome (`browser.custom_chrome_frame = false`) and Nautilus (dconf `button-layout = ':'`) cleanly yield to Hyprbars. Electron/custom-header apps (`chatgpt`, `com.anthropic.Claude`, `antigravity`) draw their own frameless HTML window controls (`_ □ ×`) and ignore `button-layout`, so attaching Hyprbar duplicates controls.
  - Respect negotiated decoration mode / application preferences where detectable, and add tested per-app policy defaults (`Auto`, `App header`, `System title bar`) matched by stable Wayland `class` / XWayland class (defaulting `dev.aurora.*`, `com.anthropic.Claude`, `chatgpt`, and `antigravity` to `App header` unless overridden, while keeping Chrome/Nautilus/foot on `System title bar`). Never remove the only usable controls.
- **Exact Hyprbars v0.57.0 patch recipe (verified against `hyprwm/hyprland-plugins` tag `v0.57.0`, `hyprbars/barDeco.cpp`)**:
  - Installed `hyprbars` 0.57.0 already has `plugin:hyprbars:buttons_on_hover` (`m_bBarHovered` in `onMouseMove`, `renderBarButtons`, `renderBarButtonsText`), but it hides buttons whenever the cursor leaves the bar (even on the active window) and does not gate `doButtonPress`.
  - Patch `hyprbars/barDeco.cpp` via `pkgs.hyprlandPlugins.hyprbars.overrideAttrs`: introduce `shouldShowButtons()` returning `(PWINDOW == Desktop::focusState()->window()) || m_bBarHovered` when hover-reveal is enabled, gate `renderBarButtons`, `renderBarButtonsText`, **and** `doButtonPress` on `shouldShowButtons()`, and call `damageEntire()` when window focus changes (`Event::bus()->m_events.window.active`). `onMouseButton` already calls `Desktop::focusState()->fullWindowFocus(PWINDOW, ...)` before `doButtonPress`, so actions target the hovered window; verify dragging, double-click zoom, shortcuts, Dock restoration, and reloads do not duplicate buttons. Leave app-owned controls under the app's control.
- Test Chrome, Codex, Claude, Antigravity, Files, foot, Settings, a Qt app, and a newly installed app across active, inactive, hover, fullscreen, modal, tiled, minimized, and restored states against Screenshots 1 & 2.

### Menu placement

- **Exact Waybar v0.15.0 patch recipe (verified against `Alexays/Waybar` tag `0.15.0`, `src/AModule.cpp`)**:
  - In `AModule::handleUserEvent()` (`src/AModule.cpp` lines 156–205), right before spawning the configured `on-click` command, read `event_box_.get_allocation()` (`x, y, width, height` in logical bar coordinates) and the bar's output name (`bar_.output->name`), and export `WAYBAR_WIDGET_X`, `WAYBAR_WIDGET_Y`, `WAYBAR_WIDGET_W`, `WAYBAR_WIDGET_H`, `WAYBAR_OUTPUT` in the child environment (via `pkgs.waybar.overrideAttrs`).
  - Update `aurora-controlcenter` (`controlcenter.py` + `popup.py`) to accept `--anchor-rect X,Y,W,H` / read those `WAYBAR_WIDGET_*` env vars when invoked from Waybar, computing the widget's bottom midpoint `(monitor.x + x + w/2, monitor.y + barHeight + gap)` with `top-center` placement (clamping the card inside usable screen bounds while preserving the animation origin at the widget midpoint). Fall back to `popup.bar_pointer()` for legacy callers.
- Apply the same geometry to `--app-menu`, `--wifi`, `--bluetooth`, `--sound`, and `--menu`. Clicking left, center, or right of a label must produce identical placement. Test long app names, screen edges, the notch, mixed scaling, and secondary displays against Screenshot 3.

## 4. Add a guided ARM64 application installer

Register a file handler for Debian packages (`.deb`) and expose installed apps in General → Applications. Prefer an equivalent trusted native package when available. Otherwise offer a reproducible Nix build for compatible user-space desktop apps. A universal converter cannot infer every Debian service, dependency, or graphics requirement.

1. Inspect the local archive without executing its contents (`ar`/`dpkg-deb --info` & `--contents`). Show source, SHA-256 hash, architecture, version, verification status, and compatibility before installation. Accept ARM64 desktop payloads. Explain unsupported Intel (`amd64`) packages, privileged helpers, required maintainer scripts, kernel components, and unresolved dependencies.
2. Build from a fixed local input using reviewed Nix templates modeled on `claude-desktop-package.nix` and `codex-desktop-package.nix` (isolated `dpkg-deb --fsys-tarfile | tar --no-same-permissions --no-same-owner`, `autoPatchelfHook`, `wrapGAppsHook3`/`4`, toolkit-specific Wayland/GPU/keyring wrappers, stripping setuid `chrome-sandbox` to use kernel userns). Treat package metadata as data; reject path traversal (`..`) and unsafe symlinks; never run maintainer scripts as root or disable sandboxing.
3. Install to a managed user profile only after a successful build. Register icons, `.desktop` launchers (including verified `StartupWMClass`), and supported file associations. Refresh the Dock and Launchpad. Preserve the previous version until the update passes a launch check. Support removal without deleting personal data.

**Pass when** a compatible ARM64 app launches and relaunches with sharp text, working dialogs, GPU rendering where supported, clipboard, and notifications. Test failed upgrades, uninstall, invalid archives, wrong architecture, and missing libraries. Use Claude, Codex, and Antigravity (currently manually unpacked in `~/.local/opt/Antigravity-arm64`) as regression cases for the shared wrappers.

## 5. Consolidate Settings and desktop behavior

Keep the existing JSON keys and CLI. Map old `--page` links (`wifi`, `bluetooth`, `sound`, `displays`, `desktop`, `menubar`, `datetime`, `appearance`, `motion`, `notifications`, `input`, `lock`, `battery`, `touchid`, `about`) to the new section and scroll to the requested control. Add search and use the same settings backend for shortcuts, the menu bar, and the Settings app.

| Sidebar page | Controls |
|---|---|
| Network | Wi-Fi and Bluetooth |
| Displays | Monitors, scale, brightness, `aurora-display-light` auto-brightness, ambient white point, HDR and ProMotion |
| Appearance | Wallpaper, theme, colors, effects and motion |
| Desktop, Dock & Menu Bar | Window style, tile picker, controls (Auto/App header/System title bar), workspaces, Dock, menus, clock format, Control Center and notifications |
| Keyboard & Trackpad | Shortcuts, keyboard lighting (`aurora-kbd-light`), pointer and gestures |
| Sound & Camera | Audio devices (internal hold sinks filtered), app volume, microphone, camera (raw vs denoised) and filters |
| Battery | Power modes (`power-profiles-daemon` + Aurora budget/modes), charge limit, sleep and consumption |
| Security & Login | Sign-in, lock timing, lock appearance and Touch ID |
| General | Applications, date and time zone, updates, hardware diagnostics (`aurora.doctor.collect()`) and About |

### Tile selection and restoration

- Intercept the change to tiled mode before applying layout changes. Snapshot eligible current-desktop windows, geometry, monitor, floating state, and focus. Open a preview picker with all eligible windows checked. Keep dialogs attached to parents and exclude already minimized, pinned, and special-workspace windows.
- Cancel leaves the layout unchanged. Require at least one selection if eligible windows exist. Tile selected windows and park unchecked windows in a dedicated hidden workspace (`special:parked`, separate from `special:minimized`). New normal windows join the tiled layout. Reopen the picker from Settings or the window menu. Dock activation restores a parked window into the layout.
- Restore surviving windows when leaving tiled mode, clamping positions to available monitors (accounting for `transform % 2`). Reconcile closed windows, monitor removal, reload, and interrupted transitions. Provide a restore-all action independent of the picker. Test that parked windows never become stranded.

### Overview and wallpaper motion

- Extend the existing three-finger input setting (and bind Apple's F3 Mission Control key `XF86LaunchA`). One upward swipe shows live current-desktop windows with desktop previews above. Down or Escape dismisses. Select a window to focus it, select or create a desktop, and drag windows between desktops. Exclude parked and minimized windows from live previews.
- Keep the existing horizontal workspace gesture as the sole input owner. Build a compositor plugin against the pinned Hyprland 0.57.1 ABI (`mkHyprlandPlugin`; `hyprspace` and `hyprtasking` in pinned nixpkgs are build references) to render the overview and drive GPU wallpaper layers from the same swipe progress, including reversal, cancellation, and settling. Keep the menu bar and Dock stationary. Support per-desktop images with the global Retina wallpaper as fallback. Give identical wallpapers a visible moving boundary.
- Disable extra motion under reduced-motion settings. Stop rendering when idle and discard overview imagery on lock. If the plugin cannot load, retain ordinary workspace switching, static wallpaper, and keyboard navigation.
- Verify slow and fast swipes, edge workspaces, continuous swiping, mixed displays, fullscreen apps, accidental palm input, and lock during overview. Compare idle GPU and battery consumption to baseline.

## 6. Complete hardware parity and release verification

| Area | Verified status (Dec 15) & remaining acceptance tests |
|---|---|
| Sleep and power button | **Observed**: `mem_sleep = s2idle [deep]`; logind `HandlePowerKey=suspend`, `HandlePowerKeyLongPress=poweroff`. Boot `-1` had two brief deep sleeps (`1.8 s` `MBSE 0x10650`, `1.3 s` `MBSE 0x10050 pwrbtn`); boot `0` has `0` sleeps. **Pending physical test**: compare menu suspend, lid close, and power-button suspend on battery and AC; record wake reason, duration, attached devices, and lock state; verify extended lid sleep (>=30 min) and drain via `aurora-battery-bench sleep`. Change power-key handling only if reproducible. |
| Panel and keyboard | **Verified**: `eDP-1` 3456×2234 @ 120 Hz, VRR on, HDR capable; `aurora-kbd-light.service`, `aurora-panel-nits.service`, and **`aurora-display-light.service` are already active**! `aop-sensors-als` (`iio:device5`) reports live `in_illuminance_input` and `in_colortemp_input` (~5900–6200 K). **Action**: Do NOT duplicate auto-brightness — integrate Settings with `~/.config/aurora-display-lightrc` (`Enabled`, `Profile`, `Response`, `Learn`). Implement opt-in ambient white point via Hyprland's `hyprland_ctm_control_manager_v1` / `render.ctm_animation` (referencing Aurora's upstream ambient white-point curve), avoiding HDR/night-light conflicts, and test dark-to-bright transitions. |
| Power and battery | **Live-verified**: Switching `powerprofilesctl` between `power-saver` and `balanced` updates `power-profiles-daemon`, `aurora-power-budget` (`capping: true` on policy0/1/9 -> `false`), and `aurora-power-modes` in full agreement. Battery at 90.9% health (88.99/97.80 Wh, 236 cycles). **Pending physical test**: set `battery.chargeLimitPercent = 80`, verify sysfs readback and persistence after reboot, and run matched 30-min `aurora-battery-bench awake` and `sleep` runs per `docs/HARDWARE.md`. |
| Audio and camera | **Live-verified**: `speakerguardd-v2.service` + `speakerguardd-v2-session.service` active (`sgv2`, AID35 tuning); `Speaker Volume Unlock = 0` at idle is normal (granted on playback, released when idle). Internal `sgv2.hold.j616` sink is now filtered out of Settings/Sound Menu. PipeWire exposes both raw (`FaceTime HD Camera (V4L2)`) and denoised (`FaceTime HD Camera`, `aurora-camera-denoise` with `ane`+`ave` backends, `camera.framing.supported = true`, zoom 1.0–6.0). **Pending physical test**: headphones, microphone, and camera after wake; expose raw vs denoised camera toggle in Settings; evaluate framing only after confirming model + CPU/ANE performance. |
| Graphics and peripherals | **Verified**: `asahi_drv_video.so` / `aurora_drv_video.so` (`libva-v4l2-request-avd-1.3.r11`), `/dev/video10..16` (AVD/AVE/JPEG/ProRes/scaler), and Celluloid `--hwdec=vaapi` dconf setting are installed (`libva-utils`/`vainfo` is not installed by default). `dcp@602e00000` reported `connected:0` cleanly on boot 0; EDAC `ni3 source 63` masks IRQ 208 after ~3 min (harmless). **Pending test**: actual VA-API clip decode in Celluloid & Chrome (`chrome://media-internals`), Flatpak GL acceleration, HDMI audio, USB-C hotplug, external display scaling, Wi-Fi/BT post-wake reconnection. |
| Upstream improvements | **Audited `29260732..ff102eb8` (348 commits)**: Notable upstream candidates include PipeWire HDMI/DP reconnect + ELD names + filter-graph mute (`patches/pipewire/1011..1015`), `power-profiles-daemon` two-class profiles, `drm_aurora` render-only udev rule, `speakerguardd-v2` & `speaker-upgrade` bumps, ambient white-point patches, Firefox V4L2M2M HW encode, `camera-denoise` framing, and HDMI-CEC (`modules/cec.nix`). Evaluate in one separate pinned candidate after desktop baseline passes; check ANE access only with supported workloads; roll back if boot, graphics, audio, or sleep regresses. |

### Rollout gates

1. **Session fixes** — Apply groundwork (`./apply.sh` test generation), then add Hyprbars hover-focus patch, per-app decoration policy, remove orange `titleBar` override, add Waybar widget geometry, and permanent Polkit re-registration. Verify enrollment, lock readiness + cursor, clean app relaunch (zero stale processes in `aurora-desktop doctor`), window controls, and popup geometry in a temporary generation. Keep `greetd` separate.
2. **Boot & PAM** — Add `pam_aurora_touchid.so` to `hyprlock`, `swaylock`, and `greetd`; reconcile `login.keyring` vs `Default_Keyring.keyring`; verify recovery TTY access, then perform an attended cold boot into the graphical login candidate (`./apply.sh boot`). Compare booted, active, and saved generations via `aurora-desktop doctor`. Confirm password login, keyring unlock, Touch ID rearm + unlock, and sleep before running `./apply.sh switch`.
3. **Desktop features** — Ship consolidated Settings (reusing `aurora.doctor.collect()`), ARM64 installer, tiling picker, and overview plugin in independently reversible changes. Test the compositor plugin in a disposable session before using it on the main desktop.
4. **Hardware** — Compare one upstream Aurora candidate against the verified desktop baseline. Record device-specific passes, failures, and untested accessories in `docs/HARDWARE.md`. Roll back regressions independently.

A build result alone cannot close an interactive or physical test. Record the exact generation, symptom, change, and result for every retry. Keep any unverified item visibly pending.
