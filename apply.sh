#!/usr/bin/env bash
# Apply aurora-mac-config to this Mac.
#
#   ./apply.sh          test activation until reboot (configuration files persist)
#   ./apply.sh switch   keep it: becomes the default at every startup
#   ./apply.sh build    only check that it builds; leaves /etc/nixos untouched
#
# In test/switch/boot modes it copies nixos/ to /etc/nixos/mac, makes
# /etc/nixos/owner.nix import it (once), then runs nixos-rebuild. In build mode
# it stages a temporary copy so /etc/nixos is never modified. It asks for your
# password for privileged steps.
set -euo pipefail

mode=${1:-test}
login=${2:-}
if (( $# > 2 )) || [[ -n $login && $login != --graphical-login ]]; then
  echo "Usage: $0 [test|switch|build|boot] [--graphical-login]" >&2
  exit 2
fi
case $mode in
  test | switch | build | boot) ;;
  *)
    echo "Usage: $0 [test|switch|build|boot]" >&2
    exit 2
    ;;
esac

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
etc=/etc/nixos
if [[ ! -f $etc/flake.nix || ! -f $etc/owner.nix ]]; then
  echo "This doesn't look like an Aurora NixOS install." >&2
  exit 1
fi

if [[ $mode == boot && ! -e /etc/pam.d/greetd &&
      ( $login == --graphical-login || -f $etc/mac/graphical-login.enabled ) ]]; then
  /run/current-system/sw/bin/poppyos-login-check pre-boot
fi
sudo /run/current-system/sw/bin/bash "$here/deploy.sh" "$mode" "$login"
if [[ $mode == build ]]; then exit 0; fi

start_hint="To start Hyprland: if you're on the Mac's own screen, type exit and log in again."

# Inside the desktop already: reload it so the change shows right away.
if [[ $mode == test || $mode == switch ]] && [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
  sw=/run/current-system/sw/bin
  # The first upgrade retires the unsupervised Launchpad. Subsequent
  # refreshes are handled entirely by systemd.
  if ! systemctl --user is-active --quiet poppyos-launchpad.service; then
    pkill -u "$UID" -f '[.]aurora-launchpad-wrapped --gapplication-service' || true
  fi
  "$sw/aurora-desktop" refresh --quiet
  # nixos-rebuild restarts polkit.service on system-path changes, leaving
  # hyprpolkitagent 0.2.0 unregistered until restarted.
  systemctl --user restart hyprpolkitagent.service >/dev/null 2>&1 || true
  systemctl --user start poppyos-polkit-watch.service || echo "Polkit monitoring failed to start. Check Doctor." >&2
  start_hint="The desktop has been refreshed. If something still looks old, log out and back in."
fi

case $mode in
  test)
    echo "Active until restart. The configuration files persist. $start_hint"
    ;;
  switch) echo "Applied, and it's now the default at startup. $start_hint" ;;
  boot) echo "It becomes the default at the next restart." ;;
  build) echo "It builds. Nothing was changed." ;;
esac

# Aurora treats a remembered refusal as a successful oneshot. A rebuild
# can therefore finish while the kernel still holds the speakers at its floor.
if [[ $mode == test || $mode == switch ]] &&
   ! systemctl is-active --quiet speakerguardd-v2.service &&
   journalctl -b -u aurora-speaker-upgrade.service -n 10 -o cat --no-pager |
     grep -F 'refused before for this kernel' >/dev/null; then
  cat >&2 <<'EOF'
Speaker protection is inactive. Aurora remembered a failed check and skipped the retry.
The built-in speakers may be silent. Pause playback before retrying the gated upgrade:
  sudo env PATH=/run/current-system/sw/bin aurora-speaker-upgrade run
See docs/HARDWARE.md for verification and troubleshooting.
EOF
fi
