{ config, lib, pkgs, ... }:
{
  # greetd on this pin delegates PAM to login, including its Touch ID rearm,
  # keyring and account checks. Do not append a second successful auth path.
  services.displayManager.regreet = {
    enable = true;
    theme.name = "Adwaita-dark";
    font = { package = pkgs.inter; name = "Inter"; size = 16; };
    settings = {
      background = { path = "${./wallpapers/wildflowers.jpg}"; fit = "Cover"; };
      GTK.application_prefer_dark_theme = true;
    };
    extraCss = ''
      window { color: #cdd6f4; }
      button.suggested-action { background: #fab387; color: #181825; }
    '';
  };
  services.greetd.restart = true;
  systemd.services.greetd.serviceConfig.Restart = lib.mkForce "always";
  assertions = [
    {
      assertion = config.services.getty.autologinUser == null
        && !(config.services.greetd.settings ? initial_session)
        && config.services.greetd.settings.default_session.user == "greeter";
      message = "PoppyOS graphical login requires the greeter and no automatic login.";
    }
    {
      assertion = lib.hasInfix "auth substack login" config.security.pam.services.greetd.text
        && lib.hasInfix "session include login" config.security.pam.services.greetd.text
        && lib.hasInfix "pam_aurora_touchid.so" config.security.pam.services.login.text
        && lib.hasInfix "pam_gnome_keyring.so" config.security.pam.services.login.text;
      message = "Check greetd PAM delegation, password rearm and keyring startup.";
    }
  ];
}
