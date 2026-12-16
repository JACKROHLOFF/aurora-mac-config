# Hardware checks on Aurora Minimal

Run `./apply.sh` from the repository to try the system until reboot. Use
`./apply.sh switch` to keep it. A temporary system activation does not roll
back changes made by Aurora's speaker upgrade to its own persistent state.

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
