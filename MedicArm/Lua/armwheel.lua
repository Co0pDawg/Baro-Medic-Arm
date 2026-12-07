-- ArmWheel: a tool wheel for prosthetic arms with several modes. It serves every item with a
-- SwappableProsthetic component worn in a hand-prosthetic slot of the local player's character, with
-- no item ids and no fixed mode counts: the modes are the bare hand (0) plus one per tool in the
-- arm's own tool list. A tap of the arm's mode key cycles as vanilla does (on release); holding the
-- key opens a wheel around the cursor, and releasing it picks the highlighted mode (nothing when the
-- cursor is back in the centre). Client-side only.
--
-- This file is shared: each mod that wants the wheel ships an unchanged copy and runs it on clients
-- with dofile. Contract for those mods (kept by newer copies):
--   ArmWheel.VERSION   number. The newest copy wins: a copy whose VERSION is not higher than the
--                      installed one does nothing; a higher one replaces it (the hook and patch
--                      identifiers are fixed, and LuaCs replaces a hook or patch of the same
--                      identifier, LuaPatcherService.cs:683-722).
--   ArmWheel.active    true while this copy's hooks are installed and the wheel has not turned
--                      itself off; false on a dedicated server and after a failure.
--   ArmWheel.request_mode(arm_item, mode[, component]) -> boolean
--                      asks for mode `mode` (0 = bare hand, N = the arm's N-th tool) on an arm the
--                      local controlled character wears in a hand-prosthetic slot. Single player:
--                      sets it directly; multiplayer (a joined client and the host, whose game is a
--                      client of its own server, MainMenuScreen.cs:1162-1165): asks the server
--                      through the arm's own client event. `component`, when given, is the arm's
--                      SwappableProsthetic (else it is looked up in the arm's components). True when
--                      the request was made; false when the wheel is not active, the arm is not worn
--                      that way, the arm's mode is forced (ForceMode), the wearer is incapacitated or
--                      has locked hands (vanilla's own gates, SwappableProsthetic.cs:91-92), its tools
--                      are not known yet, or the mode is not a whole number in 0..tools or is the
--                      current one. Pause, menus, text boxes and the health window are the wheel's
--                      own concern, not checked here.
--   Text keys (optional, in any mod's texts): armwheel.<arm identifier>.mode<N> labels mode N of that
--   arm (N = 0 for the bare hand); armwheel.hand labels every arm's bare hand. Without them a sector
--   shows the tool's name, and "Hand".
--
-- Engine facts it relies on (Barotrauma 1.15.34.1 source):
--   * The arm cycles on the key-down edge of InputType.PreviousFireMode (left-hand arm) or
--     NextFireMode (right-hand arm) in SwappableProsthetic.UpdateLocalControls(Character, InvSlotType)
--     (client SwappableProsthetic.cs:88-135), after its gates: the wearer is the controlled
--     character, not incapacitated, hands not locked, ForceMode -1, tools known (:90-93), and no other
--     item taking the fire-mode keys (:78-86, :97-98). Next mode = (Mode + 1) mod (tools + 1).
--   * A Before-patch skips that method only on the frame this arm's key is hit and vanilla would
--     cycle; on every other frame vanilla runs. Skipping one frame only delays its tooltip refresh
--     (:105-122) by a frame, since the flag stays set.
--   * Single player: the public CurrentMode setter calls SetMode (shared SwappableProsthetic.cs:37-47),
--     as vanilla does (:133). Multiplayer: vanilla sets the private requestedMode and raises the
--     component's client event (:126-130, written by ClientEventWrite :153-162). Item.CreateClientEvent
--     is generic, so this calls Networking.CreateEntityEvent(item, Item.ComponentStateEventData(
--     component, nil)) (LuaCs NetworkingService.cs:378-381, GameClient.cs:2867-2879; the data is what
--     CreateClientEvent builds, client Item.cs:2367-2386, and Item.ClientEventWrite reads, :2205-2215).
--   * Character.IsKeyHit / IsKeyDown read the player's own bindings (Character.cs:1955, 1997); menus
--     and text boxes reset them, which looks like a release, so "when not to act" is checked first.
--   * The wheel is drawn from an After-patch on GUI.Draw(Camera, SpriteBatch) (GUI.cs:279).
-- Every registration and engine call is wrapped: an error logs "[ArmWheel] tool wheel off: <error>"
-- once and the wheel stops acting for the session, so vanilla cycling is back.

local VERSION = 1

if type(ArmWheel) == "table" and type(ArmWheel.VERSION) == "number" and ArmWheel.VERSION >= VERSION then
    return
end

local AW = { VERSION = VERSION, active = false }
ArmWheel = AW

AW.HOLD_TIME = 0.25 -- seconds; a shorter press is a tap
AW.RADIUS = 110 -- pixels from the wheel's centre to a sector's label
AW.DEAD_ZONE = 30 -- pixels; a release inside it picks nothing
AW.CHAR_WIDTH = 7 -- estimated pixels per label character, to centre labels without measuring
AW.ICON_SIZE = 36 -- pixels
AW.HAND_LABEL = "Hand"
AW.HOOK = "ArmWheel.think"
AW.PATCH_CONTROLS = "ArmWheel.updateLocalControls"
AW.PATCH_DRAW = "ArmWheel.guiDraw"
AW.SWAPPABLE = "Barotrauma.SwappableProsthetic"
AW.EVENT_DATA = "Barotrauma.Item+ComponentStateEventData"
AW.DIALOGS = "Barotrauma.ConversationAction"
-- Each hand-prosthetic slot and the mode key vanilla gives it (SwappableProsthetic.cs:14-16).
AW.SIDES = {
    { slot = "LeftHandProsthetic", input = "PreviousFireMode" },
    { slot = "RightHandProsthetic", input = "NextFireMode" },
}

local atan2 = math.atan2 or math.atan -- Lua 5.2 / MoonSharp have atan2; 5.3+ take two arguments in atan

function AW.log(message)
    print("[ArmWheel] " .. message)
end

-- Turns the wheel off for the session, logging the reason once.
function AW.fail(err)
    AW.press = nil
    AW.active = false
    if AW.failed then return end
    AW.failed = true
    AW.log("tool wheel off: " .. tostring(err))
end

local function to_array(list)
    local out = {}
    if type(list) ~= "table" then return out end
    for i = 1, #list do out[i] = list[i] end
    return out
end

local function components_named(item, name)
    local out = {}
    for _, component in ipairs(to_array(item.Components)) do
        if tostring(component.Name) == name then out[#out + 1] = component end
    end
    return out
end

-- The item's SwappableProsthetic component, or nil. Looked up by Name: it lives in the Barotrauma
-- namespace, which GetComponentString does not search.
function AW.swappable_of(item)
    return components_named(item, "SwappableProsthetic")[1]
end

-- The arm's tools in mode order (linkedItems, SwappableProsthetic.cs:26; nil until known).
function AW.tools(component)
    return to_array(component.linkedItems)
end

-- The AW.SIDES entry of the hand-prosthetic slot `character` wears `item` in, or nil.
function AW.worn_side(item, character)
    local inventory = character.Inventory
    if inventory == nil then return nil end
    for _, side in ipairs(AW.SIDES) do
        if inventory.IsInLimbSlot(item, InvSlotType[side.slot]) == true then return side end
    end
    return nil
end

function AW.is_mp_client()
    return Game.IsMultiplayer == true
end

-- False when the wheel must leave the keys to vanilla: the game paused; anything for which the game
-- itself resets the character's keys (client Character.cs:297-309: Character.DisableControls, an
-- input-blocking menu, GUI.cs:228-236: the pause and settings menus, the console, the tab menu, the
-- social overlay, a paused game mode, the campaign interface or slideshow; or an event dialog,
-- ConversationAction.IsDialogOpen); a text box focused; the health window open; or the character
-- dead, unconscious or paralysed (IsIncapacitated, Character.cs:1131), stunned or with locked hands.
-- A reset key reads as released, so a press is checked here before its release counts.
function AW.can_act(character)
    if character == nil then return false end
    if Game.Paused == true or GUI.GUI.PauseMenuOpen == true or GUI.GUI.SettingsMenuOpen == true then
        return false
    end
    if GUI.GUI.InputBlockingMenuOpen == true or Character.DisableControls == true then return false end
    if AW.dialogs.IsDialogOpen == true then return false end
    local dispatcher = GUI.GUI.KeyboardDispatcher
    if dispatcher ~= nil and dispatcher.Subscriber ~= nil then return false end
    if CharacterHealth.OpenHealthWindow ~= nil then return false end
    if character.IsDead == true or character.IsIncapacitated == true or character.LockHands == true then
        return false
    end
    if (tonumber(character.Stun) or 0) > 0 then return false end
    return true
end

-- Vanilla's own gates on this arm, beyond the character's (client SwappableProsthetic.cs:92-98).
function AW.vanilla_gates(component)
    if (tonumber(component.ForceMode) or -1) > -1 then return false end
    if #AW.tools(component) == 0 then return false end
    if component.IsAnotherItemTakingFireModeInput() == true then return false end
    return true
end

-- Registers Item.ComponentStateEventData and builds one, so a failure shows before any key is taken.
local function prepare_event_data()
    if AW.event_data ~= nil then return end
    LuaUserData.RegisterType(AW.EVENT_DATA)
    local event_data = LuaUserData.CreateStatic(AW.EVENT_DATA, true)
    event_data(nil, nil)
    AW.event_data = event_data
end

local function raise_mode_event(arm, component, mode)
    prepare_event_data() -- normally done by install; here if the game turned multiplayer since
    component.requestedMode = mode
    Networking.CreateEntityEvent(arm, AW.event_data(component, nil))
end

local function try_request(arm, mode, component)
    local controlled = Character.Controlled
    if arm == nil or controlled == nil or AW.worn_side(arm, controlled) == nil then return false end
    if controlled.IsIncapacitated == true or controlled.LockHands == true then return false end
    component = component or AW.swappable_of(arm)
    if component == nil then return false end
    if (tonumber(component.ForceMode) or -1) > -1 then return false end
    local count = #AW.tools(component)
    if count == 0 or type(mode) ~= "number" or mode % 1 ~= 0 or mode < 0 or mode > count then return false end
    if mode == component.Mode then return false end
    if AW.is_mp_client() then
        raise_mode_event(arm, component, mode)
    else
        component.CurrentMode = mode
    end
    return true
end

-- Public: see the contract at the top. Errors turn the wheel off and return false.
function AW.request_mode(arm, mode, component)
    if AW.active ~= true then return false end
    local ok, result = pcall(try_request, arm, mode, component)
    if not ok then
        AW.fail(result)
        return false
    end
    return result
end

-- Before-patch body: takes this arm's key on the frame it is hit, when vanilla would cycle.
function AW.take_key(component, ptable)
    if AW.press ~= nil then return end
    local wearer = ptable["wearer"]
    local controlled = Character.Controlled
    if wearer == nil or controlled == nil or wearer.ID ~= controlled.ID then return end
    local side = AW.worn_side(component.Item, wearer)
    if side == nil or wearer.IsKeyHit(InputType[side.input]) ~= true then return end
    if not AW.can_act(wearer) or not AW.vanilla_gates(component) then return end
    -- Skip vanilla's cycle on this one frame: the press becomes a tap or a wheel in AW.update.
    ptable.PreventExecution = true
    AW.press = {
        arm = component.Item,
        component = component,
        side = side,
        input = InputType[side.input],
        held = 0,
        open = false,
    }
end

-- Before-patch on SwappableProsthetic.UpdateLocalControls(Character, InvSlotType). Returns nothing.
function AW.on_update_controls(instance, ptable)
    if AW.active ~= true then return end
    local ok, err = pcall(AW.take_key, instance, ptable)
    if not ok then AW.fail(err) end
end

-- The text of a key the loaded texts have, else nil. ContainsTag first, so a missing key is never
-- shown raw or logged (TextManager.cs:217-225, 341-381).
local function text(key)
    if TextManager.ContainsTag(key) ~= true then return nil end
    return tostring(TextManager.Get(key).Value)
end

-- An item's inventory icon (else its sprite) with the scale that fits it in AW.ICON_SIZE, or nil.
local function icon_of(item)
    local ok, icon, scale = pcall(function()
        local prefab = item.Prefab
        local sprite = prefab.InventoryIcon or prefab.Sprite
        if sprite == nil then return nil end
        local rect = sprite.SourceRect
        local size = math.max(rect.Width, rect.Height)
        if size <= 0 then return nil end
        return sprite, AW.ICON_SIZE / size
    end)
    if not ok then return nil end
    return icon, scale
end

-- The wheel's sector (1-based) at offset (dx, dy) from its centre, with n sectors, sector 1 at the
-- top and the rest clockwise; nil inside the dead zone. Screen y grows downwards.
function AW.sector_at(dx, dy, n)
    if dx * dx + dy * dy < AW.DEAD_ZONE * AW.DEAD_ZONE then return nil end
    local step = 2 * math.pi / n
    local angle = atan2(dx, -dy)
    if angle < 0 then angle = angle + 2 * math.pi end
    return math.floor((angle + step / 2) / step) % n + 1
end

-- Builds the wheel's sectors when it opens: bare hand, each tool in mode order, and the light
-- switch when the arm has lights and the game is not multiplayer (there the tick box switches it).
function AW.open(press)
    local arm, component = press.arm, press.component
    local id = tostring(arm.Prefab.Identifier)
    local hand_icon, hand_scale = icon_of(arm)
    local entries = {
        {
            mode = 0,
            label = text(string.format("armwheel.%s.mode%d", id, 0)) or text("armwheel.hand") or AW.HAND_LABEL,
            icon = hand_icon,
            icon_scale = hand_scale,
        },
    }
    for n, tool in ipairs(AW.tools(component)) do
        local icon, scale = icon_of(tool)
        entries[#entries + 1] = {
            mode = n,
            label = text(string.format("armwheel.%s.mode%d", id, n)) or tostring(tool.Name),
            icon = icon,
            icon_scale = scale,
        }
    end
    local lights = components_named(arm, "LightComponent")
    if #lights > 0 and not AW.is_mp_client() then
        entries[#entries + 1] = { light = true, label = lights[1].IsOn == true and "Light: on" or "Light: off" }
    end
    local mouse = PlayerInput.MousePosition
    press.x, press.y = mouse.X, mouse.Y
    press.current = component.Mode
    press.entries = entries
    local n = #entries
    for i, entry in ipairs(entries) do
        local angle = (i - 1) * 2 * math.pi / n
        local x, y = press.x + AW.RADIUS * math.sin(angle), press.y - AW.RADIUS * math.cos(angle)
        entry.label_pos = Vector2(x - #entry.label * AW.CHAR_WIDTH / 2, y)
        if entry.icon ~= nil then
            entry.icon_pos = Vector2(x, y - AW.ICON_SIZE / 2 - 4)
            entry.icon_origin = entry.icon.Origin
        end
        local edge = angle + math.pi / n
        entry.line_from = Vector2(press.x + AW.DEAD_ZONE * math.sin(edge), press.y - AW.DEAD_ZONE * math.cos(edge))
        entry.line_to = Vector2(press.x + (AW.RADIUS + 40) * math.sin(edge),
            press.y - (AW.RADIUS + 40) * math.cos(edge))
    end
    press.open = true
end

local function flip_lights(arm)
    local lights = components_named(arm, "LightComponent")
    if #lights == 0 then return end
    local on = lights[1].IsOn ~= true
    for _, light in ipairs(lights) do light.IsOn = on end
end

local function release(press)
    if press.open then
        local entry = press.highlighted and press.entries[press.highlighted]
        if entry == nil then return end
        if entry.light then
            if not AW.is_mp_client() then flip_lights(press.arm) end
        else
            AW.request_mode(press.arm, entry.mode, press.component)
        end
        return
    end
    -- A tap: vanilla's next mode, with vanilla's gates checked again now.
    if not AW.vanilla_gates(press.component) then return end
    local count = #AW.tools(press.component)
    AW.request_mode(press.arm, (press.component.Mode + 1) % (count + 1), press.component)
end

-- One think step with a press in progress.
function AW.step(delta)
    local press = AW.press
    local controlled = Character.Controlled
    if not AW.can_act(controlled) or AW.worn_side(press.arm, controlled) ~= press.side then
        AW.press = nil -- cancelled: changes nothing
        return
    end
    local held = controlled.IsKeyDown(press.input) == true
    if held then
        press.held = press.held + delta
        if not press.open and press.held >= AW.HOLD_TIME then AW.open(press) end
    end
    if press.open then
        local mouse = PlayerInput.MousePosition
        press.highlighted = AW.sector_at(mouse.X - press.x, mouse.Y - press.y, #press.entries)
    end
    if held then return end
    AW.press = nil
    release(press)
end

-- think: follows the press. Does nothing (and reads nothing) without one.
function AW.update(delta)
    if AW.active ~= true or AW.press == nil then return end
    local ok, err = pcall(AW.step, tonumber(delta) or 1 / 60)
    if not ok then AW.fail(err) end
end

local function color(r, g, b, a)
    return Color(r, g, b, a)
end

function AW.draw(press, sprite_batch)
    local gui = GUI.GUI
    if AW.colors == nil then
        AW.colors = {
            line = color(200, 200, 200, 160),
            text = color(230, 230, 230, 255),
            current = color(140, 230, 140, 255),
            back = color(0, 0, 0, 170),
            highlight = color(70, 110, 160, 230),
            icon = color(255, 255, 255, 255),
        }
    end
    local colors = AW.colors
    for i, entry in ipairs(press.entries) do
        gui.DrawLine(sprite_batch, entry.line_from, entry.line_to, colors.line, 0, 2)
        local text_color = entry.mode ~= nil and entry.mode == press.current and colors.current or colors.text
        local back = i == press.highlighted and colors.highlight or colors.back
        gui.DrawString(sprite_batch, entry.label_pos, entry.label, text_color, back, 4, nil, AW.upper_case.Inherit)
    end
    if AW.icons_off then return end
    local ok, err = pcall(function()
        for _, entry in ipairs(press.entries) do
            if entry.icon ~= nil then
                entry.icon.Draw(sprite_batch, entry.icon_pos, colors.icon, entry.icon_origin, 0, entry.icon_scale,
                    SpriteEffects.None, nil)
            end
        end
    end)
    if not ok then
        AW.icons_off = true -- the wheel keeps its labels
        AW.log("tool icons off: " .. tostring(err))
    end
end

-- After-patch on GUI.Draw(Camera, SpriteBatch): draws the wheel while it is open. Returns nothing.
function AW.on_draw(_, ptable)
    if AW.active ~= true then return end
    local press = AW.press
    if press == nil or not press.open then return end
    local ok, err = pcall(AW.draw, press, ptable["spriteBatch"])
    if not ok then AW.fail(err) end
end

-- Registers the types, patches and think hook on a client (single player or multiplayer: CLIENT is
-- true in both); a dedicated server registers nothing.
function AW.install()
    AW.active, AW.failed, AW.press, AW.event_data = false, false, nil, nil
    if CLIENT ~= true then
        AW.log("the tool wheel is client-side; nothing to do on a dedicated server")
        return
    end
    local ok, err = pcall(function()
        local descriptor = LuaUserData.RegisterType(AW.SWAPPABLE)
        LuaUserData.MakeFieldAccessible(descriptor, "linkedItems")
        LuaUserData.MakeFieldAccessible(descriptor, "requestedMode")
        LuaUserData.MakeMethodAccessible(descriptor, "IsAnotherItemTakingFireModeInput")
        AW.upper_case = LuaUserData.CreateEnumTable("Barotrauma.ForceUpperCase")
        LuaUserData.RegisterType(AW.DIALOGS)
        AW.dialogs = LuaUserData.CreateStatic(AW.DIALOGS)
        if AW.is_mp_client() then prepare_event_data() end
        local hook_type = Hook.HookMethodType
        Hook.Patch(AW.PATCH_CONTROLS, AW.SWAPPABLE, "UpdateLocalControls",
            { "Barotrauma.Character", "Barotrauma.InvSlotType" }, AW.on_update_controls, hook_type.Before)
        Hook.Patch(AW.PATCH_DRAW, "Barotrauma.GUI", "Draw",
            { "Barotrauma.Camera", "Microsoft.Xna.Framework.Graphics.SpriteBatch" }, AW.on_draw, hook_type.After)
        Hook.Add("think", AW.HOOK, AW.update)
    end)
    if not ok then
        AW.fail(err)
        return
    end
    AW.active = true
    AW.log("tool wheel on (v" .. AW.VERSION .. "): tap a prosthetic arm's mode key to cycle, hold it for a wheel")
end

AW.install()
