# Settings for the Mac itself.
#
# Aurora provides the hardware services. Enable the profile provider for
# the minimal desktop and supply the missing speaker upgrade dependencies.
{ config, lib, pkgs, ... }:
{
  # The minimal desktop omits the profile provider. Aurora follows this
  # option to start both aurora-power-budget and aurora-power-modes.
  services.power-profiles-daemon.enable = true;

  # The upgrade runs the same silent checks as the standalone units.
  # Include the tuning reader and PipeWire tools in its isolated PATH.
  systemd.services.aurora-speaker-upgrade.path =
    lib.mkIf config.aurora.speakerguardd.upgrade.enable [
      config.aurora.speakerguardd.v2.package
      pkgs.pipewire
    ];

  # One password at startup, like FileVault on a Mac. The disk password is
  # already the login password, so after the disk opens, the first screen
  # logs in by itself and starts the desktop. Only once per boot and only
  # there: logging out, a crashed desktop or another text screen
  # (Ctrl+Alt+F2 and up) still asks for the password.
  services.getty.autologinUser = lib.mkIf (!config.services.greetd.enable) "jrohloff";
  services.getty.autologinOnce = lib.mkIf (!config.services.greetd.enable) true;

  # The clock follows where the Mac is: the time zone is set from Wi-Fi
  # location (geoclue) and changes on its own when you travel.
  services.automatic-timezoned.enable = true;
  time.timeZone = lib.mkForce null;

  # systemd authorizes start through Polkit. The service can change only
  # this device and its own saved threshold, never the system generation.
  systemd.services."poppyos-charge@" = {
    description = "Apply and verify Mac battery charge limit";
    serviceConfig = {
      Type = "oneshot";
      StateDirectory = "poppyos-charge";
      StateDirectoryMode = "0700";
      ExecStart = "${pkgs.python3}/bin/python3 -I ${./charge-limit.py} %i";
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateNetwork = true;
      PrivateTmp = true;
      NoNewPrivileges = true;
      CapabilityBoundingSet = "";
      TimeoutStartSec = 15;
    };
  };
  services.udev.extraRules = ''
    ACTION=="add", SUBSYSTEM=="power_supply", KERNEL=="macsmc-battery", TAG+="systemd", ENV{SYSTEMD_WANTS}+="poppyos-charge@restore.service"
  '';
}
