-- Hyprland for the 16-inch MacBook Pro (M4 Pro) on Aurora NixOS.
--
-- desktop.nix puts a `settings` table (from settings.json) above this file.
-- Hyprland 0.57 reads Lua: https://wiki.hypr.land/configuring/
-- Super is the Command (⌘) key.

local terminal = "foot"
local launcher = "fuzzel"
local browser  = "firefox"
local lock     = "swaylock -f -c 1e1e2e"


------------------
---- DISPLAYS ----
------------------

-- The built-in screen shows the whole 3456x2234 panel, notch included. The
-- top bar is exactly as tall as the notch strip, so windows start below the
-- camera, like the macOS menu bar.
hl.monitor({
    output   = "eDP-1",
    mode     = "preferred",
    position = "0x0",
    scale    = settings.scale,
})

-- Any other display: its best mode, placed automatically.
hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = "auto",
})


-------------------
---- AUTOSTART ----
-------------------

hl.on("hyprland.start", function ()
    hl.exec_cmd("waybar -c /etc/xdg/waybar/config -s /etc/xdg/waybar/style.css")
    hl.exec_cmd("mako")
    hl.exec_cmd("nm-applet --indicator")
    hl.exec_cmd("blueman-applet")
    hl.exec_cmd("swayidle -w timeout " .. settings.lock_after_seconds .. " '" .. lock .. "' before-sleep '" .. lock .. "'")
end)


-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")


-----------------------
---- LOOK AND FEEL ----
-----------------------

hl.config({
    general = {
        gaps_in     = 4,
        gaps_out    = 8,
        border_size = 2,
        col = {
            active_border   = settings.accent,
            inactive_border = "rgba(595959aa)",
        },
        resize_on_border = true,
        allow_tearing    = false,
        layout           = "dwindle",
    },

    decoration = {
        rounding       = 10,
        rounding_power = 2,
        shadow = {
            enabled      = true,
            range        = 4,
            render_power = 3,
            color        = 0xee1a1a1a,
        },
        blur = {
            enabled = true,
            size    = 3,
            passes  = 1,
        },
    },

    cursor = {
        -- Draw the pointer in software. The Mac's hardware cursor lags behind
        -- and drifts away from where clicks land.
        no_hardware_cursors = true,
    },

    animations = {
        enabled = true,
    },

    dwindle = {
        preserve_split = true,
    },

    misc = {
        force_default_wallpaper = 0,
        disable_hyprland_logo   = true,
        background_color        = 0xff1e1e2e,
    },
})


--------------------
---- TITLE BARS ----
--------------------

-- Every window gets a title bar with Mac-style buttons on the left: red
-- closes, green fills the screen (click again to go back). Drag the bar to
-- move a floating window; double-click it to fill the screen.
hl.plugin.load(hyprbars_plugin)

hl.config({
    plugin = {
        hyprbars = {
            bar_height            = 28,
            bar_color             = "rgb(181825)",
            ["col.text"]          = "rgb(cdd6f4)",
            bar_text_font         = "Noto Sans",
            bar_text_size         = 11,
            bar_buttons_alignment = "left",
            bar_padding           = 10,
            bar_button_padding    = 8,
            bar_part_of_window    = true,
            bar_precedence_over_border = true,
            icon_on_hover         = true,
            on_double_click       = [[hyprctl dispatch 'hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })']],
        },
    },
})

hl.plugin.hyprbars.add_button({
    bg_color = "rgb(ff5f57)",
    fg_color = "rgb(4d0000)",
    size     = 13,
    icon     = "✕",
    action   = "hyprctl dispatch 'hl.dsp.window.close()'",
})

hl.plugin.hyprbars.add_button({
    bg_color = "rgb(28c840)",
    fg_color = "rgb(003d00)",
    size     = 13,
    icon     = "+",
    action   = [[hyprctl dispatch 'hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })']],
})


---------------
---- INPUT ----
---------------

hl.config({
    input = {
        kb_layout    = settings.keyboard_layout,
        follow_mouse = 1,
        sensitivity  = 0,
        touchpad = {
            natural_scroll       = settings.natural_scroll,
            clickfinger_behavior = true, -- two-finger click = right click, as on macOS
            disable_while_typing = true,
        },
    },
})

-- Three-finger swipe left and right switches workspaces.
hl.gesture({
    fingers   = 3,
    direction = "horizontal",
    action    = "workspace",
})


---------------------
---- KEYBINDINGS ----
---------------------

local mod = "SUPER"

hl.bind(mod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mod .. " + Space",  hl.dsp.exec_cmd(launcher))
hl.bind(mod .. " + B",      hl.dsp.exec_cmd(browser))
hl.bind(mod .. " + Q",      hl.dsp.window.close())
hl.bind(mod .. " + V",      hl.dsp.window.float({ action = "toggle" }))
hl.bind(mod .. " + J",      hl.dsp.layout("togglesplit"))
hl.bind(mod .. " + L",      hl.dsp.exec_cmd(lock))
hl.bind(mod .. " + SHIFT + M", hl.dsp.exec_cmd("hyprctl dispatch 'hl.dsp.exit()'"))

-- Screenshots to the clipboard, as on macOS: whole screen, or drag an area.
hl.bind(mod .. " + SHIFT + 3", hl.dsp.exec_cmd('grim - | wl-copy'))
hl.bind(mod .. " + SHIFT + 4", hl.dsp.exec_cmd('grim -g "$(slurp)" - | wl-copy'))

-- Move focus with the arrow keys.
hl.bind(mod .. " + left",  hl.dsp.focus({ direction = "left" }))
hl.bind(mod .. " + right", hl.dsp.focus({ direction = "right" }))
hl.bind(mod .. " + up",    hl.dsp.focus({ direction = "up" }))
hl.bind(mod .. " + down",  hl.dsp.focus({ direction = "down" }))

-- Workspaces 1 to 10 (key 0 is 10); add Shift to move the window there.
for i = 1, 10 do
    local key = i % 10
    hl.bind(mod .. " + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind(mod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

-- Scroll through workspaces; drag windows with ⌘ + click, resize with ⌘ + right-click.
hl.bind(mod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))
hl.bind(mod .. " + mouse:272",  hl.dsp.window.drag(),   { mouse = true })
hl.bind(mod .. " + mouse:273",  hl.dsp.window.resize(), { mouse = true })

-- Volume, brightness and media keys. These also work on the lock screen.
hl.bind("XF86AudioRaiseVolume",  hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume",  hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"),      { locked = true, repeating = true })
hl.bind("XF86AudioMute",         hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"),     { locked = true })
hl.bind("XF86AudioMicMute",      hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"),   { locked = true })
hl.bind("XF86MonBrightnessUp",   hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%+"),                  { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%-"),                  { locked = true, repeating = true })
hl.bind("XF86AudioNext",  hl.dsp.exec_cmd("playerctl next"),       { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd("playerctl previous"),   { locked = true })

-- The keyboard backlight follows the room's light on its own (Aurora's
-- aurora-kbd-light service), so it has no keys here.


------------------------
---- WINDOW RULES ------
------------------------

hl.window_rule({
    -- Ignore apps that ask to maximize themselves.
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})

hl.window_rule({
    -- Fix some dragging issues with XWayland.
    name  = "fix-xwayland-drags",
    match = {
        class      = "^$",
        title      = "^$",
        xwayland   = true,
        float      = true,
        fullscreen = false,
        pin        = false,
    },
    no_focus = true,
})

-- Settings windows open floating, like small macOS panels.
hl.window_rule({
    name  = "float-settings-tools",
    match = { class = "^(com.saivert.pwvucontrol|nm-connection-editor|blueman-manager|nwg-displays)$" },
    float = true,
})
