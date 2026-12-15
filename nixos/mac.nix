# Settings for the Mac itself.
#
# Aurora already handles the hardware: Touch ID for sudo, sleep, power
# modes, the keyboard backlight and Wi-Fi copied from macOS. This file only
# adds what settings.json asks for.
{ lib, ... }:
let
  defaults = builtins.fromJSON (builtins.readFile ./aurora-apps/aurora/defaults.json);
  settings = lib.recursiveUpdate defaults.settings (builtins.fromJSON (builtins.readFile ./settings.json));
  limit = settings.battery.chargeLimitPercent;
in
{
  assertions = [
    {
      assertion = limit == null || (builtins.isInt limit && limit >= 50 && limit <= 100);
      message = "aurora-mac-config: battery.chargeLimitPercent in settings.json must be null (no limit) or a whole number from 50 to 100.";
    }
  ];

  # Stop charging at the limit to keep the battery healthy. null means no limit.
  services.udev.extraRules = lib.mkIf (limit != null) ''
    ACTION=="add|change", SUBSYSTEM=="power_supply", KERNEL=="macsmc-battery", ATTR{charge_control_end_threshold}="${toString limit}"
  '';
}
