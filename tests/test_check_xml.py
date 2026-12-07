"""Tests for tests/check_xml.py on small fixture strings and a tiny fake install.

Run from the repo root with ``python -m unittest discover -s tests -p "test_*.py"``
(or pytest, or ``python tests/test_check_xml.py``).
"""

import contextlib
import copy
import io
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_xml  # noqa: E402

TEX = "%ModDir:Home &amp; Harbor Expansion%/Content/p.png"
SOUND = "%ModDir:Home &amp; Harbor Expansion%/Content/s.ogg"
REMOVE = (
    '<ItemComponent><StatusEffect type="OnNotContained" targettype="This" delay="1">'
    "<Remove/></StatusEffect></ItemComponent>"
)
SPAWN = "medicarm_bonesaw,medicarm_syringegun,medicarm_pouch"
ADV_SPAWN = "medicarm_bonesaw,medicarm_advancedsyringegun,medicarm_pouch"
TINT = 'InventoryIconColor="185,225,195,255" SpriteColor="185,225,195,255"'
ADV_TINT = 'InventoryIconColor="195,205,240,255" SpriteColor="195,205,240,255"'
ARM_PRICE = (
    '<Price baseprice="700"><Price storeidentifier="merchantmedicaldescendants"/>'
    "</Price>"
)
ADV_PRICE = '<Price baseprice="1000" sold="false"/>'
SKILL = '<RequiredSkill identifier="medical" level="50"/>'
ARM_FAB = (
    f'<Fabricate requiredtime="20">{SKILL}<RequiredItem identifier="plastic"/>'
    "</Fabricate>"
)
ADV_FAB = (
    f'<Fabricate suitablefabricators="medicalfabricator" requiredtime="20">{SKILL}'
    '<RequiredItem identifier="medicarmprosthetic"/>'
    '<RequiredItem identifier="advancedsyringegun"/></Fabricate>'
)
ARM_DECON = '<Deconstruct time="15"><Item identifier="plastic"/></Deconstruct>'
ADV_DECON = (
    '<Deconstruct time="15"><Item identifier="medicarmprosthetic"/></Deconstruct>'
)


# The arm light as in medicarm.xml: one per forearm sprite, no battery, off by default.
LIGHT = (
    '<LightComponent range="480" lightcolor="0.5,0.5,0.5,1.0" directional="true" '
    'IsOn="false" InheritParentIsActive="false"><LightTexture texture="Content/v.png"/>'
    '<StatusEffect type="OnNotContained" targettype="This" IsOn="false"/>'
    "</LightComponent>"
)
TICK = (
    '<TickBox text="medicarm.light" targetitemcomponent="LightComponent" '
    'propertyname="IsOn" ContinuousSignal="false" GetValueInterval="1"/>'
)
INTERFACE = (
    '<CustomInterface canbeselected="false" drawhudwhenequipped="true" '
    f'allowuioverlap="true"><GuiFrame relativesize="0.16,0.15"/>{TICK}'
    "</CustomInterface>"
)


def hand(side: str, mode: int, rect: str = "4,0,4,4") -> str:
    """Return a fixture hand sprite shown in one mode."""
    return (
        f'<Sprite name="Hand {mode}" texture="{TEX}" sourcerect="{rect}" '
        f'limb="{side}Hand"><Conditional mode="{mode}" '
        'targetitemcomponent="SwappableProsthetic"/></Sprite>'
    )


def wearable(side: str, extra: str = "") -> str:
    """Return a fixture Wearable: the forearm and one hand sprite per mode 0..3."""
    return (
        f'<Wearable limbtype="{side}Forearm" '
        f'prostheticslimbtypes="{side}Forearm,{side}Hand" '
        f'slots="Any,{side}HandProsthetic">'
        f'<Sprite name="Forearm" texture="{TEX}" sourcerect="0,0,8,8" '
        f'limb="{side}Forearm">{LIGHT}</Sprite>'
        + hand(side, 0)
        + hand(side, 1, "0,0,1,1")
        + hand(side, 2)
        + hand(side, 3)
        + extra
        + '<Sound file="Content/s.ogg"/></Wearable>'
    )


ARM = (
    f'<Item identifier="medicarmprosthetic" tags="prosthetic" {TINT}>'
    f'<InventoryIcon texture="{TEX}" sheetelementsize="16,16" sheetindex="1,1"/>'
    f'<Sprite texture="{TEX}" sourcerect="0,0,16,16"/>'
    + ARM_PRICE
    + ARM_FAB
    + ARM_DECON
    + wearable("Left")
    + wearable("Right")
    + f'<ItemContainer capacity="3" SpawnWithIdOnce="true" spawnwithid="{SPAWN}"/>'
    + INTERFACE
    + f'<SwappableProsthetic><SwapSound file="{SOUND}"/></SwappableProsthetic></Item>'
)
# The Advanced Medic Arm: the arm with exactly the intended differences.
ADV_ARM = (
    ARM.replace('"medicarmprosthetic"', '"medicarmprosthetic_advanced"', 1)
    .replace(TINT, ADV_TINT)
    .replace(ARM_PRICE, ADV_PRICE)
    .replace(ARM_FAB, ADV_FAB)
    .replace(ARM_DECON, ADV_DECON)
    .replace(SPAWN, ADV_SPAWN)
)
# The saw's holding values as in medicarm.xml: the blade's, and a grip at SAW_GRIP.
SAW_HANDLES = 'handle1="-6.88,-0.83" handle2="-6.88,-0.83"'
SAW_MELEE = (
    '<MeleeWeapon slots="RightHand,LeftHand" controlpose="false" aimpos="40,20" '
    f'{SAW_HANDLES} holdangle="0" aimangle="20" '
    'EquipRotationDegrees="-90" EquipRotationDuration="0.05"/>'
)
SAW_BODY = '<Body width="112" height="26" radius="0"/>'
SAW = (
    '<Item identifier="medicarm_bonesaw" variantof="bonesaw" scale="0.43">'
    "<ClearAll><PreferredContainer/><Price/></ClearAll>"
    '<Sprite origin="0.5,0.44"/>' + SAW_BODY + SAW_MELEE + REMOVE + "</Item>"
)
GUN = (
    '<Item identifier="medicarm_syringegun" variantof="syringegun" scale="0.3">'
    "<ClearAll><Price/><Upgrade/></ClearAll>"
    '<Body width="1" height="1" radius="0"/>'
    '<Holdable slots="RightHand,LeftHand"/>' + REMOVE + "</Item>"
)
ADV_GUN = (
    '<Item identifier="medicarm_advancedsyringegun" variantof="advancedsyringegun" '
    'scale="0.3"><ClearAll><PreferredContainer/><Price/><Upgrade/></ClearAll>'
    '<Body width="1" height="1" radius="0"/>'
    '<Holdable slots="RightHand,LeftHand" handle1="-3,-13.5" handle2="-3,-13.5"/>'
    + REMOVE
    + "</Item>"
)
POUCH = (
    '<Item identifier="medicarm_pouch" category="Medical">'
    f'<Sprite texture="{TEX}" sourcerect="0,0,1,1"/><Body width="1" height="1"/>'
    '<Holdable slots="RightHand,LeftHand"/>'
    '<ItemContainer capacity="1"><Containable items="chem,medical" '
    'excludeditems="tool,weapon"/></ItemContainer>' + REMOVE + "</Item>"
)
MOD_ITEMS = f"<Items>{ARM}{ADV_ARM}{SAW}{GUN}{ADV_GUN}{POUCH}</Items>"

VANILLA_ITEMS = """<Items>
  <Item identifier="plastic"><Sprite texture="Content/v.png"/></Item>
  <Item identifier="bonesaw" Scale="0.5" UseInHealthInterface="True"
        RequireAmputableLimb="True" RequireAimToUse="True">
    <PreferredContainer primary="medcab"/>
    <Price baseprice="120"><Price storeidentifier="merchantmedical"/></Price>
    <Sprite texture="Content/v.png" sourcerect="0,0,112,32" origin="0.4,0.5"/>
    <Body radius="10" width="60"/>
    <MeleeWeapon slots="RightHand,LeftHand,Any" controlpose="true" aimpos="45,10"
                 handle1="-17,5" handle2="-17,5" holdangle="50">
      <StatusEffect type="OnTreatment" target="Limb">
        <Affliction identifier="amputation" strength="8"/></StatusEffect>
      <StatusEffect type="OnSuccess" target="Limb">
        <Affliction identifier="bleeding" strength="1"/></StatusEffect>
    </MeleeWeapon>
  </Item>
  <Item identifier="syringegun" scale="0.5"><Upgrade scale="0.5"/>
    <Price baseprice="190"/>
    <Sprite texture="Content/v.png" sourcerect="0,0,32,24"/>
    <Body width="90" radius="40"/>
    <Holdable slots="RightHand+LeftHand,Any" handle1="0,-7" handle2="55,20"/>
    <RangedWeapon barrelpos="71,30"><RequiredItems items="syringe" type="Contained"/>
    </RangedWeapon>
    <ItemContainer capacity="1" maxstacksize="4"><Containable items="syringe"/>
    </ItemContainer>
  </Item>
  <Item identifier="advancedsyringegun" variantof="syringegun">
    <PreferredContainer primary="armcab"/>
    <Price baseprice="310" sold="false"/>
    <Sprite texture="Content/v.png" sourcerect="0,0,100,50" origin="0.5,0.5"/>
    <Body width="90" height="74"/>
    <RangedWeapon barrelpos="71,30"><RequiredItems items="syringe" type="Contained"/>
      <RequiredSkill identifier="weapons" level="30"/>
      <RequiredSkill identifier="medical" level="50"/>
    </RangedWeapon>
    <ItemContainer capacity="2" maxstacksize="8"><Containable items="syringe"/>
    </ItemContainer>
    <StatusHUD drawhudwhenequipped="true"/>
  </Item>
  <Bandage identifier="antibleeding1"><Sprite texture="Content/v.png"/></Bandage>
  <Item identifier="flashlight"><Sprite texture="Content/v.png"/>
    <Holdable slots="Any,RightHand,LeftHand">
      <LightComponent directional="true" range="800" powerconsumption="10"/>
      <LightComponent directional="true" range="800" powerconsumption="10"/>
    </Holdable>
  </Item>
  <Item identifier="divingknife" scale="0.5">
    <Sprite texture="Content/v.png" sourcerect="0,0,16,4"/>
    <Body width="65" height="15"/>
    <MeleeWeapon slots="Any,RightHand,LeftHand" aimpos="50,0" handle1="-10,0"
                 holdangle="30"/>
  </Item>
</Items>"""

# Content/ContentPackages/Vanilla.xml: the game reads only the Item files it registers.
VANILLA_FILELIST = """<contentpackage name="Vanilla">
  <Item file="Content/Items/Tools/tools.xml" />
  {extra}
</contentpackage>"""

BLADE = (
    '<Item identifier="armblade_blade" variantof="divingknife">'
    '<Body width="100" height="20"/>'
    '<MeleeWeapon slots="RightHand,LeftHand" aimpos="40,20" handle1="5,1" '
    'EquipRotationDegrees="-90" EquipRotationDuration="0.05" aimangle="20" '
    'holdangle="0"/></Item>'
)
DLC_ITEMS = f"""<Items>
  <Item identifier="armbladeprosthetic"><Sprite texture="%ModDir%/Content/p.png"/>
    <Price baseprice="800">
      <Price storeidentifier="merchantmedicaldescendants"/></Price></Item>
  {BLADE}
</Items>"""

DLC_FILELIST = """<ContentPackage name="Home &amp; Harbor Expansion">
  <Item file="%ModDir%/Content/Items/Prosthetics.xml"/>
</ContentPackage>"""

FILELIST = """<contentpackage name="Mod">
  <Item file="%ModDir%/Items/items.xml" />
  <Text file="%ModDir%/Texts/English.xml" />
</contentpackage>"""

MOD_TEXT = (
    '<infotexts language="English">'
    + "".join(
        f"<entityname.{i}>N</entityname.{i}>"
        f"<entitydescription.{i}>D</entitydescription.{i}>"
        for i in check_xml.MOD_IDS
    )
    + "<medicarm.light>Light</medicarm.light>"
    + "</infotexts>"
)


def png(width: int, height: int) -> bytes:
    """Return just enough of a PNG file for the header to name its size."""
    header = struct.pack(">I4sII", 13, b"IHDR", width, height)
    return check_xml.PNG_SIGNATURE + header + b"\0" * 9


def make_world(
    root: Path,
    items: str = MOD_ITEMS,
    vanilla: str = VANILLA_ITEMS,
    filelist: str = FILELIST,
    text: str = MOD_TEXT,
    registered: str = "",
    dlc_items: str = DLC_ITEMS,
) -> tuple[Path, Path]:
    """Write a fake install (game + Home & Harbor) and mod under ``root``.

    ``registered`` adds entries to the fake Vanilla.xml.
    """
    game = root / "game"
    tools = game / "Content" / "Items" / "Tools"
    tools.mkdir(parents=True)
    (tools / "tools.xml").write_text(vanilla, encoding="utf-8")
    packages = game / "Content" / "ContentPackages"
    packages.mkdir()
    (packages / "Vanilla.xml").write_text(
        VANILLA_FILELIST.format(extra=registered), encoding="utf-8"
    )
    (game / "Content" / "v.png").write_bytes(png(128, 64))
    (game / "Content" / "s.ogg").write_bytes(b"ogg")
    dlc = game / "DLC" / "Home & Harbor"
    (dlc / "Content" / "Items").mkdir(parents=True)
    (dlc / "filelist.xml").write_text(DLC_FILELIST, encoding="utf-8")
    prosthetics = dlc / "Content" / "Items" / "Prosthetics.xml"
    prosthetics.write_text(dlc_items, encoding="utf-8-sig")
    (dlc / "Content" / "p.png").write_bytes(png(32, 32))
    (dlc / "Content" / "s.ogg").write_bytes(b"ogg")
    mod = root / "mod"
    (mod / "Items").mkdir(parents=True)
    (mod / "Texts").mkdir()
    (mod / "filelist.xml").write_text(filelist, encoding="utf-8")
    (mod / "Items" / "items.xml").write_text(items, encoding="utf-8")
    (mod / "Texts" / "English.xml").write_text(text, encoding="utf-8")
    return game, mod


def problems_for(
    items: str = MOD_ITEMS,
    vanilla: str = VANILLA_ITEMS,
    filelist: str = FILELIST,
    text: str = MOD_TEXT,
    dlc_items: str = DLC_ITEMS,
) -> list[str]:
    """Run the package check on a fake world built from the given XML."""
    with tempfile.TemporaryDirectory() as tmp:
        game, mod = make_world(
            Path(tmp), items, vanilla, filelist, text, dlc_items=dlc_items
        )
        index = check_xml.build_game_index(game)
        return check_xml.check_package(game, mod, index)


def has(problems: list[str], *parts: str) -> bool:
    """Tell whether one problem contains every part."""
    return any(all(part in p for part in parts) for p in problems)


def swap(part: str, old: str, new: str) -> str:
    """Return MOD_ITEMS with ``old`` replaced by ``new`` inside one item ``part``."""
    return MOD_ITEMS.replace(part, part.replace(old, new))


def merged(base: str, variant: str) -> ET.Element:
    """Merge two fixture item strings."""
    return check_xml.merge_variant(ET.fromstring(base), ET.fromstring(variant))


class LoadTest(unittest.TestCase):
    """Check 1: parsing and the loader-style traversal."""

    def test_clean_package_has_no_problems(self) -> None:
        """The fixture mod follows every rule."""
        assert problems_for() == []

    def test_unparsable_file_is_reported(self) -> None:
        """Broken XML is reported."""
        assert has(problems_for("<Items><Item"), "does not parse")

    def test_item_file_is_read_as_the_game_loads_it(self) -> None:
        """A root other than <Items> is one prefab; the items inside it never load."""
        renamed = MOD_ITEMS.replace("<Items>", "<ItemDefinitions>", 1).replace(
            "</Items>", "</ItemDefinitions>"
        )
        problems = problems_for(renamed)
        for identifier in check_xml.MOD_IDS:
            want = f"{identifier} is not defined in an Item file"
            assert has(problems, want), problems
        nested = MOD_ITEMS.replace(POUCH, f"<Group>{POUCH}</Group>")
        want = "medicarm_pouch is not defined in an Item file"
        assert has(problems_for(nested), want)

    def test_filelist_without_an_item_file_fails(self) -> None:
        """A filelist that registers no Item file checks nothing, so it fails."""
        filelist = FILELIST.replace('  <Item file="%ModDir%/Items/items.xml" />\n', "")
        problems = problems_for(filelist=filelist)
        assert "filelist.xml: registers no Item file" in problems
        assert has(problems, "medicarmprosthetic is not defined in an Item file")

    def test_filelist_entries_need_a_file_in_the_mod(self) -> None:
        """No file, a missing file, an Item file outside the mod or not XML fail."""
        end = "</contentpackage>"
        no_file = FILELIST.replace(end, '<Dependency names="x"/><Text />' + end)
        problems = problems_for(filelist=no_file)
        assert problems == [
            "filelist.xml: <Text> has no file attribute; the game refuses it"
        ]
        gone = FILELIST.replace(end, '<Text file="%ModDir%/Texts/Nope.xml" />' + end)
        want = 'filelist.xml: <Text file="%ModDir%/Texts/Nope.xml"> does not exist'
        assert want in problems_for(filelist=gone)
        outside = FILELIST.replace(
            end, '<Item file="Content/Items/Tools/tools.xml" />' + end
        )
        assert has(problems_for(filelist=outside), "is outside the mod folder")
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(Path(tmp))
            (mod / "Items" / "notes.txt").write_text("<Items/>", encoding="utf-8")
            notes = '<Item file="%ModDir%/Items/notes.txt" />'
            listed = FILELIST.replace(end, notes + end)
            (mod / "filelist.xml").write_text(listed, encoding="utf-8")
            index = check_xml.build_game_index(game)
            problems = check_xml.check_package(game, mod, index)
        assert problems == [
            "filelist.xml: Item file Items/notes.txt was not checked (it did not "
            "parse as XML)"
        ]

    def test_loaded_prefabs_follows_the_loader(self) -> None:
        """Override children are overrides, <Clear> loads nothing, any other is one."""
        root = ET.fromstring(
            '<Items><Item identifier="a"/><Override><Item identifier="b"/>'
            '<Items><Item identifier="c"/></Items></Override><Clear/>'
            '<Thing identifier="d"><Item identifier="e"/></Thing></Items>'
        )
        found = [(e.get("identifier"), o) for e, o in check_xml.loaded_prefabs(root)]
        assert found == [("a", False), ("b", True), ("c", True), ("d", False)]


class PathTest(unittest.TestCase):
    """Check 2: texture and sound paths and texture areas."""

    def test_missing_dlc_file_and_rect_outside(self) -> None:
        """A DLC path resolves through the package name; a rect must fit the PNG."""
        missing = MOD_ITEMS.replace("Content/p.png", "Content/q.png", 1)
        assert has(problems_for(missing), "not found at", "Home & Harbor")
        moved = MOD_ITEMS.replace('sourcerect="0,0,16,16"', 'sourcerect="20,0,16,16"')
        assert has(problems_for(moved), "does not fit inside the 32x32 texture")
        sound = MOD_ITEMS.replace('file="Content/s.ogg"', 'file="Content/t.ogg"', 1)
        assert has(problems_for(sound), '<Sound file="Content/t.ogg"> not found at')

    def test_unknown_package_and_own_moddir(self) -> None:
        """%ModDir% means this mod, where the DLC art is not."""
        renamed = MOD_ITEMS.replace("Home &amp; Harbor Expansion", "Nope", 1)
        assert has(problems_for(renamed), 'names package "Nope"')
        own = MOD_ITEMS.replace(TEX, "%ModDir%/Content/p.png", 1)
        assert has(problems_for(own), "not found at")

    def test_malformed_rect_attributes_are_problems(self) -> None:
        """A present sourcerect, sheetindex or sheetelementsize must parse."""
        for good, bad in (
            ('sourcerect="0,0,16,16"', 'sourcerect="0,0,16"'),
            ('sourcerect="0,0,16,16"', 'sourcerect="a,0,16,16"'),
            ('sheetindex="1,1"', 'sheetindex="1;1"'),
            ('sheetelementsize="16,16"', 'sheetelementsize="x"'),
        ):
            with self.subTest(bad=bad):
                attribute = bad.split("=")[0]
                problems = problems_for(MOD_ITEMS.replace(good, bad, 1))
                assert has(problems, f" {attribute}=", "does not parse as"), problems

    def test_sheetindex_icon_must_fit(self) -> None:
        """A sheet cell is checked against the PNG size like a sourcerect."""
        outside = MOD_ITEMS.replace('sheetindex="1,1"', 'sheetindex="2,1"')
        assert has(problems_for(outside), 'sheetindex="2,1" does not fit inside')

    def test_sheet_cell_wins_over_sourcerect(self) -> None:
        """With a sheetindex the game draws the cell, so that is what must fit."""
        both = MOD_ITEMS.replace(
            'sheetelementsize="16,16" sheetindex="1,1"',
            'sourcerect="0,0,4,4" sheetelementsize="16,16" sheetindex="5,5"',
        )
        assert has(problems_for(both), 'sheetindex="5,5" does not fit inside')
        no_size = MOD_ITEMS.replace('sheetelementsize="16,16" ', "")
        want = '<InventoryIcon sheetindex="1,1"> has no usable sheetelementsize'
        assert has(problems_for(no_size), want)
        zero = MOD_ITEMS.replace('sheetelementsize="16,16"', 'sheetelementsize="0,16"')
        assert has(problems_for(zero), "has no usable sheetelementsize")

    def test_unterminated_package_and_unreadable_png(self) -> None:
        """A %ModDir: prefix needs its closing %; a texture must be a real PNG."""
        broken = MOD_ITEMS.replace(TEX, "%ModDir:Home/Content/p.png", 1)
        assert has(problems_for(broken), "has an unterminated %ModDir:...% prefix")
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(Path(tmp))
            texture = game / "DLC" / "Home & Harbor" / "Content" / "p.png"
            texture.write_bytes(b"GIF89a")
            index = check_xml.build_game_index(game)
            problems = check_xml.check_package(game, mod, index)
        assert has(problems, "Content/p.png", "is not a readable PNG")

    def test_merged_vanilla_paths_are_checked(self) -> None:
        """A path the tool inherits from its parent is checked too."""
        sprite = 'texture="Content/v.png" sourcerect="0,0,112,32"'
        gone = 'texture="Content/gone.png" sourcerect="0,0,112,32"'
        vanilla = VANILLA_ITEMS.replace(sprite, gone)
        assert has(problems_for(vanilla=vanilla), "Content/gone.png", "not found")


class IdentifierTest(unittest.TestCase):
    """Checks 3 and 4: duplicates, collisions, overrides and references."""

    def test_duplicate_identifier_is_reported(self) -> None:
        """A second definition of an identifier is named, not silently dropped."""
        twice = MOD_ITEMS.replace(POUCH, POUCH + POUCH)
        assert problems_for(twice) == [
            "Items/items.xml: identifier medicarm_pouch is defined more than once "
            "(first in Items/items.xml)"
        ]

    def test_collision_and_override_are_reported(self) -> None:
        """A mod id may not exist in the game, and the mod overrides nothing."""
        clash = MOD_ITEMS.replace(
            'identifier="medicarm_pouch"', 'identifier="armbladeprosthetic"'
        )
        problems = problems_for(clash)
        assert has(problems, "armbladeprosthetic collides with a game or DLC item")
        assert has(problems, "medicarm_pouch is not defined")
        # The game names some prefabs after their type (<Bandage> in medical.xml).
        typed = MOD_ITEMS.replace(
            'identifier="medicarm_pouch"', 'identifier="antibleeding1"'
        )
        want = "antibleeding1 collides with a game or DLC item"
        assert has(problems_for(typed), want)
        wrapped = MOD_ITEMS.replace(ARM, f"<Override>{ARM}</Override>")
        assert has(problems_for(wrapped), "medicarmprosthetic is an <Override>")

    def test_unknown_ids_are_reported(self) -> None:
        """spawnwithid, variantof, recipe ids and stores must exist."""
        bad = MOD_ITEMS.replace("medicarm_pouch\"/>", "medicarm_drill\"/>", 1)
        assert has(problems_for(bad), "spawnwithid medicarm_drill does not exist")
        bad = MOD_ITEMS.replace('variantof="bonesaw"', 'variantof="nosuchitem"')
        assert has(problems_for(bad), "variantof base nosuchitem does not exist")
        bad = MOD_ITEMS.replace(
            '<RequiredItem identifier="plastic"/>', '<RequiredItem identifier="steel"/>'
        )
        assert has(problems_for(bad), "<Fabricate> item steel does not exist")
        bad = MOD_ITEMS.replace(
            '<Item identifier="plastic"/>', '<Item identifier="unobtainium"/>'
        )
        assert has(problems_for(bad), "<Deconstruct> item unobtainium does not exist")
        bad = MOD_ITEMS.replace("merchantmedicaldescendants", "merchantnowhere")
        assert has(problems_for(bad), "storeidentifier merchantnowhere is not a store")

    def test_recipe_entries_must_name_an_item(self) -> None:
        """A RequiredItem needs an id or tag; a Deconstruct Item an id."""
        required = '<RequiredItem identifier="plastic"/>'
        bad = MOD_ITEMS.replace(required, '<RequiredItem amount="2"/>')
        want = "a <Fabricate> <RequiredItem> has no identifier or tag"
        assert has(problems_for(bad), want)
        by_tag = MOD_ITEMS.replace(required, '<RequiredItem tag="medical"/>')
        assert problems_for(by_tag) == []
        output = '<Item identifier="plastic"/>'
        for bad_output in ('<Item amount="1"/>', '<Item tag="medical"/>'):
            with self.subTest(output=bad_output):
                bad = MOD_ITEMS.replace(output, bad_output)
                want = "a <Deconstruct> <Item> has no identifier"
                assert has(problems_for(bad), want)

    def test_merge_error_is_reported(self) -> None:
        """A variant the merge port cannot reproduce is named, not guessed."""
        bad = swap(SAW, 'scale="0.43"', 'scale="*0.86"')
        want = "medicarm_bonesaw (merged onto bonesaw): cannot reproduce the merge"
        assert has(problems_for(bad), want)


class ArmTest(unittest.TestCase):
    """Check 5: the arm's container and its Wearables."""

    def test_one_container_with_matching_capacity(self) -> None:
        """A second ItemContainer adds modes; capacity follows spawnwithid."""
        second = MOD_ITEMS.replace(
            "<SwappableProsthetic>",
            '<ItemContainer capacity="1"/><SwappableProsthetic>',
        )
        assert has(problems_for(second), "expected exactly one ItemContainer, found 2")
        bad = MOD_ITEMS.replace('capacity="3"', 'capacity="4"')
        assert has(problems_for(bad), "capacity 4 but 3 spawnwithid ids")

    def test_one_hand_sprite_per_mode(self) -> None:
        """Each Wearable has exactly one sprite per mode 0..3 and nothing else."""
        missing = MOD_ITEMS.replace(hand("Right", 3), "")
        assert problems_for(missing) == [
            f"Items/items.xml: {arm}: Wearable[1] has 0 sprites for mode 3, want 1"
            for arm in ("medicarmprosthetic", "medicarmprosthetic_advanced")
        ]
        twice = MOD_ITEMS.replace(hand("Left", 2), hand("Left", 2) * 2)
        assert has(problems_for(twice), "Wearable[0] has 2 sprites for mode 2")
        extra = MOD_ITEMS.replace(hand("Left", 3), hand("Left", 3) + hand("Left", 4))
        assert has(problems_for(extra), "Wearable[0] has 1 sprite(s) that are neither")
        no_forearm = MOD_ITEMS.replace(
            f'<Sprite name="Forearm" texture="{TEX}" sourcerect="0,0,8,8" '
            f'limb="LeftForearm">{LIGHT}</Sprite>',
            "",
        )
        assert has(problems_for(no_forearm), "Wearable[0] has 0 forearm sprites")

    def test_spawnwithid_is_the_three_tools_in_order(self) -> None:
        """A repeated or reordered tool id breaks the modes."""
        for spawn in (
            "medicarm_bonesaw,medicarm_bonesaw,medicarm_pouch",
            "medicarm_syringegun,medicarm_bonesaw,medicarm_pouch",
        ):
            with self.subTest(spawn=spawn):
                bad = MOD_ITEMS.replace(SPAWN, spawn)
                assert has(problems_for(bad), f"spawnwithid is {spawn}, want {SPAWN}")

    def test_mode_sprites_on_the_hand_and_conditional(self) -> None:
        """Each mode sprite sits on its Wearable's own hand and follows the arm."""
        on_arm = hand("Left", 2).replace('limb="LeftHand"', 'limb="LeftForearm"')
        bad = MOD_ITEMS.replace(hand("Left", 2), on_arm)
        want = "Wearable[0] mode 2 sprite is on limb LeftForearm, want lefthand"
        assert has(problems_for(bad), want)
        right = hand("Right", 1, "0,0,1,1")
        other = right.replace('limb="RightHand"', 'limb="LeftHand"')
        bad = MOD_ITEMS.replace(right, other)
        assert has(problems_for(bad), "Wearable[1] mode 1 sprite is on limb LeftHand")
        target = ' targetitemcomponent="SwappableProsthetic"'
        loose = hand("Left", 3).replace(target, "")
        bad = MOD_ITEMS.replace(hand("Left", 3), loose)
        want = 'mode 3 sprite\'s Conditional has targetitemcomponent="None"'
        assert has(problems_for(bad), want)

    def test_arm_switches_and_goes_on_as_a_prosthetic(self) -> None:
        """No SwappableProsthetic, or Wearables without the prosthetic slot, fail."""
        start = ARM.index("<SwappableProsthetic>")
        end = ARM.index("</SwappableProsthetic>") + len("</SwappableProsthetic>")
        bad = MOD_ITEMS.replace(ARM, ARM[:start] + ARM[end:])
        assert has(problems_for(bad), "want one SwappableProsthetic, found 0")
        any_only = MOD_ITEMS.replace(
            'slots="Any,LeftHandProsthetic"', 'slots="Any"'
        ).replace('slots="Any,RightHandProsthetic"', 'slots="Any"')
        problems = problems_for(any_only)
        assert has(problems, "Wearable[0] slots ['any'] lack lefthandprosthetic")
        assert has(problems, "Wearable[1] slots ['any'] lack righthandprosthetic")
        legs = MOD_ITEMS.replace(
            'prostheticslimbtypes="LeftForearm,LeftHand"',
            'prostheticslimbtypes="LeftLeg,LeftFoot"',
        )
        want = "Wearable[0] prostheticslimbtypes is ['leftleg', 'leftfoot']"
        assert has(problems_for(legs), want)

    def test_wearables_left_then_right(self) -> None:
        """The left forearm Wearable comes first, the right second."""
        swapped = MOD_ITEMS.replace(
            wearable("Left") + wearable("Right"), wearable("Right") + wearable("Left")
        )
        assert has(problems_for(swapped), "Wearable limbtypes are ['rightforearm'")


class ToolTest(unittest.TestCase):
    """Check 6: every tool merged onto its parent."""

    def test_any_must_not_survive_on_the_saw(self) -> None:
        """Without new slots the saw keeps the vanilla "RightHand,LeftHand,Any"."""
        bad = swap(SAW, 'slots="RightHand,LeftHand" ', "")
        problems = problems_for(bad)
        want = '<MeleeWeapon slots="RightHand,LeftHand,Any"> survives'
        assert has(problems, "medicarm_bonesaw", want)

    def test_two_handed_gun_slots_must_not_survive(self) -> None:
        """Without new slots the gun keeps the two-handed vanilla Holdable."""
        bad = swap(GUN, '<Holdable slots="RightHand,LeftHand"/>', "")
        want = '<Holdable slots="RightHand+LeftHand,Any"> survives'
        assert has(problems_for(bad), want)

    def test_exactly_one_holdable_type_component(self) -> None:
        """MeleeWeapon counts as a Holdable, so a second one on the saw fails."""
        bad = swap(SAW, SAW_MELEE, SAW_MELEE + '<Holdable slots="RightHand,LeftHand"/>')
        assert has(problems_for(bad), "medicarm_bonesaw", "want exactly one Holdable")

    def test_body_and_radius(self) -> None:
        """One Body, its inherited radius zeroed; ClearAll of Body loses it."""
        kept = swap(GUN, ' radius="0"', "")
        want = 'merged Body keeps radius="40"'
        assert has(problems_for(kept), "medicarm_syringegun", want)
        cleared = swap(SAW, "<Price/>", "<Price/><Body/>")
        assert has(problems_for(cleared), "medicarm_bonesaw", "want one Body, found 0")
        none = swap(POUCH, '<Body width="1" height="1"/>', "")
        assert has(problems_for(none), "medicarm_pouch: want one Body, found 0")

    def test_remove_effect_and_clearall(self) -> None:
        """Each tool removes itself when dropped; parent shop data is cleared."""
        bad = swap(POUCH, REMOVE, "")
        assert has(problems_for(bad), "medicarm_pouch: no OnNotContained")
        bad = swap(SAW, "<PreferredContainer/>", "")
        want = "<PreferredContainer> survives"
        assert has(problems_for(bad), "medicarm_bonesaw", want)
        bad = swap(GUN, "<Upgrade/>", "")
        assert has(problems_for(bad), "medicarm_syringegun", "<Upgrade> survives")


class ToolPurposeTest(unittest.TestCase):
    """Check 7: what each tool is for survives the merge."""

    def test_saw_keeps_what_amputation_needs(self) -> None:
        """The item flags and the MeleeWeapon's OnTreatment amputation stay."""
        bad = swap(SAW, 'scale="0.43"', 'UseInHealthInterface="false"')
        assert has(problems_for(bad), "useinhealthinterface", "want true")
        vanilla = VANILLA_ITEMS.replace(' RequireAmputableLimb="True"', "")
        assert has(problems_for(vanilla=vanilla), "requireamputablelimb", "want true")
        vanilla = VANILLA_ITEMS.replace('"amputation"', '"lacerations"')
        want = "no OnTreatment StatusEffect applying"
        assert has(problems_for(vanilla=vanilla), want)
        swapped = MOD_ITEMS.replace(
            SAW,
            SAW.replace("<Price/>", "<Price/><MeleeWeapon/>").replace(
                SAW_MELEE, '<Holdable slots="RightHand,LeftHand"/>'
            ),
        )
        assert has(problems_for(swapped), "want one MeleeWeapon")
        zero = VANILLA_ITEMS.replace(
            '"amputation" strength="8"', '"amputation" strength="0"'
        )
        want = "OnTreatment amputation has strength [0.0], want a positive strength"
        assert has(problems_for(vanilla=zero), want)

    def test_gun_keeps_weapon_and_syringe_slot(self) -> None:
        """Clearing the RangedWeapon or the syringe container fails."""
        bad = swap(GUN, "<Upgrade/>", "<Upgrade/><RangedWeapon/>")
        assert has(problems_for(bad), "want one RangedWeapon, found 0")
        bad = swap(GUN, "<Upgrade/>", "<Upgrade/><ItemContainer/>")
        want = "no ItemContainer whose Containable accepts syringe"
        assert has(problems_for(bad), want)
        # An exclusion merged into the vanilla Containable wins over its items.
        excluded = swap(
            GUN,
            "</ClearAll>",
            '</ClearAll><ItemContainer><Containable excludeditems="syringe"/>'
            "</ItemContainer>",
        )
        assert has(problems_for(excluded), want)

    def test_pouch_container(self) -> None:
        """The pouch has one ItemContainer of capacity 1 with a Containable."""
        bad = swap(POUCH, 'capacity="1"', 'capacity="2"')
        assert has(problems_for(bad), 'capacity is "2", want "1"')
        containable = '<Containable items="chem,medical" excludeditems="tool,weapon"/>'
        bad = swap(POUCH, containable, "")
        assert has(problems_for(bad), "the ItemContainer has no Containable")
        bad = swap(POUCH, REMOVE, "<ItemContainer/>" + REMOVE)
        assert has(problems_for(bad), "medicarm_pouch: want one ItemContainer, found 2")

    def test_pouch_slot_is_reachable(self) -> None:
        """A locked, hidden or no-drag pouch container keeps medicine out."""
        for attribute in ('locked="true"', 'drawinventory="false"',
                          'allowdraganddrop="false"'):
            with self.subTest(attribute=attribute):
                bad = swap(POUCH, '<ItemContainer capacity="1"',
                           f'<ItemContainer capacity="1" {attribute}')
                want = f"ItemContainer {attribute} keeps medicine out"
                assert has(problems_for(bad), "medicarm_pouch", want)

    def test_contained_requirement_must_fit_the_tool(self) -> None:
        """A gun that needs a contained item its container refuses cannot fire."""
        wrench = swap(
            GUN,
            "</ClearAll>",
            '</ClearAll><RangedWeapon><RequiredItems items="wrench" type="Contained"/>'
            "</RangedWeapon>",
        )
        want = "<RangedWeapon> needs a contained ['wrench'], but the tool's"
        assert has(problems_for(wrench), "medicarm_syringegun", want)
        optional = wrench.replace(
            'type="Contained"/>', 'type="Contained" optional="true"/>'
        )
        assert not has(problems_for(optional), "needs a contained")

    def test_pouch_takes_medicine_and_refuses_tools_and_weapons(self) -> None:
        """The pouch accepts a medicine tag and excludes both tool and weapon."""
        bad = swap(POUCH, 'items="chem,medical"', 'items="smallitem"')
        assert has(problems_for(bad), "the pouch accepts ['smallitem'], want one of")
        bad = swap(POUCH, 'excludeditems="tool,weapon"', 'excludeditems="tool"')
        assert has(problems_for(bad), "a Containable does not exclude ['weapon']")
        bad = swap(POUCH, 'excludeditems="tool,weapon"', 'excludeditems="medical,chem"')
        assert has(problems_for(bad), "the pouch accepts [], want one of")

    def test_saw_body_covers_the_saw(self) -> None:
        """A tiny body, or one hanging off the grip, misses the swings."""
        tiny = swap(SAW, SAW_BODY, '<Body width="1" height="1" radius="0"/>')
        want = "the Body 1x1, centred on the sprite origin, covers 1% of the saw's"
        assert has(problems_for(tiny), "medicarm_bonesaw", want)
        off = swap(SAW, 'origin="0.5,0.44"', 'origin="0.08,0.55"')
        want = "covers 58% of the saw's length"
        assert has(problems_for(off), "medicarm_bonesaw", want)
        assert not has(problems_for(), "the Body")

    def test_saw_is_held_like_the_arm_blade(self) -> None:
        """The MeleeWeapon's holding values equal the installed arm blade's."""
        moved = swap(SAW, 'aimpos="40,20"', 'aimpos="40,25"')
        want = "MeleeWeapon aimpos is (40.0, 25.0), the arm blade's (armblade_blade)"
        assert has(problems_for(moved), want)
        inherited = swap(SAW, 'controlpose="false" ', "")
        assert has(problems_for(inherited), "MeleeWeapon controlpose is True")
        no_pop = swap(SAW, 'EquipRotationDegrees="-90" ', "")
        assert has(problems_for(no_pop), "equiprotationdegrees is 90.0")
        blade = DLC_ITEMS.replace('aimangle="20"', 'aimangle="25"')
        assert has(problems_for(dlc_items=blade), "aimangle is 20.0, the arm blade's")
        grip = swap(SAW, SAW_HANDLES, 'handle1="5,1" handle2="5,1"')
        assert has(problems_for(grip), "the hand grips sprite point (67.6, 11.8)")
        apart = swap(SAW, 'handle2="-6.88,-0.83"', 'handle2="-6,-0.83"')
        assert has(problems_for(apart), "want handle1, handle2 equal to it")

    def test_old_grip_on_the_handle_bar_fails(self) -> None:
        """The first build's grip on the handle's bar left the saw past the arm."""
        old = swap(SAW, SAW_HANDLES, 'handle1="-20.64,-2.98" handle2="-20.64,-2.98"')
        want = "the hand grips sprite point (8, 21), want (40.0, 16.0)"
        assert has(problems_for(old), "medicarm_bonesaw", want)
        assert not has(problems_for(), "the hand grips")

    def test_melee_handle_is_in_drawn_pixels(self) -> None:
        """A MeleeWeapon handle written in sprite pixels (unscaled) is wrong."""
        unscaled = swap(SAW, SAW_HANDLES, 'handle1="-16,-1.92" handle2="-16,-1.92"')
        problems = problems_for(unscaled)
        want = "the hand grips sprite point (18.8, 18.5), want (40.0, 16.0)"
        assert has(problems, "medicarm_bonesaw", want), problems
        far = swap(SAW, SAW_HANDLES, 'handle1="-48,-6.92" handle2="-48,-6.92"')
        problems = problems_for(far)
        assert has(problems, "medicarm_bonesaw", "outside the 112x32 sprite"), problems
        assert has(problems, "the hand grips sprite point (-55.6, 30.2)"), problems
        # A plain Holdable's handle is scaled by the game, so it stays in sprite px.
        holdable = ET.fromstring(
            '<Item scale="0.5"><Sprite sourcerect="0,0,100,20"/>'
            '<Holdable handle1="-40,0"/></Item>'
        )
        assert check_xml.grip_point(holdable, holdable[1]) == (10.0, 10.0)
        holdable[1].tag = "MeleeWeapon"
        assert check_xml.grip_point(holdable, holdable[1]) == (-30.0, 10.0)


class VariantTest(unittest.TestCase):
    """Check 8: the variant bases."""

    def test_variant_bases(self) -> None:
        """The gun is the regular syringe gun; the saw a bone saw; the pouch plain."""
        bad = MOD_ITEMS.replace('"syringegun"', '"advancedsyringegun"')
        want = "variantof is advancedsyringegun, want syringegun"
        assert has(problems_for(bad), want)
        bad = MOD_ITEMS.replace('variantof="bonesaw"', 'variantof="syringegun"')
        want = "medicarm_bonesaw: variantof is syringegun, want bonesaw"
        assert has(problems_for(bad), want)
        pouch = '<Item identifier="medicarm_pouch"'
        bad = MOD_ITEMS.replace(pouch, pouch + ' variantof="plastic"')
        assert has(problems_for(bad), "variantof is plastic, want none (a plain item)")


class TextTest(unittest.TestCase):
    """Check 9: names and descriptions."""

    def test_missing_text_is_reported(self) -> None:
        """All four ids need a name and a description."""
        key = "entitydescription.medicarmprosthetic"
        text = MOD_TEXT.replace(f"<{key}>D</{key}>", "")
        assert problems_for(text=text) == [
            "Items/items.xml: medicarmprosthetic: text key "
            "entitydescription.medicarmprosthetic missing from the mod's texts"
        ]

    def test_empty_text_counts_as_missing(self) -> None:
        """A key whose text is empty or blank shows nothing in game."""
        key = "entityname.medicarm_pouch"
        for empty in ("", "   "):
            with self.subTest(empty=repr(empty)):
                text = MOD_TEXT.replace(f"<{key}>N</{key}>", f"<{key}>{empty}</{key}>")
                assert has(problems_for(text=text), f"text key {key} missing")


class InstallTest(unittest.TestCase):
    """Check 10: installed files that cannot be read."""

    def test_unreadable_install_files_are_named(self) -> None:
        """A broken installed file is listed; a file the checks need fails the run."""
        other = '<Item file="Content/Items/Other.xml" />'
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(Path(tmp), registered=other)
            items = game / "Content" / "Items"
            (items / "Other.xml").write_text("<Items><Item", encoding="utf-8")
            index = check_xml.build_game_index(game)
            assert [p.name for p, _ in index.unreadable] == ["Other.xml"]
            assert check_xml.check_package(game, mod, index) == []
            (items / "Tools" / "tools.xml").write_text("<Items", encoding="utf-8")
            index = check_xml.build_game_index(game)
            problems = check_xml.check_package(game, mod, index)
        assert has(problems, "tools.xml: the checks need this installed file"), problems

    def test_index_reads_only_registered_item_files(self) -> None:
        """Unregistered XML defines no items; a registered file anywhere does."""
        clash = '<Items><Item identifier="medicarm_pouch"><Sprite/></Item></Items>'
        outside = '<Items><Item identifier="thalamusthing"><Sprite/></Item></Items>'
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(
                Path(tmp),
                registered='<Item file="Content/Map/Thing.xml" />'
                '<Item file="Content/Items/Gone.xml" />',
            )
            assembly = game / "Content" / "Items" / "Assembly.xml"
            assembly.write_text(clash, encoding="utf-8")
            (game / "Content" / "Map").mkdir()
            thing = game / "Content" / "Map" / "Thing.xml"
            thing.write_text(outside, encoding="utf-8")
            index = check_xml.build_game_index(game)
            problems = check_xml.check_package(game, mod, index)
        assert "medicarm_pouch" not in index.items
        assert "thalamusthing" in index.items
        assert [(p.name, why) for p, why in index.unreadable] == [
            ("Gone.xml", "registered Item file is missing")
        ]
        assert problems == []

    def test_missing_vanilla_filelist_fails(self) -> None:
        """Without Vanilla.xml nothing of the game is known, and the run fails."""
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(Path(tmp))
            (game / "Content" / "ContentPackages" / "Vanilla.xml").unlink()
            index = check_xml.build_game_index(game)
            problems = check_xml.check_package(game, mod, index)
        assert has(problems, "Vanilla.xml: the checks need this installed file")

    def test_main_names_skipped_files_and_exit_codes(self) -> None:
        """The command line notes unreadable files and returns 0, 1 or 2."""
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(
                Path(tmp), registered='<Item file="Content/Items/Broken.xml" />'
            )
            broken = game / "Content" / "Items" / "Broken.xml"
            broken.write_text("<x", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = check_xml.main([str(mod), "--game-dir", str(game)])
                (mod / "Items" / "items.xml").write_text("<Items/>", encoding="utf-8")
                failing = check_xml.main([str(mod), "--game-dir", str(game)])
                nowhere = str(Path(tmp) / "no")
                missing = check_xml.main([str(mod), "--game-dir", nowhere])
        assert (status, failing, missing) == (0, 1, 2)
        assert "Broken.xml: cannot be read or parsed, skipped" in out.getvalue()

    def test_main_without_the_dlc_exits_2(self) -> None:
        """A game without Home & Harbor cannot be checked."""
        with tempfile.TemporaryDirectory() as tmp:
            game, mod = make_world(Path(tmp))
            (game / "DLC" / "Home & Harbor" / "filelist.xml").unlink()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = check_xml.main([str(mod), "--game-dir", str(game)])
        assert status == 2
        assert "no Home & Harbor Expansion under" in out.getvalue()


class AdvancedGunTest(unittest.TestCase):
    """Checks 6-8 for medicarm_advancedsyringegun, merged through two parents."""

    def test_variant_of_the_advanced_gun(self) -> None:
        """The advanced arm's gun is a variant of the advanced syringe gun."""
        bad = swap(ADV_GUN, '"advancedsyringegun"', '"syringegun"')
        want = "variantof is syringegun, want advancedsyringegun"
        assert has(problems_for(bad), "medicarm_advancedsyringegun: ", want)

    def test_keeps_the_two_slot_syringe_container(self) -> None:
        """A container cut to one slot or smaller stacks is not the advanced gun's."""
        for container in ('<ItemContainer capacity="1"/>',
                          '<ItemContainer maxstacksize="4"/>'):
            with self.subTest(container=container):
                bad = swap(ADV_GUN, "</ClearAll>", "</ClearAll>" + container)
                want = "no syringe ItemContainer with capacity 2 and maxstacksize 8"
                assert has(problems_for(bad), "medicarm_advancedsyringegun", want)

    def test_keeps_the_skill_requirements(self) -> None:
        """A lowered skill requirement differs from the installed advanced gun's."""
        weapon = (
            '<RangedWeapon><RequiredItems items="syringe" type="Contained"/>'
            '<RequiredSkill identifier="weapons" level="10"/></RangedWeapon>'
        )
        bad = swap(ADV_GUN, "</ClearAll>", "</ClearAll>" + weapon)
        want = "RangedWeapon skill requirements are [[('weapons', '10'), ('medical'"
        assert has(problems_for(bad), "medicarm_advancedsyringegun", want)

    def test_keeps_the_ranged_weapon_and_status_hud(self) -> None:
        """Clearing the RangedWeapon or the StatusHUD loses the advanced gun."""
        gun = "medicarm_advancedsyringegun"
        bad = swap(ADV_GUN, "<Upgrade/>", "<Upgrade/><RangedWeapon/>")
        assert has(problems_for(bad), gun, "want one RangedWeapon")
        bad = swap(ADV_GUN, "<Upgrade/>", "<Upgrade/><StatusHUD/>")
        assert has(problems_for(bad), gun, "no StatusHUD")

    def test_grip_inside_its_sprite_and_tool_rules(self) -> None:
        """The grip must land on the 100x50 fixture sprite; tool rules apply too."""
        bad = swap(ADV_GUN, 'handle1="-3,-13.5"', 'handle1="-300,-13.5"')
        want = "outside the 100x50 sprite"
        assert has(problems_for(bad), "medicarm_advancedsyringegun", want)
        bad = swap(ADV_GUN, ' radius="0"', "")
        assert has(problems_for(bad), "medicarm_advancedsyringegun", 'radius="40"')
        bad = swap(ADV_GUN, "<PreferredContainer/>", "")
        assert has(problems_for(bad), "medicarm_advancedsyringegun",
                   "<PreferredContainer> survives")

    def test_resolve_merges_a_variant_of_a_variant(self) -> None:
        """The grandparent's elements reach the variant; cycles and gaps are caught."""
        items = {
            "a": ET.fromstring('<Item identifier="a"><X v="1"/><Y/></Item>'),
            "b": ET.fromstring('<Item identifier="b" variantof="a"><X v="2"/></Item>'),
            "c": ET.fromstring('<Item identifier="c" variantof="B"><Z/></Item>'),
        }
        result = check_xml.resolve_item("c", items)
        assert result is not None
        assert [(e.tag, e.get("v")) for e in result] == [
            ("X", "2"), ("Y", None), ("Z", None)
        ]
        assert check_xml.resolve_item("nope", items) is None
        items["a"].set("variantof", "c")
        with self.assertRaises(check_xml.MergeError):
            check_xml.resolve_item("c", items)
        items["a"].set("variantof", "gone")
        assert check_xml.resolve_item("c", items) is None


class AdvancedArmTest(unittest.TestCase):
    """Check 11: the advanced arm is the base arm plus its intended differences."""

    def test_regular_gun_in_the_advanced_arm_fails(self) -> None:
        """The advanced arm's mode 2 must be the advanced syringe gun."""
        bad = swap(ADV_ARM, ADV_SPAWN, SPAWN)
        want = f"medicarmprosthetic_advanced: spawnwithid is {SPAWN}, want {ADV_SPAWN}"
        assert has(problems_for(bad), want)

    def test_every_arm_check_runs_on_the_advanced_arm(self) -> None:
        """An arm check broken only on the advanced arm is reported for it."""
        bad = swap(ADV_ARM, hand("Left", 2), "")
        want = "medicarmprosthetic_advanced: Wearable[0] has 0 sprites for mode 2"
        assert has(problems_for(bad), want)

    def test_tint_differs_from_the_base_arm(self) -> None:
        """Both colours set, equal, and not the base arm's."""
        for tint in (
            TINT,
            'InventoryIconColor="195,205,240,255"',
            'InventoryIconColor="195,205,240,255" SpriteColor="1,2,3,255"',
        ):
            with self.subTest(tint=tint):
                bad = swap(ADV_ARM, ADV_TINT, tint)
                want = "InventoryIconColor, SpriteColor are"
                assert has(problems_for(bad), "medicarmprosthetic_advanced: ", want)

    def test_price_is_the_sum_rounded_down_and_never_sold(self) -> None:
        """Base price 700 + 310 rounded down to 1000; sold="false"; no store entry."""
        bad = swap(ADV_ARM, 'baseprice="1000"', 'baseprice="1010"')
        want = "want one Price with baseprice 1000 (medicarmprosthetic 700 + "
        assert has(problems_for(bad), want, "baseprice 1010")
        base = swap(ARM, 'baseprice="700"', 'baseprice="800"')
        assert has(problems_for(base), "want one Price with baseprice 1100")
        store = ADV_PRICE.replace(
            "/>", '><Price storeidentifier="merchantmedicaldescendants"/></Price>'
        )
        bad = swap(ADV_ARM, ADV_PRICE, store)
        want = "has a store Price entry ['merchantmedicaldescendants']"
        assert has(problems_for(bad), want)
        bad = swap(ADV_ARM, ' sold="false"', ' CanBeBought="false"')
        assert has(problems_for(bad), 'its Price needs sold="false"')

    def test_recipe_at_a_medical_fabricator_from_arm_and_gun(self) -> None:
        """Fabricator, ingredients and amounts are pinned; no requiresrecipe."""
        bad = swap(ADV_ARM, '"medicalfabricator"', '"fabricator"')
        want = "suitablefabricators is ['fabricator'], want ['medicalfabricator']"
        assert has(problems_for(bad), want)
        unlock = 'requiredtime="20" requiresrecipe="true">'
        bad = swap(ADV_ARM, 'requiredtime="20">', unlock)
        want = "medicarmprosthetic_advanced: requiresrecipe is true"
        assert has(problems_for(bad), want)
        for old, new in (
            ('<RequiredItem identifier="advancedsyringegun"/>', ""),
            ('<RequiredItem identifier="advancedsyringegun"/>',
             '<RequiredItem identifier="advancedsyringegun" amount="2"/>'),
            ('<RequiredItem identifier="advancedsyringegun"/>',
             '<RequiredItem identifier="syringegun"/>'),
        ):
            with self.subTest(new=new):
                bad = swap(ADV_ARM, old, new)
                want = "medicarmprosthetic_advanced: Fabricate takes"
                assert has(problems_for(bad), want)
        bad = swap(ADV_ARM, ADV_FAB, ADV_FAB + ADV_FAB)
        assert has(problems_for(bad), "want one Fabricate, found 2")

    def test_ingredients_and_output_must_exist(self) -> None:
        """The general reference check covers the advanced arm's recipe too."""
        bad = swap(ADV_ARM, '"advancedsyringegun"', '"advancedsyringegun2"')
        want = "medicarmprosthetic_advanced: <Fabricate> item advancedsyringegun2"
        assert has(problems_for(bad), want)
        problems = problems_for(MOD_ITEMS.replace(ARM, ""))
        want = "<Deconstruct> item medicarmprosthetic does not exist"
        assert has(problems, "medicarmprosthetic_advanced", want), problems

    def test_deconstruct_gives_one_medic_arm(self) -> None:
        """The advanced gun is not returned, and only one Medic Arm comes out."""
        output = '<Item identifier="medicarmprosthetic"/>'
        for new in (
            output + '<Item identifier="advancedsyringegun"/>',
            '<Item identifier="medicarmprosthetic" amount="2"/>',
        ):
            with self.subTest(new=new):
                bad = swap(ADV_ARM, output, new)
                want = "medicarmprosthetic_advanced: Deconstruct gives"
                assert has(problems_for(bad), want)

    def test_base_arm_changes_without_the_advanced_arm_drift(self) -> None:
        """A change to the base arm alone, or to the advanced arm alone, is drift."""
        want = "medicarmprosthetic_advanced drifted from medicarmprosthetic"
        recipe = swap(ARM, 'level="50"', 'level="60"')
        problems = problems_for(recipe)
        skill = '/Fabricate[0]/RequiredSkill[0] @level: "50" vs "60"'
        assert has(problems, want, skill)
        time = swap(ARM, 'requiredtime="20"', 'requiredtime="25"')
        assert has(problems_for(time), want, "@requiredtime")
        look = swap(ARM, hand("Right", 0), hand("Right", 0, "4,4,4,4"))
        assert has(problems_for(look), want, "/Wearable[1]/Sprite[1] @sourcerect")
        spawn = '<PreferredContainer primary="medcab" spawnprobability="1"/>'
        loot = swap(ADV_ARM, ADV_DECON, ADV_DECON + spawn)
        assert has(problems_for(loot), want, "element <PreferredContainer>")
        assert not has(problems_for(), "drifted")

    def test_diff_elements_names_the_first_difference(self) -> None:
        """Paths carry each tag's index; equal elements give None."""
        a = ET.fromstring('<I><A/><A x="1"/></I>')
        b = ET.fromstring('<I><A/><A x="2"/></I>')
        assert check_xml.diff_elements(a, b) == 'I/A[1] @x: "1" vs "2"'
        assert check_xml.diff_elements(a, copy.deepcopy(a)) is None
        c = ET.fromstring("<I><A/></I>")
        assert check_xml.diff_elements(a, c) == "I: 2 child elements vs 1"

    def test_advanced_texts_are_required(self) -> None:
        """Both new ids need a name and a description."""
        for key in ("entityname.medicarmprosthetic_advanced",
                    "entitydescription.medicarm_advancedsyringegun"):
            with self.subTest(key=key):
                text = MOD_TEXT.replace(f"<{key}>", f"<x{key}>").replace(
                    f"</{key}>", f"</x{key}>"
                )
                assert has(problems_for(text=text), f"text key {key} missing")


class LightTest(unittest.TestCase):
    """Check 12: the arm light and its tick box."""

    def test_one_light_in_each_forearm_sprite(self) -> None:
        """Exactly one light per forearm sprite, and none anywhere else."""
        two = swap(ARM, f"{LIGHT}</Sprite>", f"{LIGHT}{LIGHT}</Sprite>")
        want = "medicarmprosthetic: Wearable[0] forearm sprite has 2 LightComponents"
        assert has(problems_for(two), want)
        none = MOD_ITEMS.replace(f"{LIGHT}</Sprite>", "</Sprite>")
        problems = problems_for(none)
        for arm in ("medicarmprosthetic", "medicarmprosthetic_advanced"):
            for position in (0, 1):
                where = f"{arm}: Wearable[{position}] forearm sprite"
                assert has(problems, where, "has 0 LightComponents"), problems
        loose = swap(ARM, INTERFACE, INTERFACE + LIGHT)
        want = "medicarmprosthetic: 3 LightComponents, want one"
        assert has(problems_for(loose), want)
        lit = hand("Left", 0).replace("<Cond", LIGHT + "<Cond")
        in_hand = swap(ARM, hand("Left", 0), lit)
        assert has(problems_for(in_hand), "medicarmprosthetic: 3 LightComponents")

    def test_light_needs_no_battery_and_starts_off(self) -> None:
        """No powerconsumption, InheritParentIsActive false, not on by default."""
        for old, new, want in (
            ('range="480"', 'range="480" powerconsumption="10"', "powerconsumption"),
            (' InheritParentIsActive="false"', "", 'InheritParentIsActive="false"'),
            (
                'InheritParentIsActive="false"', 'InheritParentIsActive="true"',
                'InheritParentIsActive="false"',
            ),
            ('IsOn="false" Inherit', 'IsOn="true" Inherit', "on by default"),
        ):
            with self.subTest(new=new):
                bad = swap(ARM, old, new)
                assert has(problems_for(bad), "medicarmprosthetic: Wearable[", want)

    def test_light_is_the_flashlights_beam(self) -> None:
        """The flashlight's colour and a directional cone."""
        for old, new, want in (
            (
                'lightcolor="0.5,0.5,0.5,1.0"', 'lightcolor="1,1,1,1"',
                "lightcolor is '1,1,1,1'",
            ),
            ('lightcolor="0.5,0.5,0.5,1.0" ', "", "lightcolor is None"),
            ('directional="true"', 'directional="false"', 'needs directional="true"'),
            ('directional="true" ', "", 'needs directional="true"'),
        ):
            with self.subTest(new=new):
                bad = swap(ARM, old, new)
                assert has(problems_for(bad), "medicarmprosthetic: Wearable[", want)
        old = 'lightcolor="0.5,0.5,0.5,1.0"'
        same = MOD_ITEMS.replace(old, 'lightcolor="0.50,0.5,0.5,1"')
        assert problems_for(same) == []

    def test_light_switches_off_on_the_floor(self) -> None:
        """The OnNotContained effect must set IsOn false on This."""
        effect = '<StatusEffect type="OnNotContained" targettype="This" IsOn="false"/>'
        for new in (
            "",
            effect.replace("OnNotContained", "OnContained"),
            effect.replace('"This"', '"Character"'),
            effect.replace('IsOn="false"', 'IsOn="true"'),
        ):
            with self.subTest(new=new):
                bad = swap(ARM, effect, new)
                assert has(problems_for(bad), "a dropped arm would keep shining")

    def test_light_weaker_than_the_flashlight(self) -> None:
        """At most 60% of the installed flashlight's range; the default range counts."""
        weaker = MOD_ITEMS.replace('range="480"', 'range="479"')
        assert problems_for(weaker) == []
        bad = swap(ARM, 'range="480"', 'range="481"')
        want = "the light's range is 481, more than 60% of the flashlight's 800"
        assert has(problems_for(bad), want)
        default = swap(ARM, 'range="480" ', "")
        weak = VANILLA_ITEMS.replace('range="800"', 'range="150"')
        want = "range is 100 (the default), more than 60% of the flashlight's 150"
        assert has(problems_for(default, vanilla=weak), want)
        gone = VANILLA_ITEMS.replace('identifier="flashlight"', 'identifier="torch"')
        want = "the installed game has no flashlight light to compare with"
        assert has(problems_for(vanilla=gone), want)

    def test_one_interface_with_a_tick_box_bound_to_the_lights(self) -> None:
        """One CustomInterface, not selectable, drawn while worn, one bound TickBox."""
        assert has(problems_for(swap(ARM, INTERFACE, "")), "want one CustomInterface")
        twice = swap(ARM, INTERFACE, INTERFACE * 2)
        assert has(problems_for(twice), "want one CustomInterface (the light's tick")
        for old, new, want in (
            ('canbeselected="false"', 'canbeselected="true"', 'canbeselected="false"'),
            ('canbeselected="false" ', "", 'canbeselected="false"'),
            ('drawhudwhenequipped="true" ', "", 'drawhudwhenequipped="true"'),
            ('propertyname="IsOn" ', "", "want one TickBox bound to IsOn"),
            (TICK, TICK * 2, "want one TickBox bound to IsOn"),
            ('"LightComponent" ', '"Powered" ', 'targetitemcomponent is "Powered"'),
            ('ContinuousSignal="false" ', "", 'ContinuousSignal="false"'),
            ('text="medicarm.light"', 'text="medicarm.lamp"', '"medicarm.lamp" is not'),
            (TICK, TICK + '<Button text="x" keybind="NextFireMode"/>', "would take"),
        ):
            with self.subTest(new=new):
                bad = swap(ARM, old, new)
                assert has(problems_for(bad), "medicarmprosthetic: ", want)

    def test_tick_box_label_is_in_the_texts(self) -> None:
        """The label key must be defined by the mod's texts."""
        text = MOD_TEXT.replace("<medicarm.light>Light</medicarm.light>", "")
        problems = problems_for(text=text)
        assert has(problems, 'the TickBox label "medicarm.light" is not in the mod')

    def test_light_differences_between_the_arms_are_drift(self) -> None:
        """The drift check covers the lights and the tick box too."""
        want = "medicarmprosthetic_advanced drifted from medicarmprosthetic"
        dimmer = swap(ARM, 'range="480"', 'range="400"')
        assert has(problems_for(dimmer), want, "LightComponent[0] @range")
        frame = swap(ADV_ARM, 'relativesize="0.16,0.15"', 'relativesize="0.2,0.2"')
        assert has(problems_for(frame), want, "CustomInterface[0]/GuiFrame[0]")


class MergeTest(unittest.TestCase):
    """merge_variant reproduces IImplementsVariants.cs ReplaceElement."""

    def test_attributes_replace_case_insensitively(self) -> None:
        """A variant's scale replaces the parent's Scale under the parent's spelling."""
        result = merged('<Item Scale="0.5" a="1"/>', '<Item scale="0.43" b="2"/>')
        assert result.attrib == {"Scale": "0.43", "a": "1", "b": "2"}

    def test_children_match_by_name_and_index(self) -> None:
        """The second variant <A> merges into the parent's second <A>; rest kept."""
        result = merged(
            '<I><A n="0"><K/></A><B/><A n="1"><K/></A></I>', '<I><a/><A m="x"/><C/></I>'
        )
        assert [(e.tag, e.attrib) for e in result] == [
            ("B", {}),
            ("A", {"n": "1", "m": "x"}),
            ("C", {}),
        ]
        assert [k.tag for k in result[1]] == ["K"]

    def test_clearall_removes_and_wins_over_a_redefinition(self) -> None:
        """ClearAll removes listed elements, even one the variant also redefines."""
        result = merged(
            '<I><Body w="9"/><Price/><Price/><Keep/></I>',
            '<I><ClearAll><price/><Body/></ClearAll><Body w="1"/></I>',
        )
        assert [e.tag for e in result] == ["Keep"]

    def test_unsupported_features_raise(self) -> None:
        """<Clear> and attribute arithmetic are refused, not guessed."""
        for variant in ("<I><Clear/></I>", '<I a="*2"/>'):
            with self.subTest(variant=variant), self.assertRaises(check_xml.MergeError):
                merged('<I a="1"/>', variant)

    def test_inputs_are_not_changed(self) -> None:
        """Merging leaves the parent and the variant untouched."""
        base = ET.fromstring('<I><A x="1"/></I>')
        variant = ET.fromstring('<I><A x="2"/></I>')
        before = (ET.tostring(base), ET.tostring(variant))
        check_xml.merge_variant(base, copy.deepcopy(variant))
        assert (ET.tostring(base), ET.tostring(variant)) == before


class HelperTest(unittest.TestCase):
    """Path resolution and PNG size."""

    def test_resolve_path(self) -> None:
        """Each prefix maps to its folder; unknown packages and bare names fail."""
        game, mod, dlc = Path("g"), Path("m"), Path("d")
        packages = {"home & harbor expansion": dlc}
        resolve = check_xml.resolve_path
        assert resolve("%ModDir%/a.png", game, mod, packages) == (mod / "a.png", None)
        dlc_path = "%ModDir:Home & Harbor Expansion%/C/a.png"
        assert resolve(dlc_path, game, mod, packages) == (dlc / "C" / "a.png", None)
        content = resolve("Content/a.png", game, mod, packages)
        assert content == (game / "Content/a.png", None)
        assert resolve("%ModDir:Other%/a.png", game, mod, packages)[0] is None
        assert resolve("a.png", game, mod, packages)[0] is None

    def test_png_size(self) -> None:
        """The size comes from the IHDR chunk; other files give None."""
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp) / "a.png", Path(tmp) / "b.png"
            good.write_bytes(png(512, 384))
            bad.write_bytes(b"not a png at all, really not one")
            assert check_xml.png_size(good) == (512, 384)
            assert check_xml.png_size(bad) is None


if __name__ == "__main__":
    unittest.main()
