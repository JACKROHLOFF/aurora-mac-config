#!/usr/bin/env bash
# One-line setup for aurora-mac-config, run on the Mac in Aurora NixOS:
#
#   curl -fsSL https://raw.githubusercontent.com/JACKROHLOFF/aurora-mac-config/main/setup.sh | bash
#
# It downloads (or updates) this repository into ~/aurora-mac-config and
# applies it until the next restart. To keep it straight away instead:
#
#   curl -fsSL https://raw.githubusercontent.com/JACKROHLOFF/aurora-mac-config/main/setup.sh | bash -s -- switch
#
# Everything runs inside main, so nothing happens unless the whole file arrived.
set -euo pipefail

main() {
  local repo_url=https://github.com/JACKROHLOFF/aurora-mac-config.git
  local dir=${AURORA_MAC_CONFIG_DIR:-$HOME/aurora-mac-config}
  local mode=${1:-test}

  case $mode in
    test | switch | build | boot) ;;
    *)
      echo "Usage: setup.sh [test|switch|build|boot]" >&2
      exit 2
      ;;
  esac

  if [[ $(uname -m) != aarch64 || ! -f /etc/nixos/flake.nix ]]; then
    echo "Run this on the Mac itself, in Aurora NixOS." >&2
    exit 1
  fi
  if ((EUID == 0)); then
    echo "Run this as yourself, not as root. It asks for your password when it needs it." >&2
    exit 1
  fi

  if [[ -d $dir/.git ]]; then
    echo "Updating $dir"
    git -C "$dir" pull --ff-only
  elif [[ -e $dir ]]; then
    echo "$dir already exists but isn't a copy of this repository. Rename it and try again." >&2
    exit 1
  else
    echo "Downloading to $dir"
    git clone "$repo_url" "$dir"
  fi

  exec "$dir/apply.sh" "$mode"
}

main "$@"
