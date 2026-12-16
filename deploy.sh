#!/usr/bin/env bash
# Run by apply.sh with sudo. Build exactly the tree that will be activated.
set -euo pipefail
umask 077
export PATH=/run/current-system/sw/bin
mode=${1:-}
case "$mode" in build|test|boot|switch) ;; *) exit 2;; esac
login=${2:-}
if [[ -n $login && ( $login != --graphical-login || ( $mode != boot && $mode != build ) ) ]]; then
  echo "Graphical login can only be built or staged for the next boot." >&2
  exit 2
fi
source_dir=$(cd "$(dirname "$0")/nixos" && pwd)
etc=/etc/nixos
backup_root=/var/backups/poppyos
exec 9>/run/poppyos-deploy.lock
flock -n 9 || { echo "Another deployment is running." >&2; exit 1; }
check_space() {
  local free
  free=$(df -Pk "$1" | awk 'END {print $4}')
  if (( free < $2 )); then
    echo "Insufficient space on $1. Free at least $(( ($2-free+1023)/1024 )) more MiB." >&2
    exit 1
  fi
}
check_space /nix/store 1048576
if [[ $mode == boot || $mode == switch ]]; then check_space /boot 131072; fi

stage=$(mktemp -d /var/tmp/poppyos.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
cp -a "$etc"/{flake.nix,flake.lock,machine.nix,owner.nix} "$stage/"
if grep -qF '# aurora-mac-config' "$stage/owner.nix"; then
  cp -a "$etc/owner-base.nix" "$stage/"
elif [[ -e $etc/owner-base.nix ]]; then
  echo "Existing owner-base.nix without the expected owner wrapper. Stopping." >&2
  exit 1
else
  mv "$stage/owner.nix" "$stage/owner-base.nix"
  cat > "$stage/owner.nix" <<'NIX'
# aurora-mac-config: local settings and the PoppyOS layer
{ ... }: { imports = [ ./owner-base.nix ./mac ]; }
NIX
  chmod 644 "$stage/owner.nix"
fi
mkdir "$stage/mac"
cp -R "$source_dir/." "$stage/mac/"
find "$stage/mac" -name __pycache__ -type d -prune -exec rm -rf {} +
# Keep a previously selected boot mode across future updates. Never replace
# the getty of a running desktop with a new graphical login during activation.
if [[ -f $etc/mac/graphical-login.enabled || $login == --graphical-login ]]; then
  if [[ ( $mode == test || $mode == switch ) && ! -e /etc/pam.d/greetd ]]; then
    echo "Graphical login is staged. Complete the attended boot before live changes." >&2
    exit 1
  fi
  touch "$stage/mac/graphical-login.enabled"
elif [[ -e $stage/mac/graphical-login.enabled ]]; then
  echo "Use the explicit --graphical-login boot option to change the login method." >&2
  exit 1
fi
chmod -R a+rX "$stage/mac"
cd "$stage"
umask 022
nixos-rebuild build --no-link --flake "path:$stage#aurora" --no-write-lock-file
if [[ $mode == build ]]; then
  echo "Candidate built. No system configuration was changed."
  exit 0
fi
# Never silently discard a pre-UPower preference or change it during a build.
legacy=/var/lib/poppyos-charge/limit
if [[ -f $legacy ]]; then
  case $(cat "$legacy") in
    80) expected="b true"; start=75; end=80 ;;
    100) expected="b false"; start=100; end=100 ;;
    *) echo "Legacy threshold unsupported. Choose 80 or No limit before deployment." >&2; exit 1 ;;
  esac
  device=/sys/class/power_supply/macsmc-battery
  if [[ $(busctl --system get-property org.freedesktop.UPower /org/freedesktop/UPower/devices/battery_macsmc_battery org.freedesktop.UPower.Device ChargeThresholdEnabled) != "$expected" ||
        $(cat "$device/charge_control_start_threshold") != "$start" ||
        $(cat "$device/charge_control_end_threshold") != "$end" ]]; then
    echo "Legacy threshold differs from UPower. Reconcile before deployment." >&2
    exit 1
  fi
fi
install -d -m 700 "$backup_root"
backup=$(mktemp -d "$backup_root/$(date +%Y%m%d-%H%M%S).XXXXXXXX")
cp -a "$etc" "$backup/nixos"
readlink -f /nix/var/nix/profiles/system > "$backup/saved"
readlink -f /run/current-system > "$backup/active"
echo "Recovery copy: $backup"
# Publish only the managed files. Never stage other changes in the owner's Git index.
work=$(mktemp -d /etc/.poppyos.XXXXXXXX)
rollback() {
  status=$?
  if [[ -d $work/previous ]]; then
    rm -rf "$etc/mac"
    mv "$work/previous" "$etc/mac"
  elif [[ ! -d $backup/nixos/mac ]]; then
    rm -rf "$etc/mac"
  fi
  if [[ ! -e $backup/nixos/owner-base.nix ]]; then
    cp -a "$backup/nixos/owner.nix" "$etc/owner.nix"
    rm -f "$etc/owner-base.nix"
  fi
  echo "Deployment failed. Configuration restored. Check live and saved generations against $backup." >&2
  rm -rf "$work" "$stage"
  exit "$status"
}
trap rollback EXIT
cp -a "$stage/mac" "$work/new"
if [[ -e $etc/mac ]]; then mv "$etc/mac" "$work/previous"; fi
mv "$work/new" "$etc/mac"
if [[ ! -e $etc/owner-base.nix ]]; then
  cp -a "$stage/owner-base.nix" "$etc/"
  cp -a "$stage/owner.nix" "$work/owner.nix"
  mv "$work/owner.nix" "$etc/owner.nix"
fi
nixos-rebuild "$mode" --flake "path:$stage#aurora" --no-write-lock-file
trap - EXIT
if [[ -f $legacy ]]; then
  mv "$legacy" "$backup/legacy-charge-limit" || echo "Check legacy charge state in $legacy." >&2
fi
rm -rf "$work" "$stage"
