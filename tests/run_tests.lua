-- Unit tests for the Medic Arm Lua, run on a plain Lua interpreter from the repo root:
--   lua tests/run_tests.lua            (Lua 5.2+; written to 5.2 semantics like the mod)
-- Loads the real Lua/Autorun/init.lua (which loads Lua/saw.lua) against stub game globals. The stubs
-- model the members the script reads, with the shapes LuaCs/MoonSharp give them:
--   * Game.Paused (LuaGame.cs:29) and GUI.GUI.PauseMenuOpen / SettingsMenuOpen (GUI.cs:202, 226;
--     LuaCs LibClient.lua:40-41 nests the game's GUI class as GUI.GUI) are booleans.
--   * CharacterHealth.OpenHealthWindow (static, client CharacterHealth.cs:143) is nil or a health
--     window; PlayerInput.PrimaryMouseButtonClicked() / DoubleClicked() (PlayerInput.cs:332, 416)
--     return booleans and count their calls. One input step is one think: click(double) makes a
--     step in which the primary button was released, with DoubleClicked() reporting `double`; as in
--     the game, DoubleClicked() says only that two clicks came within 0.4 s, not where the first
--     landed (PlayerInput.cs:514-554), so a test sets it independently of where the clicks were;
--     Inventory.SelectedSlot (Inventory.cs:478) is nil or a slot reference with IsSubSlot, Item,
--     ParentInventory.Owner and Slot.MouseOn() (Inventory.cs:78).
--   * Instance methods are called with "." (MoonSharp binds the instance), so the stubs are closures.
--   * An item has an ID, Prefab.Identifier (its tostring is the identifier) and IsStuckInHandSlot.
--   * The health window's OnItemDropped(item, ignoreMousePos) is a documented mirror of
--     CharacterHealth.cs:1915-1981 for an item with UseInHealthInterface and RequireAmputableLimb:
--     without ignoreMousePos and with the mouse outside the window it returns false and does nothing
--     (:1917-1922); a dead patient gets nothing (:1930); the limb is the first with HealthIndex equal
--     to the selected limb index (the highlighted one when ignoreMousePos is false and one is
--     highlighted, :1932-1938) that is amputable, not severed and not hidden by a prosthesis
--     (:1958-1961); with none it records the vanilla warning, NothingToAmputate when the selected
--     limb index has an amputable limb and RequiresLimbSelection otherwise (:1962-1969), else calls
--     item.ApplyTreatment(Character.Controlled, patient, limb) (:1972). Not mirrored: the hand count
--     check (:1940-1956) and the HumanAIController.ItemTaken call (:1924-1927).
--   * Hook.Add(event, name, fn) keeps one function per name and event, as LuaCs does.

local script_dir = (arg and arg[0] or ""):match("^(.*)[/\\][^/\\]*$") or "."
local mod_dir = script_dir .. "/../MedicArm"
local init_path = mod_dir .. "/Lua/Autorun/init.lua"

local real_print = print
local passed, failed = 0, 0
local current = "?"

local function check(name, condition, detail)
    if condition then
        passed = passed + 1
    else
        failed = failed + 1
        real_print("FAIL [" .. current .. "] " .. name .. (detail and (": " .. detail) or ""))
    end
end

local function eq(name, got, want)
    check(name, got == want, "got " .. tostring(got) .. ", want " .. tostring(want))
end

-- Stub world ----------------------------------------------------------------------------------------

local world

local function identifier(value)
    return setmetatable({}, { __tostring = function() return value end })
end

local function new_character(id, name)
    return { ID = id, Name = name, IsDead = false, limbs = {} }
end

local next_item_id = 100

local function new_item(id, stuck)
    next_item_id = next_item_id + 1
    return { ID = next_item_id, Prefab = { Identifier = identifier(id) }, IsStuckInHandSlot = stuck }
end

local function limb(index, flags)
    flags = flags or {}
    return {
        HealthIndex = index,
        IsAmputable = flags.amputable ~= false,
        IsSevered = flags.severed == true,
        HiddenByProsthesis = flags.hidden == true,
    }
end

local function new_health(patient)
    local health = { Character = patient, selected = -1, highlighted = -1, mouse_in_window = false }
    function health.OnItemDropped(item, ignore_mouse)
        world.dropped[#world.dropped + 1] = { item = item, ignore = ignore_mouse }
        if not ignore_mouse and not health.mouse_in_window then return false end
        if patient.IsDead then return true end
        local index = health.selected
        if not ignore_mouse and health.highlighted > -1 then index = health.highlighted end
        for _, candidate in ipairs(patient.limbs) do
            if candidate.HealthIndex == index and candidate.IsAmputable and not candidate.IsSevered
                and not candidate.HiddenByProsthesis then
                item.ApplyTreatment(Character.Controlled, patient, candidate)
                return true
            end
        end
        local amputable_here = false
        for _, candidate in ipairs(patient.limbs) do
            if candidate.HealthIndex == index and candidate.IsAmputable then amputable_here = true end
        end
        world.warnings[#world.warnings + 1] =
            amputable_here and "Warning.NothingToAmputate" or "Warning.RequiresLimbSelection"
        return true
    end
    return health
end

local function slot_for(item, owner, mouse_on)
    return {
        IsSubSlot = false,
        Item = item,
        ParentInventory = { Owner = owner },
        Slot = { MouseOn = function() return mouse_on ~= false end },
    }
end

local function reset_world(opts)
    opts = opts or {}
    world = {
        hooks = {},
        registered = {},
        logs = {},
        applied = {},
        dropped = {},
        warnings = {},
        input_calls = 0,
        clicked = false,
        double = false,
    }
    CLIENT = opts.client ~= false
    SERVER = not CLIENT
    Game = { Paused = false }
    GUI = { GUI = { PauseMenuOpen = false, SettingsMenuOpen = false } }
    Hook = {
        Add = function(event, name, fn)
            if opts.hook_error then error(opts.hook_error) end
            world.hooks[event] = world.hooks[event] or {}
            world.hooks[event][name] = fn
        end,
    }
    LuaUserData = {
        RegisterType = function(name)
            world.registered[#world.registered + 1] = name
            return {}
        end,
    }
    PlayerInput = {
        PrimaryMouseButtonClicked = function()
            world.input_calls = world.input_calls + 1
            return world.clicked
        end,
        DoubleClicked = function()
            world.input_calls = world.input_calls + 1
            return world.double
        end,
    }
    local player = new_character(1, "player")
    player.limbs = { limb(0, { amputable = false }), limb(3), limb(4) }
    local patient = new_character(2, "patient")
    patient.limbs = { limb(0, { amputable = false }), limb(3), limb(4) }
    world.player, world.patient = player, patient
    Character = { Controlled = player }
    world.saw = new_item("medicarm_bonesaw", true)
    world.saw.ApplyTreatment = function(user, target, chosen)
        world.applied[#world.applied + 1] = { user = user, target = target, limb = chosen }
    end
    local health = new_health(patient)
    health.selected = 3
    CharacterHealth = { OpenHealthWindow = health }
    Inventory = { SelectedSlot = slot_for(world.saw, player) }
    print = function(message) world.logs[#world.logs + 1] = tostring(message) end
end

local function load_mod()
    local chunk = assert(loadfile(init_path))
    chunk(mod_dir)
end

local function think(times)
    for _ = 1, times or 1 do
        for _, fn in pairs(world.hooks.think or {}) do fn(0.016) end
    end
end

-- One input step with a primary click; `double` is what DoubleClicked() reports in it.
local function click(double)
    world.clicked, world.double = true, double == true
    think()
    world.clicked, world.double = false, false
end

-- A genuine double-click where the mouse is: two clicks, the second a double-click.
local function double_click()
    click(false)
    click(true)
end

local function hook_count(event)
    local n = 0
    for _ in pairs(world.hooks[event] or {}) do n = n + 1 end
    return n
end

local function logs_matching(pattern)
    local n = 0
    for _, line in ipairs(world.logs) do
        if line:find(pattern, 1, true) then n = n + 1 end
    end
    return n
end

local function test(name, fn)
    current = name
    reset_world()
    local ok, err = pcall(fn)
    print = real_print
    if not ok then
        failed = failed + 1
        real_print("ERROR [" .. name .. "] " .. tostring(err))
    end
end

-- Tests ---------------------------------------------------------------------------------------------

test("load on a client registers one think and says it is on", function()
    load_mod()
    eq("think hooks", hook_count("think"), 1)
    check("named hook", world.hooks.think["MedicArm.sawThink"] ~= nil)
    eq("on line", logs_matching("[MedicArm] arm saw surgery on (v0.1.0): "), 1)
    eq("types registered", #world.registered, 2)
    eq("one global table", type(MedicArm), "table")
end)

test("a double-click on the arm's saw applies it once to the selected limb", function()
    load_mod()
    double_click()
    eq("one application", #world.applied, 1)
    local call = world.applied[1] or {}
    check("user is the controlled character", call.user == world.player)
    check("patient is the window's character", call.target == world.patient)
    check("limb is the selected one", call.limb == world.patient.limbs[2])
    eq("selected limb, not the hovered one", (world.dropped[1] or {}).ignore, true)
    think(5)
    eq("still one after steps without a click", #world.applied, 1)
    double_click()
    eq("a second double-click applies again", #world.applied, 2)
    check("the saw is still the slot's item", Inventory.SelectedSlot.Item == world.saw)
    eq("still stuck in the hand", world.saw.IsStuckInHandSlot, true)
end)

test("a click elsewhere, then one click on the saw, applies nothing", function()
    load_mod()
    local on_saw = Inventory.SelectedSlot
    -- First click on a limb in the health window (no slot under the mouse).
    Inventory.SelectedSlot = nil
    click(false)
    -- Second click on the saw within the double-click time: the game reports a double-click.
    Inventory.SelectedSlot = on_saw
    click(true)
    eq("no application", #world.applied, 0)
    -- First click on another slot (the pouch of another arm), then the saw.
    Inventory.SelectedSlot = slot_for(new_item("medicarm_pouch", true), world.player)
    click(false)
    Inventory.SelectedSlot = on_saw
    click(true)
    eq("still none", #world.applied, 0)
    -- First click on another arm's saw, then this saw.
    Inventory.SelectedSlot = slot_for(new_item("medicarm_bonesaw", true), world.player)
    click(false)
    Inventory.SelectedSlot = on_saw
    click(true)
    eq("none across two saws", #world.applied, 0)
    eq("still on", MedicArm.Saw.enabled, true)
end)

test("two clicks on the saw across a change of patient apply nothing", function()
    load_mod()
    click(false)
    local other = new_character(3, "other patient")
    other.limbs = { limb(3) }
    local second = new_health(other)
    second.selected = 3
    CharacterHealth.OpenHealthWindow = second
    click(true)
    eq("no application for the first pair", #world.applied, 0)
    double_click()
    eq("a fresh double-click on the new patient applies", #world.applied, 1)
    check("to the new patient", (world.applied[1] or {}).target == other)
end)

test("a triple click applies once", function()
    load_mod()
    double_click()
    click(true)
    eq("one application", #world.applied, 1)
end)

test("closing the window between the clicks forgets the first", function()
    load_mod()
    local health = CharacterHealth.OpenHealthWindow
    click(false)
    CharacterHealth.OpenHealthWindow = nil
    think()
    CharacterHealth.OpenHealthWindow = health
    click(true)
    eq("no application", #world.applied, 0)
end)

test("surgery on yourself goes to your own selected limb", function()
    load_mod()
    local own = new_health(world.player)
    own.selected = 4
    CharacterHealth.OpenHealthWindow = own
    double_click()
    eq("one application", #world.applied, 1)
    check("patient is the player", (world.applied[1] or {}).target == world.player)
    check("limb 4", (world.applied[1] or {}).limb == world.player.limbs[3])
end)

test("nothing without the arm's saw in the hand", function()
    load_mod()
    -- Another mode: the pouch is the arm's tool in the hand.
    Inventory.SelectedSlot = slot_for(new_item("medicarm_pouch", true), world.player)
    double_click()
    -- The saw stowed inside the arm (not stuck in a hand).
    Inventory.SelectedSlot = slot_for(new_item("medicarm_bonesaw", false), world.player)
    double_click()
    -- A vanilla saw in the hand: vanilla handles that one.
    Inventory.SelectedSlot = slot_for(new_item("bonesaw", false), world.player)
    double_click()
    -- No slot under the mouse, or a sub-inventory slot.
    Inventory.SelectedSlot = nil
    double_click()
    local sub = slot_for(world.saw, world.player)
    sub.IsSubSlot = true
    Inventory.SelectedSlot = sub
    double_click()
    eq("no applications", #world.applied, 0)
    eq("nothing dropped on the window", #world.dropped, 0)
    eq("still on", MedicArm.Saw.enabled, true)
end)

test("nothing with the health window closed, and no input read", function()
    load_mod()
    CharacterHealth.OpenHealthWindow = nil
    double_click()
    think(3)
    eq("no applications", #world.applied, 0)
    eq("no input read", world.input_calls, 0)
    eq("no off line", logs_matching("off"), 0)
    eq("still on", MedicArm.Saw.enabled, true)
end)

test("nothing for a single click, or a double-click off the slot", function()
    load_mod()
    click(false)
    think(30)
    click(false)
    eq("two single clicks far apart", #world.applied, 0)
    Inventory.SelectedSlot = slot_for(world.saw, world.player, false)
    double_click()
    eq("no applications", #world.applied, 0)
end)

test("nothing with no limb or an invalid limb selected", function()
    load_mod()
    local health = CharacterHealth.OpenHealthWindow
    local limbs = world.patient.limbs
    health.selected = -1
    double_click()
    health.selected = 0 -- not amputable
    double_click()
    limbs[2].IsSevered = true
    health.selected = 3
    double_click()
    limbs[2].IsSevered, limbs[2].HiddenByProsthesis = false, true
    double_click()
    eq("no applications", #world.applied, 0)
    eq("no limb selected", world.warnings[1], "Warning.RequiresLimbSelection")
    eq("torso, not amputable", world.warnings[2], "Warning.RequiresLimbSelection")
    eq("severed limb", world.warnings[3], "Warning.NothingToAmputate")
    eq("limb hidden by a prosthesis", world.warnings[4], "Warning.NothingToAmputate")
    eq("four warnings", #world.warnings, 4)
end)

test("never for a character other than the controlled one", function()
    load_mod()
    Inventory.SelectedSlot = slot_for(world.saw, world.patient)
    double_click()
    Inventory.SelectedSlot = slot_for(world.saw, world.player)
    Character.Controlled = nil
    double_click()
    eq("still on without a controlled character", MedicArm.Saw.enabled, true)
    Character.Controlled = new_character(9, "someone else")
    double_click()
    eq("no applications", #world.applied, 0)
    eq("no off line", logs_matching("off"), 0)
end)

test("nothing for a double-click on an empty hand slot", function()
    load_mod()
    Inventory.SelectedSlot = slot_for(nil, world.player)
    double_click()
    eq("no applications", #world.applied, 0)
    eq("nothing dropped on the window", #world.dropped, 0)
    eq("still on", MedicArm.Saw.enabled, true)
    eq("no off line", logs_matching("off"), 0)
end)

test("nothing while paused or with the pause or settings menu open", function()
    load_mod()
    Game.Paused = true
    double_click()
    Game.Paused = false
    GUI.GUI.PauseMenuOpen = true
    double_click()
    GUI.GUI.PauseMenuOpen = false
    GUI.GUI.SettingsMenuOpen = true
    double_click()
    eq("no applications", #world.applied, 0)
    eq("no input read", world.input_calls, 0)
    eq("still on", MedicArm.Saw.enabled, true)
    eq("no off line", logs_matching("off"), 0)
    -- A click on the saw just before pausing does not pair with one just after.
    GUI.GUI.SettingsMenuOpen = false
    click(false)
    Game.Paused = true
    think()
    Game.Paused = false
    click(true)
    eq("no pair across a pause", #world.applied, 0)
    double_click()
    eq("applies once unpaused", #world.applied, 1)
end)

test("a throwing engine call turns the feature off with one log line", function()
    load_mod()
    Inventory.SelectedSlot = setmetatable({}, { __index = function() error("Cannot access field") end })
    click(false)
    eq("off line", logs_matching("[MedicArm] arm saw surgery off: "), 1)
    eq("off", MedicArm.Saw.enabled, false)
    Inventory.SelectedSlot = slot_for(world.saw, world.player)
    local calls = world.input_calls
    double_click()
    think(3)
    eq("nothing after it is off", #world.applied, 0)
    eq("no more input read", world.input_calls, calls)
    eq("still one log line", logs_matching("off"), 1)
end)

test("a failing registration turns it off at load", function()
    reset_world({ hook_error = "no such hook" })
    load_mod()
    eq("no hooks", hook_count("think"), 0)
    eq("off line", logs_matching("[MedicArm] arm saw surgery off: "), 1)
    eq("no on line", logs_matching("surgery on"), 0)
end)

test("a dedicated server registers nothing", function()
    reset_world({ client = false })
    load_mod()
    eq("no hooks", hook_count("think"), 0)
    eq("no types registered", #world.registered, 0)
    eq("no on line", logs_matching("surgery on"), 0)
end)

test("a Lua reload does not double-register", function()
    load_mod()
    load_mod()
    eq("one think hook", hook_count("think"), 1)
    double_click()
    eq("one application per double-click", #world.applied, 1)
end)

print = real_print
real_print(string.format("%d passed, %d failed", passed, failed))
if failed > 0 then os.exit(1) end
