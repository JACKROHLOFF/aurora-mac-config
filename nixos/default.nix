# Entry point of aurora-mac-config.
#
# apply.sh copies this folder to /etc/nixos/mac, and /etc/nixos/owner.nix
# imports it. Edit the files here (in your home folder), never the copy.
{ lib, ... }:
{
  imports = [
    ./branding.nix
    ./unfree.nix
    ./claude-code.nix
    ./claude-desktop.nix
    ./codex-desktop.nix
    ./desktop.nix
    ./mac.nix
    ./auth.nix
    ./session.nix
  ] ++ lib.optional (builtins.pathExists ./graphical-login.enabled) ./greeter.nix;
}
