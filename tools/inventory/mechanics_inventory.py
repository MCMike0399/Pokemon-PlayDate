"""Deterministic mechanics exposure inventory.

Rebuilds docs/validation/inventory-mechanics.json from the repo and the
pinned Showdown gen5 chain. The same checkout and pin bytes produce the
same JSON. B2W2 learnsets are retained and are not a campaign channel.
"""
import argparse
import json
import re
from pathlib import Path

from tools.inventory.mechanics_exposure import load_campaign, trainer_moves
from tools.inventory.mechanics_showdown import (
    REV,
    load_abilities,
    load_items,
    load_moves,
    normalize_name,
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "docs/validation/inventory-mechanics.json"

STAT_NAMES = {
    "evasion": "eva",
    "accuracy": "acc",
    "atk": "atk",
    "def": "def",
    "spa": "spa",
    "spd": "spd",
    "spe": "spe",
}
STATUS_NAMES = {
    "brn": "burn",
    "par": "paralyze",
    "frz": "freeze",
    "psn": "poison",
    "tox": "badPoison",
    "slp": "sleep",
    "confusion": "confuse",
    "flinch": "flinch",
}
EFFECT_CALLBACKS = {
    "onHit",
    "onTry",
    "onTryHit",
    "onTryMove",
    "onModifyMove",
    "basePowerCallback",
    "damageCallback",
    "beforeMoveCallback",
    "onPrepareHit",
    "onAfterMove",
    "onAfterHit",
    "onMoveFail",
    "beforeTurnCallback",
    "onBasePower",
    "onHitSide",
    "onHitField",
}
CRIT_STAGE = {1: 0, 2: 1}


def _unique(rows):
    return sorted(set(rows))


def _showdown_accuracy(value):
    if value is True:
        return 0
    if isinstance(value, int):
        return value
    return None


def _local_boosts(text):
    found = []
    for stat, amount in re.findall(r'ModifyStat\s*\(\s*[^,]+,\s*"(\w+)"\s*,\s*(-?\d+)\s*\)', text):
        found.append((stat, int(amount)))
    return sorted(found)


def _local_statuses(text):
    return sorted(set(re.findall(r'ApplyStatus\s*\(\s*[^,]+,\s*"(\w+)"\s*\)', text)))


def _local_chances(text):
    return sorted(int(value) for value in re.findall(r"Chance\s*\(\s*(\d+)\s*\)", text))


def _showdown_boosts(value):
    if not isinstance(value, dict):
        return []
    found = []
    for stat, amount in value.items():
        if stat.startswith("_"):
            continue
        if isinstance(amount, int):
            found.append((STAT_NAMES.get(stat, stat), amount))
    return sorted(found)


def compare_move(key, local, showdown, support_entry, engine_methods):
    diffs = []
    uncovered = []
    if showdown is None:
        return {
            "verdict": "no_showdown",
            "diffs": [],
            "uncovered_callbacks": [],
            "support": support_entry,
        }
    power = showdown.get("basePower")
    if not isinstance(power, int):
        power = 0
    if local["power"] != power:
        diffs.append(f"power:{local['power']}!={power}")
    accuracy = _showdown_accuracy(showdown.get("accuracy"))
    if accuracy is None or local["accuracy"] != accuracy:
        diffs.append(f"accuracy:{local['accuracy']}!={showdown.get('accuracy')}")
    if local["pp"] != showdown.get("pp"):
        diffs.append(f"pp:{local['pp']}!={showdown.get('pp')}")
    if local["type"] != str(showdown.get("type", "")).lower():
        diffs.append(f"type:{local['type']}!={showdown.get('type')}")
    if local["category"] != str(showdown.get("category", "")).lower():
        diffs.append(f"category:{local['category']}!={showdown.get('category')}")
    priority = showdown.get("priority") or 0
    if local["priority"] != priority:
        diffs.append(f"priority:{local['priority']}!={priority}")
    crit_ratio = showdown.get("critRatio") or 1
    if crit_ratio not in CRIT_STAGE:
        uncovered.append(f"critRatio:{crit_ratio}")
    elif local["critStage"] != CRIT_STAGE[crit_ratio]:
        diffs.append(f"critStage:{local['critStage']}!={CRIT_STAGE[crit_ratio]}")
    if isinstance(showdown.get("drain"), list) and len(showdown["drain"]) == 2:
        expected = round(100 * showdown["drain"][0] / showdown["drain"][1])
        if local.get("drain") != expected:
            diffs.append(f"drain:{local.get('drain')}!={expected}")
    if isinstance(showdown.get("recoil"), list) and len(showdown["recoil"]) == 2:
        expected = round(100 * showdown["recoil"][0] / showdown["recoil"][1])
        local_recoil = local.get("recoil")
        if local_recoil is None and isinstance(local.get("drain"), int) and local["drain"] < 0:
            local_recoil = -local["drain"]
        if local_recoil != expected:
            diffs.append(f"recoil:{local_recoil}!={expected}")
    multihit = showdown.get("multihit")
    if isinstance(multihit, list) and len(multihit) == 2:
        if local.get("minHits") != multihit[0] or local.get("maxHits") != multihit[1]:
            diffs.append(f"multihit:{local.get('minHits')}-{local.get('maxHits')}!={multihit}")
    elif isinstance(multihit, int):
        if local.get("minHits") != multihit or local.get("maxHits") != multihit:
            diffs.append(f"multihit:{local.get('minHits')}-{local.get('maxHits')}!={multihit}")
    body = local["effects"] + "\n" + local["secondaries"]
    showdown_boosts = _showdown_boosts(showdown.get("boosts"))
    secondary = showdown.get("secondary") if isinstance(showdown.get("secondary"), dict) else {}
    self_effect = showdown.get("self") if isinstance(showdown.get("self"), dict) else {}
    showdown_boosts = sorted(set(
        showdown_boosts
        + _showdown_boosts(secondary.get("boosts"))
        + _showdown_boosts(self_effect.get("boosts"))
    ))
    local_boosts = _local_boosts(body)
    if showdown_boosts and showdown_boosts != local_boosts:
        diffs.append(f"boosts:{local_boosts}!={showdown_boosts}")
    expected_statuses = []
    volatiles = []
    for source in (showdown, secondary, self_effect):
        if isinstance(source.get("status"), str):
            expected_statuses.append(STATUS_NAMES.get(source["status"], source["status"]))
        volatile = source.get("volatileStatus")
        if isinstance(volatile, str):
            if volatile in STATUS_NAMES and volatile in ("confusion", "flinch"):
                expected_statuses.append(STATUS_NAMES[volatile])
            else:
                volatiles.append(volatile)
    expected_statuses = sorted(set(expected_statuses))
    local_statuses = _local_statuses(body)
    if expected_statuses and expected_statuses != local_statuses:
        diffs.append(f"status:{local_statuses}!={expected_statuses}")
    if isinstance(secondary.get("chance"), int):
        chances = _local_chances(body)
        if secondary["chance"] not in chances:
            diffs.append(f"chance:{chances}!={secondary['chance']}")
    functions = set(showdown.get("_functions") or [])
    coarse = []
    named_effect = bool(re.search(r"\b(?!ModifyStat|ApplyStatus|SecondaryEffect|When|Chance)\w+Effect\s*\(", body))
    for name in sorted(functions & EFFECT_CALLBACKS):
        covered = False
        coarse_cover = False
        if name == "onTryMove" and local.get("chargeRule"):
            coarse_cover = True
        elif name == "onModifyMove" and local.get("weatherAccuracy"):
            coarse_cover = True
        elif name in ("onBasePower", "basePowerCallback") and (local["powerRule"] or local.get("sandWeakened")):
            coarse_cover = True
        elif name == "damageCallback" and local["damageRule"]:
            coarse_cover = True
        elif name in ("beforeMoveCallback", "beforeTurnCallback") and local["damageRule"]:
            coarse_cover = True
        elif name in ("onTry", "onTryHit") and local["attemptRule"]:
            coarse_cover = True
        elif name in ("onHit", "onTry", "onTryHit", "onTryMove") and key in engine_methods:
            coarse_cover = True
        elif name in ("onHit", "onTry", "onTryHit") and (named_effect or local.get("selfDestruct")):
            coarse_cover = True
        elif name == "onAfterMove" and local.get("lockRule"):
            coarse_cover = True
        if covered:
            continue
        if coarse_cover:
            coarse.append(name)
        else:
            uncovered.append(name)
    volatile_hook = named_effect or local.get("lockRule") or local.get("recharge") or local["damageRule"] or bool(local.get("chargeRule"))
    for name in volatiles:
        if volatile_hook:
            coarse.append("volatile:" + name)
        else:
            uncovered.append("volatile:" + name)
    gap = support_entry.get("gap") if isinstance(support_entry, dict) else None
    handler = None
    if isinstance(support_entry, dict):
        handler = support_entry.get("handler")
    if diffs:
        verdict = "wrong"
    elif uncovered:
        verdict = "unimplemented"
    elif coarse or gap:
        verdict = "partial"
    else:
        verdict = "aligned"
    return {
        "verdict": verdict,
        "diffs": diffs,
        "uncovered_callbacks": uncovered,
        "coarse_callbacks": coarse,
        "support_handler": handler,
        "support_gap": gap,
        "showdown_functions": sorted(functions),
    }


def _channel(rows):
    return {"count": len(rows), "ids": rows}


def _native_held_rows(root, campaign, showdown_by_name, item_gifts, item_shops):
    specs = json.loads((Path(root) / "docs/validation/coverage-evidence/held-native-index.json").read_text())["items"]
    pickup = set(campaign["pickup_items"].values())
    rows = []
    for spec in specs:
        key = spec["canonicalId"]
        local = campaign["definitions"].get(key) or {
            "name": spec.get("modern_pkhex_display") or key,
            "category": "held",
            "effect": spec.get("effectFamily"),
        }
        showdown = showdown_by_name.get(normalize_name(local.get("name") or key))
        functions = sorted(
            name for name in (showdown.get("_functions") or [])
            if name.startswith("on")
        ) if showdown else []
        effect = local.get("effect")
        category = local.get("category")
        declared = effect in ("heal", "cure", "pp", "revive", "fullRestore", "statStage", "evolution")
        hooks = campaign["held_hooks"].get(key, [])
        if category in ("tm", "hm"):
            verdict = "machine"
        elif category == "key" or key in campaign["stones"]:
            verdict = "field_item"
        elif key in campaign["balls"]:
            verdict = "partial"
        elif functions and hooks:
            verdict = "partial"
        elif functions or effect == "unsupported":
            verdict = "unimplemented"
        elif showdown is None and declared:
            verdict = "local_declared"
        elif showdown is None:
            verdict = "no_showdown"
        else:
            verdict = "aligned"
        gifts = _unique(item_gifts.get(key, []))
        shops = _unique(item_shops.get(key, []))
        wild = [f"wild:{species}" for species in spec.get("current_wild_species") or []]
        pickup_source = ["pickup"] if key in pickup else []
        acquired = bool(gifts or shops or wild or pickup_source)
        rows.append({
            "kind": "held_item",
            "key": key,
            "name": local.get("name"),
            "gen5_id": spec.get("gen5Id"),
            "exposure": {
                "pokered_learnset": {"count": 0, "ids": []},
                "trainers": {"count": 0, "ids": []},
                "wild": _channel(wild),
                "machines": {"count": 0, "ids": []},
                "gifts": _channel(gifts),
                "shops": _channel(shops),
                "indirect": _channel(pickup_source),
                "legacy_save": {"representable": isinstance(campaign["holdable"].get(key), int), "versions": "5-8"},
            },
            "channels": ["held"] if acquired else [],
            "reachable": acquired,
            "status": {
                "verdict": verdict,
                "diffs": [],
                "hooks": hooks,
                "showdown_functions": functions,
            },
        })
    return rows


def build(root, cache, fetch):
    campaign = load_campaign(root)
    showdown_moves = load_moves(cache, fetch)
    showdown_abilities = load_abilities(cache, fetch)
    showdown_items = load_items(cache, fetch)
    bundle = campaign["bundle"]
    obtainable = campaign["obtainable"]

    learn_ids = {key: [] for key in campaign["moves"]}
    b2w2_ids = {key: [] for key in campaign["moves"]}
    trainer_ids = {key: [] for key in campaign["moves"]}
    wild_ids = {key: [] for key in campaign["moves"]}
    for species, events in ((species, bundle["level1"][species]) for species in bundle["level1"]):
        for move in events:
            if move in learn_ids and species in obtainable:
                learn_ids[move].append(f"{species}@1")
    for species, rows in bundle["learn"].items():
        for level, move, _ident in rows:
            if move in learn_ids and species in obtainable:
                learn_ids[move].append(f"{species}@{level}")
    for species, row in campaign["b2w2"].items():
        for level, move in row["events"]:
            if move in b2w2_ids:
                b2w2_ids[move].append(f"{species}@{level}")
    for party in campaign["parties"]:
        for index, mon in enumerate(party["party"], start=1):
            if mon["species"] not in bundle["level1"]:
                continue
            moves = trainer_moves(
                bundle, mon["species"], mon["level"], party["class_source"], index, party["starter"]
            )
            label = f"{party['id']}#{index}:{mon['species']}@{mon['level']}"
            if party["starter"]:
                label += f":{party['starter']}"
            for move in moves:
                if move in trainer_ids:
                    trainer_ids[move].append(label)
    for row in campaign["wild"]:
        if row["species"] not in bundle["level1"]:
            continue
        moves = trainer_moves(bundle, row["species"], row["level"], None, None, None)
        label = f"{row['map']}:{row['kind']}:{row['species']}@{row['level']}"
        for move in moves:
            if move in wild_ids:
                wild_ids[move].append(label)

    item_shops = {}
    item_gifts = {}
    for row in campaign["shops"]:
        item_shops.setdefault(row["item"], []).append(row["id"])
    for row in campaign["pickups"]:
        item_gifts.setdefault(row["item"], []).append(row["id"])
    obtainable_items = set(item_shops) | set(item_gifts)

    machine_by_move = {}
    for machine, row in campaign["machines"].items():
        machine_by_move.setdefault(row["move"], []).append(machine)
    compatible = {}
    for species, machines in campaign["compatibility"].items():
        if species not in obtainable:
            continue
        for machine in machines:
            compatible.setdefault(machine, []).append(species)

    move_rows = []
    for key in sorted(campaign["moves"]):
        local = campaign["moves"][key]
        showdown_key = key.lower()
        showdown = showdown_moves.get(showdown_key)
        support_entry = campaign["support"].get(key)
        if key in campaign["field_handlers"] and not isinstance(support_entry, dict):
            support_entry = {"handler": campaign["field_handlers"][key]}
        status = compare_move(key, local, showdown, support_entry or {}, campaign["engine_methods"])
        machines = sorted(machine_by_move.get(key, []))
        machine_reachable = [
            machine for machine in machines
            if machine in obtainable_items and compatible.get(machine)
        ]
        exposure = {
            "pokered_learnset": _channel(_unique(learn_ids[key])),
            "b2w2_learnset_retained": _channel(_unique(b2w2_ids[key])),
            "trainers": _channel(_unique(trainer_ids[key])),
            "wild": _channel(_unique(wild_ids[key])),
            "machines": _channel(machines),
            "machine_reachable": _channel(machine_reachable),
            "gifts": {"count": 0, "ids": []},
            "shops": {"count": 0, "ids": []},
            "indirect": {"count": 0, "ids": []},
            "engine": _channel(campaign["engine_moves"].get(key, [])),
            "legacy_save": {"representable": local.get("name") is not None, "versions": "3-8"},
        }
        channels = []
        for name in ("pokered_learnset", "trainers", "wild", "machine_reachable", "engine"):
            if exposure[name]["count"]:
                channels.append(name)
        move_rows.append({
            "kind": "move",
            "key": key,
            "name": local["name"],
            "source": local["source"],
            "exposure": exposure,
            "channels": channels,
            "reachable": bool(channels),
            "status": status,
        })

    by_key = {row["key"]: row for row in move_rows}
    metronome_reachable = by_key.get("metronome", {}).get("reachable", False)
    mirror_reachable = by_key.get("mirrorMove", {}).get("reachable", False)
    mimic_reachable = by_key.get("mimic", {}).get("reachable", False)
    pool = sorted(
        key for key in campaign["pokered_moves"]
        if key in by_key and key not in campaign["metronome_banned"]
    )
    opponent_moves = set()
    for key, row in by_key.items():
        if row["exposure"]["trainers"]["count"] or row["exposure"]["wild"]["count"]:
            opponent_moves.add(key)
    for row in move_rows:
        indirect = []
        if metronome_reachable and row["key"] in pool:
            indirect.append("metronome")
        if mirror_reachable and row["key"] in opponent_moves and row["key"] not in ("mirrorMove", "struggle"):
            indirect.append("mirrorMove")
        if mimic_reachable and row["key"] in opponent_moves and row["key"] != "mimic":
            indirect.append("mimic")
        row["exposure"]["indirect"] = _channel(indirect)
        if indirect and "indirect" not in row["channels"]:
            row["channels"].append("indirect")
            row["reachable"] = True
        row["channels"] = sorted(row["channels"])

    ability_by_showdown = {normalize_name(row.get("name") or key): row for key, row in showdown_abilities.items()}
    species_by_dex = {row["dex"]: species for species, row in campaign["b2w2"].items()}
    trainer_species = set()
    for party in campaign["parties"]:
        for mon in party["party"]:
            trainer_species.add(mon["species"])
    ability_rows = []
    for ident in sorted(campaign["ability_names"]):
        name = campaign["ability_names"][ident]
        first, second, hidden = [], [], []
        for dex, slot in campaign["ability_slots"].items():
            species = species_by_dex.get(dex)
            if not species:
                continue
            if slot["first"] == ident:
                first.append(species)
            if slot["second"] == ident:
                second.append(species)
            if slot["hidden"] == ident:
                hidden.append(species)
        met = sorted(set(first + second) & (obtainable | trainer_species))
        showdown = ability_by_showdown.get(normalize_name(name))
        functions = sorted(set(showdown.get("_functions") or []) if showdown else [])
        hooks = campaign["ability_hooks"].get(ident, [])
        gap = campaign["ability_gaps"].get(ident)
        if showdown is None:
            verdict = "no_showdown"
        elif functions and not hooks:
            verdict = "unimplemented"
        elif hooks or gap:
            verdict = "partial"
        else:
            verdict = "no_data_callback"
        ability_rows.append({
            "kind": "ability",
            "key": str(ident),
            "name": name,
            "exposure": {
                "first_or_second": _channel(met),
                "hidden_unacquired": _channel(sorted(hidden)),
                "learnset": {"count": 0, "ids": []},
                "trainers": {"count": len(set(first + second) & trainer_species), "ids": sorted(set(first + second) & trainer_species)},
                "wild": {"count": len(set(first + second) & {row["species"] for row in campaign["wild"]}), "ids": sorted(set(first + second) & {row["species"] for row in campaign["wild"]})},
                "machines": {"count": 0, "ids": []},
                "gifts": {"count": len(set(first + second) & {row["species"] for row in campaign["gifts"]}), "ids": sorted(set(first + second) & {row["species"] for row in campaign["gifts"]})},
                "shops": {"count": 0, "ids": []},
                "indirect": {"count": 0, "ids": []},
                "legacy_save": {"representable": True, "versions": "5-8", "hidden_slot": "version>=5"},
            },
            "channels": ["first_or_second"] if met else [],
            "reachable": bool(met),
            "status": {
                "verdict": verdict,
                "diffs": [],
                "hooks": hooks,
                "acquisition_gap": gap,
                "showdown_functions": functions,
            },
        })

    pickup_species = []
    for dex, slot in campaign["ability_slots"].items():
        species = species_by_dex.get(dex)
        if species in (obtainable | trainer_species) and (slot["first"] == 53 or slot["second"] == 53):
            pickup_species.append(species)
    pickup_species = sorted(set(pickup_species))
    item_rows = []
    showdown_by_name = {normalize_name(row.get("name") or key): row for key, row in showdown_items.items()}
    seen_items = set(campaign["definitions"])
    for key in sorted(seen_items | set(campaign["pickup_items"].values())):
        local = campaign["definitions"].get(key, {"name": key, "category": "held", "effect": "unsupported"})
        shops = _unique(item_shops.get(key, []))
        gifts = _unique(item_gifts.get(key, []))
        showdown = showdown_by_name.get(normalize_name(local.get("name") or key))
        functions = sorted(
            name for name in (showdown.get("_functions") or [])
            if name.startswith("on")
        ) if showdown else []
        effect = local.get("effect")
        category = local.get("category")
        declared = effect in ("heal", "cure", "pp", "revive", "fullRestore", "statStage", "evolution")
        held_hooks = campaign["held_hooks"].get(key, [])
        if category in ("tm", "hm"):
            verdict = "machine"
        elif category == "key" or key in campaign["stones"]:
            verdict = "field_item"
        elif key in campaign["balls"]:
            verdict = "partial"
        elif category == "held":
            if functions and held_hooks:
                verdict = "partial"
            elif functions or effect == "unsupported":
                verdict = "unimplemented"
            elif showdown is None:
                verdict = "no_showdown"
            else:
                verdict = "aligned"
        elif effect == "unsupported":
            verdict = "unimplemented"
        elif declared and showdown is None:
            verdict = "local_declared"
        elif functions:
            verdict = "partial"
        elif showdown is None:
            verdict = "no_showdown"
        else:
            verdict = "aligned"
        exposure = {
            "pokered_learnset": {"count": 0, "ids": []},
            "b2w2_learnset_retained": {"count": 0, "ids": []},
            "trainers": {"count": 0, "ids": []},
            "wild": {"count": 0, "ids": []},
            "machines": {"count": 0, "ids": []},
            "gifts": _channel(gifts),
            "shops": _channel(shops),
            "indirect": {"count": 0, "ids": []},
            "legacy_save": {"representable": key in campaign["definitions"], "versions": "inventory"},
        }
        channels = []
        if gifts:
            channels.append("gifts")
        if shops:
            channels.append("shops")
        if key == "lightBall":
            exposure["wild"] = _channel(["wild:pikachu"])
            channels.append("wild")
        if key in set(campaign["pickup_items"].values()) and pickup_species:
            exposure["indirect"] = _channel(["pickup:" + species for species in pickup_species])
            channels.append("indirect")
        item_rows.append({
            "kind": "item",
            "key": key,
            "name": local.get("name"),
            "category": category,
            "effect": effect,
            "exposure": exposure,
            "channels": channels,
            "reachable": bool(channels),
            "status": {
                "verdict": verdict,
                "diffs": [],
                "showdown_functions": functions,
                "showdown_name": None if showdown is None else showdown.get("name"),
            },
        })

    held_rows = _native_held_rows(root, campaign, showdown_by_name, item_gifts, item_shops)
    entries = move_rows + ability_rows + item_rows + held_rows
    entries.sort(key=lambda row: (row["kind"], row["key"]))
    totals = {}
    for kind in ("move", "ability", "item", "held_item"):
        rows = [row for row in entries if row["kind"] == kind]
        reachable = [row for row in rows if row["reachable"]]
        totals[kind] = {
            "entries": len(rows),
            "reachable": len(reachable),
            "reachable_unimplemented": sum(row["status"]["verdict"] == "unimplemented" for row in reachable),
            "reachable_wrong": sum(row["status"]["verdict"] == "wrong" for row in reachable),
            "reachable_partial": sum(row["status"]["verdict"] == "partial" for row in reachable),
            "reachable_aligned": sum(row["status"]["verdict"] == "aligned" for row in reachable),
            "by_verdict": {
                verdict: sum(row["status"]["verdict"] == verdict for row in rows)
                for verdict in sorted({row["status"]["verdict"] for row in rows})
            },
        }
    document = {
        "schema": 1,
        "pins": {
            "showdown_revision": REV,
            "pokered_revision": "af519899719f0754965776faac0e836a3b906e6d",
            "runtime_learnsets": "pokered",
        },
        "policy": {
            "reachable": "A campaign channel is nonempty. Channels are pokered learnsets of obtainable species, resolved trainer movesets, wild movesets, obtainable TMs and HMs with a compatible obtainable species, pokered gifts and hidden items, shops, the move the battle engine stores as the selected move, and Metronome, Mirror Move, or Mimic. Retained B2W2 learnsets and the fact that a codec accepts a key do not make an entry reachable.",
            "held_items": "held_item rows are the canonical ids in docs/validation/coverage-evidence/held-native-index.json. A bag item that can be held is not a held row unless that index lists it.",
            "verdict": "wrong means a compared gen5 literal differs. unimplemented means a gen5 effect callback has no local rule or engine method, or a bag item's effect is unsupported. partial means a local hook or capture rate exists and was not proven equal to the callback. aligned means the compared literals match and no uncovered effect callback remains. no_data_callback means the pinned ability table has no callback, so the battle behavior is outside this comparison. local_declared means the bag effect is implemented locally and the pinned items table has no entry to contradict. no_showdown means the pin has no entry and there is no local effect claim. machine and field_item are acquisition mechanics, not battle-effect gaps.",
            "hidden_abilities": "Normal origins do not roll the hidden slot, so a hidden-only ability is not reachable.",
        },
        "totals": totals,
        "entries": entries,
    }
    _assert_document(document, campaign)
    return document


def _assert_document(document, campaign):
    entries = document["entries"]
    ids = [(row["kind"], row["key"]) for row in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate inventory id")
    if set(campaign["moves"]) != {row["key"] for row in entries if row["kind"] == "move"}:
        raise ValueError("move inventory differs from local move tables")
    if set(campaign["ability_names"]) != {int(row["key"]) for row in entries if row["kind"] == "ability"}:
        raise ValueError("ability inventory differs from specimen names")
    for row in entries:
        if row["reachable"] != bool(row["channels"]):
            raise ValueError("reachable flag drifted: " + row["kind"] + ":" + row["key"])
        retained = row["exposure"].get("b2w2_learnset_retained", {}).get("count", 0)
        others = sum(row["exposure"][name]["count"] for name in row["exposure"] if name != "b2w2_learnset_retained" and name != "legacy_save")
        if retained and not others and row["reachable"]:
            raise ValueError("B2W2 retention marked reachable: " + row["key"])
    for kind, total in document["totals"].items():
        rows = [row for row in entries if row["kind"] == kind]
        if total["entries"] != len(rows) or total["reachable"] != sum(row["reachable"] for row in rows):
            raise ValueError("totals drifted: " + kind)
    by_id = {(row["kind"], row["key"]): row for row in entries}
    absorb = by_id[("move", "absorb")]
    if absorb["status"]["verdict"] != "aligned" or not absorb["reachable"] or absorb["status"]["diffs"]:
        raise ValueError("absorb drifted from the gen5 pin")
    scent = by_id[("move", "sweetScent")]
    if scent["reachable"] or scent["status"]["verdict"] != "aligned" or not scent["exposure"]["b2w2_learnset_retained"]["count"]:
        raise ValueError("sweet scent retention was treated as a campaign channel")
    if by_id[("move", "struggle")]["exposure"]["indirect"]["count"]:
        raise ValueError("struggle entered an indirect pool")
    bide = by_id[("move", "bide")]
    if not any("PEWTER_GYM" in ident and "onix" in ident for ident in bide["exposure"]["trainers"]["ids"]):
        raise ValueError("Brock Onix did not resolve Bide")
    sky = by_id[("move", "skyAttack")]
    if sorted(ident.rsplit(":", 1)[-1] for ident in sky["exposure"]["trainers"]["ids"] if "#1:" in ident) != ["bulbasaur", "charmander", "squirtle"]:
        raise ValueError("champion lead did not resolve Sky Attack for every starter")
    if "EVENT_GOT_TM34" not in by_id[("item", "tm34")]["exposure"]["gifts"]["ids"]:
        raise ValueError("TM34 gift drifted")


def dumps(document):
    return json.dumps(document, indent=2, sort_keys=True) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--cache", type=Path, default=Path("/tmp/w0-3b/showdown"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    document = build(args.project, args.cache, args.fetch)
    text = dumps(document)
    if args.check:
        current = args.output.read_text()
        if current != text:
            raise SystemExit("inventory-mechanics.json drifted")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    totals = document["totals"]
    print(json.dumps({kind: {key: value[key] for key in ("entries", "reachable", "reachable_unimplemented", "reachable_wrong", "reachable_partial")} for kind, value in totals.items()}))


if __name__ == "__main__":
    main()
