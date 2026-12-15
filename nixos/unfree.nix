# The few apps that aren't open source. NixOS needs permission to install
# each one; this list allows only these, everything else stays free software.
{ lib, ... }:
{
  nixpkgs.config.allowUnfreePredicate = pkg: builtins.elem (lib.getName pkg) [
    "apple_cursor" # the Mac pointer: drawn after Apple's, so its licence isn't fully free
    "claude-code"
    "claude-desktop"
    "codex-desktop"
    "google-chrome"
  ];
}
