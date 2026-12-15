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

local state = (os.getenv("XDG_STATE_HOME") or os.getenv("HOME") .. "/.local/state") .. "/aurora"
-- Only regenerate the Lua table on the compositor thread. Desktop startup
-- and Settings handle GTK, browser and terminal preferences separately.
os.execute(aurora_desktop .. " generate compositor >/dev/null 2>&1")
local loaded, aurora = pcall(dofile, state .. "/settings.lua")
if not loaded or type(aurora) ~= "table" or not (aurora.derived and aurora.derived.springs) then
    aurora = dofile(aurora_fallback) -- defaults, if settings.json is broken
end

local S, theme, D = aurora.settings, aurora.theme, aurora.derived

local terminal  = "foot"
local launchpad = "aurora-launchpad"
local lock      = "aurora-desktop lock"


------------------
---- DISPLAYS ----
------------------

-- Prefer native resolution, then the fastest mode the panel exposes at that size.
-- The 37-logical-px menu bar fills the camera notch strip cleanly at 2x scale.
hl.monitor({
    output   = "eDP-1",
    mode     = "highres",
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

local function set_cursor()
    hl.exec_cmd("hyprctl setcursor " .. theme.cursor .. " " .. theme.cursor_size)
end

hl.on("hyprland.start", function ()
    set_cursor()
    hl.exec_cmd("aurora-desktop session")
    -- App Library stays resident in the background so ⌘Space opens instantaneously.
    hl.exec_cmd("aurora-launchpad --gapplication-service")
end)
hl.on("config.reloaded", set_cursor)


-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------

hl.env("XCURSOR_THEME", theme.cursor)
hl.env("XCURSOR_SIZE", tostring(theme.cursor_size))
hl.env("HYPRCURSOR_SIZE", tostring(theme.cursor_size))
-- GTK negotiates scale per output, including when a window moves between displays.


-----------------------
---- LOOK AND FEEL ----
-----------------------

hl.config({
    general = {
        gaps_in     = D.gaps_in,
        gaps_out    = D.gaps_out,
        border_size = D.outline_width,
        col = {
            active_border   = D.outline_gradient
                and { colors = { theme.outline, theme.outlineEnd }, angle = 45 }
                or theme.outline,
            inactive_border = theme.surface,
        },
        resize_on_border = true,
        snap = {
            enabled = S.windows.style == "overlapping",
            window_gap = theme.space.xs,
            monitor_gap = theme.edge,
            respect_gaps = true,
        },
        allow_tearing    = false,
        layout           = "dwindle",
    },

    -- Prevent blurry 2x bilinear upscaling on any XWayland windows.
    xwayland = {
        force_zero_scaling = true,
    },

    decoration = {
        rounding       = theme.radius,
        -- 4.0 produces Apple's continuous-curvature squircle corners instead of plain circles.
        rounding_power = 4.0,
        -- Layered elevation shadows: active windows lift clearly above background windows.
        shadow = {
            enabled        = S.appearance.shadows,
            range          = 34,
            render_power   = 3,
            color          = 0x66000000,
            color_inactive = 0x30000000,
        },
        -- Apple-style vibrant frosted glass across Retina 2x surfaces.
        blur = {
            enabled           = S.appearance.blur,
            size              = 10,
            passes            = 3,
            new_optimizations = true,
            vibrancy          = 0.22,
            vibrancy_darkness = 0.14,
            noise             = 0.0115,
            contrast          = 1.04,
            brightness        = 0.97,
        },
    },

    cursor = {
        -- Draw pointer in software so Apple's DCP hardware cursor never lags or drifts.
        no_hardware_cursors = 1,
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
        focus_on_activate       = true,
        -- Direct manipulation stays attached to the pointer. Only the
        -- final placement (snap, zoom, restore) uses the spatial spring.
        animate_manual_resizes = false,
        animate_mouse_windowdragging = false,
        vrr                     = 1, -- smooth ProMotion variable refresh pacing
    },
})


----------------
---- MOTION ----
----------------

-- Use the same unit-mass oscillators as GTK. Spring time is determined
-- by stiffness and damping, while the speed field controls timed curves.
for _, name in ipairs({ "appear", "spatial", "glide" }) do
    local profile = D.springs[name]
    local omega = profile[1] / D.motion_scale
    hl.curve(name, { type = "spring", mass = 1, stiffness = omega * omega,
                     damping = 2 * profile[2] * omega })
end
hl.curve("out",     { type = "bezier", points = { {0.16, 1}, {0.30, 1} } })
hl.curve("linear",  { type = "bezier", points = { {0, 0}, {1, 1} } })

local function anim(leaf, speed, curve, style)
    local spec = { leaf = leaf, enabled = true, speed = speed * D.motion_scale, style = style }
    if curve == "out" or curve == "linear" then spec.bezier = curve else spec.spring = curve end
    hl.animation(spec)
end

anim("global",           5.5, "out")
anim("windows",          4.6, "spatial")
anim("windowsIn",        4.2, "appear",  "popin 94%")
anim("windowsMove",      4.4, "spatial")
-- Closing fades at 100% scale so hyprbars + outline vanish together as one solid piece.
anim("windowsOut",       1.2, "out",     "popin 100%")
anim("border",           3.5, "out")
if S.motion.enabled and D.outline_gradient and D.outline_turning then
    hl.animation({ leaf = "borderangle", enabled = true, speed = math.min(100, 100 * D.motion_scale), bezier = "linear", style = "loop" })
else
    hl.animation({ leaf = "borderangle", enabled = false })
end
anim("fade",             1.6, "out")
anim("fadeIn",           1.4, "out")
anim("fadeOut",          1.2, "linear")
anim("layersIn",         1.5, "out",     "fade")
anim("layersOut",        1.2, "out",     "fade")
anim("workspaces",       4.8, "glide",   "slide")
anim("specialWorkspace", 3.8, "spatial", "slidevert")


--------------------
---- TITLE BARS ----
--------------------

pcall(hl.plugin.load, hyprbars_plugin)
local has_bars = hl.plugin.hyprbars ~= nil

local zoom = "aurora-desktop window zoom"

if has_bars then
hl.config({
    plugin = {
        hyprbars = {
            enabled                    = S.windows.titleBars,
            bar_height                 = theme.control,
            bar_color                  = theme.titleBar,
            ["col.text"]               = theme.text,
            bar_text_font              = theme.font,
            bar_text_size              = 11,
            bar_text_weight            = "semibold",
            bar_buttons_alignment      = "left",
            bar_padding                = theme.space.md,
            bar_button_padding         = theme.space.sm,
            bar_part_of_window         = true,
            bar_precedence_over_border = true,
            icon_on_hover              = false,
            inactive_button_color      = theme.surface,
            on_double_click            = zoom,
        },
    },
})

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
    gestures = {
        workspace_swipe_invert = S.input.naturalScroll,
        workspace_swipe_cancel_ratio = 0.40,
        workspace_swipe_min_speed_to_force = 24,
        workspace_swipe_direction_lock_threshold = theme.space.lg,
    },
    input = {
        kb_layout    = S.input.keyboardLayout,
        follow_mouse = S.windows.focusFollowsMouse and 1 or 0,
        sensitivity  = S.input.pointerSpeed,
        touchpad = {
            natural_scroll       = S.input.naturalScroll,
            tap_to_click         = S.input.tapToClick,
            clickfinger_behavior = true,
            disable_while_typing = true,
            scroll_factor        = 0.85,
        },
    },
})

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

-- Full MacBook keyboard parity (⌘ = Super, ⌥ = Alt, ⌃ = Ctrl, ⇧ = Shift).
local mod = "SUPER"
local overlapping = S.windows.style ~= "tiled"
local send = hl.dsp.send_shortcut
local function active() return hl.get_active_window() end

local function json_str(s)
    local v = tostring(s or ""):gsub("%c", " "):gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", " ")
    return '"' .. v .. '"'
end

local function ipc(payload)
    local escaped = payload:gsub("'", "'\\''")
    hl.exec_cmd("aurora-desktop ipc '" .. escaped .. "'")
end

local terminals = { foot = true, footclient = true }
local browsers  = { ["google-chrome"] = true, ["google-chrome-stable"] = true, firefox = true, chromium = true }

local function closes_directly(w)
    return terminals[w.class] or (w.class and w.class:find("^dev%.aurora%.") ~= nil)
end
local function in_terminal()
    local w = active()
    return w ~= nil and terminals[w.class] == true
end
local function in_browser()
    local w = active()
    return w ~= nil and browsers[w.class] == true
end

local function app_key(keys, mods, key, term_mods)
    hl.bind(keys, function()
        local m = mods
        if term_mods and in_terminal() then m = term_mods end
        hl.dispatch(send({ mods = m, key = key }))
    end, { repeating = true })
end

-- ⌘C and ⌘V use Ctrl+Shift in Terminal (since Ctrl+C sends SIGINT), Ctrl in GUI apps.
app_key(mod .. " + c", "CTRL", "c", "CTRL + SHIFT")
app_key(mod .. " + v", "CTRL", "v", "CTRL + SHIFT")
app_key(mod .. " + SHIFT + c", "CTRL + SHIFT", "c")
app_key(mod .. " + SHIFT + v", "CTRL + SHIFT", "v")

-- Standard app ⌘ shortcuts (⌘A ⌘B ⌘D ⌘E ⌘G ⌘I ⌘J ⌘L ⌘O ⌘P ⌘R ⌘S ⌘U ⌘X).
for key in ("abdegijloprsux"):gmatch(".") do
    app_key(mod .. " + " .. key, "CTRL", key)
    app_key(mod .. " + SHIFT + " .. key, "CTRL + SHIFT", key)
end

-- ⌘N and ⌘T: in Terminal open a fresh Terminal window; in apps open a window/tab.
hl.bind(mod .. " + n", function()
    if not active() then hl.exec_cmd("nautilus --new-window")
    elseif in_terminal() then hl.exec_cmd(terminal)
    else hl.dispatch(send({ mods = "CTRL", key = "n" })) end
end)
hl.bind(mod .. " + SHIFT + n", function()
    if in_terminal() then hl.exec_cmd(terminal)
    else hl.dispatch(send({ mods = "CTRL + SHIFT", key = "n" })) end
end)
hl.bind(mod .. " + t", function()
    if in_terminal() then hl.exec_cmd(terminal)
    else hl.dispatch(send({ mods = "CTRL", key = "t" })) end
end)
app_key(mod .. " + SHIFT + t", "CTRL + SHIFT", "t")

-- ⌘Y: History in browsers (Ctrl+H on Linux), Redo/Ctrl+Y elsewhere.
hl.bind(mod .. " + y", function()
    if in_browser() then hl.dispatch(send({ mods = "CTRL", key = "h" }))
    else hl.dispatch(send({ mods = "CTRL", key = "y" })) end
end)
app_key(mod .. " + SHIFT + y", "CTRL + SHIFT", "y")

-- ⌘Z Undo & ⇧⌘Z Redo (Ctrl+/ in Terminal so Ctrl+Z never suspends foreground jobs).
hl.bind(mod .. " + z", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "slash" }))
    else hl.dispatch(send({ mods = "CTRL", key = "z" })) end
end, { repeating = true })
app_key(mod .. " + SHIFT + z", "CTRL + SHIFT", "z")

for key in ("fkw"):gmatch(".") do app_key(mod .. " + SHIFT + " .. key, "CTRL + SHIFT", key) end

-- ⌘K clears Terminal (Ctrl+L); ⌘F searches (foot's Ctrl+Shift+R, apps' Ctrl+F); ⌥⌘F Find & Replace.
hl.bind(mod .. " + k", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "l" }))
    else hl.dispatch(send({ mods = "CTRL", key = "k" })) end
end)
hl.bind(mod .. " + f", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL + SHIFT", key = "r" }))
    else hl.dispatch(send({ mods = "CTRL", key = "f" })) end
end)
hl.bind(mod .. " + ALT + f", function()
    if not in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "h" })) end
end)

-- Browser & Electron Mac developer shortcuts: ⌥⌘I, ⌥⌘J, ⌥⌘C, ⌥⌘U.
app_key(mod .. " + ALT + i", "CTRL + SHIFT", "i")
app_key(mod .. " + ALT + j", "CTRL + SHIFT", "j")
app_key(mod .. " + ALT + c", "CTRL + SHIFT", "c")
app_key(mod .. " + ALT + u", "CTRL", "u")

-- ⌘1…⌘9 pick tabs; ⌘+ (both ⌘= and ⇧⌘=), ⌘-, ⌘0 zoom text/UI; ⌘/ and ⌘Return.
for i = 0, 9 do app_key(mod .. " + " .. i, "CTRL", tostring(i)) end
app_key(mod .. " + equal",         "CTRL", "equal")
app_key(mod .. " + SHIFT + equal", "CTRL + SHIFT", "equal")
app_key(mod .. " + minus",         "CTRL", "minus")
app_key(mod .. " + SHIFT + minus", "CTRL + SHIFT", "minus")
app_key(mod .. " + slash",         "CTRL", "slash")
hl.bind(mod .. " + Return", function()
    if not active() then hl.exec_cmd(terminal)
    else hl.dispatch(send({ mods = "CTRL", key = "Return" })) end
end)
hl.bind(mod .. " + ALT + Return", hl.dsp.exec_cmd(terminal))

-- ⌘[ / ⌘] Back & Forward; ⇧⌘[ / ⇧⌘] and ⌥⌘← / ⌥⌘→ Previous & Next Tab.
app_key(mod .. " + bracketleft",         "ALT",  "Left")
app_key(mod .. " + bracketright",        "ALT",  "Right")
app_key(mod .. " + SHIFT + bracketleft", "CTRL", "Page_Up")
app_key(mod .. " + SHIFT + bracketright","CTRL", "Page_Down")
app_key(mod .. " + ALT + left",          "CTRL", "Page_Up")
app_key(mod .. " + ALT + right",         "CTRL", "Page_Down")

-- Mac text movement & deletion:
-- ⌘← / ⌘→ line start/end (Ctrl+A / Ctrl+E in Terminal so prompts & TUIs work natively),
-- ⌘↑ / ⌘↓ document start/end, ⌥← / ⌥→ word jump, ⌥⌫ / ⌥⌦ word delete, ⌘⌫ / ⌘⌦ line delete.
hl.bind(mod .. " + left", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "a" }))
    else hl.dispatch(send({ mods = "", key = "Home" })) end
end, { repeating = true })
hl.bind(mod .. " + right", function()
    if in_terminal() then hl.dispatch(send({ mods = "CTRL", key = "e" }))
    else hl.dispatch(send({ mods = "", key = "End" })) end
end, { repeating = true })
app_key(mod .. " + SHIFT + left",  "SHIFT", "Home")
app_key(mod .. " + SHIFT + right", "SHIFT", "End")

for _, sel in ipairs({ "", "SHIFT" }) do
    local plus = sel == "" and "" or " + " .. sel
    local with = sel == "" and "" or sel .. " + "
    app_key(mod .. plus .. " + up",   with .. "CTRL", "Home")
    app_key(mod .. plus .. " + down", with .. "CTRL", "End")
    app_key("ALT" .. plus .. " + left",  with .. "CTRL", "Left")
    app_key("ALT" .. plus .. " + right", with .. "CTRL", "Right")
end

app_key("ALT + BackSpace", "CTRL", "BackSpace")
app_key("ALT + Delete",    "CTRL", "Delete")

hl.bind(mod .. " + BackSpace", function()
    if in_terminal() then
        hl.dispatch(send({ mods = "CTRL", key = "u" }))
    else
        hl.dispatch(send({ mods = "SHIFT", key = "Home" }))
        hl.dispatch(send({ mods = "", key = "BackSpace" }))
    end
end, { repeating = true })

hl.bind(mod .. " + Delete", function()
    if in_terminal() then
        hl.dispatch(send({ mods = "CTRL", key = "k" }))
    else
        hl.dispatch(send({ mods = "SHIFT", key = "End" }))
        hl.dispatch(send({ mods = "", key = "Delete" }))
    end
end, { repeating = true })


-- Windows, Quit & Hold-⌘Q to Force Quit.
local function each_visible(windows, fn)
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

-- Keep the destructive decision on the compositor input loop. A delayed,
-- missing or out-of-order HUD message must never turn a tap into a hold.
local cmdq, switching = nil, nil
local cmdq_seq = os.time() * 10000
local function release_cmdq()
    local press = cmdq
    cmdq = nil
    if press and press.shown then
        ipc('{"op":"cmdq_release","seq":' .. press.seq .. '}')
    end
end

local function original_windows(press, fn)
    for _, w in ipairs(press.windows) do
        -- These are weak Hyprland window references. Once destroyed, they
        -- cannot target another app, even if its PID or address is reused.
        if w.mapped and w.class == press.class and w.pid > 1 then fn(w) end
    end
end

hl.bind(mod .. " + q", function()
    if cmdq then return end
    local w = active()
    if switching then w = switching.apps[switching.at].window end
    if not w or not w.mapped then return end
    cmdq_seq = cmdq_seq + 1
    local press = { seq = cmdq_seq, class = w.class, windows = { w } }
    if w.class and w.class ~= "" then
        press.windows = hl.get_windows({ class = w.class })
    end
    cmdq = press
    for _, o in ipairs(press.windows) do
        if o.mapped then hl.dispatch(hl.dsp.window.close({ window = "address:" .. o.address })) end
    end
    hl.timer(function()
        if cmdq ~= press then return end
        original_windows(press, function(o)
            if press.shown then return end
            press.shown = true
            ipc('{"op":"cmdq_press","seq":' .. press.seq .. ',"class":' .. json_str(o.class) .. '}')
        end)
    end, { type = "oneshot", timeout = 180 })
    hl.timer(function()
        if cmdq ~= press then return end
        original_windows(press, function(o)
            hl.dispatch(hl.dsp.window.kill({ window = "address:" .. o.address }))
        end)
        release_cmdq()
    end, { type = "oneshot", timeout = 850 })
end)
-- Keep key-up callbacks armed even after intervening shortcut presses.
hl.bind("q", release_cmdq, { release = true, non_consuming = true, ignore_mods = true, transparent = true })

hl.bind(mod .. " + h", function()
    local w = active()
    if w and w.class and w.class ~= "" then each_visible(hl.get_windows({ class = w.class }), hide)
    elseif w then hide(w) end
end)
hl.bind(mod .. " + ALT + h", function()
    local w = active()
    if not w or not w.workspace then return end
    each_visible(hl.get_workspace_windows(w.workspace.id), function(o)
        if o.class ~= w.class then hide(o) end
    end)
end)
-- Capture the actual target before starting any asynchronous command.
local function window_key(keys, action)
    hl.bind(keys, function()
        local w = active()
        if w then hl.exec_cmd("aurora-desktop window " .. action .. " " .. w.address) end
    end)
end
hl.bind(mod .. " + m", function()
    local w = active()
    if w then hide(w) end
end)
hl.bind(mod .. " + CTRL + f", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
window_key("CTRL + ALT + Return", "zoom")
window_key("CTRL + ALT + c", "center")
-- ⌥⌘Esc: Mac Force Quit Applications window (never raw click-to-kill).
hl.bind(mod .. " + ALT + Escape", hl.dsp.exec_cmd("aurora-desktop force-quit"))
-- ⌥⌘D: Toggle Dock auto-hide live, as on macOS.
hl.bind(mod .. " + ALT + d",  hl.dsp.exec_cmd("aurora-desktop switch dock"))


-- ⌘Tab previews only. Do not drag minimized apps out of the Dock or
-- start a workspace animation for every intermediate selection.
local function history(w)
    local rank = w.focus_history_id or -1
    return rank < 0 and math.huge or rank
end

local function app_order()
    local seen, apps, windows = {}, {}, {}
    local current = active()
    for _, w in ipairs(hl.get_windows()) do
        if w.mapped and w.class and w.class ~= "" and w.workspace
           and (not w.workspace.special or w.workspace.name == "special:minimized")
           and w.class ~= "dev.aurora.ControlCenter" and w.class ~= "dev.aurora.Launchpad" then
            table.insert(windows, w)
        end
    end
    table.sort(windows, function(a, b)
        if (a == current) ~= (b == current) then return a == current end
        if a.workspace.special ~= b.workspace.special then return not a.workspace.special end
        if history(a) == history(b) then return a.address < b.address end
        return history(a) < history(b)
    end)
    for _, w in ipairs(windows) do
        if not seen[w.class] then
            seen[w.class] = true
            table.insert(apps, { window = w, address = w.address, class = w.class })
        end
    end
    return apps
end

local switcher_seq = os.time() * 10000
local function preview()
    local items = {}
    for _, item in ipairs(switching.apps) do
        table.insert(items, '{"class":' .. json_str(item.class) .. ',"address":' .. json_str(item.address) .. '}')
    end
    switcher_seq = switcher_seq + 1
    switching.shown = true
    ipc('{"op":"switcher_show","seq":' .. switcher_seq
        .. ',"selected":' .. json_str(switching.apps[switching.at].address)
        .. ',"items":[' .. table.concat(items, ",") .. ']}')
end

local function switch_app(step)
    if not switching then
        local apps = app_order()
        if #apps == 0 then return end
        local start = apps[1].window == active() and 1 or (step > 0 and 0 or 1)
        switching = { apps = apps, at = start }
        local session = switching
        -- A quick tap should switch directly without a one-frame flash.
        hl.timer(function()
            if switching == session and not session.shown then preview() end
        end, { type = "oneshot", timeout = 90 })
    end
    switching.at = (switching.at - 1 + step) % #switching.apps + 1
    if switching.shown then preview() end
end

local function finish_switch(commit)
    if not switching then return end
    local pick = switching.apps[switching.at]
    if switching.shown then
        switcher_seq = switcher_seq + 1
        ipc('{"op":"switcher_hide","seq":' .. switcher_seq .. '}')
    end
    switching = nil
    if not commit then return end
    local w = pick.window
    if not w.mapped then
        for _, candidate in ipairs(app_order()) do
            if candidate.class == pick.class then w = candidate.window; break end
        end
    end
    if not w.mapped or not w.workspace then return end
    if w.workspace.name == "special:minimized" then
        hl.exec_cmd("aurora-desktop window restore " .. w.address)
    elseif not w.workspace.special then
        hl.dispatch(hl.dsp.focus({ window = "address:" .. w.address }))
        hl.dispatch(hl.dsp.window.bring_to_top())
    end
end

hl.bind(mod .. " + Tab",         function() switch_app(1) end)
hl.bind(mod .. " + SHIFT + Tab", function() switch_app(-1) end)
hl.bind(mod .. " + Escape", function() release_cmdq(); finish_switch(false) end)
for _, k in ipairs({ "Super_L", "Super_R" }) do
    hl.bind(k, function()
        release_cmdq()
        finish_switch(true)
    end, { release = true, non_consuming = true, ignore_mods = true, transparent = true })
end

-- Use stable window order in both directions so ⇧⌘` retraces ⌘`.
local function cycle_window(step)
    local w = active()
    if not w or not w.class or w.class == "" then return end
    local windows, at = {}, nil
    each_visible(hl.get_windows({ class = w.class }), function(o)
        table.insert(windows, o)
        if o == w then at = #windows end
    end)
    if at and #windows > 1 then
        local target = windows[(at - 1 + step) % #windows + 1]
        hl.dispatch(hl.dsp.focus({ window = "address:" .. target.address }))
        hl.dispatch(hl.dsp.window.bring_to_top())
    end
end
hl.bind(mod .. " + grave", function() cycle_window(1) end)
hl.bind(mod .. " + SHIFT + grave", function() cycle_window(-1) end)

-- System & launchers.
hl.bind(mod .. " + Space",           hl.dsp.exec_cmd(launchpad))
hl.bind(mod .. " + ALT + Space",     hl.dsp.exec_cmd("fuzzel --config " .. state .. "/fuzzel.ini"))
hl.bind(mod .. " + comma",           hl.dsp.exec_cmd("aurora-settings"))
hl.bind(mod .. " + CTRL + q",        hl.dsp.exec_cmd(lock))
hl.bind(mod .. " + SHIFT + q",       hl.dsp.exec_cmd("aurora-desktop power logout"))
hl.bind(mod .. " + ALT + SHIFT + q", hl.dsp.exit())

-- Mac top-row Spotlight & Do Not Disturb keys.
hl.bind("code:225", hl.dsp.exec_cmd(launchpad))
hl.bind("code:599", hl.dsp.exec_cmd("aurora-desktop switch dnd"))

-- Screenshots: ⇧⌘3 full screen, ⇧⌘4 area, ⇧⌘5 Screenshot menu / window capture; +⌃ copies to clipboard.
hl.bind(mod .. " + SHIFT + 3",        hl.dsp.exec_cmd("aurora-desktop screenshot full"))
hl.bind(mod .. " + SHIFT + 4",        hl.dsp.exec_cmd("aurora-desktop screenshot area"))
hl.bind(mod .. " + SHIFT + 5",        hl.dsp.exec_cmd("aurora-controlcenter --screenshot"))
hl.bind(mod .. " + CTRL + SHIFT + 3", hl.dsp.exec_cmd("aurora-desktop screenshot full-clip"))
hl.bind(mod .. " + CTRL + SHIFT + 4", hl.dsp.exec_cmd("aurora-desktop screenshot area-clip"))

-- Desktops: ⌃← / ⌃→ adjacent desktop, ⌃1…⌃0 desktop 1…10 (+⇧ moves active window there).
hl.bind("CTRL + left",  hl.dsp.focus({ workspace = "e-1" }))
hl.bind("CTRL + right", hl.dsp.focus({ workspace = "e+1" }))
for i = 1, 10 do
    local key = i % 10
    hl.bind("CTRL + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind("CTRL + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

-- Window arrangement: in overlapping mode ⌃⌥← / ⌃⌥→ snap left/right halves (like macOS Sequoia);
-- in tiled mode they move focus between tiled neighbours.
if overlapping then
    window_key("CTRL + ALT + left", "left")
    window_key("CTRL + ALT + right", "right")
    window_key("CTRL + ALT + up", "top")
    window_key("CTRL + ALT + down", "bottom")
else
    hl.bind("CTRL + ALT + left", hl.dsp.focus({ direction = "left" }))
    hl.bind("CTRL + ALT + right", hl.dsp.focus({ direction = "right" }))
    hl.bind("CTRL + ALT + up", hl.dsp.focus({ direction = "up" }))
    hl.bind("CTRL + ALT + down", hl.dsp.focus({ direction = "down" }))
    hl.bind("CTRL + ALT + v", hl.dsp.window.float({ action = "toggle" }))
end
hl.bind("CTRL + ALT + j",     hl.dsp.layout("togglesplit"))

-- Pointer window drag & resize (⌃⌘ + drag / right-drag) and desktop scroll.
hl.bind(mod .. " + mouse_down",       hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mod .. " + mouse_up",         hl.dsp.focus({ workspace = "e-1" }))
hl.bind(mod .. " + CTRL + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mod .. " + CTRL + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Volume, brightness and media keys with live non-focus-stealing OSD pill.
hl.bind("XF86AudioRaiseVolume",  hl.dsp.exec_cmd("aurora-desktop media volume-up"),       { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume",  hl.dsp.exec_cmd("aurora-desktop media volume-down"),     { locked = true, repeating = true })
hl.bind("XF86AudioMute",         hl.dsp.exec_cmd("aurora-desktop media volume-mute"),     { locked = true })
hl.bind("XF86AudioMicMute",      hl.dsp.exec_cmd("aurora-desktop media mic-mute"),        { locked = true })
hl.bind("XF86MonBrightnessUp",   hl.dsp.exec_cmd("aurora-desktop media brightness-up"),   { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("aurora-desktop media brightness-down"), { locked = true, repeating = true })
hl.bind("XF86AudioNext",  hl.dsp.exec_cmd("playerctl next"),       { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd("playerctl previous"),   { locked = true })


------------------------
---- WINDOW RULES ------
------------------------

if overlapping then
    -- Size normal (non-dialog) windows first, before floating everything, so
    -- dialogs that already request float keep their own compact size.
    hl.window_rule({
        name   = "overlapping-window-size",
        match  = { class = ".*", float = false },
        size   = { "monitor_w*0.72", "monitor_h*0.77" },
        center = true,
    })
    hl.window_rule({
        name  = "overlapping-windows",
        match = { class = ".*" },
        float = true,
    })
end

if overlapping then
    hl.on("window.fullscreen", function (w)
        if w and w.fullscreen == 1 then
            hl.exec_cmd("aurora-desktop window zoom " .. w.address)
        end
    end)

    local function float_all()
        for _, w in ipairs(hl.get_windows()) do
            if w.mapped and not w.floating and w.fullscreen == 0 then
                hl.exec_cmd("aurora-desktop window float " .. w.address)
            end
        end
    end
    hl.on("config.reloaded", float_all)
    hl.on("hyprland.start", float_all)

    -- Offset only full-size, overlapping documents. Try successive free
    -- positions on both sides of the origin, respecting this output's Dock.
    hl.on("window.open", function(w)
        if not w or not w.floating or w.pinned or w.fullscreen ~= 0 or not w.workspace
            or w.workspace.special or not w.monitor then return end
        local m, pos, size = w.monitor, w.at, w.size
        local mode, inset = m.mode, m.reserved
        if size.x < mode.width * 0.60 or size.y < mode.height * 0.60 then return end
        local margin = D.gaps_out + D.outline_width
        local bar = S.windows.titleBars and theme.control or 0
        local left, top = m.x + inset.left + margin, m.y + inset.top + margin + bar
        local right = m.x + mode.width - inset.right - margin - size.x
        local bottom = m.y + mode.height - inset.bottom - margin - size.y
        local others = {}
        for _, o in ipairs(hl.get_workspace_windows(w.workspace.id)) do
            if o ~= w and o.mapped and o.floating and not o.pinned then table.insert(others, o.at) end
        end
        local function free(x, y)
            for _, p in ipairs(others) do
                if math.abs(x - p.x) < theme.control / 2 and math.abs(y - p.y) < theme.control / 2 then
                    return false
                end
            end
            return true
        end
        if free(pos.x, pos.y) or right < left or bottom < top then return end
        for _, sign in ipairs({ 1, -1 }) do
            for step = 1, 8 do
                local delta = sign * step * theme.control
                local x = math.max(left, math.min(right, pos.x + delta))
                local y = math.max(top, math.min(bottom, pos.y + delta))
                if free(x, y) then
                    hl.dispatch(hl.dsp.window.move({ x = x, y = y, window = "address:" .. w.address }))
                    return
                end
            end
        end
    end)
end

hl.on("window.minimize", function (w, minimized)
    if w and minimized ~= false and minimized ~= 0 then
        hl.exec_cmd("aurora-desktop window minimize " .. w.address)
    end
end)

hl.on("window.active", function (w)
    if w and w.workspace and w.workspace.name == "special:minimized" then
        hl.exec_cmd("aurora-desktop window restore " .. w.address)
    end
end)

hl.window_rule({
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

if has_bars then
    hl.window_rule({
        name  = "own-title-bar",
        match = { class = D.own_title_bar },
        ["hyprbars:no_bar"] = true,
    })
    hl.window_rule({
        name  = "polkit-no-bar",
        match = { class = "^hyprpolkitagent$" },
        ["hyprbars:no_bar"] = true,
    })
    hl.window_rule({
        name  = "pip-no-bar",
        match = { title = "^Picture(-| )in(-| )[Pp]icture$" },
        ["hyprbars:no_bar"] = true,
    })
end

-- Password prompts stay compact and centered.
hl.window_rule({
    name   = "polkit-dialog",
    match  = { class = "^hyprpolkitagent$" },
    float  = true,
    center = true,
    pin    = true,
})

-- File Open / Save dialogs open at a comfortable size.
hl.window_rule({
    name   = "file-portal-dialog",
    match  = { class = "^xdg-desktop-portal-gtk$" },
    float  = true,
    size   = { 920, 620 },
    center = true,
})

-- Picture-in-Picture video floats across desktops.
hl.window_rule({
    name  = "picture-in-picture",
    match = { title = "^Picture(-| )in(-| )[Pp]icture$" },
    float = true,
    pin   = true,
    size  = { 480, 270 },
})

-- Settings opens as a floating, centred window, like on macOS.
hl.window_rule({
    name   = "settings-window",
    match  = { class = "^dev\\.aurora\\.Settings$" },
    float  = true,
    size   = { 980, 680 },
    center = true,
})

hl.window_rule({
    name   = "float-helpers",
    match  = { class = "^aurora-apply$" },
    float  = true,
    size   = { 760, 480 },
    center = true,
})

-- Vibrant frosted-glass blur behind the Menu Bar, Dock, Popups, HUDs, Quick Search and Notifications.
hl.layer_rule({
    name         = "blur-panels",
    match        = { namespace = "^(waybar|aurora-notification|nwg-dock|aurora-popup|launcher)$" },
    blur         = true,
    ignore_alpha = 0.18,
})

-- Aurora's popups and notifications drive their own spring transforms at 120 Hz.
hl.layer_rule({
    name    = "aurora-popups-own-motion",
    match   = { namespace = "^(aurora-popup|aurora-notification)$" },
    no_anim = true,
})
