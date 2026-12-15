# The Codex desktop app, from OpenAI's official Linux package
# (codex-desktop-package.nix). Open it from the App Library or with
# `codex-desktop`.
{ pkgs, ... }:
{
  environment.systemPackages = [ (pkgs.callPackage ./codex-desktop-package.nix { }) ];
}
