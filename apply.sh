#!/usr/bin/env bash
# Apply aurora-mac-config to this Mac.
#
#   ./apply.sh          try it: active now, gone after the next restart
#   ./apply.sh switch   keep it: becomes the default at every startup
#   ./apply.sh build    only check that it builds; changes nothing
#
# It copies nixos/ to /etc/nixos/mac, makes /etc/nixos/owner.nix import it
# (once), then runs nixos-rebuild. It asks for your password for those steps.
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

# Remember which folder was applied (works for both ~/aurora-mac-config and ~/mac_linux/aurora-mac-config).
state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/aurora"
mkdir -p "$state_dir"
printf '%s\n' "$here" > "$state_dir/repo-path"

# Copy the modules in. A fresh copy each time, so deleted files go away too.
sudo rm -rf "$dest.new"
sudo mkdir -p "$dest.new"
sudo cp -R "$here/nixos/." "$dest.new/"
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

if [[ $mode == build ]]; then
  nixos-rebuild build --flake "$etc#aurora"
else
  sudo nixos-rebuild "$mode" --flake "$etc#aurora"
fi

start_hint="To start Hyprland: if you're on the Mac's own screen, type exit and log in again."

# Inside the desktop already: reload it so the change shows right away.
if [[ $mode == test || $mode == switch ]] && [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
  /run/current-system/sw/bin/aurora-desktop refresh --quiet || true
  # Launchpad waits in the background; restart it so it runs the new version.
  pkill -f '[.]aurora-launchpad-wrapped' || true
  setsid -f /run/current-system/sw/bin/aurora-launchpad --gapplication-service >/dev/null 2>&1 || true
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
