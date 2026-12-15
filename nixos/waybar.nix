# The top bar. It sits in the notch strip, like the macOS menu bar:
#
#   [logo menu] [App name] [• • desktops]   (notch)   [tray] [wifi] [bt] [vol] [battery] [clock]
#
# Icons instead of words, no hover pop-ups, and nothing in the middle where
# the camera is. Colours and motion come from theme.nix.
{ pkgs, ... }:
let
  settings = builtins.fromJSON (builtins.readFile ./settings.json);
  theme = import ./theme.nix { inherit pkgs settings; };

  # Nerd Font icons, written as JSON escapes so this file stays plain text.
  icon = escaped: builtins.fromJSON ''"${escaped}"'';
  i = {
    logo = icon "\\uF313";
    wifi = map icon [ "\\udb82\\udd1f" "\\udb82\\udd22" "\\udb82\\udd25" "\\udb82\\udd28" ];
    wifiOff = icon "\\udb82\\udd2d";
    wired = icon "\\udb80\\ude00";
    bt = icon "\\udb80\\udcaf";
    btOff = icon "\\udb80\\udcb2";
    btConnected = icon "\\udb80\\udcb1";
    volume = map icon [ "\\udb81\\udd7f" "\\udb81\\udd80" "\\udb81\\udd7e" ];
    muted = icon "\\udb81\\udf5f";
    battery = map icon [
      "\\udb80\\udc7a" "\\udb80\\udc7b" "\\udb80\\udc7c" "\\udb80\\udc7d" "\\udb80\\udc7e"
      "\\udb80\\udc7f" "\\udb80\\udc80" "\\udb80\\udc81" "\\udb80\\udc82" "\\udb80\\udc79"
    ];
    charging = icon "\\udb80\\udc84";
  };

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

  # Restart, shut down or log out, after a one-line "are you sure?" in the
  # launcher's style. Usage: aurora-power restart|shutdown|logout
  power = pkgs.writeShellScriptBin "aurora-power" ''
    case "$1" in
      restart)  ask="Restart now?";   yes="Restart";   run="systemctl reboot" ;;
      shutdown) ask="Shut down now?"; yes="Shut Down"; run="systemctl poweroff" ;;
      logout)   ask="Log out now?";   yes="Log Out";   run="hyprctl dispatch hl.dsp.exit()" ;;
      *) echo "Usage: aurora-power restart|shutdown|logout" >&2; exit 2 ;;
    esac
    pick=$(printf '%s\nCancel\n' "$yes" | fuzzel --dmenu --lines 2 --width 18 --prompt "$ask  ")
    [ "$pick" = "$yes" ] && exec $run
  '';

  about = pkgs.writeShellScript "aurora-about" ''
    . /etc/os-release
    body=$(printf 'MacBook Pro 16-inch, M4 Pro\n%s\nHyprland %s' \
      "$PRETTY_NAME" "$(hyprctl version | head -1 | cut -d' ' -f2)")
    notify-send --app-name=Aurora --icon=computer "About This Mac" "$body"
  '';

  menuFile = pkgs.writeText "aurora-menu.xml" ''
    <?xml version="1.0" encoding="UTF-8"?>
    <interface>
      <object class="GtkMenu" id="menu">
        <child><object class="GtkMenuItem" id="about"><property name="label">About This Mac</property></object></child>
        <child><object class="GtkSeparatorMenuItem"/></child>
        <child><object class="GtkMenuItem" id="files"><property name="label">Files</property></object></child>
        <child><object class="GtkMenuItem" id="apps"><property name="label">Open an App…</property></object></child>
        <child><object class="GtkSeparatorMenuItem"/></child>
        <child><object class="GtkMenuItem" id="refresh"><property name="label">Refresh Desktop</property></object></child>
        <child><object class="GtkMenuItem" id="lock"><property name="label">Lock Screen</property></object></child>
        <child><object class="GtkSeparatorMenuItem"/></child>
        <child><object class="GtkMenuItem" id="restart"><property name="label">Restart…</property></object></child>
        <child><object class="GtkMenuItem" id="shutdown"><property name="label">Shut Down…</property></object></child>
        <child><object class="GtkMenuItem" id="logout"><property name="label">Log Out…</property></object></child>
      </object>
    </interface>
  '';

  # Friendly names for the active app, from its window class.
  appNames = {
    "^google-chrome$" = "Chrome";
    "^org\\.gnome\\.Nautilus$" = "Files";
    "^foot$" = "Terminal";
    "^firefox$" = "Firefox";
    "^com\\.saivert\\.pwvucontrol$" = "Sound";
    "^nm-connection-editor$" = "Network";
    "^blueman-manager$" = "Bluetooth";
    "^nwg-displays$" = "Displays";
  };

  # 37 logical pixels at 2x is 74 physical pixels: the height of the strip
  # beside the notch on the 16-inch panel (2234 - 2160).
  barHeight = 37;

  config = {
    layer = "top";
    position = "top";
    height = barHeight;
    spacing = 4;

    modules-left = [
      "custom/logo"
      "hyprland/window"
      "hyprland/workspaces"
    ];
    modules-center = [ ];
    modules-right = [
      "tray"
      "network"
      "bluetooth"
      "wireplumber"
      "battery"
      "custom/clock"
    ];

    "custom/logo" = {
      format = i.logo;
      tooltip = false;
      menu = "on-click";
      menu-file = "${menuFile}";
      menu-actions = {
        about = "${about}";
        files = "nautilus --new-window";
        apps = "fuzzel";
        refresh = "aurora-refresh";
        lock = "swaylock -f -c ${theme.colors.base}";
        restart = "aurora-power restart";
        shutdown = "aurora-power shutdown";
        logout = "aurora-power logout";
      };
    };

    # The app you're using, in bold, like the macOS menu bar.
    "hyprland/window" = {
      format = "{class}";
      rewrite = appNames;
      max-length = 24;
      tooltip = false;
    };

    # Desktops as small dots; the one you're on is a wider pill. Hidden when
    # you only use one (see waybar.css).
    "hyprland/workspaces" = {
      format = "{icon}";
      format-icons = {
        default = "●";
        active = "●";
      };
      tooltip = false;
    };

    tray = {
      icon-size = 16;
      spacing = 10;
    };

    network = {
      format-wifi = "{icon}";
      format-icons = i.wifi;
      format-ethernet = i.wired;
      format-disconnected = i.wifiOff;
      format-disabled = i.wifiOff;
      tooltip = false;
      on-click = "${toggle} nm-connection-editor nm-connection-editor";
    };

    bluetooth = {
      format = i.bt;
      format-off = i.btOff;
      format-disabled = i.btOff;
      format-connected = i.btConnected;
      tooltip = false;
      on-click = "${toggle} blueman-manager blueman-manager";
    };

    wireplumber = {
      format = "{icon}";
      format-icons = i.volume;
      format-muted = i.muted;
      tooltip = false;
      on-click = "${toggle} com.saivert.pwvucontrol pwvucontrol";
      on-click-right = "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle";
      scroll-step = 5;
    };

    battery = {
      format = "{icon}  {capacity}%";
      format-icons = i.battery;
      format-charging = "${i.charging}  {capacity}%";
      format-plugged = "${i.charging}  {capacity}%";
      states = {
        warning = 20;
        critical = 10;
      };
      tooltip = false;
    };

    # "Tue Dec 15  6:21 AM", as on macOS.
    "custom/clock" = {
      exec = "date '+%a %b %-d  %-I:%M %p'";
      interval = 5;
      tooltip = false;
    };
  };

  # Fuzzel (the app search and the "are you sure?" prompts) in the same look.
  fuzzelIni = with theme.colors; ''
    [main]
    font=${theme.font}:size=12
    icon-theme=Papirus-Dark
    terminal=foot
    prompt="  "
    width=32
    lines=8
    horizontal-pad=20
    vertical-pad=14
    inner-pad=10
    layer=overlay

    [colors]
    background=${base}f2
    text=${text}ff
    prompt=${subtext}ff
    input=${text}ff
    match=${accent}ff
    selection=${surface}ff
    selection-text=${text}ff
    selection-match=${accent}ff
    border=${accent}99

    [border]
    width=1
    radius=${toString theme.radius}
  '';
in
{
  environment.systemPackages = [ power pkgs.libnotify ];

  environment.etc."xdg/waybar/config".text = builtins.toJSON config;
  environment.etc."xdg/waybar/style.css".text =
    theme.gtkColors
    + ''
      * {
        font-family: "${theme.font}", "${theme.iconFont}", sans-serif;
        transition: all ${theme.motion.normal} ${theme.motion.curve};
      }
    ''
    + builtins.readFile ./waybar.css;

  environment.etc."xdg/fuzzel/fuzzel.ini".text = fuzzelIni;
}
