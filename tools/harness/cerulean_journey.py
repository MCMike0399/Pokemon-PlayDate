"""Bounded goal 5.3 input driver. Runtime/process ownership stays with run.py.

Uses the reviewed root API hooks and explicit read-only observations. Geometry and
the read-only owner export come from the identified staged build, never git HEAD.
Missing story/diagnostic integration is an error, not permission to skip a scene.
"""
import copy
import hashlib
import heapq
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from tools.harness.brock_journey import (
    BrockJourney, CERULEAN_PHASES, FAMILIES, LEGACY_SEGMENTS, NaturalBlackout, PHASE_NAMES,
    SegmentYield, SourceGeometry, boolean_map, plan_required_fights, reciprocal_grass,
    route_blocks, trainer_sight_cells, training_lane,
)
from tools.harness.journeys import DIRECTIONS, lookup
from tools.harness.parcel_journey import load_geometry, sequence, REVISION
from tools.harness.journey_client import JourneyClient
from tools.harness.protocol import ProtocolError, atomic_json


def sid(constant, index):
    return f"pokered:{constant}:objects:{index}"


MISTY = sid("CERULEAN_GYM", 1)
NERD = sid("MT_MOON_B2F", 1)
BRIDGE_RIVAL = sid("CERULEAN_CITY", 1)
NUGGET = sid("ROUTE_24", 1)
BILL = sid("BILLS_HOUSE", 1)
TICKET = sid("BILLS_HOUSE", 2)
PC = "pokered:BILLS_HOUSE:hidden_events:1"
FOSSILS = {
    "dome": (sid("MT_MOON_B2F", 6), "domeFossil", "EVENT_GOT_DOME_FOSSIL"),
    "helix": (sid("MT_MOON_B2F", 7), "helixFossil", "EVENT_GOT_HELIX_FOSSIL"),
}
REQUIRED_MAPS = {"Route3", "Route4", "MtMoon1F", "MtMoonB1F", "MtMoonB2F",
                 "MtMoonPokecenter", "CeruleanCity", "CeruleanGym", "CeruleanMart",
                 "CeruleanPokecenter", "BikeShop", "CeruleanTrashedHouse",
                 "Route24", "Route25", "BillsHouse"}
REQUIRED_EVENTS = {MISTY, NERD, BRIDGE_RIVAL, NUGGET, BILL, TICKET, PC,
                   *(row[0] for row in FOSSILS.values())}
NAMES = {"cerulean-natural", "cerulean-continue", "cerulean-supplementary"}
CASES = {"ticket-full-retry", "fossil-full-retry", "tm11-full-retry", "blackout"}
BOUNDS = {"seed": (-2147483648, 2147483647), "max_actions": (1, 20000),
          "max_steps": (1, 5000), "max_encounters": (1, 64), "training_level": (8, 20),
          "max_training_battles": (1, 256), "max_capture_attempts": (1, 24),
          "max_blackouts": (0, 2), "max_transitions": (1, 128)}
# The caught Bellsprout is trained at least this far. The 90% table can require more.
GRIND_FLOOR = 23
# A careful lead enters a fight, and a new Mt. Moon floor, at 70% HP or more.
LEAD_READY_PERCENT = 70
# In battle a Potion is for a lead under 35% that the next enemy hit could KO.
BATTLE_POTION_PERCENT = 35
POTION_HEAL = 20
POTION_STOCK = 3
# Source text order in text/MtMoonB2F.asm. The earlier prompt is the one we take.
FOSSIL_TEXT = (
    {"choice": "dome", "source_line": 3, "text": "DOME FOSSIL?"},
    {"choice": "helix", "source_line": 8, "text": "HELIX FOSSIL?"},
)
MOON_FLOORS = {"pokered:MT_MOON_1F", "pokered:MT_MOON_B1F", "pokered:MT_MOON_B2F"}
MOON_SIDE = MOON_FLOORS | {
    "pokered:MT_MOON_POKECENTER", "pokered:ROUTE_3", "pokered:ROUTE_4",
}
CERULEAN_SIDE = {
    "pokered:CERULEAN_CITY", "pokered:CERULEAN_GYM", "pokered:CERULEAN_MART",
    "pokered:CERULEAN_POKECENTER", "pokered:ROUTE_24", "pokered:ROUTE_25",
}
FULL_BAG = ("potion", "superPotion", "hyperPotion", "maxPotion", "fullRestore",
            "revive", "maxRevive", "antidote", "burnHeal", "iceHeal", "awakening",
            "parlyzHeal", "fullHeal", "ether", "maxEther", "elixir", "maxElixir",
            "pokeBall", "greatBall", "ultraBall")
# Gen 5 nature signs, specimenData.natures order. One boost and one cut.
NATURE_SIGNS = (
    (0, 0, 0, 0, 0), (1, -1, 0, 0, 0), (1, 0, 0, 0, -1), (1, 0, -1, 0, 0), (1, 0, 0, -1, 0),
    (-1, 1, 0, 0, 0), (0, 0, 0, 0, 0), (0, 1, 0, 0, -1), (0, 1, -1, 0, 0), (0, 1, 0, -1, 0),
    (-1, 0, 0, 0, 1), (0, -1, 0, 0, 1), (0, 0, 0, 0, 0), (0, 0, -1, 0, 1), (0, 0, 0, -1, 1),
    (-1, 0, 1, 0, 0), (0, -1, 1, 0, 0), (0, 0, 1, 0, -1), (0, 0, 0, 0, 0), (0, 0, 1, -1, 0),
    (-1, 0, 0, 1, 0), (0, -1, 0, 1, 0), (0, 0, 0, 1, -1), (0, 0, -1, 1, 0), (0, 0, 0, 0, 0),
)
NATURE_NAMES = (
    "Hardy", "Lonely", "Brave", "Adamant", "Naughty", "Bold", "Docile", "Relaxed", "Impish", "Lax",
    "Timid", "Hasty", "Serious", "Jolly", "Naive", "Modest", "Mild", "Quiet", "Bashful", "Rash",
    "Calm", "Gentle", "Sassy", "Careful", "Quirky",
)
STAT_KEYS = ("atk", "def", "spa", "spd", "spe")
SPECIES_BASES = {
    "bellsprout": {"hp": 50, "atk": 75, "def": 35, "spa": 70, "spd": 30, "spe": 40},
    "weepinbell": {"hp": 65, "atk": 90, "def": 50, "spa": 85, "spd": 45, "spe": 55},
    "staryu": {"hp": 30, "atk": 45, "def": 55, "spa": 70, "spd": 55, "spe": 85},
    "starmie": {"hp": 60, "atk": 75, "def": 85, "spa": 100, "spd": 85, "spe": 115},
    "wartortle": {"hp": 59, "atk": 63, "def": 80, "spa": 65, "spd": 80, "spe": 58},
}
BLUE_IVS = {"hp": 16, "atk": 18, "def": 16, "spa": 16, "spd": 16, "spe": 16}
ZERO_EVS = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
# Misty's layers are {1, 3}. Layer 2, the one that prefers Harden, is off.
# Water is 0.5 into grass, so Tackle (matchup 1) outscores Water Gun and
# Bubble Beam. writeThird replaces Starmie's Harden with Bubble Beam, so
# Harden is not a battle move. Both foes therefore use only Tackle.
MISTY_FOES = (
    {"species": "staryu", "level": 18, "moves": ("tackle", "waterGun"), "chosen": "tackle"},
    {"species": "starmie", "level": 21, "moves": ("tackle", "waterGun", "bubbleBeam"), "chosen": "tackle"},
)
# Neutral, Adamant, Impish, Lax. Impish/Lax raise Defense. Adamant raises Attack.
MISTY_NATURES = (0, 3, 8, 9)
VINE_WHIP_PP = 15
GRASS_MAPS = ("Route24", "Route25")


def calc_stats(bases, level, ivs, evs, nature):
    """IndividualStats.calculate plus Specimen.stat. Integer, matching Lua //."""
    if nature not in range(25):
        raise ProtocolError("invalid nature for a Misty projection: " + str(nature))

    def core(base, iv, ev):
        return ((2 * base + iv + (ev // 4)) * level) // 100

    stats = {"maxHP": core(bases["hp"], ivs["hp"], evs["hp"]) + level + 10}
    for index, key in enumerate(STAT_KEYS):
        raw = core(bases[key], ivs[key], evs[key]) + 5
        sign = NATURE_SIGNS[nature][index]
        if sign == 1:
            raw = raw * 110 // 100
        elif sign == -1:
            raw = raw * 90 // 100
        stats[key] = raw
    return stats


def gen5_damage(level, power, atk, defense, roll, stab, effectiveness):
    """calcDamage with no crit, weather, burn, or ability. Rolls are 85..100."""
    base = math.floor(math.floor(math.floor(2 * level / 5 + 2) * power * atk / defense) / 50) + 2
    damage = math.floor(base * roll / 100)
    if stab:
        damage = math.floor(damage * 1.5)
    damage = math.floor(damage * effectiveness)
    if effectiveness == 0:
        return 0
    return max(1, damage)


def _roll_weights(level, power, atk, defense, stab, effectiveness):
    weights = {}
    for roll in range(85, 101):
        damage = gen5_damage(level, power, atk, defense, roll, stab, effectiveness)
        weights[damage] = weights.get(damage, 0) + 1
    return tuple(sorted(weights.items()))


def _win_fraction(player_hp, player_spe, player_hits, foes, pp=VINE_WHIP_PP):
    """Share of 85..100 roll pairs where our hits KO the foes before we faint.

    A speed tie lets the foe move first. No potions and no crits. Out of
    the passed PP is a loss. Callers that omit it keep Vine Whip's 15.
    """
    @lru_cache(maxsize=None)
    def prob(index, foe_hp, my_hp, turn, swings):
        if my_hp <= 0 or swings >= pp:
            return 0.0
        if index >= len(foes):
            return 1.0
        if turn == 0:
            total = 0.0
            for damage, count in player_hits[index]:
                left = foe_hp - damage
                if left <= 0:
                    if index + 1 >= len(foes):
                        total += count
                    else:
                        nxt = 0 if player_spe > foes[index + 1]["spe"] else 1
                        total += count * prob(index + 1, foes[index + 1]["hp"], my_hp, nxt, swings + 1)
                else:
                    total += count * prob(index, left, my_hp, 1, swings + 1)
            return total / 16
        total = 0.0
        for damage, count in foes[index]["hits"]:
            left = my_hp - damage
            if left > 0:
                total += count * prob(index, foe_hp, left, 0, swings)
        return total / 16

    first = 0 if player_spe > foes[0]["spe"] else 1
    return prob(0, foes[0]["hp"], player_hp, first, 0)


def _projected_species(species, level):
    if species == "weepinbell":
        return "weepinbell"
    if species == "bellsprout" and level >= 21:
        return "weepinbell"
    if species == "bellsprout":
        return "bellsprout"
    raise ProtocolError("Misty plan requires the caught Bellsprout: " + str(species))


def _move_for(level):
    # Razor Leaf at 33 is the grass physical move the scorer would pick.
    # Below that, Vine Whip outscores Acid and every status powder.
    return ("razorLeaf", 55) if level >= 33 else ("vineWhip", 35)


def misty_margin(species, level, ivs, evs, nature):
    """90% table for one real Bellsprout at one level. Staryu is first."""
    projected = _projected_species(species, level)
    ours = calc_stats(SPECIES_BASES[projected], level, ivs, evs, nature)
    move, power = _move_for(level)
    rows = []
    for foe in MISTY_FOES:
        stats = calc_stats(SPECIES_BASES[foe["species"]], foe["level"], BLUE_IVS, ZERO_EVS, 0)
        vine = _roll_weights(level, power, ours["atk"], stats["def"], True, 2.0)
        tackle = _roll_weights(foe["level"], 50, stats["atk"], ours["def"], False, 1.0)
        rows.append({
            "species": foe["species"], "level": foe["level"], "moves": list(foe["moves"]),
            "chosen_move": foe["chosen"], "hp": stats["maxHP"], "atk": stats["atk"],
            "def": stats["def"], "spe": stats["spe"],
            "tackle": [tackle[0][0], tackle[-1][0]],
            "player_move": move, "player_damage": [vine[0][0], vine[-1][0]],
        })
    rates = {}
    for foe_nature in MISTY_NATURES:
        adjusted = []
        vines = []
        for foe in MISTY_FOES:
            stats = calc_stats(SPECIES_BASES[foe["species"]], foe["level"], BLUE_IVS, ZERO_EVS, foe_nature)
            tackle = _roll_weights(foe["level"], 50, stats["atk"], ours["def"], False, 1.0)
            vine = _roll_weights(level, power, ours["atk"], stats["def"], True, 2.0)
            adjusted.append({"hp": stats["maxHP"], "spe": stats["spe"], "hits": tackle})
            vines.append(vine)
        rates[NATURE_NAMES[foe_nature]] = _win_fraction(ours["maxHP"], ours["spe"], vines, adjusted)
    return {
        "level": level, "species": projected, "move": move, "stats": ours,
        "foes": rows, "rates": rates,
        "neutral_rate": rates["Hardy"], "minimum_rate": min(rates.values()),
        "harden": "Starmie slot 3 is Bubble Beam; Harden is not in the battle",
    }


def bellsprout_plan(mon):
    """Lowest level whose worst checked nature still wins 90% of the rolls."""
    if not isinstance(mon, dict) or mon.get("species") not in ("bellsprout", "weepinbell"):
        raise ProtocolError("Misty plan requires the caught Bellsprout")
    individuals = mon.get("individuals") or {}
    ivs, evs = individuals.get("ivs"), individuals.get("evs")
    nature = mon.get("nature_id")
    if not isinstance(ivs, dict) or not isinstance(evs, dict) or type(nature) is not int:
        raise ProtocolError("caught Bellsprout is missing IVs, EVs, or nature")
    chosen = None
    for level in range(mon["level"], 41):
        margin = misty_margin(mon["species"], level, ivs, evs, nature)
        if margin["minimum_rate"] >= 0.9:
            chosen = margin
            break
    if chosen is None:
        raise ProtocolError("no Bellsprout level through 40 wins 90% of Misty rolls without a Potion")
    return chosen


# Species the live party can grind, plus the Cerulean Gym roster. Bases already
# in SPECIES_BASES stay there. This overlay is only the ones that table adds.
GYM_BASES = {
    "blastoise": {"hp": 79, "atk": 83, "def": 100, "spa": 85, "spd": 105, "spe": 78},
    "rattata": {"hp": 30, "atk": 56, "def": 35, "spa": 25, "spd": 35, "spe": 72},
    "raticate": {"hp": 55, "atk": 81, "def": 60, "spa": 50, "spd": 70, "spe": 97},
    "goldeen": {"hp": 45, "atk": 67, "def": 60, "spa": 35, "spd": 50, "spe": 63},
    "horsea": {"hp": 30, "atk": 40, "def": 70, "spa": 70, "spd": 25, "spe": 60},
    "shellder": {"hp": 30, "atk": 65, "def": 100, "spa": 45, "spd": 25, "spe": 40},
}
SPECIES_TYPES = {
    "bellsprout": ("grass", "poison"), "weepinbell": ("grass", "poison"),
    "wartortle": ("water",), "blastoise": ("water",),
    "rattata": ("normal",), "raticate": ("normal",),
    "goldeen": ("water",), "horsea": ("water",), "shellder": ("water",),
    "staryu": ("water",), "starmie": ("water", "psychic"),
}
SPECIES_FAMILY = {
    "bellsprout": ("bellsprout", "weepinbell", "victreebel"),
    "weepinbell": ("weepinbell", "victreebel"),
    "wartortle": ("wartortle", "blastoise"),
    "blastoise": ("blastoise",),
    "rattata": ("rattata", "raticate"),
    "raticate": ("raticate",),
}
# Gen 5 chart from Source/data/typechart.lua. A missing pair is 1.
TYPE_CHART = {
    "normal": {"ghost": 0.0, "rock": 0.5, "steel": 0.5},
    "fire": {"bug": 2.0, "dragon": 0.5, "fire": 0.5, "grass": 2.0, "ice": 2.0, "rock": 0.5, "steel": 2.0, "water": 0.5},
    "water": {"dragon": 0.5, "fire": 2.0, "grass": 0.5, "ground": 2.0, "rock": 2.0, "water": 0.5},
    "electric": {"dragon": 0.5, "electric": 0.5, "flying": 2.0, "grass": 0.5, "ground": 0.0, "water": 2.0},
    "grass": {"bug": 0.5, "dragon": 0.5, "fire": 0.5, "flying": 0.5, "grass": 0.5, "ground": 2.0, "poison": 0.5, "rock": 2.0, "steel": 0.5, "water": 2.0},
    "ice": {"dragon": 2.0, "fire": 0.5, "flying": 2.0, "grass": 2.0, "ground": 2.0, "ice": 0.5, "steel": 0.5, "water": 0.5},
    "fighting": {"bug": 0.5, "dark": 2.0, "flying": 0.5, "ghost": 0.0, "ice": 2.0, "normal": 2.0, "poison": 0.5, "psychic": 0.5, "rock": 2.0, "steel": 2.0},
    "poison": {"ghost": 0.5, "grass": 2.0, "ground": 0.5, "poison": 0.5, "rock": 0.5, "steel": 0.0},
    "ground": {"bug": 0.5, "electric": 2.0, "fire": 2.0, "flying": 0.0, "grass": 0.5, "poison": 2.0, "rock": 2.0, "steel": 2.0},
    "flying": {"bug": 2.0, "electric": 0.5, "fighting": 2.0, "grass": 2.0, "rock": 0.5, "steel": 0.5},
    "psychic": {"dark": 0.0, "fighting": 2.0, "poison": 2.0, "psychic": 0.5, "steel": 0.5},
    "bug": {"dark": 2.0, "fighting": 0.5, "fire": 0.5, "flying": 0.5, "ghost": 0.5, "grass": 2.0, "poison": 0.5, "psychic": 2.0, "steel": 0.5},
    "rock": {"bug": 2.0, "fighting": 0.5, "fire": 2.0, "flying": 2.0, "ground": 0.5, "ice": 2.0, "steel": 0.5},
    "ghost": {"dark": 0.5, "ghost": 2.0, "normal": 0.0, "psychic": 2.0, "steel": 0.5},
    "dragon": {"dragon": 2.0, "steel": 0.5},
    "dark": {"dark": 0.5, "fighting": 0.5, "ghost": 2.0, "psychic": 2.0, "steel": 0.5},
    "steel": {"electric": 0.5, "fire": 0.5, "ice": 2.0, "rock": 2.0, "steel": 0.5, "water": 0.5},
}
GYM_MOVES = {
    "tackle": {"type": "normal", "category": "physical", "power": 50, "accuracy": 100, "pp": 35},
    "bite": {"type": "dark", "category": "physical", "power": 60, "accuracy": 100, "pp": 25},
    "waterGun": {"type": "water", "category": "special", "power": 40, "accuracy": 100, "pp": 25},
    "bubble": {"type": "water", "category": "special", "power": 20, "accuracy": 100, "pp": 30},
    "bubbleBeam": {"type": "water", "category": "special", "power": 65, "accuracy": 100, "pp": 20},
    "vineWhip": {"type": "grass", "category": "physical", "power": 35, "accuracy": 100, "pp": 15},
    "wrap": {"type": "normal", "category": "physical", "power": 15, "accuracy": 90, "pp": 20},
    "peck": {"type": "flying", "category": "physical", "power": 35, "accuracy": 100, "pp": 35},
    "quickAttack": {"type": "normal", "category": "physical", "power": 40, "accuracy": 100, "pp": 30},
    "tailWhip": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "pp": 30},
    "growth": {"type": "normal", "category": "status", "power": 0, "accuracy": 0, "pp": 40},
    "supersonic": {"type": "normal", "category": "status", "power": 0, "accuracy": 55, "pp": 20},
    "withdraw": {"type": "water", "category": "status", "power": 0, "accuracy": 0, "pp": 40},
}
# Jr is layer 1 only. The swimmer and Misty are layers 1 and 3. The swimmer's
# sight does not cover the walk to Misty; he is still part of this 90% gate.
GYM_TRAINERS = (
    {"name": "jr", "layers": (1,), "foes": (
        {"species": "goldeen", "level": 19, "moves": ("peck", "tailWhip", "supersonic")},
    )},
    {"name": "swimmer", "layers": (1, 3), "foes": (
        {"species": "horsea", "level": 16, "moves": ("bubble",)},
        {"species": "shellder", "level": 16, "moves": ("tackle", "withdraw")},
    )},
    {"name": "misty", "layers": (1, 3), "foes": (
        {"species": "staryu", "level": 18, "moves": ("tackle", "waterGun")},
        {"species": "starmie", "level": 21, "moves": ("tackle", "waterGun", "bubbleBeam")},
    )},
)


def type_matchup(move_type, defend_types):
    mult = 1.0
    for defend in defend_types:
        mult *= TYPE_CHART.get(move_type, {}).get(defend, 1.0)
    return mult


def _species_bases(species):
    bases = SPECIES_BASES.get(species) or GYM_BASES.get(species)
    if bases is None:
        raise ProtocolError("gym table has no bases for " + str(species))
    return bases


def _battle_species(species, level):
    """Level-up bases only. The party species stays the lead key."""
    if species == "bellsprout" and level >= 21:
        return "weepinbell"
    if species == "wartortle" and level >= 36:
        return "blastoise"
    if species == "rattata" and level >= 20:
        return "raticate"
    return species


def _move_info(key):
    info = GYM_MOVES.get(key)
    if info is None:
        raise ProtocolError("gym table has no move: " + str(key))
    return info


def _player_choice(moves, level, ours, our_types, foe_stats, foe_types):
    """choose_move at neutral stages: higher score, then the earlier slot."""
    best = None
    for index, key in enumerate(moves, 1):
        info = _move_info(key)
        if info["category"] == "status" or info["power"] <= 0:
            score = 0.0
        else:
            effectiveness = type_matchup(info["type"], foe_types)
            if effectiveness == 0:
                score = 0.0
            else:
                attack = ours["atk" if info["category"] == "physical" else "spa"]
                defense = foe_stats["def" if info["category"] == "physical" else "spd"]
                stab = 1.5 if info["type"] in our_types else 1.0
                accuracy = info["accuracy"]
                base = ((2 * level / 5 + 2) * info["power"] * attack / defense / 50 + 2)
                hit = 1 if accuracy == 0 else accuracy / 100
                score = base * effectiveness * stab * hit
        rank = (score, -index)
        if best is None or rank > best[0]:
            best = (rank, key)
    if best is None or best[0][0] <= 0:
        raise ProtocolError("no damaging move for the gym table")
    return best[1]


def _foe_threat(info, matchup, foe_level, foe_stats, foe_types, player_stats):
    if info["category"] == "status" or info["power"] <= 0 or matchup == 0:
        return (0, 0)
    attack = foe_stats["atk" if info["category"] == "physical" else "spa"]
    defense = player_stats["def" if info["category"] == "physical" else "spd"]
    stab = info["type"] in foe_types
    total = 0
    worst = 0
    for roll in range(85, 101):
        damage = gen5_damage(foe_level, info["power"], attack, defense, roll, stab, matchup)
        total += damage
        if damage > worst:
            worst = damage
    return (total, worst)


def _foe_choice(moves, layers, player_types, foe_level, foe_stats, foe_types, player_stats):
    """Trainer layers on a fresh target. A tie takes the hardest damaging hit."""
    enabled = set(layers)
    scored = []
    for index, key in enumerate(moves):
        info = _move_info(key)
        score = 10
        matchup = type_matchup(info["type"], player_types) if info["category"] != "status" else 1.0
        if info["category"] != "status" and matchup == 0:
            score += 5
        if 3 in enabled:
            if info["category"] != "status" and matchup == 0:
                score += 5
            elif info["category"] != "status" and matchup < 1:
                if any(
                    _move_info(other)["category"] != "status"
                    and type_matchup(_move_info(other)["type"], player_types) >= 1
                    for other in moves
                ):
                    score += 1
            elif matchup > 1:
                score -= 1
        scored.append((score, index, key, info, matchup))
    minimum = min(row[0] for row in scored)
    tied = [row for row in scored if row[0] == minimum]
    damaging = [row for row in tied if row[3]["category"] != "status" and row[3]["power"] > 0]
    pool = damaging if damaging else tied
    chosen = max(pool, key=lambda row: (
        _foe_threat(row[3], row[4], foe_level, foe_stats, foe_types, player_stats), -row[1]))
    return chosen[2]


def _require_accurate(key):
    info = _move_info(key)
    if info["category"] != "status" and info["accuracy"] != 100:
        raise ProtocolError("gym table move is not accuracy 100: " + key)
    return info


def _member_build(mon):
    individuals = mon.get("individuals") or {}
    ivs, evs = individuals.get("ivs"), individuals.get("evs")
    nature = mon.get("nature_id")
    moves = mon.get("moves")
    if not isinstance(ivs, dict) or not isinstance(evs, dict) or type(nature) is not int:
        raise ProtocolError("gym plan member is missing IVs, EVs, or nature")
    if not isinstance(moves, list) or not moves or not isinstance(mon.get("species"), str):
        raise ProtocolError("gym plan member has no species or moves")
    if type(mon.get("level")) is not int:
        raise ProtocolError("gym plan member is missing a level")
    return ivs, evs, nature, moves


def _trainer_outcome(mon, level, trainer):
    """One full-HP trainer. Foes carry no HP between trainers. No potions."""
    ivs, evs, nature, moves = _member_build(mon)
    projected = _battle_species(mon["species"], level)
    ours = calc_stats(_species_bases(projected), level, ivs, evs, nature)
    our_types = SPECIES_TYPES[projected]
    rates = {}
    shown = None
    for foe_nature in MISTY_NATURES:
        player_hits = []
        foes = []
        pps = []
        rows = []
        for foe in trainer["foes"]:
            stats = calc_stats(_species_bases(foe["species"]), foe["level"], BLUE_IVS, ZERO_EVS, foe_nature)
            foe_types = SPECIES_TYPES[foe["species"]]
            player_key = _player_choice(moves, level, ours, our_types, stats, foe_types)
            foe_key = _foe_choice(
                foe["moves"], trainer["layers"], our_types, foe["level"], stats, foe_types, ours)
            pinfo = _require_accurate(player_key)
            finfo = _require_accurate(foe_key)
            peff = type_matchup(pinfo["type"], foe_types)
            feff = type_matchup(finfo["type"], our_types)
            patk = ours["atk" if pinfo["category"] == "physical" else "spa"]
            pdef = stats["def" if pinfo["category"] == "physical" else "spd"]
            fatk = stats["atk" if finfo["category"] == "physical" else "spa"]
            fdef = ours["def" if finfo["category"] == "physical" else "spd"]
            player_weights = _roll_weights(level, pinfo["power"], patk, pdef, pinfo["type"] in our_types, peff)
            foe_weights = _roll_weights(
                foe["level"], finfo["power"], fatk, fdef, finfo["type"] in foe_types, feff)
            player_hits.append(player_weights)
            foes.append({"hp": stats["maxHP"], "spe": stats["spe"], "hits": foe_weights})
            pps.append(pinfo["pp"])
            if foe_nature == 0:
                rows.append({
                    "species": foe["species"], "level": foe["level"], "hp": stats["maxHP"],
                    "player_move": player_key, "chosen_move": foe_key,
                    "player_damage": [player_weights[0][0], player_weights[-1][0]],
                    "foe_damage": [foe_weights[0][0], foe_weights[-1][0]],
                })
        rates[NATURE_NAMES[foe_nature]] = _win_fraction(
            ours["maxHP"], ours["spe"], player_hits, foes, min(pps))
        if foe_nature == 0:
            shown = rows
    return {
        "name": trainer["name"], "minimum_rate": min(rates.values()),
        "rates": rates, "foes": shown,
    }


def _line_at(mon, level, battles=None):
    if battles is None:
        battles = [_trainer_outcome(mon, level, trainer) for trainer in GYM_TRAINERS]
    minimum = min(battle["minimum_rate"] for battle in battles)
    return {
        "species": mon["species"],
        "projected": _battle_species(mon["species"], level),
        "level": level,
        "minimum_rate": minimum,
        "ready": minimum >= 0.9,
        "battles": battles,
    }


def _clears(mon, level):
    """True once every gym battle, including the swimmer, is at least 90%."""
    rates = []
    for trainer in GYM_TRAINERS:
        rate = _trainer_outcome(mon, level, trainer)["minimum_rate"]
        if rate < 0.9:
            return False
        rates.append(rate)
    return min(rates) >= 0.9


def party_gym_plan(party):
    """90% table for this party against Jr, the swimmer, and Misty.

    No Potion stalling. Current moves only, with level-up bases. A ready line
    is one whose worst checked nature clears every battle. The published foe
    rows are the neutral nature.
    """
    if not isinstance(party, list) or not party:
        raise ProtocolError("gym plan requires the party")
    lines = []
    for index, mon in enumerate(party, 1):
        line = _line_at(mon, mon["level"])
        line["party_index"] = index
        lines.append(line)
    ready = [line for line in lines if line["ready"]]
    if ready:
        chosen = max(ready, key=lambda line: (line["minimum_rate"], -line["party_index"]))
        return {
            "ready": True, "lead": chosen["species"], "level": chosen["level"],
            "minimum_rate": chosen["minimum_rate"], "potions": False, "lines": lines,
        }
    best = None
    for index, mon in enumerate(party, 1):
        for level in range(mon["level"] + 1, 41):
            if not _clears(mon, level):
                continue
            rate = _line_at(mon, level)["minimum_rate"]
            rank = (level - mon["level"], level, index)
            if best is None or rank < best[0]:
                best = (rank, mon["species"], level, rate)
            break
    if best is None:
        raise ProtocolError(
            "no party line through level 40 wins 90% of the gym and Misty without a Potion")
    _, species, level, rate = best
    return {
        "ready": False, "lead": species, "level": level, "minimum_rate": rate,
        "grind_species": species, "grind_level": level, "potions": False, "lines": lines,
    }


def cerulean_resume(prior):
    """True when a brock-saved receipt's next phase is on the Cerulean road.

    A completed Brock save starts at route3-2. An earlier incomplete phase
    stays on BrockJourney. The journey name remains brock-continue.
    """
    if not isinstance(prior, dict) or prior.get('kind') != 'brock-saved':
        return False
    name = LEGACY_SEGMENTS.get(prior.get('segment'), prior.get('segment'))
    if name not in PHASE_NAMES:
        return False
    index = PHASE_NAMES.index(name)
    if prior.get('segment_complete') is True:
        index += 1
    return index >= PHASE_NAMES.index(CERULEAN_PHASES[0])


def validate_config(config):
    allowed = set(BOUNDS) | {"name", "starter", "fossil", "evolution_policy", "case", "supplementary"}
    if not isinstance(config, dict) or set(config) - allowed or config.get("name") not in NAMES:
        raise ProtocolError("unknown or malformed Cerulean journey")
    for name, (low, high) in BOUNDS.items():
        if name in config and (type(config[name]) is not int or not low <= config[name] <= high):
            raise ProtocolError("invalid bounded Cerulean option: " + name)
    if config.get("starter", "squirtle") not in FAMILIES or config.get("fossil", "dome") not in FOSSILS:
        raise ProtocolError("Cerulean requires an original starter and a source fossil choice")
    if config.get("evolution_policy", "accept") not in {"accept", "cancel"}:
        raise ProtocolError("invalid evolution policy")
    supplementary = config["name"] == "cerulean-supplementary"
    if supplementary != (config.get("supplementary") is True):
        raise ProtocolError("supplementary fixtures must be explicitly classified")
    if supplementary and config.get("case") not in CASES or not supplementary and "case" in config:
        raise ProtocolError("invalid Cerulean supplementary case")


def validate_process_journey(config, index, previous):
    """Root restart validator delegates only these names here."""
    validate_config(config)
    if config["name"] == "cerulean-supplementary":
        raise ProtocolError("supplementary case is not a natural restart journey")
    if config["name"] == "cerulean-natural" and index != 0:
        raise ProtocolError("Cerulean New Game must be first process")
    if config["name"] == "cerulean-continue":
        if index == 0 or previous.get("name") not in {"cerulean-natural", "cerulean-continue"}:
            raise ProtocolError("Cerulean Continue requires a prior Cerulean receipt")
        for key in ("starter", "fossil"):
            if key in config and config[key] != previous.get(key, {"starter": "squirtle", "fossil": "dome"}[key]):
                raise ProtocolError("Continue configuration changes saved " + key)


# Canonical current SessionCodec envelope, not a selected quest-state DTO.
CODEC_FIELDS = {"version", "pokemonEncoding", "title", "intro", "questFlags", "trainerFlags",
                "pokedex", "location", "checkpoint", "world", "party", "storage", "inventory",
                "rng", "worldMotion", "itemStorage"}


def validate_boundary_payload(payload):
    version = payload.get("version") if isinstance(payload, dict) else None
    expected = CODEC_FIELDS
    if version in (2, 3, 4):
        expected = expected | {"fieldWorld"}
    if version in (3, 4):
        expected = expected | {"daycare"}
    if version == 4:
        expected = expected | {"fieldTravel"}
        if "safari" in payload or "coins" in payload:
            expected = expected | {"safari", "coins"}
    if not isinstance(payload, dict) or set(payload) != expected:
        raise ProtocolError("incomplete canonical Save/Continue payload")
    if type(payload["version"]) is not int or payload["version"] not in (1, 2, 3, 4) or payload["pokemonEncoding"] != "decimal-counters-v1":
        raise ProtocolError("invalid canonical Save/Continue encoding")
    if version in (2, 3, 4):
        field = payload["fieldWorld"]
        if (not isinstance(field, dict) or set(field) != {"version", "mapPalOffset"}
                or type(field["version"]) is not int or field["version"] != 1
                or type(field["mapPalOffset"]) is not int or field["mapPalOffset"] not in (0, 6)):
            raise ProtocolError("invalid canonical field world record")
    if version in (3, 4):
        daycare = payload["daycare"]
        if (not isinstance(daycare, dict)
                or set(daycare) not in ({"version", "earned"}, {"version", "earned", "pokemon"})
                or type(daycare["version"]) is not int or daycare["version"] != 1
                or not isinstance(daycare["earned"], str)
                or not re.fullmatch(r"0|[1-9][0-9]{0,6}", daycare["earned"])
                or int(daycare["earned"]) > 1250000
                or ("pokemon" in daycare and not isinstance(daycare["pokemon"], dict))
                or ("pokemon" not in daycare and daycare["earned"] != "0")):
            raise ProtocolError("invalid canonical Day Care record")
    if version == 4:
        travel = payload["fieldTravel"]
        if (not isinstance(travel, dict) or set(travel) != {"version", "mode", "strength", "visited"}
                or travel["version"] != 1 or travel["mode"] not in {"walking", "surfing", "bicycle"}
                or type(travel["strength"]) is not bool or not isinstance(travel["visited"], list)
                or len(travel["visited"]) > 11 or any(not isinstance(v, str) for v in travel["visited"])
                or len(set(travel["visited"])) != len(travel["visited"])):
            raise ProtocolError("invalid canonical field travel record")
    if "safari" in expected:
        safari = payload["safari"]
        if (not isinstance(safari, dict) or set(safari) != {"version", "active", "steps", "balls", "ending"}
                or safari["version"] != 1 or type(safari["active"]) is not bool
                or type(safari["steps"]) is not int or not 0 <= safari["steps"] <= 502
                or type(safari["balls"]) is not int or not 0 <= safari["balls"] <= 30
                or safari["ending"] not in {"none", "steps", "balls"}
                or type(payload["coins"]) is not int or not 0 <= payload["coins"] <= 9999):
            raise ProtocolError("invalid canonical Safari or coin record")
    owners = expected - {"version", "pokemonEncoding", "questFlags", "trainerFlags", "coins"}
    if any(not isinstance(payload[field], dict) for field in owners):
        raise ProtocolError("invalid canonical Save/Continue owner record")
    for field in ("questFlags", "trainerFlags"):
        value = payload[field]
        # The SDK encodes an empty Lua table as []; preserve the wire payload
        # exactly and accept only that empty-map representation.
        if value == []:
            continue
        if not isinstance(value, dict) or any(type(flag) is not bool for flag in value.values()):
            raise ProtocolError("invalid canonical Save/Continue flag record")


def actor_index(value, label):
    if not isinstance(value, list):
        raise ProtocolError("invalid " + label + " actor list")
    index = {}
    for actor in value:
        if (not isinstance(actor, dict) or not isinstance(actor.get("id"), str)
                or not actor["id"] or actor["id"] in index):
            raise ProtocolError("invalid " + label + " actor record")
        index[actor["id"]] = actor
    return index


def _actor_envelope(motion, label):
    """SessionCodec stores the saved actor record under worldMotion.actors.

    That value is the envelope {version, zone_id, definition_revision, count,
    actors}, not the actor list itself. The list is envelope["actors"].
    """
    envelope = motion.get("actors") if isinstance(motion, dict) else None
    if not isinstance(envelope, dict):
        raise ProtocolError("migration requires the " + label + " actor envelope")
    return envelope


def validate_actor_migration(raw, canonical, migration):
    """Check the exact permitted source-actor visibility migration.

    The raw selected-slot payload keeps every saved actor. The canonical state
    may only remove the ids that the Lua owner independently proved hidden; every
    surviving record and every other session field must be identical. Count is
    allowed to shrink only by the number of removed actors.
    """
    if not isinstance(migration, dict) or set(migration) != {"reason", "dropped"}:
        raise ProtocolError("malformed source actor visibility migration")
    dropped = migration["dropped"]
    if (migration["reason"] != "source-actor-visibility" or not isinstance(dropped, list)
            or not dropped or any(not isinstance(value, str) or not value for value in dropped)
            or len(set(dropped)) != len(dropped) or dropped != sorted(dropped)):
        raise ProtocolError("invalid source actor visibility migration receipt")
    raw_motion = raw.get("worldMotion")
    canonical_motion = canonical.get("worldMotion")
    if not isinstance(raw_motion, dict) or not isinstance(canonical_motion, dict):
        raise ProtocolError("migration requires both world motion records")
    raw_envelope = _actor_envelope(raw_motion, "raw")
    canonical_envelope = _actor_envelope(canonical_motion, "canonical")
    raw_actors = actor_index(raw_envelope.get("actors"), "raw")
    canonical_actors = actor_index(canonical_envelope.get("actors"), "canonical")
    for field in ("version", "rng"):
        if raw_motion.get(field) != canonical_motion.get(field):
            raise ProtocolError("migration changed retained world motion")
    for field in ("version", "zone_id", "definition_revision"):
        if raw_envelope.get(field) != canonical_envelope.get(field):
            raise ProtocolError("migration changed the saved actor envelope")
    for stable, record in canonical_actors.items():
        if stable not in raw_actors or raw_actors[stable] != record:
            raise ProtocolError("migration changed a surviving source actor")
    if sorted(set(canonical_actors) - set(raw_actors)):
        raise ProtocolError("migration added a source actor")
    if sorted(set(raw_actors) - set(canonical_actors)) != dropped:
        raise ProtocolError("migration dropped list differs from the actual removal")
    if (raw_envelope.get("count") != len(raw_actors)
            or canonical_envelope.get("count") != len(canonical_actors)):
        raise ProtocolError("migration changed the actor count")
    masked_raw = copy.deepcopy(raw)
    masked_canonical = copy.deepcopy(canonical)
    # The actor list and its count are the only fields a visibility drop may change.
    for masked, envelope in ((masked_raw, raw_envelope), (masked_canonical, canonical_envelope)):
        masked["worldMotion"]["actors"]["actors"] = None
        masked["worldMotion"]["actors"]["count"] = None
        if set(envelope) != {"version", "zone_id", "definition_revision", "count", "actors"}:
            raise ProtocolError("migration actor envelope has unexpected fields")
    if masked_raw != masked_canonical:
        raise ProtocolError("migration changed a retained session field")


def validate_receipt_state(state):
    fields = {"starter", "fossil", "zone_id", "player", "flags", "inventory", "party", "checkpoint", "codec"}
    if not isinstance(state, dict) or set(state) != fields:
        raise ProtocolError("malformed Cerulean saved receipt state")
    if state["starter"] not in FAMILIES or state["fossil"] not in FOSSILS or not isinstance(state["zone_id"], str):
        raise ProtocolError("invalid Cerulean saved identity")
    for name in ("player", "flags", "inventory", "party", "checkpoint", "codec"):
        if not isinstance(state[name], dict):
            raise ProtocolError("invalid Cerulean saved " + name)
    for name in ("x", "y"):
        if type(state["player"].get(name)) is not int or state["player"][name] < 0:
            raise ProtocolError("invalid saved player coordinate")
    if state["player"].get("facing") not in DIRECTIONS or not state["codec"]:
        raise ProtocolError("missing saved facing/codec payload")
    validate_boundary_payload(state["codec"])
    for group in state["flags"].values():
        boolean_map(group, "saved flags")


class StagedSource:
    def __init__(self, build):
        self.build = Path(build)
        self.manifest = json.loads((self.build / "source-manifest.json").read_text())

    def read(self, relative):
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            raise ProtocolError("unsafe staged source dependency")
        target = self.build / "Source" / path
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != self.manifest.get(relative):
            raise ProtocolError("missing/changed staged source dependency: " + relative)
        value = json.loads(target.read_text())
        if value.get("schema") != 1 or value.get("source_revision") != REVISION:
            raise ProtocolError("unverified staged source record: " + relative)
        return value


def source_models(source):
    """Decode the shared importer's compiled cache; reuse its path/ledge solver."""
    manifest = source.read("data/sourceMaps.json")
    compact = source.read("data/sourceMapCache/compact.json")
    digest = source.manifest["data/sourceMaps.json"]
    if compact["manifest_sha256"] != digest or set(compact["maps"]) != set(manifest["maps"]):
        raise ProtocolError("runtime map cache differs from active source manifest")
    # Imported Pallet retires the authored grids. The hash still runs when
    # those rows are the startup body.
    models = load_geometry(source.build, require_authored=False)
    for name, entry in manifest["maps"].items():
        raw = source.read(entry["path"])
        desc = compact["maps"][name]
        for field in ("id", "key", "width", "height", "padding", "source_sha256"):
            if desc[field] != entry[field]:
                raise ProtocolError("source descriptor disagreement: " + name + ":" + field)
        if source.manifest[entry["path"]] != entry["source_sha256"] or raw["id"] != entry["id"]:
            raise ProtocolError("source map identity disagreement: " + name)
        if len(desc["tile_rows"]) != entry["height"] or any(len(row) != entry["width"] * 2 for row in desc["tile_rows"]):
            raise ProtocolError("malformed source cache tile dimensions")
        if any(not 1 <= int(row[x:x + 2], 16) <= len(desc["palette"])
               for row in desc["tile_rows"] for x in range(0, len(row), 2)):
            raise ProtocolError("malformed source cache palette index")
        tiles = [[compact["tiles"][desc["palette"][int(row[x:x + 2], 16) - 1]]
                  for x in range(0, len(row), 2)] for row in desc["tile_rows"]]
        collision = [[1 if str(y * entry["width"] + x + 1) in desc["blocked"] else tile["collision"]
                      for x, tile in enumerate(row)] for y, row in enumerate(tiles)]
        events = {kind: [dict(e, x=e["x"] + entry["padding"]) for e in values]
                  for kind, values in raw["events"].items()}
        model = SourceGeometry(entry["id"], collision,
                               [[t["terrain"]["grass"] for t in row] for row in tiles],
                               [[t["terrain"]["foot_tile"] for t in row] for row in tiles],
                               raw["directional_rules"]["ledges"], raw["directional_rules"]["forbidden_tile_pairs"], events)
        if (model.width, model.height) != (entry["width"], entry["height"]):
            raise ProtocolError("source cache dimensions disagree")
        # Background text can share walkable floor or a warp (the robbed
        # house's wall hole). The source collision decides passability.
        model.signs = {point for point in model.signs if model.collision[point[1]][point[0]]}
        model.source_data, model.descriptor = raw, desc
        inert = set(desc.get("non_triggering_warps", {}))
        model.warps.difference_update((event["x"], event["y"]) for event in events["warps"]
                                      if event["id"] in inert)
        model.padding, model.counter_feet = entry["padding"], tuple(raw["tileset"]["counter_tiles"])
        models[entry["id"]] = model
    return models, manifest, compact["door_tiles"]


def validate_export(export, source):
    """Validate a root-produced read-only owner projection, never parse Lua."""
    fields = {"schema", "source_revision", "sources", "events", "trainers", "rivals", "shops",
              "session_codec", "bill_pc_player"}
    if (not isinstance(export, dict) or set(export) != fields
            or export.get("schema") != 1 or export.get("source_revision") != REVISION):
        raise ProtocolError("malformed Cerulean owner projection")
    if any(not isinstance(export[key], dict) for key in ("sources", "trainers", "rivals", "shops")):
        raise ProtocolError("malformed Cerulean owner collections")
    events = export["events"]
    stable = re.compile(r"pokered:[A-Z0-9_]+:(?:(?:objects|background_events|hidden_events|hidden):[1-9][0-9]*|script:[a-z-]+)$")
    if (not isinstance(events, list)
            or any(not isinstance(value, str) or not stable.fullmatch(value) for value in events)
            or len(events) != len(set(events))):
        raise ProtocolError("invalid or duplicate registered event ID")
    for stable_id, definition in export["trainers"].items():
        if (not isinstance(definition, dict) or not stable.fullmatch(stable_id)
                or definition.get("id") != stable_id or not definition.get("party")
                or type(definition.get("payout")) is not int):
            raise ProtocolError("invalid projected trainer definition")
    if (set(export["rivals"]) != {BRIDGE_RIVAL, sid("ROUTE_22", 1)}
            or any(set(variants) != set(FAMILIES) for variants in export["rivals"].values())):
        raise ProtocolError("missing six registered rival counter teams")
    for relative, digest in export["sources"].items():
        path_parts = Path(relative)
        if path_parts.is_absolute() or ".." in path_parts.parts or relative == "dev/ceruleanJourney.json":
            raise ProtocolError("unsafe or recursive owner source dependency")
        if source.manifest.get(relative) != digest:
            raise ProtocolError("Cerulean owner projection has stale source: " + relative)
        path = source.build / "original-main.lua" if relative == "main.lua" else source.build / "Source" / relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ProtocolError("Cerulean owner projection source bytes changed")
    for required in ("data/sourceMaps.json", "domain/sessionCodec.lua", "data/items.lua",
                     "data/sourceSlice/trainers.json", "data/ceruleanStory/events.json"):
        if required not in export["sources"]:
            raise ProtocolError("owner projection omits source: " + required)
    missing = REQUIRED_EVENTS - set(export["events"])
    for trainer in (MISTY, NERD, NUGGET):
        if trainer not in export["trainers"]:
            missing.add(trainer)
    variants = export["rivals"].get(BRIDGE_RIVAL, {})
    if set(variants) != set(FAMILIES):
        missing.add(BRIDGE_RIVAL + ":all-starter-teams")
    if missing:
        raise ProtocolError("missing root story integration: " + ", ".join(sorted(missing)))
    if type(export["session_codec"]) is not int or export["session_codec"] < 1:
        raise ProtocolError("missing root SessionCodec version")
    return export


def lead_ready(hp, maximum, percent=LEAD_READY_PERCENT):
    """True when lead HP is at least `percent` of max. Integer, so 41/59 is under 70."""
    if type(hp) is not int or type(maximum) is not int or maximum < 1 or hp < 0:
        raise ProtocolError("lead HP required")
    return hp * 100 >= maximum * percent


def field_heal_choice(hp, maximum, potions):
    """Reach 70% with Potions when they can, otherwise the Pokémon Center.

    One Potion that cannot reach 70% is kept. The Center heals the rest.
    """
    if lead_ready(hp, maximum):
        return None
    if type(potions) is not int or potions < 0:
        raise ProtocolError("potion count required")
    healed = hp
    used = 0
    while used < potions and not lead_ready(healed, maximum):
        healed = min(maximum, healed + POTION_HEAL)
        used += 1
        if lead_ready(healed, maximum):
            return ("potion", used)
    return ("center",)


def battle_potion_for_knockout(player, inventory, battle):
    """Potion only under 35% when the observed enemy hit could knock the lead out.

    `lastDamage` counts only while the enemy is the attacker. A critical hit
    of that same move is twice the observed damage. Misty does not call this.
    """
    if not isinstance(player, dict) or not isinstance(battle, dict):
        return None
    hp = player.get("hp")
    maximum = player.get("maxHP")
    if type(hp) is not int or type(maximum) is not int or maximum < 1 or hp <= 0:
        return None
    if lead_ready(hp, maximum, BATTLE_POTION_PERCENT):
        return None
    quantities = inventory.get("quantities") if isinstance(inventory, dict) else None
    if not isinstance(quantities, dict) or quantities.get("potion", 0) <= 0:
        return None
    if battle.get("attackerSide") != "enemy":
        return None
    damage = battle.get("lastDamage")
    if type(damage) is not int or damage <= 0:
        return None
    if damage >= hp or damage * 2 >= hp:
        return "potion"
    return None


def floor_stairs(origin, destination):
    """A warp between Mt. Moon floors, not a door out to the Center."""
    return origin in MOON_FLOORS and destination in MOON_FLOORS and origin != destination


def nearest_center_name(zone_id):
    """Pewter is behind this party. Mt. Moon's Center covers the cave and Route 4."""
    if zone_id in MOON_SIDE:
        return "MtMoonPokecenter"
    if zone_id in CERULEAN_SIDE:
        return "CeruleanPokecenter"
    raise ProtocolError("no Pokémon Center on this side of the route: " + str(zone_id))


def first_fossil_text(offers=FOSSIL_TEXT):
    """The fossil prompt that appears first in the game's own text."""
    return min(offers, key=lambda row: (row["source_line"], row["choice"]))


def route_sight_trainers(trainers, zones):
    """Trainers who stand on the maps a sight-free route actually crosses."""
    zones = set(zones or ())
    return [row for row in trainers or ()
            if isinstance(row, dict) and row.get("map_id") in zones]


def connection_projection(models, model, point, direction):
    cardinal = {"up": "north", "down": "south", "left": "west", "right": "east"}
    headers = [h for h in model.source_data["connections"] if h["direction"] == cardinal[direction]]
    if len(headers) != 1 or cardinal[direction] in model.descriptor["blocked_connections"]:
        raise ProtocolError("missing/blocked source header connection")
    header = headers[0]
    target = next((m for m in models.values() if getattr(m, "source_data", {}).get("name") == header["target_header"]), None)
    if target is None:
        raise ProtocolError("source connection target is not staged")
    x, y = point
    if direction in {"up", "down"}:
        edge = 0 if direction == "up" else model.height - 1
        dest = (x - model.padding + header["entry_lateral_adjustment_cells"] + target.padding,
                target.height - 1 if direction == "up" else 0)
        on_edge = y == edge
    else:
        edge = 0 if direction == "left" else model.width - 1
        dest = (target.width - 1 if direction == "left" else 0,
                y + header["entry_lateral_adjustment_cells"])
        on_edge = x == edge
    if not on_edge or not target.inside(dest) or target.collision[dest[1]][dest[0]]:
        raise ProtocolError("source connection has no passable edge arrival")
    return target.name, dest


class CeruleanJourney(BrockJourney):
    def __init__(self, client, evidence, config, build_evidence=None, capture_dir=None):
        validate_config(config)
        super().__init__(client, evidence, config, build_evidence, capture_dir)
        self.stage = "brock"
        self.summary.update(driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                            milestone="5.3", source_receipts=[], rewards=[], transitions=[])

    @classmethod
    def for_segment(cls, client, evidence, config, build_evidence=None, capture_dir=None):
        """A brock-continue config. Skip Cerulean validate_config, which rejects segment."""
        journey = cls.__new__(cls)
        BrockJourney.__init__(journey, client, evidence, config, build_evidence, capture_dir)
        journey.stage = "brock"
        journey.summary.update(driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                               milestone="5.3", source_receipts=[], rewards=[], transitions=[])
        return journey

    def dependencies(self):
        if self.config.get("segment") == "brock" and not getattr(self, "_load_cerulean_now", False):
            BrockJourney.dependencies(self)
            return
        if not hasattr(BrockJourney, "advance_event") or not hasattr(BrockJourney, "require_shop_stock"):
            raise ProtocolError("missing root host API integration: apply cerulean/root-registration.patch")
        super().dependencies()
        source = StagedSource(self.build_evidence)
        self.models, self.map_manifest, self.doors = source_models(source)
        missing = REQUIRED_MAPS - set(self.map_manifest["maps"])
        if missing:
            raise ProtocolError("missing root map integration: " + ", ".join(sorted(missing)))
        self.export = validate_export(source.read("dev/ceruleanJourney.json"), source)
        self.source_trainers.update(self.export["trainers"])
        self.source_trainers[BRIDGE_RIVAL] = self.export["rivals"][BRIDGE_RIVAL][self.starter]
        self.scenes = source.read("data/ceruleanStory/scenes.json")
        self.route_scenes = source.read("data/ceruleanRoutes/scenes.json")
        observed = self.observe("owners")
        if observed != {"kind": "owners", "valid": True, "version": self.export["session_codec"]}:
            raise ProtocolError("actual registered owners did not qualify")
        self.summary["cerulean_dependencies"] = {"build_id": self.client.identity["build_id"],
            "source_revision": REVISION, "owner_export_sha256": source.manifest["dev/ceruleanJourney.json"],
            "status": "host contracts only; native and visual acceptance pending"}
        atomic_json(self.evidence / "cerulean-dependencies.json", self.summary["cerulean_dependencies"])

    def observe(self, kind):
        # Read-only request, charged to the same finite semantic action budget.
        # Keep the large payload out of self.state and 30 FPS frame snapshots.
        self.actions += 1
        if self.actions > self.config.get("max_actions", 6000):
            raise ProtocolError("Cerulean observation action bound exceeded")
        result = JourneyClient(self.client).send([{"op": "observe", "args": [kind]}], timeout=60, max_frames=1800)
        self.state = result["snapshot"]
        rows = result.get("results")
        if not isinstance(rows, list) or len(rows) != 1 or rows[0].get("op") != "observe" or rows[0].get("status") != "ok":
            raise ProtocolError("missing explicit read-only observation result")
        value = rows[0].get("observation")
        if not isinstance(value, dict) or value.get("kind") != kind:
            raise ProtocolError("wrong read-only observation kind")
        return value

    def codec_guard(self, boundary=None):
        codec = self.observe(boundary or "validate")
        if not isinstance(codec, dict):
            raise ProtocolError("missing SessionCodec observation")
        # Literal equality and the accepted owner migration are separate claims.
        # A non-literal roundtrip is valid only with the exact proven removal.
        literal = codec.get("roundtrip_equal") is True
        migration = codec.get("migration")
        if codec.get("version") != self.export["session_codec"] or codec.get("valid") is not True:
            raise ProtocolError("missing root read-only SessionCodec diagnostic/version")
        if literal:
            if migration is not None or codec.get("migrated_equal") is not True:
                raise ProtocolError("literal SessionCodec roundtrip carries a migration receipt")
        elif codec.get("migrated_equal") is not True:
            raise ProtocolError("actual SessionCodec validation/roundtrip guard failed")
        self.codec_migration = copy.deepcopy(migration) if isinstance(migration, dict) else None
        if boundary:
            payload = codec.get("payload")
            if not isinstance(payload, dict) or not payload:
                raise ProtocolError("missing complete Save/Continue boundary payload")
            validate_boundary_payload(payload)
            if payload["version"] != self.export["session_codec"]:
                raise ProtocolError("boundary payload codec version differs")
            canonical = codec.get("canonical")
            if not isinstance(canonical, dict) or not canonical:
                raise ProtocolError("missing canonical migrated boundary state")
            validate_boundary_payload(canonical)
            if canonical["version"] != self.export["session_codec"]:
                raise ProtocolError("canonical boundary codec version differs")
            if literal:
                if payload != canonical:
                    raise ProtocolError("literal boundary payload differs from its canonical state")
            else:
                validate_actor_migration(payload, canonical, migration)
            if type(codec.get("sequence")) is not int or codec.get("slot") not in {"a", "b"}:
                raise ProtocolError("missing selected-slot identity/sequence")
            return copy.deepcopy(payload)
        if "payload" in codec or "canonical" in codec:
            raise ProtocolError("fresh validation must not masquerade as a boundary receipt")
        if not literal:
            raise ProtocolError("fresh validation must be canonical")
        return None

    def _ensure_cerulean(self):
        if getattr(self, "_cerulean_ready", False):
            return
        self._load_cerulean_now = True
        self.dependencies()
        self.stage = "cerulean"
        self._cerulean_ready = True

    def _run_phase(self, name):
        if name not in CERULEAN_PHASES:
            return BrockJourney._run_phase(self, name)
        self._ensure_cerulean()
        if name.startswith("route3-"):
            self._phase_route3(int(name.rsplit("-", 1)[1]))
            return
        method = {
            "pewter-side-center": self._phase_pewter_side_center,
            "moon-rocket": self._phase_moon_rocket,
            "moon-fossil": self._phase_moon_fossil,
            "route4": self._phase_route4,
            "cerulean-heal": self._phase_cerulean_heal,
            "cerulean-mart": self._phase_cerulean_mart,
            "nugget-bridge": self._phase_nugget_bridge,
            "catch-bellsprout": self._phase_catch_bellsprout,
            "bellsprout-grind": self._phase_bellsprout_grind,
            "cerulean-center": self._phase_cerulean_center,
            "gym-trainers": self._phase_gym_trainers,
            "misty": self._phase_misty,
        }.get(name)
        if method is None:
            raise ProtocolError("unknown Brock segment phase: " + str(name))
        method()

    def _phase_route3(self, index):
        trainer_id = sid("ROUTE_3", index)
        if self.defeated(trainer_id):
            return
        self.fight(trainer_id)

    def _phase_pewter_side_center(self):
        # The Center between Pewter and Mt Moon, not Pewter City's own Center.
        self.heal_here("MtMoonPokecenter")

    def _phase_moon_rocket(self):
        stone = sid("MT_MOON_1F", 9)
        if not self.flag("PICKUP:" + stone):
            floor = self.zone("MtMoon1F")
            pending = self._required_fights(floor)
            if pending:
                self.fight(pending[0])
                raise SegmentYield()
            self._block_trainers()
            self.travel(floor)
            self.reward(stone, "moonStone", "PICKUP:" + stone)
        # Rockets whose sight covers the fossil. The Super Nerd is the next phase.
        # A wounded lead walks out to the Center before the next floor.
        if self.prepare_lead():
            raise SegmentYield()
        zone = self.zone("MtMoonB2F")
        trigger = self.scenes["fossil_trigger"]
        model = self.models[zone]
        goal = {(trigger["x"] + model.padding, trigger["y"])}
        pending = self._required_fights(zone, goal)
        if not pending:
            return
        self.fight(pending[0])
        if len(pending) > 1:
            raise SegmentYield()

    def _phase_moon_fossil(self):
        if not self.defeated(NERD):
            if self.prepare_lead():
                raise SegmentYield()
            trigger = self.scenes["fossil_trigger"]
            zone = self.zone("MtMoonB2F")
            model = self.models[zone]
            goal = (trigger["x"] + model.padding, trigger["y"])
            self._engaging = NERD
            self._block_trainers(spare=NERD)
            try:
                self.travel(zone, goal)
                if not self.defeated(NERD) and self.position() == goal:
                    self.send("wait 8")
                    self.drain()
            finally:
                self._engaging = None
                self._block_trainers()
            if not self.defeated(NERD) or not any(
                    row.get("trainer_id") == NERD and row.get("won") for row in self.summary["source_receipts"]):
                raise ProtocolError("Super Nerd victory receipt missing")
        offer = self._fossil_offer()
        chosen = FOSSILS[offer["choice"]]
        if not self.flag(chosen[2]):
            self.reward(*chosen)
        self.config = dict(self.config, fossil=offer["choice"])
        self.summary["fossil"] = {
            "choice": offer["choice"], "text": offer["text"], "source_line": offer["source_line"],
        }
        self.fossil_exclusion()
        self.checkpoint("cerulean-fossil-choice")

    def _phase_route4(self):
        city = self.zone("CeruleanCity")
        if self.state.get("zone_id") == city:
            return
        pending = self._required_fights(city)
        if pending:
            self.fight(pending[0])
            if len(pending) > 1:
                raise SegmentYield()
        if self.state.get("zone_id") != city:
            self._block_trainers()
            self.travel(city)

    def _phase_cerulean_heal(self):
        self.heal_here("CeruleanPokecenter")

    def _bellsprout_index(self):
        matches = [i for i, mon in enumerate(self.party(), 1) if mon.get("species") in ("bellsprout", "weepinbell")]
        if len(matches) > 1:
            raise ProtocolError("more than one Bellsprout in the party")
        return matches[0] if matches else None

    def _require_vine_whip(self, mon):
        moves = mon.get("moves") or []
        if "vineWhip" in moves:
            return
        if mon.get("level", 0) >= 33 and "razorLeaf" in moves:
            return
        raise ProtocolError("caught Bellsprout has no Vine Whip")

    def _lead_bellsprout(self):
        index = self._bellsprout_index()
        if index is None:
            raise ProtocolError("the party has no Bellsprout")
        if index != 1:
            self.field_swap(index, 1)
        self._require_vine_whip(self.party()[0])
        return self.party()[0]

    def _taken_objects(self):
        """Item object ids already collected. This campaign walks those tiles."""
        if self.config.get("segment") != "brock":
            return set()
        flags = lookup(self.state, "session.flags.quest")
        if not isinstance(flags, dict):
            return set()
        gone = set()
        for name, value in flags.items():
            if value is True and isinstance(name, str) and name.startswith("PICKUP:"):
                gone.add(name[len("PICKUP:"):])
        for object_id, _item, flag_name in FOSSILS.values():
            if flags.get(flag_name) is True:
                gone.add(object_id)
        return gone

    def _block_trainers(self, spare=None):
        """Block undefeated sight. spare keeps that trainer's own sight open."""
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        if spare:
            defeated.add(spare)
        self._route_blocks = route_blocks(
            self.models, self.source_trainers.values(), defeated, self._taken_objects())

    def _floor_reaches(self, model, goal, trainers, defeated):
        """True when this room reaches the goal once every sight line is open.

        Mt. Moon B2F's south stairwell is a separate room. Beating the Rocket
        there does not open a walk to the fossil; the stairs do.
        """
        opened = set(defeated)
        for trainer in trainers:
            if isinstance(trainer, dict) and isinstance(trainer.get("id"), str):
                opened.add(trainer["id"])
        blocks = route_blocks({model.name: model}, trainers, opened, self._taken_objects()).get(model.name, set())
        try:
            model.path(self.position(), set(goal), blocks)
        except ProtocolError as error:
            if not str(error).startswith("no source-valid"):
                raise
            return False
        return True

    def _required_fights(self, target_id, goal=None):
        """Sight trainers who block this route, nearest first. A clear path is none."""
        if goal is not None and self.state.get("zone_id") == target_id:
            model = self.models[target_id]
            trainers = [row for row in self.source_trainers.values() if row.get("map_id") == target_id]
            defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
            if self._floor_reaches(model, goal, trainers, defeated):
                return plan_required_fights(model, self.position(), goal, trainers, defeated)
        roster = [row for row in self.source_trainers.values()
                  if isinstance(row, dict) and isinstance(row.get("id"), str)]
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        fought = []
        try:
            # One sight-free route names the maps that can block it. Searching
            # every Kanto trainer spends the slice clock before the first Rocket.
            # Blocks still include every other sight line, so the walk does not.
            sight_free = {row["id"] for row in roster}
            self._route_zones = None
            self._route_blocks = route_blocks(self.models, roster, sight_free, self._taken_objects())
            if self._reach_cost(target_id, goal) is None:
                raise ProtocolError("no trainer opens a path to the required goal")
            zones = self._route_zones or {self.state.get("zone_id"), target_id}
            trainers = route_sight_trainers(roster, zones)
            for _ in range(len(trainers) + 1):
                done = defeated | set(fought)
                self._route_blocks = route_blocks(self.models, roster, done, self._taken_objects())
                if self._reach_cost(target_id, goal) is not None:
                    return fought
                best = None
                for trainer in trainers:
                    if trainer["id"] in done or trainer.get("talk_only"):
                        continue
                    model = self.models.get(trainer.get("map_id"))
                    if model is None:
                        continue
                    sight = trainer_sight_cells(model, trainer)
                    if not sight:
                        continue
                    self._route_blocks = route_blocks(self.models, roster, done | {trainer["id"]}, self._taken_objects())
                    cost = self._reach_cost(model.name, set(sight))
                    if cost is None:
                        continue
                    rank = (cost, -int(trainer.get("y") or 0), int(trainer.get("x") or 0), trainer["id"])
                    if best is None or rank < best[0]:
                        best = (rank, trainer["id"])
                if best is None:
                    raise ProtocolError("no trainer opens a path to the required goal")
                fought.append(best[1])
            raise ProtocolError("required-fight plan did not reach the goal")
        finally:
            self._block_trainers()

    def _reach_cost(self, target_id, goal=None):
        self._route_steps = None
        try:
            self.route_portal(target_id, goal)
        except ProtocolError as error:
            if self._path_error(error):
                return None
            raise
        if type(self._route_steps) is not int:
            raise ProtocolError("route cost missing")
        return self._route_steps

    def _store_plan(self, plan):
        self._misty_plan = plan
        self.summary["misty_plan"] = plan

    def _plan_for(self, mon):
        individuals = mon.get("individuals") or {}
        signature = (
            mon.get("species"), mon.get("level"), mon.get("nature_id"),
            json.dumps(individuals.get("ivs"), sort_keys=True),
            json.dumps(individuals.get("evs"), sort_keys=True),
        )
        if signature == getattr(self, "_plan_signature", None) and isinstance(getattr(self, "_misty_plan", None), dict):
            return self._misty_plan
        plan = bellsprout_plan(mon)
        self._plan_signature = signature
        self._store_plan(plan)
        return plan

    def _on_grass_map(self):
        return self.state.get("zone_id") in {self.zone(name) for name in GRASS_MAPS}

    def _path_error(self, error):
        text = str(error)
        return "no bounded" in text or "no source-valid" in text or "no reachable" in text

    def _reach_grass(self):
        """Route 24, then Route 25. A missing lane is not a reason to fight."""
        self._block_trainers()
        for name in GRASS_MAPS:
            zone = self.zone(name)
            if self.state.get("zone_id") != zone:
                try:
                    self.travel(zone)
                except ProtocolError as error:
                    if self._path_error(error):
                        continue
                    raise
            if self.state.get("zone_id") != zone:
                continue
            try:
                return training_lane(self.model(), self.position(), self.occupied())
            except ProtocolError as error:
                if str(error) != "no reachable reciprocal source grass lane":
                    raise
        raise ProtocolError("no grass lane outside trainer sight on Route 24 or 25")

    def _needs_center(self, mon):
        return mon["hp"] * 2 <= mon["maxHP"] or mon.get("status") not in (None, "none")

    def _grass_until(self, done, capture):
        self._wild_only = True
        self._suppress_medicine = True
        self._allowed_trainer = None
        self._block_trainers()
        lane = None
        visits = 0
        try:
            while not done():
                self.segment_gate(battle=True)
                if len(self.summary["training"]) >= self.config.get("max_training_battles", 256):
                    raise ProtocolError("real training budget exhausted before target")
                if self._needs_center(self.party()[0]):
                    self.training_mode = None
                    self.heal_here("CeruleanPokecenter")
                    lane = None
                    if done():
                        return
                if capture and self.quantity("pokeBall") <= 0:
                    raise ProtocolError("Poké Balls ran out before a Bellsprout was caught")
                if not self._on_grass_map() or lane is None:
                    lane = self._reach_grass()
                if capture:
                    self.capture_pending = True
                    self._catch_species = "bellsprout"
                    self.training_mode = "capture"
                else:
                    self.training_mode = "train"
                goal = lane[1] if self.position() == lane[0] else lane[0]
                self.navigate(goal)
                visits += 1
                if visits > self.config.get("max_steps", 5000):
                    raise ProtocolError("grass traversal bound exhausted")
        finally:
            self.training_mode = None
            self.capture_pending = False
            self._catch_species = None
            self._wild_only = False
            self._suppress_medicine = False

    def battle_preparation_action(self, battle, options):
        species = getattr(self, "_catch_species", None)
        if species and self.training_mode == "capture" and battle.get("trainerName") is None:
            enemy = (battle.get("enemy") or {}).get("species")
            if enemy != species:
                self.flee()
                self.capture_escape = True
                return True
        return super().battle_preparation_action(battle, options)

    def _phase_nugget_bridge(self):
        # The rival, then each bridge trainer whose sight covers the grass, then
        # the Rocket. One fight per slice. The Rocket is a trigger, not a sight line.
        if not self.defeated(BRIDGE_RIVAL):
            self.fight(BRIDGE_RIVAL)
            raise SegmentYield()
        zone = self.zone("Route24")
        model = self.models[zone]
        # The east ledge is a dead end. Enter on the bridge column.
        bridge = {(10 + model.padding, 35), (11 + model.padding, 35)}
        on_bridge = self.state.get("zone_id") == zone and self.position() in bridge
        # The grass plan uses this map's coordinates. A Center heal between
        # the bridge and the Rocket resumes in Cerulean, and those tiles are
        # a wall on Route 24. Walk back to the entrance before planning.
        # Once the first bridge trainer is down, a later tile on this route stays.
        if self.state.get("zone_id") != zone or (not on_bridge and not self.defeated(sid("ROUTE_24", 7))):
            self._block_trainers()
            self.travel(zone, bridge)
        grass = reciprocal_grass(model)
        if not grass:
            raise ProtocolError("no reachable reciprocal source grass lane")
        trainers = [row for row in self.source_trainers.values() if row.get("map_id") == zone]
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        pending = plan_required_fights(model, self.position(), grass, trainers, defeated)
        if pending:
            self.fight(pending[0])
            if len(pending) > 1 or not self.defeated(NUGGET):
                raise SegmentYield()
        elif not self.defeated(NUGGET):
            self.fight(NUGGET)
        if not self.defeated(NUGGET) or not self.flag("EVENT_GOT_NUGGET") or self.quantity("nugget") != 1:
            raise ProtocolError("missing root Nugget Bridge gift/battle integration")

    def _phase_gym_trainers(self):
        # Walk the sight lines that cover Misty. One fight, then a menu save
        # when another one still covers the remaining path.
        zone = self.zone("CeruleanGym")
        model = self.models[zone]
        misty = next(event for event in model.events["objects"] if event["id"] == MISTY)
        goals = set(model.approaches((misty["x"], misty["y"])))
        if self.state.get("zone_id") != zone:
            self._block_trainers()
            self.travel(zone)
        trainers = [row for row in self.source_trainers.values() if row.get("map_id") == zone]
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        pending = plan_required_fights(model, self.position(), goals, trainers, defeated)
        if not pending:
            return
        self.fight(pending[0])
        if len(pending) > 1:
            raise SegmentYield()

    def _phase_cerulean_mart(self):
        # About ten more balls than the five already held, and a stock of three
        # Potions. stock_up stays the other buy. Pewter's Mart is behind us.
        ball_target = 15
        zone = self.zone("CeruleanMart")
        clerk = zone + ":objects:1"
        self.require_shop_stock(clerk, "pokeBall")
        self.require_shop_stock(clerk, "potion")
        shop = self.export["shops"][clerk]["prices"]
        need_balls = self.quantity("pokeBall") < ball_target
        need_potions = self.quantity("potion") < POTION_STOCK
        if not need_balls and not need_potions:
            return
        self.travel(zone)
        if need_balls:
            price = shop["pokeBall"]
            count = min(ball_target - self.quantity("pokeBall"), self.inventory()["money"] // price)
            if count:
                self.buy_item(clerk, "pokeBall", count, price)
            if self.quantity("pokeBall") < 1:
                raise ProtocolError("observed money cannot buy a Poké Ball")
        if self.quantity("potion") < POTION_STOCK:
            price = shop["potion"]
            count = min(POTION_STOCK - self.quantity("potion"), self.inventory()["money"] // price)
            if count:
                self.buy_item(clerk, "potion", count, price)
            if self.quantity("potion") < POTION_STOCK:
                raise ProtocolError("observed money cannot buy the potion stock")

    def _phase_catch_bellsprout(self):
        if self._bellsprout_index():
            self._lead_bellsprout()
            return
        if self.quantity("pokeBall") < 1:
            raise ProtocolError("Poké Balls are required to catch a Bellsprout")
        if len(self.party()) >= 6:
            raise ProtocolError("party is full; cannot catch a Bellsprout")

        def done():
            return self._bellsprout_index() is not None and not self.capture_pending

        self._grass_until(done, capture=True)
        self._lead_bellsprout()

    def _required_level(self, mon):
        return max(GRIND_FLOOR, self._plan_for(mon)["level"])

    def _party_plan(self):
        party = self.party()
        signature = []
        for mon in party:
            individuals = mon.get("individuals") or {}
            signature.append((
                mon.get("species"), mon.get("level"), mon.get("nature_id"),
                json.dumps(individuals.get("ivs"), sort_keys=True),
                json.dumps(individuals.get("evs"), sort_keys=True),
                tuple(mon.get("moves") or ()),
            ))
        signature = tuple(signature)
        cached = getattr(self, "_misty_plan", None)
        if signature == getattr(self, "_party_plan_signature", None) and isinstance(cached, dict) and "lines" in cached:
            return cached
        plan = party_gym_plan(party)
        self._party_plan_signature = signature
        self._store_plan(plan)
        return plan

    def _lead_species(self, species):
        family = SPECIES_FAMILY.get(species, (species,))
        matches = [i for i, mon in enumerate(self.party(), 1) if mon.get("species") in family]
        if len(matches) != 1:
            raise ProtocolError("planned lead is not one party member: " + str(species))
        if matches[0] != 1:
            self.field_swap(matches[0], 1)
        return self.party()[0]

    def _phase_bellsprout_grind(self):
        # A line that already clears Jr, the swimmer, and Misty does not grind.
        plan = self._party_plan()
        if plan["ready"]:
            self._lead_species(plan["lead"])
            return
        species = plan["grind_species"]
        family = SPECIES_FAMILY.get(species, (species,))
        self._lead_species(species)

        def done():
            lead = self.party()[0]
            if lead.get("species") not in family:
                raise ProtocolError("grind lead left the front of the party")
            return self._party_plan()["ready"]

        self._grass_until(done, capture=False)

    def _phase_cerulean_center(self):
        # Recompute the 90% table from the healed party. A Center visit is the recheck.
        self.heal_here("CeruleanPokecenter")
        plan = self._party_plan()
        if not plan["ready"]:
            raise ProtocolError("party plan is under 90%")
        self._lead_species(plan["lead"])
        self.checkpoint("cerulean-party-plan")

    def _phase_misty(self):
        # Gym trainers whose sight still covers this path were the previous phase.
        # Anyone left undefeated stays blocked. The swimmer is not on that path.
        self._block_trainers()
        plan = self._party_plan()
        if not plan["ready"]:
            raise ProtocolError("Misty requires the 90% party line from the center save")
        self._lead_species(plan["lead"])
        mon = self.party()[0]
        if mon["hp"] != mon["maxHP"] or mon.get("status") not in (None, "none") or mon.get("pp") != mon.get("maxPP"):
            self.heal_here("CeruleanPokecenter")
            plan = self._party_plan()
            if not plan["ready"]:
                raise ProtocolError("Misty requires the 90% party line from the center save")
            self._lead_species(plan["lead"])
        self._suppress_medicine = True
        self._wild_only = True
        self._allowed_trainer = MISTY
        try:
            if not self.defeated(MISTY):
                try:
                    self.fight(MISTY)
                except ProtocolError as error:
                    if self._path_error(error):
                        raise ProtocolError("no path to Misty outside the other gym trainers' sight") from error
                    raise
            if not all(self.flag(flag) for flag in ("BADGE_CASCADE", "EVENT_BEAT_MISTY", "EVENT_GOT_TM11")) or self.quantity("tm11") != 1:
                raise ProtocolError("Misty source badge/TM11 transaction incomplete")
            self.repeat_trainer(MISTY)
            self.checkpoint("cerulean-misty-badge-tm11")
        finally:
            self._suppress_medicine = False
            self._wild_only = False
            self._allowed_trainer = None

    def save(self, label=None):
        if self.config.get("segment") == "brock":
            return BrockJourney.save(self, label)
        self.save_number = getattr(self, 'save_number', 0) + 1
        self.saving = True
        try:
            super().save()
        finally:
            self.saving = False
        self.boundary_payload = self.codec_guard("saved")


    def advance_event(self, stop_phase=None):
        # Called by the small root Brock drain hook. Everything else stays with
        # the reviewed bounded battle/dialog/learning/evolution implementation.
        if self.state.get("root") != "event" or lookup(self.state, "event.phase") != "story-choice":
            return False
        event_id = lookup(self.state, "event.id")
        if event_id not in {BILL, NUGGET, *(row[0] for row in FOSSILS.values())}:
            raise ProtocolError("unplanned stable story choice: " + str(event_id))
        if sequence(lookup(self.state, "event.menu.options"), "event.menu.options") != ["YES", "NO"]:
            raise ProtocolError("source scene requires actual YES/NO menu")
        self.select("event.menu.selected", 1 if event_id != NUGGET else 2)
        self.send("press a")
        return True

    def project(self, direction):
        if not hasattr(self.model(), "descriptor"):
            return super().project(direction)
        # The reviewed authored Pallet seam is deliberately outside the source
        # manifest. Keep Parcel/Brock's adapter as its sole geometry owner.
        if self.state["zone_id"] == "pokered:ROUTE_1" and direction == "down":
            return super().project(direction)
        return connection_projection(self.models, self.model(), self.position(), direction)

    def warp_projection(self, event):
        return self.project_warp(self.model(), event)

    def project_warp(self, model, event):
        if event.get("id") in getattr(model, "descriptor", {}).get("non_triggering_warps", {}):
            raise ProtocolError("non-triggering source declaration is not a transition")
        if not hasattr(model, "descriptor"):
            return super().warp_projection(event)
        destination = event["destination"]
        constant = destination.get("map")
        if destination["kind"] == "last_outdoor_map":
            name = model.descriptor["last_outdoor"]
            constant = self.models[self.map_manifest["maps"][name]["id"]].source_data["source_map_constant"]
        target = next((m for m in self.models.values() if getattr(m, "source_data", {}).get("source_map_constant") == constant), None)
        if target is None:
            raise ProtocolError("unsupported staged warp target: " + str(constant))
        index = destination["warp_index"]
        arrival = next((e for e in target.events["warps"] if e["source_index"] == index), None)
        if arrival is None:
            raise ProtocolError("staged destination warp index absent")
        x, y = arrival["x"], arrival["y"]
        # The single simulated DOWN input still checks static land collision.
        if (target.feet[y][x] in self.doors.get(target.source_data["tileset"]["constant"], [])
                and target.inside((x, y + 1)) and not target.collision[y + 1][x]):
            y += 1
        if not target.inside((x, y)) or target.collision[y][x]:
            raise ProtocolError("staged warp arrival blocked")
        return target.name, (x, y)

    def portals(self, model):
        for event in model.events["warps"]:
            point = (event["x"], event["y"])
            inert = getattr(model, "descriptor", {}).get("non_triggering_warps", {})
            if event["id"] not in inert and not model.collision[point[1]][point[0]]:
                yield point, "warp", event
        if hasattr(model, "descriptor"):
            for direction, (dx, dy) in DIRECTIONS.items():
                edge = ([(x, 0 if dy < 0 else model.height - 1) for x in range(model.width)] if dy
                        else [(0 if dx < 0 else model.width - 1, y) for y in range(model.height)])
                for point in edge:
                    if model.collision[point[1]][point[0]]:
                        continue
                    try:
                        target = connection_projection(self.models, model, point, direction)
                    except ProtocolError:
                        continue
                    yield point, "connection", (direction, target)

    def route_portal(self, target_id, goal=None):
        """Find a bounded route across floor components, not just map names.

        A B1F arrival cannot select an unrelated ladder in a disconnected B1F
        corridor. The node retains exact arrival cells and warp source indices.
        """
        start = (self.state["zone_id"], self.position())
        queue, best, serial = [(0, 0, start, [])], {start: 0}, 0
        while queue and len(best) <= 2048:
            cost, _, node, itinerary = heapq.heappop(queue)
            if cost != best[node]:
                continue
            zone, origin = node
            model = self.models[zone]
            # Future actors may move or disappear before arrival. Plan that
            # leg from terrain, then replan with live occupancy on entering it.
            # A brock slice keeps later maps' sight blocked too, or the plan
            # walks into a trainer it meant to save for the next fight.
            # A later cell of the map we are already on still has the live
            # actors. The Super Nerd's tile after the fossil is not his
            # authored object cell, so route blocks alone walk through him.
            brock = self.config.get("segment") == "brock"
            if brock and zone == start[0]:
                occupied = self.occupied()
            elif brock:
                occupied = set((getattr(self, "_route_blocks", None) or {}).get(zone, ()))
            else:
                occupied = self.occupied() if node == start else set()
            if zone == target_id:
                try:
                    extra = len(model.path(origin, goal, occupied)) if goal is not None else 0
                    self._route_steps = cost + extra
                    zones = {start[0], target_id}
                    for leg in itinerary:
                        arrived = leg[3]
                        if isinstance(arrived, tuple) and arrived and isinstance(arrived[0], str):
                            zones.add(arrived[0])
                    self._route_zones = zones
                    return itinerary[0] if itinerary else None
                except ProtocolError:
                    pass
            for point, kind, detail in self.portals(model):
                try:
                    path = model.path(origin, {point}, occupied, {point})
                    if kind == "warp":
                        destination = self.project_warp(model, detail)
                    else:
                        destination = detail[1]
                except ProtocolError:
                    continue
                candidate = cost + len(path) + 2
                if candidate < best.get(destination, float("inf")):
                    best[destination] = candidate
                    serial += 1
                    heapq.heappush(queue, (candidate, serial, destination, itinerary + [(point, kind, detail, destination)]))
        raise ProtocolError("no bounded staged source route to " + str((target_id, goal)))

    def travel(self, target_id, goal=None):
        if isinstance(goal, tuple):
            goal = {goal}
        if self.config.get("segment") == "brock" and getattr(self, "_route_blocks", None) is None:
            self._block_trainers()
        for _ in range(self.config.get("max_transitions", 64)):
            try:
                engaged = getattr(self, "_engaging", None)
                if engaged and self.defeated(engaged):
                    return
                portal = self.route_portal(target_id, goal)
                if portal is None:
                    if goal is not None:
                        self.navigate(goal)
                    return
                point, kind, detail, destination = portal
                origin = self.state["zone_id"]
                if kind == "warp":
                    # Stairs to the next Mt. Moon floor wait for a lead at 70%.
                    # The walk back to the Center is already that heal, so it
                    # climbs out instead of asking for another heal.
                    if (self.config.get("segment") == "brock" and not getattr(self, "_healing", False)
                            and floor_stairs(origin, destination[0]) and self.prepare_lead()):
                        raise SegmentYield()
                    self.warp(destination[0], event_id=detail["id"])
                else:
                    self.navigate(point)
                    if engaged and self.defeated(engaged):
                        return
                    self.cross(detail[0], *destination)
                self.summary["transitions"].append({"from": origin, "kind": kind,
                    "source": detail["id"] if kind == "warp" else detail[0], "to": destination})
            except NaturalBlackout:
                if self.config["name"] not in {"cerulean-natural", "vermilion-natural"} or getattr(self, "blackout_probe", False):
                    raise
                self.recover_path_blackout("travel to " + target_id)
                # Replan every portal from the game's actual checkpoint pose.
        raise ProtocolError("Cerulean physical transition budget exhausted")

    def recover_path_blackout(self, context):
        try:
            self.recover_blackout()
            self.codec_guard()
        except ProtocolError as error:
            raise ProtocolError("Cerulean " + context + ": " + str(error)) from error

    def zone(self, name):
        return self.map_manifest["maps"][name]["id"]

    def battle(self, name, strategy="attack", expected=None):
        trainer_id = lookup(self.state, "event.id")
        if getattr(self, "_wild_only", False) and lookup(self.state, "battle.trainerName"):
            if trainer_id != getattr(self, "_allowed_trainer", None):
                raise ProtocolError("wild-only stretch started a trainer battle: " + str(trainer_id))
        if self.stage == "cerulean" and lookup(self.state, "battle.trainerName"):
            definition = self.source_trainers.get(trainer_id)
            observed = lookup(self.state, "event.trainer.definition")
            if not definition or observed != {"id": trainer_id, "party": definition["party"], "payout": definition["payout"]}:
                raise ProtocolError("missing/mismatched root read-only actual trainer team diagnostic: " + str(trainer_id))
        if getattr(self, "blackout_probe", False):
            expected = "loss"
        try:
            result = super().battle(name, strategy, expected)
        except NaturalBlackout:
            # Brock records the terminal outcome before raising. Retain that
            # source loss receipt too, rather than recording only later wins.
            self.record_source_outcome(trainer_id)
            raise
        self.record_source_outcome(trainer_id)
        if getattr(self, "blackout_probe", False) and lookup(self.state, "last_battle_outcome.blackout"):
            raise NaturalBlackout("supplementary actual trainer loss reached checkpoint")
        return result

    def record_source_outcome(self, trainer_id):
        if self.stage == "cerulean" and trainer_id in self.source_trainers:
            outcome = lookup(self.state, "last_battle_outcome")
            if outcome.get("trainer_id") != trainer_id:
                raise ProtocolError("actual trainer outcome lacks stable trainer receipt ID")
            self.summary["source_receipts"].append(copy.deepcopy(outcome))

    def flee(self):
        if self.stage != "cerulean":
            return super().flee()
        before_money = self.inventory()["money"]
        try:
            return super().flee()
        except ProtocolError as error:
            # Parcel's RUN driver already records the real encounter and final
            # packet, but reports a blackout as a plain ProtocolError.
            if (str(error) != "natural parcel walk interrupted by real blackout"
                    or not lookup(self.state, "last_battle_outcome.blackout")):
                raise
            outcome = copy.deepcopy(lookup(self.state, "last_battle_outcome"))
            self.summary["battles"].append({"name": "cerulean-travel-run", "trainer_id": None,
                "money_before": before_money, "outcome": outcome})
            raise NaturalBlackout("actual blackout during Cerulean RUN inputs") from error

    def step(self, step):
        intended = getattr(self, "_engaging", None)
        try:
            super().step(step)
        except ProtocolError as error:
            # A story trigger can walk the player off the tile that started it.
            if not intended or not str(error).startswith("source-valid") or not self.defeated(intended):
                raise

    def navigate(self, goals, transition=None):
        intended = getattr(self, "_engaging", None)
        if not intended:
            return super().navigate(goals, transition)
        if isinstance(goals, tuple):
            goals = {goals}
        goals = set(goals)
        zone = self.state["zone_id"]
        for _ in range(self.config.get("max_steps", 1000)):
            if self.defeated(intended):
                return
            self.segment_gate()
            if self.state["zone_id"] != zone:
                if self.defeated(intended):
                    return
                if self.state["zone_id"] != transition:
                    raise ProtocolError("unexpected parcel door transition")
                return
            if self.position() in goals:
                return
            route = self.model().path(self.position(), goals, self.occupied(), allow_warps=goals)
            self.step(route[0])
        raise ProtocolError("parcel source path exceeded step bound")

    def _story_goals(self, trainer_id, model):
        """Tiles that start a scripted rival or Rocket, in padded coordinates."""
        key = {NUGGET: "nugget", BRIDGE_RIVAL: "cerulean"}.get(trainer_id)
        if key is None:
            return None
        points = ((getattr(self, "route_scenes", None) or {}).get("triggers") or {}).get(key) or []
        goals = {(point["x"] + model.padding, point["y"]) for point in points
                 if type(point.get("x")) is int and type(point.get("y")) is int}
        if not goals:
            raise ProtocolError("story trigger missing for " + trainer_id)
        return goals

    def fight(self, trainer_id):
        # A catch or a full fight cap already asked for a menu save.
        if self._segment_save_due():
            raise SegmentYield()
        zone = self.source_trainers[trainer_id]["map_id"]
        model = self.models[zone]
        event = next(item for item in model.events["objects"] if item["id"] == trainer_id)
        engaging = self.config.get("segment") == "brock"
        story = self._story_goals(trainer_id, model) if engaging else None
        sight = [] if story or not engaging else trainer_sight_cells(model, self.source_trainers[trainer_id])
        if story:
            goals = story
        elif sight:
            goals = set(sight)
        else:
            goals = set(model.approaches((event["x"], event["y"])))
        # Heal before the sight walk is marked, so the Center path is an
        # ordinary route and does not stop on this trainer's door.
        if engaging and self.prepare_lead():
            raise SegmentYield()
        if engaging:
            self._engaging = trainer_id
        try:
            for _ in range(self.config.get("max_blackouts", 1) + 1):
                try:
                    # Open only this sight line, so the walk does not win the next trainer.
                    if engaging:
                        self._block_trainers(spare=trainer_id)
                    self.travel(zone, goals)
                    if (engaging and not self.defeated(trainer_id) and self.state.get("zone_id") == zone
                            and self.position() in goals):
                        self.send("wait 8")
                        self.drain()
                    if not self.defeated(trainer_id):
                        if story or sight:
                            raise ProtocolError("walking into sight did not start the trainer battle: " + trainer_id)
                        self.interact(source_id=trainer_id)
                    if not self.defeated(trainer_id) or not any(
                            row.get("trainer_id") == trainer_id and row.get("won") for row in self.summary["source_receipts"]):
                        raise ProtocolError("required actual trainer victory receipt missing: " + trainer_id)
                    return
                except NaturalBlackout:
                    if self.config["name"] not in {"cerulean-natural", "vermilion-natural"} or getattr(self, "blackout_probe", False):
                        raise
                    self.recover_path_blackout("fight " + trainer_id)
            raise ProtocolError("Cerulean trainer retry budget exhausted: " + trainer_id)
        finally:
            self._engaging = None
            if engaging:
                self._block_trainers()

    def battle_medicine_choice(self, player, inventory, battle):
        if self.config.get("segment") == "brock":
            if getattr(self, "_suppress_medicine", False):
                return None
            return battle_potion_for_knockout(player, inventory, battle)
        from tools.harness.brock_journey import choose_battle_medicine
        if getattr(self, "_suppress_medicine", False):
            return None
        return choose_battle_medicine(player, inventory)

    def _fossil_offer(self):
        for offer in FOSSIL_TEXT:
            if self.flag(FOSSILS[offer["choice"]][2]):
                return offer
        return first_fossil_text()

    def prepare_lead(self):
        """Bring the lead to 70% before a planned fight or a new floor.

        Returns True when that required a Center visit, so the caller can
        menu-save the healed party before walking back in.
        """
        if self.config.get("segment") != "brock" or getattr(self, "_healing", False):
            return False
        active = lookup(self.state, "session.party.active")
        party = self.party()
        if type(active) is not int or not 1 <= active <= len(party):
            active = 1
        mon = party[active - 1]
        choice = field_heal_choice(mon["hp"], mon["maxHP"], self.quantity("potion"))
        if choice is None:
            return False
        if choice[0] == "potion":
            for _ in range(choice[1]):
                self.medicine("potion")
            mon = self.party()[active - 1]
            if not lead_ready(mon["hp"], mon["maxHP"]):
                raise ProtocolError("field potion left the lead under 70%")
            return False
        self._healing = True
        try:
            self.heal_here(self._reachable_center_name())
        finally:
            self._healing = False
        return True

    def _reachable_center_name(self):
        """The zone's Center when a route exists, otherwise the other one.

        East of the Mt. Moon ledge the fossil room leaves toward Cerulean.
        The Super Nerd, standing off his map tile, closes the walk back to
        the west Center. The zone table still names Mt. Moon.
        """
        preferred = nearest_center_name(self.state.get("zone_id"))
        if not getattr(self, "models", None):
            return preferred
        if getattr(self, "_route_blocks", None) is None and getattr(self, "source_trainers", None):
            self._block_trainers()
        names = (preferred,) + tuple(
            name for name in ("MtMoonPokecenter", "CeruleanPokecenter") if name != preferred)
        failure = None
        for name in names:
            try:
                self.route_portal(self.zone(name))
            except ProtocolError as error:
                if not str(error).startswith("no bounded staged source route"):
                    raise
                failure = error
                continue
            return name
        raise failure

    def heal_here(self, name):
        center = self.zone(name)
        self.travel(center)
        self.interact(source_id=center + ":objects:1", stop_phase="heal-confirm")
        self.select("event.menu.selected", 1)
        self.send("press a")
        self.drain()
        for mon in self.party():
            if mon["hp"] != mon["maxHP"] or mon["status"] not in {None, "none"} or mon["pp"] != mon["maxPP"]:
                raise ProtocolError("actual Center restoration incomplete")
        self.summary["recoveries"].append({"kind": "Center", "zone": center,
            "checkpoint": copy.deepcopy(lookup(self.state, "session.checkpoint"))})

    def reward(self, event_id, item, flag):
        before = self.quantity(item)
        self.interact(source_id=event_id)
        if not self.flag(flag) or self.quantity(item) != before + 1:
            raise ProtocolError("source reward transaction missing: " + event_id)
        self.summary["rewards"].append({"id": event_id, "item": item, "flag": flag, "quantity": self.quantity(item)})

    def require_shop_stock(self, clerk, item):
        if self.stage != "cerulean":
            return super().require_shop_stock(clerk, item)
        shop = self.export["shops"].get(clerk)
        if not shop or item not in shop["stock"] or type(shop["prices"].get(item)) is not int or shop["prices"][item] <= 0:
            raise ProtocolError("purchase missing from actual owner stock/price export")

    def stock_up(self, name):
        zone = self.zone(name)
        clerk = zone + ":objects:1"
        # Reserve a few poison cures before spending the remaining money on
        # Potions. Both are used by Brock's existing real battle Bag policy.
        for item, target in (("antidote", 3), ("potion", 15)):
            self.require_shop_stock(clerk, item)
            price = self.export["shops"][clerk]["prices"][item]
            count = min(max(0, target - self.quantity(item)), self.inventory()["money"] // price)
            if count:
                self.travel(zone)
                # Travel can earn a payout or incur a real blackout penalty.
                count = min(max(0, target - self.quantity(item)), self.inventory()["money"] // price)
                if count:
                    self.buy_item(clerk, item, count, price)

    def capture_presentation(self, label, kind):
        if self.config.get("segment") == "brock":
            try:
                return BrockJourney.capture_presentation(self, label, kind)
            except ProtocolError as error:
                # Blue's protected greyhair dither has no pose witness, and a
                # save on an empty street has no actor inside the frame. The
                # checker still reports both. The menu save is the panel.
                text = str(error)
                blue = text.startswith("unqualified source pose policy: SPRITE_BLUE ")
                empty = text == "Brock world capture lacks visible source actors"
                if kind != "world" or not (blue or empty):
                    raise
                from tools.harness.brock_capture import identify, qualify
                path = self.frames_dir / (label + ".png")
                proof = qualify(self.build_evidence, path, self.state, "world-basic")
                proof.update(identify(self.client, self.state, label))
                proof["path"] = path.name
                proof["world_proof"] = text
                if blue:
                    proof["pose_unqualified"] = text
                self.summary.setdefault("presentation_evidence", []).append(proof)
                atomic_json(self.evidence / "journey-progress.json", self.summary)
                return proof
        if self.stage == "cerulean":
            label = "cerulean-" + label
        if getattr(self, 'saving', False):
            label = 'save-' + str(self.save_number) + '-' + label
        return super().capture_presentation(label, 'world-basic' if kind == 'world' else kind)

    def fossil_exclusion(self):
        chosen = FOSSILS[self.config.get("fossil", "dome")]
        other = FOSSILS["helix" if self.config.get("fossil", "dome") == "dome" else "dome"]
        if not self.flag(chosen[2]) or self.quantity(chosen[1]) != 1 or self.flag(other[2]) or self.quantity(other[1]):
            raise ProtocolError("mutually exclusive fossil flags/inventory violated")
        if self.state["zone_id"] == self.zone("MtMoonB2F"):
            actors = {n.get("source_event_id") for n in sequence(self.state.get("npcs", []), "npcs")}
            if {chosen[0], other[0]} & actors:
                raise ProtocolError("fossil choice left a second collectible actor")

    def bill_scene(self):
        self.travel(self.zone("BillsHouse"))
        self.interact(source_id=BILL)
        if not self.flag("EVENT_BILL_SAID_USE_CELL_SEPARATOR"):
            raise ProtocolError("Bill setup integration missing")
        # The pinned hidden-event coordinates identify the PC event, not an
        # automatically walkable player pose. Root must export the production
        # dispatcher's resolved interaction pose after fixing that integration.
        pc = self.export.get("bill_pc_player")
        if not isinstance(pc, dict) or pc.get("id") != PC or pc.get("facing") not in DIRECTIONS or any(
                type(pc.get(key)) is not int for key in ("x", "y")):
            raise ProtocolError("missing root source-valid Bill PC player-pose export")
        point = (pc["x"] + self.model().padding, pc["y"])
        if not self.model().inside(point) or self.model().collision[point[1]][point[0]]:
            raise ProtocolError("missing root Bill PC integration: declared player cell is blocked in staged geometry")
        self.navigate(point)
        self.face(pc["facing"])
        self.send("press a")
        if lookup(self.state, "event.id") != PC:
            raise ProtocolError("Bill PC hidden stable-ID dispatch missing")
        self.drain()
        for flag in ("EVENT_USED_CELL_SEPARATOR_ON_BILL", "EVENT_MET_BILL", "EVENT_MET_BILL_2"):
            if not self.flag(flag):
                raise ProtocolError("Bill cell separator did not commit: " + flag)
        self.checkpoint("cerulean-bill-restored")

    def natural(self):
        self.dependencies()
        self.require(root="title", **{"title.phase": "menu"})
        options = sequence(lookup(self.state, "title.menu.options"), "title menu")
        self.select("title.selected", options.index("CONTINUE") + 1)
        self.send("press a")
        self.drain()
        if not self.defeated("pokered:PEWTER_GYM:objects:1") or not self.flag("BADGE_BOULDER"):
            raise ProtocolError("starting save has not completed Brock")
        if not any(mon["species"] in FAMILIES[self.starter] for mon in self.party()):
            raise ProtocolError("starting save has the wrong starter")
        self.stage = "cerulean"
        self.summary["acceptance"] = "Continued accepted Brock save; Cerulean pending"
        self.summary["preparation_policy"] = {"max_new_training_battles": 0, "use_centers_and_medicine": True}
        starting = self.build_evidence / 'starting-save.json'
        if starting.is_file():
            provenance = json.loads(starting.read_text())
            if provenance.get('from_milestone') == '5.3':
                # The preceding real-input run already earned and saved these
                # rewards. Check that save, then retry only Save/Continue.
                for flag in ('EVENT_GOT_SS_TICKET', 'EVENT_USED_CELL_SEPARATOR_ON_BILL',
                             'EVENT_LEFT_BILLS_HOUSE_AFTER_HELPING', 'EVENT_GOT_NUGGET'):
                    if not self.flag(flag):
                        raise ProtocolError('incomplete saved campaign: ' + flag)
                if not self.defeated(MISTY):
                    raise ProtocolError('saved campaign has not beaten Misty')
                self.fossil_exclusion()
                self.save()
                self.write_receipt()
                self.summary.update(resumed_from_save=provenance['source'],
                                    acceptance='Saved completed path; process restart pending')
                return
        trainers = sorted((d for d in self.source_trainers.values() if d["map_id"] == self.zone("Route3")),
                          key=lambda d: d["source_object_index"])
        if any(not self.defeated(trainer["id"]) for trainer in trainers):
            self.heal_here("PewterPokecenter")
            self.stock_up("PewterMart")
            for trainer in trainers:
                if not self.defeated(trainer["id"]):
                    self.fight(trainer["id"])
                    self.heal_here("PewterPokecenter")
            self.stock_up("PewterMart")
        self.heal_here("MtMoonPokecenter")
        self.save()
        stone = sid("MT_MOON_1F", 9)
        if not self.flag("PICKUP:" + stone):
            self.travel(self.zone("MtMoon1F"))
            self.reward(stone, "moonStone", "PICKUP:" + stone)
        rocket = sid("MT_MOON_B2F", 2)
        if not self.defeated(rocket):
            self.heal_here("MtMoonPokecenter")
            self.fight(rocket)
            self.heal_here("MtMoonPokecenter")
            self.save()
        if not self.defeated(NERD):
            trigger = self.scenes["fossil_trigger"]
            self.travel(self.zone("MtMoonB2F"), (trigger["x"] + self.models[self.zone("MtMoonB2F")].padding, trigger["y"]))
            if not self.defeated(NERD) or not any(r.get("trainer_id") == NERD and r.get("won") for r in self.summary["source_receipts"]):
                raise ProtocolError("Super Nerd victory receipt missing")
        self.reward(*FOSSILS[self.config.get("fossil", "dome")])
        self.fossil_exclusion()
        self.checkpoint("cerulean-fossil-choice")
        self.travel(self.zone("CeruleanCity"))
        self.heal_here("CeruleanPokecenter")
        self.stock_up("CeruleanMart")
        self.fight(MISTY)
        if not all(self.flag(f) for f in ("BADGE_CASCADE", "EVENT_BEAT_MISTY", "EVENT_GOT_TM11")) or self.quantity("tm11") != 1:
            raise ProtocolError("Misty source badge/TM11 transaction incomplete")
        self.repeat_trainer(MISTY)
        self.checkpoint("cerulean-misty-badge-tm11")
        self.heal_here("CeruleanPokecenter")
        self.fight(BRIDGE_RIVAL)
        self.heal_here("CeruleanPokecenter")
        self.stock_up("CeruleanMart")
        for index in (6, 5, 4, 3, 2, 1):
            self.fight(sid("ROUTE_24", index))
        if not self.flag("EVENT_GOT_NUGGET") or self.quantity("nugget") != 1:
            raise ProtocolError("missing root Nugget Bridge gift/battle integration")
        self.checkpoint("cerulean-nugget-bridge")
        self.heal_here("CeruleanPokecenter")
        self.stock_up("CeruleanMart")
        self.travel(self.zone("Route25"))
        self.bill_scene()
        self.reward(TICKET, "ssTicket", "EVENT_GOT_SS_TICKET")
        self.interact(source_id=TICKET)
        if self.quantity("ssTicket") != 1:
            raise ProtocolError("repeated Ticket gift duplicated item")
        self.checkpoint("cerulean-ticket")
        # Revisit through real house exit; confirm the other fossil remains
        # excluded by persisted flags after scene/zone reconciliation.
        self.travel(self.zone("Route25"))
        if not self.flag("EVENT_LEFT_BILLS_HOUSE_AFTER_HELPING"):
            raise ProtocolError("Bill house departure hook missing")
        self.fossil_exclusion()
        self.save()
        self.write_receipt()
        self.summary.update(acceptance="Cerulean natural path saved; owned restart pending", natural=True,
                            forbidden_shortcuts=False)

    def receipt_state(self):
        if self.config.get("segment") == "brock":
            return BrockJourney.receipt_state(self)
        payload = getattr(self, "boundary_payload", None)
        if not isinstance(payload, dict) or not payload:
            raise ProtocolError("receipt requires an explicitly observed actual Save/Continue")
        state = super().receipt_state()
        state.update(fossil=self.config.get("fossil", "dome"), codec=copy.deepcopy(payload))
        return state

    def write_receipt(self):
        if self.config.get("segment") == "brock":
            return BrockJourney.write_receipt(self)
        # Brock invokes this once too; only final complete Cerulean receipts
        # are eligible for the next process.
        if self.stage != "cerulean":
            return
        packet = {"schema": 1, "kind": "cerulean-saved", **{k: self.client.identity[k] for k in ("build_id", "session_id")},
                  "state": self.receipt_state()}
        validate_receipt_state(packet["state"])
        path = self.evidence / "journey-receipt.json"
        atomic_json(path, packet)
        self.summary["receipt"] = {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    def continue_saved(self, prior):
        # The menu-save route is still a brock-saved receipt. Cerulean's own
        # continue only accepts a finished Cerulean save.
        if self.config.get("segment") == "brock":
            return BrockJourney.continue_saved(self, prior)
        if not isinstance(prior, dict) or prior.get("schema") != 1 or prior.get("kind") != "cerulean-saved" or any(
                prior.get(k) != self.client.identity[k] for k in ("build_id", "session_id")):
            raise ProtocolError("missing/wrong-build Cerulean continuation receipt")
        validate_receipt_state(prior.get("state"))
        self.starter = prior["state"].get("starter")
        if self.starter not in FAMILIES or prior["state"].get("fossil") not in FOSSILS:
            raise ProtocolError("invalid saved starter/fossil identity")
        self.config = dict(self.config, starter=self.starter, fossil=prior["state"]["fossil"])
        self.dependencies()
        self.stage = "cerulean"
        self.require(root="title", **{"title.phase": "menu"})
        options = sequence(lookup(self.state, "title.menu.options"), "title.menu.options")
        if options.count("CONTINUE") != 1:
            raise ProtocolError("title requires exactly one real CONTINUE")
        self.select("title.selected", options.index("CONTINUE") + 1)
        self.checkpoint("cerulean-title-continue")
        self.send("press a")
        self.drain()
        self.boundary_payload = self.codec_guard("loaded")
        if self.receipt_state() != prior["state"]:
            raise ProtocolError("Continue differs from immutable Cerulean receipt/SessionCodec payload")
        self.fossil_exclusion()
        if not self.flag("EVENT_GOT_SS_TICKET") or self.quantity("ssTicket") != 1 or not self.defeated(MISTY):
            raise ProtocolError("Continue lost goal 5.3 progress")
        self.checkpoint("cerulean-continued")
        self.write_receipt()
        self.summary.update(acceptance="Cerulean state continued across actual owned process restart", natural=True)

    def supplementary(self):
        self.dependencies()
        self.stage = "cerulean"
        case = self.config["case"]
        event_id = {"ticket-full-retry": TICKET, "fossil-full-retry": FOSSILS[self.config.get("fossil", "dome")][0],
                    "tm11-full-retry": MISTY, "blackout": MISTY}[case]
        setup_id = NERD if case == "fossil-full-retry" else BILL if case == "ticket-full-retry" else MISTY
        zone_id = setup_id.split(":objects:")[0]
        model = self.models[zone_id]
        event = next(e for e in model.events["objects"] if e["id"] == setup_id)
        occupied = {(e["x"], e["y"]) for e in model.events["objects"]}
        approaches = model.approaches((event["x"], event["y"]))
        entry = next((point for point in sorted(approaches) if point not in occupied), None)
        if entry is None:
            raise ProtocolError("no passable source supplementary approach")
        options = dict(zone=model.descriptor["key"], entry={"x": entry[0], "y": entry[1], "facing": approaches[entry]},
                       intro="skip", opening=False,
                       player_pokemon={"species": self.starter, "level": 1 if case == "blackout" else 40},
                       inventory={"money": 3000, "slots": [] if case == "blackout" else [{"id": item, "quantity": 1} for item in FULL_BAG]})
        if case in {"tm11-full-retry", "blackout"}:
            # Misty's only approach lies in the junior trainer's sight line.
            # Start at the normal safe spawn, then handle any real approach
            # and battle while navigating; no defeat is supplied by a fixture.
            options["entry"] = copy.deepcopy(self.map_manifest["maps"]["CeruleanGym"]["spawn"])
        if case == "blackout":
            options["player_pokemon"]["hp"] = 1
        self.initializing = True
        try:
            self.reset(**options)
        finally:
            self.initializing = False
        self.summary.update(natural=False, supplementary=True)
        if case == "blackout":
            self.allow_blackout = True
            self.heal_here("CeruleanPokecenter")
            checkpoint = copy.deepcopy(lookup(self.state, "session.checkpoint"))
            self.blackout_probe = True
            try:
                self.travel(self.zone("CeruleanGym"))
                self.interact(source_id=MISTY)
            except NaturalBlackout:
                pass
            else:
                raise ProtocolError("blackout probe completed without an actual terminal loss")
            self.blackout_probe = False
            self.recover_blackout()
            if lookup(self.state, "session.checkpoint") != checkpoint or any(self.flag(f) for f in ("BADGE_CASCADE", "EVENT_BEAT_MISTY", "EVENT_GOT_TM11")):
                raise ProtocolError("blackout changed healing checkpoint or awarded Misty progress")
            self.codec_guard()
            self.checkpoint("cerulean-supplementary-blackout")
            self.summary["acceptance"] = "supplementary actual blackout/checkpoint; not natural acceptance"
            return
        if case == "ticket-full-retry":
            self.bill_scene()
        elif case == "fossil-full-retry":
            self.fight(NERD)
        item, flag = {"ticket-full-retry": ("ssTicket", "EVENT_GOT_SS_TICKET"),
                      "fossil-full-retry": FOSSILS[self.config.get("fossil", "dome")][1:],
                      "tm11-full-retry": ("tm11", "EVENT_GOT_TM11")}[case]
        self.interact(source_id=event_id)
        if self.flag(flag) or self.quantity(item):
            raise ProtocolError("full bag consumed reward eligibility")
        if case == "tm11-full-retry" and (not self.defeated(MISTY) or not self.flag("BADGE_CASCADE")):
            raise ProtocolError("full bag lost confirmed Misty victory/badge")
        before = (self.inventory()["money"], len(self.summary["battles"]))
        self.toss_single()
        self.reward(event_id, item, flag)
        if before != (self.inventory()["money"], len(self.summary["battles"])):
            raise ProtocolError("reward retry repeated trainer payout/battle")
        if case == "fossil-full-retry":
            self.fossil_exclusion()
        elif case == "ticket-full-retry":
            self.interact(source_id=TICKET)
            if self.quantity(item) != 1:
                raise ProtocolError("Ticket retry duplicated gift")
        else:
            self.repeat_trainer(MISTY)
        self.codec_guard()
        self.checkpoint("cerulean-supplementary-" + case)
        self.summary["acceptance"] = "supplementary reward retry; not natural campaign acceptance"


def run_segment(client, scenario, evidence, build_evidence=None, prior_receipt=None, capture_dir=None):
    """Continue the Brock menu-save route once the next phase is Cerulean."""
    config = scenario["journey"]
    journey = CeruleanJourney.for_segment(client, evidence, config, build_evidence, capture_dir)
    try:
        if config.get("name") != "brock-continue":
            raise ProtocolError("Cerulean segment resume requires brock-continue")
        journey.continue_saved(prior_receipt)
    except BaseException as error:
        journey.summary.update(ok=False, intro_outcome=journey.summary.get("outcome"), journey_outcome="failed",
                               error=str(error), last_snapshot=journey.state)
        atomic_json(Path(evidence) / "journey-summary.json", journey.summary)
        raise
    journey.summary.update(ok=True, intro_outcome=journey.summary.get("outcome"), journey_outcome="complete",
                           last_snapshot=journey.state)
    atomic_json(Path(evidence) / "journey-summary.json", journey.summary)
    return journey.summary


def run(client, scenario, evidence, build_evidence=None, prior_receipt=None, capture_dir=None):
    journey = None
    try:
        config = scenario["journey"]
        journey = CeruleanJourney(client, evidence, config, build_evidence, capture_dir)
        if config["name"] == "cerulean-natural":
            journey.natural()
        elif config["name"] == "cerulean-continue":
            journey.continue_saved(prior_receipt)
        else:
            journey.supplementary()
    except BaseException as error:
        summary = journey.summary if journey else {"schema": 1, "acceptance": "pending"}
        summary.update(ok=False, error=str(error), journey_outcome="failed", last_snapshot=journey.state if journey else {})
        atomic_json(Path(evidence) / "journey-summary.json", summary)
        raise
    journey.summary.update(ok=True, journey_outcome="complete", last_snapshot=journey.state)
    atomic_json(Path(evidence) / "journey-summary.json", journey.summary)
    return journey.summary
