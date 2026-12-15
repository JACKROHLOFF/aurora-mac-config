# The top bar. It sits in the notch strip, like the macOS menu bar: items on
# the left and right, nothing in the middle where the camera is.
{ pkgs, ... }:
let
  # Click a bar item once to open its settings window, again to close it.
  # Usage: toggle <window class> <command>
  toggle = pkgs.writeShellScript "bar-toggle" ''
    class="$1"; shift
    if hyprctl clients | grep -qxF "	class: $class"; then
      hyprctl dispatch "hl.dsp.window.close({ window = \"class:$class\" })"
    else
      exec "$@"
    fi
  '';

  # 37 logical pixels at 2x is 74 physical pixels: the height of the strip
  # beside the notch on the 16-inch panel (2234 - 2160).
  barHeight = 37;

  config = {
    layer = "top";
    position = "top";
    height = barHeight;
    spacing = 12;

    modules-left = [
      "custom/close"
      "hyprland/workspaces"
      "hyprland/window"
    ];
    modules-center = [ ];
    modules-right = [
      "tray"
      "power-profiles-daemon"
      "backlight"
      "wireplumber"
      "bluetooth"
      "network"
      "battery"
      "clock"
    ];

    # A close button for the window you're using, like the red dot on macOS.
    "custom/close" = {
      format = "✕";
      tooltip-format = "Close this window (⌘Q)";
      on-click = "hyprctl dispatch 'hl.dsp.window.close()'";
    };

    "hyprland/window" = {
      max-length = 40;
    };

    tray = {
      spacing = 8;
    };

    power-profiles-daemon = {
      format = "{icon}";
      tooltip-format = "Power mode: {profile}";
      format-icons = {
        default = "Balanced";
        performance = "Performance";
        balanced = "Balanced";
        power-saver = "Power Saver";
      };
    };

    backlight = {
      format = "Brightness {percent}%";
    };

    wireplumber = {
      format = "Volume {volume}%";
      format-muted = "Muted";
      on-click = "${toggle} com.saivert.pwvucontrol pwvucontrol";
    };

    bluetooth = {
      format = "Bluetooth";
      format-off = "Bluetooth off";
      format-connected = "Bluetooth: {device_alias}";
      on-click = "${toggle} blueman-manager blueman-manager";
    };

    network = {
      format-wifi = "{essid}";
      format-ethernet = "Wired";
      format-disconnected = "Offline";
      tooltip-format = "{ifname}: {ipaddr}";
      on-click = "${toggle} nm-connection-editor nm-connection-editor";
    };

    battery = {
      format = "{capacity}%";
      format-charging = "{capacity}% charging";
      format-plugged = "{capacity}% plugged in";
      states = {
        warning = 20;
        critical = 10;
      };
    };

    clock = {
      format = "{:%a %b %d  %H:%M}";
      tooltip-format = "{:%A %d %B %Y}";
    };
  };
in
{
  environment.etc."xdg/waybar/config".text = builtins.toJSON config;
  environment.etc."xdg/waybar/style.css".source = ./waybar.css;
}
