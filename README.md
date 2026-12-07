# Medic Arm

A Barotrauma mod that adds a **Medic Arm**, an arm prosthetic for the Home & Harbor DLC. It is the medic's version of the DLC's Utility Arm. It looks like the DLC's arm blade with a pale green tint, and it switches between a bare hand, a **bone saw**, a **syringe gun** and a **medicine pouch**. The **Advanced Medic Arm**, made from a Medic Arm and an advanced syringe gun, has the advanced syringe gun instead of the regular one. Both arms have a battery-free [light](#arm-light), and with LuaCs a [tool wheel](#tool-wheel) lets you pick a mode directly.

**Tested in game once.** The first build was run in game and showed one fault: the bone saw floated past the end of the arm. This version fixes it. The new saw placement, the Advanced Medic Arm, the arm light and the tool wheel have not been run in game yet. Everything else here comes from the XML, the Lua tests and reading the game's code. [TESTING.md](TESTING.md) is the in-game check list.

## Requirements

- Barotrauma **1.15.34.1** with the **Home & Harbor** DLC. The mod uses the DLC's arm art and needs the DLC to load.
- Optional: **Lua For Barotrauma (LuaCs)**, Workshop id 2559634234, Lua only ("Enable CSharp" can stay off). It is needed only for [surgery with the arm's saw](#surgery-with-the-arms-saw) and the [tool wheel](#tool-wheel). Without it everything else works: surgery needs a normal bone saw, and the mode keys cycle as usual.

## Install

Copy the `MedicArm` folder to `<Barotrauma install>\LocalMods\MedicArm`. Then enable **Medic Arm** in **Settings → Mods**, and enable **Lua For Barotrauma** too if you have it.

## Wearing it

Like every prosthesis, the arm goes on only where that forearm and hand are missing: the game refuses a prosthesis on an intact limb. Once the arm has been lost (or amputated with a bone saw), open the health window, tick **Augments and prostheses**, and drag the Medic Arm onto the empty arm slot.

## Modes

You switch modes with the arm's mode keys, as with the DLC arms: the previous and next fire mode keys, one key for each arm. With LuaCs you can also hold the key to pick a mode from the [tool wheel](#tool-wheel).

| Mode | Tool |
|---|---|
| 0 | Bare hand |
| 1 | **Bone saw**: comes out of the wrist and is held like the arm blade's extended blade. Its handle sits back inside the forearm, with no gap at the wrist. On the right arm the forearm covers the handle; on the left arm the game draws a held item in front of the arm, so the handle shows over the forearm. You can swing it as a melee tool, like a vanilla bone saw. With LuaCs you can also use it for [surgery](#surgery-with-the-arms-saw); without LuaCs, keep a vanilla bone saw for that. |
| 2 | **Syringe gun**: a small, one-handed regular syringe gun, held in the arm's hand. It needs the same skills as the vanilla one. |
| 3 | **Medicine pouch**: the arm's hand holds a pouch with one slot for medicine. |

The three tools are part of the arm. You can't drop or sell them, and they disappear if they ever end up outside the arm.

## Arm light

Both arms have a light in the forearm that needs no battery.

- **Switch it** with the **Light** tick box, a small panel at the left of the screen while you wear the arm (the same kind of panel a held sonar beacon shows). It starts off.
- **Weaker than a flashlight**: the same cone of light as the vanilla flashlight, at 60% of its range (480 against 800), because it needs no battery and leaves your hand free. The diving suit's helmet light has a range of 200.

| Light | Range | Power |
|---|---|---|
| Flashlight (held) | 800 | battery |
| **Medic Arm light** | 480 | none |
| Diving suit helmet light | 200 | none (the suit powers it) |

- **It keeps its setting** when you switch modes, take the arm off and put it back on, and across a save. It is dark while the arm is not worn. **Dropping the arm on the floor switches it off**, so a dropped arm doesn't shine; switch it on again after you put the arm back on.
- **Multiplayer**: the tick box is the game's own, so it needs no Lua, and everyone should see the light by the game's own tick-box sync (read from the game's code; not yet tried in game).
- Wearing two Medic Arms shows two panels in the same place.

## Tool wheel

Needs LuaCs on your own game (see [Requirements](#requirements)). It works for every arm prosthetic with several modes, not just the Medic Arm: the DLC's utility arm and arm blade, and other mods' arms.

- **Tap** the arm's mode key: the arm switches to the next mode, as without the wheel, but when you let go of the key instead of when you press it.
- **Hold** the key for about a quarter of a second: a wheel opens around the mouse cursor with the bare hand at the top and the arm's tools clockwise, each with its icon and name. The current mode is shown in green. Move the cursor towards a tool and let go of the key to switch straight to it. Let go with the cursor back in the middle to change nothing.
- In single player the wheel also has a **Light: on/off** sector for an arm with a light. In multiplayer use the tick box.
- Each key drives its own arm: the left-arm key the left arm's wheel, the right-arm key the right arm's.
- The wheel stays out of the way while the game is paused, a menu, the console, the tab menu, an event dialog or the chat is open, the health window is open, or your character is stunned, unconscious or has locked hands: the key then works as without the wheel.
- If the mode key is bound to a mouse button, a tap still cycles, but there is no wheel: the game reports a mouse button only when it is released.
- **Multiplayer**: the wheel asks the server to switch the same way the game does, so the server needs no Lua. This has not been run in game. When you host, your game is also a client of your own server, so the same applies. If the request call fails outright, the console shows `[ArmWheel] tool wheel off: <reason>` once and the keys cycle as usual. The game writes the request out later, outside the script: if instead the console shows red errors about the arm's event and taps do nothing, the wheel cannot notice. Report it; until it is fixed, playing without LuaCs gives back the normal mode keys.
- **Console**: at load, `[ArmWheel] tool wheel on (v1): ...`. Other mods can ship the same wheel; only the newest copy runs.

## Getting one

- **Buy it** from the Descendants' medical merchant, at a base price of 700 marks (the store adjusts it), with at least 20 reputation with the Descendants. The merchant stocks at least two.
- **Fabricate it** at a Descendant fabricator from 3 titanium-aluminium alloy, 2 plastic and 2 rubber. Anyone can make it, with no research. The recipe's base time is 20 seconds; the game divides it by the fabricator's speed and by a skill factor (`Fabricator.cs:861-889`). At **medical 50** the skill factor is 1, so a Descendant fabricator on a submarine (speed 1.2) takes about 17 seconds and one in an outpost (speed 5.0, `DescendantDevices.xml`) about 4 seconds. More skill makes it faster, up to twice as fast at medical 150. Below 50 it is much slower: about 4 times at medical 49 and 16 times at medical 0 (about 4.5 minutes on a submarine, about 1 minute in an outpost). Fabricator upgrades and talents speed it up further. The DLC's own arms are unlocked by research. Unlocking this arm the same way would mean adding a second unlock to a DLC technology, which might replace the DLC's own unlocks for that technology, and there is no way to check that without running the game.
- Deconstructing the arm gives 2 titanium-aluminium alloy and 1 plastic. Empty the pouch and the syringe gun first. By the game's code, deconstructing or selling the arm destroys what they hold along with the arm: both remove the arm with `EntitySpawner.AddItemToRemoveQueue`, which removes everything inside it too (`EntitySpawner.cs:399-414`; deconstructing: `Deconstructor.cs:352-367`; selling: the shared `CargoManager.cs:539-545` lets the arm be sold with its tools inside, then the client `CargoManager.cs:183` and server `CargoManager.cs:58` remove it).
- The arm never shows up as loot: that is on purpose (the DLC's utility arm can turn up in Descendant medical cabinets; the Medic Arm is bought or made).

## Advanced Medic Arm

The Medic Arm with the **advanced syringe gun** in mode 2 instead of the regular one. Everything else is the same: the bare hand, the bone saw (surgery included), the medicine pouch, how you wear it and switch modes. It is tinted pale blue, so you can tell it from the pale green Medic Arm in your inventory and on your arm.

- **The advanced syringe gun** in the arm works like the vanilla one, one-handed: two syringe slots of up to 8 each, the built-in health scanner while it is out, and the same skills (weapons 30, medical 50).
- **Make it** at a **medical fabricator** from one **Medic Arm** and one **Advanced Syringe Gun**. Base time 20 seconds, with the same skill factor as the Medic Arm (1 at medical 50, faster above, much slower below). No research is needed, but the advanced syringe gun is a doctor talent item, so you need one first: this recipe does not give you one.
- **Both ingredients must be undamaged.** A recipe ingredient must be at full condition unless the recipe says otherwise (`ItemPrefab.cs:322-323`).
- **Empty the ingredients first.** By the game's code (`Fabricator.cs:442-458`, `EntitySpawner.cs:399-414`): the Medic Arm's tools are destroyed with the arm, together with the medicine in its pouch and the syringes in its syringe gun. Syringes loaded in the Advanced Syringe Gun drop loose at the fabricator.
- **A worn Medic Arm counts as an ingredient.** The fabricator also takes ingredients from your own inventory, prosthetic slots included (`Fabricator.cs:938-942`, `Inventory.cs:357`), so it may take the arm you are wearing. Put the arm you want to use in the fabricator's input slots, which it uses first (`Fabricator.cs:972-991`), or take your worn arm off first.
- **Deconstructing** it (15 seconds) gives back one Medic Arm, with a fresh bone saw, regular syringe gun and pouch. The advanced syringe gun is not returned. Empty the pouch and the gun first, as for the Medic Arm.
- **No store sells it.** You can sell it, at a base price of 1000 marks (the Medic Arm's 700 plus the advanced gun's 310, rounded down; the store adjusts it).
- Like the Medic Arm, it never shows up as loot.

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

## Compatibility

- The Medic Arm is a new item. It overrides no game or DLC item, text or research file, so it works next to the Utility Arm, the arm blade and other mods.
- You can wear it on either arm, together with another prosthetic arm.

## Development

- `MedicArm/` is the mod package. `Items/medicarm.xml` holds the two arms (with their lights and tick boxes) and their four tools, `Texts/English.xml` the names, descriptions and labels, `Lua/Autorun/init.lua` and `Lua/saw.lua` the saw surgery, and `Lua/armwheel.lua` the tool wheel. `armwheel.lua` is shared with other arm mods and must stay free of Medic Arm ids: its top comment is the contract they rely on (`ArmWheel.VERSION`, `ArmWheel.active`, `ArmWheel.request_mode`, and the `armwheel.<arm id>.mode<N>` text keys). The Lua files are not listed in `filelist.xml`; LuaCs runs `Lua/Autorun` by itself.
- Lua tests: `lua tests/run_tests.lua` (Lua 5.2+) runs the real Lua against stub game globals.
- Lint: `luacheck MedicArm/Lua tests/run_tests.lua` (config in `.luacheckrc`).
- XML check: `python tests/check_xml.py` checks the mod against your install. If the game is not in `D:/Steam Library/steamapps/common/Barotrauma`, set `BAROTRAUMA_DIR` or pass `--game-dir`.
- Tests for the checker itself: `python -m unittest discover -s tests -p "test_*.py"`. pytest works too.
- Coding standards: [STANDARDS.md](STANDARDS.md). The Lua targets Lua 5.2 semantics (MoonSharp).
- In-game test script: [TESTING.md](TESTING.md).

## License

MIT, see [LICENSE](LICENSE). The license covers this mod's code and XML. The mod ships no art: it uses the Home & Harbor DLC's arm art and the game's bone saw and syringe gun art from your own install.
