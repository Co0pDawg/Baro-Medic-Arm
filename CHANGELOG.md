# Changelog

## 0.1.0 (unreleased)

The first version.

### What the mod has

- **Medic Arm**, an arm prosthetic for the Home & Harbor DLC that looks like the DLC's arm blade, tinted pale green. It has four modes: bare hand, bone saw, syringe gun (the regular one, one-handed) and medicine pouch (one stack of medicine).
- It is sold by the Descendants' medical merchant (base price 700, 20 reputation) and made at a Descendant fabricator from 3 titanium-aluminium alloy, 2 plastic and 2 rubber, with no research. It never spawns as loot.
- **Surgery with the arm's saw** (needs Lua For Barotrauma; everything else works without it): with the health window open, double-click the saw in the arm's hand slot to apply it like a vanilla bone saw.
- Offline checks: `tests/check_xml.py` checks the mod against the installed game and DLC, with unit tests, and `tests/run_tests.lua` tests the Lua on stubs.

### This change

- **Bone saw placement.** The first build was tested in game: the saw floated past the end of the arm, about a hand's length from the forearm. The hand now holds the saw just past its handle, sprite point (40, 16) instead of (8, 21), so the handle sits inside the forearm and only the blade shows (`handle1`/`handle2` `-6.88,-0.83`, was `-20.64,-2.98`).
- **Advanced Medic Arm.** A Medic Arm with the advanced syringe gun in mode 2 (two syringe slots, built-in health scanner), tinted pale blue. It is made at a medical fabricator from one Medic Arm and one Advanced Syringe Gun (a doctor talent item, so you need one first), and deconstructed into one Medic Arm. No store sells it; its base price is 1000.
- Docs: deconstructing or selling an arm destroys what its pouch and syringe gun hold (by the game's code), not leaving it on the floor as the docs said before.
