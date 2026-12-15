# The Claude desktop app, from Anthropic's official Linux package
# (claude-desktop-package.nix). Open it from the App Library or with
# `claude-desktop`. It keeps you signed in through the password keyring
# (desktop.nix).
{ pkgs, ... }:
{
  environment.systemPackages = [ (pkgs.callPackage ./claude-desktop-package.nix { }) ];

  # The app downloads its own Claude Code program, which is built for
  # ordinary Linux. nix-ld lets NixOS run it.
  programs.nix-ld.enable = true;
}
