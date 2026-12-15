"""Turn pinned pokered maps, scripts, and hidden tables into inventory entries."""

import re

from world_asm import AsmError, body_text, closure, integer, labels, read_text, records, strip_comment

HIDDEN_CATEGORY = {
    "HiddenItems": ("hidden_item", "item"),
    "HiddenCoins": ("hidden_coin", "coin"),
    "StartSlotMachine": ("optional_interaction", "slot_machine"),
    "OpenPokemonCenterPC": ("optional_interaction", "pc"),
    "PrintBenchGuyText": ("optional_interaction", "bench"),
    "OpenRedsPC": ("optional_interaction", "pc"),
    "BillsHousePC": ("optional_interaction", "pc"),
    "GymTrashScript": ("puzzle_state", "gym_trash"),
    "PrintCinnabarQuiz": ("puzzle_state", "cinnabar_quiz"),
    "Mansion1Script_Switches": ("puzzle_state", "mansion_switch"),
    "Mansion2Script_Switches": ("puzzle_state", "mansion_switch"),
    "Mansion3Script_Switches": ("puzzle_state", "mansion_switch"),
    "Mansion4Script_Switches": ("puzzle_state", "mansion_switch"),
    "GymStatues": ("sign", "gym_statue"),
    "PrintBookcaseText": ("sign", "bookcase"),
    "PrintBlackboardLinkCableText": ("sign", "blackboard"),
    "PrintTrashText": ("sign", "trash"),
    "PrintMagazinesText": ("sign", "magazine"),
    "PrintNotebookText": ("sign", "notebook"),
    "PrintIndigoPlateauHQText": ("sign", "plaque"),
    "DisplayOakLabEmailText": ("sign", "computer"),
    "DisplayOakLabLeftPoster": ("sign", "poster"),
    "DisplayOakLabRightPoster": ("sign", "poster"),
    "PrintRedSNESText": ("sign", "console"),
    "PrintNewBikeText": ("sign", "display"),
    "PrintFightingDojoText": ("sign", "scroll"),
    "PrintFightingDojoText2": ("sign", "scroll"),
    "PrintFightingDojoText3": ("sign", "scroll"),
    "AerodactylFossil": ("sign", "exhibit"),
    "KabutopsFossil": ("sign", "exhibit"),
    "Route15GateLeftBinoculars": ("sign", "binoculars"),
    "CableClubRightGameboy": ("transport_state", "cable_club"),
    "CableClubLeftGameboy": ("transport_state", "cable_club"),
}

SIGN_SPRITES = {"SPRITE_POKEDEX", "SPRITE_CLIPBOARD", "SPRITE_PAPER"}
ITEM_SPRITES = {"SPRITE_POKE_BALL", "SPRITE_FOSSIL", "SPRITE_OLD_AMBER"}
KEY_CHECKS = {"SECRET_KEY", "LIFT_KEY", "CARD_KEY", "S_S_TICKET"}
SKIP_GIFT_FILES = {"Daycare.asm"}
GYM_LEADERS = {
    "OPP_BROCK", "OPP_MISTY", "OPP_LT_SURGE", "OPP_ERIKA", "OPP_KOGA",
    "OPP_SABRINA", "OPP_BLAINE", "OPP_GIOVANNI", "OPP_LORELEI", "OPP_BRUNO",
    "OPP_AGATHA", "OPP_LANCE", "OPP_RIVAL3",
}


def map_index(root):
    lines = read_text(root, "constants/map_constants.asm")
    maps = []
    for row in records(lines, "map_const"):
        if len(row["args"]) != 3:
            raise AsmError("invalid map constant")
        name, width, height = row["args"]
        maps.append({
            "constant": name,
            "width": integer(width),
            "height": integer(height),
            "index": len(maps),
            "line": row["line"],
        })
    city_line = next(
        (number for number, line in enumerate(lines, 1) if strip_comment(line) == "DEF NUM_CITY_MAPS EQU const_value"),
        None,
    )
    if city_line is None:
        raise AsmError("NUM_CITY_MAPS missing")
    cities = sum(1 for item in maps if item["line"] < city_line)
    pointers = _header_pointers(root)
    if len(pointers) != len(maps):
        raise AsmError(f"header pointers {len(pointers)} != maps {len(maps)}")
    headers = _headers(root)
    objects = _object_files(root)
    for item, pointer in zip(maps, pointers):
        header = headers.get(pointer)
        if header is None:
            raise AsmError("missing header for " + pointer)
        item["header_label"] = pointer
        item["header_constant"] = header["constant"]
        item["script_name"] = header["name"]
        item["tileset"] = header["tileset"]
        item["header_file"] = header["file"]
        item["header_line"] = header["line"]
        item["object_file"] = objects.get(item["constant"])
        own_objects = item["object_file"] is not None
        item["owns_layout"] = own_objects
        if own_objects:
            item["connections"] = header["connections"]
            item["script_file"] = f"scripts/{header['name']}.asm"
        else:
            item["connections"] = []
            item["script_file"] = None
            if item["constant"] != header["constant"]:
                item["alias_of"] = header["constant"]
        if item["constant"].startswith("UNUSED") or item["width"] == 0:
            item["role"] = "unused"
        elif item["constant"].endswith("_COPY"):
            item["role"] = "copy"
        elif not own_objects:
            item["role"] = "alias"
        else:
            item["role"] = "playable"
    missing = sorted(set(objects) - {item["constant"] for item in maps})
    if missing:
        raise AsmError("object file is not a map constant: " + ", ".join(missing))
    return maps, cities


def _header_pointers(root):
    lines = read_text(root, "data/maps/map_header_pointers.asm")
    pointers = []
    for line in lines:
        match = re.match(r"\s*dw\s+(\w+)", strip_comment(line))
        if match and match[1].endswith("_h"):
            pointers.append(match[1])
    return pointers


def _headers(root):
    from pathlib import Path
    found = {}
    folder = Path(root) / "data/maps/headers"
    for path in sorted(folder.glob("*.asm")):
        relative = f"data/maps/headers/{path.name}"
        lines = read_text(root, relative)
        header_rows = records(lines, "map_header")
        if len(header_rows) != 1 or len(header_rows[0]["args"]) != 3:
            raise AsmError("invalid map header " + path.name)
        name, constant, tileset = header_rows[0]["args"]
        connections = []
        for row in records(lines, "connection"):
            if len(row["args"]) != 4:
                raise AsmError("invalid connection in " + path.name)
            direction, _target_name, target, offset = row["args"]
            connections.append({
                "direction": direction,
                "map": target,
                "offset": integer(offset),
                "line": row["line"],
            })
        found[name + "_h"] = {
            "name": name,
            "constant": constant,
            "tileset": tileset,
            "connections": connections,
            "file": relative,
            "line": header_rows[0]["line"],
        }
    return found


def _object_files(root):
    from pathlib import Path
    found = {}
    folder = Path(root) / "data/maps/objects"
    for path in sorted(folder.glob("*.asm")):
        relative = f"data/maps/objects/{path.name}"
        rows = records(read_text(root, relative), "def_warps_to")
        if len(rows) != 1 or len(rows[0]["args"]) != 1:
            raise AsmError("expected one def_warps_to in " + path.name)
        constant = rows[0]["args"][0]
        if constant in found:
            raise AsmError("duplicate object map " + constant)
        found[constant] = relative
    return found


def object_block(root, relative, constant, width, height):
    lines = read_text(root, relative)
    consts = [
        row["args"][0]
        for row in records(lines, "const_export")
        if row["args"] and "no corresponding object" not in row["comment"]
    ]
    answer = {"warps": [], "signs": [], "objects": [], "consts": consts}
    groups = (
        ("warp_event", "warps", (4,)),
        ("bg_event", "signs", (3,)),
        ("object_event", "objects", (6, 7, 8)),
    )
    for macro, key, expected in groups:
        for ordinal, row in enumerate(records(lines, macro), 1):
            args = row["args"]
            if len(args) not in expected:
                raise AsmError(f"invalid {macro} in {relative}:{row['line']}")
            x, y = integer(args[0]), integer(args[1])
            # map_const sizes are blocks. Object coordinates are tiles, 4 tiles per block.
            if width and height and not (0 <= x < width * 4 and 0 <= y < height * 4):
                raise AsmError(f"{macro} outside {constant}: {x},{y}")
            entry = {"ordinal": ordinal, "x": x, "y": y, "line": row["line"], "file": relative}
            if macro == "warp_event":
                entry["destination"] = args[2]
                entry["destination_warp"] = integer(args[3])
            elif macro == "bg_event":
                entry["text_id"] = args[2]
            else:
                if consts and len(consts) != len(records(lines, "object_event")):
                    raise AsmError(f"const_export count does not match objects in {relative}")
                entry.update(
                    sprite=args[2],
                    movement=args[3],
                    facing=args[4],
                    text_id=args[5],
                    extra=args[6:],
                    const=consts[ordinal - 1] if ordinal - 1 < len(consts) else None,
                )
            answer[key].append(entry)
    return answer


def text_index(root, relative):
    if relative is None:
        return {}, {}
    lines = read_text(root, relative)
    table = labels(lines)
    pointers = {}
    for row in records(lines, "dw_const"):
        if len(row["args"]) != 2:
            continue
        label, text_id = row["args"]
        if text_id.startswith("TEXT_"):
            pointers[text_id] = label
    return table, pointers


def _facts(table, names):
    rows = body_text(table, names)
    text = "\n".join(row[1] for row in rows)
    gives = []
    pokemon = []
    opponents = []
    badges = []
    keys = []
    for index, (line_number, clean, _comment) in enumerate(rows):
        if clean.startswith("call GiveItem") or clean.startswith("jp GiveItem"):
            item, quantity = _nearest_bc(rows, index)
            gives.append({"item": item, "quantity": quantity, "line": line_number})
        if "GivePokemon" in clean or clean.startswith("call AddPartyMon"):
            species, level = _nearest_species(rows, index)
            pokemon.append({"species": species, "level": level, "line": line_number, "op": clean.split()[0] if clean.startswith("call") else "AddPartyMon"})
        if clean == "ld [wCurOpponent], a":
            opponents.append({"value": _nearest_load(rows, index), "line": line_number})
        if clean == "ldh [hOaksAideRewardItem], a":
            gives.append({"item": _nearest_load(rows, index), "quantity": 1, "line": line_number})
        badge = re.search(r"\bbit\s+(BIT_[A-Z0-9_]*BADGE)\b", clean)
        if badge and "wObtainedBadges" in text:
            badges.append({"badge": badge[1], "line": line_number})
        for key in KEY_CHECKS:
            bag_check = "IsItemInBag" in text or "GetQuantityOfItemInBag" in text
            if re.search(rf"\bld\s+b,\s+{key}\b", clean) and bag_check and f"lb bc, {key}," not in text:
                keys.append({"key": key, "line": line_number})
    coins = _coin_rows(rows)
    return {
        "gives": gives,
        "pokemon": pokemon,
        "opponents": opponents,
        "badges": badges,
        "keys": keys,
        "talks": "TalkToTrainer" in text,
        "engages": "EngageMapTrainer" in text,
        "beats": "EVENT_BEAT_" in text,
        "text": text,
        "raw": "\n".join(line for name in names for _number, line in table[name]["lines"]),
        "coins": coins,
    }


def _nearest_bc(rows, index):
    for line_number, clean, _comment in reversed(rows[:index]):
        match = re.match(r"lb\s+bc,\s+([A-Za-z0-9_]+)\s*,\s*(\d+)", clean)
        if match:
            return match[1], int(match[2])
        if clean.endswith(":") or clean.startswith("text_asm"):
            break
    return None, None


def _nearest_species(rows, index):
    for _line_number, clean, _comment in reversed(rows[:index]):
        match = re.match(r"lb\s+bc,\s+([A-Za-z0-9_]+)\s*,\s*(\d+)", clean)
        if match:
            return match[1], int(match[2])
        match = re.match(r"ld\s+a,\s+([A-Z][A-Z0-9_]+)$", clean)
        if match and match[1] not in {"A", "B", "C", "D", "E", "H", "L"}:
            return match[1], None
        match = re.match(r"ld\s+a,\s+\[(w[A-Za-z0-9_]+)\]$", clean)
        if match:
            return match[1], None
    return None, None


def _nearest_load(rows, index):
    for _line_number, clean, _comment in reversed(rows[:index]):
        match = re.match(r"ld\s+a,\s+([A-Za-z0-9_$]+)$", clean)
        if match:
            return match[1]
    return None


def classify_map(root, spec):
    """Entries for one map that owns its layout, plus script-level rewards."""
    block = object_block(root, spec["object_file"], spec["constant"], spec["width"], spec["height"])
    table, pointers = text_index(root, spec["script_file"])
    entries = []
    map_id = spec["constant"]
    for warp in block["warps"]:
        kind = "puzzle_warp" if warp["destination"] == map_id else "warp"
        entries.append({
            "id": f"pokered:{map_id}:warps:{warp['ordinal']}",
            "category": "exit",
            "kind": kind,
            "map": map_id,
            "x": warp["x"],
            "y": warp["y"],
            "destination": warp["destination"],
            "destination_warp": warp["destination_warp"],
            "source_file": warp["file"],
            "source_line": warp["line"],
        })
    puzzle_warps = [item for item in entries if item["kind"] == "puzzle_warp"]
    if puzzle_warps:
        entries.append({
            "id": f"pokered:{map_id}:puzzle:same_map_warps",
            "category": "puzzle_state",
            "kind": "warp_pads",
            "map": map_id,
            "warp_ids": [item["id"] for item in puzzle_warps],
            "source_file": spec["object_file"],
            "source_line": puzzle_warps[0]["source_line"],
        })
    for sign in block["signs"]:
        entries.append({
            "id": f"pokered:{map_id}:background_events:{sign['ordinal']}",
            "category": "sign",
            "kind": "bg_event",
            "map": map_id,
            "x": sign["x"],
            "y": sign["y"],
            "text_id": sign["text_id"],
            "source_file": sign["file"],
            "source_line": sign["line"],
        })
    for direction in spec["connections"]:
        entries.append({
            "id": f"pokered:{map_id}:connection:{direction['direction']}",
            "category": "exit",
            "kind": "connection",
            "map": map_id,
            "direction": direction["direction"],
            "destination": direction["map"],
            "offset": direction["offset"],
            "source_file": spec["header_file"],
            "source_line": direction["line"],
        })
    claimed_gives = set()
    for obj in block["objects"]:
        label = pointers.get(obj["text_id"])
        names = closure(label, table, calls=False) if label else []
        own = [label] if label and label in table else []
        facts = _facts(table, names) if names else _empty_facts()
        own_facts = _facts(table, own) if own else _empty_facts()
        entry = _classify_object(root, map_id, obj, facts, own_facts, label)
        entries.append(entry)
        if entry["category"] == "trainer" and facts["gives"]:
            for give in facts["gives"]:
                claimed_gives.add(give["line"])
                entries.append(_reward_from_give(map_id, spec, give, "battle_reward", obj["ordinal"]))
        elif entry["category"] in {"gift", "one_shot_reward"}:
            for give in facts["gives"]:
                claimed_gives.add(give["line"])
            for mon in facts["pokemon"]:
                claimed_gives.add(mon["line"])
    _attach_script_battles(entries, table, block["consts"], map_id, spec)
    if spec["script_file"] and spec["script_file"].rsplit("/", 1)[-1] not in SKIP_GIFT_FILES:
        entries.extend(_unclaimed_script_rewards(root, spec, table, claimed_gives))
        entries.extend(_transport_from_script(spec, table, entries))
        entries.extend(_live_card_doors(spec, table))
        entries.extend(_arrow_puzzle(spec, table))
    return entries


def _empty_facts():
    return {"gives": [], "pokemon": [], "opponents": [], "badges": [], "keys": [], "talks": False, "engages": False, "beats": False, "text": "", "raw": "", "coins": []}


def _coin_rows(rows):
    found = []
    for index, (line_number, clean, _comment) in enumerate(rows):
        if clean != "ldh [hCoins + 1], a":
            continue
        window = "\n".join(text for _number, text, _comment in rows[index:index + 8])
        flag = re.search(r"SetEvent (EVENT_GOT_[A-Z0-9_]*COINS[A-Z0-9_]*)", window)
        if not flag:
            continue
        amount = _nearest_load(rows, index)
        coins = int(amount[1:], 10) if isinstance(amount, str) and amount.startswith("$") else None
        found.append({"coins": coins, "flag": flag[1], "line": line_number})
    return found


def _classify_object(root, map_id, obj, facts, own_facts, label):
    base = {
        "id": f"pokered:{map_id}:objects:{obj['ordinal']}",
        "map": map_id,
        "x": obj["x"],
        "y": obj["y"],
        "sprite": obj["sprite"],
        "text_id": obj["text_id"],
        "const": obj["const"],
        "source_file": obj["file"],
        "source_line": obj["line"],
        "script_label": label,
    }
    extra = obj["extra"]
    if obj["sprite"] == "SPRITE_BOULDER":
        base.update(category="puzzle_state", kind="boulder")
        return base
    if len(extra) == 2 and extra[0].startswith("OPP_"):
        base.update(category="trainer", kind="map_trainer", trainer_class=extra[0], trainer_number=integer(extra[1]), scripted=False)
        if facts["engages"] and not facts["talks"]:
            base["scripted"] = True
            if extra[0] in GYM_LEADERS:
                base["kind"] = "leader"
        if facts["opponents"]:
            base["scripted"] = True
            base["battle_opponent"] = facts["opponents"][0]["value"]
            base["battle_line"] = facts["opponents"][0]["line"]
        return base
    if len(extra) == 2:
        base.update(
            category="trainer",
            kind="static_pokemon",
            species=extra[0],
            level=integer(extra[1]),
            scripted=True,
        )
        if obj["sprite"] == "SPRITE_SNORLAX" or extra[0] == "SNORLAX":
            base["transport_block"] = "poke_flute"
        return base
    if len(extra) == 1:
        base.update(category="one_shot_reward", kind="ground_item", item=extra[0])
        return base
    if obj["sprite"] == "SPRITE_SNORLAX" or (facts["opponents"] and facts["opponents"][0]["value"] == "SNORLAX"):
        base.update(category="trainer", kind="static_pokemon", species="SNORLAX", scripted=True, transport_block="poke_flute")
        if facts["opponents"]:
            base["battle_opponent"] = facts["opponents"][0]["value"]
            base["battle_line"] = facts["opponents"][0]["line"]
        return base
    if facts["talks"] or facts["engages"] or _opponent_is_trainer(facts):
        base.update(category="trainer", kind="scripted", scripted=True)
        if facts["opponents"]:
            base["battle_opponent"] = facts["opponents"][0]["value"]
            base["battle_line"] = facts["opponents"][0]["line"]
        return base
    if facts["pokemon"] or _starter_species(own_facts):
        species = _starter_species(own_facts) or facts["pokemon"][0]["species"]
        level = facts["pokemon"][0]["level"] if facts["pokemon"] else 5
        base.update(category="gift", kind="pokemon", species=species, level=level)
        return base
    if facts.get("coins"):
        coin = facts["coins"][0]
        base.update(category="gift", kind="coins", coins=coin["coins"], flag=coin["flag"])
        return base
    if "DoInGameTradeDialogue" in facts["text"] or "[wWhichTrade]" in facts["text"]:
        trade = _matching_trade(root, facts.get("raw", ""))
        base.update(category="gift", kind="npc_trade")
        if trade:
            base.update(give_species=trade["give_species"], get_species=trade["get_species"], nickname=trade["nickname"])
        return base
    if facts["gives"]:
        kind = "pickup" if obj["sprite"] in ITEM_SPRITES else "npc_item"
        category = "one_shot_reward" if obj["sprite"] in ITEM_SPRITES else "gift"
        give = facts["gives"][0]
        base.update(category=category, kind=kind, item=give["item"], quantity=give["quantity"])
        return base
    if obj["text_id"].endswith("_ITEM") or (label or "").endswith("PickUpItemText"):
        base.update(category="one_shot_reward", kind="ground_item")
        return base
    if obj["sprite"] == "SPRITE_GUARD" and facts["badges"]:
        base.update(category="transport_state", kind="badge_gate", badge=facts["badges"][0]["badge"])
        return base
    if "CheckForBadge" in facts["text"] or ("wObtainedBadges" in facts["text"] and "FLAG_TEST" in facts["text"]):
        flags = re.findall(r"EVENT_PASSED_[A-Z0-9_]+", facts["text"])
        base.update(category="transport_state", kind="badge_gate", badge=flags[0] if flags else "badge")
        return base
    if facts["keys"]:
        base.update(category="transport_state", kind="key_gate", key=facts["keys"][0]["key"])
        return base
    if obj["sprite"] in SIGN_SPRITES:
        base.update(category="sign", kind="object")
        return base
    base.update(category="optional_interaction", kind=_service_kind(obj["sprite"]))
    return base


def _opponent_is_trainer(facts):
    return any((item["value"] or "").startswith("OPP_") or item["value"] in {"RESTLESS_SOUL", "WEEDLE"} for item in facts["opponents"])


def _starter_species(facts):
    found = None
    for line in facts["text"].splitlines():
        match = re.match(r"ld\s+a,\s+(STARTER[123])$", line)
        if match:
            found = match[1]
    return found


def _attach_script_battles(entries, table, consts, map_id, spec):
    """Battles started by the map script, not by the object's own text."""
    if not table:
        return
    by_const = {entry.get("const"): entry for entry in entries if entry.get("map") == map_id and entry.get("const")}
    known = set(consts)
    for name, body in table.items():
        rows = [(line_number, strip_comment(line)) for line_number, line in body["lines"]]
        stores = [index for index, (_line_number, clean) in enumerate(rows) if clean == "ld [wCurOpponent], a"]
        if not stores:
            continue
        shaped = [(line_number, clean, "") for line_number, clean in rows]
        opponent = _nearest_load(shaped, stores[0])
        window = rows[max(0, stores[0] - 40):stores[0] + 30]
        mentioned = [
            token
            for _line_number, clean in window
            for token in re.findall(r"\b([A-Z][A-Z0-9_]*)\b", clean)
            if token in known
        ]
        text_ids = [
            token
            for _line_number, clean in window
            for token in re.findall(r"\b(TEXT_[A-Z0-9_]+)\b", clean)
        ]
        by_text = {entry.get("text_id"): entry for entry in by_const.values() if entry.get("text_id")}
        target = next((by_const[const] for const in mentioned if const in by_const), None)
        if target is None:
            target = next((by_text[text_id] for text_id in text_ids if text_id in by_text), None)
        if target is None and opponent == "SNORLAX":
            target = next((entry for entry in by_const.values() if entry.get("sprite") == "SPRITE_SNORLAX"), None)
        if target is None and isinstance(opponent, str) and opponent.startswith("OPP_RIVAL"):
            blues = [entry for entry in by_const.values() if entry.get("sprite") == "SPRITE_BLUE" and not entry.get("battle_opponent")]
            if len(blues) == 1:
                target = blues[0]
        line_number = rows[stores[0]][0]
        if target is None:
            if any(entry.get("map") == map_id and entry.get("category") == "trainer" and entry.get("battle_opponent") == opponent for entry in entries):
                continue
            entries.append({
                "id": f"pokered:{map_id}:script:battle:{name}",
                "category": "trainer",
                "kind": "scripted",
                "map": map_id,
                "scripted": True,
                "battle_opponent": opponent,
                "script_label": name,
                "source_file": spec["script_file"],
                "source_line": line_number,
            })
            continue
        target["scripted"] = True
        target["battle_opponent"] = opponent
        target["battle_line"] = line_number
        if target["category"] != "trainer":
            target["category"] = "trainer"
            target["kind"] = "scripted"
        elif target.get("kind") == "map_trainer" and opponent and not str(opponent).startswith("OPP_"):
            target["kind"] = "static_pokemon"
            target["species"] = opponent
        elif target.get("kind") == "map_trainer" and opponent and opponent != target.get("trainer_class"):
            target["kind"] = "scripted"


def _row_index(rows, line_number):
    for index, (number, _clean) in enumerate(rows):
        if number == line_number:
            return index
    return 0


def _service_kind(sprite):
    return {
        "SPRITE_NURSE": "pokemon_center",
        "SPRITE_CLERK": "mart",
        "SPRITE_LINK_RECEPTIONIST": "link_receptionist",
        "SPRITE_BIKE_SHOP_CLERK": "bike_shop",
        "SPRITE_SAFARI_ZONE_WORKER": "safari",
        "SPRITE_FISHING_GURU": "fishing",
    }.get(sprite, "dialog")


def _reward_from_give(map_id, spec, give, kind, ordinal):
    return {
        "id": f"pokered:{map_id}:script:{give['line']}:{give['item'] or 'item'}",
        "category": "one_shot_reward",
        "kind": kind,
        "map": map_id,
        "item": give["item"],
        "quantity": give["quantity"],
        "trainer_object": ordinal,
        "source_file": spec["script_file"],
        "source_line": give["line"],
    }


def _unclaimed_script_rewards(root, spec, table, claimed):
    del root
    facts = _facts(table, list(table))
    entries = []
    map_id = spec["constant"]
    for give in facts["gives"]:
        if give["line"] in claimed or give["item"] is None:
            continue
        label = _label_at(table, give["line"])
        beat = label and "EVENT_BEAT_" in "\n".join(line for _n, line, _c in body_text(table, [label]))
        entries.append({
            "id": f"pokered:{map_id}:script:{give['line']}:{give['item']}",
            "category": "one_shot_reward" if beat else "gift",
            "kind": "battle_reward" if beat else "script_item",
            "map": map_id,
            "item": give["item"],
            "quantity": give["quantity"],
            "script_label": label,
            "source_file": spec["script_file"],
            "source_line": give["line"],
        })
    for mon in facts["pokemon"]:
        if mon["line"] in claimed:
            continue
        entries.append({
            "id": f"pokered:{map_id}:script:{mon['line']}:{mon['species'] or 'pokemon'}",
            "category": "gift",
            "kind": "pokemon",
            "map": map_id,
            "species": mon["species"],
            "level": mon["level"],
            "script_label": _label_at(table, mon["line"]),
            "source_file": spec["script_file"],
            "source_line": mon["line"],
        })
    return entries


def _label_at(table, line_number):
    found = None
    for name, body in table.items():
        if body["line"] <= line_number:
            if found is None or body["line"] > table[found]["line"]:
                found = name
    return found


def _live_card_doors(spec, table):
    entries = []
    if not table:
        return entries
    ordinal = 0
    for name, body in table.items():
        capture = "GateCoord" in name
        for line_number, line in body["lines"]:
            clean = strip_comment(line)
            if clean.startswith(".GateCoordinates") or clean.startswith("GateCoord"):
                capture = True
                continue
            if not capture:
                continue
            match = re.match(r"dbmapcoord\s+(\d+)\s*,\s*(\d+)", clean)
            if match:
                ordinal += 1
                entries.append({
                    "id": f"pokered:{spec['constant']}:transport:card_door:{ordinal}",
                    "category": "transport_state",
                    "kind": "card_key_door",
                    "map": spec["constant"],
                    "x": int(match[1]),
                    "y": int(match[2]),
                    "unused": False,
                    "source_file": spec["script_file"],
                    "source_line": line_number,
                })
                continue
            capture = False
    return entries


def _arrow_puzzle(spec, table):
    if not table:
        return []
    for name, body in table.items():
        for line_number, line in body["lines"]:
            if "DecodeArrowMovementRLE" not in strip_comment(line):
                continue
            return [{
                "id": f"pokered:{spec['constant']}:puzzle:arrow_tiles",
                "category": "puzzle_state",
                "kind": "arrow_tiles",
                "map": spec["constant"],
                "script_label": name,
                "source_file": spec["script_file"],
                "source_line": line_number,
            }]
    return []


def _transport_from_script(spec, table, existing):
    facts = _facts(table, list(table))
    entries = []
    map_id = spec["constant"]
    object_badges = {entry.get("badge") for entry in existing if entry.get("map") == map_id and entry.get("badge")}
    if "GATE" in map_id or map_id in {"ROUTE_23", "VIRIDIAN_CITY"}:
        seen_badges = set(object_badges)
        for badge in facts["badges"]:
            if badge["badge"] in seen_badges:
                continue
            seen_badges.add(badge["badge"])
            entries.append({
                "id": f"pokered:{map_id}:transport:{badge['badge']}",
                "category": "transport_state",
                "kind": "badge_check",
                "map": map_id,
                "badge": badge["badge"],
                "source_file": spec["script_file"],
                "source_line": badge["line"],
            })
    if _script_contains(table, "BIT_GAVE_SAFFRON_GUARDS_DRINK"):
        entries.append({
            "id": f"pokered:{map_id}:transport:saffron_drink",
            "category": "transport_state",
            "kind": "drink_gate",
            "map": map_id,
            "flag": "BIT_GAVE_SAFFRON_GUARDS_DRINK",
            "source_file": spec["script_file"],
            "source_line": _instruction_line(table, "bit BIT_GAVE_SAFFRON_GUARDS_DRINK, a"),
        })
    object_keys = {entry.get("key") for entry in existing if entry.get("map") == map_id and entry.get("key")}
    seen_keys = set(object_keys)
    for key in facts["keys"]:
        if key["key"] in seen_keys:
            continue
        seen_keys.add(key["key"])
        entries.append({
            "id": f"pokered:{map_id}:transport:{key['key']}",
            "category": "transport_state",
            "kind": "key_gate",
            "map": map_id,
            "key": key["key"],
            "source_file": spec["script_file"],
            "source_line": key["line"],
        })
    if "DisplayElevatorFloorMenu" in facts["text"] or "ElevatorFloors" in facts["text"] or spec["script_name"].endswith("Elevator"):
        floors = _elevator_floors(table)
        entries.append({
            "id": f"pokered:{map_id}:transport:elevator",
            "category": "transport_state",
            "kind": "elevator",
            "map": map_id,
            "floors": floors,
            "source_file": spec["script_file"],
            "source_line": 1,
        })
    if "ld [wSafariSteps], a" in facts["text"]:
        entries.append({
            "id": f"pokered:{map_id}:transport:safari_steps",
            "category": "transport_state",
            "kind": "safari",
            "map": map_id,
            "source_file": spec["script_file"],
            "source_line": _instruction_line(table, "ld [wSafariSteps], a"),
        })
    anne_line = _event_set_line(table, "EVENT_SS_ANNE_LEFT")
    if anne_line is not None:
        entries.append({
            "id": f"pokered:{map_id}:transport:ss_anne_left",
            "category": "transport_state",
            "kind": "ship",
            "map": map_id,
            "flag": "EVENT_SS_ANNE_LEFT",
            "source_file": spec["script_file"],
            "source_line": anne_line,
        })
    return entries


def _script_contains(table, needle):
    for body in table.values():
        for _line_number, line in body["lines"]:
            if needle in strip_comment(line):
                return True
    return False


def _instruction_line(table, instruction):
    for body in table.values():
        for line_number, line in body["lines"]:
            if strip_comment(line) == instruction:
                return line_number
    return 1


def _event_set_line(table, flag):
    for body in table.values():
        for line_number, line in body["lines"]:
            clean = strip_comment(line)
            if flag in clean and clean.startswith("SetEvent"):
                return line_number
    return None


def _elevator_floors(table):
    floors = []
    for name, body in table.items():
        if not name.endswith("Floors"):
            continue
        for _line_number, line in body["lines"]:
            clean = strip_comment(line)
            if clean.startswith("db "):
                floors.extend(part.strip() for part in clean[3:].split(",") if part.strip().startswith("FLOOR_"))
            elif clean and not clean.startswith("db"):
                break
    return floors


def hidden_entries(root):
    lines = read_text(root, "data/events/hidden_events.asm")
    current = None
    ordinal = 0
    entries = []
    for line_number, line in enumerate(lines, 1):
        clean = strip_comment(line)
        match = re.match(r"hidden_events_for\s+(\w+)", clean)
        if match:
            current = match[1]
            ordinal = 0
            continue
        match = re.match(r"(hidden_event|hidden_text_predef)\s+(.*)", clean)
        if not match or current is None:
            continue
        ordinal += 1
        args = [part.strip() for part in match[2].split(",") if part.strip()]
        if len(args) != 4:
            raise AsmError(f"invalid hidden event at {line_number}")
        handler = args[2]
        if handler not in HIDDEN_CATEGORY:
            raise AsmError("unclassified hidden handler " + handler)
        category, kind = HIDDEN_CATEGORY[handler]
        comment = line.split(";", 1)[1].strip() if ";" in line else ""
        entry = {
            "id": f"pokered:{current}:hidden:{ordinal}",
            "category": category,
            "kind": kind,
            "map": current,
            "x": integer(args[0]),
            "y": integer(args[1]),
            "handler": handler,
            "argument": args[3],
            "source_file": "data/events/hidden_events.asm",
            "source_line": line_number,
        }
        if "inaccessible" in comment:
            entry["inaccessible"] = True
        if category == "hidden_item":
            entry["item"] = args[3]
        entries.append(entry)
    return entries


def hidden_coord_check(root, entries):
    item_coords = [
        (row["args"][0], integer(row["args"][1]), integer(row["args"][2]))
        for row in records(read_text(root, "data/events/hidden_item_coords.asm"), "hidden_item")
    ]
    coin_coords = [
        (row["args"][0], integer(row["args"][1]), integer(row["args"][2]))
        for row in records(read_text(root, "data/events/hidden_coins.asm"), "hidden_coin")
    ]
    items = [(item["map"], item["x"], item["y"]) for item in entries if item["category"] == "hidden_item"]
    coins = [(item["map"], item["x"], item["y"]) for item in entries if item["category"] == "hidden_coin"]
    if sorted(items) != sorted(item_coords):
        raise AsmError("hidden item events do not match hidden_item_coords.asm")
    if sorted(coins) != sorted(coin_coords):
        raise AsmError("hidden coin events do not match hidden_coins.asm")
    if len(items) != 54 or len(coins) != 12:
        raise AsmError(f"expected 54 hidden items and 12 coins, found {len(items)} and {len(coins)}")


def _trade_table(root):
    cached = getattr(_trade_table, "cache", None)
    if cached and cached[0] == str(root):
        return cached[1]
    rows = records(read_text(root, "data/events/trades.asm"), "npctrade")
    names = [row["args"][0] for row in records(read_text(root, "constants/script_constants.asm"), "const") if row["args"] and row["args"][0].startswith("TRADE_FOR_")]
    entries = []
    for index, row in enumerate(rows, 1):
        if len(row["args"]) != 4:
            raise AsmError("invalid npctrade")
        give, get, dialog, nickname = row["args"]
        comment = row["comment"]
        match = re.search(r"used in ([A-Z0-9_]+)", comment)
        unused = "unused" in comment and match is None
        entry = {
            "id": f"pokered:trade:{index}",
            "category": "gift",
            "kind": "npc_trade",
            "map": match[1] if match else None,
            "trade": names[index - 1] if index - 1 < len(names) else None,
            "give_species": give,
            "get_species": get,
            "dialog": dialog,
            "nickname": nickname.strip('"'),
            "source_file": "data/events/trades.asm",
            "source_line": row["line"],
        }
        if unused:
            entry["unused"] = True
        entries.append(entry)
    if len(entries) != len(names):
        raise AsmError("trade rows do not match TRADE_FOR constants")
    _trade_table.cache = (str(root), entries)
    return entries


def _matching_trade(root, raw):
    match = re.search(r"(TRADE_FOR_[A-Z0-9_]+)", raw)
    if not match:
        return None
    for row in _trade_table(root):
        if row.get("trade") == match[1]:
            return row
    return None


def trade_entries(root):
    return [row for row in _trade_table(root) if row.get("unused")]


def card_key_entries(root):
    lines = read_text(root, "data/events/card_key_coords.asm")
    entries = []
    table = None
    ordinal = 0
    for line_number, line in enumerate(lines, 1):
        clean = strip_comment(line)
        match = re.match(r"(CardKeyTable\d):", line)
        if match:
            table = match[1]
            continue
        if not clean.startswith("db ") or table is None:
            continue
        args = [part.strip() for part in clean[3:].split(",")]
        if args[0] == "-1":
            table = None
            continue
        if len(args) != 4:
            raise AsmError("invalid card key row")
        ordinal += 1
        entries.append({
            "id": f"pokered:card_key:{ordinal}",
            "category": "transport_state",
            "kind": "unused_card_key_table",
            "map": args[0],
            "y": integer(args[1]),
            "x": integer(args[2]),
            "gate": integer(args[3]),
            "table": table,
            "unused": True,
            "source_file": "data/events/card_key_coords.asm",
            "source_line": line_number,
        })
    return entries


def fly_entries(maps, city_count):
    entries = []
    for spec in maps[:city_count]:
        entries.append({
            "id": f"pokered:{spec['constant']}:transport:fly",
            "category": "transport_state",
            "kind": "fly",
            "map": spec["constant"],
            "map_index": spec["index"],
            "source_file": "engine/items/town_map.asm",
            "source_line": 254,
        })
    return entries


def map_entries(maps):
    entries = []
    for spec in maps:
        entry = {
            "id": f"pokered:{spec['constant']}",
            "category": "map",
            "kind": spec["role"],
            "map": spec["constant"],
            "width": spec["width"],
            "height": spec["height"],
            "map_index": spec["index"],
            "tileset": spec["tileset"],
            "source_file": "constants/map_constants.asm",
            "source_line": spec["line"],
        }
        if spec.get("alias_of"):
            entry["alias_of"] = spec["alias_of"]
        if spec["owns_layout"]:
            entry["object_file"] = spec["object_file"]
            entry["script_file"] = spec["script_file"]
        entries.append(entry)
    return entries


def build_entries(root):
    maps, cities = map_index(root)
    entries = map_entries(maps)
    entries.extend(fly_entries(maps, cities))
    for spec in maps:
        if spec["owns_layout"]:
            entries.extend(classify_map(root, spec))
    hidden = hidden_entries(root)
    hidden_coord_check(root, hidden)
    entries.extend(hidden)
    entries.extend(trade_entries(root))
    entries.extend(card_key_entries(root))
    return entries, {"maps": len(maps), "cities": cities}
