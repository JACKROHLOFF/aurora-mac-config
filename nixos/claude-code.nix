# Claude Code, installed for every user.
#
# Claude Code is not open source, so NixOS needs permission to install it.
# This allows only this one package; everything else stays free software.
{ lib, pkgs, ... }:
{
  nixpkgs.config.allowUnfreePredicate = pkg: builtins.elem (lib.getName pkg) [ "claude-code" ];

  environment.systemPackages = [ pkgs.claude-code ];
}
