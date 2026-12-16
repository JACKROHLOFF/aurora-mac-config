#!/usr/bin/env bash
# Apply aurora-mac-config to this Mac.
#
#   ./apply.sh          try it: active now, gone after the next restart
#   ./apply.sh switch   keep it: becomes the default at every startup
#   ./apply.sh build    only check that it builds; leaves /etc/nixos untouched
#
# In test/switch/boot modes it copies nixos/ to /etc/nixos/mac, makes
# /etc/nixos/owner.nix import it (once), then runs nixos-rebuild. In build mode
# it stages a temporary copy so /etc/nixos is never modified. It asks for your
# password for privileged steps.
set -euo pipefail

mode=${1:-test}
case $mode in
  test | switch | build | boot) ;;
  *)
    echo "Usage: $0 [test|switch|build|boot]" >&2
    exit 2
    ;;
esac

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
etc=/etc/nixos
dest=$etc/mac

if [[ ! -f $etc/flake.nix || ! -f $etc/owner.nix ]]; then
  echo "This doesn't look like an Aurora NixOS install: $etc/flake.nix or $etc/owner.nix is missing." >&2
  exit 1
fi

if [[ $mode == build ]]; then
  # Build in a temporary staging directory so /etc/nixos is never modified.
  stage=$(sudo mktemp -d -t aurora-build.XXXXXX)
  cleanup() { sudo rm -rf "$stage"; }
  trap cleanup EXIT
  sudo chmod 700 "$stage"
  sudo cp "$etc/flake.nix" "$etc/flake.lock" "$etc/machine.nix" "$etc/owner.nix" "$stage/"
  if sudo test -f "$etc/owner-base.nix"; then
    sudo cp "$etc/owner-base.nix" "$stage/owner-base.nix"
  fi
  sudo mkdir -p "$stage/mac"
  sudo cp -R "$here/nixos/." "$stage/mac/"
  sudo find "$stage/mac" -name __pycache__ -type d -exec rm -rf {} +
  sudo chmod -R a+rX "$stage/mac"
  sudo nixos-rebuild build --flake "$stage#aurora"
  echo "It builds. Nothing was changed (including /etc/nixos)."
  exit 0
fi

# Copy the modules in. A fresh copy each time, so deleted files go away too.
sudo rm -rf "$dest.new"
sudo mkdir -p "$dest.new"
sudo cp -R "$here/nixos/." "$dest.new/"
sudo find "$dest.new" -name __pycache__ -type d -exec rm -rf {} +
sudo chmod -R a+rX "$dest.new"
sudo rm -rf "$dest"
sudo mv "$dest.new" "$dest"

# The first time: keep Aurora's generated owner.nix as owner-base.nix and
# put a small owner.nix in its place that imports both it and ./mac.
marker="# aurora-mac-config"
if ! sudo grep -qF "$marker" "$etc/owner.nix"; then
  if [[ -e $etc/owner-base.nix ]]; then
    echo "$etc/owner-base.nix already exists, but owner.nix doesn't import ./mac. Fix this by hand." >&2
    exit 1
  fi
  sudo mv "$etc/owner.nix" "$etc/owner-base.nix"
  printf '%s\n' \
    "$marker: your generated settings plus the folder copied from aurora-mac-config." \
    "# Put your own changes in ~/aurora-mac-config, not here." \
    '{ ... }:' \
    '{' \
    '  imports = [' \
    '    ./owner-base.nix' \
    '    ./mac' \
    '  ];' \
    '}' | sudo tee "$etc/owner.nix" >/dev/null
  echo "owner.nix now imports ./owner-base.nix (Aurora's original) and ./mac."
fi

# A flake in a git folder only sees files git knows about.
if [[ -d $etc/.git ]]; then
  sudo git -C "$etc" add -A
fi

sudo nixos-rebuild "$mode" --flake "$etc#aurora"

start_hint="To start Hyprland: if you're on the Mac's own screen, type exit and log in again."

# Inside the desktop already: reload it so the change shows right away.
if [[ $mode == test || $mode == switch ]] && [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
  sw=/run/current-system/sw/bin
  "$sw/aurora-desktop" refresh --quiet || true
  # Launchpad waits in the background; wait for the old instance to exit so it
  # releases its D-Bus name, then launch explicitly from the current system.
  pkill -f '[.]aurora-launchpad-wrapped' || true
  pkill -f '[.]aurora-volume-wrapped' || true
  for _ in $(seq 1 20); do
    pgrep -f '[.]aurora-launchpad-wrapped' >/dev/null || break
    sleep 0.05
  done
  setsid -f "$sw/aurora-launchpad" --gapplication-service >/dev/null 2>&1 || true
  # nixos-rebuild restarts polkit.service on system-path changes, leaving
  # hyprpolkitagent 0.2.0 unregistered until restarted.
  systemctl --user restart hyprpolkitagent.service >/dev/null 2>&1 || true
  start_hint="The desktop has been refreshed. If something still looks old, log out and back in."
fi

case $mode in
  test)
    echo "Applied until the next restart. $start_hint"
    echo "Once you're happy with it, keep it with: $here/apply.sh switch"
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
