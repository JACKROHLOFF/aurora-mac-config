# The one look for the whole desktop.
#
# Every part (Hyprland's windows and title bars, the top bar, and later the
# dock, Control Center, Launchpad and Settings) takes its colours, corner
# rounding, fonts and motion from here, so they feel like one system.
# Change a value here, not in a single part.
#
# Use: theme = import ./theme.nix { inherit pkgs settings; };
{ pkgs, settings }:
let
  accent = settings.appearance.accent; # six hex digits, from settings.json
in
rec {
  colors = {
    inherit accent;
    base = "1e1e2e"; # window and bar background
    mantle = "181825"; # title bars, a step darker
    crust = "11111b"; # deepest shade
    surface = "313244"; # buttons, hovered items
    surfaceHigh = "45475a"; # pressed items, separators
    text = "cdd6f4";
    subtext = "a6adc8"; # quieter text
    overlay = "6c7086"; # hints, inactive things
    red = "f38ba8";
    yellow = "f9e2af";
    green = "a6e3a1";
    # macOS-style window buttons
    close = "ff5f57";
    zoom = "28c840";
  };

  font = "Noto Sans";
  iconFont = "Symbols Nerd Font";

  # Corner rounding, in logical pixels. Windows and panels use `radius`;
  # buttons and small items inside them use `radiusSmall`.
  radius = 12;
  radiusSmall = 8;

  cursor = {
    theme = "Adwaita";
    size = 24;
    package = pkgs.adwaita-icon-theme;
  };

  # Motion. Hyprland moves windows on a real spring (hyprland.lua); GTK can
  # only do curves, so the bar and apps use this one, a quick start that
  # settles softly, close to the spring's feel.
  motion = {
    curve = "cubic-bezier(0.22, 1, 0.36, 1)";
    fast = "120ms"; # hover highlights
    normal = "220ms"; # things appearing, sliding, resizing
  };

  # GTK CSS colour names shared by every stylesheet: @accent, @base, @text...
  gtkColors = builtins.concatStringsSep "\n" (
    pkgs.lib.mapAttrsToList (name: hex: "@define-color ${name} #${hex};") colors
  ) + "\n";
}
