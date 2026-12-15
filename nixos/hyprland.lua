-- Hyprland for the 16-inch MacBook Pro (M4 Pro) on Aurora NixOS.
--
-- Every choice comes from settings.json, through `aurora-desktop`, which
-- writes ~/.local/state/aurora/settings.lua each time this file loads. So
-- `aurora-desktop refresh` (or a switch in Settings) changes things live,
-- with no rebuild. desktop.nix puts `aurora_desktop`, `aurora_fallback` and
-- `hyprbars_plugin` above this file.
--
-- Hyprland 0.57 reads Lua: https://wiki.hypr.land/configuring/
-- Super is the Command (⌘) key.

local state = os.getenv("HOME") .. "/.local/state/aurora"
os.execute(aurora_desktop .. " generate hyprland >/dev/null 2>&1")
local loaded, aurora = pcall(dofile, state .. "/settings.lua")
if not loaded or type(aurora) ~= "table" then
    aurora = dofile(aurora_fallback) -- the defaults, if settings.json is broken
end

local S, theme, D = aurora.settings, aurora.theme, aurora.derived

local terminal = "foot"
local launchpad = "aurora-launchpad"
local browser  = "google-chrome-stable"
local files    = "nautilus --new-window"
local lock     = "aurora-desktop lock"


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
    scale    = tostring(S.display.scale),
})

-- Screens arranged in Settings → Displays, by name (such as "DP-1").
for _, m in ipairs(D.external_monitors) do
    hl.monitor(m)
end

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

-- Hyprland draws the pointer itself, and has to be told which cursor to
-- use; otherwise it falls back to its own blue placeholder.
local function set_cursor()
    hl.exec_cmd("hyprctl setcursor " .. theme.cursor .. " " .. theme.cursor_size)
end

-- The bar, Dock, wallpaper, notifications and screen lock all start from
-- settings.json; anything turned off there doesn't start. Control Center
-- starts with them, as the notifications part.
hl.on("hyprland.start", function ()
    set_cursor()
    hl.exec_cmd("aurora-desktop session")
    -- App Library waits in the background, so it opens instantly.
    hl.exec_cmd("aurora-launchpad --gapplication-service")
end)
hl.on("config.reloaded", set_cursor)


-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------

-- The Mac's own black arrow, the same in every app.
hl.env("XCURSOR_THEME", theme.cursor)
hl.env("XCURSOR_SIZE", tostring(theme.cursor_size))
hl.env("HYPRCURSOR_SIZE", tostring(theme.cursor_size))


-----------------------
---- LOOK AND FEEL ----
-----------------------

-- Colours, rounding and fonts are the same ones the top bar, Dock and apps use.
hl.config({
    general = {
        gaps_in     = D.gaps_in,
        gaps_out    = D.gaps_out,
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
            enabled      = S.appearance.shadows,
            range        = 18,
            render_power = 3,
            color        = 0x55000000,
        },
        -- Blur stays cheap: one pass, only behind see-through things.
        blur = {
            enabled = S.appearance.blur,
            size    = 6,
            passes  = 2,
            new_optimizations = true,
        },
    },

    cursor = {
        -- Draw the pointer in software. The Mac's hardware cursor lags behind
        -- and drifts away from where clicks land.
        no_hardware_cursors = true,
    },

    animations = {
        enabled = S.motion.enabled,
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

-- Settings → Animations → Speed scales every duration.
local function anim(leaf, speed, curve, style)
    local spec = { leaf = leaf, enabled = true, speed = speed * D.motion_scale, style = style }
    if curve == "out" then spec.bezier = curve else spec.spring = curve end
    hl.animation(spec)
end

anim("global",           6,   "out")
anim("windows",          5,   "spring")
anim("windowsIn",        4.5, "spring", "popin 92%")
anim("windowsOut",       2.5, "out",    "popin 92%")
anim("border",           4,   "out")
anim("fade",             3,   "out")
anim("layersIn",         3.5, "spring", "popin 96%")
anim("layersOut",        2,   "out",    "fade")
anim("workspaces",       5,   "glide",  "slide")
anim("specialWorkspace", 4,   "spring", "slidevert")


--------------------
---- TITLE BARS ----
--------------------

-- Windows without their own title bar get one with Mac-style buttons on the
-- left: red closes, yellow minimizes to the Dock, green zooms (click again to
-- go back). Drag the bar to move a window; double-click it to zoom.
-- Settings → Desktop & Dock → Title bars turns them off.
--
-- Every button, in our bars and in apps' own bars (Chrome, Files), goes
-- through `aurora-desktop window ...`, so they all behave the same way.
pcall(hl.plugin.load, hyprbars_plugin)
local has_bars = hl.plugin.hyprbars ~= nil -- false if the plugin couldn't load

local zoom = "aurora-desktop window zoom"

if has_bars then
hl.config({
    plugin = {
        hyprbars = {
            enabled               = S.windows.titleBars,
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
            -- Symbols always show, so it's clear what each button does.
            icon_on_hover         = false,
            -- Buttons go grey on windows you aren't using, as on macOS.
            inactive_button_color = theme.surface,
            on_double_click       = zoom,
        },
    },
})

-- Red, yellow, green, left to right.
local function button(color, symbol_color, icon, action)
    hl.plugin.hyprbars.add_button({
        bg_color = color,
        fg_color = symbol_color,
        size     = 14,
        icon     = icon,
        action   = action,
    })
end
button(theme.close,    "rgb(4d0000)", "×", "aurora-desktop window close")
button(theme.minimize, "rgb(5a3e00)", "−", "aurora-desktop window minimize")
button(theme.zoom,     "rgb(003d00)", "+", zoom)
end


---------------
---- INPUT ----
---------------

hl.config({
    input = {
        kb_layout    = S.input.keyboardLayout,
        -- 1: the window under the pointer becomes active; 0: only on click.
        follow_mouse = S.windows.focusFollowsMouse and 1 or 0,
        sensitivity  = S.input.pointerSpeed,
        touchpad = {
            natural_scroll       = S.input.naturalScroll,
            tap_to_click         = S.input.tapToClick,
            clickfinger_behavior = true, -- two-finger click = right click, as on macOS
            disable_while_typing = true,
        },
    },
})

-- Three-finger swipe left and right switches desktops; the desktop follows
-- your fingers and glides the rest of the way.
if S.input.threeFingerSwipe then
    hl.gesture({
        fingers   = 3,
        direction = "horizontal",
        action    = "workspace",
    })
end


---------------------
---- KEYBINDINGS ----
---------------------

local mod = "SUPER"

hl.bind(mod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mod .. " + Space",  hl.dsp.exec_cmd(launchpad))
hl.bind(mod .. " + SHIFT + Space", hl.dsp.exec_cmd("fuzzel --config " .. state .. "/fuzzel.ini"))
hl.bind(mod .. " + B",      hl.dsp.exec_cmd(browser))
hl.bind(mod .. " + E",      hl.dsp.exec_cmd(files))
hl.bind(mod .. " + comma",  hl.dsp.exec_cmd("aurora-settings"))
hl.bind(mod .. " + Q",      hl.dsp.window.close())
hl.bind(mod .. " + M",      hl.dsp.exec_cmd("aurora-desktop window minimize"))
hl.bind(mod .. " + CTRL + F", hl.dsp.exec_cmd("aurora-desktop window zoom"))
hl.bind(mod .. " + V",      hl.dsp.window.float({ action = "toggle" }))
hl.bind(mod .. " + J",      hl.dsp.layout("togglesplit"))
hl.bind(mod .. " + L",      hl.dsp.exec_cmd(lock))
hl.bind(mod .. " + N",      hl.dsp.exec_cmd("aurora-desktop panel"))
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

-- Window style (Settings → Desktop & Dock → Windows):
--   overlapping: like macOS. Windows open centred at a comfortable size and
--                overlap; zoom fills the space between the menu bar and Dock.
--   tiled:       windows sit side by side; zoom gives a window its own desktop.
-- ⌘V floats or tiles one window either way.
if S.windows.style ~= "tiled" then
    hl.window_rule({
        name  = "overlapping-windows",
        match = { class = ".*" },
        float = true,
    })
    -- Only normal windows: dialogs that already float keep their own size.
    hl.window_rule({
        name   = "overlapping-window-size",
        match  = { class = ".*", float = false },
        size   = { "monitor_w*0.7", "monitor_h*0.75" },
        center = true,
    })
end

-- Apps asking to minimize (Chrome's yellow button) go to the Dock like ours.
hl.on("window.minimize", function (w, minimized)
    if w and minimized ~= false and minimized ~= 0 then
        hl.exec_cmd("aurora-desktop window minimize " .. w.address)
    end
end)

-- Clicking a minimized window in the Dock brings it back to this desktop.
hl.on("window.active", function (w)
    if w and w.workspace and w.workspace.name == "special:minimized" then
        hl.exec_cmd("aurora-desktop window restore " .. w.address)
    end
end)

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

-- Apps that draw their own title bar (Chrome, Files, Settings)
-- skip Hyprland's, so there's one bar, with the buttons on the left.
if has_bars then
    hl.window_rule({
        name  = "own-title-bar",
        match = { class = "^(google-chrome|org\\.gnome\\.Nautilus|dev\\.aurora\\..*)$" },
        ["hyprbars:no_bar"] = true,
    })
end

-- Settings opens as a floating, centred window, like on macOS.
hl.window_rule({
    name   = "settings-window",
    match  = { class = "^dev\\.aurora\\.Settings$" },
    float  = true,
    size   = { 980, 680 },
    center = true,
})

-- The battery limit's password prompt floats too.
hl.window_rule({
    name   = "float-helpers",
    match  = { class = "^aurora-apply$" },
    float  = true,
    center = true,
})

-- See-through surfaces blur what's behind them.
hl.layer_rule({
    name  = "blur-panels",
    match = { namespace = "^(aurora-notification|nwg-dock|aurora-popup)$" },
    blur  = true,
    ignore_alpha = 0.3,
})

-- Aurora's popups (App Library, Control Center, the menu-bar menus) and
-- notification banners animate themselves: popups grow out of the icon or
-- corner you clicked, banners slide in.
hl.layer_rule({
    name    = "aurora-popups-own-motion",
    match   = { namespace = "^(aurora-popup|aurora-notification)$" },
    no_anim = true,
})
