-- Medic Arm: the arm, its tools, its light and their texts are XML. This script adds two client-side
-- features: surgery with the arm's bone saw from the health window (Lua/saw.lua), and the tool wheel
-- (Lua/armwheel.lua, shared with other arm mods: hold an arm's mode key to pick a mode). Without
-- LuaCs the rest of the mod works, surgery needs a normal bone saw and the mode keys cycle as usual.
--
-- Lua/Autorun (STANDARDS.md): runs only while the mod is enabled. CLIENT is true in single player
-- and on a multiplayer client, false on a dedicated server, which registers nothing.

MedicArm = {}
MedicArm.Path = ...
MedicArm.VERSION = "0.1.0"

function MedicArm.Log(message)
    print("[MedicArm] " .. message)
end

-- saw.lua only defines functions; nothing calls the game while it loads.
dofile(MedicArm.Path .. "/Lua/saw.lua")

MedicArm.Saw.install(CLIENT == true)

-- armwheel.lua installs itself (or steps aside for a copy of the same or a newer version from
-- another mod) and wraps every engine call. The saw acts only with the health window open, the
-- wheel never then.
if CLIENT == true then
    dofile(MedicArm.Path .. "/Lua/armwheel.lua")
end
