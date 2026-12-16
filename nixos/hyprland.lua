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
--
-- Adaptive refresh (ProMotion): the panel runs anywhere from 24 to 120 Hz,
-- slowing down when nothing moves. 1 always, 2 only for full-screen apps,
-- 0 off. Settings → Displays.
hl.monitor({
    output   = "eDP-1",
    mode     = "preferred",
    position = "0x0",
    scale    = tostring(S.display.scale),
    vrr      = tonumber(S.display.panelVrr) or 0,
})

-- Screens arranged in Settings → Displays, by name (such as "DP-1").
for _, m in ipairs(D.external_monitors) do
    hl.monitor(m)
end

-- Any other display: its best mode, placed automatically, without
-- adaptive refresh (some external screens flicker with it).
hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = "auto",
    vrr      = 0,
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
    -- HDR videos and games switch the screen to HDR while they're full screen.
    render = { cm_auto_hdr = S.display.autoHdr == false and 0 or 1 },
    general = {
        gaps_in     = D.gaps_in,
        gaps_out    = D.gaps_out,
        -- The outline: Settings → Appearance → Colours (the accent unless
        -- you pick your own; two colours make a gradient).
        border_size = D.outline_width,
        col = {
            active_border   = D.outline_gradient
                and { colors = { theme.outline, theme.outlineEnd }, angle = 45 }
                or theme.outline,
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
        -- Blur stays cheap: two small passes, only behind see-through things.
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
        -- The pointer stays where you left it when a window is brought
        -- forward (Dock, ⌘Tab), as on macOS.
        no_warps = true,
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
        -- If the lock screen ever stops, `aurora-desktop lock` can lock again
        -- instead of leaving a red "lock screen crashed" screen.
        allow_session_lock_restore = true,
        -- Adaptive refresh, again: Hyprland only applies a screen's own vrr
        -- (above) when this changes, so it follows the built-in screen's
        -- choice. External screens keep their own vrr = 0.
        vrr = tonumber(S.display.panelVrr) or 0,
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
hl.curve("linear", { type = "bezier", points = { {0, 0}, {1, 1} } })

-- Settings → Animations → Speed scales every duration.
local function anim(leaf, speed, curve, style)
    local spec = { leaf = leaf, enabled = true, speed = speed * D.motion_scale, style = style }
    if curve == "out" or curve == "linear" then spec.bezier = curve else spec.spring = curve end
    hl.animation(spec)
end

anim("global",           6,   "out")
anim("windows",          5,   "spring")
anim("windowsIn",        4.5, "spring", "popin 92%")
-- Closing only fades, without shrinking: a closing window stops updating
-- its outline and title bar, so if it shrank they'd linger at full size
-- after the window had gone. Fading keeps the three as one piece.
anim("windowsOut",       2.5, "out",    "popin 100%")
anim("border",           4,   "out")
-- A gradient outline can slowly turn around the window (10 seconds a
-- turn); it never speeds up with the other animations.
if D.outline_gradient and D.outline_turning then
    hl.animation({ leaf = "borderangle", enabled = true, speed = 100, bezier = "linear", style = "loop" })
else
    hl.animation({ leaf = "borderangle", enabled = false })
end
anim("fade",             3,   "out")
anim("layersIn",         3.5, "spring", "popin 96%")
anim("layersOut",        2,   "out",    "fade")
anim("workspaces",       5,   "glide",  "slide")
anim("specialWorkspace", 4,   "spring", "slidevert")


--------------------
---- TITLE BARS ----
--------------------

-- Every window gets a title bar with Mac-style buttons on the left: red
-- closes, yellow minimizes to the Dock, green zooms (fills the space between
-- the menu bar and the Dock; click again to go back). Drag the bar to move a
-- window; double-click it to zoom. Settings → Desktop & Dock → Title bars
-- turns them off.
--
-- Apps (Chrome, Files) get this bar instead of drawing their own buttons,
-- because Hyprland ignores an app's own minimize button. Only our apps keep
-- their own bar (D.own_title_bar); their buttons call aurora-desktop too.
pcall(hl.plugin.load, hyprbars_plugin)
local has_bars = hl.plugin.hyprbars ~= nil -- false if the plugin couldn't load

local zoom = "aurora-desktop window zoom"

if has_bars then
hl.config({
    plugin = {
        hyprbars = {
            enabled               = S.windows.titleBars,
            bar_height            = theme.control,
            bar_color             = theme.titleBar,
            -- Dark text on a light title bar, light on a dark one.
            ["col.text"]          = theme.titleBarText,
            bar_text_font         = theme.font,
            bar_text_size         = 11,
            bar_text_weight       = "medium",
            bar_buttons_alignment = "left",
            bar_padding           = theme.space.md,
            bar_button_padding    = theme.space.sm,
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
        -- "adaptive": faster moves go further, as on macOS; "flat": they don't.
        accel_profile = S.input.acceleration == "flat" and "flat" or "adaptive",
        touchpad = {
            natural_scroll       = S.input.naturalScroll,
            tap_to_click         = S.input.tapToClick,
            clickfinger_behavior = true, -- two-finger click = right click, as on macOS
            disable_while_typing = true,
            scroll_factor        = math.max(0.25, math.min(2, tonumber(S.input.scrollSpeed) or 1)),
        },
    },
    -- Keep swiping to pass more than one desktop.
    gestures = {
        workspace_swipe_forever = S.input.continuousSwipe == true,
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

-- Laid out like macOS (⌘ is Super, ⌥ is Alt, ⌃ is Ctrl). Linux apps expect
-- Ctrl where Mac apps expect ⌘, so ⌘ + a key reaches the app as Ctrl + that
-- key (⌘C copies, ⌘T opens a tab), and the Mac's text keys are turned into
-- Linux's (⌥← jumps a word, ⌘← goes to the start of the line). Desktops
-- moved to ⌃, as on the Mac, so ⌘ + a number reaches the app (Chrome tabs).

local mod = "SUPER"
-- Window style: overlapping (every window floats, like macOS) or tiled.
local overlapping = S.windows.style ~= "tiled"
local send = hl.dsp.send_shortcut
local function active() return hl.get_active_window() end

-- Terminals use Ctrl + C to stop a program, so they get Ctrl + Shift instead.
local terminals = { foot = true }
-- Our own apps don't know Ctrl + W, so ⌘W closes their window directly.
local function closes_directly(w)
    return terminals[w.class] or w.class:find("^dev%.aurora%.") ~= nil
end
local function in_terminal()
    local w = active()
    return w ~= nil and terminals[w.class] == true
end

-- The Claude app has a terminal inside it, where Ctrl + C stops a program
-- instead of copying. In that app ⌘C ⌘V ⌘X send the old Copy, Paste and Cut
-- keys (Ctrl + Insert, Shift + Insert, Shift + Delete): its terminal leaves
-- them to the app, and its chat box copies and pastes with them too.
local insert_keys = { ["com.anthropic.Claude"] = true }
local edit_keys = { c = { "CTRL", "Insert" }, v = { "SHIFT", "Insert" }, x = { "SHIFT", "Delete" } }

-- ⌘ + key in an app → `mods` + `key` (`term` instead in a terminal; `edit`,
-- a { mods, key } pair, instead in the apps listed in insert_keys).
local function app_key(keys, mods, key, term, edit)
    hl.bind(keys, function()
        local m, k = mods, key
        local w = active()
        if term and w and terminals[w.class] then
            m = term
        elseif edit and w and insert_keys[w.class] then
            m, k = edit[1], edit[2]
        end
        hl.dispatch(send({ mods = m, key = k }))
    end, { repeating = true })
end

-- Every app's own ⌘ shortcuts: ⌘C ⌘V ⌘X ⌘A ⌘S ⌘F ⌘T ⌘N ⌘R ⌘L ⌘P ⌘O…,
-- and with ⇧ (⇧⌘T reopens a tab, ⇧⌘Z redoes). ⌘F ⌘K ⌘H ⌘M ⌘Q ⌘W are below.
for key in ("abcdegijlnoprstuvxy"):gmatch(".") do
    app_key(mod .. " + " .. key, "CTRL", key, "CTRL + SHIFT", edit_keys[key])
    app_key(mod .. " + SHIFT + " .. key, "CTRL + SHIFT", key)
end
-- ⌘Z undoes: Ctrl + Z in apps; in a terminal Ctrl + / (sent as Ctrl + _,
-- the shell's and Claude Code's undo), since Ctrl + Z there pauses a program.
hl.bind(mod .. " + z", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "slash" }))
    else hl.dispatch(send({ mods = "CTRL", key = "z" })) end
end, { repeating = true })
app_key(mod .. " + SHIFT + z", "CTRL + SHIFT", "z")
for key in ("fkw"):gmatch(".") do app_key(mod .. " + SHIFT + " .. key, "CTRL + SHIFT", key) end
-- ⌘K clears the terminal (Ctrl + L); ⌘F searches it (foot's Ctrl + Shift + R).
hl.bind(mod .. " + k", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "l" }))
    else hl.dispatch(send({ mods = "CTRL", key = "k" })) end
end)
hl.bind(mod .. " + f", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL + SHIFT", key = "r" }))
    else hl.dispatch(send({ mods = "CTRL", key = "f" })) end
end)
-- ⌘1…⌘9 pick a tab; ⌘+ ⌘- ⌘0 zoom; ⌘/ and ⌘Return as in the app.
for i = 0, 9 do app_key(mod .. " + " .. i, "CTRL", tostring(i)) end
app_key(mod .. " + equal",  "CTRL", "equal")
app_key(mod .. " + minus",  "CTRL", "minus")
app_key(mod .. " + slash",  "CTRL", "slash")
app_key(mod .. " + Return", "CTRL", "Return")
-- ⌘[ ⌘] back and forward; ⇧⌘[ ⇧⌘] and ⌥⌘← ⌥⌘→ the previous and next tab.
app_key(mod .. " + bracketleft",  "ALT", "Left")
app_key(mod .. " + bracketright", "ALT", "Right")
app_key(mod .. " + SHIFT + bracketleft",  "CTRL", "Page_Up")
app_key(mod .. " + SHIFT + bracketright", "CTRL", "Page_Down")
app_key(mod .. " + ALT + left",  "CTRL", "Page_Up")
app_key(mod .. " + ALT + right", "CTRL", "Page_Down")

-- Moving in text: ⌘← ⌘→ start and end of the line, ⌘↑ ⌘↓ of the document,
-- ⌥← ⌥→ a word at a time; add ⇧ to select. ⌥⌫ deletes a word, ⌘⌫ the line.
for _, sel in ipairs({ "", "SHIFT" }) do
    local plus = sel == "" and "" or " + " .. sel
    local with = sel == "" and "" or sel .. " + "
    app_key(mod .. plus .. " + left",  sel, "Home")
    app_key(mod .. plus .. " + right", sel, "End")
    app_key(mod .. plus .. " + up",    with .. "CTRL", "Home")
    app_key(mod .. plus .. " + down",  with .. "CTRL", "End")
    app_key("ALT" .. plus .. " + left",  with .. "CTRL", "Left")
    app_key("ALT" .. plus .. " + right", with .. "CTRL", "Right")
end
app_key("ALT + BackSpace", "CTRL", "BackSpace")
hl.bind(mod .. " + BackSpace", function()
    if in_terminal() then
        hl.dispatch(send({ mods = "CTRL", key = "u" }))
    else
        hl.dispatch(send({ mods = "SHIFT", key = "Home" }))
        hl.dispatch(send({ mods = "", key = "BackSpace" }))
    end
end, { repeating = true })

-- Windows and apps.
-- ⌘W closes the tab or window; ⌘Q quits the app (all its windows);
-- ⌘H hides the app and ⌥⌘H the others; ⌘M minimizes; ⌃⌘F zooms;
-- ⌥⌘Esc force quits.
local function each(windows, fn)
    for _, w in ipairs(windows) do
        if w.mapped and not (w.workspace and w.workspace.special) then fn(w) end
    end
end
local function hide(w)
    hl.dispatch(hl.dsp.window.move({ workspace = "special:minimized", window = "address:" .. w.address, follow = false }))
end
hl.bind(mod .. " + w", function()
    local w = active()
    if not w then return end
    if closes_directly(w) then hl.dispatch(hl.dsp.window.close())
    else hl.dispatch(send({ mods = "CTRL", key = "w" })) end
end)
hl.bind(mod .. " + q", function()
    local w = active()
    if not w then return end
    for _, o in ipairs(hl.get_windows({ class = w.class })) do
        hl.dispatch(hl.dsp.window.close({ window = "address:" .. o.address }))
    end
end)
hl.bind(mod .. " + h", function()
    local w = active()
    if w then each(hl.get_windows({ class = w.class }), hide) end
end)
hl.bind(mod .. " + ALT + h", function()
    local w = active()
    if not w or not w.workspace then return end
    each(hl.get_workspace_windows(w.workspace.id), function(o)
        if o.class ~= w.class then hide(o) end
    end)
end)
hl.bind(mod .. " + m",        hl.dsp.exec_cmd("aurora-desktop window minimize"))
hl.bind(mod .. " + CTRL + f", hl.dsp.exec_cmd("aurora-desktop window zoom"))
hl.bind(mod .. " + ALT + Escape", hl.dsp.window.kill())

-- ⌘Tab: the app you used before; keep ⌘ down and press Tab again to go
-- further back, ⇧ to go the other way. ⌘` goes through this app's windows.
local switching = nil
local function app_order()
    local seen, apps = {}, {}
    local list = {}
    each(hl.get_windows(), function(w) table.insert(list, w) end)
    table.sort(list, function(a, b) return a.focus_history_id < b.focus_history_id end)
    for _, w in ipairs(list) do
        if not seen[w.class] then seen[w.class] = true; table.insert(apps, w.address) end
    end
    return apps
end
local function switch_app(step)
    -- A new round if ⌘ was let go (or, should that be missed, after a pause).
    if not switching or os.time() - switching.time > 2 then
        switching = { apps = app_order(), at = 1 }
    end
    switching.time = os.time()
    local n = #switching.apps
    if n < 2 then return end
    switching.at = (switching.at - 1 + step) % n + 1
    hl.dispatch(hl.dsp.focus({ window = "address:" .. switching.apps[switching.at] }))
    hl.dispatch(hl.dsp.window.bring_to_top())
end
hl.bind(mod .. " + Tab",         function() switch_app(1) end)
hl.bind(mod .. " + SHIFT + Tab", function() switch_app(-1) end)
for _, k in ipairs({ "Super_L", "Super_R" }) do
    hl.bind(mod .. " + " .. k, function() switching = nil end, { release = true })
end
hl.bind(mod .. " + grave", function()
    local w = active()
    if not w then return end
    local oldest = nil
    each(hl.get_windows({ class = w.class }), function(o)
        if o.address ~= w.address and (not oldest or o.focus_history_id > oldest.focus_history_id) then oldest = o end
    end)
    if oldest then
        hl.dispatch(hl.dsp.focus({ window = "address:" .. oldest.address }))
        hl.dispatch(hl.dsp.window.bring_to_top())
    end
end)

-- The system.
hl.bind(mod .. " + Space",       hl.dsp.exec_cmd(launchpad))
hl.bind(mod .. " + ALT + Space", hl.dsp.exec_cmd("fuzzel --config " .. state .. "/fuzzel.ini"))
hl.bind(mod .. " + comma",       hl.dsp.exec_cmd("aurora-settings"))
hl.bind(mod .. " + CTRL + q",    hl.dsp.exec_cmd(lock))
hl.bind(mod .. " + SHIFT + q",   hl.dsp.exec_cmd("aurora-desktop power logout"))
hl.bind(mod .. " + ALT + SHIFT + q", hl.dsp.exit())

-- The Mac's own keys in the top row: Spotlight (App Library) and Do Not Disturb.
hl.bind("code:225", hl.dsp.exec_cmd(launchpad))
hl.bind("code:599", hl.dsp.exec_cmd("aurora-desktop switch dnd"))

-- Screenshots, as on macOS: ⇧⌘3 the screen, ⇧⌘4 an area you drag. Each is
-- saved in Downloads and copied, so it's ready to paste too. Add ⌃ to only
-- copy it.
local shot = 'mkdir -p "$HOME/Downloads" && f="$HOME/Downloads/Screenshot $(date "+%Y-%m-%d at %H.%M.%S").png" && '
local saved = ' "$f" && wl-copy --type image/png < "$f" && notify-send -i "$f" "Screenshot" "Saved to Downloads and copied"'
hl.bind(mod .. " + SHIFT + 3", hl.dsp.exec_cmd(shot .. "grim" .. saved))
hl.bind(mod .. " + SHIFT + 4", hl.dsp.exec_cmd(shot .. 'g="$(slurp)" && grim -g "$g"' .. saved))
hl.bind(mod .. " + CTRL + SHIFT + 3", hl.dsp.exec_cmd('grim - | wl-copy'))
hl.bind(mod .. " + CTRL + SHIFT + 4", hl.dsp.exec_cmd('g="$(slurp)" && grim -g "$g" - | wl-copy'))

-- Desktops, as on macOS: ⌃← ⌃→ the one beside, ⌃1 to ⌃0 desktop 1 to 10
-- (add ⇧ to take the window there).
hl.bind("CTRL + left",  hl.dsp.focus({ workspace = "e-1" }))
hl.bind("CTRL + right", hl.dsp.focus({ workspace = "e+1" }))
for i = 1, 10 do
    local key = i % 10
    hl.bind("CTRL + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind("CTRL + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

-- Arranging windows (macOS has no keys for these): ⌃⌥ arrows move between
-- windows; in tiled style, ⌃⌥V floats a window or tiles it again, ⌃⌥J
-- stacks side-by-side windows or puts them back.
hl.bind("CTRL + ALT + left",  hl.dsp.focus({ direction = "left" }))
hl.bind("CTRL + ALT + right", hl.dsp.focus({ direction = "right" }))
hl.bind("CTRL + ALT + up",    hl.dsp.focus({ direction = "up" }))
hl.bind("CTRL + ALT + down",  hl.dsp.focus({ direction = "down" }))
if not overlapping then
    hl.bind("CTRL + ALT + v", hl.dsp.window.float({ action = "toggle" }))
end
hl.bind("CTRL + ALT + j",     hl.dsp.layout("togglesplit"))

-- Scroll through desktops with ⌘; move a window by dragging with ⌃⌘ held
-- (as on macOS), resize it with ⌃⌘ + right-click.
hl.bind(mod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))
hl.bind(mod .. " + CTRL + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mod .. " + CTRL + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Volume, brightness and media keys. These also work on the lock screen.
-- Reuse one overlay during key repeat. Start it on demand if it isn't running.
local function volume_key(key, command, repeating)
    local show = "busctl --user call dev.aurora.Volume /dev/aurora/Volume org.freedesktop.Application Activate 'a{sv}' 0"
    hl.bind(key, hl.dsp.exec_cmd(command .. " && (" .. show .. " 2>/dev/null || aurora-volume)"),
            { locked = true, repeating = repeating })
end
volume_key("XF86AudioRaiseVolume", "wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+", true)
volume_key("XF86AudioLowerVolume", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-", true)
volume_key("XF86AudioMute", "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle", false)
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
--   overlapping: like macOS. Every window floats: it opens centred at a
--                comfortable size, and you can drag it anywhere by its title
--                bar. Zoom fills the space between the menu bar and Dock.
--   tiled:       windows sit side by side; zoom gives a window its own desktop.
if overlapping then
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

-- In overlapping style, windows stay floating, so they can always be moved.
-- Apps asking to be maximized (their own green button, or Chrome reopening
-- "maximized") get our zoom instead: Hyprland's maximize is a kind of full
-- screen, edge to edge, that can't be dragged.
if overlapping then
    hl.on("window.fullscreen", function (w)
        if w and w.fullscreen == 1 then
            hl.exec_cmd("aurora-desktop window zoom " .. w.address)
        end
    end)
    -- Anything that still ended up tiled (switching from tiled style, or a
    -- window that was maximized before) floats again, centred.
    local function float_all()
        for _, w in ipairs(hl.get_windows()) do
            if w.mapped and not w.floating and w.fullscreen == 0 then
                hl.exec_cmd("aurora-desktop window float " .. w.address)
            end
        end
    end
    hl.on("config.reloaded", float_all)
    hl.on("hyprland.start", float_all)
end

-- A Dock asking to minimize a window sends it to the Dock like ours.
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

-- Our own apps draw their own title bar, so they skip Hyprland's.
if has_bars then
    hl.window_rule({
        name  = "own-title-bar",
        match = { class = D.own_title_bar },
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

-- See-through surfaces blur what's behind them: the Dock, notifications and
-- popups, as on macOS. Only the surface itself, never its soft shadow (at
-- most 35% opaque), so nothing gets a blurred box around it.
hl.layer_rule({
    name  = "blur-panels",
    match = { namespace = "^(aurora-notification|nwg-dock|aurora-popup)$" },
    blur  = true,
    ignore_alpha = 0.5,
})

-- Windows aren't blurred. An app's menu or tooltip that draws its own
-- shadow is a see-through window, and blurring it blurred the whole
-- rectangle, shadow included: a smeared box around a small menu.
hl.window_rule({
    name    = "no-window-blur",
    match   = { class = ".*" },
    no_blur = true,
})

-- Aurora's popups (App Library, Control Center, the menu-bar menus) and
-- notification banners animate themselves: popups grow out of the icon or
-- corner you clicked, banners slide in.
hl.layer_rule({
    name    = "aurora-popups-own-motion",
    match   = { namespace = "^(aurora-popup|aurora-notification)$" },
    no_anim = true,
})
