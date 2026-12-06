"""Check the Medic Arm content package against an installed Barotrauma.

Usage (from the repo root)::

    python tests/check_xml.py [mod_dir] [--game-dir DIR]

The install comes from ``--game-dir``, else the ``BAROTRAUMA_DIR`` environment
variable, else ``D:/Steam Library/steamapps/common/Barotrauma``. ``mod_dir``
defaults to the ``MedicArm`` folder next to this script's folder.

Checks, against the real game and Home & Harbor DLC files:

1. every mod XML file parses, every filelist content entry has a ``file`` that
   exists, the filelist registers at least one Item file, every Item file is in
   the mod folder and is checked, and the Item files are read the way the game's
   item loader reads them (root ``<Items>``, prefabs directly inside), so the
   arm and its three tools must be defined there;
2. every texture and sound path resolves (``%ModDir%`` to the mod folder,
   ``%ModDir:<package name>%`` to that DLC's folder, ``Content/...`` to the game
   folder), every sourcerect, sheetindex and sheetelementsize parses, a
   sheetindex has a usable sheetelementsize, and the area the game draws (the
   sheet cell when there is a sheetindex, else the sourcerect) fits its PNG;
3. no identifier is defined twice in the mod, none of the mod's items is an
   ``<Override>``, and none of the four ids already exists in the game or DLC;
4. every ``spawnwithid`` id, ``variantof`` base, Fabricate/Deconstruct item and
   Price ``storeidentifier`` exists (items and stores: those in the Item files
   the installed Vanilla and DLC filelists register), and every recipe entry
   names an item (a RequiredItem by identifier or tag, a Deconstruct Item by
   identifier);
5. the arm has exactly one ItemContainer whose ``spawnwithid`` is the three
   tools in mode order and whose capacity equals that count, and two Wearables
   (left forearm, then right), each with the forearm sprite and exactly one
   sprite per mode 0..N, on that Wearable's own hand and conditional on the
   SwappableProsthetic;
6. each tool, merged onto its parent the way the game merges variants, has the
   ``OnNotContained`` Remove effect, exactly one Body (any radius zeroed),
   exactly one holdable-type component (Holdable, MeleeWeapon or Throwable)
   whose slots are exactly ``RightHand,LeftHand``, no other slots attribute, and
   none of the parent's PreferredContainer, Deconstruct, Fabricate, Price,
   Quality or Upgrade;
7. the merged bone saw keeps what amputation needs (``UseInHealthInterface``
   and ``RequireAmputableLimb`` true, and a MeleeWeapon whose OnTreatment effects
   apply the ``amputation`` affliction with a positive strength), has a Body
   that covers its sprite (a melee weapon hits only with its body), and is held
   like the installed arm blade's extended blade; the merged syringe gun keeps
   its RangedWeapon and a Containable that accepts ``syringe`` after its
   exclusions; the pouch has one ItemContainer of capacity 1 that accepts a
   medicine tag and refuses tools and weapons;
8. ``medicarm_bonesaw`` is a variant of ``bonesaw``, ``medicarm_syringegun`` of
   ``syringegun`` (not the advanced one), and the pouch is no variant;
9. all four ids have non-empty name and description texts;
10. installed XML files that cannot be read, and registered Item files that are
    missing, are named in the output; the run fails when one of them is a file
    these checks need (Vanilla.xml, a DLC filelist, either prosthetics XML,
    tools.xml).

Prints one line per problem and exits with status 1 when there is any, or 2
when the install is missing.
"""

import argparse
import copy
import os
import struct
import sys
import xml.etree.ElementTree as ET
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_GAME_DIR = "D:/Steam Library/steamapps/common/Barotrauma"
DLC_NAME = "Home & Harbor Expansion"
OWN_MOD_DIR = "%ModDir%/"
ARM_ID = "medicarmprosthetic"
SAW_ID = "medicarm_bonesaw"
GUN_ID = "medicarm_syringegun"
POUCH_ID = "medicarm_pouch"
TOOLS = (SAW_ID, GUN_ID, POUCH_ID)
MOD_IDS = (ARM_ID, *TOOLS)
# The saw stays a bone saw for amputation; the advanced syringe gun is ruled out (it
# is a doctor talent item).
VARIANT_BASES = {SAW_ID: "bonesaw", GUN_ID: "syringegun"}
WEARABLE_LIMBS = ("leftforearm", "rightforearm")
# What each Wearable needs to go on as an arm prosthetic, as the DLC arms have it
# (DLC Prosthetics.xml:331, 347): the limbs it replaces, and its side's prosthetic
# slot (without it the arm can only be carried in an Any slot).
WEARABLE_PROSTHETIC = {
    "leftforearm": (["leftforearm", "lefthand"], "lefthandprosthetic"),
    "rightforearm": (["rightforearm", "righthand"], "righthandprosthetic"),
}
ONE_HANDED_SLOTS = "RightHand,LeftHand"
# Components that derive from Holdable (MeleeWeapon.cs, Throwable.cs): each one puts the
# item in a hand and carries its own slots.
HOLDABLE_TYPES = ("holdable", "meleeweapon", "throwable")
CLEARED = (
    "preferredcontainer", "deconstruct", "fabricate", "price", "quality", "upgrade"
)
# Item.ApplyTreatment (Item.cs:3806-3866) returns early unless UseInHealthInterface;
# RequireAmputableLimb makes the health UI target an amputable limb; the amputation
# itself is the component's OnTreatment StatusEffects (prosthetics.xml:176-178).
SAW_ITEM_FLAGS = ("useinhealthinterface", "requireamputablelimb")
AMPUTATION = "amputation"
SYRINGE_TAG = "syringe"
# What the medic uniforms accept (medic_gear.xml:67) and what the pouch must refuse.
MEDICINE_TAGS = ("medical", "chem")
POUCH_REFUSED = ("tool", "weapon")
# A melee weapon hits only through its body's collisions and takes its damage range
# from the body (MeleeWeapon.cs:38, 140-144). The body is centred on the sprite
# origin (Item.Draw passes the origin to body.Draw), so it must cover most of the
# saw's sprite around that point: the arm blade's 100x20 covers its 97x19 sprite.
BODY_COVER_X = 0.9
BODY_COVER_Y = 0.6
# The saw is held like the arm blade's extended blade (DLC Prosthetics.xml:283-300):
# these MeleeWeapon values must equal the merged armblade_blade's, with the game's
# defaults when absent (Holdable.cs: controlpose false, EquipRotationDegrees 90,
# EquipRotationDuration 0.15, the rest 0).
BLADE_ID = "armblade_blade"
HOLD_DEFAULTS = {
    "aimpos": "0,0",
    "holdangle": "0",
    "aimangle": "0",
    "equiprotationdegrees": "90",
    "equiprotationduration": "0.15",
    "controlpose": "false",
}
# Where the hand grips the saw sprite (pixels from its top-left): the middle of the
# ribbed grip bar at its left end (decoded sprite: the bar fills x 2-14, rows about
# 11-29; the hole of the D-shaped handle is x 15-33). A handle is relative to its
# item's own origin (the body centre), so the saw's cannot equal the blade's; the
# grip point it gives is pinned instead (handle y is up).
SAW_GRIP = (8.0, 21.0)
GRIP_TOLERANCE = 1.0
# Components whose Update passes the raw handle to AnimController.HoldItem, so the
# handle is in drawn pixels (sprite pixels times the item's scale): MeleeWeapon.Update
# (MeleeWeapon.cs:206-276) and Throwable.Update (Throwable.cs:77-163) never call
# Holdable.Update, the only place that multiplies the handle by item.Scale
# (Holdable.cs:1721-1722); HoldItem applies no scale (AnimController.cs:556-558).
UNSCALED_HANDLES = ("meleeweapon", "throwable")
PATH_ATTRIBUTES = ("texture", "file")
RECT_ATTRIBUTES = (("sourcerect", 4), ("sheetindex", 2), ("sheetelementsize", 2))
# Installed files the checks cannot do without (Vanilla.xml and the DLC filelist
# register the Item files; the DLC's Prosthetics.xml and the game's prosthetics.xml
# hold the arm art and the bone saw; tools.xml the syringe gun).
NEEDED_FILES = ("vanilla.xml", "filelist.xml", "prosthetics.xml", "tools.xml")
VANILLA_FILELIST = "Content/ContentPackages/Vanilla.xml"  # ContentPackageManager.cs:23
# Filelist children that are not content files (ContentPackage.cs:634-647).
NOT_CONTENT_FILES = ("Dependency", "FileGroup")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PARSE_ERRORS = (ET.ParseError, OSError, UnicodeDecodeError)


class MergeError(Exception):
    """A variant uses a merge feature this checker does not reproduce."""


@dataclass
class GameIndex:
    """Item definitions and stores of the game and DLCs, and where each DLC lives."""

    items: dict[str, ET.Element] = field(default_factory=dict)
    packages: dict[str, Path] = field(default_factory=dict)
    stores: set[str] = field(default_factory=set)
    unreadable: list[tuple[Path, str]] = field(default_factory=list)


def parse_xml(path: Path) -> ET.Element:
    """Parse one XML file, tolerating a UTF-8 byte order mark.

    Args:
        path: The file to parse.

    Returns:
        The root element.

    Raises:
        ET.ParseError: The file is not well-formed XML.
        OSError: The file cannot be read.
    """
    return ET.fromstring(path.read_text(encoding="utf-8-sig"))


def attr(element: ET.Element, name: str) -> str | None:
    """Return an attribute value looked up case-insensitively, or None."""
    lowered = name.lower()
    for key, value in element.attrib.items():
        if key.lower() == lowered:
            return value
    return None


def set_attr(element: ET.Element, name: str, value: str) -> None:
    """Set an attribute, reusing the existing key's spelling when there is one."""
    lowered = name.lower()
    for key in element.attrib:
        if key.lower() == lowered:
            element.set(key, value)
            return
    element.set(name, value)


def children(element: ET.Element, name: str) -> list[ET.Element]:
    """Return the direct children with the given tag, compared case-insensitively."""
    return [child for child in element if child.tag.lower() == name.lower()]


def split_list(value: str | None) -> list[str]:
    """Split a comma-separated XML list into lower-case entries."""
    if not value:
        return []
    return [part.strip().lower() for part in value.split(",") if part.strip()]


def loaded_prefabs(root: ET.Element) -> Iterator[tuple[ET.Element, bool]]:
    """Yield (element, overriding) for each item prefab the game builds from a file.

    Mirrors GenericPrefabFile.LoadFromXElement with ItemFile's names
    (GenericPrefabFile.cs:76-124, ItemFile.cs:10-11): an ``<Override>`` loads its
    children as overrides, ``<Clear>`` loads nothing, ``<Items>`` loads its
    children, and any other element is one item prefab, nested elements and all.
    So a file whose root is, say, ``<ItemDefinitions>`` defines one prefab of that
    name and none of the items inside it.

    Args:
        root: The root element of an Item file.
    """
    pending = [(root, False)]
    while pending:
        element, overriding = pending.pop(0)
        name = element.tag.lower()
        if name == "override":
            pending[0:0] = [(child, True) for child in element]
        elif name == "items":
            pending[0:0] = [(child, overriding) for child in element]
        elif name != "clear":
            yield element, overriding


def build_game_index(game_dir: Path) -> GameIndex:
    """Index the item definitions and stores of the game and its DLCs.

    Reads the Item files that the installed Vanilla filelist
    (``Content/ContentPackages/Vanilla.xml``) and each DLC filelist register, as
    the game loads them, not every XML file on disk (an unregistered file, such as
    an item assembly, defines no items).

    Args:
        game_dir: The Barotrauma install folder (holds ``Content`` and ``DLC``).

    Returns:
        The index. Files that do not parse, and registered Item files that are
        missing, are skipped and listed in ``unreadable``. The first definition of
        an identifier wins (vanilla, then DLCs in name order). ``stores`` holds
        every ``storeidentifier`` the item prices name.
    """
    index = GameIndex()
    packages: list[tuple[ET.Element, Path]] = []
    vanilla = game_dir / VANILLA_FILELIST
    dlc_filelists = sorted((game_dir / "DLC").glob("*/filelist.xml"))
    filelists = [(vanilla, game_dir)] + [(path, path.parent) for path in dlc_filelists]
    for filelist, folder in filelists:
        if not filelist.is_file():
            index.unreadable.append((filelist, "missing"))
            continue
        try:
            root = parse_xml(filelist)
        except PARSE_ERRORS as err:
            index.unreadable.append((filelist, str(err)))
            continue
        name = attr(root, "name")
        if filelist != vanilla and name:
            index.packages[name.lower()] = folder
        packages.append((root, folder))
    for root, folder in packages:
        for entry in children(root, "Item"):
            value = attr(entry, "file")
            if value is None:
                continue
            path, _ = resolve_path(value, game_dir, folder, index.packages)
            if path is None or not path.is_file():
                index.unreadable.append(
                    (path or folder / value, "registered Item file is missing")
                )
                continue
            try:
                item_root = parse_xml(path)
            except PARSE_ERRORS as err:
                index.unreadable.append((path, str(err)))
                continue
            # The loader's rule, so prefabs named after their type (<Bandage>,
            # medical.xml) count as well as <Item>.
            for item, _ in loaded_prefabs(item_root):
                identifier = attr(item, "identifier")
                if identifier:
                    index.items.setdefault(identifier.lower(), item)
            index.stores.update(store_ids(item_root))
    return index


def store_ids(root: ET.Element) -> Iterator[str]:
    """Yield the lower-case ``storeidentifier`` of every ``<Price>`` under ``root``."""
    for element in root.iter():
        if element.tag.lower() == "price":
            store = attr(element, "storeidentifier")
            if store:
                yield store.lower()


def is_needed_file(path: Path) -> bool:
    """Tell whether the checks cannot run properly without this installed file."""
    return path.name.lower() in NEEDED_FILES


def resolve_path(
    value: str, game_dir: Path, mod_dir: Path, packages: dict[str, Path]
) -> tuple[Path | None, str | None]:
    """Return where a content path points, or (None, reason) when it cannot.

    Args:
        value: The attribute value as the game reads it (entities decoded).
        game_dir: The Barotrauma install folder.
        mod_dir: This mod's folder.
        packages: Package name (lower case) to folder, from the game index.

    Returns:
        (path, None) on success, else (None, a short reason).
    """
    lowered = value.lower()
    if lowered.startswith(OWN_MOD_DIR.lower()):
        return mod_dir / value[len(OWN_MOD_DIR) :], None
    if lowered.startswith("%moddir:"):
        end = value.find("%", len("%moddir:"))
        if end < 0:
            return None, "has an unterminated %ModDir:...% prefix"
        name = value[len("%moddir:") : end]
        folder = packages.get(name.lower())
        if folder is None:
            return None, f'names package "{name}", which is not installed'
        return folder / value[end + 1 :].lstrip("/\\"), None
    if "/" not in value and "\\" not in value:
        return None, "is a bare file name; use a Content/ or %ModDir%/ path"
    return game_dir / value, None


def png_size(path: Path) -> tuple[int, int] | None:
    """Read (width, height) from a PNG header, or None when it is not a PNG."""
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or not header.startswith(PNG_SIGNATURE):
        return None
    if header[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def parse_ints(value: str | None, count: int) -> list[int] | None:
    """Parse ``count`` comma-separated integers, or return None."""
    if value is None:
        return None
    parts = [part.strip() for part in value.split(",")]
    if len(parts) != count:
        return None
    try:
        return [int(float(part)) for part in parts]
    except ValueError:
        return None


def texture_rect(element: ET.Element) -> tuple[str, list[int]] | None:
    """Return (description, [x, y, w, h]) of the texture area the game draws.

    Mirrors Sprite.cs:144-155: with a ``sheetindex`` the sheet cell replaces the
    ``sourcerect``. None when that area does not parse (reported elsewhere).
    """
    if attr(element, "sheetindex") is not None:
        size = parse_ints(attr(element, "sheetelementsize"), 2)
        cell = parse_ints(attr(element, "sheetindex"), 2)
        if size is None or cell is None:
            return None
        rect = [cell[0] * size[0], cell[1] * size[1], size[0], size[1]]
        return f'sheetindex="{attr(element, "sheetindex")}"', rect
    rect = parse_ints(attr(element, "sourcerect"), 4)
    if rect is not None:
        return f'sourcerect="{attr(element, "sourcerect")}"', rect
    return None


def check_paths(
    root: ET.Element, source: str, game_dir: Path, mod_dir: Path, index: GameIndex
) -> Iterator[str]:
    """Yield a problem for each path that does not resolve or rect that does not fit."""
    for element in root.iter():
        for name, count in RECT_ATTRIBUTES:
            value = attr(element, name)
            if value is not None and parse_ints(value, count) is None:
                yield (
                    f'{source}: <{element.tag} {name}="{value}"> does not parse '
                    f"as {count} numbers"
                )
        sheet_index = attr(element, "sheetindex")
        if sheet_index is not None:
            size = parse_ints(attr(element, "sheetelementsize"), 2)
            if size is None or size[0] <= 0 or size[1] <= 0:
                yield (
                    f'{source}: <{element.tag} sheetindex="{sheet_index}"> has no '
                    "usable sheetelementsize (the game draws a cell of that size, "
                    "Sprite.cs:150-155)"
                )
        for name in PATH_ATTRIBUTES:
            value = attr(element, name)
            if value is None:
                continue
            where = f'{source}: <{element.tag} {name}="{value}">'
            target, reason = resolve_path(value, game_dir, mod_dir, index.packages)
            if target is None:
                yield f"{where} {reason}"
                continue
            if not target.is_file():
                yield f"{where} not found at {target}"
                continue
            if name != "texture" or target.suffix.lower() != ".png":
                continue
            area = texture_rect(element)
            if area is None:
                continue
            size = png_size(target)
            if size is None:
                yield f"{where} is not a readable PNG"
                continue
            label, (x, y, w, h) = area
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > size[0] or y + h > size[1]:
                yield (
                    f"{where} {label} does not fit inside the "
                    f"{size[0]}x{size[1]} texture"
                )


# Variant merge -------------------------------------------------------------------
# A port of VariantExtensions.CreateVariantXML / ReplaceElement
# (Barotrauma Prefabs/IImplementsVariants.cs:48-141): variant attributes replace
# the parent's (case-insensitive names, :143-150); a variant child matches the
# parent child with the same name and the same index among same-named siblings
# (:72-125) and merges into it recursively, keeping the parent child's own
# children; an empty variant child deletes its match (:110-115); <ClearAll>
# removes every parent child with a listed name (:63-70, :85-92), applied after
# the merges (:135); unmatched variant children are appended (:127-130).
# Not reproduced: <Clear>, and "*x" / "+x" attribute arithmetic (raise MergeError).


def merge_variant(base: ET.Element, variant: ET.Element) -> ET.Element:
    """Return the item element the game builds for ``variant`` of ``base``.

    Args:
        base: The parent item definition.
        variant: The variant item definition.

    Returns:
        A new element; neither argument is changed.

    Raises:
        MergeError: The variant uses ``<Clear>`` or attribute arithmetic.
    """
    result = copy.deepcopy(base)
    _replace_element(result, variant)
    return result


def _replace_element(element: ET.Element, replacement: ET.Element) -> None:
    """Merge ``replacement`` into ``element`` in place (see the block comment)."""
    for key, value in replacement.attrib.items():
        if value.startswith(("*", "+")):
            raise MergeError(f'attribute arithmetic {key}="{value}" is not reproduced')
        set_attr(element, key, value)
    names_to_clear = {
        listed.tag.lower()
        for sub in replacement
        if sub.tag.lower() == "clearall"
        for listed in sub
    }
    to_remove: list[ET.Element] = []
    for sub in replacement:
        name = sub.tag.lower()
        if name == "clear":
            raise MergeError("<Clear> is not reproduced")
        if name == "clearall":
            for existing in element:
                if existing.tag.lower() in names_to_clear and not any(
                    existing is e for e in to_remove
                ):
                    to_remove.append(existing)
            continue
        same_named = [e for e in replacement if e.tag.lower() == name]
        index = next(i for i, e in enumerate(same_named) if e is sub)
        position = 0
        matched = False
        for existing in list(element):
            if existing.tag.lower() != name:
                continue
            if position == index:
                if not sub.attrib and len(sub) == 0:
                    to_remove.append(existing)
                else:
                    _replace_element(existing, sub)
                matched = True
                break
            position += 1
        if not matched:
            element.append(copy.deepcopy(sub))
    for existing in to_remove:
        if any(existing is e for e in element):
            element.remove(existing)


# Arm checks --------------------------------------------------------------------


def mode_conditional(sprite: ET.Element) -> ET.Element | None:
    """Return a Wearable sprite's first Conditional with a ``mode``, or None."""
    for conditional in children(sprite, "Conditional"):
        if attr(conditional, "mode") is not None:
            return conditional
    return None


def sprite_mode(sprite: ET.Element) -> int | None:
    """Return the SwappableProsthetic mode a Wearable sprite is shown in, or None."""
    conditional = mode_conditional(sprite)
    if conditional is None:
        return None
    try:
        return int(attr(conditional, "mode") or "")
    except ValueError:
        return None


def check_arm(arm: ET.Element, label: str) -> Iterator[str]:
    """Yield problems for check (5): one container, capacity, Wearables and modes.

    Args:
        arm: The mod's arm item.
        label: How to name the arm in messages.
    """
    containers = children(arm, "ItemContainer")
    if len(containers) != 1:
        # SwappableProsthetic takes every contained item of every ItemContainer as a
        # tool (Item.cs:1153-1175), so a second container would add modes.
        yield f"{label}: expected exactly one ItemContainer, found {len(containers)}"
        return
    ids = split_list(attr(containers[0], "spawnwithid"))
    if ids != list(TOOLS):
        # Mode N is the N-th contained tool (SwappableProsthetic.cs:32, 203-252).
        yield (
            f"{label}: spawnwithid is {','.join(ids)}, want {','.join(TOOLS)} "
            "(the three tools in mode order, each once)"
        )
    capacity = attr(containers[0], "capacity")
    if capacity != str(len(ids)):
        yield f"{label}: capacity {capacity} but {len(ids)} spawnwithid ids"
    wearables = children(arm, "Wearable")
    limbs = [(attr(w, "limbtype") or "").lower() for w in wearables]
    if tuple(limbs) != WEARABLE_LIMBS:
        yield f"{label}: Wearable limbtypes are {limbs}, want {list(WEARABLE_LIMBS)}"
    swappables = children(arm, "SwappableProsthetic")
    if len(swappables) != 1:
        # Without it the arm never switches tools (SwappableProsthetic.cs).
        yield f"{label}: want one SwappableProsthetic, found {len(swappables)}"
    for position, (wearable, limb) in enumerate(zip(wearables, limbs)):
        if limb not in WEARABLE_PROSTHETIC:
            continue
        replaces, slot = WEARABLE_PROSTHETIC[limb]
        found = split_list(attr(wearable, "prostheticslimbtypes"))
        if found != replaces:
            yield (
                f"{label}: Wearable[{position}] prostheticslimbtypes is {found}, "
                f"want {replaces}"
            )
        slots = split_list(attr(wearable, "slots"))
        if slot not in slots:
            yield (
                f"{label}: Wearable[{position}] slots {slots} lack {slot}, so the arm "
                "cannot be worn as a prosthetic"
            )
    for position, wearable in enumerate(wearables):
        sprites = children(wearable, "Sprite")
        modes = [sprite_mode(s) for s in sprites]
        forearms = [
            s for s, m in zip(sprites, modes)
            if m is None and (attr(s, "limb") or "").lower() == limbs[position]
        ]
        if len(forearms) != 1:
            yield (
                f"{label}: Wearable[{position}] has {len(forearms)} forearm sprites "
                "without a mode, want 1"
            )
        for mode in range(len(ids) + 1):
            if modes.count(mode) != 1:
                yield (
                    f"{label}: Wearable[{position}] has {modes.count(mode)} sprites "
                    f"for mode {mode}, want 1"
                )
        hand = limbs[position].replace("forearm", "hand")
        for sprite, mode in zip(sprites, modes):
            if mode is None:
                continue
            if (attr(sprite, "limb") or "").lower() != hand:
                yield (
                    f"{label}: Wearable[{position}] mode {mode} sprite is on limb "
                    f"{attr(sprite, 'limb')}, want {hand}"
                )
            conditional = mode_conditional(sprite)
            target = None
            if conditional is not None:
                target = attr(conditional, "targetitemcomponent")
            if (target or "").lower() != "swappableprosthetic":
                yield (
                    f"{label}: Wearable[{position}] mode {mode} sprite's Conditional "
                    f'has targetitemcomponent="{target}", want SwappableProsthetic'
                )
        extra = len(sprites) - len(forearms) - sum(
            1 for m in modes if m is not None and 0 <= m <= len(ids)
        )
        if extra:
            yield (
                f"{label}: Wearable[{position}] has {extra} sprite(s) that are neither "
                f"the forearm nor a mode 0..{len(ids)} hand sprite"
            )


# Tool checks -------------------------------------------------------------------


def has_remove_on_not_contained(item: ET.Element) -> bool:
    """Tell whether an item removes itself when it is not in a container."""
    for component in children(item, "ItemComponent"):
        for effect in children(component, "StatusEffect"):
            if (attr(effect, "type") or "").lower() != "onnotcontained":
                continue
            if (attr(effect, "targettype") or "").lower() != "this":
                continue
            if children(effect, "Remove"):
                return True
    return False


def check_tool(merged: ET.Element, label: str) -> Iterator[str]:
    """Yield problems for check (6) on a tool merged onto its parent."""
    if not has_remove_on_not_contained(merged):
        yield f"{label}: no OnNotContained StatusEffect with <Remove/> on This"
    bodies = children(merged, "Body")
    if len(bodies) != 1:
        # Holdable.Equip and AnimController.HoldItem return early without a body
        # (Holdable.cs:723-731), so the tool would not be placed in the hand.
        yield (
            f"{label}: want one Body, found {len(bodies)} (a held item without one "
            "is not placed in the hand)"
        )
    for body in bodies:
        radius = attr(body, "radius")
        if radius is not None and radius != "0":
            yield (
                f'{label}: merged Body keeps radius="{radius}"; zero it '
                '(radius="0"), or the box becomes a capsule'
            )
    holdables = [c for c in merged if c.tag.lower() in HOLDABLE_TYPES]
    found = [(c.tag, attr(c, "slots")) for c in holdables]
    if len(holdables) != 1 or attr(holdables[0], "slots") != ONE_HANDED_SLOTS:
        yield (
            f"{label}: want exactly one Holdable, MeleeWeapon or Throwable with "
            f"slots={ONE_HANDED_SLOTS}, found {found}"
        )
    if len(holdables) == 1:
        grip = grip_point(merged, holdables[0])
        frame = sprite_frame(merged)
        if grip is not None and frame is not None and not (
            0 <= grip[0] <= frame[0] and 0 <= grip[1] <= frame[1]
        ):
            yield (
                f"{label}: the hand grips sprite point ({grip[0]:g}, {grip[1]:g}), "
                f"outside the {frame[0]:g}x{frame[1]:g} sprite (check the handle's "
                "units: a MeleeWeapon's is in drawn pixels, a Holdable's in sprite "
                "pixels)"
            )
    for component in merged:
        slots = attr(component, "slots")
        if slots is not None and slots != ONE_HANDED_SLOTS:
            yield f'{label}: <{component.tag} slots="{slots}"> survives the merge'
    yield from check_contained_requirements(merged, label)
    for name in CLEARED:
        for leftover in children(merged, name):
            yield (
                f"{label}: the parent's <{leftover.tag}> survives; "
                "list it in ClearAll"
            )


def check_contained_requirements(merged: ET.Element, label: str) -> Iterator[str]:
    """Yield a problem for a contained-item requirement the tool cannot hold.

    A component with ``<RequiredItems type="Contained">`` works only with such an
    item inside (ItemComponent.cs:845); the tool's own
    Containables, exclusions removed, must accept at least one of them.
    """
    takes = {item for c in children(merged, "ItemContainer") for item in accepted(c)}
    for component in merged:
        for required in component:
            if required.tag.lower() not in ("requireditems", "requireditem"):
                continue
            if (attr(required, "type") or "").lower() != "contained":
                continue
            if is_true(attr(required, "optional")):
                continue
            wants = split_list(attr(required, "items") or attr(required, "identifiers"))
            if not set(wants) & takes:
                yield (
                    f"{label}: <{component.tag}> needs a contained {wants}, but the "
                    f"tool's containers accept only {sorted(takes)}"
                )


def is_true(value: str | None) -> bool:
    """Tell whether an XML boolean attribute is true."""
    return (value or "").strip().lower() == "true"


def check_saw(merged: ET.Element, label: str) -> Iterator[str]:
    """Yield problems unless the merged saw keeps what amputation needs (check 7)."""
    for flag in SAW_ITEM_FLAGS:
        if not is_true(attr(merged, flag)):
            yield f'{label}: item attribute {flag} is "{attr(merged, flag)}", want true'
    weapons = children(merged, "MeleeWeapon")
    if len(weapons) != 1:
        yield (
            f"{label}: want one MeleeWeapon (it carries the amputation), "
            f"found {len(weapons)}"
        )
        return
    strengths = [
        parse_float(attr(affliction, "strength") or attr(affliction, "amount"))
        for effect in children(weapons[0], "StatusEffect")
        if (attr(effect, "type") or "").lower() == "ontreatment"
        for affliction in children(effect, "Affliction")
        if (attr(affliction, "identifier") or "").lower() == AMPUTATION
    ]
    if not strengths:
        yield (
            f"{label}: the MeleeWeapon has no OnTreatment StatusEffect applying "
            f"the {AMPUTATION} affliction"
        )
    elif not any(s is not None and s > 0 for s in strengths):
        yield (
            f"{label}: the MeleeWeapon's OnTreatment {AMPUTATION} has strength "
            f"{strengths}, want a positive strength"
        )
    yield from check_saw_body(merged, label)


def parse_float(value: str | None) -> float | None:
    """Parse one number, or return None."""
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_vector(value: str | None) -> tuple[float, float] | None:
    """Parse an "x,y" pair of numbers, or return None."""
    parts = (value or "").split(",")
    if len(parts) != 2:
        return None
    x, y = parse_float(parts[0].strip()), parse_float(parts[1].strip())
    return None if x is None or y is None else (x, y)


def sprite_frame(item: ET.Element) -> tuple[float, float, float, float] | None:
    """Return (width, height, origin_x, origin_y) of an item's sprite in pixels."""
    sprites = children(item, "Sprite")
    if not sprites:
        return None
    rect = parse_ints(attr(sprites[0], "sourcerect"), 4)
    origin = parse_vector(attr(sprites[0], "origin") or "0.5,0.5")
    if rect is None or origin is None or rect[2] <= 0 or rect[3] <= 0:
        return None
    return rect[2], rect[3], origin[0] * rect[2], origin[1] * rect[3]


def grip_point(item: ET.Element, component: ET.Element) -> tuple[float, float] | None:
    """Return the sprite pixel the hand holds: the origin plus handle1, y up.

    A Holdable's handle is in sprite pixels (the game scales it by the item's
    scale); a MeleeWeapon's or Throwable's is in drawn pixels and is divided by the
    item's scale here (see UNSCALED_HANDLES). None when something does not parse.
    """
    frame = sprite_frame(item)
    handle = parse_vector(attr(component, "handle1") or "0,0")
    scale = parse_float(attr(item, "scale") or "1")
    if frame is None or handle is None or not scale:
        return None
    if component.tag.lower() in UNSCALED_HANDLES:
        handle = (handle[0] / scale, handle[1] / scale)
    return frame[2] + handle[0], frame[3] - handle[1]


def overlap(low: float, high: float, length: float) -> float:
    """Return the share of [0, length] that [low, high] covers."""
    return max(0.0, min(high, length) - max(low, 0.0)) / length


def check_saw_body(merged: ET.Element, label: str) -> Iterator[str]:
    """Yield a problem unless the saw's Body covers its sprite around the origin."""
    frame = sprite_frame(merged)
    bodies = children(merged, "Body")
    if frame is None or len(bodies) != 1:
        yield f"{label}: cannot read the saw's sprite and one Body to compare them"
        return
    width, height, origin_x, origin_y = frame
    body_w = parse_float(attr(bodies[0], "width")) or 0.0
    body_h = parse_float(attr(bodies[0], "height")) or 0.0
    cover_x = overlap(origin_x - body_w / 2, origin_x + body_w / 2, width)
    cover_y = overlap(origin_y - body_h / 2, origin_y + body_h / 2, height)
    if cover_x < BODY_COVER_X or cover_y < BODY_COVER_Y:
        yield (
            f"{label}: the Body {body_w:g}x{body_h:g}, centred on the sprite origin, "
            f"covers {cover_x:.0%} of the saw's length and {cover_y:.0%} of its "
            f"height, want at least {BODY_COVER_X:.0%} and {BODY_COVER_Y:.0%} (a "
            "melee weapon hits only with its body, MeleeWeapon.cs:140-144)"
        )


def hold_value(weapon: ET.Element, name: str) -> object:
    """Return a MeleeWeapon holding value, with the game's default, for comparing."""
    value = attr(weapon, name) or HOLD_DEFAULTS[name]
    if name == "controlpose":
        return is_true(value)
    if name == "aimpos":
        return parse_vector(value)
    return parse_float(value)


def check_saw_hold(saw: ET.Element, blade: ET.Element, label: str) -> Iterator[str]:
    """Yield problems where the merged saw is not held like the merged arm blade.

    Args:
        saw: ``medicarm_bonesaw`` merged onto ``bonesaw``.
        blade: The installed ``armblade_blade`` merged onto its parent.
        label: How to name the saw in messages.
    """
    saw_weapons = children(saw, "MeleeWeapon")
    blade_weapons = children(blade, "MeleeWeapon")
    if len(saw_weapons) != 1 or len(blade_weapons) != 1:
        yield f"{label}: cannot compare the MeleeWeapon with {BLADE_ID}'s"
        return
    for name in HOLD_DEFAULTS:
        mine = hold_value(saw_weapons[0], name)
        theirs = hold_value(blade_weapons[0], name)
        if mine != theirs:
            yield (
                f"{label}: MeleeWeapon {name} is {mine}, the arm blade's "
                f"({BLADE_ID}) is {theirs}"
            )
    handle1 = parse_vector(attr(saw_weapons[0], "handle1"))
    handle2 = parse_vector(attr(saw_weapons[0], "handle2")) or handle1
    grip = grip_point(saw, saw_weapons[0])
    if handle1 is None or grip is None or handle2 != handle1:
        yield f"{label}: want handle1, handle2 equal to it, and a readable sprite"
        return
    if max(abs(grip[0] - SAW_GRIP[0]), abs(grip[1] - SAW_GRIP[1])) > GRIP_TOLERANCE:
        yield (
            f"{label}: the hand grips sprite point ({grip[0]:.3g}, {grip[1]:.3g}), "
            f"want the middle of the grip {SAW_GRIP} (origin plus handle1 divided by "
            "the item's scale, y up: a MeleeWeapon's handle is in drawn pixels)"
        )


def excluded_items(containable: ET.Element) -> list[str]:
    """Return a Containable's excluded tags or ids (RelatedItem.cs:260-268)."""
    for name in (
        "excludeditems", "excludeditem", "excludedidentifiers", "excludedtags",
        "excludedidentifier", "excludedtag",
    ):
        value = attr(containable, name)
        if value is not None:
            return split_list(value)
    return []


def accepted(container: ET.Element) -> list[str]:
    """Return what a container's Containables accept, their exclusions removed.

    A Containable's exclusions win over its ``items`` (RelatedItem.cs:172-194).
    """
    out: list[str] = []
    for containable in children(container, "Containable"):
        excluded = set(excluded_items(containable))
        items = split_list(attr(containable, "items"))
        out.extend(item for item in items if item not in excluded)
    return out


def check_gun(merged: ET.Element, label: str) -> Iterator[str]:
    """Yield problems unless the merged syringe gun can still be loaded and fired."""
    weapons = children(merged, "RangedWeapon")
    if len(weapons) != 1:
        yield f"{label}: want one RangedWeapon, found {len(weapons)}"
    containers = children(merged, "ItemContainer")
    if not any(SYRINGE_TAG in accepted(c) for c in containers):
        yield (
            f"{label}: no ItemContainer whose Containable accepts {SYRINGE_TAG} "
            f"(found {[accepted(c) for c in containers]})"
        )


def check_pouch(merged: ET.Element, label: str) -> Iterator[str]:
    """Yield problems unless the pouch holds one stack of medicine and nothing else."""
    containers = children(merged, "ItemContainer")
    if len(containers) != 1:
        yield f"{label}: want one ItemContainer, found {len(containers)}"
        return
    capacity = attr(containers[0], "capacity")
    if capacity != "1":
        yield f'{label}: ItemContainer capacity is "{capacity}", want "1"'
    containables = children(containers[0], "Containable")
    if not containables:
        yield f"{label}: the ItemContainer has no Containable"
        return
    # The slot must be reachable while the pouch is in the hand: not locked, shown,
    # and taking items by drag and drop (ItemContainer.cs:115-127, 248).
    for name, unwanted in (("locked", "true"), ("drawinventory", "false"),
                           ("allowdraganddrop", "false")):
        value = (attr(containers[0], name) or "").strip().lower()
        if value == unwanted:
            yield f'{label}: ItemContainer {name}="{value}" keeps medicine out'
    takes = accepted(containers[0])
    if not set(takes) & set(MEDICINE_TAGS):
        yield f"{label}: the pouch accepts {takes}, want one of {list(MEDICINE_TAGS)}"
    for containable in containables:
        excluded = excluded_items(containable)
        missing = [tag for tag in POUCH_REFUSED if tag not in excluded]
        if missing:
            yield f"{label}: a Containable does not exclude {missing}"


TOOL_CHECKS = {SAW_ID: check_saw, GUN_ID: check_gun, POUCH_ID: check_pouch}


# Package -----------------------------------------------------------------------


def check_package(game_dir: Path, mod_dir: Path, index: GameIndex) -> list[str]:
    """Run every check on the mod folder and return the problems found.

    Args:
        game_dir: The Barotrauma install folder.
        mod_dir: The content package folder (holds filelist.xml).
        index: The game index from :func:`build_game_index`.

    Returns:
        One message per problem, without duplicates; empty when the package is clean.
    """
    problems: list[str] = []
    for path, err in index.unreadable:
        if is_needed_file(path):
            problems.append(
                f"{path}: the checks need this installed file, but it does not "
                f"parse: {err}"
            )
    parsed: dict[Path, ET.Element] = {}
    for path in sorted(mod_dir.rglob("*.xml")):
        try:
            parsed[path] = parse_xml(path)
        except PARSE_ERRORS as err:
            problems.append(f"{path}: does not parse: {err}")

    filelist = parsed.get(mod_dir / "filelist.xml")
    if filelist is None:
        problems.append(f"{mod_dir / 'filelist.xml'}: missing or unreadable")
        return problems

    item_files: list[Path] = []
    mod_keys: set[str] = set()
    for element in filelist:
        if element.tag in NOT_CONTENT_FILES:
            continue
        value = attr(element, "file")
        if value is None:
            # ContentFile.CreateFromXElement refuses it (ContentFile.cs:119-123).
            problems.append(
                f"filelist.xml: <{element.tag}> has no file attribute; the game "
                "refuses it"
            )
            continue
        target, _ = resolve_path(value, game_dir, mod_dir, index.packages)
        if target is None or not target.is_file():
            problems.append(
                f'filelist.xml: <{element.tag} file="{value}"> does not exist'
            )
        elif element.tag.lower() == "item":
            item_files.append(target)
        elif element.tag.lower() == "text" and target in parsed:
            # An empty text counts as missing: the game would show nothing.
            mod_keys.update(
                child.tag.lower()
                for child in parsed[target]
                if (child.text or "").strip()
            )

    if not item_files:
        problems.append("filelist.xml: registers no Item file")
    roots: list[tuple[str, ET.Element]] = []
    for path in item_files:
        if not path.resolve().is_relative_to(mod_dir.resolve()):
            problems.append(
                f"filelist.xml: Item file {path} is outside the mod folder, so it is "
                "not checked"
            )
        elif path not in parsed:
            problems.append(
                f"filelist.xml: Item file {path.relative_to(mod_dir).as_posix()} was "
                "not checked (it did not parse as XML)"
            )
        else:
            roots.append((path.relative_to(mod_dir).as_posix(), parsed[path]))
    problems.extend(check_items(roots, game_dir, mod_dir, index, mod_keys))
    return list(dict.fromkeys(problems))


def check_items(
    roots: Sequence[tuple[str, ET.Element]],
    game_dir: Path,
    mod_dir: Path,
    index: GameIndex,
    mod_keys: set[str],
) -> Iterator[str]:
    """Yield the problems in the mod's registered item files.

    Args:
        roots: (mod-relative file name, root element) of each Item file the
            filelist registers.
        game_dir: The Barotrauma install folder.
        mod_dir: The content package folder.
        index: The game index.
        mod_keys: The text keys the mod's Text files define.
    """
    defined: dict[str, tuple[str, ET.Element]] = {}
    for source, root in roots:
        yield from check_paths(root, source, game_dir, mod_dir, index)
        for item, overriding in loaded_prefabs(root):
            identifier = (attr(item, "identifier") or item.tag).lower()
            if overriding:
                yield (
                    f"{source}: {identifier} is an <Override>; this mod adds new "
                    "items and overrides nothing"
                )
            if identifier in defined:
                yield (
                    f"{source}: identifier {identifier} is defined more than once "
                    f"(first in {defined[identifier][0]})"
                )
                continue
            defined[identifier] = (source, item)
    known = set(index.items) | set(defined)

    for identifier in MOD_IDS:
        if identifier not in defined:
            yield (
                f"{identifier} is not defined in an Item file registered in "
                "filelist.xml"
            )

    for identifier, (source, item) in defined.items():
        if identifier in index.items:
            yield f"{source}: identifier {identifier} collides with a game or DLC item"
        base = attr(item, "variantof")
        if base is not None and base.lower() not in known:
            yield f"{source}: {identifier}: variantof base {base} does not exist"
        for container in children(item, "ItemContainer"):
            for spawn in split_list(attr(container, "spawnwithid")):
                if spawn not in known:
                    yield f"{source}: {identifier}: spawnwithid {spawn} does not exist"
        for tag, entry in (("fabricate", "requireditem"), ("deconstruct", "item")):
            for recipe in children(item, tag):
                for ref in children(recipe, entry):
                    ref_id = (attr(ref, "identifier") or "").lower()
                    # The game skips such an entry with an error (ItemPrefab.cs:313-319,
                    # 1368-1373); only a RequiredItem may name a tag instead.
                    by_tag = tag == "fabricate" and bool(attr(ref, "tag"))
                    if not ref_id and not by_tag:
                        want = "identifier"
                        if tag == "fabricate":
                            want = "identifier or tag"
                        yield (
                            f"{source}: {identifier}: a <{recipe.tag}> <{ref.tag}> has "
                            f"no {want}"
                        )
                    if ref_id and ref_id not in known:
                        yield (
                            f"{source}: {identifier}: <{recipe.tag}> item "
                            f"{ref_id} does not exist"
                        )
        for store in store_ids(item):
            if store not in index.stores:
                yield (
                    f"{source}: {identifier}: storeidentifier {store} is not a store "
                    "the game or DLC sells from"
                )
        for key in (f"entityname.{identifier}", f"entitydescription.{identifier}"):
            if key not in mod_keys:
                yield (
                    f"{source}: {identifier}: text key {key} missing from the "
                    "mod's texts"
                )

    if ARM_ID in defined:
        source, arm = defined[ARM_ID]
        yield from check_arm(arm, f"{source}: {ARM_ID}")

    for tool in TOOLS:
        if tool not in defined:
            continue
        source, item = defined[tool]
        variant_of = (attr(item, "variantof") or "").lower()
        want = VARIANT_BASES.get(tool, "")
        if variant_of != want:
            yield (
                f"{source}: {tool}: variantof is {variant_of or 'missing'}, "
                f"want {want or 'none (a plain item)'}"
            )
        if variant_of:
            base = index.items.get(variant_of)
            if base is None:
                continue
            label = f"{source}: {tool} (merged onto {attr(item, 'variantof')})"
            try:
                merged = merge_variant(base, item)
            except MergeError as err:
                yield f"{label}: cannot reproduce the merge: {err}"
                continue
        else:
            label, merged = f"{source}: {tool}", item
        yield from check_tool(merged, label)
        yield from TOOL_CHECKS[tool](merged, label)
        if tool == SAW_ID:
            yield from check_against_blade(merged, index, label)
        yield from check_paths(merged, source, game_dir, mod_dir, index)


def check_against_blade(saw: ET.Element, index: GameIndex, label: str) -> Iterator[str]:
    """Compare the merged saw's holding values with the installed arm blade's."""
    blade = index.items.get(BLADE_ID)
    parent = (attr(blade, "variantof") or "").lower() if blade is not None else ""
    base = index.items.get(parent)
    if blade is None or base is None:
        yield f"the installed game has no {BLADE_ID} and parent to hold the saw like"
        return
    try:
        merged_blade = merge_variant(base, blade)
    except MergeError as err:
        yield f"{label}: cannot reproduce the {BLADE_ID} merge: {err}"
        return
    yield from check_saw_hold(saw, merged_blade, label)


def main(argv: list[str] | None = None) -> int:
    """Run the checks from the command line and return the exit status."""
    default_mod = Path(__file__).resolve().parent.parent / "MedicArm"
    parser = argparse.ArgumentParser(description="Check the Medic Arm XML.")
    parser.add_argument(
        "mod_dir", type=Path, nargs="?", default=default_mod,
        help="package folder (has filelist.xml); default: MedicArm",
    )
    parser.add_argument(
        "--game-dir", type=Path,
        default=Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME_DIR)),
        help="Barotrauma install folder; default: $BAROTRAUMA_DIR or the Steam path",
    )
    args = parser.parse_args(argv)
    if not (args.game_dir / "Content").is_dir():
        print(f"no Content folder in {args.game_dir}")
        return 2
    index = build_game_index(args.game_dir)
    for path, err in index.unreadable:
        if not is_needed_file(path):
            print(f"note: {path}: cannot be read or parsed, skipped: {err}")
    if DLC_NAME.lower() not in index.packages:
        for path, err in index.unreadable:
            if is_needed_file(path):
                print(f"{path}: does not parse: {err}")
        print(f"no {DLC_NAME} under {args.game_dir / 'DLC'}")
        return 2
    problems = check_package(args.game_dir, args.mod_dir, index)
    for problem in problems:
        print(problem)
    xml_count = len(list(args.mod_dir.rglob("*.xml")))
    print(
        f"checked {xml_count} XML files against {len(index.items)} game and DLC items: "
        f"{len(problems)} problem(s)"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
