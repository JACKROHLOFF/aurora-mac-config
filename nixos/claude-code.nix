# Claude Code, installed for every user. (It isn't open source; unfree.nix
# gives NixOS permission to install it.)
{ pkgs, ... }:
{
  environment.systemPackages = [ pkgs.claude-code ];
}
