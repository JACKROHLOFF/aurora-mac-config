#!/usr/bin/env bash
# Local, unprivileged test of both login paths with the installed Aurora lock.
set -euo pipefail
cd "$(dirname "$0")/.."
bash -n apply.sh
bash -n deploy.sh
bash tests/check_charge_cycle.sh
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
stage=$scratch/flake
mkdir -p "$stage/mac" "$scratch/home"
cp /etc/nixos/{flake.nix,flake.lock,machine.nix} "$stage"
echo '{ ... }: { imports = [ ./owner-base.nix ./mac ]; }' > "$stage/owner.nix"
echo '{ ... }: { networking.hostName = "jOS"; users.users.jrohloff.isNormalUser = true; }' > "$stage/owner-base.nix"
tar --exclude=__pycache__ -C nixos -cf - . | tar -C "$stage/mac" -xf -
if ! command -v python3 >/dev/null; then
  python=$(nix build --offline --no-link --print-out-paths "path:$stage#nixosConfigurations.aurora.pkgs.python3")
  export PATH="$python/bin:$PATH"
fi
python3 -B tests/check_deployment.py
PYTHONPATH=nixos/aurora-apps python3 -B -m unittest discover -s nixos/aurora-apps/tests -p 'check*.py'
for mode in console graphical; do
  if [[ $mode == graphical ]]; then touch "$stage/mac/graphical-login.enabled"; fi
  out=$(nix build --offline --no-link --print-out-paths "path:$stage#nixosConfigurations.aurora.config.system.build.toplevel")
  echo "$mode candidate $out"
  for name in hyprlock swaylock login; do
    grep -q 'auth optional .*pam_aurora_touchid.so' "$out/etc/pam.d/$name"
  done
  grep -q '^auth .*pam_gnome_keyring.so' "$out/etc/pam.d/login"
  grep -q '^session .*pam_gnome_keyring.so auto_start' "$out/etc/pam.d/login"
  if [[ $mode == graphical ]]; then
    grep -q 'auth substack login' "$out/etc/pam.d/greetd"
    grep -q 'session include login' "$out/etc/pam.d/greetd"
    test -f "$out/etc/greetd/regreet.toml"
    grep -q 'pam_env.so.*pam/environment' "$out/etc/pam.d/login"
    sessions=$(grep '^XDG_DATA_DIRS' "$out/etc/pam/environment" | grep -oE '/nix/store/[a-z0-9]+-desktops/share')
    launcher=$(sed -n 's/^Exec=//p' "$sessions/wayland-sessions/hyprland.desktop")
    test -x "$launcher"
    if grep -qs -- '--autologin' "$out"/etc/systemd/system/getty@.service.d/*; then exit 1; fi
  else
    test ! -e "$out/etc/pam.d/greetd"
  fi
  if [[ $mode == console ]]; then
    python3 -B tests/check_backup.py "$out/sw/bin/poppyos-keyring-backup"
    read -r py script _ < <(sed -n 's/^ExecStart=//p' "$out/etc/systemd/user/poppyos-polkit-watch.service")
    env -u PYTHONPATH -u GI_TYPELIB_PATH dbus-run-session "$py" tests/check_polkit.py "$py" "$script"
  fi
  systemd-analyze --user verify "$out"/etc/systemd/user/poppyos-*.service
  test ! -e "$out/etc/systemd/system/poppyos-charge@.service"
  if grep -rsq 'poppyos-charge@' "$out/etc/udev/rules.d"; then exit 1; fi
  for tool in poppyos-login-check poppyos-keyring-backup seahorse; do
    test -x "$out/sw/bin/$tool"
  done
  "$out/sw/bin/poppyos-login-check" --help > /dev/null
  env -u HYPRLAND_INSTANCE_SIGNATURE -u WAYLAND_DISPLAY HOME="$scratch/home" XDG_RUNTIME_DIR="$scratch/home" \
    DBUS_SESSION_BUS_ADDRESS="unix:path=$scratch/none" Hyprland --verify-config --config "$out/etc/xdg/hypr/hyprland.lua" > "$scratch/config" 2>&1 || { tail -30 "$scratch/config"; exit 1; }
  grep 'config ok' "$scratch/config"
done
