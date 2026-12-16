{ lib, pkgs, ... }:
let
  apps = pkgs.callPackage ./aurora-apps { };
  components = [ "wallpaper" "bar" "dock" "notifications" "icons" "idle" "launchpad" ];
in {
  # The session launcher generates the configs and starts only enabled units.
  systemd.user.services = lib.listToAttrs (map (part: lib.nameValuePair "poppyos-${part}" {
    description = "PoppyOS desktop (${part})";
    partOf = [ "graphical-session.target" ];
    unitConfig = {
      ConditionEnvironment = "WAYLAND_DISPLAY";
      StartLimitIntervalSec = 30;
      StartLimitBurst = 4;
    };
    serviceConfig = {
      ExecStart = "${apps}/bin/aurora-desktop run-part ${part}";
      Restart = "always";
      RestartPreventExitStatus = 77;
      RestartSec = 2;
      TimeoutStopSec = 4;
      Slice = "session.slice";
      # Desktop launchers spawn independent user applications. Never kill
      # those applications (or an active locker) during a theme reload.
      KillMode = "process";
    };
  }) components);
}
