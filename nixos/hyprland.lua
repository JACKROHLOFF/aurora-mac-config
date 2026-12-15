-- Hyprland for the 16-inch MacBook Pro (M4 Pro) on Aurora NixOS.
--
-- desktop.nix puts `settings` (from settings.json), `theme` (from theme.nix)
-- and `hyprbars_plugin` above this file.
-- Hyprland 0.57 reads Lua: https://wiki.hypr.land/configuring/
-- Super is the Command (⌘) key.

local terminal = "foot"
local launcher = "fuzzel"
local browser  = "google-chrome-stable"
local files    = "nautilus --new-window"
local lock     = "swaylock -f -c " .. theme.base:match("%x+")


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

-- aurora-wallpaper, aurora-bar and aurora-notifications come from
-- desktop.nix; aurora-refresh restarts them after a change.
hl.on("hyprland.start", function ()
    hl.exec_cmd("aurora-wallpaper")
    hl.exec_cmd("aurora-bar")
    hl.exec_cmd("aurora-notifications")
    -- Runs in the background to ask for Wi-Fi passwords. No tray icon: the
    -- bar already shows Wi-Fi.
    hl.exec_cmd("nm-applet")
    hl.exec_cmd("swayidle -w timeout " .. settings.lock_after_seconds .. " '" .. lock .. "' before-sleep '" .. lock .. "'")
end)


-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------

-- The normal arrow cursor, the same in every app.
hl.env("XCURSOR_THEME", theme.cursor)
hl.env("XCURSOR_SIZE", tostring(theme.cursor_size))
hl.env("HYPRCURSOR_SIZE", tostring(theme.cursor_size))


-----------------------
---- LOOK AND FEEL ----
-----------------------

-- Colours, rounding and fonts come from theme.nix, the same values the top
-- bar and apps use.
hl.config({
    general = {
        gaps_in     = 5,
        gaps_out    = 10,
        border_size = 1,
        col = {
            active_border   = theme.accent,
            inactive_border = theme.surface,
        },
        resize_on_border = true,
        allow_tearing    = false,
        layout           = "dwindle",
    },

    decoration = {
        rounding       = theme.radius,
        rounding_power = 2,
        -- A soft shadow under every window, like macOS.
        shadow = {
            enabled      = true,
            range        = 18,
            render_power = 3,
            color        = 0x55000000,
        },
        -- Blur stays cheap: one pass, only behind see-through things.
        blur = {
            enabled = true,
            size    = 4,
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
        background_color        = theme.base,
        focus_on_activate       = true, -- an app asking for attention comes forward
    },
})


----------------
---- MOTION ----
----------------

-- Things move on springs, so they speed up and settle naturally instead of
-- following a fixed timer. Kept few and light.
--
-- `spring`: windows opening, moving and resizing. Slightly under-damped, so
--           a window lands with the smallest settle.
-- `glide`:  desktops sliding sideways, critically damped (no bounce), like a
--           three-finger swipe on a Mac.
-- `out`:    fades and colour changes, a quick start that eases off.
hl.curve("spring", { type = "spring", mass = 1, stiffness = 280, damping = 27 })
hl.curve("glide",  { type = "spring", mass = 1, stiffness = 210, damping = 29 })
hl.curve("out",    { type = "bezier", points = { {0.22, 1}, {0.36, 1} } })

hl.animation({ leaf = "global",        enabled = true, speed = 6,   bezier = "out" })
hl.animation({ leaf = "windows",       enabled = true, speed = 5,   spring = "spring" })
hl.animation({ leaf = "windowsIn",     enabled = true, speed = 4.5, spring = "spring", style = "popin 92%" })
hl.animation({ leaf = "windowsOut",    enabled = true, speed = 2.5, bezier = "out",    style = "popin 92%" })
hl.animation({ leaf = "border",        enabled = true, speed = 4,   bezier = "out" })
hl.animation({ leaf = "fade",          enabled = true, speed = 3,   bezier = "out" })
hl.animation({ leaf = "layersIn",      enabled = true, speed = 3.5, spring = "spring", style = "popin 96%" })
hl.animation({ leaf = "layersOut",     enabled = true, speed = 2,   bezier = "out",    style = "fade" })
hl.animation({ leaf = "workspaces",    enabled = true, speed = 5,   spring = "glide",  style = "slide" })
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 4, spring = "spring", style = "slidevert" })


--------------------
---- TITLE BARS ----
--------------------

-- Every window gets a title bar with Mac-style buttons on the left: red
-- closes, green fills the screen (click again to go back). Drag the bar to
-- move a floating window; double-click it to fill the screen.
hl.plugin.load(hyprbars_plugin)

local fill_screen = [[hyprctl dispatch 'hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })']]

hl.config({
    plugin = {
        hyprbars = {
            bar_height            = 30,
            bar_color             = theme.mantle,
            ["col.text"]          = theme.text,
            bar_text_font         = theme.font,
            bar_text_size         = 11,
            bar_text_weight       = "medium",
            bar_buttons_alignment = "left",
            bar_padding           = 12,
            bar_button_padding    = 8,
            bar_part_of_window    = true,
            bar_precedence_over_border = true,
            icon_on_hover         = true,
            -- Buttons go grey on windows you aren't using, as on macOS.
            inactive_button_color = theme.surface,
            on_double_click       = fill_screen,
        },
    },
})

hl.plugin.hyprbars.add_button({
    bg_color = theme.close,
    fg_color = "rgb(4d0000)",
    size     = 13,
    icon     = "✕",
    action   = "hyprctl dispatch 'hl.dsp.window.close()'",
})

hl.plugin.hyprbars.add_button({
    bg_color = theme.zoom,
    fg_color = "rgb(003d00)",
    size     = 13,
    icon     = "+",
    action   = fill_screen,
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

-- Three-finger swipe left and right switches desktops; the desktop follows
-- your fingers and glides the rest of the way.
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
hl.bind(mod .. " + E",      hl.dsp.exec_cmd(files))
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

-- Desktops 1 to 10 (key 0 is 10); add Shift to move the window there.
for i = 1, 10 do
    local key = i % 10
    hl.bind(mod .. " + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind(mod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

-- Scroll through desktops; drag windows with ⌘ + click, resize with ⌘ + right-click.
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

-- Apps that draw their own title bar with tabs or a toolbar (Chrome, Files)
-- skip Hyprland's, so there's one bar, with the buttons on the left.
hl.window_rule({
    name  = "own-title-bar",
    match = { class = "^(google-chrome|org\\.gnome\\.Nautilus)$" },
    ["hyprbars:no_bar"] = true,
})

-- Settings windows open floating and centred, like small macOS panels.
hl.window_rule({
    name   = "float-settings-tools",
    match  = { class = "^(com.saivert.pwvucontrol|nm-connection-editor|blueman-manager|nwg-displays)$" },
    float  = true,
    center = true,
})
