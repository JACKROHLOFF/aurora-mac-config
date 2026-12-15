-- Load the actual generated settings and bindings without starting a compositor.
local config = dofile(arg[2])
local keys, hooks, timers, curves = {}, {}, {}, {}
local actions, commands = {}, {}
local function noop() end
local function dispatchers()
    return setmetatable({}, { __index = function(_, name)
        return function(options) return { name = name, args = options } end
    end })
end
local function window(addr, class, rank, minimized)
    return {
        address = addr, mapped = true, pid = 10 + rank, class = class, focus_history_id = rank,
        workspace = { id = 1, name = minimized and "special:minimized" or "1", special = minimized or false },
        at = { x = 150, y = 100 }, size = { x = 1300, y = 890 }, floating = true, fullscreen = 0,
        monitor = { x = 0, y = 0, mode = { width = 1728, height = 1117 },
                    reserved = { top = 37, bottom = 68, left = 0, right = 0 } },
    }
end
local a, b, c = window("0xa", "foot", 0), window("0xb", "firefox", 1), window("0xc", "Files", -1, true)
local active, windows = a, { c, b, a }
aurora_desktop, aurora_fallback = "test", arg[2]
os.execute = noop
hl = {
    env = noop, config = noop, gesture = noop, window_rule = noop, layer_rule = noop,
    monitor = function(spec) if spec.output == "eDP-1" then assert(spec.mode == "highres") end end,
    curve = function(name, spec) curves[name] = spec end,
    animation = function(spec)
        if spec.leaf == "borderangle" and config.derived.outline_turning then
            assert(spec.enabled == config.settings.motion.enabled)
        end
        if spec.enabled then
            assert(curves[spec.spring or spec.bezier] and spec.speed > 0 and spec.speed <= 100)
        end
    end,
    on = function(name, fn) hooks[name] = fn end,
    bind = function(name, fn, opts)
        if opts and opts.release then assert(opts.transparent and opts.non_consuming) end
        assert(not keys[name], "duplicate key " .. name)
        keys[name] = fn
    end,
    timer = function(fn, opts)
        assert(opts.type == "oneshot")
        table.insert(timers, { fn = fn, delay = opts.timeout })
    end,
    plugin = { load = noop, hyprbars = { add_button = noop } },
    dsp = dispatchers(),
    dispatch = function(action) table.insert(actions, action) end,
    exec_cmd = function(command) table.insert(commands, command) end,
    get_active_window = function() return active end,
    get_workspace_windows = function() return windows end,
    get_windows = function(filter)
        local result = {}
        for _, w in ipairs(windows) do
            if not filter or w.class == filter.class then table.insert(result, w) end
        end
        return result
    end,
}
hl.dsp.window = dispatchers()
dofile(arg[1])
local omega = 24 / config.derived.motion_scale
assert(math.abs(curves.spatial.stiffness - omega * omega) < 0.00001)
assert(math.abs(curves.spatial.damping - 2 * omega) < 0.00001)

local function elapse(ms)
    local pending = timers
    timers = {}
    for _, event in ipairs(pending) do
        if event.delay <= ms then event.fn()
        else event.delay = event.delay - ms; table.insert(timers, event) end
    end
end
local function clear() actions, commands = {}, {} end
local function press(key) assert(keys[key], key)() end
press("SUPER + c")
assert(actions[1].args.mods == "CTRL + SHIFT")
active = b
press("SUPER + c")
assert(actions[2].args.mods == "CTRL")
active = nil
press("SUPER + n")
assert(commands[1] == "nautilus --new-window")
active = a
clear()

-- Release either key before the threshold. No force quit, even if a
-- later chord is active when a stale timer fires.
press("SUPER + q")
assert(actions[1].name == "close")
elapse(100)
press("q")
press("SUPER + q")
elapse(749)
assert(#actions == 2)
press("Super_L")
elapse(500)
assert(#actions == 2)
clear()
press("SUPER + q")
elapse(180)
assert(commands[1]:find("cmdq_press"))
active = b
local replacement = window("0xd", "foot", 2)
table.insert(windows, replacement)
elapse(670)
assert(#actions == 2 and actions[2].name == "kill" and actions[2].args.window == "address:0xa")
assert(commands[2]:find("cmdq_release"))
active = a
clear()
press("SUPER + q")
a.mapped, replacement.mapped = false, false
elapse(900)
assert(#commands == 0 and #actions == 2)
a.mapped = true
windows = { c, b, a }
clear()

-- Fast tap, reverse, cancel, then browse through minimized apps.
press("SUPER + Tab")
press("Super_R")
elapse(100)
assert(#commands == 0 and actions[1].args.window == "address:0xb")
clear()
press("SUPER + SHIFT + Tab")
elapse(100)
assert(#actions == 0 and commands[1]:find('"selected":"0xc"'))
press("SUPER + Escape")
press("Super_L")
assert(#actions == 0 and #commands == 2 and commands[2]:find("switcher_hide"))
clear()
press("SUPER + Tab")
press("SUPER + Tab")
elapse(150)
assert(#actions == 0 and #commands == 1)
press("Super_L")
assert(commands[3] == "aurora-desktop window restore 0xc")
clear()
replacement.mapped = true
windows = { a, replacement, window("0xe", "foot", 4) }
press("SUPER + grave")
press("SUPER + SHIFT + grave")
assert(actions[1].args.window == "address:0xd" and actions[3].args.window == "address:0xe")
clear()
if config.settings.windows.style == "overlapping" then
    press("CTRL + ALT + left")
    assert(commands[1] == "aurora-desktop window left 0xa")
    windows[2].at = { x = 178, y = 128 }
    hooks["window.open"](windows[3])
    assert(actions[1].args.x == 206 and actions[1].args.y == 150)
    windows[3].size.y = 850
    windows[1].at.y = 84
    windows[2].at.y = 112
    windows[3].at.y = 84
    hooks["window.open"](windows[3])
    assert(actions[2].args.x == 206 and actions[2].args.y == 140)
    windows[3].pinned = true
    hooks["window.open"](windows[3])
    assert(#actions == 2)
else
    assert(keys["CTRL + ALT + left"].args.direction == "left")
end
