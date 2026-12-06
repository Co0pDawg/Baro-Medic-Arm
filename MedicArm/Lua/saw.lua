-- Medic Arm: surgery with the arm's bone saw. Loaded by Lua/Autorun/init.lua; its state is
-- MedicArm.Saw.
--
-- Why it is needed: the arm makes its tool impossible to unhold (SwappableProsthetic.cs:260), and the
-- inventory drops such an item before a drag or a double-click starts (client Inventory.cs:705-708),
-- so the health window never gets the arm's saw. A vanilla double-click on a medical item while the
-- health window is open is a quick use that calls CharacterHealth.OnItemDropped(item, true)
-- (CharacterInventory.cs:598-604, 782-789, 1043-1044).
--
-- What it does: in a client-side think, when the local player double-clicks the arm's saw in their
-- own hand slot while the health window is open, it makes that same call. OnItemDropped then does
-- everything as for a vanilla saw: it picks the selected limb (amputable, not severed, not hidden by
-- a prosthesis; CharacterHealth.cs:1958-1972), shows the vanilla warning when there is none, and
-- calls Item.ApplyTreatment(Character.Controlled, patient, limb) (Item.cs:3806), which applies the
-- saw's own OnTreatment effects, skills and healing cooldown, and on a multiplayer client sends the
-- treatment event that the server checks (server Item.cs:212-237). The saw stays in the hand: the
-- script never moves it, never changes CanBeUnheld and never touches the arm's mode.
--
-- Every engine call and registration is wrapped: a failure logs "arm saw surgery off: <error>" once
-- and turns the feature off for the session. The rest of the mod is XML and does not depend on it.

local MA = MedicArm
local Saw = MA.Saw or {}
MA.Saw = Saw

Saw.TOOL = "medicarm_bonesaw"
Saw.HOOK = "MedicArm.sawThink"
-- Types read here that LuaCs registers by default (DefaultLuaRegistrar.cs:74-83, client :217);
-- registered again in case the installed LuaCs does not. Nothing private is made accessible.
Saw.TYPES = { "Barotrauma.Inventory+SlotReference", "Barotrauma.VisualSlot" }

-- Turns the feature off for the session, logging the reason once.
function Saw.fail(err)
    if Saw.enabled == false then return end
    Saw.enabled = false
    MA.Log("arm saw surgery off: " .. tostring(err))
end

-- The arm's saw under the mouse in the local player's own hand slot, out of the arm; else nil.
-- Inventory.SelectedSlot is the slot under the mouse (Inventory.cs:478-487), set while hovering
-- even when the item cannot be dragged (:697-701).
function Saw.saw_under_mouse(controlled)
    local slot = Inventory.SelectedSlot
    if slot == nil or slot.IsSubSlot == true then return nil end
    local item = slot.Item
    if item == nil or tostring(item.Prefab.Identifier) ~= Saw.TOOL then return nil end
    -- Only the local player's own character, never a bot or another player's character.
    local owner = slot.ParentInventory.Owner
    if owner == nil or owner.ID ~= controlled.ID then return nil end
    -- Out of the arm and in the hand (Item.cs:1312); a stowed saw stays inside the arm.
    if item.IsStuckInHandSlot ~= true then return nil end
    if slot.Slot.MouseOn() ~= true then return nil end
    return item
end

-- The arm's saw when the local player has just double-clicked it in their own hand slot while the
-- health window is open, with that window; else nil. The first tests are the cheap per-frame exit.
-- Nothing while the game is paused or the pause or settings menu is open: think still runs then
-- (CoroutineManager.Update after the pause gate, GameMain.cs:997-999, 1044) while the inventory stops
-- updating, so Inventory.SelectedSlot can be stale, and VisualSlot.MouseOn only tests the mouse
-- position (Inventory.cs:78-83). Game.Paused is GameMain.Instance.Paused (LuaGame.cs:29);
-- GUI.GUI is the game's GUI class (LuaCs LibClient.lua:40-41; GUI.cs:202, 226).
-- PlayerInput.DoubleClicked() only says that this click came within 0.4 s of the previous one: the
-- distance it tests is measured from this click's own press (PlayerInput.cs:514-554), so the first
-- click can be anywhere. So every click while the window is open is noted here (what it landed on:
-- this saw, of this wearer, for this patient, or something else), and a double-click counts only
-- when the click before it was on the same saw for the same patient. A pause, a closed window or a
-- stroke forgets the noted click.
function Saw.double_clicked_saw()
    if Game.Paused == true or GUI.GUI.PauseMenuOpen == true or GUI.GUI.SettingsMenuOpen == true then
        Saw.last_click = nil
        return nil
    end
    local health = CharacterHealth.OpenHealthWindow
    if health == nil then
        Saw.last_click = nil
        return nil
    end
    if PlayerInput.PrimaryMouseButtonClicked() ~= true then return nil end
    local previous = Saw.last_click
    Saw.last_click = false -- this click, until it is known to be on the saw
    local controlled = Character.Controlled
    if controlled == nil then return nil end
    local saw = Saw.saw_under_mouse(controlled)
    if saw == nil then return nil end
    local key = tostring(saw.ID) .. "/" .. tostring(controlled.ID) .. "/" .. tostring(health.Character.ID)
    Saw.last_click = key
    if key ~= previous or PlayerInput.DoubleClicked() ~= true then return nil end
    Saw.last_click = nil
    return saw, health
end

-- think: applies the saw once per double-click.
function Saw.update()
    if Saw.enabled ~= true then return end
    local ok, err = pcall(function()
        local saw, health = Saw.double_clicked_saw()
        if saw ~= nil then health.OnItemDropped(saw, true) end
    end)
    if not ok then Saw.fail(err) end
end

-- Registers the think hook on a client (single player or a multiplayer client: CLIENT is true in
-- both); a dedicated server registers nothing. Hook.Add replaces a hook of the same name, so a Lua
-- reload does not add a second one.
function Saw.install(is_client)
    Saw.enabled = nil
    Saw.last_click = nil
    if not is_client then
        MA.Log("arm saw surgery is client-side; nothing to do on a dedicated server")
        return
    end
    local ok, err = pcall(function()
        for _, name in ipairs(Saw.TYPES) do LuaUserData.RegisterType(name) end
        Hook.Add("think", Saw.HOOK, Saw.update)
    end)
    if not ok then
        Saw.fail(err)
        return
    end
    Saw.enabled = true
    MA.Log("arm saw surgery on (v" .. MA.VERSION
        .. "): double-click the arm's saw in its hand slot with the health window open")
end
