# Hardware checks on Aurora Minimal

Run `./apply.sh` from the repository to try the system until reboot. Use
`./apply.sh switch` to keep it. A temporary system activation does not roll
back changes made by Aurora's speaker upgrade to its own persistent state.

## J616 charge-limit verification

Use the [attended boot guide](ATTENDED-BOOT.md) for the combined login and charge test.
The pinned Aurora UPower service owns persistence. The old systemd writer and
udev restore rule have been retired. For a read-only sample, use
`/run/current-system/sw/bin/aurora-battery-bench charge`.

| Observation on 2026-12-15, local time | UPower enabled | Hardware start / end | Result |
|---|---|---|---|
| 17:46, temporary system 4pnzqv0v, AC, Full at 100% | No | 100 / 100 | Baseline |
| 17:46, set 80 through the CLI, checked twice | Yes | 75 / 80 | Doctor agreed with the saved setting |
| 17:47, restored No limit, AC, Full at 100% | No | 100 / 100 | Saved null, Doctor clear |

The advertised profile stayed 75/80 throughout. This confirms the controller
accepted changes. AC reconnection, lid suspend, cold boot persistence, real
charging from below 75% to cutoff and resumed charging after restoring No
limit still need observations.

## Speakers

```bash
aurora-speaker-stack status
sudo aurora-speaker-upgrade status
journalctl -u aurora-speaker-upgrade -b --no-pager
```

Aurora uses speakerguardd v2 on this Mac. The old speakersafetyd unit is
intentionally masked. The selected stack alone does not establish protection.
On the J616, `amixer -c AppleJ616 cget name='Speaker Volume Unlock'` reads
the interlock. A zero value with an inactive supervisor and a refused upgrade
is consistent with the kernel holding the speakers at its floor.

Aurora remembers refusals across reboots. If the original check failed with
a missing `aurora-speaker-tuning`, close audio apps and retry once after
applying the fix. These commands can interrupt audio. The first performs a
silent check. Only a successful check proceeds to the normal gated upgrade.

```bash
sudo env PATH=/run/current-system/sw/bin aurora-speaker-upgrade check &&
  sudo env PATH=/run/current-system/sw/bin aurora-speaker-upgrade run
sudo aurora-speaker-upgrade status
systemctl is-active speakerguardd-v2.service
systemctl --user is-active speakerguardd-v2-session.service
```

Check for `"switched": true`, the v2 setting and active services. If the
check refuses the hardware, keep the kernel limit and review the reported
reason. Do not force the interlock or test by increasing the volume.

## Power modes

Open Settings → Battery → Power mode. Select Power Saver and wait a few
seconds. Check the daemon and both Aurora services, then repeat in Balanced.

```bash
powerprofilesctl get
systemctl is-active power-profiles-daemon aurora-power-budget aurora-power-modes
cat /run/aurora-power-{budget,modes}/status.json
```

The profiles should agree. On this Mac the budget should show CPU capping
in Power Saver and release it in Balanced. Check for profile holds with
`powerprofilesctl list-holds` if a selection does not stick. Performance
only appears when offered by the daemon.

## Video

Restart Celluloid after applying. Its default mpv options prefer VA-API.
An existing personal mpv options value overrides this default. For a local
clip, run `celluloid --new-window --mpv-msg-level=vd=info /path/to/clip`
and look for `Using hardware decoding (vaapi)` during playback. Check for
later software fallback. In Chrome, open `chrome://media-internals` while
playing a clip and inspect the active player's decoder and platform decoder
flag. Codec support varies by stream.

## Battery

Unplug, keep brightness and workload consistent and record the active
power mode. Run each test separately. The sleep command waits for you to
close the lid. Keep the charger disconnected throughout.

```bash
aurora-battery-bench awake --minutes 30
aurora-battery-bench sleep --minutes 30
```

For sleep, close the lid within one minute and leave it closed longer than
the requested interval. An overnight run gives a better estimate. The tool
checks the kernel suspend counters, journal and time actually suspended.
The average includes entry and wake overhead. If the Mac wakes immediately,
inspect `journalctl -b -k -g 'wake record|PM: suspend|WARNING:'`.

## J616 test record, December 15, 2026

Generation 11 remained the boot default. The owner reached tty2, signed in and rebooted to the saved generation. Startup measured by systemd took 20.866 seconds including initrd. This is time to system startup, not a measurement of desktop responsiveness.

The temporary security candidate `kmaqr92j…` passed the PAM order checks for both lockers and login. Hyprland reported lock acquisition and the locker logged successful authentication. Doctor detected enrollment after the interactive enrollment test. No biometric details are recorded.

Hardware H.264 decode passed on the J616 using FFmpeg 9.0.2, VA-API and the Aurora v4l2-request driver. All 60 frames at 1280×720 matched software decoding byte for byte after NV12 conversion. The AVD device in this boot was `/dev/video16`. Recheck with `bash tests/check_video.sh` using a build of FFmpeg with libx264 and VA-API. Set `FFMPEG` to its absolute path if necessary.

Still verify playback inside Chrome and Celluloid, attached displays, audio and camera after wake, charge-limit persistence, and matched unplugged awake and sleep measurements. The VA-API test does not exercise browser or player selection.

The second temporary generation `3wbmrxam…` ran all seven desktop services and the Polkit watcher. Launchpad restarted after a controlled termination of its main process. A no-change display preview on the built-in display at 2× expired after 15.01 seconds without editing the saved preferences. ScreenCast, Screenshot, FileChooser and OpenURI portal interfaces responded to introspection. End-to-end calls from applications are still pending.
