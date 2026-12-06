-- luacheck config for Medic Arm. Run from the repo root:
--   luacheck MedicArm/Lua tests/run_tests.lua
-- MoonSharp (the LuaCs interpreter) is close to Lua 5.2.
std = "lua52"
max_line_length = 120

-- Engine globals provided by LuaCs, read-only for the mod.
local luacs_globals = {
    "Hook", "CLIENT", "SERVER", "LuaUserData", "Character", "CharacterHealth", "PlayerInput", "Inventory",
    "Game", "GUI",
}

-- MedicArm is the mod's one global table (STANDARDS.md: one global named after the mod).
files["MedicArm/Lua"] = {
    globals = { "MedicArm" },
    read_globals = luacs_globals,
}

-- The test runner defines stubs for the same globals, and swaps print to capture log lines.
files["tests/run_tests.lua"] = {
    globals = {
        "MedicArm", "Hook", "CLIENT", "SERVER", "LuaUserData", "Character", "CharacterHealth", "PlayerInput",
        "Inventory", "Game", "GUI", "print",
    },
}
