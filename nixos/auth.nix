{ config, lib, pkgs, ... }:
let
  # Match Aurora's password-only login flow. On a failed password skip BOTH
  # the optional rearm and the sufficient permit, reaching pam_deny instead.
  rearm = name:
    let unix = config.security.pam.services.${name}.rules.auth.unix;
    in {
      fprintAuth = false; # Hyprlock talks to fprintd separately.
      rules.auth = {
        unix.control = lib.mkForce "[success=ok new_authtok_reqd=ok default=2]";
        aurora-touchid-rearm = {
          inherit (unix) enable;
          order = unix.order + 1;
          control = "optional";
          modulePath = "${pkgs.aurora-touchid-rearm}/lib/security/pam_aurora_touchid.so";
        };
        aurora-touchid-rearm-done = {
          inherit (unix) enable;
          order = unix.order + 2;
          control = "sufficient";
          modulePath = "${pkgs.pam}/lib/security/pam_permit.so";
        };
      };
    };
  services = [ "hyprlock" "swaylock" ] ++ lib.optional config.services.greetd.enable "greetd";
  watcher = pkgs.python3.withPackages (ps: [ ps.pygobject3 ]);
in {
  security.pam.services = lib.genAttrs services rearm;
  assertions = map (name:
    let
      rules = lib.sort (a: b: a.order < b.order)
        (lib.filter (r: r.enable) (lib.attrValues config.security.pam.services.${name}.rules.auth));
      names = map (r: r.name) rules;
    in {
      assertion = lib.hasInfix " unix aurora-touchid-rearm aurora-touchid-rearm-done deny "
        (" " + lib.concatStringsSep " " names + " ");
      message = "Unexpected PAM ordering for ${name}. Review password failure handling before activation.";
    }) services;

  systemd.user.services.poppyos-polkit-watch = {
    description = "Re-register the session authentication agent when Polkit returns";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    after = [ "hyprpolkitagent.service" ];
    unitConfig.ConditionEnvironment = "WAYLAND_DISPLAY";
    serviceConfig = {
      ExecStart = "${watcher}/bin/python3 ${./polkit-watch.py} ${pkgs.systemd}/bin/systemctl";
      Restart = "on-failure";
      RestartSec = 2;
    };
  };
}
