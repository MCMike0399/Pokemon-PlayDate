"""English Blue species obtainability from pokered af519899 and installed game data.

Methods are wild, gift, evolution, in_game_trade, and trade. A species with no
field method in the Blue tables is trade:link (Red cartridge) or, for Mew,
event:unreleased. Game trade evolutions use the approved LINK CABLE item and
the trade trigger as one evolution:trade method.
"""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

REVISION = "af519899719f0754965776faac0e836a3b906e6d"
ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = ROOT / "docs/validation/pokedex-evidence"
FRAGMENT_NAME = "fragment.json"
UNUSED_TRADE_NICKNAME = "CHIKUCHIKU"
STONE_ITEMS = {
    "MOON_STONE": "moonStone",
    "FIRE_STONE": "fireStone",
    "THUNDER_STONE": "thunderStone",
    "WATER_STONE": "waterStone",
    "LEAF_STONE": "leafStone",
}
SOURCE_NAME_TO_CONST = {
    "NIDORAN♀": "NIDORAN_F",
    "NIDORAN♂": "NIDORAN_M",
    "FARFETCH'D": "FARFETCHD",
    "MR.MIME": "MR_MIME",
}
LABEL_TO_CONST = {
    "NidoranF": "NIDORAN_F",
    "NidoranM": "NIDORAN_M",
    "MrMime": "MR_MIME",
    "Farfetchd": "FARFETCHD",
}


def pokered_root():
    env = os.environ.get("POKERED_REFERENCE_DIR")
    if env:
        return Path(env)
    fallback = Path.home() / "Developer/Pokemon-PlayDate-env/pokered"
    if fallback.is_dir():
        return fallback
    raise SystemExit("POKERED_REFERENCE_DIR is unset and the bootstrap clone is missing")


def _code(line):
    return line.split(";", 1)[0].strip()


def blue_lines(text):
    """Keep lines that apply when only _BLUE is defined."""
    stack = []
    kept = []
    for raw in text.splitlines():
        code = _code(raw)
        match = re.match(r"IF\s+DEF\((\w+)\)", code)
        if match:
            parent = all(stack) if stack else True
            stack.append(parent and match.group(1) == "_BLUE")
            continue
        if code == "ELSE":
            if not stack:
                raise ValueError("ELSE without IF")
            parent = all(stack[:-1]) if len(stack) > 1 else True
            stack[-1] = parent and not stack[-1]
            continue
        if code == "ENDC":
            if not stack:
                raise ValueError("ENDC without IF")
            stack.pop()
            continue
        if all(stack):
            kept.append(raw)
    if stack:
        raise ValueError("unclosed IF")
    return kept


def _read(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


def _line_of(text, needle):
    for index, line in enumerate(text.splitlines(), 1):
        if needle in line:
            return index
    raise ValueError("missing " + needle)


def load_species(root):
    text = _read(root / "Source/data/pokedexData.lua")
    species = []
    by_const = {}
    for line in text.splitlines():
        match = re.search(
            r'dex = (\d+), species = "(\w+)", name = "[^"]*", sourceName = "([^"]+)"',
            line,
        )
        if not match:
            continue
        dex = int(match.group(1))
        key = match.group(2)
        source_name = match.group(3)
        const = SOURCE_NAME_TO_CONST.get(source_name, source_name.replace(" ", "_").replace(".", "").replace("'", "").upper())
        row = {"dex": dex, "key": key, "const": const, "name": source_name}
        species.append(row)
        by_const[const] = key
    species.sort(key=lambda row: row["dex"])
    if [row["dex"] for row in species] != list(range(1, 152)):
        raise ValueError("pokedexData is not dex 1..151")
    if len(by_const) != 151:
        raise ValueError("species const collision")
    return species, by_const


def load_map_constants(pokered):
    text = _read(pokered / "constants/map_constants.asm")
    names = re.findall(r"map_const\s+([A-Z0-9_]+)\s*,", text)
    by_norm = {}
    for name in names:
        key = name.replace("_", "")
        if key in by_norm:
            raise ValueError("ambiguous map constant " + key)
        by_norm[key] = name
    return names, by_norm


def map_from_stem(stem, by_norm):
    key = re.sub(r"[^A-Za-z0-9]", "", stem).upper()
    if key not in by_norm:
        raise KeyError(stem)
    return by_norm[key]


def _label_const(label):
    name = label[:-len("EvosMoves")] if label.endswith("EvosMoves") else label
    if name in LABEL_TO_CONST:
        return LABEL_TO_CONST[name]
    return re.sub(r"(?<!^)([A-Z])", r"_\1", name).upper()


def parse_evolutions(pokered, by_const):
    text = _read(pokered / "data/pokemon/evos_moves.asm")
    parts = re.split(r"(?m)^(\w+EvosMoves):", text)
    edges = []
    for index in range(1, len(parts), 2):
        label, body = parts[index], parts[index + 1]
        const = _label_const(label)
        if const not in by_const:
            continue
        prevo = by_const[const]
        for raw in body.splitlines():
            code = _code(raw)
            if code == "db 0":
                break
            level = re.match(r"db EVOLVE_LEVEL,\s*(\d+),\s*([A-Z0-9_]+)", code)
            stone = re.match(r"db EVOLVE_ITEM,\s*([A-Z0-9_]+),\s*\d+,\s*([A-Z0-9_]+)", code)
            trade = re.match(r"db EVOLVE_TRADE,\s*\d+,\s*([A-Z0-9_]+)", code)
            if level:
                edges.append((by_const[level.group(2)], "evolution:level:%s:%s" % (prevo, level.group(1)), "data/pokemon/evos_moves.asm"))
            elif stone:
                item = STONE_ITEMS[stone.group(1)]
                edges.append((by_const[stone.group(2)], "evolution:stone:%s:%s" % (prevo, item), "data/pokemon/evos_moves.asm"))
            elif trade:
                edges.append((by_const[trade.group(1)], "evolution:trade:%s" % prevo, "data/pokemon/evos_moves.asm"))
            elif code.startswith("db EVOLVE_"):
                raise ValueError("unparsed evolution " + code)
    return edges


def _wild_blocks(pokered):
    blocks = {}
    files = list((pokered / "data/wild/maps").glob("*.asm"))
    files.append(pokered / "data/wild/grass_water.asm")
    for path in files:
        text = "\n".join(blue_lines(_read(path)))
        parts = re.split(r"(?m)^(\w+):", text)
        relative = path.relative_to(pokered).as_posix()
        for index in range(1, len(parts), 2):
            label, body = parts[index], parts[index + 1]
            if not label.endswith("WildMons"):
                continue
            blocks[label] = (relative, body)
    return blocks


def _slots(body, channel):
    start = "def_%s_wildmons" % channel
    end = "end_%s_wildmons" % channel
    rows = []
    active = False
    rate = None
    for raw in body.splitlines():
        code = _code(raw)
        opened = re.match(r"def_%s_wildmons\s+(\d+)" % channel, code)
        if opened:
            active = True
            rate = int(opened.group(1))
            continue
        if code == end:
            active = False
            continue
        if not active or rate == 0:
            continue
        slot = re.match(r"db\s+(\d+),\s*([A-Z0-9_]+)", code)
        if slot:
            rows.append((int(slot.group(1)), slot.group(2)))
    if start not in body and end not in body and channel == "grass":
        return None
    return rows


def parse_wild(pokered, by_const, map_names, by_norm):
    text = "\n".join(blue_lines(_read(pokered / "data/wild/grass_water.asm")))
    labels = []
    in_table = False
    for raw in text.splitlines():
        code = _code(raw)
        if code.startswith("WildDataPointers:"):
            in_table = True
            continue
        if not in_table:
            continue
        if code.startswith("assert_table_length"):
            break
        match = re.match(r"dw\s+(\w+)", code)
        if match:
            labels.append(match.group(1))
    if len(labels) != len(map_names):
        raise ValueError("wild pointers %s != maps %s" % (len(labels), len(map_names)))
    blocks = _wild_blocks(pokered)
    methods = []
    for map_name, label in zip(map_names, labels):
        relative, body = blocks[label]
        for channel in ("grass", "water"):
            rows = _slots(body, channel)
            if not rows:
                continue
            for level, const in rows:
                if const not in by_const:
                    raise ValueError("wild species %s on %s" % (const, map_name))
                methods.append((by_const[const], "wild:%s:%s:%s" % (channel, map_name, level), "%s:%s" % (relative, label)))
    return methods


def parse_rods(pokered, by_const, by_norm):
    methods = []
    effects = _read(pokered / "engine/items/item_effects.asm")
    old = None
    for raw in effects.splitlines():
        code = _code(raw)
        match = re.match(r"lb bc,\s*(\d+),\s*([A-Z0-9_]+)", code)
        if match and "ItemUseOldRod" in effects.split(raw, 1)[0][-400:]:
            old = (int(match.group(1)), match.group(2))
            break
    if old is None:
        raise ValueError("old rod pair missing")
    methods.append((by_const[old[1]], "wild:old_rod:%s" % old[0], "engine/items/item_effects.asm:ItemUseOldRod"))
    good = "\n".join(blue_lines(_read(pokered / "data/wild/good_rod.asm")))
    for raw in good.splitlines():
        match = re.match(r"db\s+(\d+),\s*([A-Z0-9_]+)", _code(raw))
        if match:
            methods.append((by_const[match.group(2)], "wild:good_rod:%s" % match.group(1), "data/wild/good_rod.asm"))
    super_text = "\n".join(blue_lines(_read(pokered / "data/wild/super_rod.asm")))
    groups = {}
    current = None
    for raw in super_text.splitlines():
        code = _code(raw)
        header = re.match(r"\.Group(\d+):", code)
        if header:
            current = header.group(1)
            groups[current] = []
            continue
        if current is None:
            continue
        count = re.match(r"db\s+(\d+)$", code)
        pair = re.match(r"db\s+(\d+),\s*([A-Z0-9_]+)", code)
        if count:
            continue
        if pair:
            groups[current].append((int(pair.group(1)), pair.group(2)))
    for raw in super_text.splitlines():
        code = _code(raw)
        placed = re.match(r"dbw\s+([A-Z0-9_]+),\s*\.Group(\d+)", code)
        if not placed:
            continue
        map_name = placed.group(1)
        if map_name not in by_norm.values() and map_name.replace("_", "") not in by_norm:
            raise ValueError("super rod map " + map_name)
        for level, const in groups[placed.group(2)]:
            methods.append((by_const[const], "wild:super_rod:%s:%s" % (map_name, level), "data/wild/super_rod.asm:Group%s" % placed.group(2)))
    return methods


def parse_statics(pokered, by_const, by_norm):
    methods = []
    for path in (pokered / "data/maps/objects").glob("*.asm"):
        stem = path.stem
        try:
            map_name = map_from_stem(stem, by_norm)
        except KeyError:
            continue
        relative = path.relative_to(pokered).as_posix()
        for index, raw in enumerate(_read(path).splitlines(), 1):
            code = _code(raw)
            match = re.match(r"object_event\s+(.+)$", code)
            if not match:
                continue
            args = [part.strip() for part in match.group(1).split(",")]
            if len(args) < 8 or args[6] not in by_const or not args[7].isdigit():
                continue
            methods.append((by_const[args[6]], "wild:static:%s:%s" % (map_name, args[7]), "%s:%s" % (relative, index)))
    pattern = re.compile(
        r"ld a, ([A-Z0-9_]+)\nld \[wCurOpponent\], a\nld a, (\d+)\nld \[wCurEnemyLevel\], a"
    )
    effects = _read(pokered / "engine/items/item_effects.asm")
    if "RESTLESS_SOUL" not in effects or "can't be caught" not in effects:
        raise ValueError("tower capture rule changed")
    aliases = {"RESTLESS_SOUL": "MAROWAK"}
    for path in sorted((pokered / "scripts").glob("*.asm")):
        lines = [_code(raw) for raw in _read(path).splitlines()]
        found = pattern.findall("\n".join(lines))
        if not found:
            continue
        map_name = map_from_stem(path.stem, by_norm)
        relative = path.relative_to(pokered).as_posix()
        for const, level in found:
            const = aliases.get(const, const)
            if const not in by_const:
                raise ValueError("scripted opponent %s in %s" % (const, relative))
            if const == "MAROWAK" and map_name == "POKEMON_TOWER_6F":
                continue
            methods.append((by_const[const], "wild:static:%s:%s" % (map_name, level), relative))
    return methods


def _gift(by_const, const, method, source):
    return (by_const[const], method, source)


def _joined(text):
    return "\n".join(_code(line) for line in text.splitlines())


def parse_gifts(pokered, by_const, by_norm):
    methods = []
    constants = _read(pokered / "constants/pokemon_constants.asm")
    starters = re.findall(r"DEF STARTER[123] EQU ([A-Z0-9_]+)", constants)
    if starters != ["CHARMANDER", "SQUIRTLE", "BULBASAUR"]:
        raise ValueError("starter constants changed: %s" % starters)
    oaks = _joined(_read(pokered / "scripts/OaksLab.asm"))
    starter_level = re.search(
        r"ld a, (\d+)\nld \[wCurEnemyLevel\], a\nld a, \[wCurPartySpecies\]\nld \[wPokedexNum\], a\ncall AddPartyMon",
        oaks,
    )
    if not starter_level:
        raise ValueError("starter level store missing")
    level = starter_level.group(1)
    for const in starters:
        methods.append(_gift(by_const, const, "gift:starter:OAKS_LAB:%s" % level, "scripts/OaksLab.asm"))
    for relative in (
        "scripts/CeladonMansionRoofHouse.asm",
        "scripts/SilphCo7F.asm",
        "scripts/MtMoonPokecenter.asm",
    ):
        joined = _joined(_read(pokered / relative))
        pairs = re.findall(r"lb bc, ([A-Z0-9_]+), (\d+)\ncall GivePokemon", joined)
        if not pairs:
            raise ValueError("npc gift missing in " + relative)
        map_name = map_from_stem(Path(relative).stem, by_norm)
        for const, gift_level in pairs:
            if const not in by_const:
                raise ValueError("gift species %s in %s" % (const, relative))
            methods.append(_gift(by_const, const, "gift:npc:%s:%s" % (map_name, gift_level), relative))
    dojo = _read(pokered / "scripts/FightingDojo.asm")
    for const, label in (("HITMONLEE", "FightingDojoHitmonleePokeBallText"), ("HITMONCHAN", "FightingDojoHitmonchanPokeBallText")):
        section = _joined(dojo.split(label + ":", 1)[1].split("\nFightingDojo", 1)[0])
        gift_level = re.search(r"ld c, (\d+)\ncall GivePokemon", section)
        if not gift_level or const not in dojo:
            raise ValueError("dojo gift missing " + const)
        methods.append(_gift(by_const, const, "gift:npc:FIGHTING_DOJO:%s" % gift_level.group(1), "scripts/FightingDojo.asm"))
    lab = _read(pokered / "engine/events/cinnabar_lab.asm")
    fossil_species = [name for name in re.findall(r"ld b, ([A-Z0-9_]+)", lab) if name in by_const]
    if fossil_species != ["AERODACTYL", "OMANYTE", "KABUTO"]:
        raise ValueError("fossil species changed: %s" % fossil_species)
    fossil_room = _joined(_read(pokered / "scripts/CinnabarLabFossilRoom.asm"))
    fossil_level = re.search(r"ld c, (\d+)\ncall GivePokemon", fossil_room)
    if not fossil_level:
        raise ValueError("fossil level missing")
    fossil_item = {"AERODACTYL": "OLD_AMBER", "OMANYTE": "HELIX_FOSSIL", "KABUTO": "DOME_FOSSIL"}
    for const in fossil_species:
        methods.append(_gift(by_const, const, "gift:fossil:%s:%s" % (fossil_item[const], fossil_level.group(1)), "scripts/CinnabarLabFossilRoom.asm"))
    prizes = "\n".join(blue_lines(_read(pokered / "data/events/prizes.asm")))
    levels = "\n".join(blue_lines(_read(pokered / "data/events/prize_mon_levels.asm")))
    level_of = {}
    level_lines = [_code(line) for line in levels.splitlines()]
    for index, code in enumerate(level_lines):
        match = re.match(r"db\s+([A-Z0-9_]+),\s*(\d+)", code)
        if match and match.group(1) in by_const:
            level_of[match.group(1)] = int(match.group(2))
    offered = re.findall(r"db\s+([A-Z0-9_]+)", prizes)
    offered = [name for name in offered if name in by_const]
    if not offered:
        raise ValueError("no blue prizes")
    for const in offered:
        methods.append(_gift(by_const, const, "gift:prize:GAME_CORNER:%s" % level_of[const], "data/events/prizes.asm"))
    return methods


def parse_trades(pokered, by_const):
    text = _read(pokered / "data/events/trades.asm")
    methods = []
    for wanted, offered, _dialog, nickname in re.findall(
        r'npctrade\s+([A-Z0-9_]+)\s*,\s*([A-Z0-9_]+)\s*,\s*([A-Z0-9_]+)\s*,\s*"([^"]+)"',
        text,
    ):
        if nickname == UNUSED_TRADE_NICKNAME:
            continue
        methods.append((by_const[offered], "in_game_trade:%s:%s" % (nickname, by_const[wanted]), "data/events/trades.asm"))
    if len(methods) != 9:
        raise ValueError("expected 9 used trades, got %s" % len(methods))
    return methods


def pokered_methods(pokered, species, by_const):
    map_names, by_norm = load_map_constants(pokered)
    rows = []
    rows.extend(parse_wild(pokered, by_const, map_names, by_norm))
    rows.extend(parse_rods(pokered, by_const, by_norm))
    rows.extend(parse_statics(pokered, by_const, by_norm))
    rows.extend(parse_gifts(pokered, by_const, by_norm))
    rows.extend(parse_trades(pokered, by_const))
    rows.extend(parse_evolutions(pokered, by_const))
    grouped = {row["key"]: [] for row in species}
    sources = {row["key"]: {} for row in species}
    for key, method, source in rows:
        grouped[key].append(method)
        sources[key].setdefault(method, source)
    for row in species:
        key = row["key"]
        if grouped[key]:
            continue
        if key == "mew":
            grouped[key].append("event:unreleased")
            sources[key]["event:unreleased"] = "data/pokemon/mew.asm"
        else:
            grouped[key].append("trade:link")
            sources[key]["trade:link"] = "constants/pokemon_constants.asm"
    return grouped, sources


def _slot_species(slot, by_const):
    key = slot.get("species")
    source = slot.get("species_source")
    if isinstance(source, str) and source in by_const:
        resolved = by_const[source]
        if isinstance(key, str) and key != resolved:
            raise ValueError("species %s disagrees with %s" % (key, source))
        return resolved
    if isinstance(key, str):
        return key
    return None


def _json_maps(root, by_norm, by_const):
    found = {}
    for path in (root / "Source/data").rglob("*.json"):
        if any(part in {"sourceMapCache", "contentCache", "sourceMapCells"} for part in path.parts):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        encounters = data.get("encounters") if isinstance(data, dict) else None
        if not isinstance(encounters, dict):
            continue
        source = encounters.get("source")
        if not isinstance(source, str) or not source.startswith("data/wild/maps/"):
            continue
        stem = path.stem
        if stem.startswith("runtime-") or stem.startswith("entry-"):
            continue
        try:
            map_name = map_from_stem(stem, by_norm)
        except KeyError:
            continue
        slots = {}
        for channel in ("grass", "water"):
            body = encounters.get(channel)
            if not isinstance(body, dict):
                continue
            rows = []
            for slot in body.get("slots") or []:
                if not isinstance(slot, dict) or not isinstance(slot.get("level"), int):
                    continue
                species_key = _slot_species(slot, by_const)
                if species_key:
                    rows.append((species_key, slot["level"]))
            slots[channel] = rows
        previous = found.get(map_name)
        record = {"slots": slots, "source": str(path.relative_to(root))}
        if previous is None:
            found[map_name] = record
        elif previous["slots"] != slots:
            raise ValueError("encounter conflict on %s between %s and %s" % (map_name, previous["source"], record["source"]))
    return found


def _lua_edges(text):
    edges = []
    for line in text.splitlines():
        match = re.match(r"\s*(\w+)\s*=\s*\{(.*)\},?\s*$", line)
        if not match:
            continue
        prevo, body = match.group(1), match.group(2)
        targets = {}
        for chunk in re.findall(r"\{([^{}]+)\}", body):
            fields = dict(re.findall(r'(\w+)\s*=\s*"?([^",}]+)"?', chunk))
            target = fields.get("to")
            trigger = fields.get("trigger")
            if not target or not trigger:
                continue
            if trigger == "level":
                method = "evolution:level:%s:%s" % (prevo, fields["minimum"])
            elif trigger == "stone" and fields.get("item") == "linkCable":
                method = "evolution:trade:%s" % prevo
            elif trigger == "stone":
                method = "evolution:stone:%s:%s" % (prevo, fields["item"])
            elif trigger == "trade":
                method = "evolution:trade:%s" % prevo
            else:
                raise ValueError("game evolution trigger " + trigger)
            targets.setdefault(target, set()).add(method)
        for target, methods in targets.items():
            trade = {item for item in methods if item.startswith("evolution:trade:")}
            rest = methods - trade
            if trade:
                rest.add(next(iter(trade)))
            for method in rest:
                edges.append((target, method, "Source/data/evolutionData.lua"))
    return edges


def game_methods(root, species, by_norm, by_const):
    grouped = {row["key"]: [] for row in species}
    sources = {row["key"]: {} for row in species}

    def add(key, method, source):
        if key not in grouped:
            raise ValueError("game species not in the 151: " + key)
        grouped[key].append(method)
        sources[key].setdefault(method, source)

    for map_name, record in _json_maps(root, by_norm, by_const).items():
        for channel, slots in record["slots"].items():
            for species_key, level in slots:
                add(species_key, "wild:%s:%s:%s" % (channel, map_name, level), record["source"])
    gear = json.loads((root / "Source/data/fieldGear.json").read_text(encoding="utf-8"))
    fishing = gear["fishing"]
    add(fishing["old"]["species"], "wild:old_rod:%s" % fishing["old"]["level"], "Source/data/fieldGear.json")
    for row in fishing["good"]:
        add(row["species"], "wild:good_rod:%s" % row["level"], "Source/data/fieldGear.json")
    for map_name, group in fishing["super"].items():
        for row in fishing["groups"][group]:
            add(row["species"], "wild:super_rod:%s:%s" % (map_name, row["level"]), "Source/data/fieldGear.json")
    encounters = _read(root / "Source/domain/sourceEncounters.lua")
    if "capture = not restless" not in encounters:
        raise ValueError("restless capture rule changed")
    table = encounters.split("function SourceEncounters.positions", 1)[0]
    for chunk in re.split(r"\n    \[", table)[1:]:
        zone = re.search(r'zone_id = "pokered:([A-Z0-9_]+)"', chunk)
        species_key = re.search(r'species = "(\w+)"', chunk)
        level = re.search(r"level = (\d+)", chunk)
        if not (zone and species_key and level):
            raise ValueError("static encounter row is missing zone, species, or level")
        if species_key.group(1) == "marowak" and zone.group(1) == "POKEMON_TOWER_6F":
            continue
        add(species_key.group(1), "wild:static:%s:%s" % (zone.group(1), level.group(1)), "Source/domain/sourceEncounters.lua")
    story = _read(root / "Source/game/story.lua")
    level = int(re.search(r"STARTER_LEVEL <const> = (\d+)", story).group(1))
    balls = story.split("local BALLS", 1)[1].split("local function", 1)[0]
    starter_keys = re.findall(r'species = "(\w+)"', balls)
    if sorted(starter_keys) != ["bulbasaur", "charmander", "squirtle"]:
        raise ValueError("starter balls changed: %s" % starter_keys)
    for key in starter_keys:
        add(key, "gift:starter:OAKS_LAB:%s" % level, "Source/game/story.lua")
    celadon = json.loads((root / "Source/data/celadonServices/policy.json").read_text(encoding="utf-8"))
    eevee = celadon["policy"]["eevee"]
    add(eevee["species"], "gift:npc:CELADON_MANSION_ROOF_HOUSE:%s" % eevee["level"], "Source/data/celadonServices/policy.json")
    for window in celadon["policy"]["prizes"]:
        for prize in window:
            if "species" in prize:
                add(prize["species"], "gift:prize:GAME_CORNER:%s" % prize["level"], "Source/data/celadonServices/policy.json")
    kanto = json.loads((root / "Source/data/kantoServices/policy.json").read_text(encoding="utf-8"))
    magikarp = kanto["magikarp"]
    add(magikarp["species"], "gift:npc:MT_MOON_POKECENTER:%s" % magikarp["level"], "Source/data/kantoServices/policy.json")
    silph = _read(root / "Source/game/silphStoryController.lua")
    lapras = re.search(r'species = "lapras", level = (\d+)', silph)
    if not lapras:
        raise ValueError("lapras gift missing from silphStoryController")
    add("lapras", "gift:npc:SILPH_CO_7F:%s" % lapras.group(1), "Source/game/silphStoryController.lua")
    dojo = json.loads((root / "Source/data/midgameGymStory/events.json").read_text(encoding="utf-8"))
    for event in dojo["events"].values():
        if isinstance(event, dict) and event.get("species") in {"hitmonlee", "hitmonchan"}:
            add(event["species"], "gift:npc:FIGHTING_DOJO:%s" % event["level"], "Source/data/midgameGymStory/events.json")
    scenes = json.loads((root / "Source/data/lateKanto/scenes.json").read_text(encoding="utf-8"))
    revival = scenes["scenes"]["fossil_revival"]
    fossil_const = {"KABUTO": "DOME_FOSSIL", "OMANYTE": "HELIX_FOSSIL", "AERODACTYL": "OLD_AMBER"}
    for result in revival["results"]:
        item = fossil_const[result["species"]]
        key = by_const_from_name(result["species"])
        add(key, "gift:fossil:%s:%s" % (item, revival["level"]), "Source/data/lateKanto/scenes.json")
    postgame = json.loads((root / "Source/data/postgame/story.json").read_text(encoding="utf-8"))
    mew = postgame["deviations"]["mew"]
    add(mew["species"], "gift:event:CERULEAN_CAVE_1F:%s" % mew["level"], "Source/data/postgame/story.json")
    trades = json.loads((root / "Source/data/npcTrades/policy.json").read_text(encoding="utf-8"))
    for trade in trades["trades"].values():
        add(trade["offered"], "in_game_trade:%s:%s" % (trade["nickname"], trade["wanted"]), "Source/data/npcTrades/policy.json")
    for key, method, source in _lua_edges(_read(root / "Source/data/evolutionData.lua")):
        add(key, method, source)
    for row in species:
        key = row["key"]
        if grouped[key]:
            continue
        grouped[key].append("trade:link")
        sources[key]["trade:link"] = "Cable Club excluded; no Blue field method"
    return grouped, sources


def by_const_from_name(const):
    return {"KABUTO": "kabuto", "OMANYTE": "omanyte", "AERODACTYL": "aerodactyl"}[const]


def _sorted(methods):
    return tuple(sorted(methods))


def link_cable_sold(root):
    items = _read(root / "Source/data/items.lua")
    return "linkCable" in items and re.search(r'celadonMart4FClerkText = \{[^}]*"linkCable"', items) is not None


def playthrough(methods_by_key, allow_trade_evolution):
    """Species one cartridge can reach.

    trade:link and event:unreleased do not count. A level or stone evolution
    counts when a previous form is reachable. Trade evolution counts only when
    allow_trade_evolution is set. Pokered has no Link Cable item, so that flag
    stays false there. The installed game sells LINK CABLE at Celadon Mart.
    """
    direct = {}
    evo = {}
    for key, methods in methods_by_key.items():
        direct[key] = [item for item in methods if not item.startswith("evolution:") and item not in {"trade:link", "event:unreleased"}]
        evo[key] = []
        for item in methods:
            if not item.startswith("evolution:"):
                continue
            _kind, trigger, rest = item.split(":", 2)
            if trigger == "trade" and not allow_trade_evolution:
                continue
            prevo = rest.split(":", 1)[0]
            evo[key].append(prevo)
    reachable = {key for key, rows in direct.items() if rows}
    changed = True
    while changed:
        changed = False
        for key, prevos in evo.items():
            if key in reachable:
                continue
            if any(prevo in reachable for prevo in prevos):
                reachable.add(key)
                changed = True
    return reachable


def compare(root=None, pokered=None):
    root = Path(root or ROOT)
    pokered = Path(pokered or pokered_root())
    head = subprocess.check_output(["git", "-C", str(pokered), "rev-parse", "HEAD"], text=True).strip()
    if not head.startswith(REVISION):
        raise SystemExit("pokered HEAD %s is not %s" % (head, REVISION))
    species, by_const = load_species(root)
    _maps, by_norm = load_map_constants(pokered)
    expected, expected_sources = pokered_methods(pokered, species, by_const)
    actual, actual_sources = game_methods(root, species, by_norm, by_const)
    expected_reach = playthrough(expected, allow_trade_evolution=False)
    actual_reach = playthrough(actual, allow_trade_evolution=link_cable_sold(root))
    rows = []
    for row in species:
        key = row["key"]
        pokered_ids = _sorted(expected[key])
        game_ids = _sorted(actual[key])
        defect = None
        if pokered_ids != game_ids:
            defect = {
                "species": key,
                "dex": row["dex"],
                "kind": "method_mismatch",
                "pokered_only": [item for item in pokered_ids if item not in game_ids],
                "game_only": [item for item in game_ids if item not in pokered_ids],
            }
        elif key not in actual_reach:
            defect = {
                "species": key,
                "dex": row["dex"],
                "kind": "unprovided",
                "pokered_only": [],
                "game_only": [],
                "reason": "no playthrough acquisition; link trade or an unreachable evolution is the only Blue method",
            }
        elif key not in expected_reach:
            defect = {
                "species": key,
                "dex": row["dex"],
                "kind": "link_cable",
                "pokered_only": [],
                "game_only": [],
                "reason": "pokered trade evolution needs a second cartridge; the installed mart sells LINK CABLE",
            }
        rows.append({
            "dex": row["dex"],
            "species": key,
            "const": row["const"],
            "name": row["name"],
            "source_revision": REVISION,
            "pokered": list(pokered_ids),
            "game": list(game_ids),
            "pokered_sources": {item: expected_sources[key][item] for item in pokered_ids},
            "game_sources": {item: actual_sources[key][item] for item in game_ids},
            "method_match": pokered_ids == game_ids,
            "match": defect is None,
            "pokered_playthrough": key in expected_reach,
            "game_playthrough": key in actual_reach,
            "defect": defect,
        })
    return {
        "revision": REVISION,
        "head": head,
        "species": rows,
        "defects": [row["defect"] for row in rows if row["defect"]],
    }


def evidence_document(row):
    return {
        "schema": 1,
        "kind": "species-availability",
        "source_revision": row["source_revision"],
        "dex": row["dex"],
        "species": row["species"],
        "const": row["const"],
        "pokered": row["pokered"],
        "game": row["game"],
        "pokered_sources": row["pokered_sources"],
        "game_sources": row["game_sources"],
        "method_match": row["method_match"],
        "match": row["match"],
        "pokered_playthrough": row["pokered_playthrough"],
        "game_playthrough": row["game_playthrough"],
        "defect": row["defect"],
    }


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_evidence(report, directory=None):
    directory = Path(directory or EVIDENCE_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    evidence = {}
    for row in report["species"]:
        payload = evidence_document(row)
        path = directory / ("%s.json" % row["species"])
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        relative = path.relative_to(ROOT).as_posix()
        evidence["m1-dex-%s" % row["species"]] = {
            "path": relative,
            "sha256": _sha256(path),
            "kind": "host",
            "scope": "English Blue obtainability for %s at pokered %s, checked against installed game data." % (row["const"], REVISION),
        }
    summary = {
        "schema": 1,
        "kind": "pokedex-availability",
        "source_revision": REVISION,
        "species": 151,
        "method_matches": sum(1 for row in report["species"] if row["method_match"]),
        "matches": sum(1 for row in report["species"] if row["match"]),
        "defects": report["defects"],
        "unprovided": [row["species"] for row in report["species"] if not row["game_playthrough"]],
    }
    summary_path = directory / "pokedex-availability.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evidence["m1-dex-pokedex-availability"] = {
        "path": summary_path.relative_to(ROOT).as_posix(),
        "sha256": _sha256(summary_path),
        "kind": "host",
        "scope": "Host proof of English Blue obtainability for all 151 species. Defects are the species the installed data does not match or does not provide.",
    }
    fragment = {
        "schema": 1,
        "lane": "M1-DEX",
        "source_revision": REVISION,
        "evidence": evidence,
        "row_updates": row_updates(report),
        "system_update": system_update(),
        "pending_species_proofs": pending_species_proofs(report),
    }
    fragment_path = directory / FRAGMENT_NAME
    fragment_path.write_text(json.dumps(fragment, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return fragment_path


def row_updates(report):
    updates = []
    for row in report["species"]:
        if not row["method_match"]:
            note = "English Blue obtainability differs from pokered %s. See the species evidence defect." % REVISION[:12]
        elif row["defect"] and row["defect"].get("kind") == "link_cable":
            note = "Methods match pokered %s. Pokered needs a second cartridge. The installed mart sells LINK CABLE." % REVISION[:12]
        elif not row["game_playthrough"]:
            note = "Methods match pokered %s. A single Blue cartridge does not provide this species." % REVISION[:12]
        else:
            note = "English Blue obtainability matches pokered %s." % REVISION[:12]
        updates.append({
            "id": "species:%s" % row["species"],
            "facet": "campaign_path",
            "evidence_add": ["m1-dex-%s" % row["species"]],
            "notes": note,
        })
    return updates


def system_update():
    return {
        "id": "system:pokedex-availability",
        "evidence_add": ["m1-dex-pokedex-availability"],
        "notes": "Host obtainability record for English Blue at pokered af519899. Acceptance stays deferred until W1-GATE-B scopes evidence to the claimed behavior.",
        "promote": False,
    }


def pending_species_proofs(report):
    pending = []
    for row in report["species"]:
        for facet in ("regional_fidelity", "full_mechanics"):
            pending.append({
                "id": "species:%s" % row["species"],
                "facet": facet,
                "promote": False,
                "blocked_by": "W1-GATE-B",
            })
    return pending


def apply_fragment(matrix, fragment):
    data = json.loads(json.dumps(matrix))
    data["evidence"].update(fragment["evidence"])
    by_id = {row["id"]: row for row in data["rows"]}
    for update in fragment["row_updates"]:
        facet = by_id[update["id"]][update["facet"]]
        for evidence_id in update["evidence_add"]:
            if evidence_id not in facet["evidence"]:
                facet["evidence"].append(evidence_id)
        facet["notes"] = update["notes"]
    patch = fragment["system_update"]
    if patch.get("promote") is not False:
        raise ValueError("species evidence must not promote acceptance")
    facet = by_id[patch["id"]]["campaign_path"]
    for evidence_id in patch["evidence_add"]:
        if evidence_id not in facet["evidence"]:
            facet["evidence"].append(evidence_id)
    facet["notes"] = patch["notes"]
    for pending in fragment.get("pending_species_proofs") or []:
        if pending.get("promote") is not False:
            raise ValueError("pending species proof %s must not promote" % pending["id"])
    return data


def release_findings(matrix, root=None):
    from tools.check_coverage_matrix import collect_release, load_optional
    root = Path(root or ROOT)
    register = root / "docs/validation/defect-register.md"
    text = register.read_text(encoding="utf-8") if register.is_file() else None
    return collect_release(
        matrix,
        root,
        load_optional(root / "docs/validation/inventory-world.json"),
        load_optional(root / "docs/validation/inventory-mechanics.json"),
        text,
    )


def closure_report(root=None):
    root = Path(root or ROOT)
    current = json.loads((root / "docs/validation/coverage-current.json").read_text(encoding="utf-8"))
    fragment = json.loads((EVIDENCE_DIR / FRAGMENT_NAME).read_text(encoding="utf-8"))
    before = release_findings(current, root)
    after = release_findings(apply_fragment(current, fragment), root)
    before_keys = {(item["lane"], item["code"], item["subject"]) for item in before}
    after_keys = {(item["lane"], item["code"], item["subject"]) for item in after}
    closed = sorted(before_keys - after_keys)
    opened = sorted(after_keys - before_keys)
    return {
        "before": len(before),
        "after": len(after),
        "closed": len(closed),
        "opened": len(opened),
        "closed_subjects": ["%s %s %s" % item for item in closed],
        "opened_subjects": ["%s %s %s" % item for item in opened],
        "m1_pc_dex_before": sum(1 for item in before if item["lane"] == "M1-PC-DEX"),
        "m1_pc_dex_after": sum(1 for item in after if item["lane"] == "M1-PC-DEX"),
    }


def main():
    report = compare()
    path = write_evidence(report)
    print(json.dumps({
        "species": len(report["species"]),
        "matches": sum(1 for row in report["species"] if row["match"]),
        "defects": len(report["defects"]),
        "unprovided": [row["species"] for row in report["species"] if not row["game_playthrough"]],
        "fragment": str(path),
    }, indent=2))


if __name__ == "__main__":
    main()
