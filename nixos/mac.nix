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

  # One password at startup, like FileVault on a Mac. The disk password is
  # already the login password, so after the disk opens, the first screen
  # logs in by itself and starts the desktop. Only once per boot and only
  # there: logging out, a crashed desktop or another text screen
  # (Ctrl+Alt+F2 and up) still asks for the password.
  services.getty.autologinUser = "jrohloff";
  services.getty.autologinOnce = true;

  # The clock follows where the Mac is: the time zone is set from Wi-Fi
  # location (geoclue) and changes on its own when you travel.
  services.automatic-timezoned.enable = true;
  time.timeZone = lib.mkForce null;

  # Stop charging at the limit to keep the battery healthy. null means no limit.
  services.udev.extraRules = lib.mkIf (limit != null) ''
    ACTION=="add|change", SUBSYSTEM=="power_supply", KERNEL=="macsmc-battery", ATTR{charge_control_end_threshold}="${toString limit}"
  '';
}
