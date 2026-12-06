-- Medic Arm: the arm, its tools and their texts are XML. This script adds one client-side feature:
-- surgery with the arm's bone saw from the health window (Lua/saw.lua). Without LuaCs the rest of the
-- mod works and surgery needs a normal bone saw.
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
