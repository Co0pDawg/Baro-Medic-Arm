# Medic Arm

A Barotrauma mod that adds a **Medic Arm**, an arm prosthetic for the Home & Harbor DLC. It is the medic's version of the DLC's Utility Arm. It looks like the DLC's arm blade with a pale green tint, and it switches between a bare hand, a **bone saw**, a **syringe gun** and a **medicine pouch**.

**Not yet run in game.** Everything here comes from the XML, the Lua tests and reading the game's code. [TESTING.md](TESTING.md) is the in-game check list.

## Requirements

- Barotrauma **1.15.34.1** with the **Home & Harbor** DLC. The mod uses the DLC's arm art and needs the DLC to load.
- Optional: **Lua For Barotrauma (LuaCs)**, Workshop id 2559634234, Lua only ("Enable CSharp" can stay off). It is needed only for [surgery with the arm's saw](#surgery-with-the-arms-saw). Without it everything else works, and surgery needs a normal bone saw.

## Install

Copy the `MedicArm` folder to `<Barotrauma install>\LocalMods\MedicArm`. Then enable **Medic Arm** in **Settings → Mods**, and enable **Lua For Barotrauma** too if you have it.

## Wearing it

Like every prosthesis, the arm goes on only where that forearm and hand are missing: the game refuses a prosthesis on an intact limb. Once the arm has been lost (or amputated with a bone saw), open the health window, tick **Augments and prostheses**, and drag the Medic Arm onto the empty arm slot.

## Modes

You switch modes with the arm's mode keys, as with the DLC arms: the previous and next fire mode keys, one key for each arm.

| Mode | Tool |
|---|---|
| 0 | Bare hand |
| 1 | **Bone saw**: comes out of the wrist and is held like the arm blade's extended blade. You can swing it as a melee tool, like a vanilla bone saw. With LuaCs you can also use it for [surgery](#surgery-with-the-arms-saw); without LuaCs, keep a vanilla bone saw for that. |
| 2 | **Syringe gun**: a small, one-handed regular syringe gun, held in the arm's hand. It needs the same skills as the vanilla one. |
| 3 | **Medicine pouch**: the arm's hand holds a pouch with one slot for medicine. |

The three tools are part of the arm. You can't drop or sell them, and they disappear if they ever end up outside the arm.

## Getting one

- **Buy it** from the Descendants' medical merchant, at a base price of 700 marks (the store adjusts it), with at least 20 reputation with the Descendants. The merchant stocks at least two.
- **Fabricate it** at a Descendant fabricator from 3 titanium-aluminium alloy, 2 plastic and 2 rubber. Anyone can make it, with no research. The recipe's base time is 20 seconds; the game divides it by the fabricator's speed and by a skill factor (`Fabricator.cs:861-889`). At **medical 50** the skill factor is 1, so a Descendant fabricator on a submarine (speed 1.2) takes about 17 seconds and one in an outpost (speed 5.0, `DescendantDevices.xml`) about 4 seconds. More skill makes it faster, up to twice as fast at medical 150. Below 50 it is much slower: about 4 times at medical 49 and 16 times at medical 0 (about 4.5 minutes on a submarine, about 1 minute in an outpost). Fabricator upgrades and talents speed it up further. The DLC's own arms are unlocked by research. Unlocking this arm the same way would mean adding a second unlock to a DLC technology, which might replace the DLC's own unlocks for that technology, and there is no way to check that without running the game.
- Deconstructing the arm gives 2 titanium-aluminium alloy and 1 plastic. Empty the pouch and the syringe gun first: deconstructing or selling the arm leaves their contents loose on the floor.
- The arm never shows up as loot: that is on purpose (the DLC's utility arm can turn up in Descendant medical cabinets; the Medic Arm is bought or made).

## Loading the syringe gun and the pouch

While the gun or the pouch is out, its slot shows next to the arm's hand slot, the same way a held welding tool shows its fuel slot.

- **Syringe gun:** drag syringes into its slot, up to a stack of 4, as with the vanilla gun.
- **Medicine pouch:** drag medicine into its slot: bandages, syringes and anything else the game tags as medical or chemical, as one stack, up to the game's stack size for that item. Tools and weapons don't fit. Medicine stays in the pouch when you switch modes or take the arm off. In the hand the pouch itself has no picture, so the hand slot may look empty. Its own slot still shows the medicine.

## Surgery with the arm's saw

Needs LuaCs (see [Requirements](#requirements)).

1. Put the arm in mode 1, so the saw is out.
2. Open the health window on the patient, which can be yourself or a crew member you selected, and select the limb to remove.
3. **Double-click the saw in your hand slot**, both clicks on the saw. Each double-click applies the saw once to the selected limb, exactly as double-clicking a vanilla bone saw in your inventory would. Repeat until the limb comes off. Anesthesia, skills, bleeding and trauma all work as with a vanilla saw.

The saw stays in the arm's hand the whole time. Dragging the saw onto the limb still does not work: the game won't let you drag a tool held by an arm.

- **Why a script:** an arm's tool is locked in its hand, so the game ignores drags and double-clicks on it. The script watches for a double-click on the arm's saw while the health window is open, and then makes the same call the game makes for a double-clicked medical item.
- **Multiplayer:** only the player doing the surgery needs LuaCs and the mod's Lua. The server needs neither: it receives the same treatment request a vanilla saw sends.
- **Without LuaCs:** double-clicking the arm's saw does nothing. Use a vanilla bone saw for surgery.
- **Console:** at load the console (F3) shows `[MedicArm] arm saw surgery on (v0.1.0): ...`. If something in the game does not behave as the script expects, it shows `[MedicArm] arm saw surgery off: <reason>` once and turns only this feature off.

## Not in this version

- **Automatic hand.** Utility Arm Plus has a Lua feature that puts the tool away when you pick something up. The Medic Arm's only Lua is the saw surgery. With a tool out, switch to the bare hand to pick up two-handed things, as with the DLC's own arms.
- **A worn (damaged) Medic Arm.**
- **The advanced syringe gun.** The arm uses the regular one.

## Compatibility

- The Medic Arm is a new item. It overrides no game or DLC item, text or research file, so it works next to the Utility Arm, the arm blade and other mods.
- You can wear it on either arm, together with another prosthetic arm.

## Development

- `MedicArm/` is the mod package. `Items/medicarm.xml` holds the arm and its three tools, `Texts/English.xml` the names and descriptions, and `Lua/Autorun/init.lua` and `Lua/saw.lua` the saw surgery. The Lua files are not listed in `filelist.xml`; LuaCs runs `Lua/Autorun` by itself.
- Lua tests: `lua tests/run_tests.lua` (Lua 5.2+) runs the real Lua against stub game globals.
- Lint: `luacheck MedicArm/Lua tests/run_tests.lua` (config in `.luacheckrc`).
- XML check: `python tests/check_xml.py` checks the mod against your install. If the game is not in `D:/Steam Library/steamapps/common/Barotrauma`, set `BAROTRAUMA_DIR` or pass `--game-dir`.
- Tests for the checker itself: `python -m unittest discover -s tests -p "test_*.py"`. pytest works too.
- Coding standards: [STANDARDS.md](STANDARDS.md). The Lua targets Lua 5.2 semantics (MoonSharp).
- In-game test script: [TESTING.md](TESTING.md).

## License

MIT, see [LICENSE](LICENSE). The license covers this mod's code and XML. The mod ships no art: it uses the Home & Harbor DLC's arm art and the game's bone saw and syringe gun art from your own install.
