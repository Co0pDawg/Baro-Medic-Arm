-- Unit tests for the Medic Arm Lua, run on a plain Lua interpreter from the repo root:
--   lua tests/run_tests.lua            (Lua 5.2+; written to 5.2 semantics like the mod)
-- Loads the real Lua/Autorun/init.lua (which loads Lua/saw.lua and, on a client, Lua/armwheel.lua)
-- against stub game globals. The stubs model the members the scripts read, with the shapes
-- LuaCs/MoonSharp give them (the tool wheel's stubs are described above its tests):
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

-- A character. Its key reads and hand-prosthetic slots are the tool wheel's stubs (see the wheel tests):
-- IsKeyHit / IsKeyDown read the shared world input, as any character's would on this client, and
-- Inventory.IsInLimbSlot(item, slot) is true when that slot holds the item.
local function new_character(id, name)
    local character = {
        ID = id, Name = name, IsDead = false, IsIncapacitated = false, LockHands = false, Stun = 0,
        limbs = {}, slots = {},
    }
    character.IsKeyHit = function(input) return world.hit[input] == true end
    character.IsKeyDown = function(input) return world.down[input] == true end
    character.Inventory = {
        IsInLimbSlot = function(item, slot) return character.slots[slot] == item end,
    }
    return character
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
        -- tool wheel
        patches = {},
        accessible = {},
        hit = {},
        down = {},
        sets = {},
        vanilla_sets = {},
        vanilla_events = 0,
        events = {},
        drawn = {},
        lines = 0,
        icon_draws = 0,
        texts = {},
        tag_reads = 0,
        another_item = false,
        dialogs = { IsDialogOpen = false },
    }
    ArmWheel = nil
    CLIENT = opts.client ~= false
    SERVER = not CLIENT
    Game = { Paused = false, IsMultiplayer = opts.multiplayer == true }
    GUI = {
        GUI = {
            PauseMenuOpen = false,
            SettingsMenuOpen = false,
            InputBlockingMenuOpen = false,
            KeyboardDispatcher = { Subscriber = nil },
            DrawLine = function() world.lines = world.lines + 1 end,
            DrawString = function(_, pos, text, color, back)
                world.drawn[#world.drawn + 1] = { pos = pos, text = text, color = color, back = back }
            end,
        },
    }
    Hook = {
        Add = function(event, name, fn)
            if opts.hook_error then error(opts.hook_error) end
            world.hooks[event] = world.hooks[event] or {}
            world.hooks[event][name] = fn
        end,
        Patch = function(identifier, class, method, params, fn, kind)
            if opts.patch_error then error(opts.patch_error, 0) end
            world.patches[identifier] = { class = class, method = method, params = params, fn = fn, kind = kind }
        end,
        HookMethodType = { Before = "Before", After = "After" },
    }
    LuaUserData = {
        RegisterType = function(name)
            world.registered[#world.registered + 1] = name
            return { descriptor = name }
        end,
        MakeFieldAccessible = function(_, name) world.accessible[#world.accessible + 1] = name end,
        MakeMethodAccessible = function(_, name) world.accessible[#world.accessible + 1] = name end,
        CreateEnumTable = function() return { Inherit = 0, No = 1, Yes = 2 } end,
        -- ConversationAction gives the dialog flag; anything else is the callable event data type.
        CreateStatic = function(name)
            if name == "Barotrauma.ConversationAction" then return world.dialogs end
            return setmetatable({}, {
                __call = function(_, component, extra)
                    if opts.event_data_error then error(opts.event_data_error, 0) end
                    world.event_data_built = (world.event_data_built or 0) + 1
                    return { component = component, extra = extra }
                end,
            })
        end,
    }
    InputType = { PreviousFireMode = "PreviousFireMode", NextFireMode = "NextFireMode" }
    InvSlotType = { LeftHandProsthetic = 2048, RightHandProsthetic = 1024 }
    Networking = {
        CreateEntityEvent = function(entity, data)
            if world.event_error then error(world.event_error) end
            world.events[#world.events + 1] = { entity = entity, data = data }
        end,
    }
    TextManager = {
        ContainsTag = function(key)
            world.tag_reads = world.tag_reads + 1
            return world.texts[key] ~= nil
        end,
        Get = function(key) return { Value = world.texts[key] or key } end,
    }
    Vector2 = function(x, y) return { X = x, Y = y } end
    Color = function(r, g, b, a) return { R = r, G = g, B = b, A = a } end
    SpriteEffects = { None = 0 }
    PlayerInput = {
        MousePosition = { X = 500, Y = 400 },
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
    -- The saw's think and the tool wheel's (armwheel.lua, tested below).
    eq("think hooks", hook_count("think"), 2)
    check("named hook", world.hooks.think["MedicArm.sawThink"] ~= nil)
    check("wheel hook", world.hooks.think["ArmWheel.think"] ~= nil)
    eq("on line", logs_matching("[MedicArm] arm saw surgery on (v0.1.0): "), 1)
    eq("types registered", table.concat(world.registered, " "),
        "Barotrauma.Inventory+SlotReference Barotrauma.VisualSlot Barotrauma.SwappableProsthetic"
        .. " Barotrauma.ConversationAction")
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
    eq("one think hook each for the saw and the wheel", hook_count("think"), 2)
    double_click()
    eq("one application per double-click", #world.applied, 1)
end)

-- Tool wheel (Lua/armwheel.lua) ---------------------------------------------------------------------
-- Stubs, with the shapes LuaCs/MoonSharp give them:
--   * Hook.Patch(identifier, class, method, parameterTypes, fn, kind) keeps one patch per identifier,
--     as LuaCs replaces a patch of the same identifier (LuaPatcherService.cs:683-722).
--   * An arm is an item whose Components list holds a SwappableProsthetic stub: Name, Mode, ForceMode,
--     linkedItems (its tools in mode order), requestedMode, Item and IsAnotherItemTakingFireModeInput().
--     Writing CurrentMode records the request and sets Mode, as SetMode does when the hand is free
--     (SwappableProsthetic.cs:37-47, 355-407); writing any other field stores it. An arm may carry
--     LightComponent stubs (Name, IsOn).
--   * A character wears an arm when character.slots[InvSlotType.LeftHandProsthetic or
--     RightHandProsthetic] holds it (Inventory.IsInLimbSlot). Key reads go through the shared world.hit
--     (one frame) and world.down (while held), indexed by InputType value.
--   * One frame (frame()) runs what one game update does for the wheel: for each worn arm with tools
--     (SwappableProsthetic.Update calls UpdateLocalControls only then, SwappableProsthetic.cs:121-139,
--     197), the wheel's Before-patch and then, unless it set PreventExecution, vanilla_controls; then
--     every think hook; then the wheel's After-patch on GUI.Draw; then the key-hit edges clear.
--   * vanilla_controls is a documented mirror of client SwappableProsthetic.cs:88-135: it returns
--     unless the wearer is the controlled character, not incapacitated, hands not locked, ForceMode -1
--     and tools known; with no other item taking the keys, the left arm's PreviousFireMode hit or the
--     right arm's NextFireMode hit makes the next mode (Mode + 1) mod (tools + 1); a multiplayer client
--     then sets requestedMode and counts one client event (world.vanilla_events), anything else sets
--     Mode (world.vanilla_sets). Not mirrored: the hotkey tooltip refresh (:105-122).
--   * Networking.CreateEntityEvent(entity, data) records the event; Item.ComponentStateEventData is the
--     callable LuaUserData.CreateStatic returns ({component, extra}). TextManager.ContainsTag reads
--     world.texts and counts its calls; Get(key).Value is the text. GUI.GUI.DrawString / DrawLine
--     record what is drawn; a sprite's Draw counts icon draws.

local WHEEL_PATH = mod_dir .. "/Lua/armwheel.lua"
local SLOTS = { left = 2048, right = 1024 }
local KEYS = { left = "PreviousFireMode", right = "NextFireMode" }
local DT = 0.05

local function new_sprite()
    local sprite = { SourceRect = { Width = 64, Height = 32 }, Origin = { X = 32, Y = 16 } }
    sprite.Draw = function()
        if world.icon_error then error(world.icon_error) end
        world.icon_draws = world.icon_draws + 1
    end
    return sprite
end

local function new_arm(id, tool_names, opts)
    opts = opts or {}
    local arm = new_item(id, false)
    arm.Prefab.InventoryIcon = new_sprite()
    local tools = {}
    for i, name in ipairs(tool_names) do
        local tool = new_item(name, false)
        tool.Name = name
        tool.Prefab.InventoryIcon = new_sprite()
        tools[i] = tool
    end
    local fields = {
        Name = "SwappableProsthetic", Mode = 0, ForceMode = -1, linkedItems = tools, requestedMode = 0,
        Item = arm,
    }
    fields.IsAnotherItemTakingFireModeInput = function() return world.another_item end
    local component = setmetatable({}, {
        __index = fields,
        __newindex = function(_, key, value)
            if key == "CurrentMode" then
                world.sets[#world.sets + 1] = { arm = arm, mode = value }
                fields.Mode = value
            else
                fields[key] = value
            end
        end,
    })
    arm.Components = { { Name = "Holdable" }, component }
    if opts.lights then
        arm.lights = { { Name = "LightComponent", IsOn = false }, { Name = "LightComponent", IsOn = false } }
        arm.Components[#arm.Components + 1] = arm.lights[1]
        arm.Components[#arm.Components + 1] = arm.lights[2]
    end
    arm.component = component
    arm.fields = fields
    return arm
end

local function wear(character, arm, side)
    character.slots[SLOTS[side]] = arm
end

local function vanilla_controls(component, wearer, side)
    local controlled = Character.Controlled
    if wearer == nil or controlled == nil or wearer.ID ~= controlled.ID then return end
    if wearer.IsIncapacitated or wearer.LockHands then return end
    if component.ForceMode > -1 or component.linkedItems == nil then return end
    local next_mode = component.Mode
    if not component.IsAnotherItemTakingFireModeInput() and wearer.IsKeyHit(KEYS[side]) then
        next_mode = next_mode + 1
    end
    next_mode = next_mode % (#component.linkedItems + 1)
    if next_mode == component.Mode then return end
    if Game.IsMultiplayer then
        component.requestedMode = next_mode
        world.vanilla_events = world.vanilla_events + 1
    else
        world.vanilla_sets[#world.vanilla_sets + 1] = { arm = component.Item, mode = next_mode }
        component.Item.fields.Mode = next_mode
    end
end

local function frame(delta)
    local characters = { world.player, world.patient }
    for _, extra in ipairs(world.characters or {}) do characters[#characters + 1] = extra end
    for _, character in ipairs(characters) do
        for _, side in ipairs({ "left", "right" }) do
            local arm = character.slots[SLOTS[side]]
            if arm ~= nil and #arm.component.linkedItems > 0 then
                local ptable = { wearer = character, currSlotType = side }
                local patch = world.patches["ArmWheel.updateLocalControls"]
                if patch then patch.fn(arm.component, ptable) end
                if ptable.PreventExecution == true then
                    world.prevented[#world.prevented + 1] = character
                else
                    vanilla_controls(arm.component, character, side)
                end
            end
        end
    end
    for _, fn in pairs(world.hooks.think or {}) do fn(delta or DT) end
    local draw = world.patches["ArmWheel.guiDraw"]
    if draw then draw.fn(nil, { cam = "camera", spriteBatch = "spriteBatch" }) end
    world.hit = {}
end

local function prevented_for(character)
    local n = 0
    for _, who in ipairs(world.prevented) do
        if who == character then n = n + 1 end
    end
    return n
end

local function press(side)
    world.down[KEYS[side]] = true
    world.hit[KEYS[side]] = true
    frame()
end

local function hold(seconds)
    local t = 0
    while t < seconds - 1e-9 do
        frame()
        t = t + DT
    end
end

local function release(side)
    world.down[KEYS[side]] = false
    frame()
end

local function tap(side)
    press(side)
    release(side)
end

local function mouse(x, y)
    PlayerInput.MousePosition = { X = x, Y = y }
end

-- Moves the cursor to the middle of sector k (0-based, clockwise from the top) of n, 80 px out from
-- where the wheel opened (500, 400).
local function aim(k, n)
    local angle = k * 2 * math.pi / n
    mouse(500 + 80 * math.sin(angle), 400 - 80 * math.cos(angle))
end

-- Opens the wheel on `side`: press, then hold past the threshold. Clears what was drawn before.
local function open_wheel(side)
    mouse(500, 400)
    press(side)
    hold(0.3)
    world.drawn = {}
    frame()
end

local function drawn_texts()
    local out = {}
    for _, entry in ipairs(world.drawn) do out[#out + 1] = entry.text end
    return table.concat(out, "|")
end

local function modes_set()
    local out = {}
    for _, entry in ipairs(world.sets) do out[#out + 1] = tostring(entry.mode) end
    return table.concat(out, ",")
end

local MEDIC_TOOLS = { "Medic Arm (Bone Saw)", "Medic Arm (Syringe Gun)", "Medic Arm (Medicine Pouch)" }
-- The wheel's labels for that arm when the mod's own text keys are not loaded (the stubs load none).
local MEDIC_LABELS = "Hand|" .. table.concat(MEDIC_TOOLS, "|")

-- A client in single player with the mod loaded, the health window closed and a three-tool arm on
-- the player's left arm.
local function wheel_world(opts)
    opts = opts or {}
    reset_world(opts)
    load_mod()
    CharacterHealth.OpenHealthWindow = nil
    world.prevented = {}
    world.arm = new_arm(opts.id or "medicarmprosthetic", opts.tools or MEDIC_TOOLS, opts)
    wear(world.player, world.arm, "left")
    world.logs = {}
    return world.arm
end

local function load_wheel(version)
    local file = assert(io.open(WHEEL_PATH, "rb"))
    local source = file:read("*a")
    file:close()
    if version then
        local replaced, count = source:gsub("local VERSION = 1\n", "local VERSION = " .. version .. "\n")
        assert(count == 1, "VERSION line not found")
        source = replaced
    end
    assert(load(source, "armwheel.lua"))()
end

test("the tool wheel loads on a client: patches, think, opened members, on line", function()
    load_mod()
    local controls = world.patches["ArmWheel.updateLocalControls"] or {}
    eq("controls class", controls.class, "Barotrauma.SwappableProsthetic")
    eq("controls method", controls.method, "UpdateLocalControls")
    eq("controls params", table.concat(controls.params or {}, ","), "Barotrauma.Character,Barotrauma.InvSlotType")
    eq("controls kind", controls.kind, "Before")
    local draw = world.patches["ArmWheel.guiDraw"] or {}
    eq("draw class", draw.class, "Barotrauma.GUI")
    eq("draw method", draw.method, "Draw")
    eq("draw params", table.concat(draw.params or {}, ","),
        "Barotrauma.Camera,Microsoft.Xna.Framework.Graphics.SpriteBatch")
    eq("draw kind", draw.kind, "After")
    check("think", world.hooks.think["ArmWheel.think"] ~= nil)
    eq("opened", table.concat(world.accessible, ","), "linkedItems,requestedMode,IsAnotherItemTakingFireModeInput")
    eq("active", ArmWheel.active, true)
    eq("version is a number", type(ArmWheel.VERSION), "number")
    eq("on line", logs_matching("[ArmWheel] tool wheel on (v1): "), 1)
end)

test("a tap cycles once to vanilla's next mode, on release", function()
    local arm = wheel_world()
    press("left")
    eq("nothing on key-down", #world.sets, 0)
    eq("vanilla skipped on key-down", #world.vanilla_sets, 0)
    release("left")
    eq("mode 1 on release", modes_set(), "1")
    eq("once", #world.sets, 1)
    check("for this arm", (world.sets[1] or {}).arm == arm)
    hold(0.5)
    eq("still once", #world.sets, 1)
    tap("left")
    tap("left")
    tap("left")
    eq("1, 2, 3, then back to the hand", modes_set(), "1,2,3,0")
    eq("vanilla never cycled as well", #world.vanilla_sets, 0)
end)

test("holding opens the wheel and nothing cycles", function()
    local arm = wheel_world()
    press("left")
    hold(0.15)
    eq("not open before the threshold", ArmWheel.press.open, false)
    eq("nothing drawn yet", #world.drawn, 0)
    hold(0.15)
    eq("open after it", ArmWheel.press.open, true)
    world.drawn = {}
    frame()
    -- The Medic Arm's own text keys are not loaded here, so the tools show their names.
    eq("one sector per mode", drawn_texts(), MEDIC_LABELS)
    check("icons drawn", world.icon_draws > 0)
    check("dividers drawn", world.lines > 0)
    eq("no mode set while held", #world.sets, 0)
    eq("vanilla did not cycle", #world.vanilla_sets, 0)
    eq("still mode 0", arm.component.Mode, 0)
end)

test("releasing on a sector requests that mode once, in single player", function()
    local arm = wheel_world()
    open_wheel("left")
    aim(2, 4)
    frame()
    eq("syringe gun highlighted", ArmWheel.press.highlighted, 3)
    release("left")
    eq("mode 2", modes_set(), "2")
    hold(0.5)
    eq("once", #world.sets, 1)
    eq("Mode", arm.component.Mode, 2)
    eq("no network event in single player", #world.events, 0)
    world.drawn = {}
    frame()
    eq("nothing drawn once closed", #world.drawn, 0)
end)

test("releasing in the centre changes nothing", function()
    wheel_world()
    open_wheel("left")
    aim(1, 4)
    frame()
    mouse(510, 395) -- back inside the dead zone
    frame()
    eq("nothing highlighted", ArmWheel.press.highlighted, nil)
    release("left")
    eq("no mode", #world.sets, 0)
    eq("no vanilla cycle", #world.vanilla_sets, 0)
    open_wheel("left") -- never moved the cursor
    release("left")
    eq("still none", #world.sets, 0)
    -- From a tool: a cancelled wheel must not put the tool away.
    local arm = wheel_world()
    arm.fields.Mode = 2
    open_wheel("left")
    aim(3, 4)
    frame()
    mouse(495, 405)
    release("left")
    eq("from mode 2: no request", #world.sets, 0)
    eq("from mode 2: still mode 2", arm.component.Mode, 2)
    open_wheel("left")
    release("left")
    eq("from mode 2, never moved: no request", #world.sets, 0)
    eq("from mode 2, never moved: still mode 2", arm.component.Mode, 2)
end)

test("the left key drives the left arm and the right key the right arm", function()
    local left = wheel_world()
    local right = new_arm("utilityarmprosthetic", { "Welder", "Cutter", "Wrench" })
    wear(world.player, right, "right")
    tap("right")
    eq("right arm to 1", right.component.Mode, 1)
    eq("left arm untouched", left.component.Mode, 0)
    tap("left")
    eq("left arm to 1", left.component.Mode, 1)
    eq("right arm still 1", right.component.Mode, 1)
    open_wheel("right")
    aim(3, 4)
    release("right")
    eq("right arm picked 3", right.component.Mode, 3)
    eq("left arm still 1", left.component.Mode, 1)
    eq("three requests", #world.sets, 3)
    -- An arm on the left ignores the right key, and the other way round.
    world.sets = {}
    local solo = wheel_world()
    tap("right")
    eq("right key, left arm: nothing", solo.component.Mode, 0)
    eq("no request", #world.sets, 0)
end)

test("an arm of any mod with a SwappableProsthetic works, any number of modes", function()
    local arm = wheel_world({ id = "somemod_customarm", tools = { "Claw", "Drill" } })
    tap("left")
    eq("tap", arm.component.Mode, 1)
    open_wheel("left")
    eq("hand and two tools", drawn_texts(), "Hand|Claw|Drill")
    aim(2, 3)
    release("left")
    eq("picked the drill", arm.component.Mode, 2)
end)

test("an eight-tool arm and a two-tool arm lay out one sector per mode", function()
    for _, count in ipairs({ 8, 2 }) do
        local names = {}
        for i = 1, count do names[i] = "Tool " .. i end
        local arm = wheel_world({ id = "ekmod_bigarm", tools = names })
        local n = count + 1
        open_wheel("left")
        eq(count .. " tools: sectors", #world.drawn, n)
        -- Each label sits in its own sector, clockwise from the top.
        for i, entry in ipairs(world.drawn) do
            local centre_x = entry.pos.X + #entry.text * ArmWheel.CHAR_WIDTH / 2
            eq(count .. " tools: label " .. i .. " in its sector",
                ArmWheel.sector_at(centre_x - 500, entry.pos.Y - 400, n), i)
        end
        release("left")
        local order = { }
        for k = 1, count do order[#order + 1] = k end
        order[#order + 1] = 0
        for _, k in ipairs(order) do
            open_wheel("left")
            aim(k, n)
            release("left")
            eq(count .. " tools: picked mode " .. k, arm.component.Mode, k)
        end
        eq(count .. " tools: one request each", #world.sets, count + 1)
    end
end)

test("labels come from the arm's text keys, else the tool's name and Hand", function()
    wheel_world({ id = "somemod_customarm", tools = { "Claw", "Drill" } })
    world.texts["armwheel.somemod_customarm.mode1"] = "Big Claw"
    open_wheel("left")
    eq("key present, key absent", drawn_texts(), "Hand|Big Claw|Drill")
    local reads = world.tag_reads
    hold(0.5)
    eq("looked up once, when the wheel opened", world.tag_reads, reads)
    release("left")
    world.texts["armwheel.hand"] = "Fist"
    open_wheel("left")
    eq("armwheel.hand", drawn_texts(), "Fist|Big Claw|Drill")
    release("left")
    world.texts["armwheel.somemod_customarm.mode0"] = "Grabber"
    open_wheel("left")
    eq("the arm's own mode 0 key wins", drawn_texts(), "Grabber|Big Claw|Drill")
    release("left")
end)

test("the current mode is marked and the highlighted sector shown", function()
    local arm = wheel_world()
    arm.fields.Mode = 2
    open_wheel("left")
    aim(1, 4)
    frame()
    world.drawn = {}
    frame()
    local hand, picked, current = world.drawn[1] or {}, world.drawn[2] or {}, world.drawn[3] or {}
    check("current mode in its own colour", current.color ~= nil and current.color ~= hand.color)
    check("highlighted sector on its own background", picked.back ~= nil and picked.back ~= hand.back)
    eq("the others alike", picked.color, hand.color)
end)

local NOT_TO_ACT = {
    { "paused", function() Game.Paused = true end, true },
    { "pause menu", function() GUI.GUI.PauseMenuOpen = true end, true },
    { "settings menu", function() GUI.GUI.SettingsMenuOpen = true end, true },
    { "text box focused", function() GUI.GUI.KeyboardDispatcher.Subscriber = {} end, true },
    { "health window", function() CharacterHealth.OpenHealthWindow = new_health(world.patient) end, true },
    { "stunned", function() world.player.Stun = 2 end, true },
    -- In game a dead character is also incapacitated; IsDead alone tests the wheel's own check, and the
    -- mirror (gated on IsIncapacitated only) then cycles.
    { "dead", function() world.player.IsDead = true end, true },
    -- The game resets the keys for these (client Character.cs:297-309); the mirror does not.
    { "console or other input-blocking menu", function() GUI.GUI.InputBlockingMenuOpen = true end, true },
    { "controls disabled", function() Character.DisableControls = true end, true },
    { "event dialog", function() world.dialogs.IsDialogOpen = true end, true },
    { "unconscious", function() world.player.IsIncapacitated = true end, false },
    { "hands locked", function() world.player.LockHands = true end, false },
}

test("when not to act: the wheel leaves the key to vanilla", function()
    for _, case in ipairs(NOT_TO_ACT) do
        local name, apply, vanilla_cycles = case[1], case[2], case[3]
        local arm = wheel_world()
        apply()
        press("left")
        eq(name .. ": no press", ArmWheel.press, nil)
        hold(0.5)
        release("left")
        eq(name .. ": the wheel set nothing", #world.sets, 0)
        eq(name .. ": nothing drawn", #world.drawn, 0)
        eq(name .. ": vanilla as without the wheel", #world.vanilla_sets, vanilla_cycles and 1 or 0)
        eq(name .. ": still on", ArmWheel.active, true)
        eq(name .. ": vanilla never skipped", prevented_for(world.player), 0)
        check(name .. ": arm", arm ~= nil)
    end
end)

test("when not to act: no controlled character, a bot or another player's arm", function()
    wheel_world()
    Character.Controlled = nil
    tap("left")
    eq("no controlled character: nothing", #world.sets + #world.vanilla_sets, 0)
    eq("no press", ArmWheel.press, nil)
    eq("no controlled character: still on", ArmWheel.active, true)
    local arm = wheel_world()
    world.player.slots = {}
    local other = new_character(7, "bot")
    world.characters = { other }
    wear(other, arm, "left")
    tap("left")
    open_wheel("left")
    release("left")
    eq("another character's arm: nothing", #world.sets + #world.vanilla_sets, 0)
    eq("never a press", ArmWheel.press, nil)
    eq("vanilla never skipped for it", prevented_for(other), 0)
    eq("still on", ArmWheel.active, true)
    eq("request_mode refuses it", ArmWheel.request_mode(arm, 1), false)
    world.characters = nil
end)

test("a condition arising during a press cancels it", function()
    for _, case in ipairs(NOT_TO_ACT) do
        local name, apply = case[1], case[2]
        wheel_world()
        press("left")
        apply()
        -- Menus and text boxes reset the keys: the key looks released.
        world.down = {}
        frame()
        eq(name .. ": short press cancelled", #world.sets, 0)
        eq(name .. ": no press left", ArmWheel.press, nil)
        wheel_world()
        open_wheel("left")
        aim(1, 4)
        frame()
        apply()
        release("left")
        eq(name .. ": open wheel cancelled, no pick", #world.sets, 0)
    end
    -- Taking the arm off during a press cancels it too.
    wheel_world()
    press("left")
    world.player.slots = {}
    release("left")
    eq("arm taken off: nothing", #world.sets, 0)
end)

test("vanilla's own gates: forced mode or another item on the keys", function()
    local arm = wheel_world()
    arm.fields.ForceMode = 1
    tap("left")
    eq("forced mode: no press", ArmWheel.press, nil)
    eq("forced mode: nothing", #world.sets + #world.vanilla_sets, 0)
    arm.fields.ForceMode = -1
    world.another_item = true
    open_wheel("left")
    release("left")
    eq("another item on the keys: nothing", #world.sets + #world.vanilla_sets, 0)
    eq("nothing drawn", #world.drawn, 0)
end)

test("the light sector flips the arm's lights in single player", function()
    local arm = wheel_world({ lights = true })
    open_wheel("left")
    eq("light sector last", drawn_texts(), MEDIC_LABELS .. "|Light: off")
    aim(4, 5)
    release("left")
    eq("both lights on", tostring(arm.lights[1].IsOn) .. tostring(arm.lights[2].IsOn), "truetrue")
    eq("no mode change", #world.sets, 0)
    open_wheel("left")
    eq("shows on", drawn_texts(), MEDIC_LABELS .. "|Light: on")
    aim(4, 5)
    release("left")
    eq("both off", tostring(arm.lights[1].IsOn) .. tostring(arm.lights[2].IsOn), "falsefalse")
    -- No light sector for an arm without lights.
    wheel_world()
    open_wheel("left")
    eq("no lights, no sector", drawn_texts(), MEDIC_LABELS)
end)

test("a multiplayer client: no light sector; the request goes through the arm's event", function()
    local arm = wheel_world({ lights = true, multiplayer = true })
    open_wheel("left")
    eq("no light sector", drawn_texts(), MEDIC_LABELS)
    aim(3, 4)
    release("left")
    eq("requestedMode", arm.component.requestedMode, 3)
    eq("one event", #world.events, 1)
    local event = world.events[1] or {}
    check("on the arm", event.entity == arm)
    check("component state data for the SwappableProsthetic", (event.data or {}).component == arm.component)
    eq("no extra data", (event.data or {}).extra, nil)
    eq("CurrentMode not used", #world.sets, 0)
    eq("Mode waits for the server", arm.component.Mode, 0)
    eq("type registered for the data", world.registered[#world.registered], "Barotrauma.Item+ComponentStateEventData")
    tap("left")
    eq("a tap asks the server too", arm.component.requestedMode, 1)
    eq("two events", #world.events, 2)
    eq("lights untouched", arm.lights[1].IsOn, false)
end)

test("a throwing event call turns the wheel off once; vanilla cycles again", function()
    local arm = wheel_world({ multiplayer = true })
    world.event_error = "no such overload"
    tap("left")
    eq("off line", logs_matching("[ArmWheel] tool wheel off: "), 1)
    check("with the error", logs_matching("no such overload") == 1)
    eq("off", ArmWheel.active, false)
    tap("left")
    eq("vanilla cycles", world.vanilla_events, 1)
    open_wheel("left")
    release("left")
    eq("no wheel", #world.drawn, 0)
    eq("vanilla again", world.vanilla_events, 2)
    eq("still one off line", logs_matching("tool wheel off"), 1)
    eq("request_mode refuses when off", ArmWheel.request_mode(arm, 1), false)
end)

test("an engine error during a press turns the wheel off and gives the key back", function()
    wheel_world()
    press("left")
    world.player.IsKeyDown = function() error("Cannot access field") end
    frame()
    eq("off line", logs_matching("[ArmWheel] tool wheel off: "), 1)
    eq("press dropped", ArmWheel.press, nil)
    world.player.IsKeyDown = function(input) return world.down[input] == true end
    tap("left")
    eq("vanilla cycles", #world.vanilla_sets, 1)
    eq("the wheel set nothing", #world.sets, 0)
end)

test("a throwing icon draw turns off icons only", function()
    wheel_world()
    world.icon_error = "ISpriteBatch"
    open_wheel("left")
    frame()
    eq("icons off line", logs_matching("[ArmWheel] tool icons off: "), 1)
    eq("labels still drawn", drawn_texts(), MEDIC_LABELS .. "|" .. MEDIC_LABELS)
    eq("wheel still on", ArmWheel.active, true)
    aim(1, 4)
    release("left")
    eq("picks", modes_set(), "1")
end)

test("request_mode: the safety checks", function()
    local arm = wheel_world()
    eq("in range", ArmWheel.request_mode(arm, 2), true)
    eq("applied", arm.component.Mode, 2)
    eq("the current mode", ArmWheel.request_mode(arm, 2), false)
    eq("0 is the hand", ArmWheel.request_mode(arm, 0), true)
    for _, bad in ipairs({ 4, -1, 1.5, "1" }) do
        eq("out of range " .. tostring(bad), ArmWheel.request_mode(arm, bad), false)
    end
    eq("nil arm", ArmWheel.request_mode(nil, 1), false)
    eq("two requests made", #world.sets, 2)
    world.player.slots = {}
    eq("carried, not worn", ArmWheel.request_mode(arm, 1), false)
    local other = new_character(8, "crew")
    wear(other, arm, "right")
    eq("another character's arm", ArmWheel.request_mode(arm, 1), false)
    wear(world.player, arm, "right")
    arm.fields.linkedItems = nil
    eq("tools not known yet", ArmWheel.request_mode(arm, 1), false)
    eq("still two", #world.sets, 2)
end)

test("version guard: same version does nothing, higher replaces, lower is ignored", function()
    wheel_world()
    local first = ArmWheel
    local patch = world.patches["ArmWheel.updateLocalControls"].fn
    local registered = #world.registered
    load_wheel()
    check("same version: same table", ArmWheel == first)
    check("same version: same patch", world.patches["ArmWheel.updateLocalControls"].fn == patch)
    eq("same version: nothing registered", #world.registered, registered)
    eq("same version: no second on line", logs_matching("tool wheel on"), 0)
    load_wheel(2)
    check("higher: a new table", ArmWheel ~= first)
    eq("higher: its version", ArmWheel.VERSION, 2)
    check("higher: replaced the patch", world.patches["ArmWheel.updateLocalControls"].fn ~= patch)
    eq("higher: on line", logs_matching("[ArmWheel] tool wheel on (v2): "), 1)
    local second = ArmWheel
    load_wheel()
    check("lower: ignored", ArmWheel == second)
    eq("lower: still 2", ArmWheel.VERSION, 2)
    tap("left")
    eq("the newer copy works", modes_set(), "1")
end)

test("a dedicated server registers nothing for the wheel", function()
    reset_world({ client = false })
    load_mod()
    eq("init does not load it", ArmWheel, nil)
    load_wheel()
    eq("loaded directly: no patches", next(world.patches), nil)
    eq("no hooks", hook_count("think"), 0)
    eq("no types", #world.registered, 0)
    eq("inactive", ArmWheel.active, false)
    eq("request refused", ArmWheel.request_mode(new_item("x", false), 1), false)
end)

test("a throwing patch registration turns the wheel off and leaves vanilla cycling", function()
    reset_world({ patch_error = "method not found" })
    load_mod()
    eq("off line", logs_matching("[ArmWheel] tool wheel off: method not found"), 1)
    eq("no on line", logs_matching("tool wheel on"), 0)
    eq("inactive", ArmWheel.active, false)
    eq("the saw is unaffected", MedicArm.Saw.enabled, true)
    CharacterHealth.OpenHealthWindow = nil
    local arm = new_arm("medicarmprosthetic", MEDIC_TOOLS)
    wear(world.player, arm, "left")
    tap("left")
    eq("vanilla cycles", #world.vanilla_sets, 1)
    eq("on key-down, as vanilla", arm.component.Mode, 1)
end)

test("multiplayer: the event data is built at load, so a failure takes no key", function()
    wheel_world({ multiplayer = true })
    eq("built once at load", world.event_data_built, 1)
    wheel_world()
    eq("single player: not registered", world.event_data_built, nil)
    for _, name in ipairs(world.registered) do
        check("single player: no event data type", name ~= "Barotrauma.Item+ComponentStateEventData")
    end
    reset_world({ multiplayer = true, event_data_error = "no constructor" })
    load_mod()
    eq("off at load", logs_matching("[ArmWheel] tool wheel off: no constructor"), 1)
    CharacterHealth.OpenHealthWindow = nil
    local arm = new_arm("medicarmprosthetic", MEDIC_TOOLS)
    wear(world.player, arm, "left")
    eq("inactive", ArmWheel.active, false)
    tap("left")
    eq("the first tap cycles as vanilla", world.vanilla_events, 1)
    eq("no wheel request", #world.events, 0)
    check("arm", arm ~= nil)
end)

test("a tap uses the press's own component", function()
    local arm = wheel_world()
    press("left")
    arm.Components = "a list that did not reach Lua as a table"
    release("left")
    eq("still cycles", modes_set(), "1")
    open_wheel("left")
    aim(2, 4)
    release("left")
    eq("a pick too", modes_set(), "1,2")
end)

test("a second arm's key while a press is pending goes to vanilla", function()
    local left = wheel_world()
    local right = new_arm("utilityarmprosthetic", { "Welder", "Cutter" })
    wear(world.player, right, "right")
    press("left")
    tap("right")
    eq("right arm cycled by vanilla", right.component.Mode, 1)
    eq("on the right arm", (world.vanilla_sets[1] or {}).arm, right)
    eq("the wheel did not take it", prevented_for(world.player), 1)
    release("left")
    eq("the pending left tap still lands", modes_set(), "1")
    eq("left arm", left.component.Mode, 1)
end)

test("a tap checks vanilla's gates again on release", function()
    wheel_world()
    press("left")
    world.another_item = true -- e.g. a sprayer aimed meanwhile
    release("left")
    eq("no request", #world.sets, 0)
end)

test("request_mode: forced mode, incapacitated or locked hands are refused", function()
    local arm = wheel_world()
    arm.fields.ForceMode = 2
    eq("forced mode", ArmWheel.request_mode(arm, 1), false)
    arm.fields.ForceMode = -1
    world.player.IsIncapacitated = true
    eq("incapacitated", ArmWheel.request_mode(arm, 1), false)
    world.player.IsIncapacitated = false
    world.player.LockHands = true
    eq("hands locked", ArmWheel.request_mode(arm, 1), false)
    world.player.LockHands = false
    eq("nothing requested", #world.sets, 0)
    eq("then allowed", ArmWheel.request_mode(arm, 1, arm.component), true)
end)

test("request_mode: false when inactive; an error turns the wheel off", function()
    local arm = wheel_world()
    ArmWheel.fail("test")
    world.logs = {}
    eq("inactive", ArmWheel.request_mode(arm, 1), false)
    eq("nothing requested", #world.sets, 0)
    arm = wheel_world()
    world.player.Inventory = { IsInLimbSlot = function() error("Cannot access field", 0) end }
    eq("error: false", ArmWheel.request_mode(arm, 1), false)
    eq("error: off", ArmWheel.active, false)
    eq("error: one off line", logs_matching("[ArmWheel] tool wheel off: Cannot access field"), 1)
end)

test("an error in the patch or the draw turns the wheel off once", function()
    wheel_world()
    local thrown = false
    local key_hit = world.player.IsKeyHit
    world.player.IsKeyHit = function(input)
        if not thrown then
            thrown = true
            error("patch boom", 0)
        end
        return key_hit(input)
    end
    press("left")
    hold(0.3)
    release("left")
    eq("patch: one off line", logs_matching("[ArmWheel] tool wheel off: patch boom"), 1)
    eq("patch: off", ArmWheel.active, false)
    wheel_world()
    GUI.GUI.DrawString = function() error("draw boom", 0) end
    open_wheel("left")
    hold(0.3)
    eq("draw: one off line", logs_matching("[ArmWheel] tool wheel off: draw boom"), 1)
    eq("draw: off", ArmWheel.active, false)
    release("left")
    eq("draw: nothing picked", #world.sets, 0)
end)

test("the shared wheel file names no Medic Arm id", function()
    local file = assert(io.open(WHEEL_PATH, "rb"))
    local source = file:read("*a"):lower()
    file:close()
    eq("no medicarm", source:find("medicarm", 1, true), nil)
    eq("no medic arm", source:find("medic arm", 1, true), nil)
end)

test("the saw still works with the wheel loaded, and the wheel not then", function()
    load_mod()
    local arm = new_arm("medicarmprosthetic", MEDIC_TOOLS)
    wear(world.player, arm, "left")
    double_click()
    eq("saw applied", #world.applied, 1)
    tap("left")
    eq("health window open: vanilla cycles, the wheel does not", #world.vanilla_sets, 1)
    eq("no wheel request", #world.sets, 0)
end)

print = real_print
real_print(string.format("%d passed, %d failed", passed, failed))
if failed > 0 then os.exit(1) end
