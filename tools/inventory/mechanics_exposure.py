"""Campaign exposure for moves, abilities, items, and held items.

Runtime learnsets are pokered. B2W2 learnsets are retained and reported
separately. They do not by themselves make a move campaign-reachable.
"""
import json
import re
from pathlib import Path

from tools.verify_moves.parse_lua import Expression, read_moves, read_table

ROOT_GLOBS_SKIP = ("sourceMapCache", "sourceMapCells", "contentCache", "dialogue.json", "provenance.json", "scripts.json")


def _text(value):
    if isinstance(value, Expression):
        return value.text
    if isinstance(value, list):
        return "\n".join(_text(item) for item in value)
    if isinstance(value, dict):
        return "\n".join(f"{key}={_text(item)}" for key, item in value.items())
    if value is None:
        return ""
    return str(value)


def _moves_at_level(level1, learn, species, level):
    moves = list(level1[species])
    for entry in learn.get(species) or []:
        learned_level, move = entry[0], entry[1]
        if learned_level > level:
            break
        if move not in moves:
            if len(moves) == 4:
                del moves[0]
            moves.append(move)
    return moves


def _write_third(moves, key):
    slots = (moves + [None, None, None, None])[:4]
    slots = [slots[0], slots[1], key, slots[3]]
    return [move for move in slots if move]


def trainer_moves(bundle, species, level, class_source, index, starter):
    moves = _moves_at_level(bundle["level1"], bundle["learn"], species, level)
    if not isinstance(class_source, str) or not isinstance(index, int):
        return moves
    gym = bundle["gymLeaderNo"].get(class_source)
    if gym:
        lone = bundle["lone"].get(gym)
        if lone and index == lone["skip"] + 1:
            return _write_third(moves, lone["move"])
        return moves
    team = bundle["team"].get(class_source)
    if team and index == 5:
        return _write_third(moves, team)
    if class_source == "OPP_RIVAL3":
        if index == 1:
            return _write_third(moves, bundle["champion"]["lead"])
        starter_move = index == 6 and bundle["champion"]["starter"].get(starter)
        if starter_move:
            return _write_third(moves, starter_move)
    return moves


def _learn_bundle(root):
    table = read_table(root / "Source/data/pokeredLearnsets.lua", "PokeredLearnsets")
    level1 = {species: list(moves) for species, moves in table["level1"].items()}
    learn = {}
    for species, rows in table["learn"].items():
        learn[species] = [(row[0], row[1], row[2]) for row in rows]
    lone = {}
    lone_rows = table["lone"]
    if isinstance(lone_rows, dict):
        pairs = lone_rows.items()
    else:
        pairs = []
        for row in lone_rows:
            match = re.search(r"\[\s*(\d+)\s*\]\s*=\s*\{\s*skip\s*=\s*(\d+)\s*,\s*move\s*=\s*\"(\w+)\"", row.text)
            pairs.append((int(match.group(1)), {"skip": int(match.group(2)), "move": match.group(3)}))
    for gym, row in pairs:
        lone[gym] = {"skip": row["skip"], "move": row["move"]}
    return {
        "level1": level1,
        "learn": learn,
        "gymLeaderNo": dict(table["gymLeaderNo"]),
        "lone": lone,
        "team": dict(table["team"]),
        "champion": {
            "lead": table["champion"]["lead"],
            "starter": dict(table["champion"]["starter"]),
        },
    }


def _b2w2_learnsets(root):
    species = {}
    for key, row in read_table(root / "Source/data/pokemon.lua", "pokemonData").items():
        text = row.get("learnset")
        events = []
        if isinstance(text, str):
            for part in text.split(";"):
                move, level, _order, _ident = part.split("|")
                events.append((int(level), move))
        species[key] = {"dex": row["dex"], "events": events}
    return species


def _true_set(text, name):
    match = re.search(rf"local {name} <const> = \{{(.*?)\n\}}", text, re.S)
    if not match:
        raise ValueError(f"missing lua set {name}")
    return set(re.findall(r"(\w+)\s*=\s*true", match.group(1)))


def _items(root):
    text = (root / "Source/data/items.lua").read_text()
    definitions = {}
    for key, body in re.findall(r"^        (\w+) = \{ (.+) \},?$", text, re.M):
        fields = {}
        for name, raw in re.findall(r'\["(\w+)"\] = (nil|true|false|-?\d+|"(?:\\.|[^"\\])*")', body):
            if raw == "nil":
                fields[name] = None
            elif raw == "true":
                fields[name] = True
            elif raw == "false":
                fields[name] = False
            elif raw.startswith('"'):
                fields[name] = json.loads(raw)
            else:
                fields[name] = int(raw)
        if fields.get("id") != key:
            continue
        definitions[key] = fields
    table = read_table(root / "Source/data/items.lua", "ItemData")
    marts = {key: list(value) for key, value in table["marts"].items()}
    extras = (root / "Source/data/pickupData.lua").read_text() + "\n" + (root / "Source/data/lightBall.lua").read_text()
    for key, body in re.findall(r"ItemData\.definitions\.(\w+)\s*=\s*\{([^}]*)\}", extras):
        fields = {"id": key}
        for name, raw in re.findall(r"(\w+)\s*=\s*(nil|true|false|-?\d+|\"(?:\\.|[^\"\\])*\")", body):
            if raw == "nil":
                fields[name] = None
            elif raw == "true":
                fields[name] = True
            elif raw == "false":
                fields[name] = False
            elif raw.startswith('"'):
                fields[name] = json.loads(raw)
            else:
                fields[name] = int(raw)
        definitions[key] = fields
    pickup_body = (root / "Source/data/pickupData.lua").read_text().split("items = {", 1)[1].split("},", 1)[0]
    pickup_items = {int(ident): name for ident, name in re.findall(r"\[(\d+)\] = \"(\w+)\"", pickup_body)}
    return definitions, marts, pickup_items


def _specimen(root):
    text = (root / "Source/data/specimenData.lua").read_text()
    names_body = text.split("abilityNames = {", 1)[1].split("holdable = {", 1)[0]
    names = {int(ident): name for ident, name in re.findall(r'\[(\d+)\] = "([^"]+)"', names_body)}
    slots = {
        int(dex): {"first": int(first), "second": int(second), "hidden": int(hidden)}
        for dex, first, second, hidden in re.findall(
            r"\[(\d+)\] = \{first=(\d+),second=(\d+),hidden=(\d+)\}", text
        )
    }
    hold_body = text.split("holdable = {", 1)[1].split("\n    },", 1)[0]
    holdable = {}
    for key, raw in re.findall(r"^\s+(\w+) = (false|-?\d+),?$", hold_body, re.M):
        holdable[key] = False if raw == "false" else int(raw)
    for path in (root / "Source/data/pickupData.lua", root / "Source/data/specimenTraits.lua"):
        extra = path.read_text()
        for key, raw in re.findall(r"SpecimenData\.holdable\.(\w+)\s*=\s*(-?\d+)", extra):
            holdable[key] = int(raw)
    return names, slots, holdable


def _machines(root):
    table = read_table(root / "Source/data/machineData.lua", "MachineData")
    definitions = {key: {"move": row["move"], "consume": row["consume"]} for key, row in table["definitions"].items()}
    compatibility = {}
    for species, row in table["compatibility"].items():
        if not isinstance(row, dict):
            compatibility[species] = []
            continue
        compatibility[species] = sorted(machine for machine, allowed in row.items() if allowed)
    return definitions, compatibility


def _evolutions(root):
    table = read_table(root / "Source/data/evolutionData.lua", "EvolutionData")
    edges = {}
    for species, rules in table["rules"].items():
        edges[species] = [rule["to"] for rule in rules]
    return edges


def _close(seeds, edges):
    seen = set(seeds)
    pending = list(seeds)
    while pending:
        species = pending.pop()
        for child in edges.get(species, []):
            if child not in seen:
                seen.add(child)
                pending.append(child)
    return seen


def _walk_parties(obj, class_source=None, starter=None, trainer_id=None):
    if isinstance(obj, dict):
        class_source = obj.get("class_source", class_source)
        trainer_id = obj.get("id", trainer_id) if isinstance(obj.get("id"), str) else trainer_id
        party = obj.get("party")
        if isinstance(party, list) and party and all(isinstance(mon, dict) and "species" in mon and "level" in mon for mon in party):
            yield trainer_id or "unknown", class_source, starter, party
        grouped = obj.get("parties_by_player_starter")
        if isinstance(grouped, dict):
            for name, block in grouped.items():
                yield from _walk_parties(block, class_source, name, trainer_id)
        for key, value in obj.items():
            if key in ("party", "parties_by_player_starter"):
                continue
            yield from _walk_parties(value, class_source, starter, trainer_id)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk_parties(value, class_source, starter, trainer_id)


def _walk_values(obj, sink):
    if isinstance(obj, dict):
        if isinstance(obj.get("species"), str) and isinstance(obj.get("level"), int):
            sink["gifts"].append({"species": obj["species"], "level": obj["level"], "id": obj.get("id") or obj.get("sourceId") or ""})
        if isinstance(obj.get("item"), str):
            record = {"item": obj["item"], "id": obj.get("id") or obj.get("flag") or ""}
            if isinstance(obj.get("price"), int):
                sink["shops"].append(record)
            else:
                sink["pickups"].append(record)
        if obj.get("op") == "shop" and isinstance(obj.get("id"), str):
            sink["shop_ids"].add(obj["id"])
        if isinstance(obj.get("tm"), str):
            sink["pickups"].append({"item": obj["tm"], "id": obj.get("flag") or "vending"})
        for key, value in obj.items():
            if key in ("party", "parties_by_player_starter", "trainers"):
                continue
            _walk_values(value, sink)
    elif isinstance(obj, list):
        for value in obj:
            _walk_values(value, sink)


def _json_files(root):
    base = root / "Source/data"
    for path in sorted(base.rglob("*.json")):
        if any(part in ROOT_GLOBS_SKIP or path.name in ROOT_GLOBS_SKIP for part in path.parts):
            continue
        yield path


def _encounters(data):
    found = []
    block = data.get("encounters") if isinstance(data, dict) else None
    if not isinstance(block, dict):
        return found
    for kind, body in block.items():
        if not isinstance(body, dict):
            continue
        for slot in body.get("slots") or []:
            if isinstance(slot, dict) and isinstance(slot.get("species"), str) and isinstance(slot.get("level"), int):
                found.append((kind, slot["species"], slot["level"]))
    return found


def _balanced_body(text, start):
    depth = 0
    i = start
    while i < len(text):
        char = text[i]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
        i += 1
    raise ValueError("unterminated Move body")


def _field_moves(root):
    text = (root / "Source/data/fieldMoveBattleData.lua").read_text()
    rows = {}
    for match in re.finditer(r"moveData\.(\w+) = Move\{", text):
        body = _balanced_body(text, match.end() - 1)
        row = {}
        for key, raw in re.findall(r"(\w+)\s*=\s*(\"[^\"]*\"|-?\d+|true|false)", body):
            if raw == "true":
                row[key] = True
            elif raw == "false":
                row[key] = False
            elif raw.startswith('"'):
                row[key] = json.loads(raw)
            else:
                row[key] = int(raw)
        row["effectsText"] = body
        rows[match.group(1)] = row
    handlers = dict(re.findall(r'MoveSupport\.handlers\.(\w+) = "([^"]+)"', text))
    return rows, handlers


def _local_moves(root):
    rows = {}
    for key, row in read_moves(root / "Source/battle/moves.lua").items():
        rows[key] = {
            "name": row["name"],
            "type": row["type"],
            "category": row["category"],
            "power": row["power"],
            "accuracy": row["accuracy"],
            "pp": row["pp"],
            "priority": row.get("priority") or 0,
            "critStage": row.get("critStage") or 0,
            "drain": row.get("drain"),
            "recoil": row.get("recoil"),
            "minHits": row.get("minHits"),
            "maxHits": row.get("maxHits"),
            "hasSecondary": bool(row.get("hasSecondary")),
            "effects": _text(row.get("effects")),
            "secondaries": _text(row.get("secondaries")),
            "powerRule": row.get("powerRule") is not None,
            "damageRule": row.get("damageRule") is not None,
            "attemptRule": row.get("attemptRule") is not None,
            "chargeRule": row.get("chargeRule"),
            "lockRule": row.get("lockRule") is not None,
            "sandWeakened": bool(row.get("sandWeakened")),
            "weatherAccuracy": bool(row.get("weatherAccuracy")),
            "selfDestruct": bool(row.get("selfDestruct")),
            "recharge": bool(row.get("recharge")),
            "source": "moves.lua",
        }
    field, handlers = _field_moves(root)
    for key, row in field.items():
        rows[key] = {
            "name": row.get("name"),
            "type": row.get("type"),
            "category": row.get("category"),
            "power": row.get("power", 0),
            "accuracy": row.get("accuracy", 0),
            "pp": row.get("pp"),
            "priority": row.get("priority") or 0,
            "critStage": row.get("critStage") or 0,
            "drain": row.get("drain"),
            "recoil": row.get("recoil"),
            "minHits": row.get("minHits"),
            "maxHits": row.get("maxHits"),
            "hasSecondary": bool(row.get("hasSecondary")),
            "effects": row.get("effectsText") or "",
            "secondaries": "",
            "powerRule": False,
            "damageRule": False,
            "attemptRule": False,
            "chargeRule": row.get("chargeRule"),
            "lockRule": False,
            "sandWeakened": False,
            "weatherAccuracy": False,
            "selfDestruct": False,
            "recharge": False,
            "source": "fieldMoveBattleData.lua",
        }
    support = json.loads((root / "tools/references/move-support.json").read_text())
    return rows, support, handlers


def _ability_hooks(root):
    hooks = {}
    gaps = {}
    specimen = (root / "Source/domain/specimen.lua").read_text()
    for ident, reason in re.findall(r"\[(\d+)\]\s*=\s*\"([^\"]+)\"", specimen.split("acquisitionGaps", 1)[1].split("}", 1)[0]):
        gaps[int(ident)] = reason
    for relative in ("Source/battle",):
        for path in sorted((root / relative).rglob("*.lua")):
            text = path.read_text(errors="replace")
            for ident in re.findall(
                r"ability\s*==\s*(\d+)|livingAbility\s*\(\s*[^,]+,\s*(\d+)|moveUserAbility\s*\(\s*[^,]+,\s*(\d+)",
                text,
            ):
                number = next(part for part in ident if part)
                hooks.setdefault(int(number), []).append(f"{path.relative_to(root)}:ability")
    return {ident: sorted(set(paths)) for ident, paths in hooks.items()}, gaps


def _named_set(path, name):
    text = path.read_text()
    match = re.search(rf"local {name}\s*=\s*\{{([^}}]*)\}}", text)
    if not match:
        match = re.search(rf"{name}\s*=\s*\{{([^}}]*)\}}", text)
    if not match:
        return set()
    return set(re.findall(r"(\w+)\s*=", match.group(1)))


def _held_hooks(root):
    found = {}
    for relative in ("Source/battle", "Source/domain"):
        for path in sorted((root / relative).rglob("*.lua")):
            text = path.read_text(errors="replace")
            for key in re.findall(r'heldItem\s*==\s*"(\w+)"', text):
                found.setdefault(key, []).append(str(path.relative_to(root)))
    return {key: sorted(set(paths)) for key, paths in found.items()}


def _symbol_index(root):
    symbols = {}
    for relative in ("Source/data/items.lua", "Source/data/pickupData.lua", "Source/data/lightBall.lua"):
        text = (root / relative).read_text()
        for symbol, key in re.findall(r'\["([A-Z0-9_]+)"\]\s*=\s*"(\w+)"', text):
            symbols[symbol] = key
        for symbol, key in re.findall(r'ItemData\.bySymbol\.(\w+)\s*=\s*"(\w+)"', text):
            symbols[symbol] = key
    return symbols


def _code(line):
    return line.split(";", 1)[0].strip()


def _next_code(lines, start):
    for index in range(start, len(lines)):
        clean = _code(lines[index])
        if clean and not clean.endswith(":"):
            return index, clean
    return None


def _local_label(lines, index, name):
    start = 0
    for prior in range(index, -1, -1):
        if re.fullmatch(r"[A-Za-z_][\w]*:", _code(lines[prior])):
            start = prior
            break
    end = len(lines)
    for later in range(index + 1, len(lines)):
        if re.fullmatch(r"[A-Za-z_][\w]*:", _code(lines[later])):
            end = later
            break
    for at in range(start, end):
        clean = _code(lines[at])
        if clean == name or clean == name + ":":
            return at
    return None


def _engine_selected(pokered, move_names):
    const_to_key = {str(name).upper().replace(" ", "_"): key for key, name in move_names.items()}
    attacks = set()
    for line in (Path(pokered) / "constants/move_constants.asm").read_text().splitlines():
        clean = _code(line)
        if clean.startswith("DEF NUM_ATTACKS"):
            break
        match = re.match(r"const\s+([A-Z0-9_]+)", clean)
        if match:
            attacks.add(match.group(1))
    store = re.compile(r"ld \[(wPlayerSelectedMove|wEnemySelectedMove)\], a")
    found = {}
    for path in sorted((Path(pokered) / "engine/battle").rglob("*.asm")):
        lines = path.read_text().splitlines()
        relative = path.relative_to(pokered).as_posix()
        for index, line in enumerate(lines):
            match = re.match(r"ld a, ([A-Z0-9_]+)$", _code(line))
            if not match or match.group(1) not in attacks:
                continue
            key = const_to_key.get(match.group(1))
            if key is None:
                continue
            nxt = _next_code(lines, index + 1)
            if nxt is None:
                continue
            selected = store.match(nxt[1]) is not None
            if not selected:
                jump = re.match(r"jr(?: nz,| z,)? (\.\w+)$", nxt[1])
                if jump:
                    origin = _local_label(lines, nxt[0], jump.group(1))
                    dest = _next_code(lines, origin + 1) if origin is not None else None
                    selected = dest is not None and store.match(dest[1]) is not None
            if selected:
                found.setdefault(key, []).append(f"{relative}:{index + 1}")
    return {key: sorted(set(ids)) for key, ids in found.items()}


def _pokered_channels(symbols, move_names):
    import tools.inventory.world_inventory as world_inventory
    import world_extract
    root = world_inventory.pokered_root(None)
    entries, _meta = world_extract.build_entries(root)
    gifts = []
    for entry in entries:
        key = symbols.get(entry.get("item"))
        if key and not entry.get("inaccessible"):
            gifts.append({"item": key, "id": entry["id"]})
    return gifts, _engine_selected(root, move_names)


def load_campaign(root):
    root = Path(root)
    bundle = _learn_bundle(root)
    b2w2 = _b2w2_learnsets(root)
    definitions, marts, pickup_items = _items(root)
    names, slots, holdable = _specimen(root)
    machines, compatibility = _machines(root)
    edges = _evolutions(root)
    moves, support, field_handlers = _local_moves(root)
    battle = (root / "Source/battle/battle.lua").read_text()
    pokered_moves = _true_set(battle, "pokeredMove")
    metronome_banned = _true_set(battle, "metronomeBanned")
    engine_methods = set(re.findall(r"function Battle:(\w+)\(", battle))
    ability_hooks, ability_gaps = _ability_hooks(root)

    wild = []
    parties = []
    rewards = {"gifts": [], "pickups": [], "shops": [], "shop_ids": set()}
    hidden = json.loads((root / "Source/data/hiddenItems.json").read_text())
    for row in hidden["items"]:
        rewards["pickups"].append({"item": row["item"], "id": row["id"]})

    for path in _json_files(root):
        data = json.loads(path.read_text())
        relative = str(path.relative_to(root))
        for kind, species, level in _encounters(data):
            wild.append({"map": data.get("id") or relative, "kind": kind, "species": species, "level": level})
        if path.name in ("trainers.json", "story.json") or path.name == "policy.json" or "events.json" in path.name:
            for trainer_id, class_source, starter, party in _walk_parties(data):
                parties.append({
                    "id": trainer_id,
                    "class_source": class_source,
                    "starter": starter,
                    "file": relative,
                    "party": [{"species": mon["species"], "level": mon["level"]} for mon in party],
                })
        if path.name in ("events.json", "policy.json", "story.json", "hiddenItems.json", "sourceEvents.json"):
            _walk_values(data, rewards)
    cache = root / "Source/data/contentCache"
    if cache.is_dir():
        for path in sorted(cache.glob("*.json")):
            data = json.loads(path.read_text())
            items = data.get("items") if isinstance(data, dict) else None
            if not isinstance(items, dict):
                continue
            relative = str(path.relative_to(root))
            for bucket, values in items.items():
                if isinstance(values, list):
                    for value in values:
                        if isinstance(value, str):
                            rewards["pickups"].append({"item": value, "id": f"{relative}:{bucket}"})

    for path in sorted((root / "Source").rglob("*.lua")):
        if "dev" in path.parts or path.name in ("items.lua", "machineData.lua"):
            continue
        text = path.read_text(errors="replace")
        relative = str(path.relative_to(root))
        for item in re.findall(r'\{\s*item\s*=\s*"(\w+)"\s*\}', text):
            rewards["pickups"].append({"item": item, "id": relative})
        for item in re.findall(r'op\s*=\s*"add"\s*,\s*id\s*=\s*"(\w+)"', text):
            rewards["pickups"].append({"item": item, "id": relative})
    pokered_gifts, engine_moves = _pokered_channels(
        _symbol_index(root),
        {key: row.get("name") or "" for key, row in moves.items()},
    )
    rewards["pickups"].extend(pokered_gifts)

    story = (root / "Source/game/story.lua").read_text()
    starter_level = int(re.search(r"STARTER_LEVEL <const> = (\d+)", story).group(1))
    starters = re.findall(r'species = "(\w+)"', story.split("local BALLS", 1)[1].split("}", 1)[0])
    for species in starters:
        rewards["gifts"].append({"species": species, "level": starter_level, "id": "oaks_lab_starter"})

    wild_species = {row["species"] for row in wild}
    gift_species = {row["species"] for row in rewards["gifts"]}
    trade_text = (root / "Source/data/npcTrades/policy.json").read_text()
    trades = json.loads(trade_text)["trades"]
    trade_species = {row["offered"] for row in trades.values()}
    obtainable = _close(wild_species | gift_species | trade_species | set(starters), edges)

    bound_shops = set()
    for clerk, stock in marts.items():
        if clerk in rewards["shop_ids"]:
            for item in stock:
                bound_shops.add(item)
                rewards["shops"].append({"item": item, "id": clerk})

    return {
        "moves": moves,
        "support": support["moves"],
        "field_handlers": field_handlers,
        "bundle": bundle,
        "b2w2": b2w2,
        "definitions": definitions,
        "marts": marts,
        "pickup_items": pickup_items,
        "ability_names": names,
        "ability_slots": slots,
        "holdable": holdable,
        "machines": machines,
        "compatibility": compatibility,
        "wild": wild,
        "parties": parties,
        "gifts": rewards["gifts"],
        "pickups": rewards["pickups"],
        "shops": rewards["shops"],
        "shop_ids": sorted(rewards["shop_ids"]),
        "obtainable": obtainable,
        "starters": starters,
        "starter_level": starter_level,
        "trades": sorted(trade_species),
        "pokered_moves": pokered_moves,
        "metronome_banned": metronome_banned,
        "engine_methods": engine_methods,
        "ability_hooks": ability_hooks,
        "ability_gaps": ability_gaps,
        "held_hooks": _held_hooks(root),
        "stones": _named_set(root / "Source/domain/evolution.lua", "stones"),
        "balls": _named_set(root / "Source/domain/capture.lua", "balls"),
        "engine_moves": engine_moves,
    }
